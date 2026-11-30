import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from contabilizador.mcp_server.clients.claude_code import ClaudeCodeConnector, ClaudeCodeError
from contabilizador.mcp_server.clients.launch import server_launch_spec

CLAUDE = "/opt/bin/claude"


class FakeRun:
    """Records each command and answers with a fixed exit code, or raises ``error``."""

    def __init__(
        self,
        returncode: int = 0,
        stderr: str = "",
        stdout: str = "",
        error: Exception | None = None,
    ) -> None:
        self.returncode = returncode
        self.stderr = stderr
        self.stdout = stdout
        self.error = error
        self.calls: list[list[str]] = []

    def __call__(self, command: list[str]) -> subprocess.CompletedProcess[str]:
        self.calls.append(command)
        if self.error is not None:
            raise self.error
        return subprocess.CompletedProcess(
            command, self.returncode, stdout=self.stdout, stderr=self.stderr
        )


def connector(run: FakeRun, path: str | None = CLAUDE) -> ClaudeCodeConnector:
    return ClaudeCodeConnector(which=lambda name: path if name == "claude" else None, run=run)


def test_connect_runs_claude_mcp_add_with_user_scope_and_env(tmp_path: Path) -> None:
    run = FakeRun()
    data = tmp_path / "Contabilidad José Pérez"

    connector(run).connect(server_launch_spec(data))

    assert run.calls == [
        [
            CLAUDE,
            "mcp",
            "add",
            "--scope",
            "user",
            "contabilizador-wo",
            "-e",
            f"CONTABILIZADOR_DATA_DIR={data}",
            "--",
            sys.executable,
            "-m",
            "contabilizador.mcp_server",
        ]
    ]


def test_disconnect_runs_claude_mcp_remove_with_user_scope() -> None:
    run = FakeRun()

    connector(run).disconnect()

    assert run.calls == [[CLAUDE, "mcp", "remove", "--scope", "user", "contabilizador-wo"]]


@pytest.mark.parametrize(("returncode", "configured"), [(0, True), (1, False)])
def test_is_configured_follows_the_exit_code_of_claude_mcp_get(
    returncode: int, configured: bool
) -> None:
    run = FakeRun(returncode=returncode)

    assert connector(run).is_configured() is configured
    assert run.calls == [[CLAUDE, "mcp", "get", "contabilizador-wo"]]


def test_unavailable_when_claude_not_on_path(tmp_path: Path) -> None:
    run = FakeRun()
    missing = connector(run, path=None)

    assert missing.available() is False
    assert missing.is_configured() is False
    with pytest.raises(ClaudeCodeError):
        missing.connect(server_launch_spec(tmp_path))
    assert run.calls == []
    assert connector(run).available() is True


def test_failure_raises_with_stderr(tmp_path: Path) -> None:
    run = FakeRun(returncode=1, stderr="MCP server contabilizador-wo already exists")

    with pytest.raises(ClaudeCodeError) as raised:
        connector(run).connect(server_launch_spec(tmp_path))

    assert raised.value.stderr == "MCP server contabilizador-wo already exists"
    with pytest.raises(ClaudeCodeError):
        connector(run).disconnect()


def test_failure_without_stderr_reports_stdout() -> None:
    run = FakeRun(returncode=1, stdout="No MCP server found with name: contabilizador-wo\n")

    with pytest.raises(ClaudeCodeError) as raised:
        connector(run).disconnect()

    assert raised.value.stderr == "No MCP server found with name: contabilizador-wo"
    assert str(raised.value) == "No MCP server found with name: contabilizador-wo"


@pytest.mark.parametrize(
    "error",
    [
        subprocess.TimeoutExpired([CLAUDE, "mcp"], 30),
        PermissionError(13, "Permission denied", CLAUDE),
    ],
    ids=["timeout", "os-error"],
)
def test_cli_that_cannot_run_raises_claude_code_error(tmp_path: Path, error: Exception) -> None:
    calls: list[Callable[[ClaudeCodeConnector], object]] = [
        lambda c: c.is_configured(),
        lambda c: c.connect(server_launch_spec(tmp_path)),
        lambda c: c.disconnect(),
    ]
    for call in calls:
        with pytest.raises(ClaudeCodeError) as raised:
            call(connector(FakeRun(error=error)))
        assert raised.value.stderr == str(error)
        assert raised.value.__cause__ is error
