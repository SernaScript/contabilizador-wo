"""Tool inputs and outputs. Decimals travel as text so no precision is lost on the way."""

from datetime import date

from pydantic import BaseModel

from contabilizador.invoices.domain.suggestion import MappingSource
from contabilizador.mcp_server.effects import EffectKind, EffectTarget


class CompanyOut(BaseModel):
    id: int
    name: str


class ContextOut(BaseModel):
    text: str
    outline: str


class CodeNameOut(BaseModel):
    code: str
    name: str


class SupplierConfigOut(BaseModel):
    nit: str
    name: str
    product_codes: list[str]
    default_product_code: str


class UnconfiguredSupplierOut(BaseModel):
    nit: str
    name: str
    sample_descriptions: list[str]


class PendingLineOut(BaseModel):
    line_id: int
    document: str
    supplier_nit: str
    supplier_name: str
    issue_date: date
    description: str
    quantity: str
    line_total: str
    tax_percent: str
    product_code: str | None
    cost_center_code: str | None
    source: MappingSource
    by_assistant: bool


class PendingLinesPage(BaseModel):
    items: list[PendingLineOut]
    total: int
    offset: int
    limit: int


class ProductItem(BaseModel):
    code: str
    name: str


class CostCenterItem(BaseModel):
    code: str
    name: str


class SupplierItem(BaseModel):
    nit: str
    name: str
    product_codes: list[str]
    default_product_code: str


class LineItem(BaseModel):
    line_id: int
    product_code: str
    cost_center_code: str | None = None


class EffectOut(BaseModel):
    kind: EffectKind
    target: EffectTarget
    key: str
    label: str
    before: str | None
    after: str | None


class WriteResultOut(BaseModel):
    applied: bool
    counts: dict[EffectKind, int]
    effects: list[EffectOut]
