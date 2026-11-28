"""Registers the server in Claude Code through its CLI (``claude mcp``), user scope."""

import shutil
import subprocess
from collections.abc import Callable

from contabilizador.mcp_server.clients.launch import LaunchSpec
from contabilizador.mcp_server.identity import SERVER_NAME

CLI_NAME = "claude"
CLI_TIMEOUT_SECONDS = 30


class ClaudeCodeError(Exception):
    """The ``claude`` CLI is missing, could not run or exited with an error. ``stderr`` is
    its error output (stdout when stderr is empty) or why it could not run."""

    def __init__(self, stderr: str) -> None:
        super().__init__(stderr or "claude CLI failed")
        self.stderr = stderr


def _run(command: list[str]) -> subprocess.CompletedProcess[str]:
    # utf-8 explícito: en Windows el locale no lo es y la salida trae rutas con tildes.
    # stdin cerrado: si el CLI pregunta algo, falla en vez de esperar hasta el timeout
    return subprocess.run(
        command,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=CLI_TIMEOUT_SECONDS,
        check=False,
    )


class ClaudeCodeConnector:
    def __init__(
        self,
        *,
        which: Callable[[str], str | None] = shutil.which,
        run: Callable[[list[str]], subprocess.CompletedProcess[str]] = _run,
    ) -> None:
        self._which = which
        self._run = run

    def available(self) -> bool:
        """Only looks ``claude`` up on PATH; never runs it."""
        return self._which(CLI_NAME) is not None

    def is_configured(self) -> bool:
        """``claude mcp get`` exits with 1 when no server has that name (any scope)."""
        claude = self._which(CLI_NAME)
        if claude is None:
            return False
        return self._invoke([claude, "mcp", "get", SERVER_NAME]).returncode == 0

    def connect(self, spec: LaunchSpec) -> None:
        # El nombre va antes de -e porque -e acepta varios valores
        env_options = [
            option for key, value in spec.env.items() for option in ("-e", f"{key}={value}")
        ]
        self._check(
            [
                "mcp",
                "add",
                "--scope",
                "user",
                SERVER_NAME,
                *env_options,
                "--",
                spec.command,
                *spec.args,
            ]
        )

    def disconnect(self) -> None:
        self._check(["mcp", "remove", "--scope", "user", SERVER_NAME])

    def _check(self, args: list[str]) -> None:
        claude = self._which(CLI_NAME)
        if claude is None:
            raise ClaudeCodeError(f"{CLI_NAME} not found on PATH")
        result = self._invoke([claude, *args])
        if result.returncode != 0:
            raise ClaudeCodeError(result.stderr.strip() or result.stdout.strip())

    def _invoke(self, command: list[str]) -> subprocess.CompletedProcess[str]:
        try:
            return self._run(command)
        except (subprocess.TimeoutExpired, OSError) as error:
            raise ClaudeCodeError(str(error)) from error
