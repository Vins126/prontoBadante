"""the caregiver confirms before the family is contacted

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-22 00:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("matches", sa.Column("ask_id", sa.Uuid(), nullable=True))
    op.add_column(
        "matches", sa.Column("caregiver_asked_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "matches", sa.Column("caregiver_confirmed_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("matches", "caregiver_confirmed_at")
    op.drop_column("matches", "caregiver_asked_at")
    op.drop_column("matches", "ask_id")
