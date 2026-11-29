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
from enum import StrEnum
from pathlib import Path
from typing import Any

from contabilizador.mcp_server.clients.launch import LaunchSpec
from contabilizador.mcp_server.identity import SERVER_NAME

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
    """``None`` where Claude Desktop does not exist (Linux) or Windows has neither
    ``APPDATA`` nor an MSIX package folder."""
    if platform == "darwin":
        base = home if home is not None else Path.home()
        return base / "Library" / "Application Support" / "Claude" / CONFIG_FILENAME
    if platform == "win32":
        return _windows_config_path(env)
    return None


def _windows_config_path(env: Mapping[str, str]) -> Path | None:
    """Prefers the location that already holds the file: MSIX file, classic file, MSIX
    folder, classic folder."""
    # La versión de la Microsoft Store (MSIX) redirige AppData a su paquete, pero quien migró
    # del instalador clásico puede tener el archivo solo en el %APPDATA% real
    local = env.get("LOCALAPPDATA")
    packaged = (
        [
            folder / CONFIG_FILENAME
            for folder in sorted(Path(local, "Packages").glob("Claude_*/LocalCache/Roaming/Claude"))
            if folder.is_dir()
        ]
        if local
        else []
    )
    roaming = env.get("APPDATA")
    classic = [Path(roaming, "Claude", CONFIG_FILENAME)] if roaming else []
    existing = [path for path in (*packaged, *classic) if path.is_file()]
    candidates = [*existing, *packaged, *classic]
    return candidates[0] if candidates else None


class EntryState(StrEnum):
    """Our entry in the config, compared with how this app launches the server."""

    MISSING = "missing"
    CURRENT = "current"
    # Otro interprete, modulo o carpeta de datos: la app se movio o se reinstalo
    OUTDATED = "outdated"


def entry_state(path: Path, spec: LaunchSpec) -> EntryState:
    """``command``, ``args`` and ``env`` must match ``spec``; other keys do not count. A
    file that does not parse counts as missing (Conectar then explains why it cannot write)."""
    try:
        servers = _servers(_load(path))
    except InvalidDesktopConfigError:
        return EntryState.MISSING
    if SERVER_NAME not in servers:
        return EntryState.MISSING
    entry = servers[SERVER_NAME]
    expected = _entry(spec)
    if isinstance(entry, dict) and all(entry.get(key) == expected[key] for key in expected):
        return EntryState.CURRENT
    return EntryState.OUTDATED


def connect(path: Path, spec: LaunchSpec) -> None:
    """Adds our entry, or rewrites it when it is outdated."""
    config = _load(path)
    _servers(config)[SERVER_NAME] = _entry(spec)
    _write(path, config)


def _entry(spec: LaunchSpec) -> dict[str, Any]:
    return {"command": spec.command, "args": list(spec.args), "env": dict(spec.env)}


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
    # Un symlink (dotfiles) sigue siéndolo: se reemplaza el archivo al que apunta
    target = path.resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    data = (json.dumps(config, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    # Archivo temporal en la misma carpeta + replace: nunca queda un archivo a medias
    fd, temp_name = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.", suffix=".tmp")
    temp = Path(temp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if target.exists():
            # mkstemp crea con 0600: se conservan los permisos del original
            shutil.copymode(target, temp)
        temp.replace(target)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise


def _back_up_once(path: Path) -> None:
    backup = path.with_name(path.name + BACKUP_SUFFIX)
    if path.exists() and not backup.exists():
        shutil.copy2(path, backup)
