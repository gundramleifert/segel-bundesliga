"""Personal access tokens (Story S-11): the key a person gives an AI assistant, so that it
acts on the MCP endpoint (``app/mcp.py``) with that person's rights.

A token is ``sbl_pat_`` and 32 random bytes; only its SHA-256 is stored, as for an import
key — a high-entropy secret needs no slow hash. It is accepted **only by the MCP
endpoint** (decided 2026-12-23), which looks it up on every call — so revoking (deleting
the row) and expiry take effect on the next call — and then calls the real route
in-process with a **forwarded session**: a JWT of a minute, signed with the site's
secret, that names the token. The route's ``current_user`` (``app/auth.py``) checks that
token again, refuses a writing method to a ``read`` token, and marks the account so that
its audit rows say "via MCP". The forwarded session never leaves the process.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, time, timedelta
from typing import NamedTuple

import jwt
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.mcp_areas import area_keys
from app.models import PersonalToken, TokenScope
from app.models.auth import User
from app.models.base import utcnow
from app.problems import Problem

#: What every token starts with — a reader (and a secret scanner) recognises one.
TOKEN_PREFIX = "sbl_pat_"
#: The furthest expiry a token may have.
MAX_DAYS = 366
#: How long a forwarded session lives: one tool call.
FORWARDED_SECONDS = 60
#: The claim that marks a forwarded session, and names its token.
CLAIM = "pat"
#: Methods that only read — anything else writes, and a ``read`` token is refused it.
READING_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class NewToken(NamedTuple):
    row: PersonalToken
    token: str


def _end_of(day) -> datetime:
    return datetime.combine(day, time.max, tzinfo=UTC)


async def make(
    session: AsyncSession,
    user: User,
    *,
    name: str,
    scope: TokenScope,
    expires_on,
    areas: list[str] | None = None,
):
    """A new token of ``user``'s, valid through the end of ``expires_on`` (UTC), on the MCP
    ``areas`` named (``None``: all). Answered with the token itself, the only time it
    exists outside the person's hands."""
    if areas is not None:
        known = area_keys()
        if not areas or any(area not in known for area in areas):
            raise Problem(422, "token-area-unknown", "Unknown area.", areas=areas)
        areas = [area for area in known if area in areas]
    today = utcnow().date()
    if expires_on < today:
        raise Problem(422, "token-expiry-past", "The expiry date lies in the past.")
    if expires_on > today + timedelta(days=MAX_DAYS):
        raise Problem(422, "token-expiry-too-far", "A token may run for a year at most.")
    token = TOKEN_PREFIX + secrets.token_urlsafe(32)
    row = PersonalToken(
        user_id=user.id,
        name=name,
        scope=scope,
        token_hash=_hash(token),
        prefix=token[: len(TOKEN_PREFIX) + 4],
        expires_at=_end_of(expires_on),
        areas=areas,
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return NewToken(row, token)


async def mine(session: AsyncSession, user: User) -> list[PersonalToken]:
    """The person's tokens, newest first — expired ones included, until revoked."""
    return list(
        (
            await session.execute(
                select(PersonalToken)
                .where(PersonalToken.user_id == user.id)
                .order_by(PersonalToken.id.desc())
            )
        ).scalars()
    )


async def revoke(session: AsyncSession, user: User, token_id: int) -> None:
    """Deletes one of the person's tokens; someone else's reads as absent."""
    deleted = await session.execute(
        delete(PersonalToken).where(PersonalToken.id == token_id, PersonalToken.user_id == user.id)
    )
    if deleted.rowcount == 0:
        raise Problem(404, "token-not-found", "No such token.")
    await session.commit()


async def forget(session: AsyncSession, user: User) -> None:
    """What goes with a deleted account (Story Z-7): every token of it."""
    await session.execute(delete(PersonalToken).where(PersonalToken.user_id == user.id))


class Holder(NamedTuple):
    """Whom a valid token speaks for."""

    token_id: int
    user_id: int
    scope: TokenScope
    name: str
    #: The MCP areas it may be used on; ``None``: all.
    areas: tuple[str, ...] | None = None


async def valid(session: AsyncSession, *, token: str | None = None, token_id: int | None = None):
    """The token, if it is known, not expired and its account active — else ``None``. By
    the secret (the MCP endpoint) or by its id (a forwarded session)."""
    if token is not None:
        where = PersonalToken.token_hash == _hash(token)
    elif token_id is not None:
        where = PersonalToken.id == token_id
    else:
        return None
    row = (
        await session.execute(
            select(PersonalToken, User.is_active)
            .join(User, User.id == PersonalToken.user_id)
            .where(where, PersonalToken.expires_at > utcnow())
        )
    ).first()
    if row is None or not row[1]:
        return None
    found = row[0]
    areas = tuple(found.areas) if found.areas is not None else None
    return Holder(found.id, found.user_id, TokenScope(found.scope), found.name, areas)


def forwarded_session(holder: Holder) -> str:
    """The session the MCP endpoint forwards to a route it calls in-process (module doc)."""
    if not settings.jwt_secret:
        raise Problem(
            503, "signing-unconfigured", "No signing secret is configured (SBL_JWT_SECRET)."
        )
    now = datetime.now(UTC)
    payload = {
        "sub": str(holder.user_id),
        CLAIM: holder.token_id,
        "scope": holder.scope.value,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=FORWARDED_SECONDS)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")
