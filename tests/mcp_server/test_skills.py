import re

from fastmcp import FastMCP

from contabilizador.mcp_server.server import SKILLS_DIR
from tests.mcp_server.support import list_skills, read_skills

DESCRIPTIONS = {
    "levantar-contexto-empresa": (
        "Entrevista al usuario para redactar o mejorar el contexto de su "
        "empresa (actividad, compras, centros de costo, reglas y excepciones) y"
        " lo guarda solo con su aprobación."
    ),
    "configurar-proveedores": (
        "Configura proveedores nuevos o existentes: elige productos permitidos "
        "y producto por defecto del catálogo según el contexto de la empresa, "
        "con propuesta previa y aprobación."
    ),
    "cargar-catalogo": (
        "Propone productos y centros de costo que faltan en el catálogo, sin "
        "inventar códigos de World Office, y los guarda solo con aprobación."
    ),
    "asignar-lineas-facturas": (
        "Asigna producto y centro de costo a las líneas de facturas pendientes "
        "según el contexto de la empresa, marcando las dudosas, con propuesta "
        "previa y aprobación."
    ),
}
# Herramientas que publica el servidor y que cada skill debe nombrar
TOOLS_BY_SKILL = {
    "levantar-contexto-empresa": {"list_companies", "get_company_context", "set_company_context"},
    "configurar-proveedores": {
        "list_unconfigured_suppliers",
        "list_products",
        "list_supplier_configs",
        "configure_suppliers",
    },
    "cargar-catalogo": {"list_products", "list_cost_centers", "save_products", "save_cost_centers"},
    "asignar-lineas-facturas": {
        "list_pending_lines",
        "list_products",
        "list_cost_centers",
        "assign_lines",
    },
}


def body(name: str) -> str:
    return (SKILLS_DIR / name / "SKILL.md").read_text(encoding="utf-8")


def test_four_skills_are_published_with_their_descriptions(server: FastMCP) -> None:
    skills = list_skills(server)

    assert {s.frontmatter.name: s.frontmatter.description for s in skills} == DESCRIPTIONS


def test_every_skill_states_the_approval_protocol() -> None:
    for name in DESCRIPTIONS:
        text = body(name)
        assert "dry_run=true" in text and "¿Lo aplico?" in text, name
        for step in range(1, 10):
            assert re.search(rf"^{step}\. ", text, re.MULTILINE), (name, step)


def test_step_five_puts_changes_to_existing_data_first() -> None:
    for name in DESCRIPTIONS:
        text = body(name)
        for kind in ("change", "remove", "overwrite_assignment"):
            assert kind in text, (name, kind)
        assert "antes → después" in text, name


def test_skills_name_the_published_tools() -> None:
    for name, tools in TOOLS_BY_SKILL.items():
        for tool in tools:
            assert tool in body(name), (name, tool)


def test_skill_files_pass_integrity_checks(server: FastMCP) -> None:
    skills = read_skills(server)

    assert set(skills) == set(DESCRIPTIONS)


def test_adding_a_correction_to_the_context_sends_the_whole_text() -> None:
    for name in DESCRIPTIONS:
        text = body(name)
        assert "reemplaza todo" in text, name
        assert "texto completo actual" in text, name
