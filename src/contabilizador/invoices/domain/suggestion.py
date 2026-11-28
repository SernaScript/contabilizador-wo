"""Product / cost center suggestion for a document line."""

from dataclasses import dataclass
from enum import StrEnum

from contabilizador.invoices.domain.mapping import LineMapping
from contabilizador.shared.origin import ChangeOrigin


class MappingSource(StrEnum):
    """Where the effective mapping of a line comes from."""

    ASSIGNED = "assigned"
    MEMORY = "memory"
    SUPPLIER_DEFAULT = "supplier_default"
    NONE = "none"


@dataclass(frozen=True, slots=True)
class MappingSuggestion:
    mapping: LineMapping | None
    source: MappingSource
    # Alguno de los registros que aportaron el mapeo lo escribio el asistente
    by_assistant: bool = False


def suggest_mapping(
    *,
    assigned: LineMapping | None,
    remembered: LineMapping | None,
    supplier_default_product: str | None,
    supplier_default_origin: ChangeOrigin = ChangeOrigin.USER,
) -> MappingSuggestion:
    """Priority: explicit assignment > mapping memory > supplier default product.

    An assignment without product (only the cost center was chosen) keeps its cost
    center and still takes the product from memory / supplier default.

    ``by_assistant``: some record that contributed to the mapping came from the assistant.
    """
    if assigned is not None and assigned.product_code:
        return MappingSuggestion(assigned, MappingSource.ASSIGNED, _by_assistant(assigned))
    fallback = _suggest_unassigned(remembered, supplier_default_product, supplier_default_origin)
    if assigned is None or not assigned.cost_center_code:
        return fallback
    product = fallback.mapping.product_code if fallback.mapping else ""
    return MappingSuggestion(
        LineMapping(product, assigned.cost_center_code),
        MappingSource.ASSIGNED,
        _by_assistant(assigned) or fallback.by_assistant,
    )


def _by_assistant(mapping: LineMapping) -> bool:
    return mapping.origin is ChangeOrigin.ASSISTANT


def _suggest_unassigned(
    remembered: LineMapping | None,
    supplier_default_product: str | None,
    supplier_default_origin: ChangeOrigin,
) -> MappingSuggestion:
    if remembered is not None and remembered.product_code:
        return MappingSuggestion(remembered, MappingSource.MEMORY, _by_assistant(remembered))
    if supplier_default_product is not None:
        # El producto por defecto del proveedor no trae centro de costo
        return MappingSuggestion(
            LineMapping(supplier_default_product, None),
            MappingSource.SUPPLIER_DEFAULT,
            supplier_default_origin is ChangeOrigin.ASSISTANT,
        )
    return MappingSuggestion(None, MappingSource.NONE)
