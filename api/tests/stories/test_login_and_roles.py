"""User stories about sign-in and permissions.

We do not manage passwords: identity comes from Google, Microsoft, or a one-time code via email.
"""

from datetime import date

import pytest
from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.models import (
    AuditLog,
    Club,
    Person,
    WaiverConfirmation,
    WaiverText,
)
from app.models.auth import (
    CONFIDENTIALITY_VERSION,
    Grant,
    IdentityProvider,
    LoginCode,
    Relation,
    Role,
    User,
)
from app.services import people
from tests.accounts import account, join
from tests.pages import all_items


async def make_user(
    email: str,
    *roles: str,
    active: bool = True,
    club_id: int | None = None,
    dpa_accepted: bool = True,
) -> int:
    """An account holding exactly these roles, with its person (`tests/accounts.py`)."""
    # `Role.TEAM_MANAGER` with `club_id` means "manager of this club" — one tuple on the
    # club; every other role here is a site relation (Story Z-2). A team manager without
    # a club named organizes the first seeded club: a manager tuple needs an object, and
    # these tests only care that the person organizes *some* club.
    if (Role.TEAM_MANAGER in roles or Role.CLUB_ADMIN in roles) and club_id is None:
        async with SessionLocal() as session:
            club_id = (
                await session.execute(select(Club.id).order_by(Club.id).limit(1))
            ).scalar_one()
    return await account(
        email,
        *(
            Grant(relation=Relation.MANAGER, club_id=club_id)
            if role == Role.TEAM_MANAGER
            else Grant(relation=Relation.ADMIN, club_id=club_id)
            if role == Role.CLUB_ADMIN
            else Grant(relation=Relation(role))
            for role in roles
        ),
        is_active=active,
        dpa_accepted=dpa_accepted,
    )


async def latest_code(email: str) -> str | None:
    """The code is stored only as a hash in the database — in tests we read it from the log."""
    async with SessionLocal() as session:
        return (
            (
                await session.execute(
                    select(LoginCode).where(LoginCode.email == email).order_by(LoginCode.id.desc())
                )
            )
            .scalars()
            .first()
        )


async def login_as(client, email: str, caplog) -> str:
    """Signs in and returns the access token."""
    import logging

    with caplog.at_level(logging.WARNING, logger="app.mail"):
        response = await client.post("/api/auth/email/request", json={"email": email})
    assert response.status_code == 202

    code = caplog.records[-1].args[-1]
    response = await client.post("/api/auth/email/verify", json={"email": email, "code": code})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


class TestSigningIn:
    """As a user, I want to sign in without a password."""

    async def test_the_page_says_which_sign_in_methods_are_open(self, client):
        """The page tells which sign-in methods are available."""
        wege = (await client.get("/api/auth/providers")).json()
        # Email always works; providers only with configured application ID.
        assert wege[IdentityProvider.EMAIL]["available"] is True
        assert IdentityProvider.GOOGLE in wege and IdentityProvider.MICROSOFT in wege
        assert "allow_registration" in wege

    async def test_a_code_works_only_once(self, client, caplog):
        """The code can only be used once."""
        import logging

        await make_user("einmal@example.org")
        with caplog.at_level(logging.WARNING, logger="app.mail"):
            await client.post("/api/auth/email/request", json={"email": "einmal@example.org"})
        code = caplog.records[-1].args[-1]

        payload = {"email": "einmal@example.org", "code": code}
        assert (await client.post("/api/auth/email/verify", json=payload)).status_code == 200
        zweiter = await client.post("/api/auth/email/verify", json=payload)
        assert zweiter.status_code == 401

    async def test_a_wrong_code_does_not_get_through(self, client, caplog):
        """A wrong code is rejected."""
        await make_user("falsch@example.org")
        await client.post("/api/auth/email/request", json={"email": "falsch@example.org"})

        response = await client.post(
            "/api/auth/email/verify", json={"email": "falsch@example.org", "code": "000000"}
        )
        assert response.status_code == 401

    async def test_an_unknown_address_gives_nothing_away(self, client):
        """An unknown address reveals nothing — otherwise we could enumerate accounts."""
        response = await client.post(
            "/api/auth/email/request", json={"email": "gibtsnicht@example.org"}
        )
        assert response.status_code == 202
        assert await latest_code("gibtsnicht@example.org") is None

    async def test_the_own_area_is_closed_without_signing_in(self, client):
        """Without sign-in, the personal area is locked."""
        assert (await client.get("/api/auth/me")).status_code == 401


class TestRoles:
    """As an admin, I want to grant and revoke roles."""

    async def test_the_admin_area_stays_closed_without_an_admin_role(self, client, caplog):
        """Without an admin role, the admin area stays locked."""
        await make_user("gast@example.org")
        token = await login_as(client, "gast@example.org", caplog)

        response = await client.get("/api/auth/users", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 403
        assert response.json()["type"] == "/errors/forbidden"

    async def test_the_league_office_names_a_new_account_by_first_and_last_name(
        self, client, caplog
    ):
        """A-8 (2026-12-01): *＋ New account* asks first and last name apart; the person
        gets them as given, the account both together."""
        from sqlalchemy import select

        from app.db import SessionLocal
        from app.models import Person

        await make_user("buero@example.org", Role.ADMIN)
        headers = {"Authorization": f"Bearer {await login_as(client, 'buero@example.org', caplog)}"}
        made = await client.post(
            "/api/auth/users",
            headers=headers,
            json={
                "email": "neu.konto@example.org",
                "first_name": "Svea",
                "last_name": "Segler ABC",
            },
        )
        assert made.status_code == 201, made.text
        assert made.json()["display_name"] == "Svea Segler ABC"
        async with SessionLocal() as session:
            person = (
                await session.execute(select(Person).where(Person.user_id == made.json()["id"]))
            ).scalar_one()
        assert (person.first_name, person.last_name) == ("Svea", "Segler ABC")

    async def test_administration_can_create_accounts_and_grant_roles(self, client, caplog):
        """Admin can create accounts and assign roles."""
        await make_user("chefin@example.org", Role.ADMIN)
        token = await login_as(client, "chefin@example.org", caplog)
        headers = {"Authorization": f"Bearer {token}"}

        angelegt = await client.post(
            "/api/auth/users",
            headers=headers,
            json={"email": "wl@example.org", "display_name": "Wettfahrtleitung"},
        )
        assert angelegt.status_code == 201
        assert angelegt.json()["roles"] == []

        user_id = angelegt.json()["id"]
        written = await client.post(
            "/api/auth/tuples",
            headers=headers,
            json={"user": "wl@example.org", "relation": "race_officer", "object": "site"},
        )
        assert written.status_code == 201, written.text
        row = written.json()
        # A site tuple is what a role used to be (Story Z-2).
        assert (row["object"], row["object_type"], row["object_id"]) == ("site", "site", None)
        user = (await client.get(f"/api/auth/users/{user_id}", headers=headers)).json()
        assert user["roles"] == [Role.RACE_OFFICER]
        assert [t["relation"] for t in user["tuples"]] == ["race_officer"]

    async def test_nobody_can_revoke_their_own_admin_role(self, client, caplog):
        """Cannot revoke your own admin role — otherwise the last admin could
        lock themselves out."""
        await make_user("allein@example.org", Role.ADMIN)
        token = await login_as(client, "allein@example.org", caplog)
        headers = {"Authorization": f"Bearer {token}"}

        me = await client.get("/api/auth/me", headers=headers)
        (admin_tuple,) = [t for t in me.json()["tuples"] if t["relation"] == "admin"]
        response = await client.delete(f"/api/auth/tuples/{admin_tuple['id']}", headers=headers)
        assert response.status_code == 409

    async def test_a_disabled_account_cannot_sign_in(self, client):
        """A suspended account cannot sign in."""
        await make_user("gesperrt@example.org", Role.ADMIN, active=False)
        response = await client.post(
            "/api/auth/email/request", json={"email": "gesperrt@example.org"}
        )
        assert response.status_code == 202
        assert await latest_code("gesperrt@example.org") is None


class TestAdminWhitelist:
    """As a deployment operator, I want a whitelisted address to become admin on its
    first sign-in — otherwise a fresh deployment has no one who can grant any role."""

    async def test_a_listed_address_becomes_admin_once_an_unlisted_one_stays_plain(
        self, client, caplog, monkeypatch
    ):
        """A whitelisted address becomes admin on its first sign-in, compared without
        case; signing in again creates no duplicate role row, and an address not on the
        list gets no role."""
        monkeypatch.setattr(settings, "admin_emails", ["Chef@Example.org"])
        await make_user("chef@example.org")
        await make_user("niemand@example.org")

        await login_as(client, "chef@example.org", caplog)
        token = await login_as(client, "chef@example.org", caplog)
        chef = {"Authorization": f"Bearer {token}"}
        # The role takes effect once the confidentiality undertaking is accepted (A-18).
        assert (await client.get("/api/auth/me", headers=chef)).json()["roles"] == []
        accepted = await client.post(
            "/api/me/confidentiality", headers=chef, json={"version": CONFIDENTIALITY_VERSION}
        )
        assert accepted.status_code == 201, accepted.text
        response = await client.get("/api/auth/me", headers=chef)
        assert response.json()["roles"] == [Role.ADMIN]

        token = await login_as(client, "niemand@example.org", caplog)
        response = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert response.json()["roles"] == []


class TestRemoveAccount:
    """Removing an account deactivates it — the row and its history stay in the DB."""

    async def test_removing_deactivates_not_deletes(self, client, caplog):
        """The row stays, and the removed person's still-valid token stops working —
        `is_active` is checked per request."""
        await make_user("rm-admin@example.org", Role.ADMIN)
        token = await login_as(client, "rm-admin@example.org", caplog)
        victim_id = await make_user("rm-victim@example.org", Role.EDITOR)
        victim_token = await login_as(client, "rm-victim@example.org", caplog)

        response = await client.delete(
            f"/api/auth/users/{victim_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 200, response.text
        assert response.json()["is_active"] is False

        async with SessionLocal() as session:
            still_there = (
                await session.execute(select(User).where(User.id == victim_id))
            ).scalar_one_or_none()
        assert still_there is not None, "the row must remain"
        assert still_there.is_active is False

        response = await client.get(
            "/api/auth/me", headers={"Authorization": f"Bearer {victim_token}"}
        )
        assert response.status_code == 401

    async def test_i_cannot_remove_my_own_account(self, client, caplog):
        own_id = await make_user("rm-self@example.org", Role.ADMIN)
        token = await login_as(client, "rm-self@example.org", caplog)

        response = await client.delete(
            f"/api/auth/users/{own_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 409
        assert response.json()["type"] == "/errors/account-self-removal"

    async def test_only_admin_can_remove_an_account(self, client, caplog):
        await make_user("rm-editor@example.org", Role.EDITOR)
        token = await login_as(client, "rm-editor@example.org", caplog)
        victim_id = await make_user("rm-victim3@example.org")

        response = await client.delete(
            f"/api/auth/users/{victim_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 403


class TestDeleteMyAccount:
    """Story Z-7: a signed-in person ends their own account. Since #52 every person has
    an account, so it is deactivated, never deleted — like administration removing
    someone else (Z-6)."""

    async def test_ending_deactivates_drops_the_roles_and_the_token(self, client, caplog, ids):
        """The token stops working at once, sign-in, roles and memberships go; the account
        and its person stay, so results, squads and waivers keep pointing at them."""
        user_id = await make_user("del-member@example.org")
        token = await login_as(client, "del-member@example.org", caplog)
        headers = {"Authorization": f"Bearer {token}"}
        await join("del-member@example.org", ids.club("fsc"))
        async with SessionLocal() as session:
            session.add(Grant(user_id=user_id, relation=Relation.RACE_OFFICER))
            await session.commit()

        response = await client.delete("/api/auth/me", headers=headers)
        assert response.status_code == 204

        assert (await client.get("/api/auth/me", headers=headers)).status_code == 401
        async with SessionLocal() as session:
            user = (await session.execute(select(User).where(User.id == user_id))).scalar_one()
            person = (
                await session.execute(select(Person).where(Person.user_id == user_id))
            ).scalar_one()
        assert (user.is_active, user.signs_in) == (False, False)
        assert user.grants == []
        assert person.club_memberships == []

    async def test_deleting_my_account_erases_who_i_am(self, client, caplog):
        """Z-7, review 5.5 (GDPR Art. 17): afterwards nothing names the person but the
        results they sailed — no address, no birth date, no federation id, no public
        page — and the address is free to register again."""
        email = "erase-me@example.com"
        user_id = await make_user(email)
        async with SessionLocal() as session:
            person = (
                await session.execute(select(Person).where(Person.user_id == user_id))
            ).scalar_one()
            person.first_name, person.last_name = "Erika", "Erased"
            person.birth_date, person.federation_id = date(2000, 5, 1), "GER-4711"
            person.profile_public_choice = True
            await session.commit()
        headers = {"Authorization": f"Bearer {await login_as(client, email, caplog)}"}

        assert (await client.delete("/api/auth/me", headers=headers)).status_code == 204

        async with SessionLocal() as session:
            assert (
                await session.execute(select(Person).where(Person.email == email))
            ).scalar_one_or_none() is None
            person = (
                await session.execute(select(Person).where(Person.user_id == user_id))
            ).scalar_one()
        assert person.email == f"erased-{user_id}@invalid"
        assert (person.birth_date, person.federation_id) == (None, None)
        assert person.profile_public_choice is False
        assert person.full_name == "Erika Erased"
        assert not person.user.email_verified
        # The address is anyone's again.
        assert await make_user(email) != user_id

    async def test_waiver_confirmations_survive_with_recorder_cleared(self, client, caplog, ids):
        """A waiver confirmation is someone else's evidence — it must outlive the staff
        account that happened to record it, with only the reference cleared."""
        recorder_id = await make_user("del-recorder@example.org", Role.ADMIN)
        token = await login_as(client, "del-recorder@example.org", caplog)

        async with SessionLocal() as session:
            person = (
                await session.execute(
                    select(Person).where(Person.email == "del-tester-sailor@example.com")
                )
            ).scalar_one_or_none() or await people.new_person(
                session, first_name="Del", last_name="Tester", email="del-tester-sailor@example.com"
            )
            waiver = (
                await session.execute(select(WaiverText).where(WaiverText.version == 1))
            ).scalar_one()
            confirmation = WaiverConfirmation(
                person_id=person.id,
                waiver_text_id=waiver.id,
                series_id=ids.series("dsbl-1-2026"),
                method="online",
                recorded_by_user_id=recorder_id,
            )
            session.add(confirmation)
            await session.commit()
            confirmation_id = confirmation.id

        response = await client.delete("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 204

        async with SessionLocal() as session:
            still_there = (
                await session.execute(
                    select(WaiverConfirmation).where(WaiverConfirmation.id == confirmation_id)
                )
            ).scalar_one()
        assert still_there.recorded_by_user_id is None


class TestTheShapeOfAMatchday:
    """Team count and boat count determine the races per flight."""

    @pytest.mark.parametrize(
        ("teams", "boats", "erwartet"),
        [(18, 6, 3), (17, 6, 3), (12, 6, 2), (12, 4, 3), (7, 4, 2)],
    )
    def test_races_per_flight_follow_from_teams_and_boats(self, teams, boats, erwartet):
        """Races per flight are derived from team count and boat count."""
        from app.models import Event

        event = Event(team_count=teams, boat_count=boats, flight_count=16)
        assert event.races_per_flight == erwartet
        assert event.races_total == erwartet * 16


async def _admin_headers(client, caplog, email: str = "chefin@example.org") -> dict[str, str]:
    await make_user(email, Role.ADMIN)
    token = await login_as(client, email, caplog)
    return {"Authorization": f"Bearer {token}"}


async def _headers(client, caplog, email: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {await login_as(client, email, caplog)}"}


async def _write(client, headers, user: str, relation: str, obj: str) -> dict:
    """FGA's write: user · relation · object."""
    response = await client.post(
        "/api/auth/tuples",
        headers=headers,
        json={"user": user, "relation": relation, "object": obj},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _problem_code(response) -> str:
    return response.json()["type"].rsplit("/", 1)[-1]


class TestTuples:
    """Story Z-2: permissions are relation tuples — user · relation · object — written
    and deleted one at a time, checked through the model's rewrite rules."""

    async def test_the_model_decides_which_relations_an_object_has(self, client, caplog, ids):
        """`manager` has no meaning on the site, `jury` none on a club (the schema)."""
        headers = await _admin_headers(client, caplog)
        await make_user("schema@example.org")

        def write(relation: str, obj: str):
            return client.post(
                "/api/auth/tuples",
                headers=headers,
                json={"user": "schema@example.org", "relation": relation, "object": obj},
            )

        response = await write("manager", "site")
        assert response.status_code == 422, response.text
        assert _problem_code(response) == "tuple-relation-invalid"

        response = await write("jury", f"club:{ids.club('asvw')}")
        assert response.status_code == 422, response.text
        assert _problem_code(response) == "tuple-relation-invalid"

        response = await write("race_officer", "event:987654")
        assert response.status_code == 404
        assert _problem_code(response) == "tuple-object-missing"

        response = await write("race_officer", "boat:1")
        assert response.status_code == 422
        assert _problem_code(response) == "tuple-object-invalid"

        model = (await client.get("/api/auth/model", headers=headers)).json()
        assert "define manager: [user]" in model["dsl"]
        by_type = {entry["type"]: entry["relations"] for entry in model["types"]}
        # The jury organizer keeps the pool of judges (Story JU-1).
        assert by_type["site"] == [
            "admin",
            "editor",
            "race_officer",
            "jury_organizer",
            "judge",
            "feedback_receiver",
        ]
        # Editorial on a series or an event: its regatta's news and pictures (2026-10-24).
        assert by_type["series"] == ["admin", "editor", "manager", "race_officer", "jury"]
        assert by_type["event"] == [
            "admin",
            "editor",
            "manager",
            "race_officer",
            "jury",
            "helper",
            "treasurer",
        ]

    async def test_the_same_tuple_twice_is_refused(self, client, caplog, ids):
        headers = await _admin_headers(client, caplog)
        await make_user("doppelt@example.org")
        obj = f"event:{ids.event('dsbl-1-2026-act-1')}"

        await _write(client, headers, "doppelt@example.org", "race_officer", obj)
        response = await client.post(
            "/api/auth/tuples",
            headers=headers,
            json={"user": "doppelt@example.org", "relation": "race_officer", "object": obj},
        )
        assert response.status_code == 409
        assert _problem_code(response) == "tuple-exists"

    async def test_a_race_officer_of_one_event_stays_out_of_the_others(self, client, caplog, ids):
        """An event tuple is that event: results there, 403 next door, no setup rights,
        and the admin event list shows only what the tuples reach."""
        headers = await _admin_headers(client, caplog)
        await make_user("regatta@example.org")
        mine, other = ids.event("dsbl-1-2026-act-1"), ids.event("dsbl-1-2026-act-2")
        await _write(client, headers, "regatta@example.org", "race_officer", f"event:{mine}")

        officer = await _headers(client, caplog, "regatta@example.org")
        get = client.get
        assert (await get(f"/api/admin/events/{mine}/races", headers=officer)).status_code == 200
        assert (await get(f"/api/admin/events/{other}/races", headers=officer)).status_code == 403
        # Setup is the organizer's; a race officer appointed for one event does not get it.
        patched = await client.patch(
            f"/api/admin/events/{mine}", headers=officer, json={"title": "Act 1 Tutzing"}
        )
        assert patched.status_code == 403, patched.text

        listed = await all_items(client, "/api/admin/events", headers=officer)
        assert [e["id"] for e in listed] == [mine]

        # The league-wide gates stay shut: an event's race officer is not the league office.
        assert (await get("/api/auth/users", headers=officer)).status_code == 403

    async def test_a_tuple_on_a_series_or_a_club_covers_its_events(self, client, caplog, ids):
        """Containers rewrite downwards: series → its events, host club → its own ones —
        never an act of a series it hosts (decided 2026-12-16)."""
        headers = await _admin_headers(client, caplog)
        act_2 = ids.event("dsbl-1-2026-act-2")

        await make_user("serie@example.org")
        await _write(
            client,
            headers,
            "serie@example.org",
            "race_officer",
            f"series:{ids.series('dsbl-1-2026')}",
        )
        response = await client.get(
            f"/api/admin/events/{act_2}/races",
            headers=await _headers(client, caplog, "serie@example.org"),
        )
        assert response.status_code == 200, response.text

        # The seed leaves the host open, as most events start out; name one for this test.
        host = ids.club("asvw")
        patched = await client.patch(
            f"/api/admin/events/{act_2}", headers=headers, json={"host_club_id": host}
        )
        assert patched.status_code == 200, patched.text
        # A club has no race committee of its own; its admin is the admin of the club's own
        # events, and an event's admin is its race committee.
        await make_user("gastgeber@example.org")
        await _write(client, headers, "gastgeber@example.org", "admin", f"club:{host}")
        response = await client.get(
            f"/api/admin/events/{act_2}/races",
            headers=await _headers(client, caplog, "gastgeber@example.org"),
        )
        assert response.status_code == 403, response.text

        own = await client.post(
            "/api/admin/events", headers=headers, json={"title": "Own cup", "host_club_id": host}
        )
        assert own.status_code == 201, own.text
        response = await client.get(
            f"/api/admin/events/{own.json()['id']}/races",
            headers=await _headers(client, caplog, "gastgeber@example.org"),
        )
        assert response.status_code == 200, response.text

    async def test_deleting_one_tuple_leaves_the_others_alone(self, client, caplog, ids):
        """A person is manager of two clubs and race officer of two events — four rows;
        deleting one is one row. The old set-roles endpoint rebuilt them all. Every write
        and delete is audited. Named manager of a club, they are its member too (A-8)."""
        headers = await _admin_headers(client, caplog)
        asvw, byc = ids.club("asvw"), ids.club("byc")
        act_1, act_3 = ids.event("dsbl-1-2026-act-1"), ids.event("dsbl-1-2026-act-3")
        user_id = await make_user("vier@example.org", Role.TEAM_MANAGER, club_id=asvw)
        await _write(client, headers, "vier@example.org", "manager", f"club:{byc}")
        await _write(client, headers, "vier@example.org", "race_officer", f"event:{act_1}")
        gone = await _write(client, headers, "vier@example.org", "race_officer", f"event:{act_3}")

        response = await client.delete(f"/api/auth/tuples/{gone['id']}", headers=headers)
        assert response.status_code == 204, response.text
        user = (await client.get(f"/api/auth/users/{user_id}", headers=headers)).json()
        assert sorted(user["roles"]) == [Role.RACE_OFFICER, Role.TEAM_MANAGER]
        assert sorted((t["relation"], t["object"]) for t in user["tuples"]) == sorted(
            [
                ("manager", f"club:{byc}"),
                ("member", f"club:{byc}"),
                ("manager", f"club:{asvw}"),
                ("race_officer", f"event:{act_1}"),
            ]
        )

        async with SessionLocal() as session:
            rows = (
                (
                    await session.execute(
                        select(AuditLog)
                        .where(AuditLog.entity_type == "user", AuditLog.entity_id == user_id)
                        .order_by(AuditLog.id)
                    )
                )
                .scalars()
                .all()
            )
        assert [(r.action, r.payload["relation"], r.payload["object_id"]) for r in rows] == [
            ("grant", "manager", byc),
            ("grant", "race_officer", act_1),
            ("grant", "race_officer", act_3),
            ("revoke", "race_officer", act_3),
        ]


class TestOrganizers:
    """Story Z-2: `manager` is the organizer relation — of a club, a series or an event.
    The manager runs the setup and names the event's people; the host club's admin is
    the club's own event's manager without a second tuple — its team manager is not (review 4.1)."""

    async def test_an_event_manager_runs_the_setup_but_not_the_races(self, client, caplog, ids):
        headers = await _admin_headers(client, caplog)
        event_id = ids.event("dsbl-1-2026-act-3")
        await make_user("orga@example.org")
        await _write(client, headers, "orga@example.org", "manager", f"event:{event_id}")
        orga = await _headers(client, caplog, "orga@example.org")

        patched = await client.patch(
            f"/api/admin/events/{event_id}", headers=orga, json={"title": "Act 3 Friedrichshafen"}
        )
        assert patched.status_code == 200, patched.text
        assert (
            await client.get(f"/api/admin/events/{event_id}/races", headers=orga)
        ).status_code == 403
        assert (
            await client.get(f"/api/admin/events/{event_id}/readiness", headers=orga)
        ).status_code == 200
        me = (await client.get("/api/auth/me", headers=orga)).json()
        assert me["roles"] == [Role.EVENT_MANAGER]

    async def test_the_host_clubs_admin_is_the_events_admin_and_names_its_people(
        self, client, caplog, ids
    ):
        """No second tuple needed: `admin from own_club` makes a club's admin the admin
        of the club's own events — setup and people alike — but nothing elsewhere."""
        headers = await _admin_headers(client, caplog)
        host = ids.club("asvw")
        created = await client.post(
            "/api/admin/events",
            headers=headers,
            json={"title": "Z-2 club regatta", "host_club_id": host},
        )
        assert created.status_code == 201, created.text
        event_id = created.json()["id"]
        await make_user("asvw-orga@example.org", Role.CLUB_ADMIN, club_id=host)
        await make_user("asvw-wl@example.org")
        orga = await _headers(client, caplog, "asvw-orga@example.org")

        patched = await client.patch(
            f"/api/admin/events/{event_id}",
            headers=orga,
            json={"title": "Z-2 club regatta, day 1"},
        )
        assert patched.status_code == 200, patched.text

        written = await _write(
            client, orga, "asvw-wl@example.org", "race_officer", f"event:{event_id}"
        )
        listed = await client.get(f"/api/auth/tuples?object=event:{event_id}", headers=orga)
        assert listed.status_code == 200, listed.text
        assert [(t["user"], t["relation"]) for t in listed.json()] == [
            ("asvw-wl@example.org", "race_officer")
        ]
        officer = await _headers(client, caplog, "asvw-wl@example.org")
        assert (
            await client.get(f"/api/admin/events/{event_id}/races", headers=officer)
        ).status_code == 200

        foreign = ids.event("dsbl-1-2026-act-1")
        refused = await client.post(
            "/api/auth/tuples",
            headers=orga,
            json={
                "user": "asvw-wl@example.org",
                "relation": "race_officer",
                "object": f"event:{foreign}",
            },
        )
        assert refused.status_code == 403
        assert _problem_code(refused) == "tuple-forbidden"
        assert (
            await client.get(f"/api/auth/tuples?object=event:{foreign}", headers=orga)
        ).status_code == 403

        deleted = await client.delete(f"/api/auth/tuples/{written['id']}", headers=orga)
        assert deleted.status_code == 204, deleted.text

    async def test_a_clubs_admin_names_anyone_its_manager_nobody(self, client, caplog, ids):
        """On the club itself its admin writes tuples — an organizer for someone outside
        the club is an invitation (Story A-8, REVIEW_2027-01 B.1). The manager decides
        who sails, not who belongs, so they cannot write here at all."""
        headers = await _admin_headers(client, caplog)
        club = ids.club("byc")
        await make_user("byc-orga@example.org", Role.CLUB_ADMIN, club_id=club)
        await make_user("byc-sport@example.org", Role.TEAM_MANAGER, club_id=club)
        await make_user("stranger@example.org")
        orga = await _headers(client, caplog, "byc-orga@example.org")
        sport = await _headers(client, caplog, "byc-sport@example.org")
        body = {
            "user": "stranger@example.org",
            "relation": "manager",
            "object": f"club:{club}",
        }

        refused = await client.post("/api/auth/tuples", headers=sport, json=body)
        assert refused.status_code == 403, refused.text
        assert _problem_code(refused) == "tuple-forbidden"

        written = await client.post("/api/auth/tuples", headers=orga, json=body)
        assert written.status_code == 202, written.text
        assert (written.json()["kind"], written.json()["relation"]) == ("invited", "manager")

        model = (await client.get("/api/auth/model", headers=headers)).json()
        by_type = {entry["type"]: entry["relations"] for entry in model["types"]}
        # A club's `member` is a membership, not a tuple (#40): nobody writes it here.
        assert by_type["club"] == ["admin", "manager", "treasurer"]
        me = (await client.get("/api/auth/me", headers=orga)).json()
        assert sorted(me["roles"]) == [Role.CLUB_ADMIN, Role.TEAM_MANAGER]
        # The stranger declines; the seeded club is left as it was.
        stranger = await _headers(client, caplog, "stranger@example.org")
        declined = await client.delete(f"/api/me/memberships/{club}", headers=stranger)
        assert declined.status_code == 204, declined.text

    async def test_an_event_manager_sets_up_but_its_admin_names_the_people(
        self, client, caplog, ids
    ):
        headers = await _admin_headers(client, caplog)
        event_id = ids.event("dsbl-1-2026-act-3")
        await make_user("ev-manager@example.org")
        await make_user("ev-admin@example.org")
        await make_user("ev-jury@example.org")
        await _write(client, headers, "ev-manager@example.org", "manager", f"event:{event_id}")
        await _write(client, headers, "ev-admin@example.org", "admin", f"event:{event_id}")
        manager = await _headers(client, caplog, "ev-manager@example.org")
        admin = await _headers(client, caplog, "ev-admin@example.org")

        body = {"user": "ev-jury@example.org", "relation": "jury", "object": f"event:{event_id}"}
        refused = await client.post("/api/auth/tuples", headers=manager, json=body)
        assert refused.status_code == 403, refused.text
        written = await client.post("/api/auth/tuples", headers=admin, json=body)
        assert written.status_code == 201, written.text
        # The event's admin is everything within it: setup and results as well.
        assert (
            await client.get(f"/api/admin/events/{event_id}/races", headers=admin)
        ).status_code == 200
        me = (await client.get("/api/auth/me", headers=admin)).json()
        assert me["roles"] == [Role.EVENT_MANAGER]
        await client.delete(f"/api/auth/tuples/{written.json()['id']}", headers=admin)

    async def test_a_series_manager_sets_clubs_and_events_a_series_admin_everything(
        self, client, caplog, ids
    ):
        headers = await _admin_headers(client, caplog)
        series_id = ids.series("scl-2026")
        await make_user("scl-manager@example.org")
        await make_user("scl-admin@example.org")
        await _write(client, headers, "scl-manager@example.org", "manager", f"series:{series_id}")
        await _write(client, headers, "scl-admin@example.org", "admin", f"series:{series_id}")
        manager = await _headers(client, caplog, "scl-manager@example.org")
        admin = await _headers(client, caplog, "scl-admin@example.org")

        # The manager: this series' participants and events, and only this series.
        clubs = (await client.get(f"/api/admin/series/{series_id}", headers=headers)).status_code
        assert clubs in (200, 405)
        listed = await all_items(client, "/api/admin/series", headers=manager)
        assert [entry["id"] for entry in listed] == [series_id]
        patched = await client.patch(
            f"/api/admin/series/{series_id}", headers=manager, json={"squad_max": 12}
        )
        assert patched.status_code == 200, patched.text
        other = ids.series("dsbl-1-2026")
        assert (
            await client.patch(
                f"/api/admin/series/{other}", headers=manager, json={"squad_max": 12}
            )
        ).status_code == 403
        created = await client.post(
            "/api/admin/events",
            headers=manager,
            json={"title": "Z-2 cup act", "series": series_id},
        )
        assert created.status_code == 201, created.text
        event_id = created.json()["id"]
        assert (
            await client.post(
                "/api/admin/series", headers=manager, json={"name": "x", "short_name": "x"}
            )
        ).status_code == 403

        # The series' admin names the series' and its events' people, and runs races.
        assert (
            await client.get(f"/api/auth/tuples?object=series:{series_id}", headers=manager)
        ).status_code == 403
        assert (
            await client.get(f"/api/auth/tuples?object=series:{series_id}", headers=admin)
        ).status_code == 200
        assert (
            await client.get(f"/api/admin/events/{event_id}/races", headers=admin)
        ).status_code == 200
        assert (
            await client.get(f"/api/admin/events/{event_id}/races", headers=manager)
        ).status_code == 403
        me = (await client.get("/api/auth/me", headers=admin)).json()
        assert me["roles"] == [Role.SERIES_MANAGER]
