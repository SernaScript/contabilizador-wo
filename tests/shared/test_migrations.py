import sqlite3
from pathlib import Path

from alembic import command
from sqlalchemy import inspect

from contabilizador.shared.db import create_engine_for
from contabilizador.shared.migrations_runner import alembic_config, upgrade_to_head


def test_upgrade_to_head_creates_version_table(tmp_path: Path) -> None:
    db_path = tmp_path / "data.db"
    upgrade_to_head(db_path)
    engine = create_engine_for(db_path)
    assert "alembic_version" in inspect(engine).get_table_names()
    engine.dispose()


def test_upgrade_to_head_is_idempotent(tmp_path: Path) -> None:
    db_path = tmp_path / "data.db"
    upgrade_to_head(db_path)
    upgrade_to_head(db_path)


EXPECTED_TABLES = {
    "companies",
    "supplier_configs",
    "supplier_products",
    "products",
    "cost_centers",
    "invoices",
    "invoice_lines",
    "line_mapping_memory",
    "export_consecutives",
    "export_batches",
    "export_batch_documents",
}


def test_upgrade_to_head_creates_every_module_table(tmp_path: Path) -> None:
    db_path = tmp_path / "data.db"
    upgrade_to_head(db_path)
    engine = create_engine_for(db_path)
    assert set(inspect(engine).get_table_names()) >= EXPECTED_TABLES
    engine.dispose()


def test_migrated_schema_matches_orm_metadata(tmp_path: Path) -> None:
    # Si el ORM cambia sin nueva revision, autogenerate detectaria diferencias
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    import contabilizador.catalog.infrastructure.orm
    import contabilizador.companies.infrastructure.orm
    import contabilizador.exports.infrastructure.orm
    import contabilizador.invoices.infrastructure.orm
    import contabilizador.suppliers.infrastructure.orm  # noqa: F401
    from contabilizador.shared.db import Base

    db_path = tmp_path / "data.db"
    upgrade_to_head(db_path)
    engine = create_engine_for(db_path)
    with engine.connect() as connection:
        context = MigrationContext.configure(connection, opts={"render_as_batch": True})
        assert compare_metadata(context, Base.metadata) == []
    engine.dispose()


def test_upgrade_from_0002_keeps_rows_and_fills_defaults(tmp_path: Path) -> None:
    db_path = tmp_path / "old.db"
    command.upgrade(alembic_config(db_path), "0002_initial_schema")
    connection = sqlite3.connect(db_path)
    connection.executescript(
        """
        insert into companies (id, name, internal_third_party_id, warehouse, unit, payment_form)
            values (1, 'ACME', '1', 'Principal', 'Und.', 'Credito');
        insert into supplier_configs (id, company_id, nit, name, default_product_code)
            values (1, 1, '900123456', 'PROVEEDOR', 'P1');
        insert into supplier_products (id, supplier_config_id, position, product_code)
            values (1, 1, 0, 'P1');
        insert into invoices (id, company_id, cufe, kind, status, supplier_nit, supplier_name,
            supplier_prefix, supplier_number, issue_date, payable_amount, source_file, imported_at)
            values (1, 1, 'cufe-1', 'invoice', 'pending', '900123456', 'PROVEEDOR', 'FE', '1',
            '2026-01-01', '100', 'a.xml', '2026-01-01 00:00:00');
        insert into invoice_lines (id, invoice_id, position, description, quantity,
            line_extension_amount, tax_percent, product_code)
            values (1, 1, 0, 'papel', '1', '100', '19', 'P1');
        insert into line_mapping_memory (id, company_id, supplier_nit, normalized_description,
            product_code) values (1, 1, '900123456', 'papel', 'P1');
        """
    )
    connection.commit()
    connection.close()

    upgrade_to_head(db_path)

    connection = sqlite3.connect(db_path)
    rows = connection.execute(
        "select c.ai_context, s.origin, l.mapping_origin, m.origin, l.product_code "
        "from companies c, supplier_configs s, invoice_lines l, line_mapping_memory m"
    ).fetchall()
    connection.close()
    assert rows == [("", "user", "user", "user", "P1")]
