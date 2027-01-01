"""How many sign-in codes and registrations an address, and a client, may ask for
(Stories Z-1, Z-4).

Checked **before** anything costly — the Argon2 hash of a code, the mail — and counted in
Postgres (``SignInAttempt``), so the limit holds across the API's processes and restarts.
The address is counted whether an account has it or not: the answer says nothing about
who has an account. Each key is taken under a transaction-level advisory lock while it is
counted, so requests arriving at once pass only up to the limit. Only what passes is
counted; a refusal costs nothing further.

A key is an HMAC of the address or the client address under the site's secret — the table
holds neither. Rows go after a day (`app/services/retention.py`).
"""

from __future__ import annotations

import hashlib
import hmac
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models.auth import SignInAttempt
from app.models.base import utcnow
from app.problems import Problem

QUARTER = timedelta(minutes=15)
DAY = timedelta(days=1)
#: The longest window — what the retention keeps.
KEPT = DAY


def _key(kind: str, value: str) -> str:
    return hmac.new(
        settings.jwt_secret.encode(), f"{kind}:{value}".encode(), hashlib.sha256
    ).hexdigest()


def _rules(kind: str) -> list[tuple[int, timedelta]]:
    quarter, day = (
        (settings.sign_in_per_address_15min, settings.sign_in_per_address_day)
        if kind == "address"
        else (settings.sign_in_per_client_15min, settings.sign_in_per_client_day)
    )
    return [(limit, window) for limit, window in ((quarter, QUARTER), (day, DAY)) if limit > 0]


async def _within(
    session: AsyncSession, key: str, rules: list[tuple[int, timedelta]], now: datetime
) -> tuple[int, timedelta] | None:
    """Locks ``key`` for the transaction and counts it against ``rules`` — the first rule
    it has used up, or ``None``."""
    await session.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(key, 0))))
    for limit, window in rules:
        used = (
            await session.execute(
                select(func.count()).where(
                    SignInAttempt.key == key, SignInAttempt.created_at > now - window
                )
            )
        ).scalar_one()
        if used >= limit:
            return limit, window
    return None


async def take(session: AsyncSession, kind: str, value: str, limit: int, window: timedelta) -> bool:
    """One more of ``kind`` for ``value`` — counted and ``True``, or ``False`` when
    ``limit`` are used up within ``window``. ``limit`` 0 is no limit. Commits. For a limit
    outside sign-in that must hold across processes too (OAuth's client registrations)."""
    if limit <= 0:
        return True
    key = _key(kind, value)
    now = utcnow()
    if await _within(session, key, [(limit, window)], now) is not None:
        await session.rollback()
        return False
    session.add(SignInAttempt(key=key, created_at=now))
    await session.commit()
    return True


async def admit(session: AsyncSession, *, email: str, client: str | None) -> None:
    """Counts one code or registration for ``email`` and ``client`` — or refuses it with
    429 ``sign-in-limited`` when either has used up a window. Commits what it counted."""
    now = utcnow()
    keys = []
    # Always the address first, then the client: every request takes the locks in that
    # order, so two never wait on each other.
    for kind, value in (("address", email.strip().lower()), ("client", client)):
        rules = _rules(kind)
        if value is None or not rules:
            continue
        key = _key(kind, value)
        used_up = await _within(session, key, rules, now)
        if used_up is not None:
            await session.rollback()
            raise Problem(
                429,
                "sign-in-limited",
                "Too many codes asked for. Please wait a while.",
                headers={"Retry-After": str(int(used_up[1].total_seconds()))},
            )
        keys.append(key)
    if keys:
        session.add_all(SignInAttempt(key=key, created_at=now) for key in keys)
        await session.commit()
