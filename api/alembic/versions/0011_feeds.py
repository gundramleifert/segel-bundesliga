"""The news of other sites, gathered from their feeds (Stories R-5, B-25).

Two new tables — the feeds editorial names and their headlines, a cache that links out —
and a page's mark that it lists them. Nothing that exists is rewritten; no site has a feed
until its editorial adds one.

Revision ID: 0011_feeds
Revises: 0010_site_about
Create Date: 2026-12-13
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0011_feeds"
down_revision: str | None = "0010_site_about"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "feed",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("url", sa.String(length=2000), nullable=False),
        sa.Column("label", sa.String(length=80), nullable=False),
        sa.Column("club_id", sa.Integer(), nullable=True),
        sa.Column("position", sa.Integer(), server_default="0", nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error", sa.String(length=40), nullable=True),
        sa.Column("error_detail", sa.String(length=300), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["club_id"], ["club.id"], name="fk_feed_club_id_club", ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_feed"),
        sa.UniqueConstraint("url", name="uq_feed_url"),
    )
    op.create_table(
        "feed_item",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("feed_id", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("link", sa.String(length=2000), nullable=False),
        sa.Column("summary", sa.String(length=400), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["feed_id"], ["feed.id"], name="fk_feed_item_feed_id_feed", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_feed_item"),
        sa.UniqueConstraint("feed_id", "key", name="uq_feed_item_key"),
    )
    op.create_index("ix_feed_item_feed_id", "feed_item", ["feed_id"])
    op.create_index("ix_feed_item_published_at", "feed_item", ["published_at"])
    op.add_column(
        "site_page",
        sa.Column("shows_feeds", sa.Boolean(), server_default="0", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("site_page", "shows_feeds")
    op.drop_index("ix_feed_item_published_at", table_name="feed_item")
    op.drop_index("ix_feed_item_feed_id", table_name="feed_item")
    op.drop_table("feed_item")
    op.drop_table("feed")
