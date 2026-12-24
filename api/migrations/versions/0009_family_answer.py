"""the family answers a proposal from its page

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-22 00:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("matches", sa.Column("sent_note", sa.Text(), nullable=True))
    op.add_column(
        "matches", sa.Column("family_accepted_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("matches", "family_accepted_at")
    op.drop_column("matches", "sent_note")
