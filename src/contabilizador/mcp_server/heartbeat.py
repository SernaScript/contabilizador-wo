"""Records which MCP client connected, so the app can show a real "last connection"."""

import logging
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

import mcp_types as mt
from fastmcp.server.middleware.middleware import CallNext, Middleware, MiddlewareContext
from fastmcp.tools.base import ToolResult

from contabilizador.composition import utc_now
from contabilizador.mcp_server.identity import VERIFY_CLIENT_NAME
from contabilizador.mcp_server.status import ConnectionStatus, write_status

logger = logging.getLogger(__name__)


class HeartbeatMiddleware(Middleware):
    """Writes the client name/version once per process, on the first tool call that has
    them. Listings and health checks (``claude mcp get``) never record a connection, nor
    does the app's own verification (``VERIFY_CLIENT_NAME``)."""

    def __init__(self, path: Path, *, clock: Callable[[], datetime] = utc_now) -> None:
        self._path = path
        self._clock = clock
        self._written = False

    async def on_call_tool(
        self,
        context: MiddlewareContext[mt.CallToolRequestParams],
        call_next: CallNext[mt.CallToolRequestParams, ToolResult],
    ) -> ToolResult:
        if not self._written:
            self._record(context)
        return await call_next(context)

    def _record(self, context: MiddlewareContext[Any]) -> None:
        client = _client_info(context)
        if client is None or client.name == VERIFY_CLIENT_NAME:
            return
        try:
            write_status(self._path, ConnectionStatus(client.name, client.version, self._clock()))
        except OSError:
            # Una llamada nunca falla por el latido; se reintenta en la siguiente
            logger.warning("could not write %s", self._path, exc_info=True)
            return
        self._written = True


def _client_info(context: MiddlewareContext[Any]) -> mt.Implementation | None:
    ctx = context.fastmcp_context
    if ctx is None:
        return None
    try:
        params = ctx.session.client_params
    except RuntimeError:  # todavia no hay sesion MCP
        return None
    return params.client_info if params is not None else None
