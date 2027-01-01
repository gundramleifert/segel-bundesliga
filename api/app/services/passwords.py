"""Passwords — Story Z-9.

One more way into an account, beside Google, Microsoft and the one-time code. The rules
that matter, each for a reason:

* **Argon2id** through ``argon2-cffi``'s ``PasswordHasher``; ``check_needs_rehash`` lets
  stronger parameters reach every hash at its owner's next successful sign-in.
* **Only a verified address** gets a password, so a never-proven address cannot become a
  way in. Setting one never creates an account.
* **Length is the only rule**, after NFKC normalization — "ü" typed on a Mac and on a
  phone are different code points and must be the same password.
* **Every failure looks the same** to the caller (:class:`LoginFailed`), and an unknown
  address still pays for one ``verify``, so neither body nor timing tells who has an
  account.
* **Guessing is slowed per account:** every fifth failure locks it, growing (1, 5, 15
  min). A successful sign-in — by password or by code — clears the count.

The one-time code is the reset: whoever forgot their password signs in by code and sets
a new one. Hashing is CPU-bound for tens of milliseconds, so it runs off the event loop.
"""

from __future__ import annotations

import asyncio
import unicodedata
from datetime import UTC, datetime, timedelta
from functools import cache

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import case, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.auth import Identity, IdentityProvider, PasswordCredential, User
from app.services.audit import EntityType, audit

MIN_LENGTH = 12
MAX_LENGTH = 128

#: Every fifth failure locks the account, for the next of these in turn.
FAILURES_PER_LOCK = 5
LOCK_STEPS = (timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=15))

_hasher = PasswordHasher()


class LoginFailed(Exception):
    """Wrong address, no password, wrong password, locked, suspended — deliberately one."""


class PasswordRejected(Exception):
    """The new password breaks the length rule."""


class EmailUnverified(Exception):
    """The account's address was never proven, so it may not carry a password."""


class CurrentPasswordWrong(Exception):
    """Changing a password needs the current one, and this was not it."""


def _normalize(password: str) -> str:
    return unicodedata.normalize("NFKC", password)


def check_length(password: str) -> None:
    if not MIN_LENGTH <= len(_normalize(password)) <= MAX_LENGTH:
        raise PasswordRejected


@cache
def _dummy_hash() -> str:
    """What an unknown address is verified against, so it costs the same as a known one."""
    return _hasher.hash("no account has this password")


async def hash_secret(secret: str) -> str:
    """Argon2 hash of ``secret``, off the event loop — for a password or a one-time code
    (``app/services/login.py``), which share this one hasher."""
    return await asyncio.to_thread(_hasher.hash, secret)


async def verify_secret(stored: str, secret: str) -> bool:
    """Whether ``secret`` matches the Argon2 hash ``stored``, off the event loop."""
    try:
        return await asyncio.to_thread(_hasher.verify, stored, secret)
    except (VerificationError, InvalidHashError):
        return False


async def _verify(stored: str, password: str) -> bool:
    return await verify_secret(stored, _normalize(password))


async def _hash(password: str) -> str:
    return await hash_secret(_normalize(password))


async def credential_of(session: AsyncSession, user_id: int) -> PasswordCredential | None:
    return (
        await session.execute(
            select(PasswordCredential).where(PasswordCredential.user_id == user_id)
        )
    ).scalar_one_or_none()


async def _check(session: AsyncSession, user: User, row: PasswordCredential, password: str) -> bool:
    """Verify against one account's credential, counting a failure and locking on every
    fifth. While locked, even the right password fails — and still pays for a verify.

    The attempt is counted in the database **before** the password is checked, and only
    while the account is not locked; the statement that counts the fifth sets the lock.
    Requests arriving at once are each counted, and none gets past the lock (Z-9). A right
    password then clears the count again."""
    now = datetime.now(UTC)
    attempt = PasswordCredential.failed_attempts + 1
    lock = case(
        (attempt % FAILURES_PER_LOCK != 0, PasswordCredential.locked_until),
        *(
            (attempt == FAILURES_PER_LOCK * (i + 1), now + step)
            for i, step in enumerate(LOCK_STEPS[:-1])
        ),
        else_=now + LOCK_STEPS[-1],
    )
    counted = (
        await session.execute(
            update(PasswordCredential)
            .where(
                PasswordCredential.id == row.id,
                or_(
                    PasswordCredential.locked_until.is_(None),
                    PasswordCredential.locked_until <= now,
                ),
            )
            .values(failed_attempts=attempt, locked_until=lock)
            .returning(PasswordCredential.failed_attempts)
            .execution_options(synchronize_session=False)
        )
    ).scalar_one_or_none()
    await session.commit()
    right = await _verify(row.hash, password)
    if counted is None or not right:
        if counted is not None and counted % FAILURES_PER_LOCK == 0:
            audit(session, EntityType.USER, user.id, "password_locked", user)
        await session.refresh(row)
        return False
    await session.execute(
        update(PasswordCredential)
        .where(PasswordCredential.id == row.id)
        .values(failed_attempts=0, locked_until=None)
        .execution_options(synchronize_session=False)
    )
    await session.refresh(row)
    if _hasher.check_needs_rehash(row.hash):
        row.hash = await _hash(password)
    return True


def clear_failures(row: PasswordCredential) -> None:
    row.failed_attempts = 0
    row.locked_until = None


async def login(session: AsyncSession, email: str, password: str) -> User:
    """The account behind this address and password, or :class:`LoginFailed`. The caller
    commits — a failure too, since it counted."""
    email = email.strip().lower()
    user = (await session.execute(select(User).where(User.email == email))).scalar_one_or_none()
    row = await credential_of(session, user.id) if user is not None else None
    if user is None or row is None:
        await _verify(_dummy_hash(), password)
        raise LoginFailed
    if not await _check(session, user, row, password) or not user.is_active:
        raise LoginFailed
    return user


async def set_password(
    session: AsyncSession, user: User, new_password: str, current_password: str | None
) -> None:
    """Set a first password, or change one — then the current one is required, and a
    wrong one counts like a failed sign-in, so a stolen session cannot guess through here."""
    if not user.email_verified:
        raise EmailUnverified
    check_length(new_password)
    row = await credential_of(session, user.id)
    now = datetime.now(UTC)
    if row is None:
        session.add(
            PasswordCredential(user_id=user.id, hash=await _hash(new_password), changed_at=now)
        )
        if not any(i.provider == IdentityProvider.PASSWORD for i in user.identities):
            user.identities.append(
                Identity(user_id=user.id, provider=IdentityProvider.PASSWORD, subject=user.email)
            )
        audit(session, EntityType.USER, user.id, "password_set", user)
        return
    if current_password is None or not await _check(session, user, row, current_password):
        raise CurrentPasswordWrong
    row.hash = await _hash(new_password)
    row.changed_at = now
    audit(session, EntityType.USER, user.id, "password_changed", user)


async def remove_password(session: AsyncSession, user: User, actor: User | None = None) -> bool:
    """Remove the password — by its owner, or cleared by the admin (``actor``). Never
    refused as "the last way in": the one-time code always is one. False if there was
    none."""
    row = await credential_of(session, user.id)
    if row is None:
        return False
    await session.delete(row)
    for identity in [i for i in user.identities if i.provider == IdentityProvider.PASSWORD]:
        user.identities.remove(identity)
    # Who did what to whose password — never the password, never the hash.
    action = "password_cleared" if actor else "password_removed"
    audit(session, EntityType.USER, user.id, action, actor or user)
    return True
