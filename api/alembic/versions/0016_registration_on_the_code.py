"""A registration's name and date of birth wait with its code until it is redeemed (Story
Z-4): no account before the address is proven.

Revision ID: 0016_registration_on_the_code
Revises: 0015_sign_in_attempts
Create Date: 2027-01-01
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0016_registration_on_the_code"
down_revision: str | None = "0015_sign_in_attempts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("login_code", sa.Column("first_name", sa.String(length=80), nullable=True))
    op.add_column("login_code", sa.Column("last_name", sa.String(length=80), nullable=True))
    op.add_column("login_code", sa.Column("birth_date", sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column("login_code", "birth_date")
    op.drop_column("login_code", "last_name")
    op.drop_column("login_code", "first_name")
