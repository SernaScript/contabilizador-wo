import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastmcp import FastMCP
from mcp_types import Implementation

from contabilizador.mcp_server.heartbeat import HeartbeatMiddleware
from contabilizador.mcp_server.status import ConnectionStatus, read_status, write_status
from tests.mcp_server.support import list_tools

CONNECTED_AT = datetime(2026, 11, 28, 15, 30, tzinfo=UTC)
CLIENT = Implementation(name="test-client", version="1.2")


@pytest.mark.parametrize("mode", ["legacy", "auto"])
def test_heartbeat_records_client_info(
    server_and_status_path: tuple[FastMCP, Path], mode: str
) -> None:
    server, path = server_and_status_path

    list_tools(server, mode=mode, client_info=CLIENT)

    status = read_status(path)
    assert status is not None
    assert (status.client_name, status.client_version) == ("test-client", "1.2")


def test_heartbeat_writes_once_per_process(tmp_path: Path) -> None:
    path = tmp_path / "status.json"
    server = FastMCP("t", middleware=[HeartbeatMiddleware(path, clock=lambda: CONNECTED_AT)])

    list_tools(server, client_info=CLIENT)
    assert read_status(path) == ConnectionStatus("test-client", "1.2", CONNECTED_AT)
    path.unlink()
    list_tools(server, client_info=CLIENT)

    assert not path.exists()


def test_heartbeat_failure_never_fails_the_request(tmp_path: Path) -> None:
    blocker = tmp_path / "not-a-dir"
    blocker.write_text("")
    server = FastMCP("t", middleware=[HeartbeatMiddleware(blocker / "status.json")])

    assert list_tools(server, client_info=CLIENT) == []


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
