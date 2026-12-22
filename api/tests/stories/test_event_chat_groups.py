"""An event's chat groups and its officials' phone list (Stories VA-16, S-10, issue #72).

The groups stay on WhatsApp; the event keeps their links, each shown only to its group.
The phone number is the person's own, optional, and seen by the organizers of the events
they work at — nobody else.
"""

from __future__ import annotations

from uuid import uuid4

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Event, EventCrew, Person, Series, Team, TeamMembership
from app.models.auth import Grant, Relation, User
from tests.stories.test_login_and_roles import _headers, _problem_code
from tests.stories.test_reimbursements import login, person, world

UMPIRES = "https://chat.whatsapp.com/Umpires1"
ORGANIZATION = "https://chat.whatsapp.com/Orga2"
SAILORS = "https://chat.whatsapp.com/Sailors3"
LINKS = {"umpires": UMPIRES, "organization": ORGANIZATION, "sailors": SAILORS}


def _email(role: str) -> str:
    return f"chat-{role}-{uuid4().hex[:6]}@example.org"


async def _published(event_id: int) -> None:
    """The event and its series published: the access answer is the public event's."""
    async with SessionLocal() as session:
        event = await session.get(Event, event_id)
        event.published = True
        (await session.get(Series, event.series_id)).published = True
        await session.commit()


async def _person_id(email: str) -> int:
    async with SessionLocal() as session:
        return (
            await session.execute(
                select(Person.id).join(User, User.id == Person.user_id).where(User.email == email)
            )
        ).scalar_one()


async def _phone_of(email: str) -> str | None:
    async with SessionLocal() as session:
        return (await session.get(Person, await _person_id(email))).phone


async def _set_phone(client, headers, phone: str | None):
    return await client.patch("/api/people/me", headers=headers, json={"phone": phone})


async def _groups(client, headers, event_id: int) -> dict[str, str]:
    response = await client.get(f"/api/events/{event_id}/access", headers=headers)
    assert response.status_code == 200, response.text
    return {g["group"]: g["url"] for g in response.json()["chat_groups"]}


class TestMyPhone:
    """Story S-10: optional, entered by the person alone, removed with the account."""

    async def test_i_give_change_and_remove_my_number(self, client, caplog):
        email = _email("me")
        me = await login(client, caplog, email)
        assert (await client.get("/api/people/me", headers=me)).json()["phone"] is None

        given = await _set_phone(client, me, "  +49 171 2345678 ")
        assert given.status_code == 200, given.text
        assert given.json()["phone"] == "+49 171 2345678"
        assert (await client.get("/api/people/me", headers=me)).json()["phone"] == (
            "+49 171 2345678"
        )

        assert (await _set_phone(client, me, "")).json()["phone"] is None
        assert await _phone_of(email) is None

    async def test_a_number_is_digits(self, client, caplog):
        me = await login(client, caplog, _email("bad"))
        for wrong in ("call me", "12345", "+49 171 234567890123", "0171<script>"):
            refused = await _set_phone(client, me, wrong)
            assert refused.status_code == 422, wrong
            assert _problem_code(refused) == "phone-invalid"

    async def test_nobody_else_writes_it(self, client, caplog):
        """An admin editing the person's record cannot give them a number."""
        email = _email("other")
        await login(client, caplog, email)
        admin = await login(client, caplog, _email("admin"), Grant(relation=Relation.ADMIN))
        person_id = await _person_id(email)
        await client.patch(
            f"/api/admin/people/{person_id}", headers=admin, json={"phone": "+49 171 1111111"}
        )
        assert await _phone_of(email) is None

    async def test_ending_my_account_deletes_it(self, client, caplog):
        email = _email("leaving")
        me = await login(client, caplog, email)
        assert (await _set_phone(client, me, "0171 2345678")).status_code == 200
        person_id = await _person_id(email)
        assert (await client.delete("/api/auth/me", headers=me)).status_code in (200, 204)
        async with SessionLocal() as session:
            assert (await session.get(Person, person_id)).phone is None


class TestChatGroups:
    """Story VA-16: the organizers keep three links, each shown only to its group."""

    async def test_each_group_sees_its_own_link(self, client, caplog):
        w = await world()
        await _published(w.event)
        on_event = {"event_id": w.event}
        manager = await login(
            client, caplog, _email("mgr"), Grant(relation=Relation.MANAGER, **on_event)
        )
        jury = await login(
            client, caplog, _email("jury"), Grant(relation=Relation.JURY, **on_event)
        )
        series_jury = await login(
            client, caplog, _email("sjury"), Grant(relation=Relation.JURY, series_id=w.series)
        )
        officer = await login(
            client, caplog, _email("ro"), Grant(relation=Relation.RACE_OFFICER, **on_event)
        )
        helper = await login(
            client, caplog, _email("help"), Grant(relation=Relation.HELPER, **on_event)
        )
        team_manager = await login(
            client, caplog, _email("tm"), Grant(relation=Relation.MANAGER, club_id=w.other_club)
        )
        stranger = await login(client, caplog, _email("nobody"))
        sailor_email = _email("sailor")
        sailor = await login(client, caplog, sailor_email)
        async with SessionLocal() as session:
            entry = Team(name="Other", club_id=w.other_club, series_id=w.series, event_id=w.event)
            session.add(entry)
            await session.flush()
            session.add(
                EventCrew(
                    event_id=w.event,
                    team_id=entry.id,
                    person_id=await _person_id(sailor_email),
                    role="crew",
                )
            )
            await session.commit()

        put = await client.put(
            f"/api/admin/events/{w.event}/chat-groups", headers=manager, json=LINKS
        )
        assert put.status_code == 200, put.text

        assert await _groups(client, manager, w.event) == LINKS
        assert await _groups(client, jury, w.event) == {"umpires": UMPIRES}
        assert await _groups(client, series_jury, w.event) == {"umpires": UMPIRES}
        assert await _groups(client, officer, w.event) == {"organization": ORGANIZATION}
        assert await _groups(client, helper, w.event) == {"organization": ORGANIZATION}
        assert await _groups(client, sailor, w.event) == {"sailors": SAILORS}
        assert await _groups(client, team_manager, w.event) == {}
        assert await _groups(client, stranger, w.event) == {}
        guest = await client.get(f"/api/events/{w.event}/access")
        assert guest.json()["chat_groups"] == []

        # An empty one removes it; a group without a link is not listed.
        cleared = await client.put(
            f"/api/admin/events/{w.event}/chat-groups",
            headers=manager,
            json=LINKS | {"umpires": ""},
        )
        assert cleared.status_code == 200, cleared.text
        assert await _groups(client, jury, w.event) == {}
        assert await _groups(client, manager, w.event) == {
            "organization": ORGANIZATION,
            "sailors": SAILORS,
        }

    async def test_a_squad_entered_in_the_event_itself_sails_there(self, client, caplog):
        """An event outside a series: its entry's squad is who sails (Story V-1)."""
        w = await world()
        async with SessionLocal() as session:
            (await session.get(Event, w.own_event)).published = True
            await session.commit()
        manager = await login(
            client, caplog, _email("own"), Grant(relation=Relation.ADMIN, club_id=w.club)
        )
        email = _email("squad")
        sailor = await login(client, caplog, email)
        async with SessionLocal() as session:
            entry = Team(name="Other", club_id=w.other_club, event_id=w.own_event)
            session.add(entry)
            await session.flush()
            session.add(
                TeamMembership(team_id=entry.id, person_id=await _person_id(email), role="helm")
            )
            await session.commit()
        put = await client.put(
            f"/api/admin/events/{w.own_event}/chat-groups", headers=manager, json=LINKS
        )
        assert put.status_code == 200, put.text
        assert await _groups(client, sailor, w.own_event) == {"sailors": SAILORS}

    async def test_only_the_organizers_write_them(self, client, caplog):
        w = await world()
        on_event = {"event_id": w.event}
        for relation in (Relation.RACE_OFFICER, Relation.JURY, Relation.HELPER):
            headers = await login(client, caplog, _email("w"), Grant(relation=relation, **on_event))
            refused = await client.put(
                f"/api/admin/events/{w.event}/chat-groups", headers=headers, json=LINKS
            )
            assert refused.status_code == 403, relation

    async def test_a_link_is_an_https_address(self, client, caplog):
        w = await world()
        manager = await login(
            client, caplog, _email("mgr"), Grant(relation=Relation.MANAGER, event_id=w.event)
        )
        for wrong in ("javascript:alert(1)", "http://chat.whatsapp.com/x", "chat.whatsapp.com/x"):
            refused = await client.put(
                f"/api/admin/events/{w.event}/chat-groups",
                headers=manager,
                json={"umpires": wrong},
            )
            assert refused.status_code == 422, wrong
            assert _problem_code(refused) == "chat-link-invalid"


class TestOfficialsPhoneList:
    """Story VA-16 with S-10: the organizers see the phone numbers of the event's own
    officials; nobody else does."""

    async def test_the_organizers_see_the_officials_numbers(self, client, caplog):
        w = await world()
        on_event = {"event_id": w.event}
        jury_email, officer_email, helper_email = _email("j"), _email("ro"), _email("h")
        jury = await login(client, caplog, jury_email, Grant(relation=Relation.JURY, **on_event))
        await _set_phone(client, jury, "+49 171 1000001")
        officer = await login(
            client, caplog, officer_email, Grant(relation=Relation.RACE_OFFICER, **on_event)
        )
        await _set_phone(client, officer, "+49 171 1000002")
        await person(helper_email, Grant(relation=Relation.HELPER, **on_event))  # gave none
        series_jury = await login(
            client, caplog, _email("sj"), Grant(relation=Relation.JURY, series_id=w.series)
        )
        await _set_phone(client, series_jury, "+49 171 1000003")
        manager = await login(
            client, caplog, _email("m"), Grant(relation=Relation.MANAGER, **on_event)
        )
        await _set_phone(client, manager, "+49 171 1000004")

        listed = await client.get(f"/api/admin/events/{w.event}/officials", headers=manager)
        assert listed.status_code == 200, listed.text
        by_id = {row["person_id"]: row for row in listed.json()}
        assert set(by_id) == {
            await _person_id(jury_email),
            await _person_id(officer_email),
            await _person_id(helper_email),
        }
        assert by_id[await _person_id(jury_email)]["phone"] == "+49 171 1000001"
        assert by_id[await _person_id(jury_email)]["relations"] == ["jury"]
        assert by_id[await _person_id(officer_email)]["phone"] == "+49 171 1000002"
        assert by_id[await _person_id(helper_email)]["phone"] is None
        assert by_id[await _person_id(helper_email)]["relations"] == ["helper"]

        for outsider in (jury, officer, series_jury):
            refused = await client.get(f"/api/admin/events/{w.event}/officials", headers=outsider)
            assert refused.status_code == 403

    async def test_the_number_is_shown_nowhere_else(self, client, caplog):
        """Not on the person's own public answers, nor in the access list of the event."""
        w = await world()
        email = _email("rib")
        helper = await login(
            client, caplog, email, Grant(relation=Relation.HELPER, event_id=w.event)
        )
        await _set_phone(client, helper, "+49 171 7654321")
        admin = await login(client, caplog, _email("a"), Grant(relation=Relation.ADMIN))
        for path in (
            f"/api/auth/tuples?object=event:{w.event}",
            f"/api/admin/people?q={email.split('@')[0]}",
        ):
            response = await client.get(path, headers=admin)
            assert response.status_code == 200, response.text
            assert "7654321" not in response.text, path
        again = await _headers(client, caplog, email)
        assert "7654321" in (await client.get("/api/people/me", headers=again)).text
