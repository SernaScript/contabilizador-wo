"""Who made a change: the user in the app, or the assistant through MCP."""

from enum import StrEnum


class ChangeOrigin(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"
