"""Tool errors the assistant can read (``ToolError`` is never masked)."""

from collections.abc import Iterator
from contextlib import contextmanager

from fastmcp.exceptions import ToolError
from sqlalchemy.exc import OperationalError

from contabilizador.companies.domain.company import Company
from contabilizador.composition import Services
from contabilizador.mcp_server import texts


def require_company(services: Services, company_id: int) -> Company:
    company = services.companies.get(company_id)
    if company is None:
        raise ToolError(texts.COMPANY_NOT_FOUND.format(company_id=company_id))
    return company


@contextmanager
def database_lock_as_tool_error() -> Iterator[None]:
    """The app kept the write lock longer than ``busy_timeout``. The transaction was
    already rolled back when the error got here, so nothing was written."""
    try:
        yield
    except OperationalError as error:
        if "database is locked" not in str(error):
            raise
        raise ToolError(texts.DATABASE_LOCKED) from error
