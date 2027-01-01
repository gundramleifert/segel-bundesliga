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
        code = caplog.records[-1].args[-1]
        verified = await client.post(
            "/api/auth/email/verify", json={"email": "svea@example.com", "code": code}
        )
        assert verified.status_code == 200, verified.text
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
        # A new address is only claimed: no account until the code is redeemed (B.5).
        assert await account("noch.nicht.da@example.com") is None

    async def test_nothing_is_kept_before_the_address_is_confirmed(self, client, caplog):
        """Z-4: until the code is redeemed there is no account and no person — the name
        and the date of birth wait with the code, and go with it when it is deleted
        (B-9). Redeemed, they are the new account's."""
        from datetime import date, timedelta

        from app.models import Person
        from app.models.auth import LoginCode
        from app.services import retention

        email = "wartet@example.com"
        with caplog.at_level(logging.WARNING, logger="app.mail"):
            response = await client.post(
                "/api/auth/register",
                json={
                    "email": email,
                    "first_name": "Wim",
                    "last_name": "Wartet",
                    "birth_date": BORN,
                },
            )
        assert response.status_code == 202, response.text
        assert await account(email) is None
        async with SessionLocal() as session:
            people = (
                (await session.execute(select(Person).where(Person.last_name == "Wartet")))
                .scalars()
                .all()
            )
        assert people == []

        code = caplog.records[-1].args[-1]
        verified = await client.post("/api/auth/email/verify", json={"email": email, "code": code})
        assert verified.status_code == 200, verified.text
        user = await account(email)
        async with SessionLocal() as session:
            person = (
                await session.execute(select(Person).where(Person.user_id == user.id))
            ).scalar_one()
        assert (user.display_name, person.first_name, person.last_name, person.birth_date) == (
            "Wim Wartet",
            "Wim",
            "Wartet",
            date(1990, 5, 17),
        )

        # One never confirmed: its code, name and date of birth go 7 days after it expired.
        lapsed = "nie.bestaetigt@example.com"
        await client.post(
            "/api/auth/register",
            json={"email": lapsed, "first_name": "Nie", "last_name": "Da", "birth_date": BORN},
        )
        async with SessionLocal() as session:
            for row in (
                await session.execute(select(LoginCode).where(LoginCode.email == lapsed))
            ).scalars():
                row.expires_at -= timedelta(days=8)
            await session.commit()
            await retention.purge(session)
            await session.commit()
            left = (
                (await session.execute(select(LoginCode).where(LoginCode.email == lapsed)))
                .scalars()
                .all()
            )
        assert left == []
        assert await account(lapsed) is None

    async def test_a_club_that_enters_the_address_meanwhile_keeps_its_record(self, client, caplog):
        """Z-4: registering overwrites nothing — also when the club entered the person
        between the registration and the code: the club's name and date stay."""
        from app.models import Person
        from app.services import people

        email = "dazwischen@example.com"
        with caplog.at_level(logging.WARNING, logger="app.mail"):
            await client.post(
                "/api/auth/register",
                json={
                    "email": email,
                    "first_name": "Falsch",
                    "last_name": "Name",
                    "birth_date": BORN,
                },
            )
        code = caplog.records[-1].args[-1]
        async with SessionLocal() as session:
            await people.new_person(session, first_name="Richtig", last_name="Name", email=email)
            await session.commit()

        verified = await client.post("/api/auth/email/verify", json={"email": email, "code": code})
        assert verified.status_code == 200, verified.text
        user = await account(email)
        async with SessionLocal() as session:
            person = (
                await session.execute(select(Person).where(Person.user_id == user.id))
            ).scalar_one()
        assert (person.first_name, person.birth_date) == ("Richtig", None)
