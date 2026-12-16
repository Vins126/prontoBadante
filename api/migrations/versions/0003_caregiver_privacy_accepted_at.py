"""caregiver privacy_accepted_at

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-16 00:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Record when the caregiver accepted the privacy notice (GDPR accountability).
    op.add_column(
        "caregivers", sa.Column("privacy_accepted_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("caregivers", "privacy_accepted_at")
