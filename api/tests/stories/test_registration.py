"""User story Z-4: register yourself.

Registration creates an account and verifies the email address. It does not make anyone
a club member — that is the club admin's `member` tuple (Story Z-5,
`test_club_members.py`).
"""

import logging

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Club
from app.models.auth import User
from tests.stories.test_login_and_roles import make_user

# A date of birth, which registration asks for (Story Z-4, since 2026-12-01).
BORN = "1990-05-17"

# A fixed club from the seed. Deliberately not the first: the club-page stories test that one,
# and these tests modify the membership list.
CLUB_SLUG = "fsc"


async def club_id(slug: str = CLUB_SLUG) -> int:
    async with SessionLocal() as session:
        return (await session.execute(select(Club.id).where(Club.slug == slug))).scalar_one()


async def account(email: str) -> User | None:
    async with SessionLocal() as session:
        return (await session.execute(select(User).where(User.email == email))).scalar_one_or_none()


def _names(name: str) -> dict[str, str]:
    """First and last name, asked apart (Story Z-4) — "Bea Bestätigt" as the two."""
    first, _, last = name.partition(" ")
    return {"first_name": first, "last_name": last or first}


async def register(client, caplog, email: str, name: str) -> str:
    """Registers and immediately redeems the confirmation code. Returns the token."""
    with caplog.at_level(logging.WARNING, logger="app.mail"):
        response = await client.post(
            "/api/auth/register", json={"email": email, **_names(name), "birth_date": BORN}
        )
    assert response.status_code == 202, response.text

    code = caplog.records[-1].args[-1]
    eingeloest = await client.post("/api/auth/email/verify", json={"email": email, "code": code})
    assert eingeloest.status_code == 200, eingeloest.text
    return eingeloest.json()["access_token"]


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


class TestRegistering:
    """As a sailor, I want to create an account myself."""

    async def test_first_and_last_name_are_asked_apart(self, client, caplog):
        """Z-4 (2026-12-01): a last name of two words stays the last name — one field split
        at its last space made "Svea Segler ABC" first name "Svea Segler"."""
        from app.models import Person

        with caplog.at_level(logging.WARNING, logger="app.mail"):
            response = await client.post(
                "/api/auth/register",
                json={
                    "email": "svea@example.com",
                    "first_name": "Svea",
                    "last_name": "Segler ABC",
                    "birth_date": BORN,
                },
            )
        assert response.status_code == 202, response.text
        user = await account("svea@example.com")
        assert user.display_name == "Svea Segler ABC"
        async with SessionLocal() as session:
            person = (
                await session.execute(select(Person).where(Person.user_id == user.id))
            ).scalar_one()
        assert (person.first_name, person.last_name) == ("Svea", "Segler ABC")

    async def test_the_date_of_birth_is_asked_and_kept(self, client, caplog):
        """Z-4: name, address and date of birth — the date on the account's own person."""
        from datetime import date

        from app.models import Person

        await register(client, caplog, "geboren@example.com", "Gabi Geboren")
        user = await account("geboren@example.com")
        async with SessionLocal() as session:
            person = (
                await session.execute(select(Person).where(Person.user_id == user.id))
            ).scalar_one()
        assert person.birth_date == date(1990, 5, 17)

    async def test_no_account_without_a_date_of_birth(self, client):
        response = await client.post(
            "/api/auth/register",
            json={"email": "ohne.datum@example.com", "first_name": "Ohne", "last_name": "Datum"},
        )
        assert response.status_code == 422, response.text
        assert await account("ohne.datum@example.com") is None

    async def test_an_impossible_date_of_birth_is_refused(self, client):
        """Tomorrow, or more than 120 years back — a typo, not a person."""
        from datetime import date, timedelta

        for born in [(date.today() + timedelta(days=1)).isoformat(), "1890-01-01"]:
            response = await client.post(
                "/api/auth/register",
                json={
                    "email": "unmoeglich@example.com",
                    "first_name": "Un",
                    "last_name": "Möglich",
                    "birth_date": born,
                },
            )
            assert response.status_code == 400, response.text
            assert response.json()["type"] == "/errors/registration-birth-date-invalid"
        assert await account("unmoeglich@example.com") is None

    async def test_the_code_proves_the_address(self, client, caplog):
        """With the code, the address is verified."""
        token = await register(client, caplog, "bestaetigt@example.com", "Bea Bestätigt")

        ich = (await client.get("/api/auth/me", headers=auth_headers(token))).json()
        assert ich["email_verified"] is True
        assert ich["roles"] == []
        assert ich["tuples"] == []

    async def test_a_known_address_gives_nothing_away(self, client, caplog):
        """A known address doesn't reveal itself — else we could enumerate accounts
        via registration — and registering overwrites no existing account. A new address
        is only claimed until confirmed: anyone could type someone else's."""
        await make_user("schon.da@example.com")

        with caplog.at_level(logging.WARNING, logger="app.mail"):
            bekannt = await client.post(
                "/api/auth/register",
                json={
                    "email": "schon.da@example.com",
                    "first_name": "Je",
                    "last_name": "Mand",
                    "birth_date": BORN,
                },
            )
            unbekannt = await client.post(
                "/api/auth/register",
                json={
                    "email": "noch.nicht.da@example.com",
                    "first_name": "Je",
                    "last_name": "Mand",
                    "birth_date": BORN,
                },
            )

        assert bekannt.status_code == unbekannt.status_code == 202
        assert bekannt.json() == unbekannt.json()

        bestand = await account("schon.da@example.com")
        assert bestand is not None
        assert bestand.display_name == "schon.da"
        async with SessionLocal() as session:
            from app.models import Person

            kept = (
                await session.execute(select(Person.birth_date).where(Person.user_id == bestand.id))
            ).scalar_one()
        assert kept is None, "registering again overwrites no date of birth"
        neu = await account("noch.nicht.da@example.com")
        assert neu is not None
        assert neu.email_verified is False
