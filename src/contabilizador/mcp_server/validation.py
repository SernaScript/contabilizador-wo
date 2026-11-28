"""Checks every item of a write batch before anything is written.

The domain rejects the same things with English messages; validating here first gives
the assistant a Spanish list of every problem in the batch at once.
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from fastmcp.exceptions import ToolError

from contabilizador.companies.application.use_cases import MAX_AI_CONTEXT_CHARS
from contabilizador.composition import Services
from contabilizador.mcp_server import texts
from contabilizador.mcp_server.effects import CONTEXT_KEY, document_label
from contabilizador.mcp_server.schemas import CostCenterItem, LineItem, ProductItem, SupplierItem

MAX_BATCH_ITEMS = 200


@dataclass(frozen=True, slots=True)
class ItemError:
    """``number`` is the 1-based position of the item in the batch."""

    number: int
    key: str
    message: str


def raise_if_invalid(errors: Sequence[ItemError]) -> None:
    if not errors:
        return
    problems = [_problem(error) for error in sorted(errors, key=lambda error: error.number)]
    raise ToolError("\n".join([texts.BATCH_REJECTED, *problems]))


def validate_save_products(
    services: Services, company_id: int, items: Sequence[ProductItem]
) -> list[ItemError]:
    return _validate_code_names(items)


def validate_save_cost_centers(
    services: Services, company_id: int, items: Sequence[CostCenterItem]
) -> list[ItemError]:
    return _validate_code_names(items)


def validate_configure_suppliers(
    services: Services, company_id: int, items: Sequence[SupplierItem]
) -> list[ItemError]:
    _check_size(items)
    catalog = {product.code for product in services.list_products.execute(company_id)}
    keys = [item.nit.strip() for item in items]
    errors = _duplicates(keys)
    for number, (nit, item) in enumerate(zip(keys, items, strict=True), start=1):
        codes = _supplier_product_codes(item)
        default = item.default_product_code.strip()
        if not nit.isdigit():
            errors.append(ItemError(number, nit, texts.NIT_NOT_DIGITS))
        if not codes:
            errors.append(ItemError(number, nit, texts.SUPPLIER_WITHOUT_PRODUCTS))
        elif default not in codes:
            errors.append(ItemError(number, nit, texts.DEFAULT_NOT_LISTED.format(code=default)))
        errors.extend(
            ItemError(number, nit, texts.PRODUCT_NOT_FOUND.format(code=code))
            for code in codes
            if code not in catalog
        )
    return errors


def validate_assign_lines(
    services: Services, company_id: int, items: Sequence[LineItem]
) -> list[ItemError]:
    _check_size(items)
    products = {product.code for product in services.list_products.execute(company_id)}
    cost_centers = {center.code for center in services.list_cost_centers.execute(company_id)}
    keys = [str(item.line_id) for item in items]
    errors = _duplicates(keys)
    for number, (key, item) in enumerate(zip(keys, items, strict=True), start=1):
        invoice = services.invoices.get_by_line(company_id, item.line_id)
        if invoice is None:
            errors.append(ItemError(number, key, texts.LINE_NOT_FOUND))
        elif not invoice.is_editable:
            parsed = invoice.document
            document = document_label(parsed.supplier_prefix, parsed.supplier_number)
            errors.append(
                ItemError(number, key, texts.DOCUMENT_NOT_EDITABLE.format(document=document))
            )
        product = item.product_code.strip()
        if product not in products:
            errors.append(ItemError(number, key, texts.PRODUCT_NOT_FOUND.format(code=product)))
        cost_center = line_cost_center_code(item)
        if cost_center is not None and cost_center not in cost_centers:
            message = texts.COST_CENTER_NOT_FOUND.format(code=cost_center)
            errors.append(ItemError(number, key, message))
    return errors


def validate_set_company_context(services: Services, company_id: int, text: str) -> list[ItemError]:
    # Mismo limite y recorte que SetCompanyContext
    length = len(text.strip())
    if length <= MAX_AI_CONTEXT_CHARS:
        return []
    message = texts.CONTEXT_TOO_LONG.format(count=length, limit=MAX_AI_CONTEXT_CHARS)
    return [ItemError(1, CONTEXT_KEY, message)]


def _supplier_product_codes(item: SupplierItem) -> list[str]:
    """Codes as ``ConfigureSupplier`` keeps them: trimmed, without blanks or repeats."""
    return list(dict.fromkeys(code.strip() for code in item.product_codes if code.strip()))


def line_cost_center_code(item: LineItem) -> str | None:
    """A blank cost center means none."""
    return (item.cost_center_code or "").strip() or None


def _validate_code_names(items: Sequence[ProductItem | CostCenterItem]) -> list[ItemError]:
    _check_size(items)
    keys = [item.code.strip() for item in items]
    errors = _duplicates(keys)
    for number, (code, item) in enumerate(zip(keys, items, strict=True), start=1):
        if not code:
            errors.append(ItemError(number, code, texts.BLANK_CODE))
        if not item.name.strip():
            errors.append(ItemError(number, code, texts.BLANK_NAME))
    return errors


def _check_size(items: Sequence[object]) -> None:
    """A batch-level problem has no item to point at: it is its own error."""
    if not items:
        raise ToolError(texts.EMPTY_BATCH)
    if len(items) > MAX_BATCH_ITEMS:
        raise ToolError(texts.BATCH_TOO_LARGE.format(count=len(items), limit=MAX_BATCH_ITEMS))


def _duplicates(keys: Sequence[str]) -> list[ItemError]:
    repeated = Counter(keys)
    return [
        ItemError(number, key, texts.DUPLICATE_ITEM)
        for number, key in enumerate(keys, start=1)
        if key and repeated[key] > 1
    ]


def _problem(error: ItemError) -> str:
    if not error.key:
        return texts.ITEM_PROBLEM_WITHOUT_KEY.format(number=error.number, message=error.message)
    return texts.ITEM_PROBLEM.format(number=error.number, key=error.key, message=error.message)
