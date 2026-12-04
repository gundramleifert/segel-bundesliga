"""A club page's header picture, a library entry (Story V-11).

Revision ID: 0007_club_header_media
Revises: 0006_event_sap_differences
Create Date: 2026-12-04
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0007_club_header_media"
down_revision: str | None = "0006_event_sap_differences"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("club", sa.Column("header_media_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_club_header_media_id_media_item",
        "club",
        "media_item",
        ["header_media_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_club_header_media_id_media_item", "club", type_="foreignkey")
    op.drop_column("club", "header_media_id")
