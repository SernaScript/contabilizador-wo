"""Drives the MCP server in process from synchronous tests (no pytest-asyncio)."""

import asyncio
from pathlib import Path
from typing import Any

from fastmcp import Client, FastMCP
from fastmcp.skills.client import SkillsClientExtension
from fastmcp.skills.models import MCPSkill
from fastmcp.skills.skill import Skill
from mcp_types import Implementation, Tool, ToolAnnotations

from contabilizador.composition import Services
from contabilizador.invoices.application.assign_line_mapping import LineAssignment
from contabilizador.invoices.domain.mapping import LineMapping
from contabilizador.shared.origin import ChangeOrigin


def call_tool(
    server: FastMCP,
    name: str,
    args: dict[str, Any],
    *,
    mode: str = "auto",
    client_info: Implementation | None = None,
) -> Any:
    """``structured_content`` of the call; a ``ToolError`` propagates."""

    async def call() -> Any:
        async with Client(server, mode=mode, client_info=client_info) as client:
            result = await client.call_tool(name, args)
            return result.structured_content

    content = asyncio.run(call())
    # Un retorno que no es objeto (una lista) llega envuelto como {"result": ...}
    if isinstance(content, dict) and content.keys() == {"result"}:
        return content["result"]
    return content


def list_tools(
    server: FastMCP, *, mode: str = "auto", client_info: Implementation | None = None
) -> list[Tool]:
    async def run() -> list[Tool]:
        async with Client(server, mode=mode, client_info=client_info) as client:
            return await client.list_tools()

    return asyncio.run(run())


def tool_annotations(server: FastMCP) -> dict[str, ToolAnnotations]:
    return {
        tool.name: tool.annotations for tool in list_tools(server) if tool.annotations is not None
    }


def seed_pending_documents(services: Services, company_id: int, xml_dir: Path) -> None:
    """Imports the fixture folder: 6 documents, 9 lines, 3 unconfigured suppliers."""
    services.import_invoices.execute(company_id, [xml_dir])


def line_id(services: Services, company_id: int, document_number: str, position: int = 0) -> int:
    pending = services.list_pending.execute(company_id)
    document = next(
        d for d in pending.documents if d.invoice.document.supplier_number == document_number
    )
    return document.lines[position].stored.id


def assign_line(
    services: Services,
    company_id: int,
    line: int,
    mapping: LineMapping,
    *,
    origin: ChangeOrigin = ChangeOrigin.USER,
) -> None:
    services.assign_mapping.execute(company_id, [LineAssignment(line, mapping)], origin=origin)


def list_skills(server: FastMCP) -> list[MCPSkill]:
    async def run() -> list[MCPSkill]:
        async with Client(server, extensions=[SkillsClientExtension()]) as client:
            return await client.list_skills()

    return asyncio.run(run())


def read_skills(server: FastMCP) -> dict[str, Skill]:
    """Downloads every skill with its integrity checks (size and digest per file)."""

    async def run() -> dict[str, Skill]:
        async with Client(server, extensions=[SkillsClientExtension()]) as client:
            return {
                s.frontmatter.name: await client.read_skill(s.uri)
                for s in await client.list_skills()
            }

    return asyncio.run(run())
