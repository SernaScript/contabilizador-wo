"""company ai context and change origin

Revision ID: 0003_ai_context_and_origin
Revises: 0002_initial_schema
Create Date: 2026-11-28 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_ai_context_and_origin"
down_revision: str | None = "0002_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Solo columnas NOT NULL con server default: las filas existentes quedan intactas
    with op.batch_alter_table("companies", schema=None) as batch_op:
        batch_op.add_column(sa.Column("ai_context", sa.Text(), server_default="", nullable=False))
    with op.batch_alter_table("invoice_lines", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("mapping_origin", sa.String(length=20), server_default="user", nullable=False)
        )
    with op.batch_alter_table("line_mapping_memory", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("origin", sa.String(length=20), server_default="user", nullable=False)
        )
    with op.batch_alter_table("supplier_configs", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("origin", sa.String(length=20), server_default="user", nullable=False)
        )


def downgrade() -> None:
    with op.batch_alter_table("supplier_configs", schema=None) as batch_op:
        batch_op.drop_column("origin")
    with op.batch_alter_table("line_mapping_memory", schema=None) as batch_op:
        batch_op.drop_column("origin")
    with op.batch_alter_table("invoice_lines", schema=None) as batch_op:
        batch_op.drop_column("mapping_origin")
    with op.batch_alter_table("companies", schema=None) as batch_op:
        batch_op.drop_column("ai_context")
