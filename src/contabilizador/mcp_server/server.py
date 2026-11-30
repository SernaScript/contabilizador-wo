"""FastMCP adapter over the application use cases."""

from pathlib import Path

from fastmcp import FastMCP
from fastmcp.skills.provider import SkillsDirectoryProvider

from contabilizador.composition import Services
from contabilizador.mcp_server import texts
from contabilizador.mcp_server.heartbeat import HeartbeatMiddleware
from contabilizador.mcp_server.identity import SERVER_NAME
from contabilizador.mcp_server.read_tools import register_read_tools
from contabilizador.mcp_server.write_tools import register_write_tools

__all__ = ["SERVER_NAME", "SKILLS_DIR", "build_server"]

SKILLS_DIR = Path(__file__).parent / "skills"


def build_server(services: Services, *, status_path: Path) -> FastMCP:
    """``mask_error_details``: only ``ToolError`` messages reach the assistant."""
    server = FastMCP(
        SERVER_NAME,
        instructions=texts.INSTRUCTIONS,
        mask_error_details=True,
        middleware=[HeartbeatMiddleware(status_path)],
    )
    register_read_tools(server, services)
    register_write_tools(server, services)
    server.add_provider(SkillsDirectoryProvider(SKILLS_DIR))
    return server
