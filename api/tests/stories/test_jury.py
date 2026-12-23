"""Stories JU-1 to JU-6: the jury organizer keeps the league's pool of judges, asks them
for events, and whom they approve is the event's jury — written to in one step.

Each test signs in fresh addresses (docs/gotchas: counts against seed rows); the events
are the seed's 1. Liga 2027 drafts, still planned, and a 2026 act that is over. Without
SBL_SMTP_HOST a mail goes to the log; the tests read who got one there.
"""

from __future__ import annotations

import logging
from uuid import uuid4

import pytest

from app.models.auth import Grant, Relation
from tests.accounts import account
from tests.stories.test_join_with_consent import _todo
from tests.stories.test_login_and_roles import _headers, _problem_code

KIEL = "dsbl-1-2027-kiel-strande"
HAMBURG = "dsbl-1-2027-hamburg-alster"
OVER = "dsbl-1-2026-act-2"


def _address(what: str) -> str:
    return f"ju-{what}-{uuid4().hex[:8]}@example.org"


async def _organizer(client, caplog) -> dict[str, str]:
    email = _address("orga")
    await account(email, Grant(relation=Relation.JURY_ORGANIZER))
    return await _headers(client, caplog, email)


async def _judge(client, caplog, organizer, name: str = "Judge") -> tuple[int, str, dict[str, str]]:
    """A fresh account the organizer puts in the pool: its id, address and headers."""
    email = _address("judge")
    user_id = await account(email, display_name=f"{name} {uuid4().hex[:6]}")
    response = await client.post("/api/jury/judges", headers=organizer, json={"user_id": user_id})
    assert response.status_code == 201, response.text
    return user_id, email, await _headers(client, caplog, email)


async def _pool(client, organizer, **params) -> dict[int, dict]:
    response = await client.get(
        "/api/jury/judges", headers=organizer, params={"limit": 100, **params}
    )
    assert response.status_code == 200, response.text
    return {j["user_id"]: j for j in response.json()["items"]}


async def _mine(client, headers) -> dict:
    response = await client.get("/api/me/jury", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def _mailed(caplog) -> list[str]:
    """The addresses the jury's mails went to (the log's record of each)."""
    return [r.args[1] for r in caplog.records if r.name == "app.mail" and "jury" in str(r.args[0])]


class TestThePool:
    async def test_the_jury_organizer_says_who_is_a_judge(self, client, caplog):
        """JU-1: the organizer finds an account, puts it in the pool and takes it out —
        a `judge` tuple on the site, which grants nothing on any event."""
        organizer = await _organizer(client, caplog)
        email = _address("cand")
        user_id = await account(email, display_name=f"Kandidat {uuid4().hex[:6]}")

        found = await client.get("/api/jury/candidates", headers=organizer, params={"q": email})
        assert [c["user_id"] for c in found.json()["items"]] == [user_id]

        assert (
            await client.post("/api/jury/judges", headers=organizer, json={"user_id": user_id})
        ).status_code == 201
        assert user_id in await _pool(client, organizer, q=email)
        again = await client.post("/api/jury/judges", headers=organizer, json={"user_id": user_id})
        assert again.status_code == 409
        # In the pool, no longer a candidate.
        found = await client.get("/api/jury/candidates", headers=organizer, params={"q": email})
        assert found.json()["items"] == []

        judge = await _headers(client, caplog, email)
        assert (await _mine(client, judge))["judge"] is True
        # A judge has no league office.
        contexts = (await client.get("/api/me/contexts", headers=judge)).json()
        assert contexts["office"] is None
        # *Me › Jury* is theirs: `judge` is a relation of the *Me* card.
        assert contexts["me"]["relations"] == ["judge"]

        assert (
            await client.delete(f"/api/jury/judges/{user_id}", headers=organizer)
        ).status_code == 204
        assert user_id not in await _pool(client, organizer, q=email)
        assert (await _mine(client, judge))["judge"] is False

    async def test_the_organizer_has_the_jury_section_of_the_office(self, client, caplog):
        """JU-1: `jury_organizer` opens the league office, its relation named there."""
        organizer = await _organizer(client, caplog)
        office = (await client.get("/api/me/contexts", headers=organizer)).json()["office"]
        assert office["relations"] == ["jury_organizer"]

    async def test_nobody_else_keeps_the_pool(self, client, caplog, ids):
        """JU-1: an event's jury, or a judge, is no jury organizer."""
        email = _address("eventjury")
        await account(email, Grant(relation=Relation.JURY, event_id=ids.event(KIEL)))
        jury = await _headers(client, caplog, email)
        organizer = await _organizer(client, caplog)
        _, _, judge = await _judge(client, caplog, organizer)
        for headers in (jury, judge):
            assert (await client.get("/api/jury/judges", headers=headers)).status_code == 403
            response = await client.post(
                "/api/jury/invitations",
                headers=headers,
                json={"event_ids": [ids.event(KIEL)], "user_ids": []},
            )
            assert response.status_code == 403

    async def test_leaving_the_pool_withdraws_open_requests_but_not_a_jury(
        self, client, caplog, ids
    ):
        """JU-1: an open request goes with the judge; an approved event stays theirs."""
        organizer = await _organizer(client, caplog)
        user_id, _, judge = await _judge(client, caplog, organizer)
        kiel, hamburg = ids.event(KIEL), ids.event(HAMBURG)
        await client.post(
            "/api/jury/invitations",
            headers=organizer,
            json={"event_ids": [kiel, hamburg], "user_ids": [user_id]},
        )
        assert (
            await client.put(f"/api/jury/events/{kiel}/judges/{user_id}", headers=organizer)
        ).status_code == 200

        assert (
            await client.delete(f"/api/jury/judges/{user_id}", headers=organizer)
        ).status_code == 204
        requests = {r["event"]["id"]: r["state"] for r in (await _mine(client, judge))["requests"]}
        assert requests == {kiel: "approved"}


class TestLicences:
    async def test_a_judge_says_which_licences_they_hold(self, client, caplog):
        """JU-2: the judge's own word — saved by them, shown and filtered by in the pool."""
        organizer = await _organizer(client, caplog)
        user_id, email, judge = await _judge(client, caplog, organizer)
        assert (await _mine(client, judge))["licences"] == []

        response = await client.put(
            "/api/me/jury/licences", headers=judge, json={"licences": ["umpire", "national_judge"]}
        )
        assert response.status_code == 200, response.text
        assert sorted((await _mine(client, judge))["licences"]) == ["national_judge", "umpire"]

        pool = await _pool(client, organizer, q=email)
        assert sorted(pool[user_id]["licences"]) == ["national_judge", "umpire"]
        assert user_id in await _pool(client, organizer, q=email, licence="umpire")
        assert user_id not in await _pool(client, organizer, q=email, licence="regional_judge")

        # Taking one back is the judge's too.
        await client.put("/api/me/jury/licences", headers=judge, json={"licences": ["umpire"]})
        assert (await _mine(client, judge))["licences"] == ["umpire"]

    async def test_only_a_judge_states_licences(self, client, caplog):
        """JU-2: anyone else is refused."""
        email = _address("nojudge")
        await account(email)
        headers = await _headers(client, caplog, email)
        response = await client.put(
            "/api/me/jury/licences", headers=headers, json={"licences": ["umpire"]}
        )
        assert response.status_code == 403
        assert _problem_code(response) == "not-a-judge"


class TestAsking:
    async def test_many_events_and_judges_in_one_step_one_mail_each(self, client, caplog, ids):
        """JU-3: events × judges, a pair asked before left as it was, one mail per judge
        naming the events newly asked."""
        organizer = await _organizer(client, caplog)
        a, a_email, judge_a = await _judge(client, caplog, organizer)
        b, b_email, _ = await _judge(client, caplog, organizer)
        kiel, hamburg = ids.event(KIEL), ids.event(HAMBURG)

        await client.post(
            "/api/jury/invitations", headers=organizer, json={"event_ids": [kiel], "user_ids": [a]}
        )
        caplog.clear()
        with caplog.at_level(logging.WARNING, logger="app.mail"):
            response = await client.post(
                "/api/jury/invitations",
                headers=organizer,
                json={
                    "event_ids": [kiel, hamburg],
                    "user_ids": [a, b],
                    "note": "Bitte bis Freitag.",
                },
            )
        assert response.status_code == 200, response.text
        assert response.json() == {"created": 3, "existing": 1, "mailed": 2}
        assert sorted(_mailed(caplog)) == sorted([a_email, b_email])

        requests = {
            r["event"]["id"]: r["state"] for r in (await _mine(client, judge_a))["requests"]
        }
        assert requests == {kiel: "invited", hamburg: "invited"}

    async def test_an_event_over_or_someone_outside_the_pool_is_refused(self, client, caplog, ids):
        """JU-3: an event already over, and an account not in the pool."""
        organizer = await _organizer(client, caplog)
        judge, _, _ = await _judge(client, caplog, organizer)
        over = await client.post(
            "/api/jury/invitations",
            headers=organizer,
            json={"event_ids": [ids.event(OVER)], "user_ids": [judge]},
        )
        assert over.status_code == 409
        assert _problem_code(over) == "jury-event-closed"

        stranger = await account(_address("stranger"))
        response = await client.post(
            "/api/jury/invitations",
            headers=organizer,
            json={"event_ids": [ids.event(KIEL)], "user_ids": [stranger]},
        )
        assert response.status_code == 422
        assert _problem_code(response) == "not-a-judge"

    async def test_the_pool_filters_by_each_event_including_or_excluding(self, client, caplog, ids):
        """JU-3: each picked event's state per judge, and a filter on it — `<id>:<state>`,
        `!` excluding."""
        organizer = await _organizer(client, caplog)
        tag = uuid4().hex[:6]
        asked, _, asked_headers = await _judge(client, caplog, organizer, name=f"Asked {tag}")
        approved, _, _ = await _judge(client, caplog, organizer, name=f"Approved {tag}")
        never, _, _ = await _judge(client, caplog, organizer, name=f"Never {tag}")
        kiel, hamburg = ids.event(KIEL), ids.event(HAMBURG)
        await client.post(
            "/api/jury/invitations",
            headers=organizer,
            json={"event_ids": [kiel], "user_ids": [asked, approved]},
        )
        await client.put(
            f"/api/me/jury/requests/{kiel}", headers=asked_headers, json={"available": True}
        )
        await client.put(f"/api/jury/events/{hamburg}/judges/{approved}", headers=organizer)

        async def found(*event: str) -> set[int]:
            pool = await _pool(
                client, organizer, q=tag, events=f"{kiel},{hamburg}", event=",".join(event)
            )
            return set(pool)

        everyone = await _pool(client, organizer, q=tag, events=f"{kiel},{hamburg}")
        assert set(everyone) == {asked, approved, never}
        assert everyone[asked]["states"] == {str(kiel): "available"}
        assert everyone[approved]["states"] == {str(kiel): "invited", str(hamburg): "approved"}
        assert everyone[never]["states"] == {}

        assert await found(f"{kiel}:available") == {asked}
        assert await found(f"{kiel}:asked") == {asked, approved}
        assert await found(f"{kiel}:!asked") == {never}
        assert await found(f"{hamburg}:!approved") == {asked, never}
        # Several events combine: asked for Kiel, not approved for Hamburg.
        assert await found(f"{kiel}:asked", f"{hamburg}:!approved") == {asked}

        bad = await client.get(
            "/api/jury/judges", headers=organizer, params={"event": f"{kiel}:maybe"}
        )
        assert bad.status_code == 422

    async def test_the_events_offered_are_those_not_over(self, client, caplog, ids):
        """JU-3: drafts included, an event over not."""
        organizer = await _organizer(client, caplog)
        listed = {
            e["id"]
            for e in (
                await client.get("/api/jury/events", headers=organizer, params={"limit": 100})
            ).json()["items"]
        }
        assert ids.event(KIEL) in listed
        assert ids.event(OVER) not in listed

    async def test_each_event_offered_carries_its_staffing(self, client, caplog, ids):
        """JU-3: every event offered says how many judges stand in each state there —
        the jury office's overview reads it (#91)."""
        organizer = await _organizer(client, caplog)
        kiel = ids.event(KIEL)

        async def staffing() -> dict[str, int]:
            response = await client.get(
                "/api/jury/events", headers=organizer, params={"limit": 100}
            )
            assert response.status_code == 200, response.text
            return next(e for e in response.json()["items"] if e["id"] == kiel)["staffing"]

        before = await staffing()
        assert set(before) == {"invited", "available", "declined", "approved"}
        a, _, judge_a = await _judge(client, caplog, organizer)
        b, _, judge_b = await _judge(client, caplog, organizer)
        c, _, _ = await _judge(client, caplog, organizer)
        d, _, _ = await _judge(client, caplog, organizer)
        await client.post(
            "/api/jury/invitations",
            headers=organizer,
            json={"event_ids": [kiel], "user_ids": [a, b, c]},
        )
        await client.put(f"/api/me/jury/requests/{kiel}", headers=judge_a, json={"available": True})
        await client.put(
            f"/api/me/jury/requests/{kiel}", headers=judge_b, json={"available": False}
        )
        # Put on the jury without being asked: approved, too.
        assert (
            await client.put(f"/api/jury/events/{kiel}/judges/{d}", headers=organizer)
        ).status_code == 200

        after = await staffing()
        assert {k: after[k] - before[k] for k in after} == {
            "invited": 1,
            "available": 1,
            "declined": 1,
            "approved": 1,
        }

    async def test_the_organizer_writes_to_judges(self, client, caplog):
        """JU-3: a message to the judges ticked, one mail each — only to the pool."""
        organizer = await _organizer(client, caplog)
        a, a_email, _ = await _judge(client, caplog, organizer)
        caplog.clear()
        with caplog.at_level(logging.WARNING, logger="app.mail"):
            response = await client.post(
                "/api/jury/messages",
                headers=organizer,
                json={"user_ids": [a], "subject": "Schulung", "text": "Am 3. März in Kiel."},
            )
        assert response.status_code == 200, response.text
        assert response.json() == {"mailed": 1}
        assert _mailed(caplog) == [a_email]

        stranger = await account(_address("stranger"))
        response = await client.post(
            "/api/jury/messages",
            headers=organizer,
            json={"user_ids": [stranger], "subject": "x", "text": "y"},
        )
        assert _problem_code(response) == "not-a-judge"


class TestWithdrawing:
    async def test_a_request_not_approved_is_withdrawn_without_a_mail(self, client, caplog, ids):
        """JU-3: the organizer withdraws a request that is not approved — asked, available
        or declined: the row goes, the judge's Me › Jury no longer lists it, its to-do
        goes with it, and nobody is mailed."""
        organizer = await _organizer(client, caplog)
        kiel = ids.event(KIEL)
        asked, _, asked_headers = await _judge(client, caplog, organizer, "Asked")
        answered, _, answered_headers = await _judge(client, caplog, organizer, "Declined")
        await client.post(
            "/api/jury/invitations",
            headers=organizer,
            json={"event_ids": [kiel], "user_ids": [asked, answered]},
        )
        await client.put(
            f"/api/me/jury/requests/{kiel}", headers=answered_headers, json={"available": False}
        )
        assert await _todo(client, asked_headers, "me", "jury_invited") == 1

        caplog.clear()
        with caplog.at_level(logging.WARNING, logger="app.mail"):
            for user_id in (asked, answered):
                response = await client.delete(
                    f"/api/jury/events/{kiel}/requests/{user_id}", headers=organizer
                )
                assert response.status_code == 204, response.text
        assert _mailed(caplog) == []
        for headers in (asked_headers, answered_headers):
            assert (await _mine(client, headers))["requests"] == []
        assert await _todo(client, asked_headers, "me", "jury_invited") == 0
        # Not asked any more: the pool's "not asked" finds them again.
        pool = await _pool(client, organizer, events=str(kiel), event=f"{kiel}:!asked")
        assert {asked, answered} <= set(pool)

    async def test_an_approved_judge_is_taken_off_instead(self, client, caplog, ids):
        """JU-3, JU-5: an approved judge is not withdrawn but taken off; a request that does
        not exist answers 404; nobody but the jury office withdraws."""
        organizer = await _organizer(client, caplog)
        kiel = ids.event(KIEL)
        user_id, _, judge = await _judge(client, caplog, organizer)
        await client.put(f"/api/jury/events/{kiel}/judges/{user_id}", headers=organizer)
        response = await client.delete(
            f"/api/jury/events/{kiel}/requests/{user_id}", headers=organizer
        )
        assert response.status_code == 409
        assert _problem_code(response) == "jury-request-approved"

        missing = await client.delete(
            f"/api/jury/events/{ids.event(HAMBURG)}/requests/{user_id}", headers=organizer
        )
        assert missing.status_code == 404
        assert _problem_code(missing) == "jury-request-not-found"

        refused = await client.delete(f"/api/jury/events/{kiel}/requests/{user_id}", headers=judge)
        assert refused.status_code == 403


class TestAnswering:
    async def test_a_judge_answers_and_may_change_until_approved(self, client, caplog, ids):
        """JU-4: available is the application, declined says no; an unanswered request is
        a to-do on Me; after approval the answer is the organizer's to change."""
        organizer = await _organizer(client, caplog)
        user_id, _, judge = await _judge(client, caplog, organizer)
        kiel = ids.event(KIEL)
        await client.post(
            "/api/jury/invitations",
            headers=organizer,
            json={"event_ids": [kiel], "user_ids": [user_id]},
        )
        assert await _todo(client, judge, "me", "jury_invited") == 1

        response = await client.put(
            f"/api/me/jury/requests/{kiel}", headers=judge, json={"available": False}
        )
        assert response.status_code == 200, response.text
        assert response.json()["state"] == "declined"
        assert await _todo(client, judge, "me", "jury_invited") == 0
        response = await client.put(
            f"/api/me/jury/requests/{kiel}", headers=judge, json={"available": True}
        )
        assert response.json()["state"] == "available"

        await client.put(f"/api/jury/events/{kiel}/judges/{user_id}", headers=organizer)
        late = await client.put(
            f"/api/me/jury/requests/{kiel}", headers=judge, json={"available": False}
        )
        assert late.status_code == 409
        assert _problem_code(late) == "jury-already-approved"

    async def test_only_a_request_that_exists(self, client, caplog, ids):
        """JU-4: an event nobody asked me for answers 404."""
        organizer = await _organizer(client, caplog)
        _, _, judge = await _judge(client, caplog, organizer)
        response = await client.put(
            f"/api/me/jury/requests/{ids.event(HAMBURG)}", headers=judge, json={"available": True}
        )
        assert response.status_code == 404


class TestApproving:
    async def test_the_approved_judge_is_the_event_jury_and_may_claim(self, client, caplog, ids):
        """JU-5: approving writes the event's `jury` tuple — the event in their space, a
        claim on it to the host club's treasurer — and mails the judge; taking them off
        deletes it."""
        organizer = await _organizer(client, caplog)
        user_id, email, judge = await _judge(client, caplog, organizer)
        kiel = ids.event(KIEL)
        await client.post(
            "/api/jury/invitations",
            headers=organizer,
            json={"event_ids": [kiel], "user_ids": [user_id]},
        )
        await client.put(f"/api/me/jury/requests/{kiel}", headers=judge, json={"available": True})

        caplog.clear()
        with caplog.at_level(logging.WARNING, logger="app.mail"):
            response = await client.put(
                f"/api/jury/events/{kiel}/judges/{user_id}", headers=organizer
            )
        assert response.status_code == 200, response.text
        assert response.json()["state"] == "approved"
        assert _mailed(caplog) == [email]

        contexts = (await client.get("/api/me/contexts", headers=judge)).json()["contexts"]
        event = next(c for c in contexts if c["kind"] == "event" and c["id"] == kiel)
        assert "jury" in event["relations"]
        targets = (await client.get("/api/me/claim-targets", headers=judge)).json()["targets"]
        assert {"kind": "event", "id": kiel} in [
            {"kind": t["kind"], "id": t["id"]} for t in targets
        ]

        # Approving twice keeps the one tuple.
        assert (
            await client.put(f"/api/jury/events/{kiel}/judges/{user_id}", headers=organizer)
        ).status_code == 200

        off = await client.delete(f"/api/jury/events/{kiel}/judges/{user_id}", headers=organizer)
        assert off.status_code == 200, off.text
        assert off.json()["state"] == "available"
        contexts = (await client.get("/api/me/contexts", headers=judge)).json()["contexts"]
        assert not any(c["kind"] == "event" and c["id"] == kiel for c in contexts)

    async def test_assigning_needs_no_request(self, client, caplog, ids):
        """JU-5: a judge agreed with on the phone is put on the event directly."""
        organizer = await _organizer(client, caplog)
        user_id, _, judge = await _judge(client, caplog, organizer)
        hamburg = ids.event(HAMBURG)
        response = await client.put(
            f"/api/jury/events/{hamburg}/judges/{user_id}", headers=organizer
        )
        assert response.status_code == 200, response.text
        requests = {r["event"]["id"]: r["state"] for r in (await _mine(client, judge))["requests"]}
        assert requests == {hamburg: "approved"}

    async def test_only_a_judge_and_not_on_an_event_over(self, client, caplog, ids):
        """JU-5: someone outside the pool, or an event over, is refused."""
        organizer = await _organizer(client, caplog)
        stranger = await account(_address("stranger"))
        response = await client.put(
            f"/api/jury/events/{ids.event(KIEL)}/judges/{stranger}", headers=organizer
        )
        assert _problem_code(response) == "not-a-judge"
        judge, _, _ = await _judge(client, caplog, organizer)
        response = await client.put(
            f"/api/jury/events/{ids.event(OVER)}/judges/{judge}", headers=organizer
        )
        assert _problem_code(response) == "jury-event-closed"


async def _staffed(client, caplog, organizer, event: int) -> dict[str, str]:
    """A judge in each state at the event, and some in none: their addresses by role."""
    made = {}
    for role in ("approved", "left_pool", "available", "invited", "declined", "taken_off", "gone"):
        made[role] = await _judge(client, caplog, organizer)
    user = {role: m[0] for role, m in made.items()}
    await client.post(
        "/api/jury/invitations",
        headers=organizer,
        json={
            "event_ids": [event],
            "user_ids": [user[r] for r in ("available", "invited", "declined", "gone")],
        },
    )
    for role, available in (("available", True), ("declined", False)):
        answered = await client.put(
            f"/api/me/jury/requests/{event}", headers=made[role][2], json={"available": available}
        )
        assert answered.status_code == 200, answered.text
    for role in ("approved", "left_pool", "taken_off"):
        put = await client.put(f"/api/jury/events/{event}/judges/{user[role]}", headers=organizer)
        assert put.status_code == 200, put.text
    await client.delete(f"/api/jury/events/{event}/judges/{user['taken_off']}", headers=organizer)
    # Out of the pool: the approval stays, the open request goes (JU-1).
    for role in ("left_pool", "gone"):
        await client.delete(f"/api/jury/judges/{user[role]}", headers=organizer)
    other = _address("other-jury")
    await account(other, Grant(relation=Relation.JURY, event_id=event))
    return {**{role: m[1] for role, m in made.items()}, "other_jury": other}


#: The states picked → whom of :func:`_staffed` they reach; everyone else is not written to.
WRITTEN_TO = [
    (["approved"], {"approved", "left_pool"}),
    (["available"], {"available"}),
    (["invited"], {"invited"}),
    (["declined"], {"declined"}),
    (["asked"], {"approved", "left_pool", "available", "invited", "declined"}),
    (["available", "invited"], {"available", "invited"}),
    (None, {"approved", "left_pool"}),
]


class TestWritingToAJury:
    @pytest.mark.parametrize(("states", "reached"), WRITTEN_TO)
    async def test_the_organizer_writes_to_the_event_judges_by_state(
        self, client, caplog, ids, states, reached
    ):
        """JU-6: one mail to each judge in any of the states picked, approved by default —
        the column's sets; a judge out of the pool only as the jury they still are; never
        one taken off, or a `jury` given another way. The count and the names are shown
        before."""
        organizer = await _organizer(client, caplog)
        hamburg = ids.event(HAMBURG)
        staffed = await _staffed(client, caplog, organizer, hamburg)
        query = {"states": states} if states else {}
        counted = await client.get(
            f"/api/jury/events/{hamburg}/recipients", headers=organizer, params=query
        )
        assert counted.status_code == 200, counted.text

        body = {"subject": "Anreise", "text": "Treffen Freitag 18 Uhr am Hafen."}
        caplog.clear()
        with caplog.at_level(logging.WARNING, logger="app.mail"):
            response = await client.post(
                f"/api/jury/events/{hamburg}/messages",
                headers=organizer,
                json={**body, **query},
            )
        assert response.status_code == 200, response.text
        mailed = _mailed(caplog)
        assert response.json() == {"mailed": len(mailed)}
        # Whom it reaches, not only how many: their names, in name order (one must know
        # whom one writes to).
        counted_body = counted.json()
        assert counted_body["recipients"] == len(mailed)
        people = counted_body["people"]
        assert len(people) == len(mailed)
        assert set(people[0]) == {"user_id", "name"} if people else True
        names = [p["name"] for p in people]
        assert names == sorted(names, key=str.casefold)
        assert len(mailed) == len(set(mailed)), "one mail each"
        assert {staffed[r] for r in reached} <= set(mailed)
        assert not {e for r, e in staffed.items() if r not in reached} & set(mailed)

    async def test_states_are_a_closed_set(self, client, caplog, ids):
        """JU-6: a state the column does not show, or none, is refused."""
        organizer = await _organizer(client, caplog)
        url = f"/api/jury/events/{ids.event(HAMBURG)}/messages"
        for states in (["everyone"], []):
            response = await client.post(
                url, headers=organizer, json={"subject": "x", "text": "y", "states": states}
            )
            assert response.status_code == 422, response.text

    async def test_an_event_that_does_not_exist(self, client, caplog):
        """JU-6: 404 for an event that does not exist."""
        organizer = await _organizer(client, caplog)
        response = await client.post(
            "/api/jury/events/999999/messages",
            headers=organizer,
            json={"subject": "x", "text": "y"},
        )
        assert response.status_code == 404
        assert _problem_code(response) == "event-not-found"
        response = await client.get("/api/jury/events/999999/recipients", headers=organizer)
        assert _problem_code(response) == "event-not-found"


class FakeSMTP:
    """An SMTP server that counts: every connection opened, and what went over each."""

    opened: list[FakeSMTP] = []

    def __init__(self, host, port, timeout=None, **_):
        self.sent: list[str] = []
        FakeSMTP.opened.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def send_message(self, message):
        self.sent.append(message["To"])

    def starttls(self, **_): ...
    def login(self, *_): ...
    def close(self): ...
    def quit(self): ...


class TestOneConnectionPerAction:
    async def test_the_mails_of_one_step_go_over_one_connection(
        self, client, caplog, ids, monkeypatch
    ):
        """JU-3, JU-6: asking or writing to twenty judges is one SMTP connection, not
        twenty — each mail opened its own, 10–20 s in the request (PR #95)."""
        from app import mail

        organizer = await _organizer(client, caplog)
        judges = [await _judge(client, caplog, organizer) for _ in range(3)]
        user_ids = [user_id for user_id, _, _ in judges]
        emails = sorted(email for _, email, _ in judges)

        monkeypatch.setattr(mail.settings, "smtp_host", "smtp.example.com")
        monkeypatch.setattr(mail.settings, "smtp_user", "")
        monkeypatch.setattr(mail.settings, "smtp_ssl", False)
        monkeypatch.setattr(mail.settings, "smtp_starttls", False)
        monkeypatch.setattr(mail.smtplib, "SMTP", FakeSMTP)
        FakeSMTP.opened = []

        response = await client.post(
            "/api/jury/messages",
            headers=organizer,
            json={"user_ids": user_ids, "subject": "Schulung", "text": "Am 3. März in Kiel."},
        )
        assert response.json() == {"mailed": 3}
        assert [sorted(c.sent) for c in FakeSMTP.opened] == [emails]

        FakeSMTP.opened = []
        response = await client.post(
            "/api/jury/invitations",
            headers=organizer,
            json={"event_ids": [ids.event(KIEL)], "user_ids": user_ids},
        )
        assert response.json()["mailed"] == 3
        assert [sorted(c.sent) for c in FakeSMTP.opened] == [emails]
