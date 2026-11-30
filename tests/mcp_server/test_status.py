import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastmcp import FastMCP
from mcp_types import Implementation

from contabilizador.mcp_server.heartbeat import HeartbeatMiddleware
from contabilizador.mcp_server.identity import VERIFY_CLIENT_NAME
from contabilizador.mcp_server.status import ConnectionStatus, read_status, write_status
from tests.mcp_server.support import call_tool, list_skills, list_tools

CONNECTED_AT = datetime(2026, 11, 28, 15, 30, tzinfo=UTC)
CLIENT = Implementation(name="test-client", version="1.2")


def _server(path: Path) -> FastMCP:
    server = FastMCP("t", middleware=[HeartbeatMiddleware(path, clock=lambda: CONNECTED_AT)])

    @server.tool
    def ping() -> str:
        return "pong"

    return server


@pytest.mark.parametrize("mode", ["legacy", "auto"])
def test_heartbeat_records_client_info_on_a_tool_call(
    server_and_status_path: tuple[FastMCP, Path], mode: str
) -> None:
    server, path = server_and_status_path

    call_tool(server, "list_companies", {}, mode=mode, client_info=CLIENT)

    status = read_status(path)
    assert status is not None
    assert (status.client_name, status.client_version) == ("test-client", "1.2")


@pytest.mark.parametrize("mode", ["legacy", "auto"])
def test_listings_and_health_checks_do_not_record_a_connection(
    server_and_status_path: tuple[FastMCP, Path], mode: str
) -> None:
    # Lo que hace un chequeo de salud (``claude mcp get``): conectar y listar, sin herramientas
    server, path = server_and_status_path

    list_tools(server, mode=mode, client_info=CLIENT)
    list_skills(server)

    assert not path.exists()


def test_the_app_verification_client_is_not_a_connection(tmp_path: Path) -> None:
    path = tmp_path / "status.json"
    status = ConnectionStatus("claude-ai", "1.4.0", CONNECTED_AT)
    write_status(path, status)
    verify = Implementation(name=VERIFY_CLIENT_NAME, version="0.1.0")

    assert call_tool(_server(path), "ping", {}, client_info=verify) == "pong"

    assert read_status(path) == status


def test_heartbeat_writes_once_per_process(tmp_path: Path) -> None:
    path = tmp_path / "status.json"
    server = _server(path)

    call_tool(server, "ping", {}, client_info=CLIENT)
    assert read_status(path) == ConnectionStatus("test-client", "1.2", CONNECTED_AT)
    path.unlink()
    call_tool(server, "ping", {}, client_info=CLIENT)

    assert not path.exists()


def test_heartbeat_failure_never_fails_the_request(tmp_path: Path) -> None:
    blocker = tmp_path / "not-a-dir"
    blocker.write_text("")
    server = _server(blocker / "status.json")

    assert call_tool(server, "ping", {}, client_info=CLIENT) == "pong"


def test_read_status_returns_none_for_missing_or_invalid_file(tmp_path: Path) -> None:
    path = tmp_path / "status.json"
    assert read_status(path) is None
    for content in (
        "not json",
        "[]",
        '{"client_name": "x", "client_version": "1"}',
        '{"client_name": 1, "client_version": "1", "connected_at": "2026-11-28T15:30:00+00:00"}',
        '{"client_name": "x", "client_version": "1", "connected_at": "ayer"}',
    ):
        path.write_text(content, encoding="utf-8")
        assert read_status(path) is None, content


def test_status_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "status.json"
    status = ConnectionStatus("Claude Desktop", "1.4.0", CONNECTED_AT)

    write_status(path, status)
    write_status(path, status)

    assert read_status(path) == status
    # El archivo temporal se reemplaza, no queda basura en la carpeta
    assert [p.name for p in tmp_path.iterdir()] == ["status.json"]


def test_status_module_does_not_import_fastmcp() -> None:
    # La app lee el estado sin cargar FastMCP
    out = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, contabilizador.mcp_server.status; print('fastmcp' in sys.modules)",
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    assert out == "False"
