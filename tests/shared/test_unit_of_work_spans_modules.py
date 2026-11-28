from collections.abc import Iterator
from pathlib import Path

import pytest

from contabilizador.composition import Services, build_services


@pytest.fixture
def services(tmp_path: Path) -> Iterator[Services]:
    built = build_services(tmp_path / "app.db")
    yield built
    built.close()


def _company_id(services: Services) -> int:
    company_id = services.create_company.execute("ACME", "1").id
    assert company_id is not None
    return company_id


def test_rollback_discards_company_catalog_and_supplier_writes(services: Services) -> None:
    cid = _company_id(services)
    with pytest.raises(RuntimeError), services.unit_of_work.transaction():
        services.save_product.execute(cid, "P1", "Papel")
        services.configure_supplier.execute(cid, "900", "Prov", ["P1"], "P1")
        services.update_company.execute(cid, name="OTRA")
        raise RuntimeError("boom")
    assert services.list_products.execute(cid) == []
    assert services.list_supplier_configs.execute(cid) == []
    company = services.companies.get(cid)
    assert company is not None
    assert company.name == "ACME"


def test_reads_inside_a_transaction_see_its_writes(services: Services) -> None:
    cid = _company_id(services)
    with services.unit_of_work.transaction():
        services.save_product.execute(cid, "P1", "Papel")
        assert [p.code for p in services.list_products.execute(cid)] == ["P1"]


def test_connections_wait_for_a_locked_database(services: Services) -> None:
    with services.engine.connect() as conn:
        assert conn.exec_driver_sql("PRAGMA busy_timeout").scalar() == 5000
