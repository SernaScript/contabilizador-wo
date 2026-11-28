"""Write tools: validate the whole batch, then write it in one unit of work (or only
report it with ``dry_run``). The assistant calls them only after the user approved
the dry run's effects."""

from fastmcp import FastMCP
from mcp_types import ToolAnnotations

from contabilizador.composition import Services
from contabilizador.invoices.application.assign_line_mapping import LineAssignment
from contabilizador.invoices.domain.mapping import LineMapping
from contabilizador.mcp_server import texts, validation
from contabilizador.mcp_server.batch import WriteResult, run_batch
from contabilizador.mcp_server.errors import require_company
from contabilizador.mcp_server.schemas import (
    CostCenterItem,
    EffectOut,
    LineItem,
    ProductItem,
    SupplierItem,
    WriteResultOut,
)
from contabilizador.shared.origin import ChangeOrigin

WRITE = ToolAnnotations(
    read_only_hint=False, destructive_hint=True, idempotent_hint=True, open_world_hint=False
)


def register_write_tools(server: FastMCP, services: Services) -> None:
    def write_tool(name: str, description: str):
        return server.tool(name=name, description=description, annotations=WRITE)

    @write_tool("save_products", texts.SAVE_PRODUCTS)
    def save_products(company_id: int, items: list[ProductItem], dry_run: bool) -> WriteResultOut:
        require_company(services, company_id)
        validation.raise_if_invalid(validation.validate_save_products(services, company_id, items))

        def apply() -> None:
            for item in items:
                services.save_product.execute(company_id, item.code, item.name)

        return _out(run_batch(services, company_id, apply, dry_run=dry_run))

    @write_tool("save_cost_centers", texts.SAVE_COST_CENTERS)
    def save_cost_centers(
        company_id: int, items: list[CostCenterItem], dry_run: bool
    ) -> WriteResultOut:
        require_company(services, company_id)
        validation.raise_if_invalid(
            validation.validate_save_cost_centers(services, company_id, items)
        )

        def apply() -> None:
            for item in items:
                services.save_cost_center.execute(company_id, item.code, item.name)

        return _out(run_batch(services, company_id, apply, dry_run=dry_run))

    @write_tool("configure_suppliers", texts.CONFIGURE_SUPPLIERS)
    def configure_suppliers(
        company_id: int, items: list[SupplierItem], dry_run: bool
    ) -> WriteResultOut:
        require_company(services, company_id)
        validation.raise_if_invalid(
            validation.validate_configure_suppliers(services, company_id, items)
        )

        def apply() -> None:
            for item in items:
                services.configure_supplier.execute(
                    company_id,
                    item.nit,
                    item.name,
                    item.product_codes,
                    item.default_product_code,
                    origin=ChangeOrigin.ASSISTANT,
                )

        return _out(run_batch(services, company_id, apply, dry_run=dry_run))

    @write_tool("assign_lines", texts.ASSIGN_LINES)
    def assign_lines(company_id: int, items: list[LineItem], dry_run: bool) -> WriteResultOut:
        require_company(services, company_id)
        validation.raise_if_invalid(validation.validate_assign_lines(services, company_id, items))
        assignments = [
            LineAssignment(
                item.line_id,
                LineMapping(item.product_code.strip(), validation.line_cost_center_code(item)),
            )
            for item in items
        ]

        def apply() -> None:
            services.assign_mapping.execute(
                company_id, assignments, remember=True, origin=ChangeOrigin.ASSISTANT
            )

        return _out(run_batch(services, company_id, apply, dry_run=dry_run))

    @write_tool("set_company_context", texts.SET_COMPANY_CONTEXT)
    def set_company_context(company_id: int, text: str, dry_run: bool) -> WriteResultOut:
        require_company(services, company_id)
        validation.raise_if_invalid(
            validation.validate_set_company_context(services, company_id, text)
        )

        def apply() -> None:
            services.set_company_context.execute(company_id, text)

        return _out(run_batch(services, company_id, apply, dry_run=dry_run))


def _out(result: WriteResult) -> WriteResultOut:
    return WriteResultOut(
        applied=result.applied,
        counts=result.counts,
        effects=[
            EffectOut(
                kind=effect.kind,
                target=effect.target,
                key=effect.key,
                label=effect.label,
                before=effect.before,
                after=effect.after,
            )
            for effect in result.effects
        ],
    )
