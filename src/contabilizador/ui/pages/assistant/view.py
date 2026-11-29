"""Asistente IA page: one row per Claude client, the verification and the last connection.

Presentational: the container pushes an ``AssistantState`` and reacts to the signals.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from contabilizador.shared import strings
from contabilizador.ui.pages.assistant.model import AssistantState, ClientRowState
from contabilizador.ui.theme import (
    FORM_PAGE_GAP,
    PAGE_MARGIN,
    PAGE_MARGIN_BOTTOM,
    PAGE_MARGIN_TOP,
    TOKENS,
)
from contabilizador.ui.widgets.common import icon_label, make_label

COLUMN_WIDTH = 600
SECTION_GAP = 24
# Valor de CheckStatus -> (icono, color); se compara por texto para no importar FastMCP
_CHECK_ICONS = {
    "ok": ("circle-check", TOKENS.ready),
    "failed": ("circle-x", TOKENS.blocked),
    "skipped": ("info", TOKENS.slate),
}


class ClientRow(QFrame):
    """Name, status, hint and the connect / remove button of one client."""

    clicked = Signal(bool)  # True: conectar, False: quitar

    def __init__(self, name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("role", "panel")
        self._connects = True
        self.name_label = make_label(name, role="value")
        self.status_label = make_label("", role="muted")
        self.hint_label = make_label("", role="hint")
        self.hint_label.setWordWrap(True)
        self.hint_label.hide()
        self.button = QPushButton(strings.ASSISTANT_CONNECT)
        self.button.clicked.connect(lambda: self.clicked.emit(self._connects))

        texts = QVBoxLayout()
        texts.setSpacing(2)
        texts.addWidget(self.name_label)
        texts.addWidget(self.status_label)
        texts.addWidget(self.hint_label)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(12)
        layout.addLayout(texts, 1)
        layout.addWidget(self.button, 0, Qt.AlignmentFlag.AlignVCenter)

    def set_state(self, state: ClientRowState) -> None:
        self._connects = state.offers_connect
        if state.outdated:
            status = strings.ASSISTANT_OUTDATED
        elif state.configured:
            status = strings.ASSISTANT_CONFIGURED
        else:
            status = strings.ASSISTANT_NOT_CONFIGURED
        self.status_label.setText(status)
        self.button.setText(
            strings.ASSISTANT_CONNECT if state.offers_connect else strings.ASSISTANT_DISCONNECT
        )
        # Sin cliente en el sistema no hay nada que conectar ni que quitar
        self.button.setEnabled(state.available)
        self.hint_label.setText(state.hint)
        self.hint_label.setVisible(bool(state.hint))


class CheckRow(QWidget):
    def __init__(self, label: str, detail: str, status: str, parent: QWidget | None = None):
        super().__init__(parent)
        icon_name, color = _CHECK_ICONS.get(status, _CHECK_ICONS["skipped"])
        self.status = status
        self.name_label = make_label(label, role="value")
        self.detail_label = make_label(detail, role="muted")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(icon_label(icon_name, color))
        layout.addWidget(self.name_label)
        layout.addWidget(self.detail_label, 1)


class AssistantView(QWidget):
    connect_desktop = Signal()
    disconnect_desktop = Signal()
    connect_code = Signal()
    disconnect_code = Signal()
    verify_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.desktop_row = ClientRow(strings.ASSISTANT_DESKTOP)
        self.code_row = ClientRow(strings.ASSISTANT_CODE)
        self.verify_button = QPushButton(strings.ASSISTANT_VERIFY)
        self.last_connection_label: QLabel = make_label("", role="muted")
        self.check_rows: list[CheckRow] = []
        self._checks_layout = QVBoxLayout()
        self._checks_layout.setContentsMargins(0, 0, 0, 0)
        self._checks_layout.setSpacing(8)

        self.desktop_row.clicked.connect(
            lambda connect: (self.connect_desktop if connect else self.disconnect_desktop).emit()
        )
        self.code_row.clicked.connect(
            lambda connect: (self.connect_code if connect else self.disconnect_code).emit()
        )
        self.verify_button.clicked.connect(self.verify_requested)

        root = QVBoxLayout(self)
        root.setContentsMargins(PAGE_MARGIN, PAGE_MARGIN_TOP, PAGE_MARGIN, PAGE_MARGIN_BOTTOM)
        root.setSpacing(FORM_PAGE_GAP)
        root.addWidget(self._build_header())
        root.addWidget(self._build_scroll(), 1)

    def _build_header(self) -> QFrame:
        header = QFrame()
        header.setProperty("role", "page-header")
        layout = QVBoxLayout(header)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(make_label(strings.ASSISTANT_PAGE_TITLE, role="page-title"))
        layout.addWidget(make_label(strings.ASSISTANT_PAGE_SUBTITLE, role="purpose"))
        return header

    def _build_scroll(self) -> QScrollArea:
        column = QWidget()
        column.setMaximumWidth(COLUMN_WIDTH)
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        layout.addWidget(self.desktop_row)
        layout.addWidget(self.code_row)
        layout.addSpacing(SECTION_GAP - 12)
        verify_bar = QHBoxLayout()
        verify_bar.addWidget(self.verify_button)
        verify_bar.addStretch(1)
        layout.addLayout(verify_bar)
        layout.addLayout(self._checks_layout)
        layout.addSpacing(SECTION_GAP - 12)
        layout.addWidget(self.last_connection_label)
        layout.addStretch(1)

        content = QWidget()
        row = QHBoxLayout(content)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(column, 100, Qt.AlignmentFlag.AlignTop)
        row.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(content)
        return scroll

    def set_state(self, state: AssistantState) -> None:
        self.desktop_row.set_state(state.desktop)
        self.code_row.set_state(state.code)
        self.last_connection_label.setText(state.last_connection)
        self.verify_button.setEnabled(not state.verifying)
        self._show_checks(state)

    def _show_checks(self, state: AssistantState) -> None:
        for row in self.check_rows:
            self._checks_layout.removeWidget(row)
            row.deleteLater()
        self.check_rows = []
        for check in state.checks or ():
            detail = check.detail
            if check.status.value == "skipped":
                detail = detail or strings.ASSISTANT_CHECK_SKIPPED
            row = CheckRow(
                strings.ASSISTANT_CHECK_LABELS.get(check.name.value, check.name.value),
                detail,
                check.status.value,
            )
            self._checks_layout.addWidget(row)
            self.check_rows.append(row)
