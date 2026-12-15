"""default scoring weights

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-15 10:16:08.280253
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Frozen copy of app.matching.criteria.DEFAULT_WEIGHTS at the time of this migration.
WEIGHTS_V1 = {
    "skills_fit": 0.25,
    "experience": 0.15,
    "language": 0.15,
    "habits": 0.10,
    "religious_respect": 0.05,
    "intimate_care_preference": 0.05,
    "proximity": 0.15,
    "qualifications": 0.10,
}


def upgrade() -> None:
    table = sa.table(
        "scoring_weights",
        sa.column("version", sa.Integer),
        sa.column("weights", JSONB),
        sa.column("is_active", sa.Boolean),
    )
    op.bulk_insert(table, [{"version": 1, "weights": WEIGHTS_V1, "is_active": True}])


def downgrade() -> None:
    op.execute("DELETE FROM scoring_weights WHERE version = 1")
