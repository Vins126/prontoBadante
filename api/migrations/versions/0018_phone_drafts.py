"""answers given by voice, waiting for an operator

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-23 00:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "phone_drafts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("phone", sa.String(length=24), nullable=False),
        sa.Column("answers", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_phone_drafts")),
        sa.UniqueConstraint("phone", name=op.f("uq_phone_drafts_phone")),
    )


def downgrade() -> None:
    op.drop_table("phone_drafts")
