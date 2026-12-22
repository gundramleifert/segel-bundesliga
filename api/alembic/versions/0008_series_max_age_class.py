"""A series' oldest age class, for the juniors (Story V-18).

Revision ID: 0008_series_max_age_class
Revises: 0007_club_header_media
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0008_series_max_age_class"
down_revision: str | None = "0007_club_header_media"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("series", sa.Column("max_age_class", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("series", "max_age_class")
