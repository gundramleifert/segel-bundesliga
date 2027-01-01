"""Stories Z-1, Z-4 and Z-9: the limits on signing in hold — under requests at the same
moment too.

A failed attempt at a code or a password is counted once each, however many arrive at
once; the counter is raised in the database, never written back from what a request read.
Codes and registrations are limited per address and per client, in Postgres. The suite
runs with those limits off (`conftest.py`); the tests here switch them on.
"""

import asyncio
import logging
from contextlib import asynccontextmanager

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app import mail
from app.config import settings
from app.db import SessionLocal
from app.main import app, lifespan
from app.models.auth import LoginCode
from app.services import passwords
from tests.stories.test_login_and_roles import make_user
from tests.stories.test_password_login import (
    PASSWORD,
    credential,
    password_login,
    problem_code,
    with_password,
)


async def _request_code(client, caplog, email: str) -> str:
    with caplog.at_level(logging.WARNING, logger="app.mail"):
        response = await client.post("/api/auth/email/request", json={"email": email})
    assert response.status_code == 202, response.text
    return caplog.records[-1].args[-1]


async def _verify(client, email: str, code: str):
    return await client.post("/api/auth/email/verify", json={"email": email, "code": code})


async def _attempts(email: str) -> int:
    async with SessionLocal() as session:
        return (
            await session.execute(
                select(LoginCode.attempts)
                .where(LoginCode.email == email)
                .order_by(LoginCode.id.desc())
                .limit(1)
            )
        ).scalar_one()


class TestFailuresAtOnce:
    """Z-1, Z-9: failures sent at the same moment are each counted."""

    async def test_wrong_codes_at_once_are_each_counted(self, client, caplog):
        """Z-1: eight wrong codes at once use up the code's five attempts exactly — then
        even the right code is refused."""
        email = "lim-otp@example.com"
        await make_user(email)
        code = await _request_code(client, caplog, email)
        wrong = "000000" if code != "000000" else "111111"

        answers = await asyncio.gather(*(_verify(client, email, wrong) for _ in range(8)))

        assert all(a.status_code == 401 for a in answers), [a.text for a in answers]
        assert await _attempts(email) == 5
        assert (await _verify(client, email, code)).status_code == 401

    async def test_wrong_passwords_at_once_are_each_counted(self, client, caplog):
        """Z-9: eight wrong passwords at once count five failures and lock the account —
        none of them lost, none of them past the lock."""
        email = "lim-pw@example.com"
        await with_password(client, caplog, email)

        answers = await asyncio.gather(*(password_login(client, email, "guess") for _ in range(8)))

        assert all(a.status_code == 401 for a in answers), [a.text for a in answers]
        row = await credential(email)
        assert row is not None
        assert row.failed_attempts == 5
        assert row.locked_until is not None
        assert (await password_login(client, email, PASSWORD)).status_code == 401


def _mails_to(caplog, email: str) -> int:
    return sum(1 for r in caplog.records if r.name == "app.mail" and email in r.getMessage())


async def _ask(client, caplog, email: str):
    with caplog.at_level(logging.WARNING, logger="app.mail"):
        return await client.post("/api/auth/email/request", json={"email": email})


async def _register(client, caplog, email: str):
    with caplog.at_level(logging.WARNING, logger="app.mail"):
        return await client.post(
            "/api/auth/register",
            json={
                "email": email,
                "first_name": "Rita",
                "last_name": "Rate",
                "birth_date": "1990-05-01",
            },
        )


@pytest.fixture
def per_address(monkeypatch):
    """Three codes per address in a quarter of an hour; the client unlimited."""
    monkeypatch.setattr(settings, "sign_in_per_address_15min", 3)
    monkeypatch.setattr(settings, "sign_in_per_address_day", 10)


@pytest.fixture
def per_client(monkeypatch):
    """Three requests per client in a quarter of an hour; the address unlimited."""
    monkeypatch.setattr(settings, "sign_in_per_client_15min", 3)
    monkeypatch.setattr(settings, "sign_in_per_client_day", 10)


@asynccontextmanager
async def _from(address: str):
    """A client calling from ``address`` — each test its own, so no other test's requests
    count against it."""
    async with AsyncClient(
        transport=ASGITransport(app=app, client=(address, 4711)), base_url="http://testserver"
    ) as other:
        yield other


class TestLimits:
    """Z-1, Z-4: an address, and a client, get a few codes and registrations, then wait —
    counted in the database, so the limit holds across the API's processes."""

    async def test_an_address_gets_a_few_codes_then_waits(self, client, caplog, per_address):
        """Z-1: the fourth code for one address within the window is refused with
        `sign-in-limited` and sends nothing; another address is not affected."""
        email = "lim-addr@example.com"
        await make_user(email)
        for _ in range(3):
            assert (await _ask(client, caplog, email)).status_code == 202
        assert _mails_to(caplog, email) == 3

        refused = await _ask(client, caplog, email)

        assert refused.status_code == 429, refused.text
        assert problem_code(refused) == "sign-in-limited"
        assert _mails_to(caplog, email) == 3
        await make_user("lim-addr-other@example.com")
        assert (await _ask(client, caplog, "lim-addr-other@example.com")).status_code == 202

    async def test_an_unknown_address_is_limited_the_same(self, client, caplog, per_address):
        """Z-1: the limit counts the address, account or not — the answer tells nobody
        whether an account exists."""
        answers = [(await _ask(client, caplog, "lim-nobody@example.com")).status_code]
        answers += [(await _ask(client, caplog, "lim-nobody@example.com")).status_code]
        answers += [(await _ask(client, caplog, "lim-nobody@example.com")).status_code]
        answers += [(await _ask(client, caplog, "lim-nobody@example.com")).status_code]
        assert answers == [202, 202, 202, 429]

    async def test_registering_counts_against_the_address(self, client, caplog, per_address):
        """Z-4: a registration is a code sent — three, and the next request waits."""
        email = "lim-reg@example.com"
        for _ in range(3):
            assert (await _register(client, caplog, email)).status_code == 202
        refused = await _register(client, caplog, email)
        assert refused.status_code == 429, refused.text
        assert problem_code(refused) == "sign-in-limited"
        assert (await _ask(client, caplog, email)).status_code == 429

    async def test_a_client_gets_a_few_requests_then_waits(self, caplog, per_client):
        """Z-1, Z-4: one client asking for many addresses is refused after the limit,
        another client is not."""
        async with _from("203.0.113.7") as one:
            answers = [
                (await _ask(one, caplog, f"lim-client-{i}@example.com")).status_code
                for i in range(3)
            ]
            answers.append((await _register(one, caplog, "lim-client-r@example.com")).status_code)
        assert answers == [202, 202, 202, 429]
        async with _from("203.0.113.8") as other:
            assert (await _ask(other, caplog, "lim-client-0@example.com")).status_code == 202

    async def test_a_refused_request_hashes_and_sends_nothing(
        self, client, caplog, per_address, monkeypatch
    ):
        """Z-1: the limit is checked before any expensive work — no hash, no mail."""
        email = "lim-cheap@example.com"
        await make_user(email)
        for _ in range(3):
            await _ask(client, caplog, email)
        hashed: list[str] = []
        real = passwords.hash_secret

        async def counting(secret: str) -> str:
            hashed.append(secret)
            return await real(secret)

        monkeypatch.setattr(passwords, "hash_secret", counting)
        assert (await _ask(client, caplog, email)).status_code == 429
        assert (await _register(client, caplog, email)).status_code == 429
        assert hashed == []
        assert _mails_to(caplog, email) == 3

    async def test_requests_at_once_pass_only_up_to_the_limit(self, client, caplog, per_address):
        """Z-1: eight requests at the same moment — three get a code, five wait."""
        email = "lim-burst@example.com"
        await make_user(email)
        answers = await asyncio.gather(*(_ask(client, caplog, email) for _ in range(8)))
        assert sorted(a.status_code for a in answers) == [202] * 3 + [429] * 5
        async with SessionLocal() as session:
            codes = (
                await session.execute(select(func.count()).where(LoginCode.email == email))
            ).scalar_one()
        assert codes == 3


class TestNoMailServer:
    """Z-1: codes reach the log only in development; an installation outside it without a
    mail server does not start."""

    async def test_outside_development_no_code_reaches_the_log(self, monkeypatch, caplog):
        """Z-1: without SBL_SMTP_HOST and outside development, a mail fails — its code is
        not written to the log."""
        monkeypatch.setattr(settings, "debug", False)
        monkeypatch.setattr(settings, "smtp_host", "")
        with caplog.at_level(logging.DEBUG, logger="app.mail"), pytest.raises(mail.MailError):
            await mail.send_login_code("nolog@example.com", "424242")
        assert "424242" not in caplog.text

    async def test_outside_development_the_api_refuses_to_start(self, monkeypatch):
        """Z-1: the API does not start outside development without a mail server."""
        monkeypatch.setattr(settings, "debug", False)
        monkeypatch.setattr(settings, "smtp_host", "")
        with pytest.raises(RuntimeError, match="SBL_SMTP_HOST"):
            async with lifespan(app):
                pass

    async def test_in_development_the_code_goes_to_the_log(self, monkeypatch, caplog):
        """Z-1: in development (SBL_DEBUG, the default) the code is logged, so the site works
        without a mail server."""
        monkeypatch.setattr(settings, "debug", True)
        monkeypatch.setattr(settings, "smtp_host", "")
        with caplog.at_level(logging.WARNING, logger="app.mail"):
            await mail.send_login_code("devlog@example.com", "515151")
        assert caplog.records[-1].args[-1] == "515151"
