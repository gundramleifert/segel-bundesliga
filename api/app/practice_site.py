"""A practice club's site — the second profile, for development and the e2e suite.

    uv run python -m app.practice_site          # migrate SBL_DATABASE_URL, then write it

The same code runs the association's site and the clubs' (`docs/club-site-architecture.md`).
The association's profile is what the seed builds; this builds the **other** one on an empty
database: a site whose settings name a club, its legal notice and privacy policy as pages,
two top pages (one with a child), one news post, and the two accounts that keep a site —
its admin and its editor. Nothing here is real and everything says so: like
`app/practice.py`, it is what tests build, not what an installation starts with.

`scripts/dev-stack.sh --profile club` runs it; `e2e/fixtures.ts` reads `SBL_E2E_PROFILE`.
"""

from __future__ import annotations

import asyncio
from datetime import date

from sqlalchemy import select

from app.authz import SITE
from app.db import SessionLocal, engine
from app.models import Club, Post, PostKind, SitePage
from app.models.auth import Relation
from app.seed_site import seed_site
from app.seed_test_setup import _migrate
from app.seed_users import _account, _tuple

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
            if spec.get("parent"):
                page = await _one(session, SitePage, spec["slug"])
                page.parent_id = (await _one(session, SitePage, spec["parent"])).id
        if await _one(session, Post, POST["slug"]) is None:
            post = Post(kind=PostKind.NEWS, published_on=date(2026, 4, 1), published=True, **POST)
            session.add(post)
        for email, name, relation in ACCOUNTS:
            await _tuple(session, await _account(session, email, name), relation, SITE)
        await session.commit()
    print(f"Practice club site written: {CLUB['name']} — /, /about-us, /impressum")


async def _main() -> None:
    await _migrate()
    await practice_site()
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(_main())
