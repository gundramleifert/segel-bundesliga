"""User Story WL-2: enter and correct results easily.

The race committee fills in ``code``/``finish_position`` (and, for a redress, the awarded
``redress_points``) after a race. These raw fields are authoritative; ``points`` and
``is_discarded`` are always recomputed from them — never set by hand — so a protest
decision is a one-row data change, not a data migration (``docs/concepts.md``).

Tests use the *live* matchday (``dsbl-1-2026-act-2``) for entering fresh results: it is
two-thirds sailed, so races beyond that point still have no result — exactly the
situation the race committee is in mid-event. Each test claims its own, still-untouched
race so the tests don't interfere with each other. The *finished* matchday
(``dsbl-1-2026-act-1``) stands in for the protest-decision scenario: it already has
stored points, and a correction there must recompute them.
"""

import asyncio

from sqlalchemy import select

from app.db import SessionLocal
from app.models import AuditLog, Boat, Event, Flight, Race, RaceEntry, RaceStatus, ResultCode
from app.models.auth import Role
from app.services import race_state
from tests.concurrency import Meeting
from tests.standings import points, table
from tests.stories.test_login_and_roles import login_as, make_user
from tests.stories.test_registration import auth_headers

LIVE_MATCHDAY = "dsbl-1-2026-act-2"
FINISHED_MATCHDAY = "dsbl-1-2026-act-1"


async def _race_officer(client, caplog, email: str) -> dict[str, str]:
    await make_user(email, Role.RACE_OFFICER)
    return auth_headers(await login_as(client, email, caplog))


async def _admin(client, caplog, email: str) -> dict[str, str]:
    await make_user(email, Role.ADMIN)
    return auth_headers(await login_as(client, email, caplog))


async def _team_manager(client, caplog, email: str) -> dict[str, str]:
    await make_user(email, Role.TEAM_MANAGER)
    return auth_headers(await login_as(client, email, caplog))


async def _unfinished_race(offset: int) -> tuple[int, int, list[int]]:
    """A race of the live matchday that hasn't been sailed yet: (event_id, race_id, boats).

    ``offset`` picks the n-th such race so different tests each get their own, still
    untouched race.
    """
    async with SessionLocal() as session:
        event_id = (
            await session.execute(select(Event.id).where(Event.slug == LIVE_MATCHDAY))
        ).scalar_one()
        race_ids = list(
            (
                await session.execute(
                    select(Race.id)
                    .join(Flight, Race.flight_id == Flight.id)
                    .where(
                        Flight.event_id == event_id,
                        Race.status == RaceStatus.SCHEDULED,
                    )
                    .order_by(Race.sequence)
                )
            ).scalars()
        )
        race_id = race_ids[offset]
        boats = list(
            (
                await session.execute(
                    select(Boat.number)
                    .join(RaceEntry, RaceEntry.boat_id == Boat.id)
                    .where(RaceEntry.race_id == race_id)
                    .order_by(Boat.number)
                )
            ).scalars()
        )
        return event_id, race_id, boats


def _finished_payload(boats: list[int]) -> dict:
    return {
        "results": [
            {"boat_number": boat, "code": "FINISHED", "finish_position": position}
            for position, boat in enumerate(boats, start=1)
        ]
    }


async def _entries(race_id: int) -> list[RaceEntry]:
    async with SessionLocal() as session:
        return list(
            (await session.execute(select(RaceEntry).where(RaceEntry.race_id == race_id))).scalars()
        )


class TestEnteringResults:
    """WL-2: race committee enters and corrects results."""

    async def test_race_officer_can_enter_results_and_points_are_recomputed(self, client, caplog):
        event_id, race_id, boats = await _unfinished_race(offset=0)
        headers = await _race_officer(client, caplog, "wl-ro1@example.com")

        response = await client.put(
            f"/api/admin/events/{event_id}/races/{race_id}/result",
            headers=headers,
            json=_finished_payload(boats),
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["applied"] is True
        assert body["version"] == 1
        # Every boat has now finished -> the race is complete.
        assert body["status"] == "finished"

        entries = await _entries(race_id)
        assert {entry.code for entry in entries} == {ResultCode.FINISHED}
        async with SessionLocal() as session:
            derived = await points(session, event_id)
        assert all((entry.team_id, race_id) in derived for entry in entries)
        winner = next(entry for entry in entries if entry.finish_position == 1)
        # Low-point scoring: first place scores 1 point.
        assert derived[(winner.team_id, race_id)] == 1.0

        # Undoing a tap with a null code: the boat had a place; now it has none.
        cleared = await client.put(
            f"/api/admin/events/{event_id}/races/{race_id}/result",
            headers=headers,
            json={"results": [{"boat_number": boats[2], "code": None}]},
        )
        assert cleared.status_code == 200, cleared.text

        after = await _entries_by_boat_number(race_id)
        assert after[boats[2]].code is None
        assert after[boats[2]].finish_position is None
        # Points go with it — a boat with no result scores nothing, rather than keeping
        # the points its old place earned.
        async with SessionLocal() as session:
            assert (after[boats[2]].team_id, race_id) not in await points(session, event_id)
        # And the boats that were not mentioned keep what they had.
        assert after[boats[0]].finish_position == 1

    async def test_team_manager_is_rejected(self, client, caplog):
        event_id, race_id, boats = await _unfinished_race(offset=2)
        headers = await _team_manager(client, caplog, "wl-cm1@example.com")

        response = await client.put(
            f"/api/admin/events/{event_id}/races/{race_id}/result",
            headers=headers,
            json=_finished_payload(boats),
        )
        assert response.status_code == 403

        # The rejected request left no mark.
        entries = await _entries(race_id)
        assert all(entry.code is None for entry in entries)

    async def test_anonymous_is_rejected(self, client):
        event_id, race_id, boats = await _unfinished_race(offset=3)

        response = await client.put(
            f"/api/admin/events/{event_id}/races/{race_id}/result",
            json=_finished_payload(boats),
        )
        assert response.status_code == 401

        entries = await _entries(race_id)
        assert all(entry.code is None for entry in entries)

    async def test_duplicate_finish_position_is_rejected(self, client, caplog):
        event_id, race_id, boats = await _unfinished_race(offset=4)
        headers = await _race_officer(client, caplog, "wl-ro2@example.com")

        payload = _finished_payload(boats)
        # Two boats both claim first place.
        payload["results"][1]["finish_position"] = 1

        response = await client.put(
            f"/api/admin/events/{event_id}/races/{race_id}/result",
            headers=headers,
            json=payload,
        )
        assert response.status_code == 422, response.text
        problem = response.json()
        assert problem["type"] == "/errors/race-result-duplicate-position"

        # Rejected as a whole: nothing was written.
        entries = await _entries(race_id)
        assert all(entry.code is None for entry in entries)

    async def test_a_protest_decision_corrects_an_already_scored_race(self, client, caplog):
        """A finished matchday's result is amended — points must move, not just the flag."""
        async with SessionLocal() as session:
            event_id = (
                await session.execute(select(Event.id).where(Event.slug == FINISHED_MATCHDAY))
            ).scalar_one()
            # finish_position == 2, deliberately not 1: another test in this suite
            # (test_scoring_storage) independently disqualifies a race's *winner* — picking
            # the runner-up here keeps the two tests from ever touching the same row.
            entry = (
                await session.execute(
                    select(RaceEntry)
                    .join(Race, RaceEntry.race_id == Race.id)
                    .join(Flight, Race.flight_id == Flight.id)
                    .where(
                        Flight.event_id == event_id,
                        RaceEntry.code == ResultCode.FINISHED,
                        RaceEntry.finish_position == 2,
                    )
                    .limit(1)
                )
            ).scalar_one()
            race_id = entry.race_id
            boat_number = (
                await session.execute(select(Boat.number).where(Boat.id == entry.boat_id))
            ).scalar_one()
            original_points = (await points(session, event_id))[(entry.team_id, race_id)]

        headers = await _race_officer(client, caplog, "wl-ro4@example.com")

        # The jury grants redress: this boat now scores 2.5 points instead of its finish.
        response = await client.put(
            f"/api/admin/events/{event_id}/races/{race_id}/result",
            headers=headers,
            json={"results": [{"boat_number": boat_number, "code": "RDG", "redress_points": 2.5}]},
        )
        assert response.status_code == 200, response.text

        async with SessionLocal() as session:
            corrected = await session.get(RaceEntry, entry.id)
            assert corrected.code == ResultCode.RDG
            assert corrected.finish_position is None
            now = (await points(session, event_id))[(corrected.team_id, race_id)]
            assert now == 2.5
            assert now != original_points

    async def test_a_stale_submission_still_wins_but_the_discarded_state_is_logged(
        self, client, caplog
    ):
        """Two race officers edit the same race; the later submission applies (this is a
        rocking boat, not a place for a hard conflict error) but per WL-2 ("the overridden
        status is not lost but logged") the state it replaces is written to AuditLog."""
        event_id, race_id, boats = await _unfinished_race(4)
        headers = await _race_officer(client, caplog, "wl-ro5@example.com")

        first = await client.put(
            f"/api/admin/events/{event_id}/races/{race_id}/result",
            headers=headers,
            json=_finished_payload(boats),
        )
        assert first.status_code == 200, first.text
        stale_version = first.json()["version"] - 1  # what the second officer last saw

        second = await client.put(
            f"/api/admin/events/{event_id}/races/{race_id}/result",
            headers=headers,
            json={**_finished_payload(list(reversed(boats))), "version": stale_version},
        )
        assert second.status_code == 200, second.text
        assert second.json()["overwrote_existing"] is True

        async with SessionLocal() as session:
            logged = (
                await session.execute(
                    select(AuditLog).where(
                        AuditLog.entity_type == "race",
                        AuditLog.entity_id == race_id,
                        AuditLog.action == "result_overwrite",
                    )
                )
            ).scalar_one()
            assert logged.payload["submitted_on_version"] == stale_version
            assert logged.payload["actual_version"] == stale_version + 1
            discarded = logged.payload["discarded_entries"]
            # The first submission's finish order — exactly what the second one replaced.
            assert discarded[str(boats[0])]["finish_position"] == 1

    async def test_two_submissions_at_once_are_written_one_after_the_other(
        self, client, caplog, monkeypatch
    ):
        """WL-2: two officers submit on the same version at the same moment — both apply,
        one after the other: the second sees the first and logs what it replaced, and the
        race's version counts both."""
        event_id, race_id, boats = await _unfinished_race(offset=12)
        headers = await _race_officer(client, caplog, "wl-ro-at-once@example.com")
        async with SessionLocal() as session:
            seen = (await session.get(Race, race_id)).version
        # Each submission waits, with the race in hand, until the other has it too — for at
        # most a second: holding the race, the first is done before the second reads it.
        checked, both = race_state.refuse_if_another_is_running, Meeting(2)

        async def dawdling(*args, **kwargs):
            await both.arrive()
            return await checked(*args, **kwargs)

        monkeypatch.setattr(race_state, "refuse_if_another_is_running", dawdling)

        answers = await asyncio.gather(
            *(
                client.put(
                    f"/api/admin/events/{event_id}/races/{race_id}/result",
                    headers=headers,
                    json={**_finished_payload(order), "version": seen},
                )
                for order in (boats, list(reversed(boats)))
            )
        )

        assert [a.status_code for a in answers] == [200, 200], [a.text for a in answers]
        assert sorted(a.json()["overwrote_existing"] for a in answers) == [False, True]
        async with SessionLocal() as session:
            assert (await session.get(Race, race_id)).version == seen + 2


class TestABoatWithNoResultYet:
    """WL-2: "not entered yet" is a state the screen may submit, not an error.

    A race starts with six boats and no results, and is filled in one boat at a time. The
    entry screen writes through on every change, so it has to be able to say "this boat has
    nothing recorded" — otherwise a boat whose position has not been typed yet has to be
    submitted as ``FINISHED`` with no position, which the endpoint rightly refuses. That
    refusal was appearing under the race on the way to every hand-entered result.
    """

    async def test_a_null_code_is_accepted_and_records_nothing(self, client, caplog):
        event_id, race_id, boats = await _unfinished_race(offset=6)
        headers = await _race_officer(client, caplog, "wl-null1@example.com")

        # One boat home, the rest still racing — the normal state a second into a race.
        response = await client.put(
            f"/api/admin/events/{event_id}/races/{race_id}/result",
            headers=headers,
            json={
                "results": [
                    {"boat_number": boats[0], "code": "FINISHED", "finish_position": 1},
                    *(
                        {"boat_number": boat, "code": None, "finish_position": None}
                        for boat in boats[1:]
                    ),
                ]
            },
        )
        assert response.status_code == 200, response.text
        # Not finished: five boats have no result, so the race is still running.
        assert response.json()["status"] != "finished"

        entries = {entry.boat_id: entry for entry in await _entries(race_id)}
        by_number = await _entries_by_boat_number(race_id)
        assert by_number[boats[0]].code == ResultCode.FINISHED
        assert by_number[boats[0]].finish_position == 1
        for boat in boats[1:]:
            assert by_number[boat].code is None
            assert by_number[boat].finish_position is None
        assert entries  # the entries themselves are never deleted, only emptied

    async def test_a_code_that_needs_a_position_is_still_refused_without_one(self, client, caplog):
        """The refusal this makes room for must not disappear with it.

        `code: null` means "nothing recorded". `code: "FINISHED"` with no position means
        "finished, somewhere" — which is not a result, and never was.
        """
        event_id, race_id, boats = await _unfinished_race(offset=8)
        headers = await _race_officer(client, caplog, "wl-null3@example.com")

        response = await client.put(
            f"/api/admin/events/{event_id}/races/{race_id}/result",
            headers=headers,
            json={
                "results": [{"boat_number": boats[0], "code": "FINISHED", "finish_position": None}]
            },
        )
        assert response.status_code == 422, response.text
        assert response.json()["type"] == "/errors/race-result-position-required"


async def _entries_by_boat_number(race_id: int) -> dict[int, RaceEntry]:
    """The race's entries keyed by boat number rather than by the boat's row id."""
    async with SessionLocal() as session:
        rows = (
            await session.execute(
                select(Boat.number, RaceEntry)
                .join(RaceEntry, RaceEntry.boat_id == Boat.id)
                .where(RaceEntry.race_id == race_id)
            )
        ).all()
        return {number: entry for number, entry in rows}


class TestMatchdayPenalty:
    """Story WL-4: penalty points for a team on a matchday, counted once."""

    async def _team(self, slug: str) -> tuple[int, int, float]:
        """(event id, a team entered there, that team's current net points)."""
        async with SessionLocal() as session:
            event_id = (
                await session.execute(select(Event.id).where(Event.slug == slug))
            ).scalar_one()
            first = (await table(session, event_id))[0]
            return event_id, first.team_id, first.net

    async def test_a_penalty_is_added_once_and_shown_in_the_table(self, client, caplog):
        """Story WL-4: the team's net grows by exactly the penalty, the row says why, and
        removing it restores the table — on a closed event too."""
        officer = await _race_officer(client, caplog, "wl4-officer@example.com")
        event_id, team_id, net = await self._team(FINISHED_MATCHDAY)
        url = f"/api/admin/events/{event_id}/teams/{team_id}/penalty"

        response = await client.put(
            url, headers=officer, json={"points": 3, "note": "Late crew list"}
        )
        assert response.status_code == 200, response.text
        try:
            row = next(
                r
                for r in (await client.get(f"/api/events/{event_id}")).json()["standings"]
                if r["team"]["id"] == team_id
            )
            assert row["net"] == net + 3
            assert (row["penalty_points"], row["penalty_note"]) == (3.0, "Late crew list")
            # The races themselves are untouched: the penalty is no race's points.
            assert (
                sum(
                    p
                    for seq, p in row["points_by_race"].items()
                    if int(seq) not in row["discarded_races"]
                )
                == net
            )

            async with SessionLocal() as session:
                assert (
                    await session.execute(
                        select(AuditLog).where(
                            AuditLog.entity_type == "team",
                            AuditLog.entity_id == team_id,
                            AuditLog.action == "penalty",
                        )
                    )
                ).scalars().first() is not None
        finally:
            removed = await client.put(url, headers=officer, json={"points": None})
            assert removed.status_code == 200, removed.text

        row = next(
            r
            for r in (await client.get(f"/api/events/{event_id}")).json()["standings"]
            if r["team"]["id"] == team_id
        )
        assert (row["net"], row["penalty_points"], row["penalty_note"]) == (net, 0.0, None)

    async def test_only_the_race_committee_sets_it(self, client, caplog):
        """Story WL-4: a team manager may not penalise anyone."""
        manager = await _team_manager(client, caplog, "wl4-manager@example.com")
        event_id, team_id, _ = await self._team(FINISHED_MATCHDAY)
        response = await client.put(
            f"/api/admin/events/{event_id}/teams/{team_id}/penalty",
            headers=manager,
            json={"points": 3},
        )
        assert response.status_code == 403

    async def test_a_team_of_another_event_is_refused(self, client, caplog):
        """Story WL-4: the penalty belongs to the team's entry in *this* event."""
        officer = await _race_officer(client, caplog, "wl4-officer2@example.com")
        event_id, _, _ = await self._team(FINISHED_MATCHDAY)
        _, other_team, _ = await self._team(LIVE_MATCHDAY)
        response = await client.put(
            f"/api/admin/events/{event_id}/teams/{other_team}/penalty",
            headers=officer,
            json={"points": 3},
        )
        assert response.status_code == 404
