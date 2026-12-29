"""Which year is currently in effect.

A series carries its year in its name ("DSBL 2026"). The *current* year is the most
recent one that isn't in the future — deliberately not simply the highest: "DSBL 2027" is
created back in 2026 already, so clubs can be assigned to it, and that mustn't switch the
public site over to a year nobody has registered for yet.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Series, Team, TeamStatus


async def current_year(
    session: AsyncSession, *, published_only: bool = False, league_id: int | None = None
) -> int | None:
    """The year currently in effect.

    ``league_id`` asks the same question of one league's series only.

    ``published_only`` restricts the question to series the public can see. The public
    site passes it for the same reason the rule exists at all: an unpublished draft for
    next year must not switch the site over to a year that shows nothing.
    """
    year = datetime.now(UTC).year
    visible = (Series.published.is_(True),) if published_only else ()
    # A league's page asks about its own years: the DSBL may already have published next
    # year's series while the Junioren-Liga has not.
    if league_id is not None:
        visible = (*visible, Series.league_id == league_id)

    current = (
        await session.execute(
            select(Series.year)
            .where(Series.year.is_not(None), Series.year <= year, *visible)
            .order_by(Series.year.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if current is not None:
        return current

    # If only future years exist, the earliest one applies — better than none at all.
    return (
        await session.execute(
            select(Series.year)
            .where(Series.year.is_not(None), *visible)
            .order_by(Series.year)
            .limit(1)
        )
    ).scalar_one_or_none()


async def series_of_year(session: AsyncSession, year: int | None) -> list[Series]:
    """All series of a given year, ordered by level."""
    if year is None:
        return []
    return list(
        (
            await session.execute(
                select(Series)
                .where(Series.year == year)
                .order_by(Series.level.nulls_last(), Series.name)
            )
        ).scalars()
    )


async def published_series_of_every_year(session: AsyncSession) -> list[Series]:
    """Every published series, newest year first — the page `/series` (Story B-16)."""
    return list(
        (
            await session.execute(
                select(Series)
                .where(Series.published.is_(True))
                .order_by(Series.year.desc().nulls_last(), Series.level.nulls_last(), Series.name)
            )
        ).scalars()
    )


async def entered_teams(session: AsyncSession, series_ids: list[int]) -> dict[int, list[Team]]:
    """Series ID -> the teams entered so far (accepted): each club's registration, and a
    club's second or later team in one of the acts once (Story B-14, VA-13) — what a
    league's page lists before the first race. By club, then number."""
    if not series_ids:
        return {}
    rows = (
        await session.execute(
            select(Team)
            .where(
                Team.series_id.in_(series_ids),
                Team.status == TeamStatus.ACCEPTED,
                # The registration, or a further team in an act; an act's first team is
                # the registration again.
                (Team.event_id.is_(None)) | (Team.number > 1),
            )
            .order_by(Team.club_id, Team.number, Team.id)
        )
    ).scalars()
    teams: dict[int, dict[tuple[int, int], Team]] = {}
    for team in rows:
        teams.setdefault(team.series_id, {}).setdefault((team.club_id, team.number), team)
    return {series_id: list(found.values()) for series_id, found in teams.items()}
