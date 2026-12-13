"""What the site is, its own pages and its old addresses — Stories A-16, R-4, A-17.

The site's settings are one row (`SiteSettings`); a site without one — a fresh
installation — answers an empty profile until its admin or its import writes one. The
pages are the site's editorial's (`editor` on the site); a top page is a chapter of a
club's home page, its children are listed on it. Old addresses are `ExternalId` rows on
the post or page they lead to — what the WordPress import and a changed path leave behind,
so a link to the club's former site keeps working.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import unquote

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Club, ExternalId, League, Post, SitePage, SiteSettings
from app.problems import Problem
from app.reserved_paths import reserved
from app.services.rich_text import clean_html
from app.text import slugify

# ---------------------------------------------------------------- the settings


async def settings(session: AsyncSession) -> SiteSettings:
    """The site's settings — an empty, unsaved row while it has none."""
    row = await session.get(
        SiteSettings,
        1,
        options=[
            selectinload(SiteSettings.club),
            selectinload(SiteSettings.legal_notice_page),
            selectinload(SiteSettings.privacy_page),
        ],
        populate_existing=True,
    )
    return row if row is not None else SiteSettings(id=1, name="", short_name="")


async def save_settings(session: AsyncSession, fields: dict[str, Any]) -> SiteSettings:
    """Writes the settings, made on their first save. The legal notice and the privacy
    policy are published pages of the site's — never a draft (Story A-16)."""
    club_id = fields.get("club_id")
    if club_id is not None and await session.get(Club, club_id) is None:
        raise Problem(404, "club-not-found", "No such club.", id=club_id)
    for name in ("legal_notice_page_id", "privacy_page_id"):
        page_id = fields.get(name)
        if page_id is None:
            continue
        target = await session.get(SitePage, page_id)
        if target is None:
            raise Problem(404, "site-page-not-found", "No such page.", id=page_id)
        if not target.published:
            raise Problem(
                409,
                "site-legal-page-draft",
                "The legal notice and privacy policy are published pages.",
            )
    row = await session.get(SiteSettings, 1)
    if row is None:
        row = SiteSettings(id=1)
        session.add(row)
    for name, value in fields.items():
        setattr(row, name, value)
    await session.commit()
    return await settings(session)


# ---------------------------------------------------------------- the pages


def _pages():
    return select(SitePage).options(selectinload(SitePage.media))


def _ordered(stmt):
    return stmt.order_by(SitePage.position, SitePage.title, SitePage.id)


async def published_pages(session: AsyncSession) -> list[SitePage]:
    """Every published page in their order but the legal notice and the privacy policy,
    which the footer links to — the home page's chapters take the top ones."""
    legal = await _legal_ids(session)
    stmt = _ordered(_pages().where(SitePage.published.is_(True)))
    return [p for p in (await session.execute(stmt)).scalars() if p.id not in legal]


async def top_pages(session: AsyncSession) -> list[SitePage]:
    """The published pages without a parent — the top row's entries (Story B-24)."""
    return [p for p in await published_pages(session) if p.parent_id is None]


async def all_pages(session: AsyncSession) -> list[SitePage]:
    """Every page, drafts too — editorial's list."""
    return list((await session.execute(_ordered(_pages()))).scalars())


async def published_page(session: AsyncSession, slug: str) -> SitePage:
    """A published page by its address; 404 for a draft, as for every public thing."""
    page = (
        await session.execute(_pages().where(SitePage.slug == slug, SitePage.published.is_(True)))
    ).scalar_one_or_none()
    if page is None:
        raise Problem(404, "site-page-not-found", "No such page.", slug=slug)
    return page


async def page(session: AsyncSession, page_id: int) -> SitePage:
    stmt = _pages().where(SitePage.id == page_id).execution_options(populate_existing=True)
    found = (await session.execute(stmt)).scalar_one_or_none()
    if found is None:
        raise Problem(404, "site-page-not-found", "No such page.", id=page_id)
    return found


async def children(session: AsyncSession, parent_id: int) -> list[SitePage]:
    stmt = _ordered(_pages().where(SitePage.parent_id == parent_id, SitePage.published.is_(True)))
    return list((await session.execute(stmt)).scalars())


async def free_slug(session: AsyncSession, wanted: str, page_id: int | None = None) -> str:
    """The path ``wanted`` asks for, made a slug — refused when the app uses that first
    segment itself (`app/reserved_paths.txt`), a league is called so, or another page has it."""
    slug = slugify(wanted)[:120]
    league = (await session.execute(select(League.id).where(League.slug == slug))).first()
    if slug in reserved() or league is not None:
        raise Problem(
            409, "site-page-path-reserved", "The site uses that address itself.", slug=slug
        )
    other = (
        await session.execute(select(SitePage.id).where(SitePage.slug == slug))
    ).scalar_one_or_none()
    if other is not None and other != page_id:
        raise Problem(409, "site-page-path-taken", "Another page has that address.", slug=slug)
    return slug


async def _legal_ids(session: AsyncSession) -> set[int]:
    row = await session.get(SiteSettings, 1)
    if row is None:
        return set()
    return {i for i in (row.legal_notice_page_id, row.privacy_page_id) if i is not None}


async def ensure_not_legal(session: AsyncSession, row: SitePage) -> None:
    """Refused for the legal notice and the privacy policy: a site is never without them
    (decided 2026-12-13 by the owner). Point the settings at another page first."""
    if row.id in await _legal_ids(session):
        raise Problem(
            409,
            "site-page-is-legal",
            "The legal notice and the privacy policy cannot be unpublished or deleted.",
            id=row.id,
        )


async def check_parent(session: AsyncSession, page_id: int | None, parent_id: int | None) -> None:
    """A parent that exists and is not the page itself or one of its own children."""
    seen = {page_id}
    current = parent_id
    while current is not None:
        if current in seen:
            raise Problem(422, "site-page-parent-loop", "A page cannot be its own parent.")
        seen.add(current)
        parent = await session.get(SitePage, current)
        if parent is None:
            raise Problem(404, "site-page-not-found", "No such page.", id=current)
        current = parent.parent_id


def clean_body(body: str) -> str:
    return clean_html(body)


async def save_page(session: AsyncSession, row: SitePage, fields: dict[str, Any]) -> SitePage:
    """Writes what was sent onto the page — new or not — after its checks. A changed path
    leaves the old one behind as an old address that leads here."""
    old_slug = row.slug
    if "slug" in fields or old_slug is None:
        fields["slug"] = await free_slug(
            session, fields.get("slug") or fields.get("title") or row.title, row.id
        )
    if "parent_id" in fields:
        await check_parent(session, row.id, fields["parent_id"])
    if "body" in fields:
        fields["body"] = clean_body(fields["body"] or "")
    if fields.get("published") is False and row.id is not None:
        await ensure_not_legal(session, row)
    for name, value in fields.items():
        setattr(row, name, value)
    if row.id is None:
        session.add(row)
    await session.flush()
    if old_slug is not None and row.slug != old_slug:
        await keep_old_address(session, row, f"/{old_slug}")
    await session.commit()
    return await page(session, row.id)


async def delete_page(session: AsyncSession, row: SitePage) -> None:
    """Deleted; its children move up to its parent, so none is lost. Never the legal
    notice or the privacy policy."""
    await ensure_not_legal(session, row)
    for child in (
        await session.execute(select(SitePage).where(SitePage.parent_id == row.id))
    ).scalars():
        child.parent_id = row.parent_id
    await session.delete(row)
    await session.commit()


# ---------------------------------------------------------------- outside keys

#: A WordPress post's or page's id: ``<host>:post:<id>`` / ``<host>:page:<id>`` on the
#: `Post` or `SitePage` it became (Story A-17) — a second import finds it, never by name.
WORDPRESS = "wordpress"
#: An address a post or page had — its WordPress permalink, or a page's path before it was
#: changed — normalized (:func:`normalize_path`), on the row it leads to now.
OLD_PATH = "old-path"


def wordpress_key(host: str, kind: str, wp_id: int | str) -> str:
    """``example.org:post:812`` — the host keeps two sites' ids apart. A picture is
    ``media`` by its WordPress id, or ``file`` by a digest of its address when the site's
    media list does not know it (`app/imports/wordpress.py`)."""
    return f"{host.lower().removeprefix('www.')}:{kind}:{wp_id}"


def normalize_path(path: str) -> str:
    """``https://x.de/2026/06/01/cup/?a=1`` and ``/2026/06/01/cup`` are one address:
    ``/2026/06/01/cup``. Query and fragment are no part of it; case is. Percent-encoding
    is read: WordPress writes ``/%c3%bcber``, a browser asks ``/%C3%BCber`` — both are
    ``/über``."""
    path = path.split("#", 1)[0].split("?", 1)[0]
    if "://" in path:
        path = "/" + path.split("://", 1)[1].partition("/")[2]
    return "/" + unquote(path).strip("/")


async def keep_old_address(session: AsyncSession, row: Post | SitePage, path: str) -> bool:
    """Records ``path`` as the row's old address — or moves it to this row; True when
    something changed. The site's home (``/``) is never an old address."""
    key = normalize_path(path)[:200]
    if key == "/":
        return False
    entity_type = row.__tablename__
    existing = (
        await session.execute(
            select(ExternalId).where(ExternalId.source == OLD_PATH, ExternalId.external_key == key)
        )
    ).scalar_one_or_none()
    if existing is not None:
        if (existing.entity_type, existing.entity_id) == (entity_type, row.id):
            return False
        await session.delete(existing)
        await session.flush()
    mine = (
        await session.execute(
            select(ExternalId).where(
                ExternalId.source == OLD_PATH,
                ExternalId.entity_type == entity_type,
                ExternalId.entity_id == row.id,
            )
        )
    ).scalar_one_or_none()
    if mine is not None:
        mine.external_key = key
    else:
        session.add(
            ExternalId(source=OLD_PATH, entity_type=entity_type, entity_id=row.id, external_key=key)
        )
    await session.flush()
    return True


async def old_address(session: AsyncSession, path: str) -> str:
    """Where an old address leads now: the current address of the post or page it became
    (`/news/<slug>`, `/<slug>`) — so a renamed page is still found. 404 when it is no
    address the site once had, or what it became is a draft."""
    link = (
        await session.execute(
            select(ExternalId).where(
                ExternalId.source == OLD_PATH,
                ExternalId.external_key == normalize_path(path)[:200],
            )
        )
    ).scalar_one_or_none()
    target: str | None = None
    if link is not None and link.entity_type == Post.__tablename__:
        post = await session.get(Post, link.entity_id)
        if post is not None and post.published:
            target = f"/news/{post.slug}"
    elif link is not None and link.entity_type == SitePage.__tablename__:
        found = await session.get(SitePage, link.entity_id)
        if found is not None and found.published:
            target = f"/{found.slug}"
    if target is None:
        raise Problem(404, "old-address-not-found", "No such address.", path=normalize_path(path))
    return target
