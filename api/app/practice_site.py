"""A practice club's site — the second profile, for development and the e2e suite.

    uv run python -m app.practice_site          # migrate SBL_DATABASE_URL, then write it

The same code runs the association's site and the clubs' (`docs/club-site-architecture.md`).
The association's profile is what the seed builds; this builds the **other** one on an empty
database: a site whose settings name a club, its legal notice and privacy policy as pages,
three top pages (one with a child, one listing the news gathered from two practice feeds,
Stories R-5 and B-25 — stored as a fetch would have stored them, never fetched), one news
post, and the two accounts that keep a site — its admin and its editor. Nothing here is
real and everything says so: like `app/practice.py`, it is what tests build, not what an
installation starts with.

`scripts/dev-stack.sh --profile club` runs it; `e2e/fixtures.ts` reads `SBL_E2E_PROFILE`.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select

from app.authz import SITE
from app.db import SessionLocal, engine
from app.models import Club, Feed, Post, PostKind, SitePage
from app.models.auth import Relation
from app.seed_site import seed_site
from app.seed_test_setup import _migrate
from app.seed_users import _account, _tuple
from app.services import feeds

CLUB = {"slug": "psc", "name": "Practice Sailing Club e. V.", "short_name": "PSC"}

#: The site's accounts: (email, name, site relation) — the same addresses as the
#: association's cast (`app/seed_users.py`), so a spec signs in the same way on both.
ACCOUNTS = [
    ("admin@sbl.example.com", "Alina Admin", Relation.ADMIN),
    ("redaktion@sbl.example.com", "Rita Redaktion", Relation.EDITOR),
]

_NOTE = "<p><em>Practice site — nothing on it is real.</em></p>"

PROFILE = {
    "name": CLUB["name"],
    "short_name": CLUB["short_name"],
    "logo_url": None,
    "accent": None,
    "contact_email": "board@example.com",
    "press_email": None,
    "address": "Practice Sailing Club e. V.\nHarbour Road 1\n00000 Example Town",
    "pages": [
        {
            "role": "legal_notice",
            "slug": "impressum",
            "title": "Impressum",
            "body": _NOTE + "<h2>Anbieter</h2><p>Practice Sailing Club e. V.<br>Harbour Road 1</p>",
        },
        {
            "role": "privacy",
            "slug": "datenschutz",
            "title": "Datenschutzerklärung",
            "body": _NOTE + "<h2>Verantwortlicher</h2><p>Practice Sailing Club e. V.</p>",
        },
        {
            "slug": "about-us",
            "title": "About us",
            "preview": "Who we are, since when, and where we sail.",
            "body": _NOTE + "<p>A club that exists to practise on.</p>",
            "position": 1,
        },
        {
            "slug": "youth",
            "title": "Youth",
            "preview": "Training for young sailors, every week.",
            "body": _NOTE + "<p>Tuesdays and Thursdays at the harbour.</p>",
            "position": 2,
        },
        {
            "slug": "club-life",
            "title": "Club life",
            "preview": "What the neighbouring clubs write on their own sites.",
            "body": _NOTE + "<p>The news of our neighbours, gathered from their feeds.</p>",
            "position": 3,
            "shows_feeds": True,
        },
        {
            "slug": "statutes",
            "title": "Statutes",
            "preview": "The club's statutes.",
            "body": _NOTE + "<h2>§ 1 Name</h2><p>The club is called Practice Sailing Club.</p>",
            "position": 1,
            "parent": "about-us",
        },
    ],
}

POST = {
    "slug": "practice-season-opens",
    "title": "The practice season opens",
    "teaser": "The first race of the practice season is on Saturday.",
    "body": _NOTE + "<p>Boats in the water at ten.</p>",
}


#: Two neighbours' feeds, as a fetch would have stored them (`feeds.parse`, `feeds.store`):
#: the e2e stacks never fetch (`SBL_FEED_POLL_MINUTES=0`), so nothing leaves the machine.
FEEDS = [
    ("https://harbour.example.com/feed/", "Harbour Club", ["Winter storage", "Crane day"]),
    (
        "https://lake.example.org/feed/",
        "Lake Club",
        ["Ice sailing", "Annual meeting", "New dinghy"],
    ),
]


def _document(host: str, titles: list[str], newest: datetime) -> bytes:
    def item(n: int, title: str) -> str:
        when = newest - timedelta(days=3 * n + len(host) % 3)
        summary = f"&lt;p&gt;Practice news: {title.lower()}. Nothing of it is real.&lt;/p&gt;"
        return (
            f"<item><title>{title}</title><link>https://{host}/{n}/</link>"
            f"<guid>{host}-{n}</guid><description>{summary}</description>"
            f"<pubDate>{when.strftime('%a, %d %b %Y %H:%M:%S +0000')}</pubDate></item>"
        )

    items = "".join(item(n, title) for n, title in enumerate(titles))
    return f'<rss version="2.0"><channel><title>{host}</title>{items}</channel></rss>'.encode()


async def _feeds(session) -> None:
    now = datetime.now(UTC)
    for position, (url, label, titles) in enumerate(FEEDS, start=1):
        feed = (await session.execute(select(Feed).where(Feed.url == url))).scalar_one_or_none()
        if feed is None:
            feed = Feed(url=url, label=label, position=position)
            session.add(feed)
            await session.flush()
        host = url.split("/")[2]
        await feeds.store(session, feed, feeds.parse(_document(host, titles, now), now))
        feed.fetched_at, feed.error, feed.error_detail = now, None, None


async def _one(session, model, slug: str):
    return (await session.execute(select(model).where(model.slug == slug))).scalar_one_or_none()


async def practice_site() -> None:
    """Writes the practice club's site into the database — again and again the same."""
    async with SessionLocal() as session:
        club = await _one(session, Club, CLUB["slug"])
        if club is None:
            club = Club(**CLUB)
            session.add(club)
            await session.flush()
        row = await seed_site(session, PROFILE)
        row.club_id = club.id
        for spec in PROFILE["pages"]:
            if spec.get("shows_feeds"):
                (await _one(session, SitePage, spec["slug"])).shows_feeds = True
            if spec.get("parent"):
                page = await _one(session, SitePage, spec["slug"])
                page.parent_id = (await _one(session, SitePage, spec["parent"])).id
        if await _one(session, Post, POST["slug"]) is None:
            post = Post(kind=PostKind.NEWS, published_on=date(2026, 4, 1), published=True, **POST)
            session.add(post)
        await _feeds(session)
        for email, name, relation in ACCOUNTS:
            await _tuple(session, await _account(session, email, name), relation, SITE)
        await session.commit()
    print(f"Practice club site written: {CLUB['name']} — /, /about-us, /club-life, /impressum")


async def _main() -> None:
    await _migrate()
    await practice_site()
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(_main())
