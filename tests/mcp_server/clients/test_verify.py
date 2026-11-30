import sys
from datetime import UTC, datetime
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import pytest

from contabilizador.mcp_server import identity
from contabilizador.mcp_server.clients.launch import LaunchSpec, server_launch_spec
from contabilizador.mcp_server.clients.verify import CheckName, CheckStatus, run_verification
from contabilizador.mcp_server.status import (
    STATUS_FILENAME,
    ConnectionStatus,
    read_status,
    write_status,
)

OK, FAILED, SKIPPED = CheckStatus.OK, CheckStatus.FAILED, CheckStatus.SKIPPED


def test_verification_passes_against_the_real_server(tmp_path: Path) -> None:
    data = tmp_path / "Contabilidad José Pérez"

    report = run_verification(server_launch_spec(data))

    assert [c.name for c in report.checks] == list(CheckName)
    assert [c.status for c in report.checks] == [OK] * 5, report.checks
    assert report.checks[2].detail == "12 herramientas" and report.checks[3].detail == "4 skills"
    assert report.checks[4].detail == "0 empresas"
    assert report.ok
    assert (data / "contabilizador.db").exists()


def test_verification_does_not_change_the_last_connection(tmp_path: Path) -> None:
    data = tmp_path / "datos"
    data.mkdir()
    status = ConnectionStatus("claude-ai", "1.4.0", datetime(2026, 11, 28, 15, 30, tzinfo=UTC))
    write_status(data / STATUS_FILENAME, status)

    report = run_verification(server_launch_spec(data))

    assert report.ok, report.checks
    assert read_status(data / STATUS_FILENAME) == status


def test_app_version_is_the_installed_one_or_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    assert identity.app_version() == version(identity.DISTRIBUTION_NAME)

    def missing(name: str) -> str:
        raise PackageNotFoundError(name)

    monkeypatch.setattr(identity, "version", missing)
    assert identity.app_version() == "0"


def test_verification_reports_a_server_that_does_not_start(tmp_path: Path) -> None:
    report = run_verification(LaunchSpec("/nonexistent/python", ("-m", "x"), {}))

    assert report.checks[0].status is CheckStatus.FAILED
    assert "/nonexistent/python" in report.checks[0].detail
    assert {c.status for c in report.checks[1:]} == {CheckStatus.SKIPPED}
    assert not report.ok


def test_verification_reports_a_process_that_does_not_speak_mcp() -> None:
    # Lee la primera petición y termina sin responder
    spec = LaunchSpec(sys.executable, ("-c", "import sys; sys.stdin.readline()"), {})

    report = run_verification(spec, timeout=10)

    assert [c.status for c in report.checks] == [OK, FAILED, SKIPPED, SKIPPED, SKIPPED]
    assert report.checks[1].detail
    assert not report.ok
