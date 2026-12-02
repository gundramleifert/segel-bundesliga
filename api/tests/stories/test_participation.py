"""User Stories V-5 and A-9: Request, accept, and reject participations.

Two paths lead to the same row: the admin sets directly, or the club applies
and gets accepted. An application doesn't count anywhere until it's accepted.
"""

from sqlalchemy import select

from app.db import SessionLocal
from app.models import AuditLog
from app.models.auth import Role, User
from tests.pages import all_items
from tests.stories.test_login_and_roles import login_as, make_user
from tests.stories.test_registration import auth_headers


async def as_role(client, caplog, email: str, *roles: str) -> dict[str, str]:
    await make_user(email, *roles)
    return {"Authorization": f"Bearer {await login_as(client, email, caplog)}"}


async def club_leadership(client, caplog, email: str, club_id: int) -> dict[str, str]:
    await make_user(email, Role.TEAM_MANAGER, club_id=club_id)
    return {"Authorization": f"Bearer {await login_as(client, email, caplog)}"}


async def new_club(client, headers, name: str) -> dict:
    response = await client.post("/api/admin/clubs", headers=headers, json={"name": name})
    assert response.status_code == 201, response.text
    return response.json()


async def publish(client, headers, event_id: int) -> None:
    response = await client.post(f"/api/admin/events/{event_id}/publish", headers=headers)
    assert response.status_code == 200, response.text


async def new_event(client, headers, title: str, **extra) -> dict:
    response = await client.post(
        "/api/admin/events", headers=headers, json={"title": title, **extra}
    )
    assert response.status_code == 201, response.text
    return response.json()


class TestApplying:
    """V-5: As a club officer, I register my club."""

    async def test_a_club_registers_itself(self, client, caplog, ids):
        """The application is pending: the club sees it, the public does not yet."""
        admin = await as_role(client, caplog, "tn1a@example.com", Role.ADMIN)
        club = await new_club(client, admin, "Bewerber Segelclub")
        headers = await club_leadership(client, caplog, "tn1@example.com", club["id"])

        response = await client.post(
            "/api/applications",
            headers=headers,
            json={"club_id": club["id"], "series_id": ids.series("junioren-2026")},
        )
        assert response.status_code == 201, response.text
        assert response.json()["status"] == "requested"

        public = await all_items(client, "/api/clubs")
        assert club["slug"] not in {v["slug"] for v in public}

        own = (await client.get("/api/applications", headers=headers)).json()
        assert len(own) == 1
        assert own[0]["status"] == "requested"
        assert own[0]["series"]["slug"] == "junioren-2026"

    async def test_a_draft_series_takes_no_application(self, client, caplog):
        """V-5 (2026-12-01): only a published series is applied for — a draft is refused,
        as the screen does not offer it either."""
        admin = await as_role(client, caplog, "tn-draft-a@example.com", Role.ADMIN)
        club = await new_club(client, admin, "Entwurf Segelclub")
        headers = await club_leadership(client, caplog, "tn-draft@example.com", club["id"])
        draft = await client.post(
            "/api/admin/series",
            headers=admin,
            json={"name": "Draft Series 2099", "year": 2099},
        )
        assert draft.status_code == 201, draft.text
        assert draft.json()["published"] is False

        response = await client.post(
            "/api/applications",
            headers=headers,
            json={"club_id": club["id"], "series_id": draft.json()["id"]},
        )
        assert response.status_code == 409, response.text
        assert response.json()["type"] == "/errors/application-series-not-public"

    async def test_nobody_registers_a_club_that_is_not_theirs(self, client, caplog, ids):
        admin = await as_role(client, caplog, "tn4a@example.com", Role.ADMIN)
        own = await new_club(client, admin, "Eigener Segelclub")
        other = await new_club(client, admin, "Fremder Segelclub")
        headers = await club_leadership(client, caplog, "tn4@example.com", own["id"])

        response = await client.post(
            "/api/applications",
            headers=headers,
            json={"club_id": other["id"], "series_id": ids.series("dsbl-2-2026")},
        )
        assert response.status_code == 403

    async def test_a_second_application_is_refused(self, client, caplog, ids):
        admin = await as_role(client, caplog, "tn5a@example.com", Role.ADMIN)
        club = await new_club(client, admin, "Hartnaeckiger Segelclub")
        headers = await club_leadership(client, caplog, "tn5@example.com", club["id"])
        data = {"club_id": club["id"], "series_id": ids.series("dsbl-2-2026")}

        assert (
            await client.post("/api/applications", headers=headers, json=data)
        ).status_code == 201
        second = await client.post("/api/applications", headers=headers, json=data)
        assert second.status_code == 409

    async def test_an_application_can_be_withdrawn(self, client, caplog, ids):
        admin = await as_role(client, caplog, "tn6a@example.com", Role.ADMIN)
        club = await new_club(client, admin, "Unentschlossener Segelclub")
        headers = await club_leadership(client, caplog, "tn6@example.com", club["id"])

        application = (
            await client.post(
                "/api/applications",
                headers=headers,
                json={"club_id": club["id"], "series_id": ids.series("dsbl-2-2026")},
            )
        ).json()

        result = await client.delete(f"/api/applications/{application['team_id']}", headers=headers)
        assert result.status_code == 204
        assert (await client.get("/api/applications", headers=headers)).json() == []


class TestDecidingOnApplications:
    """A-9: As an admin, I accept or reject applications."""

    async def _antrag(self, client, caplog, name: str, email: str, ids, serie="dsbl-2-2026"):
        admin = await as_role(client, caplog, f"{email}-adm@example.com", Role.ADMIN)
        club = await new_club(client, admin, name)
        headers = await club_leadership(client, caplog, f"{email}@example.com", club["id"])
        application = (
            await client.post(
                "/api/applications",
                headers=headers,
                json={"club_id": club["id"], "series_id": ids.series(serie)},
            )
        ).json()
        return admin, club, application

    async def test_the_series_manager_decides_the_applications_to_their_series(
        self, client, caplog, ids
    ):
        """A-9: the series' organizer sees and decides the applications to their series —
        and only to theirs (decided 2026-10-17, found by Journey J-4)."""
        admin, club, application = await self._antrag(
            client, caplog, "Vom Serienleiter Angenommen", "tn-sm", ids
        )
        own, other = ids.series("dsbl-2-2026"), ids.series("dsbl-1-2026")
        for email, series_id in (("tn-sm-own", own), ("tn-sm-other", other)):
            await make_user(f"{email}@example.com")
            written = await client.post(
                "/api/auth/tuples",
                headers=admin,
                json={
                    "user": f"{email}@example.com",
                    "relation": "manager",
                    "object": f"series:{series_id}",
                },
            )
            assert written.status_code == 201, written.text
        manager = auth_headers(await login_as(client, "tn-sm-own@example.com", caplog))
        stranger = auth_headers(await login_as(client, "tn-sm-other@example.com", caplog))
        url = f"/api/admin/applications/{application['team_id']}/accept"

        # Every pending application on the site is the league office's list, not theirs.
        assert (await client.get("/api/admin/applications", headers=manager)).status_code == 403
        assert (
            await client.get(f"/api/admin/applications?series_id={other}", headers=manager)
        ).status_code == 403
        pending = await client.get(f"/api/admin/applications?series_id={own}", headers=manager)
        assert pending.status_code == 200, pending.text
        assert application["team_id"] in {a["team_id"] for a in pending.json()}

        assert (await client.post(url, headers=stranger)).status_code == 403
        accepted = await client.post(url, headers=manager)
        assert accepted.status_code == 200, accepted.text
        assert accepted.json()["status"] == "accepted"

    async def test_accepting_makes_the_club_a_participant(self, client, caplog, ids):
        admin, club, application = await self._antrag(
            client, caplog, "Angenommener Segelclub", "tn8", ids
        )

        response = await client.post(
            f"/api/admin/applications/{application['team_id']}/accept", headers=admin
        )
        assert response.status_code == 200
        assert response.json()["status"] == "accepted"

        public = await all_items(client, "/api/clubs")
        assert club["slug"] in {v["slug"] for v in public}

        # Every decision is recorded in the audit log, with who made it.
        async with SessionLocal() as session:
            entry = (
                (
                    await session.execute(
                        select(AuditLog).where(
                            AuditLog.entity_type == "team",
                            AuditLog.entity_id == application["team_id"],
                        )
                    )
                )
                .scalars()
                .first()
            )
        assert entry is not None
        assert entry.payload["to"] == "accepted"
        assert entry.actor == "tn8-adm@example.com"

    async def test_a_rejection_names_its_reason_and_allows_a_new_attempt(self, client, caplog, ids):
        admin, club, application = await self._antrag(
            client, caplog, "Abgelehnter Segelclub", "tn9", ids
        )

        response = await client.post(
            f"/api/admin/applications/{application['team_id']}/reject",
            headers=admin,
            json={"note": "Das Feld ist voll."},
        )
        assert response.status_code == 200
        assert response.json()["status"] == "rejected"
        assert response.json()["decision_note"] == "Das Feld ist voll."

        public = await all_items(client, "/api/clubs")
        assert club["slug"] not in {v["slug"] for v in public}

        # The club learns it was rejected, and why.
        headers = {"Authorization": f"Bearer {await login_as(client, 'tn9@example.com', caplog)}"}
        own = (await client.get("/api/applications", headers=headers)).json()
        assert own[0]["status"] == "rejected"
        assert own[0]["decision_note"] == "Das Feld ist voll."

        # And may try again.
        retry = await client.post(
            "/api/applications",
            headers=headers,
            json={"club_id": club["id"], "series_id": ids.series("dsbl-2-2026")},
        )
        assert retry.status_code == 201
        assert retry.json()["status"] == "requested"

    async def test_administration_sees_the_open_applications(self, client, caplog, ids):
        admin, _club, _application = await self._antrag(
            client, caplog, "Offener Segelclub", "tn12", ids
        )

        pending = (await client.get("/api/admin/applications", headers=admin)).json()
        assert any(a["club"]["name"] == "Offener Segelclub" for a in pending)
        assert all(a["status"] == "requested" for a in pending)

    async def test_an_entry_with_results_cannot_be_withdrawn(self, client, caplog, ids):
        """A team that has raced has results attached."""
        admin = await as_role(client, caplog, "tn14@example.com", Role.ADMIN)
        raced = (
            await client.get(
                "/api/admin/applications",
                headers=admin,
                params={"status_filter": "accepted", "series_id": ids.series("dsbl-1-2026")},
            )
        ).json()
        assert raced, "The first series should have accepted participations"

        response = await client.post(
            f"/api/admin/applications/{raced[0]['team_id']}/reject", headers=admin
        )
        assert response.status_code == 409
        assert response.json()["type"] == "/errors/participation-has-results"

    async def test_a_club_account_cannot_decide(self, client, caplog, ids):
        _admin, club, application = await self._antrag(
            client, caplog, "Selbstentscheider Segelclub", "tn15", ids
        )
        headers = {"Authorization": f"Bearer {await login_as(client, 'tn15@example.com', caplog)}"}

        response = await client.post(
            f"/api/admin/applications/{application['team_id']}/accept", headers=headers
        )
        assert response.status_code == 403


class TestEnteringAnEvent:
    """V-6: As a club officer, I register my club for an event.

    The pairing list is attached to the event, as is participation. For an act of a series:
    whoever participates must also be registered for the series.
    """

    async def test_a_club_that_only_applied_is_not_drawn(self, client, caplog, ids):
        """A club registers for a standalone event — and until acceptance, the application
        doesn't count anywhere, not even in the draw."""
        from app.db import SessionLocal
        from app.models import Event
        from app.services import event_entries

        admin = await as_role(client, caplog, "tv2a@example.com", Role.ADMIN)
        club = await new_club(client, admin, "Abwartender Segelclub")
        event_data = (
            await client.post(
                "/api/admin/events",
                headers=admin,
                json={"title": "Wartepokal", "starts_on": "2026-09-27"},
            )
        ).json()
        await publish(client, admin, event_data["id"])

        headers = await club_leadership(client, caplog, "tv2b@example.com", club["id"])
        response = await client.post(
            "/api/applications",
            headers=headers,
            json={"club_id": club["id"], "event_id": event_data["id"]},
        )
        assert response.status_code == 201, response.text
        assert response.json()["status"] == "requested"
        assert response.json()["event"]["title"] == "Wartepokal"

        async with SessionLocal() as session:
            event = await session.get(Event, event_data["id"])
            assert event is not None
            assert await event_entries(session, event.id) == []

    async def test_someone_not_registered_for_the_series_cannot_enter_its_act(
        self, client, caplog, ids
    ):
        """Otherwise a club would appear in the daily standings but not in any series table."""
        admin = await as_role(client, caplog, "tv3a@example.com", Role.ADMIN)
        club = await new_club(client, admin, "Serienloser Segelclub")

        # An act still to be sailed: a sailed one takes no application at all (V-6).
        act = await new_event(
            client,
            admin,
            "Kommender Spieltag",
            starts_on="2026-10-06",
            series=ids.series("dsbl-1-2026"),
        )
        await publish(client, admin, act["id"])
        headers = await club_leadership(client, caplog, "tv3b@example.com", club["id"])
        response = await client.post(
            "/api/applications",
            headers=headers,
            json={"club_id": club["id"], "event_id": act["id"]},
        )
        assert response.status_code == 422
        assert response.json()["type"] == "/errors/series-registration-required"

    async def test_an_approval_from_above_lifts_the_open_application(self, client, caplog, ids):
        """The admin assigns, no consent needed — and an open application is lifted by it.

        Unlike club membership, where both sides must agree.
        """
        admin = await as_role(client, caplog, "tv5a@example.com", Role.ADMIN)
        club = await new_club(client, admin, "Doppelweg Segelclub")
        unasked = await new_club(client, admin, "Gesetzter Segelclub")
        event = (
            await client.post(
                "/api/admin/events",
                headers=admin,
                json={"title": "Doppelwegpokal", "starts_on": "2026-09-29"},
            )
        ).json()
        await publish(client, admin, event["id"])

        headers = await club_leadership(client, caplog, "tv5b@example.com", club["id"])
        await client.post(
            "/api/applications",
            headers=headers,
            json={"club_id": club["id"], "event_id": event["id"]},
        )

        result = await client.put(
            f"/api/admin/events/{event['id']}/clubs",
            headers=admin,
            json={"clubs": [club["id"], unasked["id"]]},
        )
        assert result.status_code == 200, result.text
        assert {z["club"]["id"]: z["status"] for z in result.json()} == {
            club["id"]: "accepted",
            unasked["id"]: "accepted",
        }

    async def test_the_acts_of_a_series_adopt_its_clubs(self, client, caplog, ids):
        """Normally, the same clubs participate in all acts."""
        admin = await as_role(client, caplog, "tv6a@example.com", Role.ADMIN)
        created = (
            await client.post(
                "/api/admin/events",
                headers=admin,
                json={
                    "title": "4. Spieltag",
                    "starts_on": "2026-09-30",
                    "series": ids.series("dsbl-1-2026"),
                },
            )
        ).json()

        participants = (
            await client.get(f"/api/admin/events/{created['id']}/clubs", headers=admin)
        ).json()
        # Intentionally checked against the series and not a fixed number: other stories
        # register clubs afterwards. The claim is that the act takes exactly its series' clubs.
        series = await all_items(client, "/api/admin/series", headers=admin)
        s = next(s for s in series if s["id"] == ids.series("dsbl-1-2026"))

        assert {z["club"]["id"] for z in participants} == {c["id"] for c in s["clubs"]}
        assert all(z["status"] == "accepted" for z in participants)

    async def test_a_draft_event_takes_no_application(self, client, caplog):
        """V-6 (2026-12-02): only a published event is applied for — a draft is refused,
        as the screen does not offer it either (the same rule as a series', V-5)."""
        admin = await as_role(client, caplog, "tv-draft-a@example.com", Role.ADMIN)
        club = await new_club(client, admin, "Zu frueher Segelclub")
        headers = await club_leadership(client, caplog, "tv-draft-b@example.com", club["id"])
        draft = await new_event(client, admin, "Entwurfspokal", starts_on="2026-10-03")
        assert draft["published"] is False

        response = await client.post(
            "/api/applications",
            headers=headers,
            json={"club_id": club["id"], "event_id": draft["id"]},
        )
        assert response.status_code == 409, response.text
        assert response.json()["type"] == "/errors/application-event-not-public"

    async def test_a_started_event_takes_no_application(self, client, caplog):
        """V-6 (2026-12-02): an event takes applications while it is planned — once it is
        live, final or cancelled the field is sailed or closed, and the club is refused."""
        from app.models import Event, EventStatus

        admin = await as_role(client, caplog, "tv-live-a@example.com", Role.ADMIN)
        club = await new_club(client, admin, "Zu spaeter Segelclub")
        headers = await club_leadership(client, caplog, "tv-live-b@example.com", club["id"])
        for status in (EventStatus.LIVE, EventStatus.FINAL, EventStatus.CANCELLED):
            event = await new_event(
                client, admin, f"Laufender Pokal {status}", starts_on="2026-10-04"
            )
            await publish(client, admin, event["id"])
            async with SessionLocal() as session:
                (await session.get(Event, event["id"])).status = status
                await session.commit()

            response = await client.post(
                "/api/applications",
                headers=headers,
                json={"club_id": club["id"], "event_id": event["id"]},
            )
            assert response.status_code == 409, f"{status}: {response.text}"
            assert response.json()["type"] == "/errors/application-event-not-open"

    async def test_listing_the_field_leaves_requests_and_rejections_alone(self, client, caplog):
        """A-9 (2026-12-02): the organizer's list of entered clubs decides no application —
        a club waiting stays waiting and a rejected one stays rejected, with its reason,
        when the field is saved without them; accepting and rejecting happen in the
        applications list. Listing a club that applied still accepts it (V-6)."""
        admin = await as_role(client, caplog, "tv-field-a@example.com", Role.ADMIN)
        waiting = await new_club(client, admin, "Wartender Segelclub")
        turned_down = await new_club(client, admin, "Abgewiesener Segelclub")
        invited = await new_club(client, admin, "Eingeladener Segelclub")
        event = await new_event(client, admin, "Feldpokal", starts_on="2026-10-05")
        await publish(client, admin, event["id"])
        teams = {}
        for club, email in ((waiting, "tv-field-b"), (turned_down, "tv-field-c")):
            headers = await club_leadership(client, caplog, f"{email}@example.com", club["id"])
            applied = await client.post(
                "/api/applications",
                headers=headers,
                json={"club_id": club["id"], "event_id": event["id"]},
            )
            assert applied.status_code == 201, applied.text
            teams[club["id"]] = applied.json()["team_id"]
        rejected = await client.post(
            f"/api/admin/applications/{teams[turned_down['id']]}/reject",
            headers=admin,
            json={"note": "Das Feld ist voll."},
        )
        assert rejected.status_code == 200, rejected.text

        saved = await client.put(
            f"/api/admin/events/{event['id']}/clubs",
            headers=admin,
            json={"clubs": [invited["id"]]},
        )
        assert saved.status_code == 200, saved.text
        assert {z["club"]["id"]: z["status"] for z in saved.json()} == {
            invited["id"]: "accepted",
            waiting["id"]: "requested",
            turned_down["id"]: "rejected",
        }
        own = await client.get(
            "/api/applications",
            headers=await club_leadership(
                client, caplog, "tv-field-c@example.com", turned_down["id"]
            ),
        )
        assert [
            a["decision_note"] for a in own.json() if a["team_id"] == teams[turned_down["id"]]
        ] == ["Das Feld ist voll."]

    async def test_the_club_is_offered_the_events_it_can_apply_to(self, client, caplog):
        """V-6 on screen: the events a club's organizer can apply to — published, planned,
        the club not in them yet, and in no series or an act of a series it is in."""
        admin = await as_role(client, caplog, "tv-open-a@example.com", Role.ADMIN)
        club = await new_club(client, admin, "Suchender Segelclub")
        other = await new_club(client, admin, "Anderer Segelclub")
        headers = await club_leadership(client, caplog, "tv-open-b@example.com", club["id"])
        stranger = await club_leadership(client, caplog, "tv-open-c@example.com", other["id"])

        cup = await new_event(client, admin, "Offener Pokal", starts_on="2026-10-10")
        await publish(client, admin, cup["id"])
        draft = await new_event(client, admin, "Geheimer Pokal", starts_on="2026-10-11")
        # A series the club is in, one act it was taken out of, and a series it is not in.
        series = await client.post(
            "/api/admin/series", headers=admin, json={"name": "Offene Serie", "year": 2026}
        )
        assert series.status_code == 201, series.text
        series_id = series.json()["id"]
        assert (
            await client.put(
                f"/api/admin/clubs/{club['id']}/series",
                headers=admin,
                json={"series": [series_id]},
            )
        ).status_code == 200
        act = await new_event(client, admin, "Offener Act", series=series_id)
        removed = await client.put(
            f"/api/admin/events/{act['id']}/clubs", headers=admin, json={"clubs": []}
        )
        assert removed.status_code == 200, removed.text
        await publish(client, admin, act["id"])
        foreign = await client.post(
            "/api/admin/series", headers=admin, json={"name": "Fremde Serie", "year": 2026}
        )
        foreign_act = await new_event(client, admin, "Fremder Act", series=foreign.json()["id"])
        await publish(client, admin, foreign_act["id"])

        async def offered() -> set[int]:
            response = await client.get(f"/api/clubs/{club['id']}/open-events", headers=headers)
            assert response.status_code == 200, response.text
            return {e["id"] for e in response.json()}

        listed = await offered()
        assert {cup["id"], act["id"]} <= listed
        assert not {draft["id"], foreign_act["id"]} & listed

        applied = await client.post(
            "/api/applications",
            headers=headers,
            json={"club_id": club["id"], "event_id": cup["id"]},
        )
        assert applied.status_code == 201, applied.text
        assert cup["id"] not in await offered()

        # Another club's organizer is not told what this club may apply to.
        refused = await client.get(f"/api/clubs/{club['id']}/open-events", headers=stranger)
        assert refused.status_code == 403

    async def test_either_a_series_or_an_event_but_not_both(self, client, caplog, ids):
        admin = await as_role(client, caplog, "tv7a@example.com", Role.ADMIN)
        club = await new_club(client, admin, "Zwiespaeltiger Segelclub")
        headers = await club_leadership(client, caplog, "tv7b@example.com", club["id"])

        response = await client.post(
            "/api/applications",
            headers=headers,
            json={
                "club_id": club["id"],
                "series_id": ids.series("dsbl-1-2026"),
                "event_id": ids.event("dsbl-1-2026-act-3"),
            },
        )
        assert response.status_code == 422


class TestOnlyTheClubOrganizerRegisters:
    """V-6: Only the club organizer registers participants for series and events."""

    async def test_ein_gewoehnliches_mitglied_meldet_niemanden(self, client, caplog, ids):
        admin = await as_role(client, caplog, "nv1a@example.com", Role.ADMIN)
        club = await new_club(client, admin, "Mitglieder Segelclub")

        headers = await club_leadership(client, caplog, "nv1b@example.com", club["id"])
        # Delete the tuple again: registration only works for the club's manager.
        async with SessionLocal() as session:
            from sqlalchemy import delete

            from app.models.auth import Grant

            user = (
                await session.execute(select(User).where(User.email == "nv1b@example.com"))
            ).scalar_one()
            await session.execute(delete(Grant).where(Grant.user_id == user.id))
            await session.commit()

        response = await client.post(
            "/api/applications",
            headers=headers,
            json={"club_id": club["id"], "series_id": ids.series("dsbl-1-2026")},
        )
        assert response.status_code == 403
        assert response.json()["type"] == "/errors/participant-registration-forbidden"

    async def test_the_race_committee_registers_nobody_either(self, client, caplog, ids):
        """They run the races — the club registers itself."""
        admin = await as_role(client, caplog, "nv2a@example.com", Role.ADMIN)
        club = await new_club(client, admin, "Wettfahrt Segelclub")

        race_officer = await as_role(client, caplog, "nv2b@example.com", Role.RACE_OFFICER)
        response = await client.post(
            "/api/applications",
            headers=race_officer,
            json={"club_id": club["id"], "series_id": ids.series("dsbl-1-2026")},
        )
        assert response.status_code == 403
