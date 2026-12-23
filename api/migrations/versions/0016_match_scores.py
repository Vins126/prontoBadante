"""the scores of everybody judged in a search, not only of the first three

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-23 00:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "match_scores",
        sa.Column("match_id", sa.Uuid(), nullable=False),
        sa.Column("caregiver_id", sa.Uuid(), nullable=False),
        sa.Column("distance_km", sa.Double(), nullable=False),
        sa.Column("scores", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(
            ["match_id"],
            ["matches.id"],
            name=op.f("fk_match_scores_match_id_matches"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["caregiver_id"],
            ["caregivers.id"],
            name=op.f("fk_match_scores_caregiver_id_caregivers"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("match_id", "caregiver_id", name=op.f("pk_match_scores")),
    )
    op.create_index(op.f("ix_match_scores_caregiver_id"), "match_scores", ["caregiver_id"])


def downgrade() -> None:
    op.drop_table("match_scores")
