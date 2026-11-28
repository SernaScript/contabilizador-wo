"""Tool errors the assistant can read (``ToolError`` is never masked)."""

from fastmcp.exceptions import ToolError

from contabilizador.companies.domain.company import Company
from contabilizador.composition import Services
from contabilizador.mcp_server import texts


def require_company(services: Services, company_id: int) -> Company:
    company = services.companies.get(company_id)
    if company is None:
        raise ToolError(texts.COMPANY_NOT_FOUND.format(company_id=company_id))
    return company
