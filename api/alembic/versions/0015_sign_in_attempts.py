"""Codes and registrations asked for, counted per address and per client across the API's
processes (Stories Z-1, Z-4).

Revision ID: 0015_sign_in_attempts
Revises: 0014_organizers_are_members
Create Date: 2027-01-01
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0015_sign_in_attempts"
down_revision: str | None = "0014_organizers_are_members"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "sign_in_attempt",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sign_in_attempt")),
    )
    op.create_index(
        "ix_sign_in_attempt_key_created_at", "sign_in_attempt", ["key", "created_at"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_sign_in_attempt_key_created_at", table_name="sign_in_attempt")
    op.drop_table("sign_in_attempt")
