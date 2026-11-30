import re
import sqlite3
from collections.abc import Callable
from typing import Any

import pytest
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from mcp_types import ToolAnnotations
from sqlalchemy import event

from contabilizador.catalog.domain.catalog import Product
from contabilizador.composition import Services
from contabilizador.invoices.domain.mapping import LineMapping
from contabilizador.invoices.domain.status import InvoiceStatus
from contabilizador.mcp_server import batch, validation
from contabilizador.mcp_server.validation import MAX_BATCH_ITEMS
from contabilizador.shared.origin import ChangeOrigin
from tests.mcp_server.support import (
    assign_line,
    call_tool,
    line_id,
    list_tools,
    tool_annotations,
)

WRITE_TOOLS = {
    "save_products",
    "save_cost_centers",
    "configure_suppliers",
    "assign_lines",
    "set_company_context",
}
BATCH_TOOLS = sorted(WRITE_TOOLS - {"set_company_context"})
WRITE = ToolAnnotations(
    read_only_hint=False, destructive_hint=True, idempotent_hint=True, open_world_hint=False
)
APPROVAL = (
    "Solo llámala después de que el usuario aprobó explícitamente esta propuesta exacta en "
    "la conversación. Antes, ejecútala con dry_run=true y muestra el efecto completo."
)
REJECTED = "No se aplicó ningún cambio. Elementos con problemas:"
NOT_WRITTEN = (
    "no se pudo escribir, quizá porque los datos cambiaron después de validar el lote. "
    "Vuelve a ejecutarlo con dry_run=true."
)
MAIN_SUPPLIER = "900123456"  # 7 lineas pendientes; RESMA aparece en FEV-1001 y en NC-125
SUPPLIER_NAME = "COMERCIALIZADORA EJEMPLO S.A.S."
RESMA = "RESMA PAPEL CARTA 75G"

ITEM_FACTORIES: dict[str, Callable[[int], dict[str, Any]]] = {
    "save_products": lambda n: {"code": f"P{n}", "name": "Papel"},
    "save_cost_centers": lambda n: {"code": f"CC{n}", "name": "Ventas"},
    "configure_suppliers": lambda n: {
        "nit": str(900 + n),
        "name": "PROVEEDOR",
        "product_codes": ["P1"],
        "default_product_code": "P1",
    },
    "assign_lines": lambda n: {"line_id": n, "product_code": "P1"},
}


def write(
    server: FastMCP, tool: str, company_id: int, *, dry_run: bool = False, **args: Any
) -> dict[str, Any]:
    return call_tool(server, tool, {"company_id": company_id, "dry_run": dry_run, **args})


def rejection(server: FastMCP, tool: str, company_id: int, **args: Any) -> str:
    with pytest.raises(ToolError) as error:
        write(server, tool, company_id, **args)
    return str(error.value)


def effects_on(out: dict[str, Any], target: str) -> dict[str, dict[str, Any]]:
    return {effect["key"]: effect for effect in out["effects"] if effect["target"] == target}


def pending_lines(server: FastMCP, company_id: int, **filters: Any) -> dict[int, dict[str, Any]]:
    page = call_tool(server, "list_pending_lines", {"company_id": company_id, **filters})
    return {item["line_id"]: item for item in page["items"]}


def cufe_of(services: Services, company_id: int, document_number: str) -> str:
    pending = services.list_pending.execute(company_id)
    return next(
        d.invoice.document.cufe
        for d in pending.documents
        if d.invoice.document.supplier_number == document_number
    )


def catalog(services: Services, company_id: int) -> None:
    services.save_product.execute(company_id, "P1", "Papel")
    services.save_product.execute(company_id, "P2", "Aseo")
    services.save_cost_center.execute(company_id, "CC1", "Administracion")


def test_write_tools_are_published_with_destructive_hints(server: FastMCP) -> None:
    ann = tool_annotations(server)
    assert ann.keys() >= WRITE_TOOLS
    assert all(ann[name] == WRITE for name in WRITE_TOOLS)


def test_write_tool_descriptions_require_approval(server: FastMCP) -> None:
    descriptions = {tool.name: tool.description or "" for tool in list_tools(server)}
    assert all(descriptions[name].endswith(APPROVAL) for name in WRITE_TOOLS)


def test_dry_run_reports_effect_and_writes_nothing(
    server: FastMCP, services: Services, company_id: int
) -> None:
    out = write(
        server,
        "save_products",
        company_id,
        dry_run=True,
        items=[{"code": "P1", "name": "Papel"}],
    )
    assert out["applied"] is False and out["counts"] == {"new": 1}
    assert out["effects"] == [
        {
            "kind": "new",
            "target": "product",
            "key": "P1",
            "label": "Papel",
            "before": None,
            "after": "Papel",
        }
    ]
    assert services.list_products.execute(company_id) == []


def test_apply_writes_and_reports_the_same_effect(
    server: FastMCP, services: Services, company_id: int
) -> None:
    items = [{"code": "P1", "name": "Papel"}]
    preview = write(server, "save_products", company_id, dry_run=True, items=items)

    out = write(server, "save_products", company_id, items=items)

    assert out["applied"] is True
    assert (out["counts"], out["effects"]) == (preview["counts"], preview["effects"])
    products = services.list_products.execute(company_id)
    assert [(product.code, product.name) for product in products] == [("P1", "Papel")]


def test_invalid_item_rejects_whole_batch(
    server: FastMCP, services: Services, company_id: int
) -> None:
    items = [{"code": "P1", "name": "Papel"}, {"code": "P2", "name": "  "}]

    message = rejection(server, "save_products", company_id, items=items)

    assert message == f"{REJECTED}\n- #2 (P2): el nombre está vacío."
    assert services.list_products.execute(company_id) == []


@pytest.mark.parametrize("tool", ["save_products", "save_cost_centers"])
def test_catalog_items_need_code_and_name(server: FastMCP, company_id: int, tool: str) -> None:
    items = [{"code": " ", "name": "Papel"}, {"code": "C2", "name": ""}]

    message = rejection(server, tool, company_id, items=items)

    assert message == f"{REJECTED}\n- #1: el código está vacío.\n- #2 (C2): el nombre está vacío."


def test_duplicate_items_in_a_batch_are_rejected(
    server: FastMCP, services: Services, seeded: int
) -> None:
    services.save_product.execute(seeded, "P1", "Papel")
    resma = line_id(services, seeded, "1001")
    supplier = ITEM_FACTORIES["configure_suppliers"](0) | {"nit": MAIN_SUPPLIER}
    cases = [
        (
            "save_products",
            [{"code": "P1", "name": "Hojas"}, {"code": " P1", "name": "Hojas"}],
            "P1",
        ),
        ("configure_suppliers", [supplier, supplier], MAIN_SUPPLIER),
        ("assign_lines", [{"line_id": resma, "product_code": "P1"}] * 2, str(resma)),
    ]

    for tool, items, key in cases:
        message = rejection(server, tool, seeded, items=items)
        assert message == (
            f"{REJECTED}\n"
            f"- #1 ({key}): aparece más de una vez en el lote.\n"
            f"- #2 ({key}): aparece más de una vez en el lote."
        ), tool

    assert [product.name for product in services.list_products.execute(seeded)] == ["Papel"]
    assert services.list_supplier_configs.execute(seeded) == []
    assert pending_lines(server, seeded)[resma]["source"] == "none"


@pytest.mark.parametrize("tool", sorted(WRITE_TOOLS))
def test_write_tools_reject_unknown_company(server: FastMCP, tool: str) -> None:
    args = (
        {"text": "Compra papelería."}
        if tool == "set_company_context"
        else {"items": [ITEM_FACTORIES[tool](1)]}
    )
    with pytest.raises(ToolError, match=re.escape("La empresa 999 no existe.")):
        write(server, tool, 999, dry_run=True, **args)


@pytest.mark.parametrize("tool", BATCH_TOOLS)
def test_empty_and_oversized_batches_are_rejected(
    server: FastMCP, company_id: int, tool: str
) -> None:
    oversized = [ITEM_FACTORIES[tool](n) for n in range(1, MAX_BATCH_ITEMS + 2)]

    empty = rejection(server, tool, company_id, items=[])
    too_large = rejection(server, tool, company_id, items=oversized)

    assert empty == "No se aplicó ningún cambio: el lote no tiene elementos."
    assert (
        too_large == "No se aplicó ningún cambio: el lote tiene 201 elementos y el máximo es 200."
    )


def test_a_batch_of_200_items_is_accepted(server: FastMCP, company_id: int) -> None:
    items = [ITEM_FACTORIES["save_products"](n) for n in range(1, MAX_BATCH_ITEMS + 1)]

    out = write(server, "save_products", company_id, dry_run=True, items=items)

    assert out["counts"] == {"new": 200}


def test_configure_suppliers_rejects_unknown_product_codes(
    server: FastMCP, services: Services, company_id: int
) -> None:
    services.save_product.execute(company_id, "P1", "Papel")
    item = {
        "nit": MAIN_SUPPLIER,
        "name": SUPPLIER_NAME,
        "product_codes": ["P1", "P9"],
        "default_product_code": "P1",
    }

    message = rejection(server, "configure_suppliers", company_id, items=[item])

    assert (
        message == f"{REJECTED}\n- #1 ({MAIN_SUPPLIER}): el producto P9 no existe en el catálogo."
    )
    assert services.list_supplier_configs.execute(company_id) == []


def test_configure_suppliers_checks_nit_products_and_default(
    server: FastMCP, services: Services, company_id: int
) -> None:
    services.save_product.execute(company_id, "P1", "Papel")
    base = ITEM_FACTORIES["configure_suppliers"](0)
    items = [
        base | {"nit": "900123456-7"},
        base | {"nit": "800", "product_codes": [" "], "default_product_code": ""},
        base | {"nit": "700", "default_product_code": "P2"},
    ]

    message = rejection(server, "configure_suppliers", company_id, items=items)

    assert message == (
        f"{REJECTED}\n"
        "- #1 (900123456-7): el NIT debe tener solo dígitos, sin dígito de verificación.\n"
        "- #2 (800): el proveedor necesita al menos un producto.\n"
        "- #3 (700): el producto por defecto P2 no está en la lista de productos."
    )


def test_configure_suppliers_saves_the_config_as_assistant(
    server: FastMCP, services: Services, seeded: int
) -> None:
    catalog(services, seeded)
    item = {
        "nit": "800987654",
        "name": "SERVICIOS",
        "product_codes": ["P1", "P2"],
        "default_product_code": "P2",
    }

    out = write(server, "configure_suppliers", seeded, items=[item])

    service_line = line_id(services, seeded, "2045")
    assert out["applied"] is True
    assert out["effects"] == [
        {
            "kind": "new",
            "target": "supplier",
            "key": "800987654",
            "label": "SERVICIOS",
            "before": None,
            "after": "SERVICIOS · productos: P1, P2 · por defecto: P2",
        },
        {
            "kind": "new",
            "target": "line",
            "key": str(service_line),
            "label": "SETT-2045 · SERVICIO TECNICO",
            "before": None,
            "after": "producto P2, sin centro de costo",
        },
    ]
    config = services.suppliers.get(seeded, "800987654")
    assert config is not None and config.origin is ChangeOrigin.ASSISTANT
    assert pending_lines(server, seeded)[service_line]["by_assistant"] is True


def test_configure_suppliers_reports_removed_products_and_default_knock_on_lines(
    server: FastMCP, services: Services, seeded: int
) -> None:
    catalog(services, seeded)
    services.configure_supplier.execute(seeded, MAIN_SUPPLIER, SUPPLIER_NAME, ["P1", "P2"], "P1")
    # Las dos RESMA toman el producto de la asignacion y de la memoria, no del defecto
    assign_line(services, seeded, line_id(services, seeded, "1001"), LineMapping("P1", None))
    by_default = {
        line
        for line, item in pending_lines(server, seeded, supplier_nit=MAIN_SUPPLIER).items()
        if item["source"] == "supplier_default"
    }
    item = {
        "nit": MAIN_SUPPLIER,
        "name": SUPPLIER_NAME,
        "product_codes": ["P2"],
        "default_product_code": "P2",
    }

    out = write(server, "configure_suppliers", seeded, dry_run=True, items=[item])

    assert len(by_default) == 5
    assert out["counts"] == {"change": 6, "remove": 1}
    assert [effect for effect in out["effects"] if effect["target"] != "line"] == [
        {
            "kind": "change",
            "target": "supplier",
            "key": MAIN_SUPPLIER,
            "label": SUPPLIER_NAME,
            "before": f"{SUPPLIER_NAME} · productos: P1, P2 · por defecto: P1",
            "after": f"{SUPPLIER_NAME} · productos: P2 · por defecto: P2",
        },
        {
            "kind": "remove",
            "target": "supplier_product",
            "key": f"{MAIN_SUPPLIER}/P1",
            "label": SUPPLIER_NAME,
            "before": "P1 (Papel)",
            "after": None,
        },
    ]
    lines = effects_on(out, "line")
    assert lines.keys() == {str(line) for line in by_default}
    assert {(e["kind"], e["before"], e["after"]) for e in lines.values()} == {
        ("change", "producto P1, sin centro de costo", "producto P2, sin centro de costo")
    }
    config = services.suppliers.get(seeded, MAIN_SUPPLIER)
    assert config is not None and config.product_codes == ("P1", "P2")


def test_assign_lines_reports_memory_knock_on_lines(
    server: FastMCP, services: Services, seeded: int
) -> None:
    catalog(services, seeded)
    resma = line_id(services, seeded, "1001")
    credit_note = line_id(services, seeded, "125")
    item = {"line_id": resma, "product_code": "P1", "cost_center_code": "CC1"}

    out = write(server, "assign_lines", seeded, dry_run=True, items=[item])

    mapped = "producto P1, centro de costo CC1 (Administracion)"
    assert out["counts"] == {"new": 2}
    assert out["effects"] == [
        {
            "kind": "new",
            "target": "line",
            "key": str(resma),
            "label": f"FEV-1001 · {RESMA}",
            "before": None,
            "after": mapped,
        },
        {
            "kind": "new",
            "target": "line",
            "key": str(credit_note),
            "label": f"NC-125 · {RESMA}",
            "before": None,
            "after": mapped,
        },
    ]
    lines = pending_lines(server, seeded)
    assert lines[resma]["source"] == lines[credit_note]["source"] == "none"


def test_assign_lines_overwriting_an_assignment_is_flagged(
    server: FastMCP, services: Services, seeded: int
) -> None:
    catalog(services, seeded)
    resma = line_id(services, seeded, "1001")
    credit_note = line_id(services, seeded, "125")
    assign_line(services, seeded, resma, LineMapping("P1", "CC1"))
    item = {"line_id": resma, "product_code": "P2", "cost_center_code": "CC1"}

    out = write(server, "assign_lines", seeded, dry_run=True, items=[item])

    lines = effects_on(out, "line")
    before = "producto P1, centro de costo CC1 (Administracion)"
    after = "producto P2, centro de costo CC1 (Administracion)"
    assert out["counts"] == {"overwrite_assignment": 1, "change": 1}
    assert (lines[str(resma)]["kind"], lines[str(resma)]["before"], lines[str(resma)]["after"]) == (
        "overwrite_assignment",
        before,
        after,
    )
    # La nota credito solo seguia a la memoria: cambia, pero no pisa una asignacion
    assert lines[str(credit_note)]["kind"] == "change"


def test_assign_lines_marks_lines_as_assistant(
    server: FastMCP, services: Services, seeded: int
) -> None:
    catalog(services, seeded)
    resma = line_id(services, seeded, "1001")
    credit_note = line_id(services, seeded, "125")
    item = {"line_id": resma, "product_code": "P1", "cost_center_code": "CC1"}

    out = write(server, "assign_lines", seeded, items=[item])

    lines = pending_lines(server, seeded)
    assert out["applied"] is True
    assert (lines[resma]["source"], lines[resma]["by_assistant"]) == ("assigned", True)
    assert (lines[credit_note]["source"], lines[credit_note]["by_assistant"]) == ("memory", True)


def test_a_cost_center_edit_in_the_app_keeps_the_assistant_mark_until_the_product_changes(
    server: FastMCP, services: Services, seeded: int
) -> None:
    catalog(services, seeded)
    suppliers = call_tool(server, "list_unconfigured_suppliers", {"company_id": seeded})
    items = [
        {"nit": s["nit"], "name": s["name"], "product_codes": ["P1"], "default_product_code": "P1"}
        for s in suppliers
    ]
    assert write(server, "configure_suppliers", seeded, items=items)["applied"] is True
    lines = list(pending_lines(server, seeded))
    cufes = [d.invoice.document.cufe for d in services.list_pending.execute(seeded).documents]

    # El usuario solo elige el centro de costo en Facturas
    services.assign_document_mapping.execute_lines(seeded, lines, cost_center_code="CC1")

    preview = services.preview_export.execute(seeded, cufes)
    assert len(preview.exportable_cufes) == len(cufes)
    assert preview.assistant_lines == len(lines) == 9
    assert all(line["by_assistant"] for line in pending_lines(server, seeded).values())

    # Elegir el producto, aunque sea el mismo, es la correccion manual que quita la marca
    services.assign_document_mapping.execute_lines(seeded, lines, product_code="P1")

    assert services.preview_export.execute(seeded, cufes).assistant_lines == 0
    assert not any(line["by_assistant"] for line in pending_lines(server, seeded).values())


def test_assign_lines_rejects_exported_document_lines(
    server: FastMCP, services: Services, seeded: int
) -> None:
    catalog(services, seeded)
    resma = line_id(services, seeded, "1001")
    credit_note = line_id(services, seeded, "125")
    service_line = line_id(services, seeded, "2045")
    services.invoices.set_status(
        seeded, [cufe_of(services, seeded, "1001")], InvoiceStatus.EXPORTED
    )
    items = [
        {"line_id": service_line, "product_code": "P1"},
        {"line_id": resma, "product_code": "P1"},
    ]

    message = rejection(server, "assign_lines", seeded, items=items)

    assert message == (
        f"{REJECTED}\n- #2 ({resma}): su documento FEV-1001 ya se exportó y no se puede modificar."
    )
    lines = pending_lines(server, seeded)
    assert lines[service_line]["source"] == lines[credit_note]["source"] == "none"


def test_assign_lines_rejects_unknown_line_product_and_cost_center(
    server: FastMCP, services: Services, seeded: int
) -> None:
    catalog(services, seeded)
    resma = line_id(services, seeded, "1001")
    items = [
        {"line_id": 9999, "product_code": "P1"},
        {"line_id": resma, "product_code": "P9", "cost_center_code": "CC9"},
    ]

    message = rejection(server, "assign_lines", seeded, items=items)

    assert message == (
        f"{REJECTED}\n"
        "- #1 (9999): la línea no existe en esta empresa.\n"
        f"- #2 ({resma}): el producto P9 no existe en el catálogo.\n"
        f"- #2 ({resma}): el centro de costo CC9 no existe en el catálogo."
    )


def test_renaming_a_cost_center_lists_lines_that_use_it(
    server: FastMCP, services: Services, seeded: int
) -> None:
    catalog(services, seeded)
    resma = line_id(services, seeded, "1001")
    credit_note = line_id(services, seeded, "125")
    assign_line(services, seeded, resma, LineMapping("P1", "CC1"))

    out = write(
        server,
        "save_cost_centers",
        seeded,
        dry_run=True,
        items=[{"code": "CC1", "name": "Gerencia"}],
    )

    before = "producto P1, centro de costo CC1 (Administracion)"
    after = "producto P1, centro de costo CC1 (Gerencia)"
    assert out["effects"] == [
        {
            "kind": "change",
            "target": "cost_center",
            "key": "CC1",
            "label": "Gerencia",
            "before": "Administracion",
            "after": "Gerencia",
        },
        # La asignacion sigue siendo P1 / CC1: renombrar no la reemplaza
        {
            "kind": "change",
            "target": "line",
            "key": str(resma),
            "label": f"FEV-1001 · {RESMA}",
            "before": before,
            "after": after,
        },
        {
            "kind": "change",
            "target": "line",
            "key": str(credit_note),
            "label": f"NC-125 · {RESMA}",
            "before": before,
            "after": after,
        },
    ]
    assert [center.name for center in services.list_cost_centers.execute(seeded)] == [
        "Administracion"
    ]


def test_set_company_context_dry_run_and_apply(
    server: FastMCP, services: Services, company_id: int
) -> None:
    effect = {
        "kind": "new",
        "target": "company_context",
        "key": "ai_context",
        "label": "Contexto de la empresa",
        "before": None,
        "after": "Compra papelería.",
    }

    preview = write(
        server, "set_company_context", company_id, dry_run=True, text="Compra papelería."
    )
    saved_after_preview = call_tool(server, "get_company_context", {"company_id": company_id})
    applied = write(server, "set_company_context", company_id, text="Compra papelería.")
    edited = write(server, "set_company_context", company_id, text="Compra aseo.")

    assert preview == {"applied": False, "counts": {"new": 1}, "effects": [effect]}
    assert saved_after_preview["text"] == ""
    assert applied == {"applied": True, "counts": {"new": 1}, "effects": [effect]}
    assert edited["effects"] == [
        effect | {"kind": "change", "before": "Compra papelería.", "after": "Compra aseo."}
    ]
    company = services.companies.get(company_id)
    assert company is not None and company.ai_context == "Compra aseo."


def test_set_company_context_rejects_text_over_the_limit(server: FastMCP, company_id: int) -> None:
    message = rejection(server, "set_company_context", company_id, text="x" * 20_001)

    assert message == (
        f"{REJECTED}\n- #1 (ai_context): el texto tiene 20001 caracteres y el máximo es 20000."
    )


def test_an_error_while_applying_names_the_item_and_rolls_back(
    server: FastMCP, services: Services, company_id: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    save = services.save_product.execute

    def fail_on_p2(company: int, code: str, name: str) -> Product:
        if code == "P2":
            raise ValueError("name is required")  # como el dominio, despues de validar
        return save(company, code, name)

    monkeypatch.setattr(services.save_product, "execute", fail_on_p2)
    items = [{"code": "P1", "name": "Papel"}, {"code": "P2", "name": "Aseo"}]

    message = rejection(server, "save_products", company_id, items=items)

    assert message == f"{REJECTED}\n- #2 (P2): {NOT_WRITTEN}"
    # P1 se escribio dentro de la transaccion y se deshizo con el resto
    assert services.list_products.execute(company_id) == []


def test_assign_lines_names_lines_exported_after_validation(
    server: FastMCP, services: Services, seeded: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    catalog(services, seeded)
    resma = line_id(services, seeded, "1001")
    service_line = line_id(services, seeded, "2045")
    cufe = cufe_of(services, seeded, "1001")
    validate = validation.validate_assign_lines

    def validate_then_export(*args: Any) -> list[validation.ItemError]:
        errors = validate(*args)
        # La app exporta el documento entre la validacion y la escritura
        services.invoices.set_status(seeded, [cufe], InvoiceStatus.EXPORTED)
        return errors

    monkeypatch.setattr(validation, "validate_assign_lines", validate_then_export)
    items = [
        {"line_id": service_line, "product_code": "P1"},
        {"line_id": resma, "product_code": "P1"},
    ]

    message = rejection(server, "assign_lines", seeded, items=items)

    assert message == (
        f"{REJECTED}\n- #2 ({resma}): su documento FEV-1001 ya se exportó y no se puede modificar."
    )
    assert pending_lines(server, seeded)[service_line]["source"] == "none"


def test_assign_lines_names_a_line_missing_at_write_time(
    server: FastMCP, services: Services, seeded: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    catalog(services, seeded)
    service_line = line_id(services, seeded, "2045")
    monkeypatch.setattr(validation, "validate_assign_lines", lambda *_: [])
    items = [
        {"line_id": service_line, "product_code": "P1"},
        {"line_id": 9999, "product_code": "P1"},
    ]

    message = rejection(server, "assign_lines", seeded, items=items)

    assert message == f"{REJECTED}\n- #2 (9999): la línea no existe en esta empresa."
    assert pending_lines(server, seeded)[service_line]["source"] == "none"


def test_an_error_after_applying_is_not_reported_as_a_data_change(
    server: FastMCP, services: Services, company_id: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken_diff(*_: Any) -> list[Any]:
        raise ValueError("bug in the diff")

    monkeypatch.setattr(batch, "diff_snapshots", broken_diff)

    message = rejection(
        server, "save_products", company_id, items=[{"code": "P1", "name": "Papel"}]
    )

    # Un error de programacion queda enmascarado por FastMCP, no disfrazado
    assert message == "Error calling tool 'save_products'"
    assert services.list_products.execute(company_id) == []


@pytest.mark.parametrize("dry_run", [True, False])
def test_a_batch_refuses_to_run_inside_an_open_unit_of_work(
    services: Services, company_id: int, dry_run: bool
) -> None:
    calls: list[bool] = []

    def apply() -> None:
        calls.append(True)
        services.save_product.execute(company_id, "P1", "Papel")

    # Dentro de una transaccion ajena, el ensayo se uniria a ella y la confirmaria al salir
    with services.unit_of_work.transaction(), pytest.raises(batch.NestedBatchError):
        batch.run_batch(services, company_id, apply, dry_run=dry_run)

    assert calls == []
    assert services.list_products.execute(company_id) == []


def _short_busy_timeout(dbapi_connection: Any, _record: Any) -> None:
    dbapi_connection.execute("PRAGMA busy_timeout=50")


def test_a_locked_database_is_a_spanish_tool_error(
    server: FastMCP, services: Services, company_id: int
) -> None:
    # Se espera 50 ms en vez de los 5 s de la app; las conexiones nuevas toman el valor
    event.listen(services.engine, "connect", _short_busy_timeout)
    services.engine.dispose()
    app = sqlite3.connect(services.db_path, isolation_level=None)
    try:
        app.execute("BEGIN IMMEDIATE")  # la app tiene el lock de escritura
        message = rejection(
            server, "save_products", company_id, items=[{"code": "P1", "name": "Papel"}]
        )
    finally:
        app.execute("ROLLBACK")
        app.close()

    assert message == (
        "La base de datos está ocupada por la aplicación. No se aplicó ningún cambio; "
        "intenta de nuevo en unos segundos."
    )
    assert services.list_products.execute(company_id) == []
