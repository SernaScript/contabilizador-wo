"""Registers the server in Claude Desktop's ``claude_desktop_config.json``.

The file belongs to another application: only ``mcpServers["contabilizador-wo"]`` is
touched, a file that does not parse is never overwritten, and every write is atomic.
"""

import json
import os
import shutil
import sys
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from contabilizador.mcp_server.clients.launch import LaunchSpec
from contabilizador.mcp_server.server import SERVER_NAME

CONFIG_FILENAME = "claude_desktop_config.json"
BACKUP_SUFFIX = ".contabilizador-backup"
SERVERS_KEY = "mcpServers"


class InvalidDesktopConfigError(Exception):
    """The config file is not a JSON object with an object ``mcpServers``; nothing was
    written."""

    def __init__(self, path: Path, reason: str) -> None:
        super().__init__(f"{path}: {reason}")
        self.path = path


def desktop_config_path(
    *, platform: str = sys.platform, home: Path | None = None, env: Mapping[str, str] = os.environ
) -> Path | None:
    """``None`` where Claude Desktop does not exist (Linux) or Windows lacks ``APPDATA``."""
    if platform == "darwin":
        base = home if home is not None else Path.home()
        return base / "Library" / "Application Support" / "Claude" / CONFIG_FILENAME
    if platform == "win32" and (config_dir := _windows_config_dir(env)) is not None:
        return config_dir / CONFIG_FILENAME
    return None


def _windows_config_dir(env: Mapping[str, str]) -> Path | None:
    # La versión de la Microsoft Store (MSIX) redirige AppData a su paquete
    local = env.get("LOCALAPPDATA")
    if local:
        packaged = sorted(Path(local, "Packages").glob("Claude_*/LocalCache/Roaming/Claude"))
        for candidate in packaged:
            if candidate.is_dir():
                return candidate
    roaming = env.get("APPDATA")
    return Path(roaming, "Claude") if roaming else None


def is_configured(path: Path) -> bool:
    try:
        return SERVER_NAME in _servers(_load(path))
    except InvalidDesktopConfigError:
        return False


def connect(path: Path, spec: LaunchSpec) -> None:
    config = _load(path)
    _servers(config)[SERVER_NAME] = {
        "command": spec.command,
        "args": list(spec.args),
        "env": dict(spec.env),
    }
    _write(path, config)


def disconnect(path: Path) -> None:
    config = _load(path)
    servers = _servers(config)
    if SERVER_NAME not in servers:
        return
    del servers[SERVER_NAME]
    _write(path, config)


def _load(path: Path) -> dict[str, Any]:
    """Validated config; a missing file counts as empty."""
    try:
        # utf-8-sig: el Bloc de notas de Windows guarda con BOM
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return {}
    except UnicodeDecodeError as error:
        raise InvalidDesktopConfigError(path, f"not UTF-8 ({error})") from error
    try:
        config = json.loads(text)
    except json.JSONDecodeError as error:
        raise InvalidDesktopConfigError(path, f"invalid JSON ({error})") from error
    if not isinstance(config, dict):
        raise InvalidDesktopConfigError(path, "the root is not an object")
    if not isinstance(config.get(SERVERS_KEY, {}), dict):
        raise InvalidDesktopConfigError(path, f"{SERVERS_KEY} is not an object")
    return config


def _servers(config: dict[str, Any]) -> dict[str, Any]:
    return config.setdefault(SERVERS_KEY, {})


def _write(path: Path, config: dict[str, Any]) -> None:
    _back_up_once(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(config, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    # Archivo temporal en la misma carpeta + replace: nunca queda un archivo a medias
    fd, temp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    temp = Path(temp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        temp.replace(path)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise


def _back_up_once(path: Path) -> None:
    backup = path.with_name(path.name + BACKUP_SUFFIX)
    if path.exists() and not backup.exists():
        shutil.copy2(path, backup)
