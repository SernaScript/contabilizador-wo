from dataclasses import replace

import pytest

from contabilizador.mcp_server.effects import (
    Effect,
    EffectTarget,
    LineState,
    Snapshot,
    diff_snapshots,
)
from contabilizador.suppliers.domain.supplier_config import SupplierConfig

EMPTY = Snapshot(products={}, cost_centers={}, suppliers={}, lines={}, ai_context="")
LABEL = "FEV-1001 · RESMA PAPEL CARTA 75G"
NIT = "900123456"
SUPPLIER = "COMERCIAL"


def supplier(codes: tuple[str, ...], default: str, name: str = SUPPLIER) -> SupplierConfig:
    return SupplierConfig(
        company_id=1, nit=NIT, name=name, product_codes=codes, default_product_code=default
    )


def line(
    product: str | None,
    cost_center: str | None = None,
    cost_center_name: str = "",
    *,
    assigned: bool = False,
) -> LineState:
    return LineState(product, cost_center, cost_center_name, assigned, LABEL)


def test_unchanged_snapshots_have_no_effects() -> None:
    snapshot = replace(
        EMPTY,
        products={"P1": "Papel"},
        suppliers={NIT: supplier(("P1",), "P1")},
        lines={6: line("P1", "CC1", "Ventas", assigned=True)},
        ai_context="Compra papelería.",
    )
    assert diff_snapshots(snapshot, snapshot) == []


@pytest.mark.parametrize(
    ("field", "target"), [("products", "product"), ("cost_centers", "cost_center")]
)
def test_catalog_entry_absent_before_is_new(field: str, target: EffectTarget) -> None:
    after = replace(EMPTY, **{field: {"C1": "Papel"}})
    assert diff_snapshots(EMPTY, after) == [Effect("new", target, "C1", "Papel", None, "Papel")]


@pytest.mark.parametrize(
    ("field", "target"), [("products", "product"), ("cost_centers", "cost_center")]
)
def test_catalog_entry_renamed_is_a_change(field: str, target: EffectTarget) -> None:
    before = replace(EMPTY, **{field: {"C1": "Papel"}})
    after = replace(EMPTY, **{field: {"C1": "Papelería"}})
    assert diff_snapshots(before, after) == [
        Effect("change", target, "C1", "Papelería", "Papel", "Papelería")
    ]


def test_supplier_absent_before_is_new() -> None:
    after = replace(EMPTY, suppliers={NIT: supplier(("P1", "P2"), "P1")})
    assert diff_snapshots(EMPTY, after) == [
        Effect(
            "new",
            "supplier",
            NIT,
            SUPPLIER,
            None,
            f"{SUPPLIER} · productos: P1, P2 · por defecto: P1",
        )
    ]


@pytest.mark.parametrize(
    ("changed", "text"),
    [
        (
            supplier(("P1", "P2"), "P1", name="COMERCIAL SAS"),
            "COMERCIAL SAS · productos: P1, P2 · por defecto: P1",
        ),
        (supplier(("P1", "P2"), "P2"), f"{SUPPLIER} · productos: P1, P2 · por defecto: P2"),
    ],
    ids=["name", "default"],
)
def test_supplier_name_or_default_differing_is_a_change(changed: SupplierConfig, text: str) -> None:
    before = replace(EMPTY, suppliers={NIT: supplier(("P1", "P2"), "P1")})
    after = replace(EMPTY, suppliers={NIT: changed})
    assert diff_snapshots(before, after) == [
        Effect(
            "change",
            "supplier",
            NIT,
            changed.name,
            f"{SUPPLIER} · productos: P1, P2 · por defecto: P1",
            text,
        )
    ]


def test_product_dropped_from_a_supplier_is_a_remove() -> None:
    catalog = {"P1": "Papel", "P2": "Aseo"}
    before = replace(EMPTY, products=catalog, suppliers={NIT: supplier(("P1", "P2"), "P2")})
    after = replace(EMPTY, products=catalog, suppliers={NIT: supplier(("P2",), "P2")})
    assert diff_snapshots(before, after) == [
        Effect("remove", "supplier_product", f"{NIT}/P1", SUPPLIER, "P1 (Papel)", None)
    ]


def test_product_added_to_an_existing_supplier_is_new() -> None:
    catalog = {"P1": "Papel", "P2": "Aseo"}
    before = replace(EMPTY, products=catalog, suppliers={NIT: supplier(("P1",), "P1")})
    after = replace(EMPTY, products=catalog, suppliers={NIT: supplier(("P1", "P2"), "P1")})
    assert diff_snapshots(before, after) == [
        Effect("new", "supplier_product", f"{NIT}/P2", SUPPLIER, None, "P2 (Aseo)")
    ]


def test_line_without_mapping_before_is_new() -> None:
    before = replace(EMPTY, lines={6: line(None)})
    after = replace(EMPTY, lines={6: line("P1", "CC1", "Ventas", assigned=True)})
    assert diff_snapshots(before, after) == [
        Effect("new", "line", "6", LABEL, None, "producto P1, centro de costo CC1 (Ventas)")
    ]


def test_assigned_line_that_differs_is_an_overwrite() -> None:
    before = replace(EMPTY, lines={6: line("P1", "CC1", "Ventas", assigned=True)})
    after = replace(EMPTY, lines={6: line("P2", None, assigned=True)})
    assert diff_snapshots(before, after) == [
        Effect(
            "overwrite_assignment",
            "line",
            "6",
            LABEL,
            "producto P1, centro de costo CC1 (Ventas)",
            "producto P2, sin centro de costo",
        )
    ]


def test_suggested_line_that_differs_is_a_change() -> None:
    before = replace(EMPTY, lines={6: line("P1")})
    after = replace(EMPTY, lines={6: line("P2")})
    assert diff_snapshots(before, after) == [
        Effect(
            "change",
            "line",
            "6",
            LABEL,
            "producto P1, sin centro de costo",
            "producto P2, sin centro de costo",
        )
    ]


def test_line_whose_cost_center_name_differs_is_reported() -> None:
    # Renombrar el centro de costo cambia el texto que se exporta para la linea
    before = replace(EMPTY, lines={6: line("P1", "CC1", "Ventas")})
    after = replace(EMPTY, lines={6: line("P1", "CC1", "Comercial")})
    assert diff_snapshots(before, after) == [
        Effect(
            "change",
            "line",
            "6",
            LABEL,
            "producto P1, centro de costo CC1 (Ventas)",
            "producto P1, centro de costo CC1 (Comercial)",
        )
    ]


def test_assigned_line_whose_cost_center_is_renamed_is_a_change() -> None:
    # Misma asignacion (P1 / CC1): solo cambia el nombre exportado, no se reemplaza
    before = replace(EMPTY, lines={6: line("P1", "CC1", "Ventas", assigned=True)})
    after = replace(EMPTY, lines={6: line("P1", "CC1", "Comercial", assigned=True)})
    assert diff_snapshots(before, after) == [
        Effect(
            "change",
            "line",
            "6",
            LABEL,
            "producto P1, centro de costo CC1 (Ventas)",
            "producto P1, centro de costo CC1 (Comercial)",
        )
    ]


def test_context_written_from_empty_is_new() -> None:
    after = replace(EMPTY, ai_context="Compra papelería.")
    assert diff_snapshots(EMPTY, after) == [
        Effect(
            "new",
            "company_context",
            "ai_context",
            "Contexto de la empresa",
            None,
            "Compra papelería.",
        )
    ]


def test_context_edited_is_a_change() -> None:
    before = replace(EMPTY, ai_context="Compra papelería.")
    after = replace(EMPTY, ai_context="Compra aseo.")
    assert diff_snapshots(before, after) == [
        Effect(
            "change",
            "company_context",
            "ai_context",
            "Contexto de la empresa",
            "Compra papelería.",
            "Compra aseo.",
        )
    ]
