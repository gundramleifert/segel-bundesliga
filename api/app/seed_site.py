"""The association's site settings — what the code named until 2026-12-13 (Story A-16).

Data, not code: the association's installation is this row and its two legal pages, the
clubs' installations theirs (`docs/club-site-architecture.md`). Migrations
`0008_site_profile` and `0009_site_about` (the home texts, the board, the leagues' texts)
wrote the same into the running installation; the seed writes it into a fresh development
database.
"""

from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import League, SitePage, SiteSettings

ASSOCIATION = json.loads(
    (Path(__file__).parent / "seed_data" / "site" / "association.json").read_text("utf-8")
)


async def seed_site(session: AsyncSession, profile: dict | None = None) -> SiteSettings:
    """A site's settings row and its legal pages (``role``: ``legal_notice``,
    ``privacy``), made or set back to the profile's values — the association's unless
    another is given — and what its leagues say about themselves (``league_about``, by
    the league's slug)."""
    profile = profile or ASSOCIATION
    row = await session.get(SiteSettings, 1)
    if row is None:
        row = SiteSettings(id=1)
        session.add(row)
    for field, value in profile.items():
        if field not in {"pages", "club", "league_about"}:
            setattr(row, field, value)
    for spec in profile.get("pages", []):
        page = (
            await session.execute(select(SitePage).where(SitePage.slug == spec["slug"]))
        ).scalar_one_or_none()
        if page is None:
            page = SitePage(slug=spec["slug"])
            session.add(page)
        page.title, page.body, page.published = spec["title"], spec["body"], True
        page.preview = spec.get("preview")
        page.position = spec.get("position", 0)
        await session.flush()
        if spec.get("role"):
            setattr(row, f"{spec['role']}_page_id", page.id)
    for slug, about in profile.get("league_about", {}).items():
        league = (
            await session.execute(select(League).where(League.slug == slug))
        ).scalar_one_or_none()
        if league is not None:
            league.about = about
    await session.flush()
    return row
