"""Errors raised by the companies use cases."""


class DuplicateCompanyNameError(ValueError):
    """Another company already uses this name (ignoring case and repeated spaces)."""

    def __init__(self, name: str) -> None:
        self.name = name
        super().__init__(f"a company named {name!r} already exists")


class ContextTooLongError(ValueError):
    """The AI context is longer than the limit (``length`` counts the trimmed text)."""

    def __init__(self, length: int, limit: int) -> None:
        self.length = length
        self.limit = limit
        super().__init__(f"ai context too long ({length} > {limit} characters)")
