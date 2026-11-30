import re
from pathlib import Path
from typing import Any

import pytest
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from mcp_types import ToolAnnotations

from contabilizador.composition import Services
from contabilizador.invoices.domain.mapping import LineMapping
from contabilizador.shared import strings
from contabilizador.shared.origin import ChangeOrigin
from tests.mcp_server.conftest import COMPANY_NAME
from tests.mcp_server.support import assign_line, call_tool, line_id, tool_annotations

READ_TOOLS = {
    "list_companies",
    "get_company_context",
    "list_products",
    "list_cost_centers",
    "list_supplier_configs",
    "list_unconfigured_suppliers",
    "list_pending_lines",
}
COMPANY_TOOLS = sorted(READ_TOOLS - {"list_companies"})
READ_ONLY = ToolAnnotations(
    read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False
)
MAIN_SUPPLIER = "900123456"  # 4 documentos, 7 lineas, 6 descripciones distintas


def test_read_tools_are_published_with_read_only_hints(server: FastMCP) -> None:
    ann = tool_annotations(server)
    assert ann.keys() >= READ_TOOLS
    assert all(ann[name] == READ_ONLY for name in READ_TOOLS)


def test_list_companies_returns_id_and_name(server: FastMCP, company_id: int) -> None:
    out = call_tool(server, "list_companies", {})
    assert out == [{"id": company_id, "name": COMPANY_NAME}]


def test_get_company_context_returns_outline_when_empty(server: FastMCP, company_id: int) -> None:
    out = call_tool(server, "get_company_context", {"company_id": company_id})
    assert out == {"text": "", "outline": strings.COMPANY_AI_CONTEXT_OUTLINE}


def test_get_company_context_returns_the_saved_text(
    server: FastMCP, services: Services, company_id: int
) -> None:
    services.set_company_context.execute(company_id, "Compra papeleria para la oficina.")
    out = call_tool(server, "get_company_context", {"company_id": company_id})
    assert out == {
        "text": "Compra papeleria para la oficina.",
        "outline": strings.COMPANY_AI_CONTEXT_OUTLINE,
    }


@pytest.mark.parametrize("tool", COMPANY_TOOLS)
def test_unknown_company_is_a_spanish_tool_error(server: FastMCP, tool: str) -> None:
    with pytest.raises(ToolError, match=re.escape("La empresa 999 no existe.")):
        call_tool(server, tool, {"company_id": 999})


def test_catalog_tools_return_code_and_name(
    server: FastMCP, services: Services, company_id: int
) -> None:
    services.save_product.execute(company_id, "P-1", "Papeleria")
    services.save_cost_center.execute(company_id, "CC-1", "Administracion")

    products = call_tool(server, "list_products", {"company_id": company_id})
    cost_centers = call_tool(server, "list_cost_centers", {"company_id": company_id})

    assert products == [{"code": "P-1", "name": "Papeleria"}]
    assert cost_centers == [{"code": "CC-1", "name": "Administracion"}]


def test_list_supplier_configs_returns_products_and_default(
    server: FastMCP, services: Services, company_id: int
) -> None:
    services.save_product.execute(company_id, "P-1", "Papeleria")
    services.save_product.execute(company_id, "P-2", "Aseo")
    services.configure_supplier.execute(
        company_id, MAIN_SUPPLIER, "COMERCIAL", ["P-1", "P-2"], "P-2"
    )

    out = call_tool(server, "list_supplier_configs", {"company_id": company_id})

    assert out == [
        {
            "nit": MAIN_SUPPLIER,
            "name": "COMERCIAL",
            "product_codes": ["P-1", "P-2"],
            "default_product_code": "P-2",
        }
    ]


def _pending_lines(server: FastMCP, company_id: int, **filters: Any) -> dict[str, Any]:
    return call_tool(server, "list_pending_lines", {"company_id": company_id, **filters})


def test_list_pending_lines_paginates_and_filters_by_supplier(server: FastMCP, seeded: int) -> None:
    everything = _pending_lines(server, seeded)
    assert (everything["total"], everything["offset"], everything["limit"]) == (9, 0, 100)
    assert len(everything["items"]) == 9

    main_ids = [i["line_id"] for i in everything["items"] if i["supplier_nit"] == MAIN_SUPPLIER]
    page = _pending_lines(server, seeded, supplier_nit=MAIN_SUPPLIER, offset=2, limit=3)
    assert (page["total"], page["offset"], page["limit"]) == (7, 2, 3)
    assert [item["line_id"] for item in page["items"]] == main_ids[2:5]

    resma = next(i for i in everything["items"] if i["document"] == "FEV-1001")
    assert isinstance(resma.pop("line_id"), int)
    assert resma == {
        "document": "FEV-1001",
        "supplier_nit": MAIN_SUPPLIER,
        "supplier_name": "COMERCIALIZADORA EJEMPLO S.A.S.",
        "issue_date": "2026-08-31",
        "description": "RESMA PAPEL CARTA 75G",
        "quantity": "3.00",
        "line_total": "30000.00",
        "tax_percent": "19.00",
        "product_code": None,
        "cost_center_code": None,
        "source": "none",
        "by_assistant": False,
    }


def test_list_pending_lines_limit_is_at_most_200(server: FastMCP, seeded: int) -> None:
    assert _pending_lines(server, seeded, limit=200)["limit"] == 200
    with pytest.raises(ToolError):
        _pending_lines(server, seeded, limit=201)


def test_list_pending_lines_shows_effective_mapping_and_filters_unmapped(
    server: FastMCP, services: Services, seeded: int
) -> None:
    services.save_product.execute(seeded, "P-1", "Papeleria")
    services.save_cost_center.execute(seeded, "CC-1", "Administracion")
    # Producto por defecto del proveedor: la linea sigue sin centro de costo
    services.configure_supplier.execute(seeded, "800987654", "SERVICIOS", ["P-1"], "P-1")
    resma = line_id(services, seeded, "1001")
    assign_line(services, seeded, resma, LineMapping("P-1", "CC-1"), origin=ChangeOrigin.ASSISTANT)

    lines = {i["line_id"]: i for i in _pending_lines(server, seeded)["items"]}
    unmapped = _pending_lines(server, seeded, only_unmapped=True)

    def effective(item: dict[str, Any]) -> tuple[Any, ...]:
        keys = ("product_code", "cost_center_code", "source", "by_assistant")
        return tuple(item[key] for key in keys)

    assert effective(lines[resma]) == ("P-1", "CC-1", "assigned", True)
    # La nota credito de la misma resma toma el mapeo de la memoria
    credit_note = next(i for i in lines.values() if i["document"] == "NC-125")
    assert effective(credit_note) == ("P-1", "CC-1", "memory", True)
    service = next(i for i in lines.values() if i["supplier_nit"] == "800987654")
    assert effective(service) == ("P-1", None, "supplier_default", False)
    assert unmapped["total"] == 7
    unmapped_ids = {item["line_id"] for item in unmapped["items"]}
    assert resma not in unmapped_ids
    assert credit_note["line_id"] not in unmapped_ids
    assert service["line_id"] in unmapped_ids


def test_list_unconfigured_suppliers_includes_sample_descriptions(
    server: FastMCP, services: Services, seeded: int, xml_fixtures_dir: Path, tmp_path: Path
) -> None:
    # Copia de FEV-1001 con otro CUFE: repite RESMA y TONER antes de llegar a 5 muestras
    original = (xml_fixtures_dir / "invoice_plain.xml").read_text(encoding="utf-8")
    cufe = re.search(r"<cbc:UUID[^>]*>(\w+)</cbc:UUID>", original)
    assert cufe is not None
    copy_dir = tmp_path / "copia"
    copy_dir.mkdir()
    (copy_dir / "copy.xml").write_text(original.replace(cufe[1], "f" * 96), encoding="utf-8")
    services.import_invoices.execute(seeded, [copy_dir])

    out = call_tool(server, "list_unconfigured_suppliers", {"company_id": seeded})

    by_nit = {supplier["nit"]: supplier for supplier in out}
    assert by_nit.keys() == {MAIN_SUPPLIER, "1017000111", "800987654"}
    assert by_nit["800987654"] == {
        "nit": "800987654",
        "name": "SERVICIOS TECNICOS DEMO LTDA",
        "sample_descriptions": ["SERVICIO TECNICO"],
    }
    assert by_nit[MAIN_SUPPLIER]["sample_descriptions"] == [
        "RESMA PAPEL CARTA 75G",
        "TONER IMPRESORA LASER",
        "SILLA ERGONOMICA OFICINA",
        "PORTATIL 14 PULGADAS",
        "CAFE MOLIDO 500G",
    ]


def test_instructions_state_the_core_rules(server: FastMCP) -> None:
    instructions = server.instructions or ""
    assert (
        "Nunca escribas datos sin un sí explícito del usuario a una propuesta que le mostraste."
        in instructions
    )
    assert "Nunca inventes códigos de producto ni de centro de costo." in instructions
    assert "get_company_context" in instructions
    assert "dry_run=true" in instructions
