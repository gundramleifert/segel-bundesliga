"""The states of one race, and what result entry may do to them.

* **Races run strictly one at a time.** A result for a *scheduled* race is refused while
  another one is ``running`` (a state an import can leave behind). Correcting a
  ``finished`` race is always allowed; that is the protest case and the reason the
  results tab exists.
* **An abandoned race has no result**; scoring reads ``RaceEntry``, never
  ``Race.status``.
* **A result for every boat finishes the race** (:func:`finish_race`), and an import that
  found results for a race still ``scheduled`` marks it ``finished``
  (:func:`record_imported_finish`).
* **Nothing here commits.** The router commits and then publishes on the live stream
  (``app/live.py``: after the commit, never inside the transaction).
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Event, Flight, Race, RaceStatus
from app.problems import Problem
from app.services.audit import EntityType, audit


async def running_race(
    session: AsyncSession, event_id: int, *, other_than: int | None = None
) -> Race | None:
    """The race of this event that is on the water right now, if any."""
    stmt = (
        select(Race)
        .join(Flight, Race.flight_id == Flight.id)
        .where(Flight.event_id == event_id, Race.status == RaceStatus.RUNNING)
    )
    if other_than is not None:
        stmt = stmt.where(Race.id != other_than)
    return (await session.execute(stmt.order_by(Race.sequence).limit(1))).scalar_one_or_none()


def current_sequence(races: Iterable[Race]) -> int | None:
    """The sequence number of the race the committee is on: the one running, else the first
    still open (neither finished nor abandoned). ``None`` when every race is done.

    The race the results tab marks.
    """
    ordered = sorted(races, key=lambda race: race.sequence)
    running = next((race for race in ordered if race.status == RaceStatus.RUNNING), None)
    if running is not None:
        return running.sequence
    open_race = next(
        (
            race
            for race in ordered
            if race.status not in (RaceStatus.FINISHED, RaceStatus.ABANDONED)
        ),
        None,
    )
    return open_race.sequence if open_race is not None else None


def _already_running(other: Race) -> Problem:
    return Problem(
        409,
        "race-already-running",
        f"Race {other.sequence} is still running; races run one at a time.",
        race_id=other.id,
        sequence=other.sequence,
    )


async def hold(session: AsyncSession, event: Event, race: Race) -> None:
    """Takes the event's row until the transaction ends, then reads ``race`` afresh: of two
    requests changing the event's races at once, the second waits for the first and sees
    what it wrote — "one race at a time" and a race's version hold (REVIEW_2027-01 B.7,
    REVIEW_2026-11 2.7). ``FOR NO KEY UPDATE``, so rows pointing at the event are not held
    up."""
    await session.execute(
        select(Event.id).where(Event.id == event.id).with_for_update(key_share=True)
    )
    await session.refresh(race)


def guard_result_entry(race: Race) -> None:
    """What the result PUT must refuse, so this state machine is not advisory.

    Synchronous on purpose so the caller can also use it before it has loaded entries;
    the one query it needs is done by :func:`refuse_if_another_is_running`.
    """
    if race.status == RaceStatus.ABANDONED:
        raise Problem(
            409,
            "race-abandoned",
            f"Race {race.sequence} was abandoned; it has no result.",
            race_id=race.id,
        )


async def refuse_if_another_is_running(session: AsyncSession, event: Event, race: Race) -> None:
    """A *scheduled* race gets no result while another race is on the water.

    A ``running`` race may (that is the finish), and a ``finished`` one may (that is a
    correction, the protest case).
    """
    if race.status != RaceStatus.SCHEDULED:
        return
    other = await running_race(session, event.id, other_than=race.id)
    if other is not None:
        raise _already_running(other)


def finish_race(session: AsyncSession, race: Race, *, actor: str) -> None:
    """Every boat has a result: the race is over. Called by the result PUT."""
    if race.status == RaceStatus.FINISHED:
        return
    race.status = RaceStatus.FINISHED
    race.finished_at = datetime.now(UTC)
    audit(session, EntityType.RACE, race.id, "finish", actor)


def record_imported_finish(race: Race, *, finished_at: datetime | None = None) -> None:
    """An import (or the practice season) found results for a race still ``scheduled``:
    it was sailed elsewhere and is ``finished``. A state the committee set stays theirs."""
    if race.status == RaceStatus.SCHEDULED:
        race.status = RaceStatus.FINISHED
        race.finished_at = finished_at
