"""The club page — what its admin keeps (Story V-11) and what it computes (Story B-11).

Two halves, one page:

* **Keeping it**: city, website and description, written by the club's ``admin`` (the
  route checks it). Name and abbreviation are not among them — they are the league
  office's (A-1).
* **"How did they do"**: the club's place in each series table and in each scored
  event's daily standings — computed from `app/services/standings.py` on every read,
  never stored (CLAUDE.md, Domain decisions).
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Club, Team, TeamStatus
from app.problems import Problem
from app.scoring import TeamScore
from app.services.standings import SCORED_STATES, compute_event, compute_series

#: The fields the club's admin keeps (V-11) — never ``name`` or ``short_name``.
PAGE_FIELDS = ("city", "website", "description")


def clean_website(value: str | None) -> str | None:
    """A website is a link a visitor clicks, so only a web address: ``http(s)://…``.
    Empty clears it."""
    value = (value or "").strip()
    if not value:
        return None
    if not value.lower().startswith(("http://", "https://")) or len(value) < 10:
        raise Problem(
            422,
            "club-website-invalid",
            "The website must be a web address starting with http:// or https://.",
        )
    return value


def update_page(club: Club, changes: dict[str, str | None]) -> None:
    """Writes the page's own fields (V-11); an emptied field is cleared. The caller has
    checked the right and commits."""
    for name, value in changes.items():
        if name not in PAGE_FIELDS:
            raise ValueError(f"not a club page field: {name}")
        if name == "website":
            club.website = clean_website(value)
        else:
            setattr(club, name, (value or "").strip() or None)


def entered_events(club_id: int) -> Select[tuple[int | None]]:
    """The events the club has an accepted entry in — a subquery for "hosts or enters"
    (B-11). A request still waiting is not public."""
    return select(Team.event_id).where(
        Team.club_id == club_id,
        Team.event_id.is_not(None),
        Team.status == TeamStatus.ACCEPTED,
    )


@dataclass(frozen=True)
class Placing:
    """One of the club's teams in an event's daily standings."""

    team_name: str
    rank: int
    of: int


async def event_placings(
    session: AsyncSession, club_id: int, events: list[tuple[int, str]]
) -> tuple[dict[int, list[Placing]], dict[int, list[TeamScore]]]:
    """The club's teams' places in each live or final event (B-11), by event id — and
    the daily standings computed for them, so a series table need not compute them again.
    ``events`` are (id, status); a team without a score yet has no place."""
    scored = dict.fromkeys(event_id for event_id, status in events if status in SCORED_STATES)
    if not scored:
        return {}, {}
    scores = {event_id: await compute_event(session, event_id) for event_id in scored}
    names = dict(
        (
            await session.execute(
                select(Team.id, Team.name).where(
                    Team.club_id == club_id, Team.event_id.in_(list(scores))
                )
            )
        ).all()
    )
    placings: dict[int, list[Placing]] = {}
    for event_id, rows in scores.items():
        placings[event_id] = [
            Placing(team_name=names[row.team_id], rank=row.rank, of=len(rows))
            for row in sorted(rows, key=lambda row: row.rank)
            if row.team_id in names and row.rank > 0
        ]
    return placings, scores


async def series_places(
    session: AsyncSession,
    registrations: list[tuple[int, int]],
    event_scores: dict[int, list[TeamScore]] | None = None,
) -> dict[int, tuple[int, int]]:
    """The club's place in each series table (B-11): registration team id → (rank, of),
    for a series in which an act was scored; ``registrations`` are (team id, series id)."""
    places: dict[int, tuple[int, int]] = {}
    for team_id, series_id in registrations:
        rows = await compute_series(session, series_id, event_scores or {})
        if not any(row.event_ranks for row in rows):
            continue
        row = next((row for row in rows if row.team_id == team_id), None)
        if row is not None and row.rank > 0:
            places[team_id] = (row.rank, len(rows))
    return places
