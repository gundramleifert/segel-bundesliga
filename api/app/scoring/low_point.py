"""Low-Point scoring per World Sailing RRS Appendix A.

Points are never stored, but always calculated from raw data (``RaceEntry.code`` and
``finish_position``). A protest decision thus changes one row, not derived tables.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, NamedTuple

from app.models.racing import ResultCode

# Codes treated as "not scored": points = starters + 1 (RRS A9/A10).
DID_NOT_FINISH_CODES = frozenset(
    {
        ResultCode.DNS,
        ResultCode.DNF,
        ResultCode.OCS,
        ResultCode.DSQ,
        ResultCode.DNE,
        ResultCode.RET,
        # RRS A5.2: a U-flag or black-flag disqualification scores like OCS. Both stay
        # discardable unless the sailing instructions say otherwise (A5.3).
        ResultCode.UFD,
        ResultCode.BFD,
    }
)

# Non-discardable (RRS A2.1): a DNE remains even when discards apply.
NON_DISCARDABLE_CODES = frozenset({ResultCode.DNE})


@dataclass(frozen=True)
class ScoringConfig:
    """Scoring parameters of a series. Comes from ``Series.scoring``, not from code."""

    # After how many races sailed, each discard applies, in ascending order.
    # Empty = no discards (the normal case for a Bundesliga matchday).
    discard_after: tuple[int, ...] = ()
    # Percentage penalty (ZFP/SCP) based on starters.
    penalty_percent: int = 20

    @classmethod
    def from_json(cls, data: dict[str, Any] | None) -> ScoringConfig:
        data = data or {}
        default = cls()
        return cls(
            discard_after=tuple(data.get("discard_after", default.discard_after)),
            penalty_percent=int(data.get("penalty_percent", default.penalty_percent)),
        )


@dataclass(frozen=True)
class RaceResult:
    """A team's result in a race, enriched with the starter count."""

    race_id: int
    sequence: int
    starters: int
    code: str | None = None
    finish_position: int | None = None
    redress_points: float | None = None

    @property
    def scored(self) -> bool:
        """Whether the race is scored for this team (result is present)."""
        return self.code is not None


@dataclass
class TeamScore:
    team_id: int
    total: float
    net: float
    points_by_race: dict[int, float] = field(default_factory=dict)
    discarded_races: set[int] = field(default_factory=set)
    # The matchday penalty (Story WL-4), already inside ``total`` and ``net``.
    penalty: float = 0.0
    rank: int = 0


def race_points(result: RaceResult, config: ScoringConfig) -> float:
    """A team's points in a race. Lower is better."""
    if result.code is None:
        raise ValueError(f"Race {result.race_id} has no result for this team")

    dnf_points = float(result.starters + 1)

    if result.code == ResultCode.RDG:
        if result.redress_points is None:
            raise ValueError(f"RDG in race {result.race_id} with no awarded points")
        return float(result.redress_points)

    if result.code in DID_NOT_FINISH_CODES:
        return dnf_points

    if result.finish_position is None:
        raise ValueError(f"Race {result.race_id}: code {result.code} with no finish position")

    base = float(result.finish_position)

    if result.code in (ResultCode.ZFP, ResultCode.SCP):
        # RRS 44.3(c): penalty of N% of starters, commercial rounding, at least 1 point.
        # The result is never worse than DNF.
        penalty = max(1, round(result.starters * config.penalty_percent / 100))
        return min(base + penalty, dnf_points)

    return base


class TiebreakKey(NamedTuple):
    """What a placement sorts by, in order: lower is better in each."""

    net: float
    #: How many firsts, seconds, thirds … — negated, so more of a better place sorts first.
    places: tuple[int, ...]
    #: Points in the last race sailed (A8.2) — a discarded one included.
    last_points: float


def _tiebreak_key(score: TeamScore, results: list[RaceResult]) -> TiebreakKey:
    """On equal points: more first places win, then more seconds, and so on; finally the
    last race (RRS A8.2).

    Only **places sailed** count — a finish, not a redress, a penalty or a did-not-finish:
    those count towards the points, but they are no place. That is how the league's
    scoring (TracTrac) ranks, and it differs from comparing scores (RRS A8.1 read
    literally) only where such a result is involved — 2. Liga act 1 of 2026, where a
    redress 3.0 would otherwise have counted as a third place (decided 2026-10-27).
    Counted per place rather than as a sorted list, so a team that sailed fewer races does
    not win a tie by having fewer.

    A discard drops a race from the places (A8.1), but not from the last race: A8.2 uses
    those scores "even if some of them are excluded scores" (review 2.8).
    """
    counted = [r for r in results if r.race_id not in score.discarded_races and r.scored]
    counts: dict[int, int] = {}
    for r in counted:
        if r.code == ResultCode.FINISHED and r.finish_position is not None:
            counts[r.finish_position] = counts.get(r.finish_position, 0) + 1
    deepest = max([*counts, *(r.starters for r in results)], default=0)
    places = tuple(-counts.get(place, 0) for place in range(1, deepest + 1))
    last = max((r for r in results if r.scored), key=lambda r: r.sequence, default=None)
    last_points = score.points_by_race[last.race_id] if last else 0.0
    return TiebreakKey(score.net, places, last_points)


def score_event(
    results_by_team: dict[int, list[RaceResult]],
    config: ScoringConfig | None = None,
    penalties: dict[int, float] | None = None,
) -> list[TeamScore]:
    """Daily scoring: points per team, discards applied, sorted by placement.

    ``penalties`` are matchday penalties per team (Story WL-4): counted once, on top of the
    races, and outside the discards — a discard drops a race, never a penalty.
    """
    config = config or ScoringConfig()
    penalties = penalties or {}
    scores: list[TeamScore] = []

    for team_id, results in results_by_team.items():
        scored_results = [r for r in results if r.scored]
        points = {r.race_id: race_points(r, config) for r in scored_results}
        total = sum(points.values())

        discards = _discard_count(len(scored_results), config)
        discarded = _pick_discards(scored_results, points, discards)
        net = total - sum(points[rid] for rid in discarded)
        penalty = float(penalties.get(team_id) or 0.0)

        scores.append(
            TeamScore(
                team_id=team_id,
                total=total + penalty,
                net=net + penalty,
                points_by_race=points,
                discarded_races=discarded,
                penalty=penalty,
            )
        )

    keys = {s.team_id: _tiebreak_key(s, results_by_team[s.team_id]) for s in scores}
    scores.sort(key=lambda s: keys[s.team_id])
    for score, rank in zip(scores, shared_ranks([keys[s.team_id] for s in scores]), strict=True):
        score.rank = rank
    return scores


def shared_ranks(keys: list) -> list[int]:
    """Ranks for keys already sorted: equal keys share a rank, the next one skips —
    1, 2, 2, 4. A tie nothing breaks is a tie; which team is listed first is not a
    placement (review 2.5)."""
    ranks: list[int] = []
    for index, key in enumerate(keys):
        ranks.append(ranks[-1] if index and key == keys[index - 1] else index + 1)
    return ranks


def _discard_count(races_sailed: int, config: ScoringConfig) -> int:
    return sum(1 for threshold in config.discard_after if races_sailed >= threshold)


def _pick_discards(results: list[RaceResult], points: dict[int, float], count: int) -> set[int]:
    """Discards the worst results — non-discardable codes excluded."""
    if count <= 0:
        return set()
    candidates = [r for r in results if r.code not in NON_DISCARDABLE_CODES]
    candidates.sort(key=lambda r: points[r.race_id], reverse=True)
    return {r.race_id for r in candidates[:count]}
