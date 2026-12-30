"""What a site is, and its own pages — Stories A-16, R-4, A-17 (`docs/PLAN_CLUB_SITE.md`).

The same code runs the association's site and the clubs' (decided 2026-12-13 by the owner):
**the difference is configuration and rows, never code**. This module holds the rows:

* :class:`SiteSettings` — the one row that says what this installation is: its name, logo,
  contact, which pages are its legal notice and privacy policy, and the club whose site
  it is, if it is one.
* :class:`SitePage` — a page editorial writes (*Über uns*, *Satzung*): a top page is a
  chapter of a club's home page, its children are listed on it.

An old address — a WordPress permalink — is no table of its own: it is an `ExternalId` of
the post or page it became (source ``old-path``) — as is a page's path before it was
changed, so it always leads to the row's
*current* address (`app/services/site.py::old_address`).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, Boolean, CheckConstraint, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, reading

if TYPE_CHECKING:
    from app.models.editorial import MediaItem
    from app.models.org import Club


class SiteSettings(Base, TimestampMixin):
    """The site's profile — one row, ``id`` 1 (Story A-16).

    Everything a page names about the site comes from here, nothing from the code
    (`test_rules.py::test_the_code_names_no_site`). What the site *shows* is derived from
    its data, not switched: leagues while there are leagues, the club's home page while
    ``club_id`` names a club."""

    __tablename__ = "site_settings"
    __table_args__ = (CheckConstraint("id = 1", name="one_row"),)

    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    # The full name, as the legal notice and the home page's heading say it.
    name: Mapped[str] = mapped_column(String(200), default="")
    # The name in the top row, the crumb and the browser tab.
    short_name: Mapped[str] = mapped_column(String(80), default="")
    # A file the installation ships (`/brand/…`) or a library picture (`/api/media/…`).
    logo_url: Mapped[str | None] = mapped_column(String(500), default=None)
    # `#rrggbb`, laid over the stylesheet's accent; empty keeps the stylesheet's.
    accent: Mapped[str | None] = mapped_column(String(7), default=None)
    contact_email: Mapped[str | None] = mapped_column(String(254), default=None)
    press_email: Mapped[str | None] = mapped_column(String(254), default=None)
    # The postal address, lines separated by newlines.
    address: Mapped[str | None] = mapped_column(String(500), default=None)
    # Which of the site's pages is its legal notice (§ 5 DDG) and its privacy policy
    # (Art. 13 GDPR) — decided 2026-12-13 by the owner: legal texts are pages, written,
    # edited and imported as every page is, at their own path (`/impressum`,
    # `/datenschutz`), never fields or code. A page named here cannot be unpublished or
    # deleted (`site-page-is-legal`): a site is never without them.
    legal_notice_page_id: Mapped[int | None] = mapped_column(
        ForeignKey("site_page.id", ondelete="SET NULL"), default=None
    )
    privacy_page_id: Mapped[int | None] = mapped_column(
        ForeignKey("site_page.id", ondelete="SET NULL"), default=None
    )
    # The club whose site this is; empty on the association's.
    club_id: Mapped[int | None] = mapped_column(
        ForeignKey("club.id", ondelete="SET NULL"), default=None
    )
    # What the site says about itself on its home page — founded, history, record, its
    # service, its board (`schemas.site.SiteAbout`), each text in the site's two languages:
    # content, never code (Story A-16). Empty: the home page leaves those chapters out.
    about: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)

    club: Mapped[Club | None] = relationship()
    legal_notice_page: Mapped[SitePage | None] = relationship(foreign_keys=[legal_notice_page_id])
    privacy_page: Mapped[SitePage | None] = relationship(foreign_keys=[privacy_page_id])


class SitePage(Base, TimestampMixin):
    """A page of the site's own — Story R-4. Written by the site's editorial.

    ``published`` as a post's: a draft is invisible on the public site. ``position``
    orders siblings; a page without ``parent_id`` is a chapter of a club's home page and
    an entry in its top row."""

    __tablename__ = "site_page"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Its path, flat at the top level — `/<slug>`, a child's too (`/satzung`, not
    # `/verein/satzung`), so moving a page under another never changes its address. Never
    # one of the app's own first segments (`app/reserved_paths.txt`). Changed, the old one
    # stays an old address that leads here (`app/services/site.py::keep_old_address`).
    slug: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    title: Mapped[str] = mapped_column(reading(200))
    # The chapter's text on the home page, and the line under a child in its parent.
    preview: Mapped[str | None] = mapped_column(String(600), default=None)
    # HTML from the editor, cleaned on write (`app/services/rich_text.py`).
    body: Mapped[str] = mapped_column(Text, default="")
    media_id: Mapped[int | None] = mapped_column(
        ForeignKey("media_item.id", ondelete="SET NULL"), default=None
    )
    position: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("site_page.id", ondelete="SET NULL"), index=True, default=None
    )
    published: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    # Lists the news gathered from other sites' feeds under its text (Stories R-5, B-25) —
    # which page does is editorial's choice, as its path is.
    shows_feeds: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")

    media: Mapped[MediaItem | None] = relationship()
