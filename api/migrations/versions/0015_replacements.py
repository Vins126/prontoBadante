"""a request can be the replacement of another one

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-23 00:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("care_requests", sa.Column("replaces_request_id", sa.Uuid(), nullable=True))
    op.add_column(
        "care_requests",
        sa.Column(
            "replacement_type",
            sa.Enum(
                "temporary", "permanent", name="replacement_type", native_enum=False, length=32
            ),
            nullable=True,
        ),
    )
    op.create_index(
        op.f("ix_care_requests_replaces_request_id"), "care_requests", ["replaces_request_id"]
    )
    op.create_foreign_key(
        op.f("fk_care_requests_replaces_request_id_care_requests"),
        "care_requests",
        "care_requests",
        ["replaces_request_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_care_requests_replaces_request_id_care_requests"),
        "care_requests",
        type_="foreignkey",
    )
    op.drop_index(op.f("ix_care_requests_replaces_request_id"), table_name="care_requests")
    op.drop_column("care_requests", "replacement_type")
    op.drop_column("care_requests", "replaces_request_id")
