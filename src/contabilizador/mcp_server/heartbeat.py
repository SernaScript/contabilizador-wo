"""Records which MCP client connected, so the app can show a real "last connection"."""

import logging
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

import mcp_types as mt
from fastmcp.server.middleware.middleware import CallNext, Middleware, MiddlewareContext

from contabilizador.composition import utc_now
from contabilizador.mcp_server.status import ConnectionStatus, write_status

logger = logging.getLogger(__name__)


class HeartbeatMiddleware(Middleware):
    """Writes the client name/version once per process, on the first request that has them."""

    def __init__(self, path: Path, *, clock: Callable[[], datetime] = utc_now) -> None:
        self._path = path
        self._clock = clock
        self._written = False

    async def on_request(
        self,
        context: MiddlewareContext[mt.Request[Any, Any]],
        call_next: CallNext[mt.Request[Any, Any], Any],
    ) -> Any:
        if not self._written:
            self._record(context)
        return await call_next(context)

    def _record(self, context: MiddlewareContext[mt.Request[Any, Any]]) -> None:
        client = _client_info(context)
        if client is None:
            return
        try:
            write_status(self._path, ConnectionStatus(client.name, client.version, self._clock()))
        except OSError:
            # Una peticion nunca falla por el latido; se reintenta en la siguiente
            logger.warning("could not write %s", self._path, exc_info=True)
            return
        self._written = True


def _client_info(context: MiddlewareContext[mt.Request[Any, Any]]) -> mt.Implementation | None:
    ctx = context.fastmcp_context
    if ctx is None:
        return None
    try:
        params = ctx.session.client_params
    except RuntimeError:  # todavia no hay sesion MCP
        return None
    return params.client_info if params is not None else None
