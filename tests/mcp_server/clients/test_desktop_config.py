import json
import stat
import sys
from pathlib import Path
from typing import Any

import pytest

from contabilizador.mcp_server.clients.desktop_config import (
    EntryState,
    InvalidDesktopConfigError,
    connect,
    desktop_config_path,
    disconnect,
    entry_state,
)
from contabilizador.mcp_server.clients.launch import LaunchSpec, server_launch_spec

SERVER = "contabilizador-wo"
SPEC = LaunchSpec(
    "/usr/bin/python3", ("-m", "contabilizador.mcp_server"), {"CONTABILIZADOR_DATA_DIR": "/datos"}
)
ENTRY = {
    "command": "/usr/bin/python3",
    "args": ["-m", "contabilizador.mcp_server"],
    "env": {"CONTABILIZADOR_DATA_DIR": "/datos"},
}
OTHER = {"command": "node", "args": ["server.js"], "env": {"TOKEN": "x"}}


def config_file(tmp_path: Path) -> Path:
    return tmp_path / "Claude" / "claude_desktop_config.json"


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def backup_of(path: Path) -> Path:
    return path.with_name(path.name + ".contabilizador-backup")


def assert_refused(cfg: Path, content: bytes) -> None:
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_bytes(content)

    with pytest.raises(InvalidDesktopConfigError) as raised:
        connect(cfg, SPEC)

    assert raised.value.path == cfg
    assert cfg.read_bytes() == content
    assert list(cfg.parent.iterdir()) == [cfg]


def test_connect_creates_missing_file(tmp_path: Path) -> None:
    cfg = config_file(tmp_path)

    connect(cfg, SPEC)

    expected = {"mcpServers": {SERVER: ENTRY}}
    assert cfg.read_text(encoding="utf-8") == json.dumps(expected, indent=2) + "\n"
    assert not backup_of(cfg).exists()


def test_connect_preserves_other_servers_and_keys(tmp_path: Path) -> None:
    cfg = config_file(tmp_path)
    write_json(cfg, {"mcpServers": {"other": OTHER}, "theme": "dark"})

    connect(cfg, SPEC)

    assert read_json(cfg) == {"mcpServers": {"other": OTHER, SERVER: ENTRY}, "theme": "dark"}
    assert sorted(p.name for p in cfg.parent.iterdir()) == [cfg.name, backup_of(cfg).name]


@pytest.mark.parametrize("content", [b'{"mcpServers": {', b'\xff{"theme": "dark"}'])
def test_connect_refuses_invalid_json_without_writing(tmp_path: Path, content: bytes) -> None:
    assert_refused(config_file(tmp_path), content)


def test_connect_refuses_a_root_that_is_not_an_object(tmp_path: Path) -> None:
    assert_refused(config_file(tmp_path), b'[{"mcpServers": {}}]')


def test_connect_refuses_non_object_mcp_servers(tmp_path: Path) -> None:
    assert_refused(config_file(tmp_path), b'{"mcpServers": []}')


def test_connect_accepts_a_bom(tmp_path: Path) -> None:
    cfg = config_file(tmp_path)
    cfg.parent.mkdir(parents=True)
    cfg.write_bytes(b"\xef\xbb\xbf" + json.dumps({"theme": "dark"}).encode("utf-8"))

    connect(cfg, SPEC)

    # json.loads rechaza un BOM: leerlo prueba que el archivo quedó sin él
    assert read_json(cfg) == {"theme": "dark", "mcpServers": {SERVER: ENTRY}}


def test_connect_backs_up_once(tmp_path: Path) -> None:
    cfg = config_file(tmp_path)
    write_json(cfg, {"theme": "dark"})
    original = cfg.read_bytes()

    connect(cfg, SPEC)
    connect(cfg, server_launch_spec(tmp_path / "otra"))

    assert backup_of(cfg).read_bytes() == original
    assert read_json(cfg)["mcpServers"][SERVER]["env"] == {
        "CONTABILIZADOR_DATA_DIR": str(tmp_path / "otra")
    }


def test_disconnect_leaves_the_rest_intact(tmp_path: Path) -> None:
    cfg = config_file(tmp_path)
    write_json(cfg, {"mcpServers": {"other": OTHER, SERVER: ENTRY}, "theme": "dark"})

    disconnect(cfg)

    assert read_json(cfg) == {"mcpServers": {"other": OTHER}, "theme": "dark"}


def test_disconnect_without_our_entry_writes_nothing_and_makes_no_backup(tmp_path: Path) -> None:
    cfg = config_file(tmp_path)
    cfg.parent.mkdir(parents=True)
    # Formato propio del usuario: cualquier reescritura lo cambiaria
    content = b'{"theme":"dark",  "mcpServers": {"other": {"command": "node"}}}'
    cfg.write_bytes(content)

    disconnect(cfg)

    assert cfg.read_bytes() == content
    assert list(cfg.parent.iterdir()) == [cfg]


def test_connect_and_disconnect_refuse_a_null_mcp_servers_without_writing(tmp_path: Path) -> None:
    cfg = config_file(tmp_path)
    content = b'{"mcpServers": null}'
    assert_refused(cfg, content)

    with pytest.raises(InvalidDesktopConfigError):
        disconnect(cfg)

    assert cfg.read_bytes() == content
    assert list(cfg.parent.iterdir()) == [cfg]
    assert entry_state(cfg, SPEC) is EntryState.MISSING


def test_disconnect_of_a_missing_file_does_nothing(tmp_path: Path) -> None:
    cfg = config_file(tmp_path)

    disconnect(cfg)

    assert not cfg.parent.exists()


def test_entry_state_follows_connect_and_disconnect(tmp_path: Path) -> None:
    cfg = config_file(tmp_path)
    assert entry_state(cfg, SPEC) is EntryState.MISSING

    connect(cfg, SPEC)
    assert entry_state(cfg, SPEC) is EntryState.CURRENT

    disconnect(cfg)
    assert entry_state(cfg, SPEC) is EntryState.MISSING


def test_entry_state_compares_the_stored_entry_with_the_launch_spec(tmp_path: Path) -> None:
    cfg = config_file(tmp_path)
    assert entry_state(cfg, SPEC) is EntryState.MISSING

    connect(cfg, SPEC)
    assert entry_state(cfg, SPEC) is EntryState.CURRENT

    # La app se movio o se reinstalo: otro interprete, otro modulo u otra carpeta de datos
    for changed in (
        {**ENTRY, "command": "/otra/python3"},
        {**ENTRY, "args": ["-m", "otro"]},
        {**ENTRY, "env": {"CONTABILIZADOR_DATA_DIR": "/otros-datos"}},
        {"command": ENTRY["command"], "args": ENTRY["args"]},
        "no es un objeto",
    ):
        write_json(cfg, {"mcpServers": {SERVER: changed, "other": OTHER}})
        assert entry_state(cfg, SPEC) is EntryState.OUTDATED, changed

    # Claves que no son del lanzamiento no cuentan
    write_json(cfg, {"mcpServers": {SERVER: {**ENTRY, "disabled": False}}})
    assert entry_state(cfg, SPEC) is EntryState.CURRENT

    cfg.write_bytes(b"{not json")
    assert entry_state(cfg, SPEC) is EntryState.MISSING


def test_connect_rewrites_an_outdated_entry_with_the_same_backup_and_atomic_rules(
    tmp_path: Path,
) -> None:
    cfg = config_file(tmp_path)
    old = {**ENTRY, "command": "/antes/python3"}
    write_json(cfg, {"mcpServers": {SERVER: old, "other": OTHER}, "theme": "dark"})
    original = cfg.read_bytes()

    connect(cfg, SPEC)

    assert read_json(cfg) == {"mcpServers": {SERVER: ENTRY, "other": OTHER}, "theme": "dark"}
    assert entry_state(cfg, SPEC) is EntryState.CURRENT
    assert backup_of(cfg).read_bytes() == original
    assert sorted(p.name for p in cfg.parent.iterdir()) == [cfg.name, backup_of(cfg).name]


def test_paths_with_spaces_and_accents_round_trip(tmp_path: Path) -> None:
    cfg = config_file(tmp_path)
    spec = server_launch_spec(tmp_path / "Contabilidad José Pérez")

    connect(cfg, spec)

    assert read_json(cfg)["mcpServers"][SERVER]["env"] == {
        "CONTABILIZADOR_DATA_DIR": str(tmp_path / "Contabilidad José Pérez")
    }
    # ensure_ascii=False: el nombre queda legible en el archivo
    assert "Contabilidad José Pérez" in cfg.read_text(encoding="utf-8")


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks need privileges on Windows")
def test_connect_writes_through_a_symlink(tmp_path: Path) -> None:
    real = tmp_path / "dotfiles" / "claude.json"
    write_json(real, {"theme": "dark"})
    cfg = config_file(tmp_path)
    cfg.parent.mkdir(parents=True)
    cfg.symlink_to(real)

    connect(cfg, SPEC)

    assert cfg.is_symlink()
    assert read_json(real) == {"theme": "dark", "mcpServers": {SERVER: ENTRY}}
    assert sorted(p.name for p in real.parent.iterdir()) == [real.name]


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX permission bits")
def test_connect_keeps_the_file_mode(tmp_path: Path) -> None:
    cfg = config_file(tmp_path)
    write_json(cfg, {"theme": "dark"})
    cfg.chmod(0o644)

    connect(cfg, SPEC)

    assert stat.S_IMODE(cfg.stat().st_mode) == 0o644


def test_desktop_config_path_per_platform(tmp_path: Path) -> None:
    home = tmp_path / "home"
    roaming = tmp_path / "AppData" / "Roaming"
    local = tmp_path / "AppData" / "Local"
    env = {"APPDATA": str(roaming), "LOCALAPPDATA": str(local)}
    name = "claude_desktop_config.json"
    classic = roaming / "Claude" / name
    msix = local / "Packages" / "Claude_pzs8sxrjxfjjc" / "LocalCache" / "Roaming" / "Claude"

    def windows_path() -> Path | None:
        return desktop_config_path(platform="win32", home=home, env=env)

    assert desktop_config_path(platform="darwin", home=home, env={}) == (
        home / "Library" / "Application Support" / "Claude" / name
    )
    assert desktop_config_path(platform="linux", home=home, env=env) is None
    assert desktop_config_path(platform="win32", home=home, env={}) is None

    # 4. Nada existe todavía: %APPDATA%\Claude
    assert windows_path() == classic
    # 3. Solo existe la carpeta MSIX
    msix.mkdir(parents=True)
    assert windows_path() == msix / name
    # 2. Migración: carpeta MSIX sin archivo y el archivo real en %APPDATA%
    write_json(classic, {"theme": "dark"})
    assert windows_path() == classic
    # 1. El archivo MSIX gana cuando existe
    write_json(msix / name, {})
    assert windows_path() == msix / name
