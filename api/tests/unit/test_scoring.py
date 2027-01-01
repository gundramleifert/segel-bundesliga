import pytest

from app.models.racing import ResultCode
from app.scoring import RaceResult, ScoringConfig, race_points, score_event

STARTERS = 6


def finished(race_id: int, position: int, sequence: int | None = None) -> RaceResult:
    return RaceResult(
        race_id=race_id,
        sequence=sequence if sequence is not None else race_id,
        starters=STARTERS,
        code=ResultCode.FINISHED,
        finish_position=position,
    )


def test_finish_position_is_the_score():
    assert race_points(finished(1, 3), ScoringConfig()) == 3.0


@pytest.mark.parametrize(
    "code",
    [
        ResultCode.DNS,
        ResultCode.DNF,
        ResultCode.OCS,
        ResultCode.DSQ,
        # Story WL-3: a U-flag or black-flag start penalty scores like OCS (RRS A5.2).
        ResultCode.UFD,
        ResultCode.BFD,
    ],
)
def test_non_finishers_score_starters_plus_one(code):
    result = RaceResult(race_id=1, sequence=1, starters=STARTERS, code=code)
    assert race_points(result, ScoringConfig()) == STARTERS + 1


def test_redress_uses_the_juries_points():
    result = RaceResult(
        race_id=1, sequence=1, starters=STARTERS, code=ResultCode.RDG, redress_points=2.5
    )
    assert race_points(result, ScoringConfig()) == 2.5


def test_percentage_penalty_adds_20_percent_of_starters():
    # 20% of 6 starters = 1.2 -> rounded 1 point penalty on place 2.
    result = RaceResult(
        race_id=1,
        sequence=1,
        starters=STARTERS,
        code=ResultCode.ZFP,
        finish_position=2,
    )
    assert race_points(result, ScoringConfig()) == 3.0


def test_percentage_penalty_never_worse_than_dnf():
    result = RaceResult(
        race_id=1,
        sequence=1,
        starters=STARTERS,
        code=ResultCode.ZFP,
        finish_position=6,
    )
    assert race_points(result, ScoringConfig()) == STARTERS + 1


def test_event_ranking_orders_by_net_points():
    scores = score_event(
        {
            10: [finished(1, 1), finished(2, 2)],  # 3 Punkte
            11: [finished(1, 2), finished(2, 1)],  # 3 Punkte
            12: [finished(1, 3), finished(2, 3)],  # 6 Punkte
        }
    )
    assert [s.team_id for s in scores][-1] == 12
    assert scores[-1].net == 6.0


def test_tie_is_broken_by_the_better_series_then_the_last_race():
    ""  # Both teams have 3 points and each a first place — the last race decides.""
    scores = score_event(
        {
            10: [finished(1, 1, sequence=1), finished(2, 2, sequence=2)],
            11: [finished(1, 2, sequence=1), finished(2, 1, sequence=2)],
        }
    )
    assert scores[0].team_id == 11
    assert scores[0].net == scores[1].net == 3.0


def test_the_last_race_decides_a_tie_even_when_it_is_discarded():
    """Review 2.8, RRS A8.2: the last race's score breaks the tie "even if some of them are
    excluded scores" — a discard drops a race from the points and the places, never from
    the last-race tie-break. Both net 3 with a first and a second; the last race, discarded
    by both, was a 4 for team 10 and a 5 for team 11."""
    config = ScoringConfig(discard_after=(3,))
    scores = score_event(
        {
            10: [finished(1, 1), finished(2, 2), finished(3, 4)],
            11: [finished(1, 2), finished(2, 1), finished(3, 5)],
        },
        config,
    )
    assert scores[0].net == scores[1].net == 3.0
    assert scores[0].discarded_races == scores[1].discarded_races == {3}
    assert [s.team_id for s in scores] == [10, 11]
    assert [s.rank for s in scores] == [1, 2]


def redress(race_id: int, points: float) -> RaceResult:
    return RaceResult(
        race_id=race_id,
        sequence=race_id,
        starters=STARTERS,
        code=ResultCode.RDG,
        redress_points=points,
    )


def test_a_tie_counts_places_sailed_and_a_redress_is_none():
    """On equal points, more first places win, then more seconds, … — places sailed only:
    a redress counts towards the points but is no place. The 2. Liga's act 1 of 2026 as
    TracTrac ranked it: RSN 3, 6, 6, 1, 4, 1, 1, 2 against Konstanz 1, 7*, 4, 2, 1, 5, 1,
    3* — both 24, three firsts and one second each, and only RSN has a third place."""
    rsn = [finished(r, p) for r, p in enumerate([3, 6, 6, 1, 4, 1, 1, 2], start=1)]
    konstanz = [
        finished(1, 1),
        redress(2, 7.0),
        finished(3, 4),
        finished(4, 2),
        finished(5, 1),
        finished(6, 5),
        finished(7, 1),
        redress(8, 3.0),
    ]
    scores = score_event({10: rsn, 11: konstanz})
    assert scores[0].net == scores[1].net == 24.0
    assert [s.team_id for s in scores] == [10, 11]


def test_a_tie_with_fewer_races_is_not_won_by_having_fewer():
    """More seconds beat fewer, also when one team sailed fewer races: a missing race is
    not a better place."""
    two_firsts = [finished(1, 1), finished(2, 1), redress(3, 2.0)]
    two_firsts_and_a_second = [finished(1, 1), finished(2, 1), finished(3, 2)]
    scores = score_event({10: two_firsts, 11: two_firsts_and_a_second})
    assert scores[0].net == scores[1].net == 4.0
    assert scores[0].team_id == 11


def test_discards_remove_the_worst_result_once_configured():
    config = ScoringConfig(discard_after=(4,))
    results = [finished(i, 1) for i in range(1, 4)] + [finished(4, 6)]
    scores = score_event({10: results}, config)
    assert scores[0].total == 9.0
    assert scores[0].net == 3.0
    assert scores[0].discarded_races == {4}


def test_dne_survives_a_discard():
    """A non-discardable disqualification remains.

    The next-worst result is dropped in its place.
    """
    config = ScoringConfig(discard_after=(2,))
    dne = RaceResult(race_id=1, sequence=1, starters=STARTERS, code=ResultCode.DNE)
    scores = score_event({10: [dne, finished(2, 5), finished(3, 1)]}, config)
    assert scores[0].discarded_races == {2}


def test_races_without_a_result_are_ignored():
    pending = RaceResult(race_id=2, sequence=2, starters=STARTERS)
    scores = score_event({10: [finished(1, 4), pending]})
    assert scores[0].net == 4.0
    assert 2 not in scores[0].points_by_race


def test_a_matchday_penalty_counts_once_and_is_never_discarded():
    """Story WL-4: carried points sit on top of the races, outside the discards."""
    config = ScoringConfig(discard_after=(4,))
    results = [finished(i, 1) for i in range(1, 4)] + [finished(4, 6)]
    scores = score_event(
        {10: results, 20: [finished(i, 2) for i in range(1, 5)]}, config, {10: 3.0}
    )
    penalised = next(s for s in scores if s.team_id == 10)
    # Races 9, the worst (6) discarded: net 3 — plus the penalty, once, on both.
    assert (penalised.total, penalised.net, penalised.penalty) == (12.0, 6.0, 3.0)
    assert penalised.discarded_races == {4}
    # Without the penalty team 10 would lead (3 against 6); with it they tie on 6 and the
    # better series decides — the penalty counts in the ranking, not only in the total.
    assert [s.team_id for s in scores] == [10, 20]
    assert next(s for s in scores if s.team_id == 20).penalty == 0.0


def test_a_penalty_alone_is_a_score():
    """Story WL-4: a team penalised before its first race already has a row."""
    scores = score_event({10: []}, None, {10: 2.0})
    assert (scores[0].total, scores[0].net) == (2.0, 2.0)


def test_the_client_learns_the_did_not_finish_codes_from_the_api():
    """Review 2.9: the codes scored as starters + 1 are a closed set the OpenAPI document
    names (`DidNotFinishCode`), so the generated client carries them and
    `web/src/lib/results.ts` copies nothing by hand."""
    from app.main import app
    from app.scoring.low_point import DID_NOT_FINISH_CODES

    schema = app.openapi()["components"]["schemas"]["DidNotFinishCode"]
    assert schema["type"] == "string"
    assert set(schema["enum"]) == {str(code) for code in DID_NOT_FINISH_CODES}
