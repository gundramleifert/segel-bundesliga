"""Stories Z-1, Z-4 and Z-9: the limits on signing in hold — under requests at the same
moment too.

A failed attempt at a code or a password is counted once each, however many arrive at
once; the counter is raised in the database, never written back from what a request read.
"""

import asyncio
import logging

from sqlalchemy import select

from app.db import SessionLocal
from app.models.auth import LoginCode
from tests.stories.test_login_and_roles import make_user
from tests.stories.test_password_login import (
    PASSWORD,
    credential,
    password_login,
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
