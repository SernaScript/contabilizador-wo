"""Before → after effects of a write: what the user must see before approving it.

A write is compared through two snapshots of everything it can touch, so knock-on
changes appear too: lines that follow the mapping memory or the supplier default, and
lines whose exported cost center name changes with a rename.
"""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Literal

from contabilizador.composition import Services
from contabilizador.invoices.application.list_pending_documents import (
    PendingDocument,
    PendingLine,
)
from contabilizador.invoices.domain.suggestion import MappingSource
from contabilizador.mcp_server import texts
from contabilizador.suppliers.domain.supplier_config import SupplierConfig

EffectKind = Literal["new", "change", "remove", "overwrite_assignment"]
EffectTarget = Literal[
    "product", "cost_center", "supplier", "supplier_product", "line", "company_context"
]
CONTEXT_KEY = "ai_context"


@dataclass(frozen=True, slots=True)
class Effect:
    kind: EffectKind
    target: EffectTarget
    key: str
    label: str
    before: str | None
    after: str | None


@dataclass(frozen=True, slots=True)
class LineState:
    """Effective mapping of a pending line; ``assigned``: it comes from an explicit
    assignment (not memory nor supplier default)."""

    product_code: str | None
    cost_center_code: str | None
    cost_center_name: str
    assigned: bool
    label: str


@dataclass(frozen=True, slots=True)
class Snapshot:
    products: dict[str, str]
    cost_centers: dict[str, str]
    suppliers: dict[str, SupplierConfig]
    lines: dict[int, LineState]
    ai_context: str


def take_snapshot(services: Services, company_id: int) -> Snapshot:
    products = {p.code: p.name for p in services.list_products.execute(company_id)}
    cost_centers = {c.code: c.name for c in services.list_cost_centers.execute(company_id)}
    suppliers = {s.nit: s for s in services.list_supplier_configs.execute(company_id)}
    company = services.companies.get(company_id)
    pending = services.list_pending.execute(company_id)
    lines = {
        line.stored.id: _line_state(document, line, cost_centers)
        for document in pending.documents
        for line in document.lines
    }
    return Snapshot(
        products=products,
        cost_centers=cost_centers,
        suppliers=suppliers,
        lines=lines,
        ai_context=company.ai_context if company else "",
    )


def document_label(prefix: str, number: str) -> str:
    # Mismo formato que la app (ui.formatting.document_label), sin depender del paquete ui
    return f"{prefix}-{number}" if prefix else number


def diff_snapshots(before: Snapshot, after: Snapshot) -> list[Effect]:
    """Effects in a stable order: catalog, suppliers, lines, context."""
    return [
        *_catalog_effects("product", before.products, after.products),
        *_catalog_effects("cost_center", before.cost_centers, after.cost_centers),
        *_supplier_effects(before, after),
        *_line_effects(before.lines, after.lines),
        *_context_effects(before.ai_context, after.ai_context),
    ]


def _line_state(
    document: PendingDocument, line: PendingLine, cost_centers: Mapping[str, str]
) -> LineState:
    mapping = line.mapping
    product = (mapping.product_code or None) if mapping else None
    cost_center = (mapping.cost_center_code or None) if mapping else None
    parsed = document.invoice.document
    return LineState(
        product_code=product,
        cost_center_code=cost_center,
        cost_center_name=cost_centers.get(cost_center, "") if cost_center else "",
        assigned=line.suggestion.source is MappingSource.ASSIGNED,
        label=texts.LINE_LABEL.format(
            document=document_label(parsed.supplier_prefix, parsed.supplier_number),
            description=line.stored.line.description,
        ),
    )


def _catalog_effects(
    target: EffectTarget, before: Mapping[str, str], after: Mapping[str, str]
) -> Iterator[Effect]:
    for code, name in after.items():
        old = before.get(code)
        if old is None:
            yield Effect("new", target, code, name, None, name)
        elif old != name:
            yield Effect("change", target, code, name, old, name)


def _supplier_effects(before: Snapshot, after: Snapshot) -> Iterator[Effect]:
    for nit, config in after.suppliers.items():
        old = before.suppliers.get(nit)
        if old is None:
            yield Effect("new", "supplier", nit, config.name, None, _supplier_text(config))
            continue
        if (old.name, old.default_product_code) != (config.name, config.default_product_code):
            yield Effect(
                "change",
                "supplier",
                nit,
                config.name,
                _supplier_text(old),
                _supplier_text(config),
            )
        for code in old.product_codes:
            if code not in config.product_codes:
                text = _product_text(code, before.products)
                yield Effect("remove", "supplier_product", f"{nit}/{code}", config.name, text, None)
        for code in config.product_codes:
            if code not in old.product_codes:
                text = _product_text(code, after.products)
                yield Effect("new", "supplier_product", f"{nit}/{code}", config.name, None, text)


def _line_effects(
    before: Mapping[int, LineState], after: Mapping[int, LineState]
) -> Iterator[Effect]:
    # Las escrituras no agregan ni quitan lineas pendientes: solo se comparan las que siguen
    for line_id, state in after.items():
        old = before.get(line_id)
        if old is None or _exported_values(old) == _exported_values(state):
            continue
        if not _has_mapping(old):
            kind: EffectKind = "new"
        elif old.assigned and _codes(old) != _codes(state):
            # Recibe otra asignacion; un renombre del centro de costo es solo un cambio
            kind = "overwrite_assignment"
        else:
            kind = "change"
        yield Effect(kind, "line", str(line_id), state.label, _line_text(old), _line_text(state))


def _context_effects(before: str, after: str) -> Iterator[Effect]:
    if before == after:
        return
    kind: EffectKind = "new" if before == "" else "change"
    yield Effect(kind, "company_context", CONTEXT_KEY, texts.CONTEXT_LABEL, before or None, after)


def _exported_values(state: LineState) -> tuple[str | None, str | None, str]:
    # El centro de costo se exporta por nombre: renombrarlo cambia la linea
    return (state.product_code, state.cost_center_code, state.cost_center_name)


def _codes(state: LineState) -> tuple[str | None, str | None]:
    return (state.product_code, state.cost_center_code)


def _has_mapping(state: LineState) -> bool:
    return state.product_code is not None or state.cost_center_code is not None


def _line_text(state: LineState) -> str | None:
    if not _has_mapping(state):
        return None
    product = (
        texts.LINE_PRODUCT.format(code=state.product_code)
        if state.product_code
        else texts.LINE_NO_PRODUCT
    )
    if state.cost_center_code is None:
        cost_center = texts.LINE_NO_COST_CENTER
    else:
        code = state.cost_center_code
        if state.cost_center_name:
            code = texts.CODE_WITH_NAME.format(code=code, name=state.cost_center_name)
        cost_center = texts.LINE_COST_CENTER.format(code=code)
    return f"{product}, {cost_center}"


def _supplier_text(config: SupplierConfig) -> str:
    return texts.SUPPLIER_STATE.format(
        name=config.name,
        codes=", ".join(config.product_codes),
        default=config.default_product_code,
    )


def _product_text(code: str, products: Mapping[str, str]) -> str:
    name = products.get(code)
    return texts.CODE_WITH_NAME.format(code=code, name=name) if name else code
