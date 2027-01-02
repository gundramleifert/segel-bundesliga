"""Request and response models for administrative endpoints."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field, PositiveInt, field_serializer, field_validator

from app.models.racing import RaceStatus, ResultCode
from app.schemas.public import BoatOut, TeamOut
from app.scoring import ScoringConfig


class PairingImportRequest(BaseModel):
    """Import a list created elsewhere — for example from the Java tool."""

    schedule_config: str = Field(description="Content of schedule_cfg.yml")
    pairing_list: str = Field(description="Content of pairing_list.yml")


class PublishResult(BaseModel):
    boats: int
    flights: int
    races: int
    entries: int
    quality: dict[str, Any] = Field(default_factory=dict)


class RaceResultIn(BaseModel):
    """A result as recorded by the race officer.

    ``code`` may be **null**, meaning "this boat has no result recorded" — which clears
    code, position and redress alike. That is not an edge case: a race begins with every
    boat in that state and is entered one at a time, and undoing a tap puts a boat back
    into it (Story WL-2). Without it the entry screen had to report a boat whose position
    had not been typed yet as ``FINISHED`` with no position, and be told off for it.
    """

    boat_number: int
    code: ResultCode | None = None
    finish_position: int | None = None
    redress_points: float | None = None


class RaceResultsIn(BaseModel):
    results: list[RaceResultIn]
    # Version the submitter last saw. If it no longer matches, someone else changed this
    # race in the meantime — the later entry still wins, but the discarded state is
    # written to AuditLog first (see put_race_result) rather than silently dropped.
    #
    # No idempotency key: this endpoint is a PUT that fully re-applies the submitted
    # boats' results, so resubmitting the same payload is already safe on its own —
    # true double-submission protection would only matter with offline queuing.
    version: int | None = None


class RaceResultsOut(BaseModel):
    race_id: int
    sequence: int
    status: RaceStatus
    version: int
    applied: bool
    overwrote_existing: bool = False
    note: str | None = None


class TeamPenaltyIn(BaseModel):
    """A team's penalty for the matchday as a whole (Story WL-4). ``points: null`` removes
    it."""

    points: float | None = Field(default=None, gt=0, le=100)
    note: str | None = Field(default=None, max_length=300)


class TeamPenaltyOut(BaseModel):
    team_id: int
    points: float | None
    note: str | None


class RaceEntryOut(BaseModel):
    """One boat's pairing and (if entered) result in a race, for the entry screen."""

    boat_number: int
    team: TeamOut
    code: ResultCode | None = None
    finish_position: int | None = None
    redress_points: float | None = None
    points: float | None = None
    is_discarded: bool = False


class AdminRaceOut(BaseModel):
    """A single race with pairing and current result state — Story WL-2."""

    id: int
    sequence: int
    flight: int
    race_in_flight: int
    status: RaceStatus
    version: int
    # `started_at` as an import found it; `finished_at` when the last result landed.
    started_at: datetime | None = None
    finished_at: datetime | None = None
    entries: list[RaceEntryOut]

    @field_serializer("started_at", "finished_at")
    def _utc(self, value: datetime | None) -> str | None:
        # One shape for the committee's screen: UTC, written with `Z`.
        if value is None:
            return None
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


class AdminRacesOut(BaseModel):
    event_id: int
    boats: list[BoatOut]
    races: list[AdminRaceOut]
    # The race the committee is on — running, else the first still open; ``None`` when all
    # are done (Story WL-2, ``services/race_state.py::current_sequence``).
    current_sequence: int | None = None


_SCORING_DEFAULTS = ScoringConfig()


class ScoringIn(BaseModel):
    """A series' scoring parameters, stored as ``Series.scoring`` (JSON).

    Validated on the way in because ``ScoringConfig.from_json`` reads the stored JSON on
    every standings request: a junk value saved here would break every one of them. The
    defaults are ``ScoringConfig``'s — racing without discards, a 20 % penalty (RRS 44.3).
    """

    discard_after: list[PositiveInt] = Field(
        default_factory=lambda: list(_SCORING_DEFAULTS.discard_after),
        description="After how many races sailed each discard applies, ascending.",
    )
    penalty_percent: int = Field(
        default=_SCORING_DEFAULTS.penalty_percent,
        ge=0,
        le=100,
        description="Percentage penalty (ZFP/SCP) based on starters.",
    )

    @field_validator("discard_after")
    @classmethod
    def _ascending(cls, value: list[int]) -> list[int]:
        if value != sorted(set(value)):
            raise ValueError("discard_after must be strictly ascending")
        return value
