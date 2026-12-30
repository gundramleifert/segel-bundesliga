"""``/llms.txt`` (Story B-26, llmstxt.org): what the site is and where to look, for an AI
assistant — generated from the published data and the installation's configuration, never
written by hand, so a club's installation describes itself from its own rows.

The format: ``# name``, ``> summary``, then ``##`` sections of ``- [title](url): note``.
Public URLs follow ``docs/site-structure.md`` (``web/src/lib/site.ts::href``).
"""

from __future__ import annotations

from sqlalchemy import exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app import mcp
from app.config import settings
from app.models import Event, League, Post, PostKind, Series

#: How many of the newest posts each of the two lists names.
NEWEST = 15


def _line(title: str, url: str, note: str | None = None) -> str:
    title = title.replace("[", "(").replace("]", ")")
    return f"- [{title}]({url})" + (f": {note}" if note else "")


async def render(session: AsyncSession) -> str:
    site = settings.site_url.rstrip("/")
    published_series = (
        select(Series)
        .where(Series.published.is_(True))
        .options(selectinload(Series.league))
        .order_by(Series.year.desc(), Series.name)
    )
    series = list((await session.execute(published_series)).scalars())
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
    # An event shown publicly: published, and its series too if it has one.
    from_sap = await session.scalar(
        select(
            exists().where(
                Event.published.is_(True),
                Event.sap_leaderboard.is_not(None),
                or_(
                    Event.series_id.is_(None),
                    Event.series_id.in_(select(Series.id).where(Series.published.is_(True))),
                ),
            )
        )
    )

    name = settings.mail_from_name
    out = [f"# {name}", ""]
    summary = "Standings, events and results, notice boards, news and press releases"
    if leagues:
        summary += " of " + ", ".join(league.name for league in leagues)
    out += [f"> {summary}. Everything below is published on the site.", ""]

    if leagues:
        out.append("## Leagues")
        for league in leagues:
            base = f"{site}/{league.slug}"
            out.append(_line(league.name, base, league.tagline))
            for title, path in (
                ("standings", "standings"),
                ("season", "season"),
                ("notice board", "notice-board"),
                ("news", "news"),
                ("press", "press"),
            ):
                out.append("  " + _line(f"{league.name}: {title}", f"{base}/{path}"))
        out.append("")

    in_a_league = [s for s in series if s.league is not None and s.year is not None]
    if in_a_league:
        out.append("## Series")
        for s in in_a_league:
            out.append(_line(s.name, f"{site}/{s.league.slug}/{s.year}/standings"))
        out.append("")

    for heading, kind in (("News", PostKind.NEWS), ("Press releases", PostKind.PRESS)):
        of_kind = [p for p in posts if p.kind == kind][:NEWEST]
        if not of_kind:
            continue
        out.append(f"## {heading}")
        for post in of_kind:
            league = None if post.association or not post.leagues else post.leagues[0].slug
            path = f"/{league}/news/{post.slug}" if league else f"/news/{post.slug}"
            out.append(_line(post.title, site + path, post.teaser))
        out.append("")

    out += [
        "## About",
        _line("Legal notice", f"{site}/legal-notice"),
        _line("Privacy policy", f"{site}/privacy"),
        "",
    ]

    assistants = []
    if settings.feature_on("mcp"):
        assistants.append(
            _line(
                "MCP endpoint",
                f"{site}{mcp.PATH}",
                "streamable HTTP. Without a token: the public reading tools — what the public "
                "pages show. With a personal access token a person made on the site: that "
                "person's rights",
            )
        )
    if from_sap:
        assistants.append(
            _line(
                "SAP Sailing Analytics",
                "https://www.sapsailing.com",
                f"results marked results_from_sap came from SAP Sailing; credit them with "
                f"“{mcp.SAP_CREDIT.split(' — ')[0]}”",
            )
        )
    if assistants:
        out += ["## For AI assistants", *assistants, ""]
    return "\n".join(out)
