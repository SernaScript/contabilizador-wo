"""Read-only tools: what the assistant needs before proposing any change."""

from typing import Annotated

from fastmcp import FastMCP
from mcp_types import ToolAnnotations
from pydantic import Field

from contabilizador.composition import Services
from contabilizador.invoices.application.list_pending_documents import (
    PendingDocument,
    PendingDocuments,
    PendingLine,
)
from contabilizador.mcp_server import texts
from contabilizador.mcp_server.errors import require_company
from contabilizador.mcp_server.schemas import (
    CodeNameOut,
    CompanyOut,
    ContextOut,
    PendingLineOut,
    PendingLinesPage,
    SupplierConfigOut,
    UnconfiguredSupplierOut,
)
from contabilizador.shared import strings

READ_ONLY = ToolAnnotations(
    read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False
)
DEFAULT_PAGE_SIZE = 100
MAX_PAGE_SIZE = 200
MAX_SAMPLE_DESCRIPTIONS = 5


def register_read_tools(server: FastMCP, services: Services) -> None:
    def read_tool(name: str, description: str):
        return server.tool(name=name, description=description, annotations=READ_ONLY)

    @read_tool("list_companies", texts.LIST_COMPANIES)
    def list_companies() -> list[CompanyOut]:
        return [
            CompanyOut(id=company.id, name=company.name)
            for company in services.list_companies.execute()
            if company.id is not None
        ]

    @read_tool("get_company_context", texts.GET_COMPANY_CONTEXT)
    def get_company_context(company_id: int) -> ContextOut:
        company = require_company(services, company_id)
        return ContextOut(text=company.ai_context, outline=strings.COMPANY_AI_CONTEXT_OUTLINE)

    @read_tool("list_products", texts.LIST_PRODUCTS)
    def list_products(company_id: int) -> list[CodeNameOut]:
        require_company(services, company_id)
        return [
            CodeNameOut(code=product.code, name=product.name)
            for product in services.list_products.execute(company_id)
        ]

    @read_tool("list_cost_centers", texts.LIST_COST_CENTERS)
    def list_cost_centers(company_id: int) -> list[CodeNameOut]:
        require_company(services, company_id)
        return [
            CodeNameOut(code=center.code, name=center.name)
            for center in services.list_cost_centers.execute(company_id)
        ]

    @read_tool("list_supplier_configs", texts.LIST_SUPPLIER_CONFIGS)
    def list_supplier_configs(company_id: int) -> list[SupplierConfigOut]:
        require_company(services, company_id)
        return [
            SupplierConfigOut(
                nit=config.nit,
                name=config.name,
                product_codes=list(config.product_codes),
                default_product_code=config.default_product_code,
            )
            for config in services.list_supplier_configs.execute(company_id)
        ]

    @read_tool("list_unconfigured_suppliers", texts.LIST_UNCONFIGURED_SUPPLIERS)
    def list_unconfigured_suppliers(company_id: int) -> list[UnconfiguredSupplierOut]:
        require_company(services, company_id)
        return _unconfigured_suppliers(services.list_pending.execute(company_id))

    @read_tool("list_pending_lines", texts.LIST_PENDING_LINES)
    def list_pending_lines(
        company_id: int,
        supplier_nit: str | None = None,
        only_unmapped: bool = False,
        offset: Annotated[int, Field(ge=0)] = 0,
        limit: Annotated[int, Field(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
    ) -> PendingLinesPage:
        require_company(services, company_id)
        pending = services.list_pending.execute(company_id)
        lines = [
            _pending_line(document, line)
            for document in pending.documents
            if supplier_nit is None or document.invoice.document.supplier_nit == supplier_nit
            for line in document.lines
            if not only_unmapped or _is_unmapped(line)
        ]
        return PendingLinesPage(
            items=lines[offset : offset + limit], total=len(lines), offset=offset, limit=limit
        )


def _unconfigured_suppliers(pending: PendingDocuments) -> list[UnconfiguredSupplierOut]:
    # dict como conjunto ordenado: descripciones distintas en orden de documento
    samples: dict[str, dict[str, None]] = {s.nit: {} for s in pending.unconfigured_suppliers}
    for document in pending.documents:
        seen = samples.get(document.invoice.document.supplier_nit)
        if seen is None:
            continue
        for line in document.lines:
            if len(seen) < MAX_SAMPLE_DESCRIPTIONS:
                seen.setdefault(line.stored.line.description, None)
    return [
        UnconfiguredSupplierOut(
            nit=supplier.nit, name=supplier.name, sample_descriptions=list(samples[supplier.nit])
        )
        for supplier in pending.unconfigured_suppliers
    ]


def _is_unmapped(line: PendingLine) -> bool:
    # Igual que la exportacion: sin producto o sin centro de costo la linea no sale
    mapping = line.mapping
    return mapping is None or not mapping.product_code or not mapping.cost_center_code


def _pending_line(document: PendingDocument, line: PendingLine) -> PendingLineOut:
    parsed = document.invoice.document
    values = line.stored.line
    mapping = line.mapping
    return PendingLineOut(
        line_id=line.stored.id,
        document=_document_label(parsed.supplier_prefix, parsed.supplier_number),
        supplier_nit=parsed.supplier_nit,
        supplier_name=parsed.supplier_name,
        issue_date=parsed.issue_date,
        description=values.description,
        quantity=str(values.quantity),
        line_total=str(values.line_extension_amount),
        tax_percent=str(values.tax_percent),
        product_code=(mapping.product_code or None) if mapping else None,
        cost_center_code=(mapping.cost_center_code or None) if mapping else None,
        source=line.suggestion.source,
        by_assistant=line.suggestion.by_assistant,
    )


def _document_label(prefix: str, number: str) -> str:
    # Mismo formato que la app (ui.formatting.document_label), sin depender del paquete ui
    return f"{prefix}-{number}" if prefix else number
