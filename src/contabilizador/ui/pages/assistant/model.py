"""What the Asistente IA page shows, as plain data (no Qt).

``verify`` is only imported for typing: it loads FastMCP, which the app must not pay for at
startup.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

from contabilizador.mcp_server.status import ConnectionStatus
from contabilizador.shared import strings

if TYPE_CHECKING:
    from contabilizador.mcp_server.clients.verify import CheckResult


@dataclass(frozen=True, slots=True)
class ClientRowState:
    """``outdated``: configured, but for another installation of the app (Claude Desktop
    only); the row offers Conectar again, which rewrites the entry."""

    available: bool
    configured: bool
    hint: str
    outdated: bool = False

    @property
    def offers_connect(self) -> bool:
        return not self.configured or self.outdated


@dataclass(frozen=True, slots=True)
class AssistantState:
    desktop: ClientRowState
    code: ClientRowState
    last_connection: str
    checks: tuple[CheckResult, ...] | None
    verifying: bool


def _local(moment: datetime) -> datetime:
    # El servidor guarda la hora en UTC; el usuario la lee en su hora local
    return moment.astimezone()


def format_last_connection(status: ConnectionStatus | None, now: datetime) -> str:
    if status is None:
        return strings.ASSISTANT_NEVER_CONNECTED
    connected = _local(status.connected_at)
    today = _local(now).date()
    clock = f"{connected.hour}:{connected.minute:02d}"
    days_ago = (today - connected.date()).days
    if days_ago == 0:
        when = f"hoy {clock}"
    elif days_ago == 1:
        when = f"ayer {clock}"
    else:
        when = f"{connected:%d/%m/%Y} {clock}"
    return f"Última conexión: {status.client_name} {status.client_version} · {when}"
