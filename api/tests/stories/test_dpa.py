"""User story V-17: a club accepts the data processing agreement before working with its
people here — the club's admin, once per version, confirming they may sign for it.

Every test works on a fresh club whose admin is made with ``dpa_accepted=False``: the
helpers accept it for every other story's club.
"""

from uuid import uuid4

from app.db import SessionLocal
from app.models import Club
from app.models.auth import Grant, Relation, Role
from app.services.dpa import DPA_VERSION
from tests.accounts import account
from tests.stories.test_login_and_roles import (
    _admin_headers,
    _headers,
    _problem_code,
    make_user,
)


async def _club() -> int:
    async with SessionLocal() as session:
        club = Club(slug=f"dpa-{uuid4().hex[:8]}", name="Segelclub Vertrag", short_name="SCV")
        session.add(club)
        await session.commit()
        return club.id


async def _admin(client, caplog, club: int) -> dict[str, str]:
    email = f"board-{uuid4().hex[:6]}@example.com"
    await make_user(email, Role.CLUB_ADMIN, club_id=club, dpa_accepted=False)
    return await _headers(client, caplog, email)


async def _add_member(client, headers, club: int):
    email = f"m-{uuid4().hex[:6]}@example.com"
    await make_user(email)
    return await client.post(f"/api/clubs/{club}/members", headers=headers, json={"email": email})


class TestDpa:
    async def test_the_club_side_waits_for_the_agreement(self, client, caplog):
        """V-17: adding a member is `dpa-required` until the club's admin accepted; then
        it works, and the club's status says who accepted which version."""
        club = await _club()
        board = await _admin(client, caplog, club)

        refused = await _add_member(client, board, club)
        assert refused.status_code == 409, refused.text
        assert _problem_code(refused) == "dpa-required"
        assert refused.json()["club_id"] == club

        status = (await client.get(f"/api/clubs/{club}/dpa", headers=board)).json()
        assert status == {
            "version": DPA_VERSION,
            "accepted": False,
            "accepted_at": None,
            "accepted_by_name": None,
        }

        accepted = await client.post(
            f"/api/clubs/{club}/dpa",
            headers=board,
            json={"version": DPA_VERSION, "authorized": True},
        )
        assert accepted.status_code == 201, accepted.text
        assert accepted.json()["accepted"] is True
        assert accepted.json()["accepted_by_name"]

        assert (await _add_member(client, board, club)).status_code == 201

    async def test_accepting_needs_the_authority_and_the_current_version(self, client, caplog):
        """V-17: without confirming the authority to sign, or for an older version, the
        agreement is not accepted."""
        club = await _club()
        board = await _admin(client, caplog, club)
        url = f"/api/clubs/{club}/dpa"

        unconfirmed = await client.post(
            url, headers=board, json={"version": DPA_VERSION, "authorized": False}
        )
        assert unconfirmed.status_code == 422
        assert _problem_code(unconfirmed) == "dpa-authority-unconfirmed"

        outdated = await client.post(
            url, headers=board, json={"version": "1999-01-01", "authorized": True}
        )
        assert outdated.status_code == 409
        assert _problem_code(outdated) == "dpa-version-outdated"

        assert (await client.get(url, headers=board)).json()["accepted"] is False

    async def test_only_the_clubs_admin_accepts(self, client, caplog):
        """V-17: the club's team manager reads the status but cannot sign."""
        club = await _club()
        email = f"tm-{uuid4().hex[:6]}@example.com"
        await make_user(email, Role.TEAM_MANAGER, club_id=club, dpa_accepted=False)
        manager = await _headers(client, caplog, email)

        assert (await client.get(f"/api/clubs/{club}/dpa", headers=manager)).status_code == 200
        refused = await client.post(
            f"/api/clubs/{club}/dpa",
            headers=manager,
            json={"version": DPA_VERSION, "authorized": True},
        )
        assert refused.status_code == 403
        assert _problem_code(refused) == "dpa-forbidden"

    async def test_the_league_office_is_not_held_up(self, client, caplog):
        """V-17: the site's admin acts for the association, not the club — no agreement
        needed to add someone to a club that has none."""
        club = await _club()
        office = await _admin_headers(client, caplog)
        assert (await _add_member(client, office, club)).status_code == 201


class TestDpaMoneyAndEvents:
    """V-17: claims, the club's money and the club's own events wait on the agreement too."""

    async def test_a_claim_does_not_reach_a_club_without_the_agreement(self, client, caplog):
        """A member drafts a claim on the club; submitting it is `dpa-required`."""
        club = await _club()
        email = f"member-{uuid4().hex[:6]}@example.com"
        await account(email, Grant(relation=Relation.MEMBER, club_id=club))
        member = await _headers(client, caplog, email)
        draft = await client.post(
            "/api/claims", headers=member, json={"title": "Fahrt", "club_id": club}
        )
        assert draft.status_code == 201, draft.text

        submitted = await client.post(f"/api/claims/{draft.json()['id']}/submit", headers=member)
        assert submitted.status_code == 409, submitted.text
        assert _problem_code(submitted) == "dpa-required"

    async def test_the_treasurer_saves_no_account_without_the_agreement(self, client, caplog):
        club = await _club()
        email = f"cash-{uuid4().hex[:6]}@example.com"
        await account(email, Grant(relation=Relation.TREASURER, club_id=club), dpa_accepted=False)
        treasurer = await _headers(client, caplog, email)
        saved = await client.put(
            f"/api/clubs/{club}/bank-account",
            headers=treasurer,
            json={"holder": "Segelclub Vertrag", "iban": "DE89370400440532013000"},
        )
        assert saved.status_code == 409, saved.text
        assert _problem_code(saved) == "dpa-required"

    async def test_a_club_hosts_no_event_of_its_own_without_the_agreement(self, client, caplog):
        club = await _club()
        email = f"host-{uuid4().hex[:6]}@example.com"
        await make_user(email, Role.CLUB_ADMIN, club_id=club, dpa_accepted=False)
        manager = await _headers(client, caplog, email)
        created = await client.post(
            "/api/admin/events",
            headers=manager,
            json={"title": "Vereinsregatta", "host_club_id": club},
        )
        assert created.status_code == 409, created.text
        assert _problem_code(created) == "dpa-required"


class TestDpaThroughTheActingClub:
    """Review 5.6: the gate asked whether *any* of the person's clubs had accepted — so a
    club that never did worked on a member it shares with one that had. It now asks the
    club the organizer acts through, on every way a club works on one of its people."""

    async def _shared_member(self, client, caplog):
        from tests.accounts import accept_dpa

        accepted, never = await _club(), await _club()
        await accept_dpa(accepted)
        email = f"shared-{uuid4().hex[:6]}@example.com"
        await account(
            email,
            Grant(relation=Relation.MEMBER, club_id=accepted),
            Grant(relation=Relation.MEMBER, club_id=never),
        )
        async with SessionLocal() as session:
            from sqlalchemy import select

            from app.models import Person

            person = (
                await session.execute(select(Person).where(Person.email == email))
            ).scalar_one()
        organizer = f"tm-{uuid4().hex[:6]}@example.com"
        await account(
            organizer, Grant(relation=Relation.MANAGER, club_id=never), dpa_accepted=False
        )
        return person.id, await _headers(client, caplog, organizer)

    async def test_changing_a_shared_member_waits_for_the_acting_clubs_agreement(
        self, client, caplog
    ):
        person, organizer = await self._shared_member(client, caplog)

        response = await client.patch(
            f"/api/admin/people/{person}", headers=organizer, json={"first_name": "Changed"}
        )

        assert _problem_code(response) == "dpa-required"

    async def test_linking_a_parent_waits_for_it_too(self, client, caplog):
        person, organizer = await self._shared_member(client, caplog)
        parent = f"parent-{uuid4().hex[:6]}@example.com"
        await account(parent)

        response = await client.post(
            f"/api/people/{person}/guardians", headers=organizer, json={"email": parent}
        )

        assert _problem_code(response) == "dpa-required"


class TestDpaForTheWholeClubSide:
    """V-17 (2026-12-01, "die Sperre soll weiter gehen"): not only the club's people wait
    for the agreement — everything the club's side does for the club does."""

    async def test_naming_an_organizer_waits_for_it(self, client, caplog):
        club = await _club()
        board = await _admin(client, caplog, club)
        email = f"tm-{uuid4().hex[:6]}@example.com"
        await make_user(email)
        refused = await client.post(
            "/api/auth/tuples",
            headers=board,
            json={"user": email, "relation": "manager", "object": f"club:{club}"},
        )
        assert refused.status_code == 409, refused.text
        assert _problem_code(refused) == "dpa-required"
        # The league office names the club's first admin before any agreement exists.
        office = await _admin_headers(client, caplog)
        written = await client.post(
            "/api/auth/tuples",
            headers=office,
            json={"user": email, "relation": "manager", "object": f"club:{club}"},
        )
        assert written.status_code == 201, written.text

    async def test_applying_waits_for_it(self, client, caplog, ids):
        club = await _club()
        board = await _admin(client, caplog, club)
        refused = await client.post(
            "/api/applications",
            headers=board,
            json={"club_id": club, "series_id": ids.series("junioren-2026")},
        )
        assert refused.status_code == 409, refused.text
        assert _problem_code(refused) == "dpa-required"

    async def test_the_crest_waits_for_it(self, client, caplog):
        club = await _club()
        board = await _admin(client, caplog, club)
        refused = await client.delete(f"/api/admin/clubs/{club}/logo", headers=board)
        assert refused.status_code == 409, refused.text
        assert _problem_code(refused) == "dpa-required"
