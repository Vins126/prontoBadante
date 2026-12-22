"""street address and coordinates of care recipients and caregivers

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-22 00:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("care_recipients", "caregivers")


def upgrade() -> None:
    # All optional: who does not find the street gives only the municipality (ADR 0007).
    for table in TABLES:
        op.add_column(table, sa.Column("street", sa.String(length=200), nullable=True))
        op.add_column(table, sa.Column("house_number", sa.String(length=20), nullable=True))
        op.add_column(table, sa.Column("postal_code", sa.String(length=5), nullable=True))
        op.add_column(table, sa.Column("lat", sa.Float(), nullable=True))
        op.add_column(table, sa.Column("lon", sa.Float(), nullable=True))


def downgrade() -> None:
    for table in TABLES:
        for column in ("lon", "lat", "postal_code", "house_number", "street"):
            op.drop_column(table, column)
