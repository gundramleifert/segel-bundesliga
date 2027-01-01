from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from sqlalchemy import JSON, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.competition import Event
    from app.models.org import Team


class ResultCode(StrEnum):
    """Scoring codes per RRS Appendix A."""

    FINISHED = "FINISHED"
    DNS = "DNS"  # did not start
    DNF = "DNF"  # did not finish
    OCS = "OCS"  # on course side (early start)
    DSQ = "DSQ"  # disqualified
    DNE = "DNE"  # disqualification not excludable
    RDG = "RDG"  # redress
    ZFP = "ZFP"  # 20% penalty
    SCP = "SCP"  # scoring penalty
    RET = "RET"  # retired
    UFD = "UFD"  # U-flag disqualification (RRS 30.3)
    BFD = "BFD"  # black-flag disqualification (RRS 30.4)


class DidNotFinishCode(StrEnum):
    """The result codes scored as starters + 1 (RRS A5.2, A9/A10) — a subset of
    `ResultCode`, named in the OpenAPI document so the client reads it (review 2.9). UFD
    and BFD score like OCS and stay discardable unless the sailing instructions say
    otherwise (A5.3)."""

    DNS = ResultCode.DNS.value
    DNF = ResultCode.DNF.value
    OCS = ResultCode.OCS.value
    DSQ = ResultCode.DSQ.value
    DNE = ResultCode.DNE.value
    RET = ResultCode.RET.value
    UFD = ResultCode.UFD.value
    BFD = ResultCode.BFD.value


# Order as in the pairing lists: boat 1 is black, boat 6 is orange.
BOAT_COLORS = ("BLACK", "GREEN", "DARKBLUE", "RED", "GRAY", "ORANGE")


class RaceStatus(StrEnum):
    SCHEDULED = "scheduled"
    RUNNING = "running"
    FINISHED = "finished"
    ABANDONED = "abandoned"


class RaceSignal(StrEnum):
    """A flag the committee keeps displayed for a while (Story WL-3).

    Only these three are *state*: a postponement, an individual recall and a shortened
    course stay hoisted and mean something to the boats and the spectators. The gun, the
    general recall (First Substitute) and the abandonment (N) are transitions, not signals
    that linger — they change ``RaceStatus`` instead.
    """

    AP = "AP"  # postponed — only while scheduled
    X = "X"  # individual recall — only while running
    S = "S"  # shortened course — only while running


class PreparatoryFlag(StrEnum):
    """The preparatory signal of the start (RRS 26, 30): decides what an OCS tap means.

    Under P and I a boat over the line may return and start correctly, so the code is a
    clearable ``OCS``; under Z, U and the black flag the penalty stands (``ZFP``, ``UFD``,
    ``BFD``).
    """

    P = "P"
    I = "I"  # noqa: E741 — the flag is called I
    Z = "Z"
    U = "U"
    BLACK = "BLACK"

    @property
    def over_early_code(self) -> ResultCode:
        return {
            PreparatoryFlag.P: ResultCode.OCS,
            PreparatoryFlag.I: ResultCode.OCS,
            PreparatoryFlag.Z: ResultCode.ZFP,
            PreparatoryFlag.U: ResultCode.UFD,
            PreparatoryFlag.BLACK: ResultCode.BFD,
        }[self]


class Boat(Base, TimestampMixin):
    """One of the six identical league boats of a matchday.

    The pairing lists list them as BLACK, GREEN, DARKBLUE, RED, GRAY, ORANGE.
    """

    __tablename__ = "boat"
    __table_args__ = (UniqueConstraint("event_id", "number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("event.id"), index=True)
    number: Mapped[int]
    color: Mapped[str | None] = mapped_column(String(24), default=None)
    sail_number: Mapped[str | None] = mapped_column(String(32), default=None)
    name: Mapped[str | None] = mapped_column(String(80), default=None)

    event: Mapped[Event] = relationship(back_populates="boats")
    race_entries: Mapped[list[RaceEntry]] = relationship(back_populates="boat")


class Flight(Base, TimestampMixin):
    """A round: three races, after which each of the 18 teams has sailed once."""

    __tablename__ = "flight"
    __table_args__ = (UniqueConstraint("event_id", "number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("event.id"), index=True)
    number: Mapped[int]

    event: Mapped[Event] = relationship(back_populates="flights")
    races: Mapped[list[Race]] = relationship(
        back_populates="flight", cascade="all, delete-orphan", order_by="Race.number_in_flight"
    )


class Race(Base, TimestampMixin):
    __tablename__ = "race"
    __table_args__ = (UniqueConstraint("flight_id", "number_in_flight"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    flight_id: Mapped[int] = mapped_column(ForeignKey("flight.id"), index=True)
    number_in_flight: Mapped[int]
    # Sequential across the whole matchday (1..48) — the number that appears on result
    # sheets.
    sequence: Mapped[int] = mapped_column(index=True)
    status: Mapped[str] = mapped_column(String(16), default=RaceStatus.SCHEDULED)
    # Set by the race committee's screen (Story WL-3, ``services/race_state.py``), never
    # by result entry alone: a result recorded from the correction tab finishes a race
    # that was never "running" here, and that is fine — ``finished_at`` is then the
    # moment the result landed.
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    # The signal currently displayed for this race (``RaceSignal``), None when nothing is
    # up. A flag on the mast is state; its hoist is an ``AuditLog`` row.
    signal: Mapped[str | None] = mapped_column(String(8), default=None)
    # The preparatory flag of the start (``PreparatoryFlag``); decides which code a boat
    # over the line at the start gets.
    preparatory: Mapped[str] = mapped_column(String(8), default=PreparatoryFlag.P)
    # The start sequence as the race committee's screen holds it (``StartSequence``,
    # Stories WL-3, B-5): stored so the live page can show flags and countdown, never read
    # back to drive anything — the committee's phone runs the sequence. A JSON value like
    # ``Event.print_settings``: a handful of fields nobody queries. The start clears it.
    start_sequence: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)
    # The course this race was started on (Story L-2): stamped at the start with the
    # event's active course, so a re-lay between races changes nothing about a race that
    # is over. NULL until a course is laid — a race can be sailed without tracking.
    course_id: Mapped[int | None] = mapped_column(ForeignKey("course.id"), default=None)

    # Optimistic lock for the race committee's offline sync.
    version: Mapped[int] = mapped_column(default=0)

    flight: Mapped[Flight] = relationship(back_populates="races")
    entries: Mapped[list[RaceEntry]] = relationship(
        back_populates="race", cascade="all, delete-orphan"
    )


class EventCrew(Base, TimestampMixin):
    """Who sails for a team at **this** matchday.

    Two levels that mustn't be confused:

    * ``TeamMembership`` is the **season squad** — who's allowed to enter for the club in
      this league at all (ten people, Story V-1).
    * ``EventCrew`` is the **lineup for a matchday** — who actually sails (four people,
      Story V-2).

    A person sails for at most one team at a given matchday; otherwise they'd be on two
    boats at once.
    """

    __tablename__ = "event_crew"
    __table_args__ = (UniqueConstraint("event_id", "person_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("event.id"), index=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("team.id"), index=True)
    person_id: Mapped[int] = mapped_column(ForeignKey("person.id"), index=True)
    role: Mapped[str] = mapped_column(String(16))


class RaceEntry(Base, TimestampMixin):
    """Team on a boat in a race — both a pairing-list row and the result holder.

    The pairing list exists before the race (``code`` is NULL then), and the result fills
    in the same row. Deliberately no separate ``Result`` table: one join fewer, and the
    one-to-one relationship would be enforced anyway.

    The raw fields ``code``, ``finish_position`` and ``redress_points`` are all there is:
    points are computed from them on every read (``app/services/standings.py``), never
    stored — a stored copy is one a forgotten recompute leaves wrong (review 2.1). A
    protest decision stays a data change and never becomes a data migration.
    """

    __tablename__ = "race_entry"
    __table_args__ = (
        # Named by hand, like ExternalId's: both would be `uq_race_entry_race_id` by the
        # convention, which Postgres refuses.
        UniqueConstraint("race_id", "team_id", name="uq_race_entry_race_team"),
        UniqueConstraint("race_id", "boat_id", name="uq_race_entry_race_boat"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    race_id: Mapped[int] = mapped_column(ForeignKey("race.id"), index=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("team.id"), index=True)
    boat_id: Mapped[int] = mapped_column(ForeignKey("boat.id"), index=True)

    code: Mapped[str | None] = mapped_column(String(16), default=None)
    finish_position: Mapped[int | None] = mapped_column(default=None)
    # Only set for RDG: the score awarded by the jury.
    redress_points: Mapped[float | None] = mapped_column(default=None)

    race: Mapped[Race] = relationship(back_populates="entries")
    team: Mapped[Team] = relationship(back_populates="race_entries")
    boat: Mapped[Boat] = relationship(back_populates="race_entries")
