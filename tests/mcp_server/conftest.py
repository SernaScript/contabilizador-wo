from collections.abc import Iterator
from pathlib import Path

import pytest
from fastmcp import FastMCP

from contabilizador.composition import Services, build_services
from contabilizador.mcp_server.server import build_server
from contabilizador.mcp_server.status import STATUS_FILENAME
from tests.mcp_server.support import seed_pending_documents

COMPANY_NAME = "EMPRESA DEMO S.A.S"


@pytest.fixture
def services(tmp_path: Path) -> Iterator[Services]:
    services = build_services(tmp_path / "app.db")
    yield services
    services.close()


@pytest.fixture
def status_path(tmp_path: Path) -> Path:
    return tmp_path / STATUS_FILENAME


@pytest.fixture
def server(services: Services, status_path: Path) -> FastMCP:
    return build_server(services, status_path=status_path)


@pytest.fixture
def server_and_status_path(server: FastMCP, status_path: Path) -> tuple[FastMCP, Path]:
    return server, status_path


@pytest.fixture
def company_id(services: Services) -> int:
    company = services.create_company.execute(COMPANY_NAME, "1017")
    assert company.id is not None
    return company.id


@pytest.fixture
def seeded(services: Services, company_id: int, xml_fixtures_dir: Path) -> int:
    """Company id with the fixture documents imported."""
    seed_pending_documents(services, company_id, xml_fixtures_dir)
    return company_id
