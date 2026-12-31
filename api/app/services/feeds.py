"""The news of other sites, gathered from their feeds — Stories R-5, B-25.

Editorial names a feed (RSS or Atom); the server fetches each one every hour by itself
(:func:`poll`, started in `app/main.py` as SAP's results poll is) and keeps its newest
headlines — **a cache that links out**: title, date, the feed's own short summary as plain
text, the link. Nothing gathered is edited here or becomes a post. A fetch goes through the
site's one guard for outside requests (`app/services/outside.py`); a fetch that fails keeps
the headlines the feed had and records why, for the office to show.

Reading the document is :func:`parse` (`feedparser`, which knows RSS 0.9x–2.0, RSS 1.0
and Atom and survives the broken ones); storing it is :func:`store`.
"""

from __future__ import annotations

import asyncio
import calendar
import hashlib
import html
import logging
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import feedparser
import httpx
import nh3
from sqlalchemy import Select, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import selectinload

from app.config import settings
from app.models import Club, Feed, FeedItem
from app.models.base import utcnow
from app.problems import Problem
from app.services import outside

logger = logging.getLogger(__name__)

#: Headlines kept per feed — the newest; a reader wants what is new, not an archive.
ITEMS_PER_FEED = 20
#: A summary's length: two or three lines under a headline, never the article.
SUMMARY_CHARS = 300
#: A title made from a summary, for an item without one.
TITLE_CHARS = 80
#: A feed is a few dozen kilobytes; a Ghost feed with whole articles 150 kB.
MAX_BYTES = 2 * 1024 * 1024
FETCH_SECONDS = 15
#: Swapped in tests for an `httpx.MockTransport` and an answer of their own: no test
#: calls a live server (CLAUDE.md: outside APIs only through recordings).
_transport: httpx.AsyncBaseTransport | None = None
_public = outside.is_public


class NotAFeed(Exception):
    """The answer was no RSS or Atom document — a web page, a picture, nothing."""


@dataclass(frozen=True, slots=True)
class Entry:
    """One headline as the feed gave it, ready to store."""

    key: str
    title: str
    link: str
    summary: str | None
    published_at: datetime
    # Whether the feed dated it — an undated one is dated when it was first seen, and
    # keeps that date when it comes again.
    dated: bool


def key_of(guid: str | None, link: str) -> str:
    """Who an item is: its GUID — a changed title or link is the same item — else its
    link; hashed, so a long one fits the column."""
    return hashlib.sha256((guid or link).strip().encode()).hexdigest()


_CONTINUED = re.compile(r"\s*\[(?:…|\.\.\.)\]\s*$")


def plain_text(markup: str | None) -> str:
    """Words without markup: tags dropped (a script with its text), entities read,
    white space collapsed — and WordPress's ` [&#8230;]` read as one ``…``."""
    if not markup:
        return ""
    text = html.unescape(nh3.clean(markup, tags=set()))
    text = " ".join(text.split())
    return _CONTINUED.sub("…", text)


def _shortened(text: str, limit: int) -> str:
    """At most ``limit`` characters, cut at a word, an ellipsis showing the cut."""
    if len(text) <= limit:
        return text
    return text[: limit - 2].rsplit(" ", 1)[0].rstrip(" ,;:.") + " …"


def _date(entry: Any) -> datetime | None:
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if not parsed:
        return None
    # feedparser gives the instant in UTC as a struct_time; timegm reads it as such.
    return datetime.fromtimestamp(calendar.timegm(parsed), tz=UTC)


def parse(raw: bytes, now: datetime) -> list[Entry]:
    """The feed's headlines, newest first, at most :data:`ITEMS_PER_FEED`, each once.
    An item without a web link is left out; one without a date, or dated in the future,
    is dated ``now``. Raises :class:`NotAFeed` for anything that is no feed."""
    try:
        document = feedparser.parse(raw, sanitize_html=True, resolve_relative_uris=True)
    except Exception as error:  # feedparser is lenient; what it still refuses is no feed
        raise NotAFeed(type(error).__name__) from error
    if not document.entries and (document.bozo or not document.get("version")):
        reason = document.get("bozo_exception")
        raise NotAFeed(type(reason).__name__ if reason else "no feed")
    entries: dict[str, Entry] = {}
    for item in document.entries:
        link = (item.get("link") or "").strip()
        if not outside.web_address(link):
            continue
        key = key_of(item.get("id"), link)
        if key in entries:
            continue
        summary = plain_text(item.get("summary"))
        title = plain_text(item.get("title")) or (
            _shortened(summary, TITLE_CHARS) if summary else link
        )
        date = _date(item)
        entries[key] = Entry(
            key=key,
            title=title[:500],
            link=link[:2000],
            summary=_shortened(summary, SUMMARY_CHARS) or None,
            published_at=min(date, now) if date else now,
            dated=date is not None,
        )
    newest = sorted(entries.values(), key=lambda e: e.published_at, reverse=True)
    return newest[:ITEMS_PER_FEED]


# ---------------------------------------------------------------- storing


async def store(session: AsyncSession, feed: Feed, entries: list[Entry]) -> None:
    """The headlines onto the feed: a new one added, a known one brought up to date, and
    only the newest :data:`ITEMS_PER_FEED` kept. The caller commits."""
    known = {
        item.key: item
        for item in await session.scalars(select(FeedItem).where(FeedItem.feed_id == feed.id))
    }
    for entry in entries:
        item = known.get(entry.key)
        if item is None:
            session.add(
                FeedItem(
                    feed_id=feed.id,
                    key=entry.key,
                    title=entry.title,
                    link=entry.link,
                    summary=entry.summary,
                    published_at=entry.published_at,
                )
            )
            continue
        item.title, item.link, item.summary = entry.title, entry.link, entry.summary
        if entry.dated:
            item.published_at = entry.published_at
    await session.flush()
    newest = (
        select(FeedItem.id)
        .where(FeedItem.feed_id == feed.id)
        .order_by(FeedItem.published_at.desc(), FeedItem.id.desc())
        .limit(ITEMS_PER_FEED)
    )
    await session.execute(
        delete(FeedItem).where(FeedItem.feed_id == feed.id, FeedItem.id.not_in(newest))
    )


async def fetch(session: AsyncSession, feed: Feed) -> None:
    """Fetches the feed and stores its headlines — or, when that fails, keeps what it had
    and records why. Never raises for the feed's own fault. The caller commits."""
    now = utcnow()
    try:
        raw, _ = await outside.get(
            feed.url,
            max_bytes=MAX_BYTES,
            seconds=FETCH_SECONDS,
            transport=_transport,
            public=_public,
        )
        entries = parse(raw, now)
    except outside.Refused as refused:
        feed.error, feed.error_detail = refused.reason, refused.detail[:300] or None
    except NotAFeed as wrong:
        feed.error, feed.error_detail = "not-a-feed", str(wrong)[:300] or None
    else:
        await store(session, feed, entries)
        feed.error = feed.error_detail = None
    feed.fetched_at = now


async def poll_once(sessions: async_sessionmaker[AsyncSession], every: timedelta) -> None:
    """One round: every feed not fetched within most of ``every`` — so a round that wakes
    a moment early does not skip a feed for a whole round — each in its own transaction,
    one failing never stopping the next."""
    due_before = utcnow() - every * 0.9
    async with sessions() as session:
        due = list(
            await session.scalars(
                select(Feed.id)
                .where((Feed.fetched_at.is_(None)) | (Feed.fetched_at < due_before))
                .order_by(Feed.position, Feed.id)
            )
        )
    for feed_id in due:
        try:
            async with sessions() as session:
                feed = await session.get(Feed, feed_id)
                if feed is None:
                    continue
                await fetch(session, feed)
                await session.commit()
        except Exception:  # one bad feed must not end the round
            logger.exception("Fetching feed %s", feed_id)


async def poll(sessions: async_sessionmaker[AsyncSession]) -> None:
    """Runs while the server does: a round at start, then every ``feed_poll_minutes``."""
    every = timedelta(minutes=settings.feed_poll_minutes)
    while True:
        try:
            await poll_once(sessions, every)
        except Exception:  # one bad round must not end the polling
            logger.exception("Feed polling")
        await asyncio.sleep(every.total_seconds())


# ---------------------------------------------------------------- editorial


def _feeds() -> Select:
    return select(Feed).options(selectinload(Feed.club)).order_by(Feed.position, Feed.id)


async def all_feeds(session: AsyncSession) -> list[tuple[Feed, int]]:
    """Every feed in its order, with how many headlines it holds."""
    counts = dict(
        (
            await session.execute(select(FeedItem.feed_id, func.count()).group_by(FeedItem.feed_id))
        ).all()
    )
    return [(feed, counts.get(feed.id, 0)) for feed in await session.scalars(_feeds())]


async def feed(session: AsyncSession, feed_id: int) -> Feed:
    row = (await session.execute(_feeds().where(Feed.id == feed_id))).scalar_one_or_none()
    if row is None:
        raise Problem(404, "feed-not-found", "No such feed.", feed_id=feed_id)
    return row


async def item_count(session: AsyncSession, feed_id: int) -> int:
    return int(
        await session.scalar(
            select(func.count()).select_from(FeedItem).where(FeedItem.feed_id == feed_id)
        )
        or 0
    )


async def save(session: AsyncSession, row: Feed, fields: dict[str, Any]) -> Feed:
    """Writes what was sent onto the feed, new or not, after its checks."""
    if "url" in fields:
        fields["url"] = fields["url"].strip()
        if not outside.web_address(fields["url"]):
            raise Problem(422, "feed-url-invalid", "That is not a web address.")
        taken = await session.scalar(
            select(Feed.id).where(Feed.url == fields["url"], Feed.id != (row.id or 0))
        )
        if taken is not None:
            raise Problem(409, "feed-url-taken", "The site has this feed already.")
        if row.id is not None and fields["url"] != row.url:
            # Another address: what was fetched from the old one is not its news.
            await session.execute(delete(FeedItem).where(FeedItem.feed_id == row.id))
            fields |= {"fetched_at": None, "error": None, "error_detail": None}
    if fields.get("club_id") is not None and await session.get(Club, fields["club_id"]) is None:
        raise Problem(404, "club-not-found", "No such club.", club_id=fields["club_id"])
    for name, value in fields.items():
        setattr(row, name, value)
    if row.id is None:
        session.add(row)
    await session.commit()
    return await feed(session, row.id)


async def remove(session: AsyncSession, row: Feed) -> None:
    """The feed and its headlines."""
    await session.delete(row)
    await session.commit()


async def fetch_now(session: AsyncSession, row: Feed) -> Feed:
    """Editorial's *fetch now*: as the hourly round does, at once."""
    await fetch(session, row)
    await session.commit()
    return await feed(session, row.id)


# ---------------------------------------------------------------- readers


async def sources(session: AsyncSession) -> list[Feed]:
    """The feeds in their order — the list's choice of source."""
    return list(await session.scalars(_feeds()))


def items() -> Select:
    """Every gathered headline with its feed — narrowed and ordered by
    `filters.FeedItemFilter`."""
    return select(FeedItem).options(selectinload(FeedItem.feed))
