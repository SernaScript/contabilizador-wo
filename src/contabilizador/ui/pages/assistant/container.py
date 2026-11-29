"""Asistente IA container: reads the connection state and runs every change through the runner.

Page contract: ``(services, runner, presenter, toasts)``, ``set_company``, ``refresh`` and the
signals ``changed`` / ``badge_changed`` / ``navigate_requested``. The page does not depend on
the company, so it never emits them. ``verify`` loads FastMCP (about a second), so it is
imported only when the verification actually runs.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QVBoxLayout, QWidget

from contabilizador.composition import Services
from contabilizador.mcp_server.clients import desktop_config
from contabilizador.mcp_server.clients.claude_code import ClaudeCodeConnector, ClaudeCodeError
from contabilizador.mcp_server.clients.launch import LaunchSpec, server_launch_spec
from contabilizador.mcp_server.status import STATUS_FILENAME, read_status
from contabilizador.shared import strings
from contabilizador.ui.errors import ErrorPresenter
from contabilizador.ui.pages.assistant.model import (
    AssistantState,
    ClientRowState,
    format_last_connection,
)
from contabilizador.ui.pages.assistant.view import AssistantView
from contabilizador.ui.tasks import TaskContext, TaskRunner
from contabilizador.ui.widgets.toast import ToastHost

if TYPE_CHECKING:
    from contabilizador.mcp_server.clients.verify import VerifyReport

Verifier = Callable[[LaunchSpec], "VerifyReport"]


class _Unset:
    """Marks "use the platform's Claude Desktop location" (``None`` already means "none")."""


_UNSET = _Unset()


def _run_verification(spec: LaunchSpec) -> VerifyReport:
    from contabilizador.mcp_server.clients.verify import run_verification

    return run_verification(spec)


@dataclass(frozen=True, slots=True)
class _Snapshot:
    desktop: ClientRowState
    code: ClientRowState
    last_connection: str


class AssistantContainer(QWidget):
    changed = Signal()
    badge_changed = Signal(int)
    navigate_requested = Signal(str)

    def __init__(
        self,
        services: Services,
        runner: TaskRunner,
        presenter: ErrorPresenter,
        toasts: ToastHost,
        parent: QWidget | None = None,
        *,
        desktop_config_path: Path | _Unset | None = _UNSET,
        claude_code: ClaudeCodeConnector | None = None,
        verifier: Verifier | None = None,
    ) -> None:
        super().__init__(parent)
        self._runner = runner
        self._presenter = presenter
        self._toasts = toasts
        self._company_id: int | None = None
        data_dir = services.db_path.parent
        self._spec = server_launch_spec(data_dir)
        self._status_path = data_dir / STATUS_FILENAME
        self._desktop_path = (
            desktop_config.desktop_config_path()
            if isinstance(desktop_config_path, _Unset)
            else desktop_config_path
        )
        self._claude_code = claude_code if claude_code is not None else ClaudeCodeConnector()
        self._verifier = verifier if verifier is not None else _run_verification
        # Cada lectura lleva la generacion con que nacio; una respuesta tardia se descarta
        self._generation = 0
        # Cambios en curso (config, CLI): un segundo clic no lanza otro igual
        self._changing: set[str] = set()
        # ``claude mcp get`` arranca el servidor para revisarlo: se pregunta en la primera
        # carga y despues de conectar/desconectar Claude Code, no en cada refresco
        self._code_row: ClientRowState | None = None
        self._code_stale = True
        self._state = AssistantState(
            ClientRowState(False, False, ""),
            ClientRowState(False, False, ""),
            "",
            None,
            False,
        )
        self.view = AssistantView()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.view)
        self.view.connect_desktop.connect(lambda: self._change_desktop(True))
        self.view.disconnect_desktop.connect(lambda: self._change_desktop(False))
        self.view.connect_code.connect(lambda: self._change_code(True))
        self.view.disconnect_code.connect(lambda: self._change_code(False))
        self.view.verify_requested.connect(self._verify)

    # --- contrato de pagina -------------------------------------------------
    def set_company(self, company_id: int | None) -> None:
        # Nada de esta pagina depende de la empresa
        self._company_id = company_id

    def refresh(self) -> None:
        """Re-reads the Desktop config and the status file. The Claude Code row reuses the
        last state read, except on the first load and after a Claude Code change."""
        self._generation += 1
        token = self._generation
        desktop_path, claude_code, status_path, spec = (
            self._desktop_path,
            self._claude_code,
            self._status_path,
            self._spec,
        )
        cached_code = None if self._code_stale else self._code_row

        def job(_context: TaskContext) -> _Snapshot:
            return _read_snapshot(desktop_path, spec, claude_code, status_path, cached_code)

        self._runner.submit(
            job,
            on_done=lambda snapshot: self._on_loaded(token, snapshot),
            on_error=lambda error: self._on_failed(token, error),
            owner=self,
        )

    def _on_loaded(self, token: int, snapshot: _Snapshot) -> None:
        if token != self._generation:
            return
        self._code_row, self._code_stale = snapshot.code, False
        # La verificacion en curso y su ultimo resultado no dependen de esta lectura
        self._set_state(
            replace(
                self._state,
                desktop=snapshot.desktop,
                code=snapshot.code,
                last_connection=snapshot.last_connection,
            )
        )

    def _on_failed(self, token: int, error: BaseException) -> None:
        if token == self._generation:
            self._presenter.show(self, error)

    def _set_state(self, state: AssistantState) -> None:
        self._state = state
        self.view.set_state(state)

    # --- cambios de configuracion --------------------------------------------
    def _change_desktop(self, connect: bool) -> None:
        path = self._desktop_path
        if path is None:
            return
        spec = self._spec

        def job(_context: TaskContext) -> None:
            if connect:
                desktop_config.connect(path, spec)
            else:
                desktop_config.disconnect(path)

        self._change("desktop", job, strings.ASSISTANT_RESTART_DESKTOP if connect else None)

    def _change_code(self, connect: bool) -> None:
        claude_code, spec = self._claude_code, self._spec

        def job(_context: TaskContext) -> None:
            if connect:
                claude_code.connect(spec)
            else:
                claude_code.disconnect()

        self._change("code", job, strings.ASSISTANT_CODE_CONNECTED if connect else None)

    def _change(self, key: str, job: Callable[[TaskContext], None], done_message: str | None):
        if key in self._changing:
            return
        self._changing.add(key)

        def finished() -> None:
            self._changing.discard(key)
            if key == "code":
                # Haya funcionado o no, el CLI pudo cambiar su configuracion
                self._code_stale = True

        def done(_result: None) -> None:
            finished()
            if done_message is not None:
                self._toasts.show_toast(done_message, kind="success")
            self.refresh()

        def failed(error: BaseException) -> None:
            finished()
            self._presenter.show(self, error)
            self.refresh()  # lo que se ve vuelve a ser lo que hay en disco

        self._runner.submit(job, on_done=done, on_error=failed, owner=self)

    # --- verificacion ----------------------------------------------------------
    def _verify(self) -> None:
        if self._state.verifying:
            return
        self._set_state(replace(self._state, verifying=True))
        verifier, spec = self._verifier, self._spec

        def job(_context: TaskContext) -> VerifyReport:
            return verifier(spec)

        self._runner.submit(
            job, on_done=self._on_verified, on_error=self._on_verify_failed, owner=self
        )

    def _on_verified(self, report: VerifyReport) -> None:
        self._set_state(replace(self._state, checks=report.checks, verifying=False))

    def _on_verify_failed(self, error: BaseException) -> None:
        self._set_state(replace(self._state, verifying=False))
        self._presenter.show(self, error)


def _read_snapshot(
    desktop_path: Path | None,
    spec: LaunchSpec,
    claude_code: ClaudeCodeConnector,
    status_path: Path,
    cached_code: ClientRowState | None,
) -> _Snapshot:
    """``cached_code``: the Claude Code row to keep; ``None`` asks the CLI."""
    desktop = (
        ClientRowState(False, False, strings.ASSISTANT_DESKTOP_MISSING)
        if desktop_path is None
        else _desktop_row(desktop_config.entry_state(desktop_path, spec))
    )
    code = cached_code if cached_code is not None else _read_code_row(claude_code)
    return _Snapshot(
        desktop, code, format_last_connection(read_status(status_path), datetime.now(UTC))
    )


def _desktop_row(state: desktop_config.EntryState) -> ClientRowState:
    missing = state is desktop_config.EntryState.MISSING
    outdated = state is desktop_config.EntryState.OUTDATED
    return ClientRowState(True, not missing, "", outdated=outdated)


def _read_code_row(claude_code: ClaudeCodeConnector) -> ClientRowState:
    if not claude_code.available():
        return ClientRowState(False, False, strings.ASSISTANT_CODE_MISSING)
    try:
        configured = claude_code.is_configured()
    except ClaudeCodeError:
        # Si el CLI no responde, la fila sigue usable: el usuario puede reintentar
        configured = False
    return ClientRowState(True, configured, "")
