"""User story A-17: the site's admin takes effect only once its holder accepted the
confidentiality undertaking in force (issue #84).

Every test makes its site admin with ``confidentiality_accepted=False``; `tests/accounts.py`
accepts it for every other story's admin.
"""

from datetime import UTC, datetime
from uuid import uuid4

from app.config import settings
from app.db import SessionLocal
from app.models.auth import CONFIDENTIALITY_VERSION, ConfidentialityUndertaking, Grant, Relation
from tests.accounts import account
from tests.stories.test_login_and_roles import _headers, _problem_code, login_as, make_user
from tests.stories.test_reimbursements import world

URL = "/api/me/confidentiality"


def _tag() -> str:
    return uuid4().hex[:6]


async def _unbound(client, caplog) -> tuple[int, dict[str, str]]:
    """A site admin who has not accepted yet."""
    email = f"a17-{_tag()}@example.com"
    user_id = await account(email, Grant(relation=Relation.ADMIN), confidentiality_accepted=False)
    return user_id, await _headers(client, caplog, email)


async def _accept(client, headers) -> None:
    response = await client.post(URL, headers=headers, json={"version": CONFIDENTIALITY_VERSION})
    assert response.status_code == 201, response.text


def _club_routes(club: int) -> list[str]:
    """A club's members, its waivers, its claims, its tuples — what the site's admin reaches."""
    return [
        f"/api/clubs/{club}/members",
        f"/api/clubs/{club}/waivers",
        f"/api/clubs/{club}/claims.xlsx",
        f"/api/auth/tuples?object=club:{club}",
    ]


class TestTheRoleWaits:
    async def test_an_unbound_admin_is_refused_until_accepting(self, client, caplog):
        """A-17: without the undertaking, the site's admin reaches no club's members,
        waivers, claims or tuples — `confidentiality-required` where the route asks the
        model; after accepting, every one answers."""
        w = await world()
        _, admin = await _unbound(client, caplog)

        for path in _club_routes(w.club):
            refused = await client.get(path, headers=admin)
            assert refused.status_code == 403, f"{path}: {refused.status_code} {refused.text}"
        tuples = await client.get(_club_routes(w.club)[-1], headers=admin)
        assert _problem_code(tuples) == "confidentiality-required"

        await _accept(client, admin)
        for path in _club_routes(w.club):
            allowed = await client.get(path, headers=admin)
            assert allowed.status_code == 200, f"{path}: {allowed.status_code} {allowed.text}"

    async def test_without_the_role_the_account_works_as_before(self, client, caplog):
        """A-17: the account signs in, and its own data and other relations stay its own."""
        w = await world()
        email = f"a17-own-{_tag()}@example.com"
        await account(
            email,
            Grant(relation=Relation.ADMIN),
            Grant(relation=Relation.TREASURER, club_id=w.club),
            confidentiality_accepted=False,
        )
        headers = await _headers(client, caplog, email)
        assert (await client.get("/api/people/me", headers=headers)).status_code == 200
        # The club's treasurer still reads the club's claims — a relation of its own.
        own = await client.get(f"/api/clubs/{w.club}/claims.xlsx", headers=headers)
        assert own.status_code == 200, own.text
        # …but not the other club's, which only the site's admin would reach.
        other = await client.get(f"/api/clubs/{w.other_club}/claims.xlsx", headers=headers)
        assert other.status_code == 403

    async def test_a_new_version_asks_again(self, client, caplog):
        """A-17: an acceptance of an older version binds to nothing."""
        w = await world()
        user_id, admin = await _unbound(client, caplog)
        async with SessionLocal() as session:
            session.add(
                ConfidentialityUndertaking(
                    user_id=user_id, version="2000-01-01", accepted_at=datetime.now(UTC)
                )
            )
            await session.commit()
        refused = await client.get(f"/api/auth/tuples?object=club:{w.club}", headers=admin)
        assert refused.status_code == 403
        assert _problem_code(refused) == "confidentiality-required"
        status = (await client.get(URL, headers=admin)).json()
        assert status["required"] is True and status["accepted"] is False


class TestAccepting:
    async def test_the_status_and_accepting(self, client, caplog):
        """A-17: the version in force, whether and when it was accepted; accepting twice
        changes nothing; an older version is `confidentiality-version-outdated`."""
        _, admin = await _unbound(client, caplog)
        status = (await client.get(URL, headers=admin)).json()
        assert status == {
            "version": CONFIDENTIALITY_VERSION,
            "required": True,
            "accepted": False,
            "accepted_at": None,
        }

        outdated = await client.post(URL, headers=admin, json={"version": "1999-01-01"})
        assert outdated.status_code == 409
        assert _problem_code(outdated) == "confidentiality-version-outdated"

        await _accept(client, admin)
        await _accept(client, admin)
        status = (await client.get(URL, headers=admin)).json()
        assert status["accepted"] is True and status["accepted_at"]

    async def test_only_the_holder_of_the_tuple_accepts(self, client, caplog):
        """A-17: someone without the site's admin has nothing to accept."""
        email = f"a17-plain-{_tag()}@example.com"
        await account(email)
        plain = await _headers(client, caplog, email)
        status = (await client.get(URL, headers=plain)).json()
        assert status["required"] is False and status["accepted"] is False
        refused = await client.post(URL, headers=plain, json={"version": CONFIDENTIALITY_VERSION})
        assert refused.status_code == 403
        assert _problem_code(refused) == "confidentiality-forbidden"


class TestTheToDo:
    async def test_the_to_do_appears_and_disappears(self, client, caplog):
        """A-17: *Me* carries `confidentiality_missing`, leading to *Account*; the league
        office and the summary role `admin` wait for the acceptance too."""
        _, admin = await _unbound(client, caplog)

        before = (await client.get("/api/me/contexts", headers=admin)).json()
        need = next(n for n in before["me"]["needs"] if n["code"] == "confidentiality_missing")
        assert need["section"] == "account"
        assert ("confidentiality_missing", "me") in [
            (t["code"], t["context"]["kind"]) for t in before["todos"]
        ]
        assert before["office"] is None
        assert "admin" not in (await client.get("/api/auth/me", headers=admin)).json()["roles"]

        await _accept(client, admin)
        after = (await client.get("/api/me/contexts", headers=admin)).json()
        assert "confidentiality_missing" not in [n["code"] for n in after["me"]["needs"]]
        assert after["office"]["relations"] == ["admin"]
        assert "admin" in (await client.get("/api/auth/me", headers=admin)).json()["roles"]

    async def test_a_bootstrap_admin_is_asked_too(self, client, caplog, monkeypatch):
        """A-17: an address in `SBL_ADMIN_EMAILS` gets the tuple on sign-in and the to-do
        with it — the bootstrap grants the role, not the undertaking."""
        email = f"a17-boot-{_tag()}@example.org"
        monkeypatch.setattr(settings, "admin_emails", [email])
        await make_user(email)
        headers = {"Authorization": f"Bearer {await login_as(client, email, caplog)}"}
        body = (await client.get("/api/me/contexts", headers=headers)).json()
        assert "confidentiality_missing" in [n["code"] for n in body["me"]["needs"]]
        assert (await client.get(URL, headers=headers)).json()["required"] is True
