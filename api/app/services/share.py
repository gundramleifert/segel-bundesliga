"""What a shared link shows before anyone runs the page — Story B-28 (REVIEW_2027-01 L.2).

Messengers, mail programs and social sites read a link's HTML and run no JavaScript, so the
single-page app's one ``index.html`` gave every article the same bare preview. Two things
here, both from the published data only:

- :func:`head` — the ``<head>`` tags of an article's or a release's page: its title,
  ``description`` and Open Graph. Caddy renders ``index.html`` as a template for the news
  and press paths and includes this (``deploy/compose/Caddyfile``); anything else — a draft,
  an unknown slug, a path that is no post — gets nothing, and the page is the plain one.
- :func:`sitemap` — ``/sitemap.xml``, the public pages for a search engine, generated like
  ``/llms.txt``.

Public URLs follow ``docs/site-structure.md`` (``web/src/lib/site.ts::href``).
"""

from __future__ import annotations

import html
import re
from datetime import UTC, datetime, timedelta
from typing import Any
from xml.sax.saxutils import escape as xml_escape

import nh3
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings
from app.models import League, Post, PostKind, Series
from app.services import media

#: The paths whose pages are a post: ``/news/<slug>``, ``/<league>/news/<slug>``,
#: ``/<league>/press/<slug>`` (``web/src/App.tsx``).
_POST_PATH = re.compile(r"^/(?:(?P<league>[^/]+)/)?(?P<kind>news|press)/(?P<slug>[^/]+)/?$")
#: A description is cut here, at a word: what a preview shows of it.
DESCRIPTION_LENGTH = 200
#: The picture a preview gets: the largest kept size up to this edge.
PREVIEW_EDGE = 1600
#: A league's pages, under ``/<league>/`` (``href`` in ``web/src/lib/site.ts``).
LEAGUE_PAGES = (
    "",
    "standings",
    "season",
    "notice-board",
    "clubs",
    "news",
    "media",
    "press",
    "about",
)


def post_path(post: Post) -> str:
    """A post's own address: a release in the press centre, an article among the news —
    in its first league, or the association's when it carries the association's tag or
    none. Load ``leagues`` first."""
    league = None if post.association or not post.leagues else post.leagues[0].slug
    if league is None:
        return f"/news/{post.slug}"
    section = "press" if post.kind == PostKind.PRESS else "news"
    return f"/{league}/{section}/{post.slug}"


def _text(markup: str) -> str:
    """Rich text as one line of plain text."""
    plain = html.unescape(nh3.clean(markup, tags=set()))
    return " ".join(plain.split())


def _cut(text: str, length: int = DESCRIPTION_LENGTH) -> str:
    if len(text) <= length:
        return text
    return text[: length - 1].rsplit(" ", 1)[0].rstrip(" ,.;:–-") + "…"


def _attr(value: str) -> str:
    """Escaped for an attribute or a text node — and its braces too: Caddy's template
    engine reads what it includes, and an editor's ``{{`` must stay words."""
    return html.escape(value, quote=True).replace("{", "&#123;").replace("}", "&#125;")


async def _picture(session: AsyncSession, photo_url: str | None) -> tuple[str, int, int] | None:
    """The post's picture for a preview: a library picture in a kept WebP size (B-23), with
    its size; one of the site's own files as it is; none without one."""
    if not photo_url:
        return None
    name = media.name_in(photo_url)
    if name is None:
        return (photo_url, 0, 0) if photo_url.startswith("/") else None
    item = (await media.by_name(session, {name})).get(name)
    if item is None:
        return None
    edges = [e for e in media.edges_of(item.width, item.height) if e <= PREVIEW_EDGE]
    edge = edges[-1] if edges else media.edges_of(item.width, item.height)[0]
    width, height = media.variant_size(item.width, item.height, edge)
    return f"/api/media/{item.name}-{edge}.webp", width, height


async def head(session: AsyncSession, path: str) -> str:
    """The head tags of the page at ``path``, if it is a published post's; else ``""``."""
    found = _POST_PATH.match(path)
    if not found:
        return ""
    post = (
        await session.execute(
            select(Post)
            .where(Post.slug == found["slug"], Post.published.is_(True))
            .options(selectinload(Post.leagues))
        )
    ).scalar_one_or_none()
    if post is None:
        return ""
    site = settings.site_url.rstrip("/")
    name = settings.mail_from_name
    description = _cut(_text(post.teaser or "") or _text(post.body))
    tags = [
        f"<title>{_attr(f'{post.title} – {name}')}</title>",
        f'<meta property="og:site_name" content="{_attr(name)}" />',
        '<meta property="og:type" content="article" />',
        f'<meta property="og:title" content="{_attr(post.title)}" />',
        f'<meta property="og:url" content="{_attr(site + post_path(post))}" />',
        f'<link rel="canonical" href="{_attr(site + post_path(post))}" />',
        f'<meta property="article:published_time" content="{post.published_on.isoformat()}" />',
    ]
    if description:
        tags += [
            f'<meta name="description" content="{_attr(description)}" />',
            f'<meta property="og:description" content="{_attr(description)}" />',
        ]
    picture = await _picture(session, post.photo_url)
    if picture:
        url, width, height = picture
        tags += [
            f'<meta property="og:image" content="{_attr(site + url)}" />',
            '<meta name="twitter:card" content="summary_large_image" />',
        ]
        if width and height:
            tags += [
                f'<meta property="og:image:width" content="{width}" />',
                f'<meta property="og:image:height" content="{height}" />',
            ]
    return "\n".join(tags)


async def sitemap(session: AsyncSession) -> str:
    """``/sitemap.xml`` (sitemaps.org): the home and about pages, each league with a
    published series and its pages, each published series' year, and every published post
    — drafts never."""
    site = settings.site_url.rstrip("/")
    series = list(
        (
            await session.execute(
                select(Series)
                .where(Series.published.is_(True))
                .options(selectinload(Series.league))
                .order_by(Series.year.desc(), Series.name)
            )
        ).scalars()
    )
    league_ids = {s.league_id for s in series if s.league_id is not None}
    leagues = [
        league
        for league in (
            await session.execute(select(League).order_by(League.position, League.id))
        ).scalars()
        if league.id in league_ids
    ]
    posts = list(
        (
            await session.execute(
                select(Post)
                .where(Post.published.is_(True), Post.example.is_(False))
                .options(selectinload(Post.leagues))
                .order_by(Post.published_on.desc(), Post.id.desc())
            )
        ).scalars()
    )

    entries: list[tuple[str, str | None]] = [("/", None), ("/about", None)]
    for league in leagues:
        entries += [
            (f"/{league.slug}" + (f"/{page}" if page else ""), None) for page in LEAGUE_PAGES
        ]
    years = sorted(
        {(s.league.slug, s.year) for s in series if s.league is not None and s.year is not None},
        key=lambda pair: (pair[0], -pair[1]),
    )
    for slug, year in years:
        entries += [(f"/{slug}/{year}/standings", None), (f"/{slug}/{year}/season", None)]
    entries += [(post_path(post), post.published_on.isoformat()) for post in posts]
    entries += [("/legal-notice", None), ("/privacy", None)]

    seen: set[str] = set()
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for path, modified in entries:
        if path in seen:
            continue
        seen.add(path)
        lastmod = f"<lastmod>{modified}</lastmod>" if modified else ""
        lines.append(f"  <url><loc>{xml_escape(site + path)}</loc>{lastmod}</url>")
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------- the service files


def security_txt(contact: str) -> str:
    """RFC 9116: the contact (``mailto:`` added to an address), an expiry within the year
    it allows — moved along on every answer — and where the file canonically lives."""
    site = settings.site_url.rstrip("/")
    if not contact.lower().startswith(("https://", "mailto:")):
        contact = f"mailto:{contact}"
    expires = (datetime.now(UTC) + timedelta(days=180)).replace(microsecond=0)
    return (
        f"Contact: {contact}\n"
        f"Expires: {expires.isoformat().replace('+00:00', 'Z')}\n"
        "Preferred-Languages: de, en\n"
        f"Canonical: {site}/.well-known/security.txt\n"
    )


def manifest() -> dict[str, Any]:
    """The web app manifest: the site's name (one code, several sites — from the
    configuration) and the icons in ``web/public/``."""
    return {
        "name": settings.mail_from_name,
        "short_name": settings.mail_from_name,
        "start_url": "/",
        "display": "browser",
        "icons": [
            {"src": "/icon-192.png", "sizes": "192x192", "type": "image/png"},
            {"src": "/apple-touch-icon.png", "sizes": "180x180", "type": "image/png"},
        ],
    }
