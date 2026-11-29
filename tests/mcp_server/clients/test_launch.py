import sys
from pathlib import Path

import pytest

from contabilizador.mcp_server.clients.launch import SERVER_MODULE, server_launch_spec
from contabilizador.shared.paths import DATA_DIR_ENV_VAR


def test_the_spec_uses_the_app_interpreter_and_module(tmp_path: Path) -> None:
    spec = server_launch_spec(tmp_path)

    assert (spec.command, spec.args) == (sys.executable, ("-m", SERVER_MODULE))


def test_a_relative_data_dir_becomes_absolute(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # El cliente arranca el servidor desde otra carpeta: una ruta relativa apuntaria a otra base
    monkeypatch.chdir(tmp_path)

    spec = server_launch_spec(Path("datos"))

    data_dir = Path(spec.env[DATA_DIR_ENV_VAR])
    assert data_dir.is_absolute()
    assert data_dir == (tmp_path / "datos").resolve()
