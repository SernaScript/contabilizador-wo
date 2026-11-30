"""Checks that the server starts and answers, the way a client launches it.

Spawns the real server over stdio and only lists and reads: no model call, no tokens.
"""

import asyncio
import logging
from dataclasses import dataclass
from enum import StrEnum

from fastmcp import Client
from fastmcp.client.transports import StdioTransport
from fastmcp.skills.client import SkillsClientExtension
from mcp_types import Implementation

from contabilizador.mcp_server.clients.launch import LaunchSpec
from contabilizador.mcp_server.identity import VERIFY_CLIENT_NAME, app_version

logger = logging.getLogger(__name__)

TOOLS_DETAIL = "{count} herramientas"
SKILLS_DETAIL = "{count} skills"
COMPANIES_DETAIL = "{count} empresas"
ONE_COMPANY_DETAIL = "1 empresa"


class CheckName(StrEnum):
    STARTS = "starts"
    PROTOCOL = "protocol"
    TOOLS = "tools"
    SKILLS = "skills"
    DATABASE = "database"


class CheckStatus(StrEnum):
    OK = "ok"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass(frozen=True, slots=True)
class CheckResult:
    name: CheckName
    status: CheckStatus
    detail: str


@dataclass(frozen=True, slots=True)
class VerifyReport:
    checks: tuple[CheckResult, ...]

    @property
    def ok(self) -> bool:
        return all(check.status is CheckStatus.OK for check in self.checks)


async def verify_server(spec: LaunchSpec, *, timeout: float = 20.0) -> VerifyReport:
    """Every check after the first failure is ``SKIPPED``."""
    transport = StdioTransport(spec.command, list(spec.args), env=dict(spec.env))
    passed: list[CheckResult] = []
    try:
        await _run_checks(transport, timeout, passed)
    except Exception as error:
        passed += _failure(error, passed)
    finally:
        # keep_alive deja vivo el subproceso al salir del cliente: hay que cerrarlo
        await transport.close()
    done = {check.name for check in passed}
    skipped = [CheckResult(name, CheckStatus.SKIPPED, "") for name in CheckName if name not in done]
    return VerifyReport((*passed, *skipped))


def run_verification(spec: LaunchSpec, *, timeout: float = 20.0) -> VerifyReport:
    return asyncio.run(verify_server(spec, timeout=timeout))


async def _run_checks(transport: StdioTransport, timeout: float, passed: list[CheckResult]) -> None:
    """Appends each check as it passes, so a failure belongs to the next one."""
    # Se presenta con su propio nombre para que el latido no la tome por un cliente real
    client_info = Implementation(name=VERIFY_CLIENT_NAME, version=app_version())
    async with Client(
        transport, timeout=timeout, client_info=client_info, extensions=[SkillsClientExtension()]
    ) as client:
        passed += [_ok(CheckName.STARTS), _ok(CheckName.PROTOCOL)]
        tools = await client.list_tools()
        passed.append(_ok(CheckName.TOOLS, TOOLS_DETAIL.format(count=len(tools))))
        skills = await client.list_skills()
        passed.append(_ok(CheckName.SKILLS, SKILLS_DETAIL.format(count=len(skills))))
        passed.append(_ok(CheckName.DATABASE, await _count_companies(client)))


def _failure(error: Exception, passed: list[CheckResult]) -> list[CheckResult]:
    if not passed:
        # Sin sesión: o el proceso no arrancó (OSError) o arrancó y no habla MCP
        if (spawn_error := _spawn_error(error)) is not None:
            return [_failed(CheckName.STARTS, spawn_error)]
        return [_ok(CheckName.STARTS), _failed(CheckName.PROTOCOL, error)]
    if len(passed) < len(CheckName):
        return [_failed(list(CheckName)[len(passed)], error)]
    # Todo pasó; un error al cerrar la sesión no cambia el resultado
    logger.debug("Error closing the verification session", exc_info=True)
    return []


async def _count_companies(client: Client) -> str:
    result = await client.call_tool("list_companies")
    # Un retorno que no es objeto llega envuelto como {"result": [...]}
    companies = (result.structured_content or {})["result"]
    count = len(companies)
    return ONE_COMPANY_DETAIL if count == 1 else COMPANIES_DETAIL.format(count=count)


def _spawn_error(error: BaseException) -> OSError | None:
    """The ``OSError`` that kept the process from starting, wherever the client wrapped it
    (``__cause__``/``__context__`` or an exception group)."""
    pending: list[BaseException] = [error]
    seen: set[int] = set()
    while pending:
        current = pending.pop()
        if id(current) in seen:
            continue
        seen.add(id(current))
        # TimeoutError hereda de OSError, pero significa que el proceso arrancó y no respondió
        if isinstance(current, OSError) and not isinstance(current, TimeoutError):
            return current
        if isinstance(current, BaseExceptionGroup):
            pending.extend(current.exceptions)
        pending.extend(e for e in (current.__cause__, current.__context__) if e is not None)
    return None


def _ok(name: CheckName, detail: str = "") -> CheckResult:
    return CheckResult(name, CheckStatus.OK, detail)


def _failed(name: CheckName, error: BaseException) -> CheckResult:
    return CheckResult(name, CheckStatus.FAILED, str(error) or type(error).__name__)
