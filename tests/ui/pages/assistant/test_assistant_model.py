from datetime import UTC, datetime

from contabilizador.mcp_server.status import ConnectionStatus
from contabilizador.shared import strings
from contabilizador.ui.pages.assistant.model import format_last_connection


def _local(day: int, hour: int, minute: int, month: int = 11) -> datetime:
    """A moment given on the wall clock of the machine running the test."""
    return datetime(2026, month, day, hour, minute).astimezone()


NOW = _local(28, 12, 0)


def _status(connected_at: datetime) -> ConnectionStatus:
    return ConnectionStatus("claude-code", "2.1.0", connected_at)


def test_never_connected_has_its_own_text() -> None:
    assert format_last_connection(None, NOW) == strings.ASSISTANT_NEVER_CONNECTED


def test_format_last_connection_today_yesterday_and_older() -> None:
    today = format_last_connection(_status(_local(28, 9, 40)), NOW)
    yesterday = format_last_connection(_status(_local(27, 18, 5)), NOW)
    older = format_last_connection(_status(_local(20, 9, 40)), NOW)

    assert today == "Última conexión: claude-code 2.1.0 · hoy 9:40"
    assert yesterday == "Última conexión: claude-code 2.1.0 · ayer 18:05"
    assert older == "Última conexión: claude-code 2.1.0 · 20/11/2026 9:40"


def test_utc_timestamps_are_shown_in_local_time() -> None:
    moment = datetime(2026, 11, 28, 14, 40, tzinfo=UTC)
    local = moment.astimezone()

    text = format_last_connection(_status(moment), local.replace(hour=23, minute=59))

    assert text.endswith(f"hoy {local.hour}:{local.minute:02d}")
