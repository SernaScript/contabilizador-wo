"""Entry point the MCP clients spawn: ``python -m contabilizador.mcp_server`` (stdio)."""

import logging
import sys

from contabilizador.composition import build_services
from contabilizador.mcp_server.server import build_server
from contabilizador.mcp_server.status import STATUS_FILENAME
from contabilizador.shared.paths import default_database_path, user_data_dir


def main() -> None:
    # stdout lleva solo tramas del protocolo: todo log va a stderr
    logging.basicConfig(
        stream=sys.stderr,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    services = build_services(default_database_path())
    try:
        server = build_server(services, status_path=user_data_dir() / STATUS_FILENAME)
        server.run(transport="stdio", show_banner=False)
    finally:
        services.close()


if __name__ == "__main__":
    main()
