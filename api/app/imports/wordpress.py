"""A club's WordPress site brought over — its posts, pages and pictures (Story A-17).

    uv run python -m app.imports wordpress https://club.example.org
    uv run python -m app.imports wordpress https://club.example.org --dry-run
    uv run python -m app.imports wordpress https://club.example.org --profile CODE

Read through the site's REST API (`/wp-json/wp/v2/` — posts, pages, media), every page of
each. Every post becomes a published news `Post`, every page a `SitePage`; every picture
they show is copied into the library (`media.fetch`/`media.store`) and the text points at
the copy. Each keeps its WordPress id as an `ExternalId` (`wordpress`,
`site.wordpress_key`), and its old address as an `old-path` one, so a second run creates
nothing twice and fetches no picture again, and a link to the old site keeps working.

**A member list is never imported** (`is_member_list`): membership is not public here.

**Nothing stops the run but the site being unreachable**: a post that cannot be written is
an error of the report and the next one follows; a path that is taken is replaced by the
next free one (`slug_candidates`); a picture that cannot be fetched is left out. Each of
these is reported.

The text is made the site's in two steps: :func:`prepare` takes the WordPress markup apart
— shortcodes, galleries, lazy-loaded and thumbnail pictures, links into the old site — and
leaves a marker per picture; the import copies each into the library; :func:`finish` puts
the library's addresses in and cleans the text like every text (`rich_text.clean_html`).
"""

from __future__ import annotations

import hashlib
import html
import json
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date
from typing import Any, NamedTuple
from urllib.parse import unquote, urljoin, urlsplit

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.imports.common import (
    USER_AGENT,
    Report,
    finish_run,
    link,
    link_key,
    linked,
    start_run,
)
from app.models import Club, ExternalId, MediaItem, Post, PostKind, SitePage, SiteSettings
from app.problems import Problem
from app.services import media, site
from app.services.lookup import unique_slug
from app.services.rich_text import clean_html
from app.text import slugify

SOURCE = site.WORDPRESS
#: Pages and posts never imported, by their WordPress slug — `--skip` adds to it. The rule
#: in :func:`is_member_list` catches these by their names too; the list says so out loud.
SKIP = frozenset({"mitgliederliste", "eintrag-mitgliederliste"})
#: A title or address that says it is a member list.
_MEMBER_LIST = re.compile(r"mitgliederliste", re.I)

PER_PAGE = 100
_TIMEOUT = 60
#: A page of a hundred posts with their embedded authors and pictures is a few MB.
_MAX_ANSWER = 50 * 1024 * 1024
ROOT_FIELDS = "name,description,url,home,gmt_offset,timezone_string,site_logo,site_icon_url"
MEDIA_FIELDS = "id,source_url,alt_text,caption,mime_type,media_details"
EMBED = "author,wp:featuredmedia"

# ---------------------------------------------------------------- the API


async def _guard(request: httpx.Request) -> None:
    """Every request — every redirect too — to a public host only, as `media.fetch`'s."""
    if request.url.scheme not in ("http", "https") or not await media._public(request.url.host):
        raise httpx.RequestError(f"{request.url.host} is not a public host", request=request)


def open_client(transport: httpx.AsyncBaseTransport | None = None) -> httpx.AsyncClient:
    """The HTTP client the import asks the site's API with: the guard on every request, a
    time limit, at most three redirects."""
    return httpx.AsyncClient(
        transport=transport,
        timeout=_TIMEOUT,
        follow_redirects=True,
        max_redirects=3,
        headers={"User-Agent": USER_AGENT},
        event_hooks={"request": [_guard]},
    )


class WordPressClient:
    """A WordPress site's REST API — every page of a list (`X-WP-TotalPages`)."""

    def __init__(self, http: httpx.AsyncClient, base_url: str, per_page: int = PER_PAGE):
        base = base_url.strip().rstrip("/")
        base = re.sub(r"/wp-json(?:/wp/v2)?$", "", base)
        if "://" not in base:
            base = f"https://{base}"
        self.http = http
        self.base = base
        self.per_page = per_page
        self.host = (urlsplit(base).hostname or "").lower().removeprefix("www.")

    async def _get(self, path: str, params: dict[str, Any]) -> tuple[Any, httpx.Headers]:
        async with self.http.stream("GET", f"{self.base}/wp-json/{path}", params=params) as got:
            got.raise_for_status()
            raw = bytearray()
            async for chunk in got.aiter_bytes():
                raw += chunk
                if len(raw) > _MAX_ANSWER:
                    raise ValueError(f"{got.url}: the answer is larger than {_MAX_ANSWER} bytes")
            return json.loads(raw), got.headers

    async def root(self) -> dict[str, Any]:
        """The site's own description: its name, its logo."""
        data, _ = await self._get("", {"_fields": ROOT_FIELDS})
        return data

    async def every(self, kind: str, **params: Any) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        page = 1
        while True:
            data, headers = await self._get(
                f"wp/v2/{kind}", {**params, "per_page": self.per_page, "page": page}
            )
            items.extend(data)
            if page >= int(headers.get("x-wp-totalpages") or 1):
                return items
            page += 1

    async def posts(self) -> list[dict[str, Any]]:
        return await self.every("posts", _embed=EMBED)

    async def pages(self) -> list[dict[str, Any]]:
        return await self.every("pages", _embed=EMBED)

    async def media(self) -> list[dict[str, Any]]:
        return await self.every("media", _fields=MEDIA_FIELDS)


# ---------------------------------------------------------------- the small parts

_TAG = re.compile(r"<[^>]+>")
#: Characters a reader never sees, which WordPress keeps in a title someone pasted.
_INVISIBLE = re.compile("[­​‌‍⁠﻿]")


def text_of(rendered: str | None) -> str:
    """A rendered title's or caption's characters: tags dropped, entities read."""
    text = _INVISIBLE.sub("", html.unescape(_TAG.sub(" ", rendered or "")))
    return " ".join(text.split())


def lead_of(excerpt: str | None, limit: int = 500) -> str | None:
    """The excerpt's text as the lead — WordPress's `[…]` an ellipsis, at most ``limit``."""
    text = text_of(excerpt).replace("[…]", "…").replace("[...]", "…").strip()
    if len(text) > limit:
        text = text[: limit - 1].rsplit(" ", 1)[0].rstrip(" ,;:") + "…"
    return text or None


def local_date(item: dict[str, Any]) -> date:
    """The date the old site showed: its own local date (``date``), never UTC's."""
    return date.fromisoformat(item["date"][:10])


def is_member_list(item: dict[str, Any], skip: Iterable[str] = SKIP) -> bool:
    """A member list, or what may be one: its title or address says *Mitgliederliste*,
    it is named in ``skip``, or it is protected by a password."""
    if (item.get("content") or {}).get("protected"):
        return True
    slug = unquote(item.get("slug") or "").lower()
    if slug in {s.lower() for s in skip}:
        return True
    title = text_of((item.get("title") or {}).get("rendered"))
    return bool(_MEMBER_LIST.search(title) or _MEMBER_LIST.search(slug))


def slug_candidates(slug: str, parent_slug: str | None, wp_id: int) -> list[str]:
    """The paths a page may take, in order: its own slug, its parent's before it, its
    WordPress id after it — the same every run."""
    own = slugify(unquote(slug))
    found = [own]
    if parent_slug:
        found.append(f"{slugify(unquote(parent_slug))}-{own}")
    found.append(f"{own}-{wp_id}")
    return [candidate[:120] for candidate in found]


def _label(kind: str, item: dict[str, Any]) -> str:
    return f"{kind} {item['id']} «{text_of(item['title']['rendered'])[:60]}»"


# ---------------------------------------------------------------- pictures

#: A file name's `-300x200` — WordPress's thumbnails of one upload.
_SIZE = re.compile(r"-\d+x\d+(?=\.\w+$)")
_STEM = re.compile(r"(?:-\d+x\d+|-scaled)?\.\w+$")
#: FooGallery's cached thumbnails: `/uploads/cache/2024/07/<name>/<n>.jpg`.
_CACHED = re.compile(r"/uploads/cache/(.+)/\d+\.\w+$")
_PICTURE_FILE = re.compile(r"\.(?:jpe?g|png|gif|webp|avif|heic)$", re.I)
#: Jetpack's copies of the site's files: `https://i2.wp.com/<host>/<path>?ssl=1`.
_PHOTON = re.compile(r"^i\d\.wp\.com$")


class Picture(NamedTuple):
    """A picture the text or the page shows: its key at the source, where to fetch it."""

    key: str
    url: str
    alt: str
    credit: str | None


def _path(url: str) -> str:
    return unquote(urlsplit(url).path)


def _stem(path: str) -> str:
    cached = _CACHED.search(path)
    if cached:
        path = path[: cached.start()] + "/uploads/" + cached[1] + ".x"
    return _STEM.sub("", path)


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").lower().removeprefix("www.")


class MediaIndex:
    """The site's media list, by id and by every address of every size — so a thumbnail
    in a text, a lightbox link or a gallery's cached copy leads to the original upload."""

    def __init__(self, host: str, items: Iterable[dict[str, Any]]):
        self.host = host.lower().removeprefix("www.")
        self.by_id: dict[int, dict[str, Any]] = {}
        self.by_path: dict[str, int] = {}
        self.by_stem: dict[str, int] = {}
        for item in items:
            source = item.get("source_url")
            if not source:
                continue
            self.by_id[item["id"]] = item
            details = item.get("media_details") or {}
            sizes = details.get("sizes") if isinstance(details, dict) else None
            urls = [source]
            if isinstance(sizes, dict):
                urls += [s.get("source_url") for s in sizes.values() if isinstance(s, dict)]
            if isinstance(details, dict) and details.get("original_image"):
                urls.append(urljoin(source, details["original_image"]))
            for url in filter(None, urls):
                self.by_path.setdefault(_path(url), item["id"])
                self.by_stem.setdefault(_stem(_path(url)), item["id"])

    def own(self, url: str) -> bool:
        return _host(url) == self.host

    def of(self, item: dict[str, Any]) -> Picture:
        """A media item — from the list or embedded in a post — as a picture."""
        caption = text_of((item.get("caption") or {}).get("rendered"))
        return Picture(
            key=site.wordpress_key(self.host, "media", item["id"]),
            url=item["source_url"],
            alt=text_of(item.get("alt_text")),
            credit=caption[:160] or None,
        )

    def by_wp_id(self, wp_id: int | None) -> Picture | None:
        item = self.by_id.get(wp_id) if wp_id else None
        return self.of(item) if item else None

    def resolve(self, url: str, wp_id: int | None = None) -> Picture:
        """The picture behind an address: by its WordPress id, by any of its sizes'
        addresses, by its name — else the address itself, without a thumbnail's size."""
        known = self.by_wp_id(wp_id)
        if known:
            return known
        parts = urlsplit(url)
        if _PHOTON.match(parts.hostname or ""):
            url = f"https://{parts.path.lstrip('/')}"
            parts = urlsplit(url)
        path = unquote(parts.path)
        for found in (
            self.by_path.get(path),
            self.by_path.get(_SIZE.sub("", path)),
            self.by_stem.get(_stem(path)),
        ):
            if found is not None:
                return self.of(self.by_id[found])
        if self.own(url):
            url = parts._replace(path=_SIZE.sub("", parts.path), query="", fragment="").geturl()
        if wp_id:
            # An attachment the media list does not answer (a list cut short): still that
            # attachment, fetched by its address.
            return Picture(site.wordpress_key(self.host, "media", wp_id), url, "", None)
        digest = hashlib.sha256(url.encode()).hexdigest()[:24]
        return Picture(site.wordpress_key(self.host, "file", digest), url, "", None)


# ---------------------------------------------------------------- the text

_COMMENT = re.compile(r"<!--.*?-->", re.S)
#: Elements whose content is no text: dropped with everything inside.
_DROPPED = re.compile(
    r"<(script|style|template|noscript|form|svg|button|select|textarea)\b.*?</\1\s*>",
    re.S | re.I,
)
_IFRAME = re.compile(r"<iframe\b[^>]*>.*?</iframe\s*>|<iframe\b[^>]*/?>", re.S | re.I)
#: FooGallery's captions repeat the gallery's title on every picture.
_GALLERY_CAPTION = re.compile(r"<figcaption\b[^>]*\bfg-caption\b[^>]*>.*?</figcaption\s*>", re.S)
_FIGCAPTION_OPEN = re.compile(r"<figcaption\b[^>]*>", re.I)
_FIGCAPTION_CLOSE = re.compile(r"</figcaption\s*>", re.I)
_ANCHOR = re.compile(r"<a\b([^>]*)>(.*?)</a\s*>", re.S | re.I)
_ANCHOR_OPEN = re.compile(r"<a\b[^>]*>", re.I)
_IMG = re.compile(r"<img\b[^>]*>", re.I)
_GALLERY_LIST = re.compile(r"<ul\b[^>]*gallery[^>]*>(.*?)</ul\s*>", re.S | re.I)
_MARKER = re.compile(r'<img src="wp-ref:(\d+)"[^>]*>')
_WP_IMAGE = re.compile(r"\bwp-image-(\d+)\b")
#: Where a lazy-loading plugin or a gallery keeps the real picture — before `src`, which
#: is then a placeholder.
_SOURCES = ("data-orig-file", "data-full-url", "data-src-fg", "data-lazy-src", "data-src", "src")
_EMPTY_PARAGRAPH = re.compile(r"<p>(?:\s|&nbsp;| |<br\s*/?>)*</p>")


def _attr(tag: str, name: str) -> str | None:
    found = re.search(rf'\s{re.escape(name)}\s*=\s*(?:"([^"]*)"|\'([^\']*)\')', tag, re.I)
    if found is None:
        return None
    return html.unescape(found[1] if found[1] is not None else found[2])


def _wp_id(*tags: str) -> int | None:
    for tag in tags:
        found = _WP_IMAGE.search(_attr(tag, "class") or "")
        if found:
            return int(found[1])
        for name in ("data-id", "data-attachment-id", "data-attachment_id"):
            value = _attr(tag, name)
            if value and value.isdigit():
                return int(value)
    return None


@dataclass
class Prepared:
    """A text taken apart: ``markup`` with a marker per picture, the pictures in order,
    and the files on the old site it links to that are no pictures (a PDF)."""

    markup: str
    pictures: list[Picture] = field(default_factory=list)
    old_files: list[str] = field(default_factory=list)


def prepare(markup: str, *, host: str, page_url: str, index: MediaIndex) -> Prepared:
    """The WordPress markup made ready for the library and the cleaner (module docstring)."""
    host = host.lower().removeprefix("www.")
    out = Prepared("")

    def absolute(url: str | None) -> str | None:
        if not url or url.startswith(("data:", "#", "mailto:", "tel:", "javascript:")):
            return None
        return urljoin(page_url, url.strip())

    def marker(picture: Picture, alt: str | None) -> str:
        out.pictures.append(picture)
        shown = alt or picture.alt
        return f'<img src="wp-ref:{len(out.pictures) - 1}" alt="{html.escape(shown)}">'

    def is_picture(url: str) -> bool:
        return bool(_PICTURE_FILE.search(urlsplit(url).path))

    def lightbox(found: re.Match[str]) -> str:
        """A picture inside a link to its own larger file — a lightbox, FooGallery,
        Jetpack's tiled gallery: the linked file is the picture."""
        opening, inner = f"<a{found[1]}>", found[2]
        images = _IMG.findall(inner)
        href = absolute(_attr(opening, "href"))
        if len(images) != 1 or href is None or not is_picture(href):
            return found[0]
        img = images[0]
        return marker(index.resolve(href, _wp_id(opening, img)), _attr(img, "alt"))

    def picture(found: re.Match[str]) -> str:
        img = found[0]
        if img.startswith('<img src="wp-ref:'):
            return img
        for name in _SOURCES:
            src = absolute(_attr(img, name))
            if src:
                return marker(index.resolve(src, _wp_id(img)), _attr(img, "alt"))
        return ""

    def onto_this_site(found: re.Match[str]) -> str:
        """A link into the old site becomes a path here — its old address leads it on;
        a file there that is no picture stays where it is, and is named."""
        tag = found[0]
        href = absolute(_attr(tag, "href"))
        if href is None or _host(href) != host:
            return tag
        parts = urlsplit(href)
        if parts.path.startswith("/wp-content/"):
            if href not in out.old_files:
                out.old_files.append(href)
            return tag
        path = parts.path or "/"
        path += f"?{parts.query}" if parts.query else ""
        path += f"#{parts.fragment}" if parts.fragment else ""
        return re.sub(
            r'\shref\s*=\s*(?:"[^"]*"|\'[^\']*\')', f' href="{html.escape(path)}"', tag, count=1
        )

    def video(found: re.Match[str]) -> str:
        src = absolute(_attr(found[0], "src"))
        if src is None or not src.startswith("http"):
            return ""
        return f'<p><a href="{html.escape(src)}">{html.escape(src)}</a></p>'

    text = _COMMENT.sub("", markup or "")
    text = _DROPPED.sub("", text)
    text = _IFRAME.sub(video, text)
    text = _GALLERY_CAPTION.sub("", text)
    text = _FIGCAPTION_CLOSE.sub("</em></p>", _FIGCAPTION_OPEN.sub("<p><em>", text))
    text = _ANCHOR.sub(lightbox, text)
    text = _IMG.sub(picture, text)
    text = _ANCHOR_OPEN.sub(onto_this_site, text)
    text = _GALLERY_LIST.sub(lambda found: "".join(m[0] for m in _MARKER.finditer(found[1])), text)
    out.markup = strip_shortcodes(text)
    return out


def finish(markup: str, addresses: list[str | None]) -> str:
    """The prepared text with the library's addresses — a picture that could not be
    copied left out — cleaned like every text."""

    def address(found: re.Match[str]) -> str:
        n = int(found[1])
        url = addresses[n] if n < len(addresses) else None
        return found[0].replace(f"wp-ref:{n}", url) if url else ""

    cleaned = clean_html(_MARKER.sub(address, markup))
    return _EMPTY_PARAGRAPH.sub("", cleaned).strip()


# ---------------------------------------------------------------- shortcodes

#: Shortcodes taken out even without attributes — `[gallery]` — where a bare word in
#: brackets could otherwise be prose.
_KNOWN_SHORTCODES = frozenset(
    {"gallery", "caption", "embed", "video", "audio", "playlist", "foogallery", "youtube", "vimeo"}
)
_Q = "\"'“”„‘’″′"
_SHORTCODE = re.compile(
    rf"\[(/?)([a-z][a-z0-9_-]*)((?:\s+[\w-]+\s*=\s*(?:[{_Q}][^{_Q}\]]*[{_Q}]|[^\s\]]+))*)\s*/?\]"
)
_EMBED = re.compile(
    r"\[(?:youtube|vimeo|embed|video|audio)\s+(https?://[^\]\s]+)[^\]]*\]"
    r"|\[embed\](https?://[^\[\s]+)\[/embed\]"
)


def strip_shortcodes(markup: str) -> str:
    """WordPress's shortcodes taken out of the text — never out of a tag, where
    `tx_ttnews[pointer]` is part of an address. An embed's address becomes a link,
    `[caption]…[/caption]` keeps its words; a bracket in prose stays."""
    closing = {m[1] for m in re.finditer(r"\[/([a-z][a-z0-9_-]*)\]", html.unescape(markup))}
    links: list[str] = []

    def embed(found: re.Match[str]) -> str:
        url = found[1] or found[2]
        links.append(f'<a href="{html.escape(url)}">{html.escape(url)}</a>')
        return f"\x00{len(links) - 1}\x00"

    def shortcode(found: re.Match[str]) -> str:
        slash, name, attributes = found[1], found[2], found[3]
        if (
            slash
            or attributes.strip()
            or name in _KNOWN_SHORTCODES
            or "_" in name
            or "-" in name
            or name in closing
        ):
            return ""
        return found[0]

    parts = re.split(r"(<[^>]*>)", markup)
    for i, part in enumerate(parts):
        if i % 2 or "[" not in part:
            continue
        text = _SHORTCODE.sub(shortcode, _EMBED.sub(embed, html.unescape(part)))
        text = html.escape(text, quote=False)
        parts[i] = re.sub("\x00(\\d+)\x00", lambda m: links[int(m[1])], text)
    return "".join(parts)


# ---------------------------------------------------------------- the import

#: What a dry run puts where a picture would be — no address of anything.
_NOT_FETCHED = "0" * 32


class _Import:
    """One run's state: the session, what it has resolved, what it has claimed."""

    def __init__(
        self,
        session: AsyncSession,
        index: MediaIndex,
        report: Report,
        *,
        dry_run: bool,
        log: Callable[[str], None],
    ):
        self.session = session
        self.index = index
        self.host = index.host
        self.report = report
        self.dry_run = dry_run
        self.log = log
        self.pictures: dict[str, MediaItem | None] = {}
        self.claimed: set[str] = set()
        self.pages_by_wp: dict[int, SitePage | None] = {}

    # ------------------------------------------------------------ pictures

    async def picture(self, picture: Picture | None) -> MediaItem | None:
        """The library's entry for the picture: linked before, else fetched and stored —
        or ``None`` when it cannot be fetched, which is reported."""
        if picture is None:
            return None
        if picture.key in self.pictures:
            return self.pictures[picture.key]
        item = await linked(self.session, MediaItem, SOURCE, picture.key)
        if item is not None:
            self.report.tally("unchanged", "pictures")
        elif self.dry_run:
            self.report.tally("created", "pictures")
            item = MediaItem(name=_NOT_FETCHED)
        else:
            try:
                fetched = await media.fetch(picture.url)
                stored = await media.store(
                    self.session,
                    fetched.raw,
                    original_name=fetched.name,
                    arrival=media.Arrival(),
                    alt=picture.alt or None,
                    credit=picture.credit,
                )
            except Problem as problem:
                self.report.warnings.append(
                    f"picture {picture.url}: {problem.title} — left out"
                    + (f" ({problem.detail})" if problem.detail else "")
                )
                self.pictures[picture.key] = None
                return None
            item = stored.item
            # The same bytes under two addresses are one entry, with the first one's key.
            if await link_key(self.session, MediaItem, SOURCE, item.id) is None:
                await link(self.session, item, SOURCE, picture.key)
            self.report.tally("created" if stored.created else "unchanged", "pictures")
        self.pictures[picture.key] = item
        return item

    async def featured(self, item: dict[str, Any]) -> MediaItem | None:
        wp_id = item.get("featured_media")
        if not wp_id:
            return None
        embedded = (item.get("_embedded") or {}).get("wp:featuredmedia") or []
        for candidate in embedded:
            if isinstance(candidate, dict) and candidate.get("source_url"):
                return await self.picture(self.index.of(candidate))
        return await self.picture(self.index.by_wp_id(wp_id))

    async def text(self, kind: str, item: dict[str, Any]) -> str:
        prepared = prepare(
            item["content"]["rendered"], host=self.host, page_url=item["link"], index=self.index
        )
        addresses = [
            stored.url if (stored := await self.picture(p)) is not None else None
            for p in prepared.pictures
        ]
        for url in prepared.old_files:
            self.report.warnings.append(
                f"{_label(kind, item)}: links a file on the old site, kept as it is: {url}"
            )
        return finish(prepared.markup, addresses)

    # ------------------------------------------------------------ old addresses

    async def old_address(self, kind: str, row: Post | SitePage, item: dict[str, Any]) -> None:
        """The WordPress path leads to the row — unless it already leads to another one
        that exists (two posts with one permalink): the first keeps it."""
        path = site.normalize_path(item["link"])[:200]
        if path == "/":
            return
        existing = (
            await self.session.execute(
                select(ExternalId).where(
                    ExternalId.source == site.OLD_PATH, ExternalId.external_key == path
                )
            )
        ).scalar_one_or_none()
        if existing is not None and (existing.entity_type, existing.entity_id) != (
            row.__tablename__,
            row.id,
        ):
            model = Post if existing.entity_type == Post.__tablename__ else SitePage
            if await self.session.get(model, existing.entity_id) is not None:
                self.report.warnings.append(
                    f"{_label(kind, item)}: its old address {path} leads to another "
                    f"{existing.entity_type} already — kept there"
                )
                return
        await site.keep_old_address(self.session, row, item["link"])

    # ------------------------------------------------------------ posts

    async def post(self, item: dict[str, Any]) -> None:
        key = site.wordpress_key(self.host, "post", item["id"])
        cover = await self.featured(item)
        author = ((item.get("_embedded") or {}).get("author") or [{}])[0]
        fields = {
            "title": text_of(item["title"]["rendered"])[:200] or f"Post {item['id']}",
            "published_on": local_date(item),
            "teaser": lead_of(item["excerpt"]["rendered"]),
            "body": await self.text("post", item),
            "author": (text_of(author.get("name")) if isinstance(author, dict) else "")[:120]
            or None,
            "photo_url": cover.url if cover is not None else None,
            "photo_credit": cover.credit if cover is not None else None,
        }
        post = await linked(self.session, Post, SOURCE, key)
        if post is None:
            self.report.tally("created", "posts")
            if self.dry_run:
                return
            slug = await unique_slug(self.session, Post, slugify(unquote(item["slug"]))[:110])
            post = Post(kind=PostKind.NEWS, slug=slug, published=True, **fields)
            self.session.add(post)
            await self.session.flush()
            await link(self.session, post, SOURCE, key)
        else:
            changed = {name: v for name, v in fields.items() if getattr(post, name) != v}
            self.report.tally("updated" if changed else "unchanged", "posts")
            if self.dry_run:
                return
            for name, value in changed.items():
                setattr(post, name, value)
        await self.old_address("post", post, item)

    # ------------------------------------------------------------ pages

    async def free_path(
        self, item: dict[str, Any], parent: dict[str, Any] | None, page_id: int | None
    ) -> str:
        """The first of the page's candidates the site does not use — reported when it is
        not the page's own slug."""
        candidates = slug_candidates(item["slug"], parent["slug"] if parent else None, item["id"])
        for candidate in candidates:
            if candidate in self.claimed:
                continue
            try:
                slug = await site.free_slug(self.session, candidate, page_id)
            except Problem:
                continue
            if slug != candidates[0]:
                self.report.warnings.append(
                    f"{_label('page', item)}: /{candidates[0]} is taken — at /{slug}"
                )
            return slug
        raise ValueError(f"no free path for page {item['id']} among {candidates}")

    async def page(self, item: dict[str, Any], parent: dict[str, Any] | None) -> None:
        key = site.wordpress_key(self.host, "page", item["id"])
        front = site.normalize_path(item["link"]) == "/"
        picture = await self.featured(item)
        parent_row = self.pages_by_wp.get(parent["id"]) if parent else None
        fields = {
            "title": text_of(item["title"]["rendered"])[:200]
            or slugify(unquote(item["slug"])).replace("-", " ").capitalize(),
            "preview": lead_of(item["excerpt"]["rendered"]),
            "body": await self.text("page", item),
            "media_id": picture.id if picture is not None else None,
            "position": item.get("menu_order") or 0,
            "parent_id": parent_row.id if parent_row is not None else None,
        }
        row = await linked(self.session, SitePage, SOURCE, key)
        if row is None:
            self.report.tally("created", "pages")
            slug = await self.free_path(item, parent, None)
            self.claimed.add(slug)
            if front:
                self.report.warnings.append(
                    f"{_label('page', item)}: the old site's front page — a draft at /{slug}, "
                    "the club's home takes its place"
                )
            if self.dry_run:
                self.pages_by_wp[item["id"]] = None
                return
            row = SitePage(slug=slug, published=not front, **fields)
            self.session.add(row)
            await self.session.flush()
            await link(self.session, row, SOURCE, key)
        else:
            changed = {name: v for name, v in fields.items() if getattr(row, name) != v}
            candidates = slug_candidates(
                item["slug"], parent["slug"] if parent else None, item["id"]
            )
            if row.slug not in candidates:
                changed["slug"] = await self.free_path(item, parent, row.id)
            self.claimed.add(changed.get("slug", row.slug))
            self.report.tally("updated" if changed else "unchanged", "pages")
            if not self.dry_run:
                for name, value in changed.items():
                    setattr(row, name, value)
        self.pages_by_wp[item["id"]] = row
        if not self.dry_run:
            await self.old_address("page", row, item)

    # ------------------------------------------------------------ the profile

    async def profile(self, code: str, root: dict[str, Any], pages: list[dict[str, Any]]) -> None:
        """The site's settings from the WordPress site, and its club (Story A-17): its name
        from the API's root (never its tagline), its logo — or else its icon — into the
        library, contact and postal address from its Impressum, its Impressum and
        Datenschutz as the legal pages. **Only what is still empty is written**: a re-run
        never overwrites what the admin changed. What the site does not say is reported."""
        current = await self.session.get(SiteSettings, 1)

        def empty(column: str) -> bool:
            return current is None or not getattr(current, column)

        name = text_of(root.get("name")) or code
        fields: dict[str, Any] = {}
        if empty("name"):
            fields["name"] = name[:200]
        if empty("short_name"):
            fields["short_name"] = code[:80]
        if empty("logo_url"):
            logo = self.index.by_wp_id(root.get("site_logo"))
            if logo is None and root.get("site_icon_url"):
                logo = self.index.resolve(root["site_icon_url"])
            stored = await self.picture(logo)
            if stored is not None and stored.name != _NOT_FETCHED:
                fields["logo_url"] = stored.url
            elif logo is None:
                self.report.warnings.append("settings: the site names no logo and no icon")

        legal = {
            "legal_notice_page_id": ("impressum",),
            "privacy_page_id": ("datenschutz", "datenschutzerklaerung", "privacy-policy"),
        }
        legal_items: dict[str, dict[str, Any]] = {}
        for column, slugs in legal.items():
            for item in pages:
                if unquote(item["slug"]) in slugs and item["id"] in self.pages_by_wp:
                    legal_items[column] = item
                    row = self.pages_by_wp[item["id"]]
                    if empty(column) and row is not None and row.published:
                        fields[column] = row.id
                    break
            else:
                if empty(column):
                    self.report.warnings.append(f"settings: no page {'/'.join(slugs)} found")

        notice = legal_items.get("legal_notice_page_id")
        found = contact_of(notice["content"]["rendered"]) if notice else Contact(None, None)
        for column, value, what in (
            ("contact_email", found.email, "contact address"),
            ("address", found.address, "postal address"),
        ):
            if not empty(column):
                continue
            if value:
                fields[column] = value
            else:
                self.report.warnings.append(f"settings: no {what} in the Impressum — left empty")

        if empty("club_id"):
            # The club with this code, made if there is none — never when one is named.
            club = (
                (
                    await self.session.execute(
                        select(Club)
                        .where(func.lower(Club.short_name) == code.lower())
                        .order_by(Club.id)
                    )
                )
                .scalars()
                .first()
            )
            if club is None:
                self.report.tally("created", "clubs")
                if not self.dry_run:
                    club = Club(
                        slug=await unique_slug(self.session, Club, code),
                        name=name,
                        short_name=code,
                    )
                    self.session.add(club)
                    await self.session.flush()
            if club is not None:
                fields["club_id"] = club.id
        if self.dry_run:
            if fields:
                self.report.tally("updated" if current else "created", "site settings")
            return
        if not fields:
            self.report.tally("unchanged", "site settings")
            return
        await site.save_settings(self.session, fields)
        self.report.tally("updated" if current else "created", "site settings")


class Contact(NamedTuple):
    email: str | None
    address: str | None


_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_MAILTO = re.compile(r'href\s*=\s*["\']mailto:([^"\'?]+)', re.I)
_POSTAL_CODE = re.compile(r"^\d{4,5}\s+\S")
_LINE_END = re.compile(r"<br\s*/?>|</(?:p|h\d|div|li|tr)>", re.I)


def contact_of(rendered: str) -> Contact:
    """The contact address and the postal address a legal notice states: the first
    ``mailto:`` (else the first address in its text), and the lines up to the first one
    that starts with a postal code — at most four, none a heading (``…:``, ``§``)."""
    mailto = _MAILTO.search(rendered or "")
    text = html.unescape(_TAG.sub("", _LINE_END.sub("\n", rendered or "")))
    lines = [" ".join(line.split()) for line in text.splitlines()]
    lines = [_INVISIBLE.sub("", line) for line in lines if line.strip()]
    email = unquote(mailto[1]).strip() if mailto else None
    if not email:
        plain = _EMAIL.search(text)
        email = plain[0] if plain else None
    address = None
    for i, line in enumerate(lines):
        if _POSTAL_CODE.match(line):
            block = [line]
            for before in reversed(lines[max(0, i - 3) : i]):
                if before.endswith(":") or "§" in before:
                    break
                block.insert(0, before)
            address = "\n".join(block)[:500]
            break
    return Contact(email.lower()[:254] if email else None, address)


def _depth(item: dict[str, Any], by_id: dict[int, dict[str, Any]]) -> int:
    depth, seen, parent = 0, {item["id"]}, item.get("parent")
    while parent and parent in by_id and parent not in seen:
        seen.add(parent)
        depth += 1
        parent = by_id[parent].get("parent")
    return depth


def _skipped(item: dict[str, Any], by_id: dict[int, dict[str, Any]], skip: set[str]) -> bool:
    """A member list, or a page below one."""
    seen: set[int] = set()
    current: dict[str, Any] | None = item
    while current is not None and current["id"] not in seen:
        if is_member_list(current, skip):
            return True
        seen.add(current["id"])
        current = by_id.get(current.get("parent") or 0)
    return False


async def import_wordpress(
    sessions: async_sessionmaker[AsyncSession],
    client: WordPressClient,
    *,
    dry_run: bool = False,
    skip: Iterable[str] = (),
    profile: str | None = None,
    log: Callable[[str], None] = print,
) -> Report:
    """Brings the site's posts and pages over (module docstring). A dry run reads the
    site and the database, and writes and fetches nothing."""
    report = Report()
    skipping = set(SKIP) | {s.lower() for s in skip}
    log(f"reading {client.base} …")
    posts = sorted(await client.posts(), key=lambda item: item["id"])
    pages = sorted(await client.pages(), key=lambda item: item["id"])
    index = MediaIndex(client.host, await client.media())
    root = await client.root() if profile else {}
    log(f"{len(posts)} posts, {len(pages)} pages, {len(index.by_id)} media")

    async with sessions() as session:
        run = None if dry_run else await start_run(session, "wordpress", client.base)
        if run is not None:
            await session.commit()
        job = _Import(session, index, report, dry_run=dry_run, log=log)

        async def each(kind: str, item: dict[str, Any], work) -> None:
            try:
                await work()
                if not dry_run:
                    await session.commit()
            except Exception as error:
                await session.rollback()
                detail = getattr(error, "title", None) or str(error)
                report.errors.append(f"{_label(kind, item)}: {type(error).__name__}: {detail}")

        for n, item in enumerate(posts, 1):
            if is_member_list(item, skipping):
                report.skipped.append(f"{_label('post', item)} — {item['link']}")
                continue
            log(f"post {n}/{len(posts)}: {text_of(item['title']['rendered'])[:70]}")
            await each("post", item, lambda item=item: job.post(item))

        by_id = {item["id"]: item for item in pages}
        for item in sorted(pages, key=lambda item: (_depth(item, by_id), item["id"])):
            if _skipped(item, by_id, skipping):
                report.skipped.append(f"{_label('page', item)} — {item['link']}")
                continue
            log(f"page: {text_of(item['title']['rendered'])[:70]}")
            parent = by_id.get(item.get("parent") or 0)
            await each("page", item, lambda item=item, parent=parent: job.page(item, parent))

        if profile:
            try:
                await job.profile(profile, root, pages)
            except Exception as error:
                await session.rollback()
                report.errors.append(f"profile: {type(error).__name__}: {error}")

        if run is not None:
            run = await session.merge(run)
            finish_run(run, report)
            await session.commit()
        else:
            await session.rollback()
    return report
