import subprocess
import sys


def test_config_connectors_do_not_import_fastmcp() -> None:
    # La página del asistente los importa al arrancar la app: FastMCP tarda ~1 s en cargar
    out = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, contabilizador.mcp_server.clients.desktop_config, "
            "contabilizador.mcp_server.clients.claude_code; print('fastmcp' in sys.modules)",
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    assert out == "False"
