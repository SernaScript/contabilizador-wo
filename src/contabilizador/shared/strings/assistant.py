"""Asistente IA page: connecting Claude Desktop and Claude Code to the MCP server."""

ASSISTANT_PAGE_TITLE = "Asistente IA"
ASSISTANT_PAGE_SUBTITLE = (
    "Conecta Claude para que configure proveedores, catálogo y facturas con tu visto bueno."
)
ASSISTANT_DESKTOP = "Claude Desktop"
ASSISTANT_CODE = "Claude Code"
ASSISTANT_CONFIGURED = "Configurado"
ASSISTANT_NOT_CONFIGURED = "No configurado"
# La entrada de Claude Desktop apunta a otra instalación (la app se movió o se reinstaló)
ASSISTANT_OUTDATED = "Desactualizado: vuelve a conectar"
ASSISTANT_CONNECT = "Conectar"
ASSISTANT_DISCONNECT = "Quitar"
ASSISTANT_DESKTOP_MISSING = "Claude Desktop no está disponible en este sistema."
ASSISTANT_CODE_MISSING = (
    "No encontramos el comando claude. Instala Claude Code y vuelve a abrir esta página."
)
ASSISTANT_RESTART_DESKTOP = "Listo. Reinicia Claude Desktop para que tome el cambio."
ASSISTANT_CODE_CONNECTED = "Listo. Claude Code ya puede usar el servidor."
ASSISTANT_VERIFY = "Verificar conexión"
ASSISTANT_CHECK_LABELS = {  # keyed by CheckName value
    "starts": "El servidor arranca",
    "protocol": "Responde al protocolo MCP",
    "tools": "Herramientas publicadas",
    "skills": "Skills publicadas",
    "database": "Base de datos accesible",
}
ASSISTANT_CHECK_SKIPPED = "No se ejecutó"
ASSISTANT_NEVER_CONNECTED = "Ningún cliente se ha conectado todavía."
ASSISTANT_INVALID_DESKTOP_CONFIG_TITLE = "No pudimos leer la configuración de Claude Desktop"
ASSISTANT_INVALID_DESKTOP_CONFIG_MESSAGE = (
    "El archivo no es JSON válido. No lo modificamos; revísalo o restáuralo y vuelve a intentar."
)
ASSISTANT_CLAUDE_CODE_FAILED_TITLE = "Claude Code no aceptó el cambio"
