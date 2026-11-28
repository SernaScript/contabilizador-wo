"""Last MCP client connection, shared with the app through a small JSON file.

Standard library only: the app reads it without loading FastMCP.
"""

import json
import os
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

STATUS_FILENAME = "mcp_status.json"


@dataclass(frozen=True, slots=True)
class ConnectionStatus:
    client_name: str
    client_version: str
    connected_at: datetime


def write_status(path: Path, status: ConnectionStatus) -> None:
    """Writes a temp file next to ``path`` and replaces it, so a reader never sees half a file.

    Raises:
        OSError: the folder is missing or not writable.
    """
    payload = json.dumps(
        {
            "client_name": status.client_name,
            "client_version": status.client_version,
            "connected_at": status.connected_at.isoformat(),
        }
    )
    descriptor, temp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    temp_path = Path(temp_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(payload)
        temp_path.replace(path)
    except BaseException:
        temp_path.unlink(missing_ok=True)
        raise


def read_status(path: Path) -> ConnectionStatus | None:
    """``None`` when the file is missing, unreadable or not a status this module wrote."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    name, version, connected_at = (
        data.get("client_name"),
        data.get("client_version"),
        data.get("connected_at"),
    )
    if not (isinstance(name, str) and isinstance(version, str) and isinstance(connected_at, str)):
        return None
    try:
        return ConnectionStatus(name, version, datetime.fromisoformat(connected_at))
    except ValueError:
        return None
