"""How a client starts the MCP server: the same interpreter and data dir as the app."""

import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from contabilizador.shared.paths import DATA_DIR_ENV_VAR

SERVER_MODULE = "contabilizador.mcp_server"


@dataclass(frozen=True, slots=True)
class LaunchSpec:
    command: str
    args: tuple[str, ...]
    env: Mapping[str, str]


def server_launch_spec(data_dir: Path) -> LaunchSpec:
    """The data dir goes absolute: the client starts the server from its own folder."""
    # El servidor abre la misma base que la app porque recibe su carpeta de datos
    return LaunchSpec(
        sys.executable, ("-m", SERVER_MODULE), {DATA_DIR_ENV_VAR: str(data_dir.resolve())}
    )
