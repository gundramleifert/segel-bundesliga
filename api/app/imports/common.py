"""What both importers share: the run's report, the `ExternalId` lookups, the club key.

Matching is by `ExternalId`, never by name (Domain decisions): SAP Sailing, Manage2Sail and
this site spell every club differently. What a source *does* share with us is the club's
**code** — `HSC`, `NRV`, `VSaW` — so a code is how a club this site already has is found
the first time; from then on the `ExternalId` row is the link.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import Club, Event, ExternalId, ImportRun, Series, Team, Venue
from app.models.base import Base
from app.services.lookup import unique_slug
from app.services.participation import event_entry, team_name
from app.text import slugify

USER_AGENT = "dsl-website-import/1.0 (+https://github.com/gundramleifert/segel-bundesliga)"


@dataclass
class Report:
    """What one run did — printed at the end and kept in ``ImportRun.summary``."""

    created: Counter[str] = field(default_factory=Counter)
    updated: Counter[str] = field(default_factory=Counter)
    unchanged: Counter[str] = field(default_factory=Counter)
    # A result recorded here that the source disagrees with: kept, never overwritten.
    conflicts: list[str] = field(default_factory=list)
    # Rows the source has that could not be tied to anything here.
    unassigned: list[str] = field(default_factory=list)
    # What the source has and was left out on purpose — a member list (Story A-17).
    skipped: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def tally(self, kind: str, what: str, n: int = 1) -> None:
        {"created": self.created, "updated": self.updated, "unchanged": self.unchanged}[kind][
            what
        ] += n

    def merge(self, part: Report) -> None:
        """Adds another run's counts and lines to this one — a total over several runs."""
        self.created.update(part.created)
        self.updated.update(part.updated)
        self.unchanged.update(part.unchanged)
        self.conflicts.extend(part.conflicts)
        self.unassigned.extend(part.unassigned)
        self.skipped.extend(part.skipped)
        self.warnings.extend(part.warnings)
        self.errors.extend(part.errors)

    def as_json(self) -> dict[str, Any]:
        return {
            "created": dict(self.created),
            "updated": dict(self.updated),
            "unchanged": dict(self.unchanged),
            "conflicts": self.conflicts,
            "unassigned": self.unassigned,
            "skipped": self.skipped,
            "warnings": self.warnings,
            "errors": self.errors,
        }

    def render(self) -> str:
        def counts(counter: Counter[str]) -> str:
            return ", ".join(f"{n} {what}" for what, n in sorted(counter.items())) or "nothing"

        lines = [
            f"created:   {counts(self.created)}",
            f"updated:   {counts(self.updated)}",
            f"unchanged: {counts(self.unchanged)}",
        ]
        for title, items in (
            ("conflicts (kept ours)", self.conflicts),
            ("unassigned", self.unassigned),
            ("skipped", self.skipped),
            ("warnings", self.warnings),
            ("errors", self.errors),
        ):
            if items:
                lines.append(f"{title}: {len(items)}")
                lines.extend(f"  - {item}" for item in items)
        return "\n".join(lines)


def sap_site(api_base: str) -> str:
    """A SAP Sailing server's own address from its API's — ``https://hnv.sapsailing.com``
    from ``https://hnv.sapsailing.com/sailingserver/api`` — where its pages are (B-21)."""
    return api_base.rstrip("/").removesuffix("/sailingserver/api")


async def start_run(session: AsyncSession, source: str, reference: str) -> ImportRun:
    run = ImportRun(source=source, reference=reference[:200], started_at=datetime.now(UTC))
    session.add(run)
    await session.flush()
    return run


def finish_run(run: ImportRun, report: Report) -> None:
    run.finished_at = datetime.now(UTC)
    run.ok = not report.errors
    run.summary = report.as_json()


async def run_import(
    sessions: async_sessionmaker[AsyncSession],
    source: str,
    reference: str,
    work: Callable[[AsyncSession, Report], Awaitable[None]],
    report: Report | None = None,
) -> Report:
    """One transaction and one ``ImportRun``: ``work`` fills a report, the run records it.

    A ``work`` that raises is rolled back whole, and its run records only the error —
    nothing of it was kept, so nothing of it is counted. The exception is not re-raised:
    the caller reads it from the report, and a batch goes on with its next item.
    """
    report = report if report is not None else Report()
    async with sessions() as session:
        run = await start_run(session, source, reference)
        try:
            await work(session, report)
        except Exception as error:
            await session.rollback()
            report = Report(errors=[f"{reference}: {type(error).__name__}: {error}"])
            run = await start_run(session, source, reference)
        finish_run(run, report)
        await session.commit()
    return report


async def linked[M: Base](session: AsyncSession, model: type[M], source: str, key: str) -> M | None:
    """The row the source's ``key`` is linked to, if any."""
    entity_id = (
        await session.execute(
            select(ExternalId.entity_id).where(
                ExternalId.source == source,
                ExternalId.entity_type == model.__tablename__,
                ExternalId.external_key == key,
            )
        )
    ).scalar_one_or_none()
    return None if entity_id is None else await session.get(model, entity_id)


async def link_key(
    session: AsyncSession, model: type[Base], source: str, entity_id: int
) -> str | None:
    """The source's key for one of our rows — the reverse of ``linked``."""
    return (
        await session.execute(
            select(ExternalId.external_key).where(
                ExternalId.source == source,
                ExternalId.entity_type == model.__tablename__,
                ExternalId.entity_id == entity_id,
            )
        )
    ).scalar_one_or_none()


async def link(session: AsyncSession, row: Base, source: str, key: str) -> None:
    session.add(
        ExternalId(
            source=source,
            entity_type=row.__tablename__,
            entity_id=row.id,  # type: ignore[attr-defined]
            external_key=key,
        )
    )
    await session.flush()


async def relink(session: AsyncSession, row: Base, source: str, key: str) -> None:
    """Points the row's link at a new key — the thing it stood for at the source is gone
    and was made again there (a team SAP no longer has, Story VA-15)."""
    existing = (
        await session.execute(
            select(ExternalId).where(
                ExternalId.source == source,
                ExternalId.entity_type == row.__tablename__,
                ExternalId.entity_id == row.id,  # type: ignore[attr-defined]
            )
        )
    ).scalar_one_or_none()
    if existing is None:
        await link(session, row, source, key)
    else:
        existing.external_key = key
        await session.flush()


async def club_by_code(session: AsyncSession, code: str, source: str) -> Club | None:
    """The one club here whose short name **is** this code and that no other key of this
    source claims yet — the first-run bridge to a club this site already has.

    Case-insensitive (`VSaW` here, `VSAW` at Manage2Sail), against the codes read once per
    session. Two clubs with the same code here means nothing is guessed.
    """
    candidates = (await _clubs_by_code(session)).get(code.strip().casefold(), [])
    if len(candidates) != 1:
        return None
    club = candidates[0]
    if await link_key(session, Club, source, club.id) is not None:
        return None
    return club


_CLUBS_BY_CODE = "imports.clubs_by_code"


async def _clubs_by_code(session: AsyncSession) -> dict[str, list[Club]]:
    """Every club here by its case-folded code, read once per session — one run.

    Once is enough: a club this run creates is linked at once, and a linked club is never
    a code match, so the clubs that existed before the run are the only candidates.
    """
    index = session.info.get(_CLUBS_BY_CODE)
    if index is None:
        index = defaultdict(list)
        for club in (await session.execute(select(Club))).scalars():
            index[club.short_name.strip().casefold()].append(club)
        session.info[_CLUBS_BY_CODE] = index
    return index


async def resolve_club(
    session: AsyncSession,
    report: Report,
    *,
    source: str,
    key: str,
    code: str,
    name: str,
    match_by_code: bool = True,
) -> Club:
    """The club for this source key: linked before, else found by its code, else new."""
    club = await linked(session, Club, source, key)
    if club is not None:
        report.tally("unchanged", "clubs")
        return club
    club = await club_by_code(session, code, source) if match_by_code else None
    if club is not None:
        await link(session, club, source, key)
        report.tally("updated", "clubs (linked)")
        return club
    club = Club(
        slug=await unique_slug(session, Club, code),
        name=name.strip() or code,
        short_name=code.strip()[:32],
    )
    session.add(club)
    await session.flush()
    await link(session, club, source, key)
    report.tally("created", "clubs")
    return club


async def venue_for_city(session: AsyncSession, report: Report, city: str) -> Venue:
    """The venue named after the matchday's city — the seed's `Kiel`, or a new one."""
    slug = slugify(city)
    venue = (await session.execute(select(Venue).where(Venue.slug == slug))).scalar_one_or_none()
    if venue is None:
        venue = (
            await session.execute(
                select(Venue).where(func.lower(Venue.city) == city.lower()).limit(1)
            )
        ).scalar_one_or_none()
    if venue is None:
        venue = Venue(slug=slug, name=city, city=city)
        session.add(venue)
        await session.flush()
        report.tally("created", "venues")
    return venue


async def enter_team(
    session: AsyncSession, report: Report, club: Club, series: Series, event: Event, number: int
) -> Team:
    """The club's registration for the series and its team ``number`` in this act — both
    rows the model asks for (Domain decisions: `Team` is the enrollment). A club's second
    team (`KYC (SH) 2`) is an entry of its own, lined up from the club's one squad (Story
    VA-13), so the club stays registered once."""
    registration = (
        await session.execute(
            select(Team).where(
                Team.club_id == club.id, Team.series_id == series.id, Team.event_id.is_(None)
            )
        )
    ).scalar_one_or_none()
    if registration is None:
        session.add(Team(name=club.short_name, club_id=club.id, series_id=series.id))
        report.tally("created", "series registrations")
    entry = await event_entry(session, event.id, club.id, number)
    if entry is None:
        if number > event.teams_per_club:
            event.teams_per_club = number
            report.tally("updated", "events (teams per club)")
        entry = Team(
            name=team_name(club, number),
            number=number,
            club_id=club.id,
            series_id=series.id,
            event_id=event.id,
        )
        session.add(entry)
        report.tally("created", "event entries")
    else:
        report.tally("unchanged", "event entries")
    await session.flush()
    return entry
