"""The server's name in every client config, importable without loading FastMCP."""

from importlib.metadata import PackageNotFoundError, version

SERVER_NAME = "contabilizador-wo"
# Nombre con el que se presenta la verificacion de la app: el latido no lo registra
VERIFY_CLIENT_NAME = "contabilizador-wo-verify"
DISTRIBUTION_NAME = "contabilizador"


def app_version() -> str:
    """The installed app version, or ``"0"`` when there is no package metadata."""
    try:
        return version(DISTRIBUTION_NAME)
    except PackageNotFoundError:
        return "0"
