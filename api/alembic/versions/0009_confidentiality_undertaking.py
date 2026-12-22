"""The confidentiality undertaking an account accepts before the site's admin takes
effect (Story A-18, issue #84).

Revision ID: 0009_confidentiality_undertaking
Revises: 0008_series_max_age_class
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0009_confidentiality_undertaking"
down_revision: str | None = "0008_series_max_age_class"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "confidentiality_undertaking",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("version", sa.String(length=32), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["app_user.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "version"),
    )
    op.create_index(
        op.f("ix_confidentiality_undertaking_user_id"),
        "confidentiality_undertaking",
        ["user_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_confidentiality_undertaking_user_id"), table_name="confidentiality_undertaking"
    )
    op.drop_table("confidentiality_undertaking")
