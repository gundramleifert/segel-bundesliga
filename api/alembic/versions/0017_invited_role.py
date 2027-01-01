"""A club's invitation carries the role it was sent for (Stories A-8, V-15): a club role for
someone outside the club is granted when they accept, not when it is named.

Revision ID: 0017_invited_role
Revises: 0016_registration_on_the_code
Create Date: 2027-01-01
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0017_invited_role"
down_revision: str | None = "0016_registration_on_the_code"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("club_membership", sa.Column("invited_role", sa.String(length=16), nullable=True))


def downgrade() -> None:
    op.drop_column("club_membership", "invited_role")
