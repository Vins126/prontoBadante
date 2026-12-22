"""when a request was closed, and what stays after its erasure

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-22 00:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "care_requests", sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.execute(
        "UPDATE care_requests SET closed_at = updated_at WHERE status IN ('closed', 'cancelled')"
    )
    op.create_table(
        "past_outcomes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("year", sa.SmallInteger(), nullable=False),
        sa.Column("care_type", sa.String(length=20), nullable=False),
        sa.Column("outcome", sa.String(length=20), nullable=False),
        sa.Column("follow_up_status", sa.String(length=20), nullable=True),
        sa.Column("rank", sa.SmallInteger(), nullable=True),
        sa.Column("criterion_scores", postgresql.JSONB(), nullable=False),
        sa.Column("model", sa.String(length=120), nullable=False),
        sa.Column("prompt_version", sa.String(length=40), nullable=False),
        sa.Column("weights_version", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_past_outcomes")),
    )


def downgrade() -> None:
    op.drop_table("past_outcomes")
    op.drop_column("care_requests", "closed_at")
