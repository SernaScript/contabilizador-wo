"""Fixtures of the Asistente IA tests: real services on a temp database, fake Claude clients.

Nothing here touches the user's Claude config or runs the real ``claude`` CLI."""

from __future__ import annotations

import subprocess
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from PySide6.QtWidgets import QWidget

from contabilizador.composition import Services, build_services
from contabilizador.mcp_server.clients.claude_code import ClaudeCodeConnector
from contabilizador.mcp_server.clients.launch import LaunchSpec
from contabilizador.ui.pages.assistant.container import AssistantContainer
from contabilizador.ui.tasks import SyncTaskRunner
from contabilizador.ui.widgets.toast import ToastHost
from tests.ui.pages.company.support import DeferredRunner, RecordingPresenter


class FakeClaudeCode(ClaudeCodeConnector):
    """In-memory connector: records the calls and never looks at PATH or runs a CLI."""

    def __init__(self, *, present: bool = True, configured: bool = False) -> None:
        super().__init__(which=lambda _name: None, run=_never_run)
        self.present = present
        self.configured = configured
        self.connected_with: list[LaunchSpec] = []
        self.disconnects = 0
        # Veces que se preguntó al CLI (``claude mcp get`` arranca el servidor para revisarlo)
        self.checks = 0

    def available(self) -> bool:
        return self.present

    def is_configured(self) -> bool:
        self.checks += 1
        return self.configured

    def connect(self, spec: LaunchSpec) -> None:
        self.connected_with.append(spec)
        self.configured = True

    def disconnect(self) -> None:
        self.disconnects += 1
        self.configured = False


def _never_run(command: list[str]) -> subprocess.CompletedProcess[str]:
    raise AssertionError(f"the real CLI must not run: {command}")


@pytest.fixture
def services(tmp_path: Path) -> Iterator[Services]:
    built = build_services(tmp_path / "data" / "app.db")
    yield built
    built.close()


@pytest.fixture
def runner() -> SyncTaskRunner:
    return SyncTaskRunner()


@pytest.fixture
def deferred() -> DeferredRunner:
    return DeferredRunner()


@pytest.fixture
def presenter() -> RecordingPresenter:
    return RecordingPresenter()


@pytest.fixture
def host(qtbot) -> QWidget:
    widget = QWidget()
    qtbot.addWidget(widget)
    widget.resize(900, 640)
    widget.show()
    return widget


@pytest.fixture
def toasts(host: QWidget) -> ToastHost:
    return ToastHost(host)


@pytest.fixture
def desktop_path(tmp_path: Path) -> Path:
    return tmp_path / "claude" / "claude_desktop_config.json"


@pytest.fixture
def claude_code() -> FakeClaudeCode:
    return FakeClaudeCode()


@pytest.fixture
def build_page(
    qtbot, services, presenter, toasts, desktop_path, claude_code
) -> Callable[..., AssistantContainer]:
    """Builds the page with fake clients; any of them can be replaced per test."""

    def build(runner=None, **overrides) -> AssistantContainer:
        options = {"desktop_config_path": desktop_path, "claude_code": claude_code, **overrides}
        page = AssistantContainer(
            services, runner or SyncTaskRunner(), presenter, toasts, **options
        )
        qtbot.addWidget(page)
        return page

    return build
