import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

from contabilizador.mcp_server.clients.desktop_config import InvalidDesktopConfigError
from contabilizador.mcp_server.clients.launch import server_launch_spec
from contabilizador.mcp_server.clients.verify import (
    CheckName,
    CheckResult,
    CheckStatus,
    VerifyReport,
)
from contabilizador.mcp_server.identity import SERVER_NAME
from contabilizador.mcp_server.status import STATUS_FILENAME, ConnectionStatus, write_status
from contabilizador.shared import strings
from tests.ui.pages.assistant.conftest import FakeClaudeCode

REPORT = VerifyReport(
    tuple(
        CheckResult(name, CheckStatus.OK, f"detalle {name.value}")
        for name in (
            CheckName.STARTS,
            CheckName.PROTOCOL,
            CheckName.TOOLS,
            CheckName.SKILLS,
            CheckName.DATABASE,
        )
    )
)


def _write_config(path: Path, content: str = "{}") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _our_entry(services) -> dict:
    """The entry ``Conectar`` writes for this app's interpreter and data folder."""
    spec = server_launch_spec(services.db_path.parent)
    return {"command": spec.command, "args": list(spec.args), "env": dict(spec.env)}


def _write_our_entry(path: Path, services, **others: object) -> None:
    _write_config(path, json.dumps({"mcpServers": {SERVER_NAME: _our_entry(services), **others}}))


def test_refresh_shows_configured_state_per_client(
    build_page, desktop_path, claude_code: FakeClaudeCode, services
) -> None:
    _write_our_entry(desktop_path, services)
    claude_code.configured = False
    page = build_page()

    page.refresh()

    desktop, code = page.view.desktop_row, page.view.code_row
    assert desktop.status_label.text() == strings.ASSISTANT_CONFIGURED
    assert desktop.button.text() == strings.ASSISTANT_DISCONNECT
    assert code.status_label.text() == strings.ASSISTANT_NOT_CONFIGURED
    assert code.button.text() == strings.ASSISTANT_CONNECT
    assert code.button.isEnabled()


def test_connect_desktop_writes_config_and_asks_to_restart(
    build_page, desktop_path, toasts, services
) -> None:
    page = build_page()
    page.refresh()

    page.view.desktop_row.button.click()

    config = json.loads(desktop_path.read_text(encoding="utf-8"))
    assert config["mcpServers"][SERVER_NAME]["env"] == dict(
        server_launch_spec(services.db_path.parent).env
    )
    assert [toast.message() for toast in toasts.toasts()] == [strings.ASSISTANT_RESTART_DESKTOP]
    assert page.view.desktop_row.status_label.text() == strings.ASSISTANT_CONFIGURED


def test_disconnect_desktop_removes_only_our_entry(build_page, desktop_path, services) -> None:
    _write_our_entry(desktop_path, services, otro={"command": "y"})
    page = build_page()
    page.refresh()

    page.view.desktop_row.button.click()

    assert json.loads(desktop_path.read_text(encoding="utf-8")) == {
        "mcpServers": {"otro": {"command": "y"}}
    }
    assert page.view.desktop_row.status_label.text() == strings.ASSISTANT_NOT_CONFIGURED


def test_an_outdated_desktop_entry_asks_to_connect_again_and_conectar_fixes_it(
    build_page, desktop_path, services, toasts
) -> None:
    # La app se movio o se reinstalo: la entrada apunta a otro interprete
    moved = {**_our_entry(services), "command": "/Applications/Viejo.app/python3"}
    _write_config(desktop_path, json.dumps({"mcpServers": {SERVER_NAME: moved, "otro": {}}}))
    original = desktop_path.read_bytes()
    page = build_page()
    page.refresh()

    row = page.view.desktop_row
    assert row.status_label.text() == strings.ASSISTANT_OUTDATED
    assert row.status_label.text() == "Desactualizado: vuelve a conectar"
    assert row.button.text() == strings.ASSISTANT_CONNECT
    assert row.button.isEnabled()

    row.button.click()

    config = json.loads(desktop_path.read_text(encoding="utf-8"))
    assert config["mcpServers"] == {SERVER_NAME: _our_entry(services), "otro": {}}
    backup = desktop_path.with_name(desktop_path.name + ".contabilizador-backup")
    assert backup.read_bytes() == original
    assert [toast.message() for toast in toasts.toasts()] == [strings.ASSISTANT_RESTART_DESKTOP]
    assert row.status_label.text() == strings.ASSISTANT_CONFIGURED
    assert row.button.text() == strings.ASSISTANT_DISCONNECT


def test_claude_code_keeps_the_exists_check(build_page, claude_code: FakeClaudeCode) -> None:
    claude_code.configured = True
    page = build_page()

    page.refresh()

    assert page.view.code_row.status_label.text() == strings.ASSISTANT_CONFIGURED


def test_invalid_desktop_config_is_reported_and_not_overwritten(
    build_page, desktop_path, presenter
) -> None:
    _write_config(desktop_path, "{ esto no es json")
    before = desktop_path.read_bytes()
    page = build_page()
    page.refresh()

    page.view.desktop_row.button.click()

    assert desktop_path.read_bytes() == before
    assert [type(error) for error in presenter.shown] == [InvalidDesktopConfigError]


def test_desktop_row_disabled_without_a_config_location(build_page) -> None:
    page = build_page(desktop_config_path=None)

    page.refresh()

    row = page.view.desktop_row
    assert not row.button.isEnabled()
    assert row.hint_label.text() == strings.ASSISTANT_DESKTOP_MISSING


def test_claude_code_row_disabled_when_cli_missing(build_page, claude_code: FakeClaudeCode) -> None:
    claude_code.present = False
    page = build_page()

    page.refresh()

    row = page.view.code_row
    assert not row.button.isEnabled()
    assert row.hint_label.text() == strings.ASSISTANT_CODE_MISSING


def test_connect_code_runs_the_connector(
    build_page, claude_code: FakeClaudeCode, toasts, services
) -> None:
    page = build_page()
    page.refresh()

    page.view.code_row.button.click()

    assert claude_code.connected_with == [server_launch_spec(services.db_path.parent)]
    assert [toast.message() for toast in toasts.toasts()] == [strings.ASSISTANT_CODE_CONNECTED]
    assert page.view.code_row.button.text() == strings.ASSISTANT_DISCONNECT


def test_disconnect_code_runs_the_connector(build_page, claude_code: FakeClaudeCode) -> None:
    claude_code.configured = True
    page = build_page()
    page.refresh()

    page.view.code_row.button.click()

    assert claude_code.disconnects == 1
    assert page.view.code_row.status_label.text() == strings.ASSISTANT_NOT_CONFIGURED


def test_refresh_asks_the_claude_code_cli_only_on_the_first_load(
    build_page, desktop_path, claude_code: FakeClaudeCode, services
) -> None:
    page = build_page()
    page.refresh()
    assert claude_code.checks == 1

    # Activacion o mostrar la pagina: relee Desktop y el estado, no el CLI
    claude_code.configured = True
    _write_our_entry(desktop_path, services)
    write_status(
        services.db_path.parent / STATUS_FILENAME,
        ConnectionStatus("claude-code", "2.1.0", datetime.now(UTC)),
    )
    page.refresh()
    page.refresh()

    assert claude_code.checks == 1
    assert page.view.code_row.status_label.text() == strings.ASSISTANT_NOT_CONFIGURED
    assert page.view.desktop_row.status_label.text() == strings.ASSISTANT_CONFIGURED
    assert page.view.last_connection_label.text().startswith("Última conexión: claude-code")


def test_connect_and_disconnect_code_ask_the_cli_again(
    build_page, claude_code: FakeClaudeCode
) -> None:
    page = build_page()
    page.refresh()

    page.view.code_row.button.click()
    assert claude_code.checks == 2
    page.refresh()
    assert claude_code.checks == 2

    page.view.code_row.button.click()
    assert claude_code.checks == 3
    assert page.view.code_row.status_label.text() == strings.ASSISTANT_NOT_CONFIGURED


def test_a_failed_code_change_asks_the_cli_again(
    build_page, claude_code: FakeClaudeCode, presenter
) -> None:
    from contabilizador.mcp_server.clients.claude_code import ClaudeCodeError

    def fail(_spec) -> None:
        claude_code.configured = True  # el CLI alcanzó a escribir antes de fallar
        raise ClaudeCodeError("boom")

    claude_code.connect = fail  # type: ignore[method-assign]
    page = build_page()
    page.refresh()

    page.view.code_row.button.click()

    assert claude_code.checks == 2
    assert page.view.code_row.status_label.text() == strings.ASSISTANT_CONFIGURED


def test_a_desktop_change_does_not_ask_the_claude_code_cli(
    build_page, claude_code: FakeClaudeCode
) -> None:
    page = build_page()
    page.refresh()

    page.view.desktop_row.button.click()

    assert claude_code.checks == 1


def test_a_refresh_during_a_code_change_does_not_keep_the_old_cli_state(
    build_page, deferred, claude_code: FakeClaudeCode
) -> None:
    page = build_page(deferred)
    page.refresh()
    deferred.run(0)  # primera carga: no configurado

    page.view.code_row.button.click()  # conectar, en cola
    deferred.run(0)  # conecta y pide una lectura completa
    page.refresh()  # activacion antes de que termine esa lectura
    deferred.run(1)
    deferred.run(0)

    assert page.view.code_row.status_label.text() == strings.ASSISTANT_CONFIGURED


def test_claude_code_failure_goes_to_the_presenter(
    build_page, claude_code: FakeClaudeCode, presenter
) -> None:
    from contabilizador.mcp_server.clients.claude_code import ClaudeCodeError

    def fail(_spec) -> None:
        raise ClaudeCodeError("boom")

    claude_code.connect = fail  # type: ignore[method-assign]
    page = build_page()
    page.refresh()

    page.view.code_row.button.click()

    assert [type(error) for error in presenter.shown] == [ClaudeCodeError]


def test_verify_shows_each_check(build_page, services) -> None:
    received = []

    def verifier(spec):
        received.append(spec)
        return REPORT

    page = build_page(verifier=verifier)
    page.refresh()

    page.view.verify_button.click()

    assert received == [server_launch_spec(services.db_path.parent)]
    texts = [(row.name_label.text(), row.detail_label.text()) for row in page.view.check_rows]
    assert texts == [
        (strings.ASSISTANT_CHECK_LABELS[name], f"detalle {name}")
        for name in ("starts", "protocol", "tools", "skills", "database")
    ]


def test_skipped_checks_say_they_did_not_run(build_page) -> None:
    report = VerifyReport(
        (
            CheckResult(CheckName.STARTS, CheckStatus.FAILED, "no arranca"),
            CheckResult(CheckName.PROTOCOL, CheckStatus.SKIPPED, ""),
        )
    )
    page = build_page(verifier=lambda _spec: report)
    page.refresh()

    page.view.verify_button.click()

    assert page.view.check_rows[1].detail_label.text() == strings.ASSISTANT_CHECK_SKIPPED


def test_verify_is_disabled_while_running_and_survives_a_refresh(build_page, deferred) -> None:
    page = build_page(deferred, verifier=lambda _spec: REPORT)
    page.refresh()
    deferred.run()

    page.view.verify_button.click()
    assert not page.view.verify_button.isEnabled()
    page.view.verify_button.click()  # un segundo clic no lanza otra verificacion
    assert len(deferred.pending) == 1

    page.refresh()
    deferred.run(1)  # la recarga termina primero
    assert not page.view.verify_button.isEnabled()
    deferred.run(0)
    assert page.view.verify_button.isEnabled()
    assert len(page.view.check_rows) == 5


def test_verify_failure_reenables_the_button_and_reports(build_page, presenter) -> None:
    def verifier(_spec):
        raise RuntimeError("fallo inesperado")

    page = build_page(verifier=verifier)
    page.refresh()

    page.view.verify_button.click()

    assert page.view.verify_button.isEnabled()
    assert [type(error) for error in presenter.shown] == [RuntimeError]


def test_last_connection_line_reads_status_file(build_page, services) -> None:
    page = build_page()
    page.refresh()
    assert page.view.last_connection_label.text() == strings.ASSISTANT_NEVER_CONNECTED

    write_status(
        services.db_path.parent / STATUS_FILENAME,
        ConnectionStatus("claude-code", "2.1.0", datetime.now(UTC)),
    )
    page.refresh()

    assert page.view.last_connection_label.text().startswith(
        "Última conexión: claude-code 2.1.0 · "
    )


def test_a_stale_refresh_is_dropped(build_page, deferred, claude_code: FakeClaudeCode) -> None:
    page = build_page(deferred)
    page.refresh()  # lee "no configurado"
    claude_code.configured = True
    page.refresh()

    deferred.run(1)
    deferred.run(0)

    assert page.view.code_row.status_label.text() == strings.ASSISTANT_CONFIGURED


def test_set_company_only_stores_it(build_page, deferred) -> None:
    page = build_page(deferred)

    page.set_company(7)

    assert deferred.pending == []


def test_importing_the_app_window_does_not_load_fastmcp() -> None:
    code = (
        "import sys; import contabilizador.ui.main_window; "
        "sys.exit(1 if 'fastmcp' in sys.modules else 0)"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("attribute", ["changed", "badge_changed", "navigate_requested"])
def test_page_signals_exist(build_page, attribute: str) -> None:
    assert hasattr(build_page(), attribute)
