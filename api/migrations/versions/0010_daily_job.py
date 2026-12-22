"""one daily job per day, however many workers ask for it

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-22 00:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "uq_jobs_daily_day",
        "jobs",
        [sa.text("(payload ->> 'day')")],
        unique=True,
        postgresql_where=sa.text("kind = 'daily'"),
    )


def downgrade() -> None:
    op.drop_index("uq_jobs_daily_day", table_name="jobs")
