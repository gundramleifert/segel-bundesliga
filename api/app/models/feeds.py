"""The news of other sites, gathered from their feeds — Stories R-5, B-25.

* :class:`Feed` — an address editorial names (RSS or Atom), with the label a reader sees,
  optionally the club whose news it is, and how its last fetch went.
* :class:`FeedItem` — one headline of a feed: **a cache that links out** — title, date,
  the feed's own short summary as plain text, the link. Never edited here, never a post;
  at most `feeds.ITEMS_PER_FEED` per feed, the rest dropped (`app/services/feeds.py`).
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.org import Club


class Feed(Base, TimestampMixin):
    """A feed of another site's, kept by the site's editorial (Story R-5)."""

    __tablename__ = "feed"

    id: Mapped[int] = mapped_column(primary_key=True)
    url: Mapped[str] = mapped_column(String(2000), unique=True)
    # The source as a reader sees it beside a headline: *MYCR*.
    label: Mapped[str] = mapped_column(String(80))
    # The club whose news it is, if any.
    club_id: Mapped[int | None] = mapped_column(
        ForeignKey("club.id", ondelete="SET NULL"), default=None
    )
    position: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # The last fetch, good or bad — the hourly round asks for the feeds not fetched since.
    fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    # Why the last fetch failed, as a code the office words (`outside.Refused.reason`,
    # `not-a-feed`) and what the other side said; both empty after a good one.
    error: Mapped[str | None] = mapped_column(String(40), default=None)
    error_detail: Mapped[str | None] = mapped_column(String(300), default=None)

    club: Mapped[Club | None] = relationship()


class FeedItem(Base):
    """One gathered headline (Story B-25) — linking out to the article on its own site."""

    __tablename__ = "feed_item"
    __table_args__ = (UniqueConstraint("feed_id", "key", name="uq_feed_item_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    feed_id: Mapped[int] = mapped_column(ForeignKey("feed.id", ondelete="CASCADE"), index=True)
    # Who the item is: a hash of its GUID, else of its link — a feed that sends it again
    # finds it (`feeds.key_of`).
    key: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(500))
    link: Mapped[str] = mapped_column(String(2000))
    # The feed's own summary, plain text, at most `feeds.SUMMARY_CHARS`.
    summary: Mapped[str | None] = mapped_column(String(400), default=None)
    # The feed's date, in UTC; without one, or one in the future, when it was first seen.
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)

    feed: Mapped[Feed] = relationship()
