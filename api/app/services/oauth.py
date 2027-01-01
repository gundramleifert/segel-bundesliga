"""Signing in to the MCP endpoints from an AI app (Story S-11, decided 2026-12-30): the
site is its own OAuth 2.1 authorization server, and **the grant is a personal access
token** — the same row, the same check (``personal_tokens.valid``), the same scope and
areas, listed and revoked under *Me › Access tokens*. OAuth is only a second way to get
one.

**The protocol is the MCP SDK's** (``mcp.server.auth``): its routes check the client, the
exact redirect address, PKCE (S256 only), the code's life and the refresh token's owner,
and answer RFC 6749's errors. This module is the storage behind them — the SDK's
``OAuthAuthorizationServerProvider`` — and the consent step between ``/authorize`` and the
code, which is the site's own page (``/oauth/consent``) after the site's own sign-in.

The authorization request travels to the consent page and back **signed** (a JWT of ten
minutes with its own audience, so it is never a session); the code is stored as a hash on
the grant's row and cleared when exchanged, so it is used once; an access token lives an
hour, and every refresh replaces both secrets.
"""

from __future__ import annotations

import secrets
import time
from datetime import timedelta
from typing import Any
from urllib.parse import urlparse

import jwt
from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    AuthorizeError,
    RefreshToken,
    RegistrationError,
    TokenError,
    construct_redirect_uri,
)
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import mcp_areas
from app.config import settings
from app.db import SessionLocal
from app.models import OAuthClient, PersonalToken, TokenScope
from app.models.auth import User
from app.models.base import utcnow
from app.problems import Problem
from app.services import personal_tokens
from app.services.personal_tokens import digest

#: Where the authorization server lives; its metadata is at the RFC 8414 address for it.
ISSUER_PATH = "/api/oauth"
#: The scopes a client may ask for: reading, and writing (``TokenScope``).
READ, WRITE = "read", "write"
SCOPES = [READ, WRITE]
#: The site's page that asks the person (``web/src/pages/OAuthConsent.tsx``).
CONSENT_PATH = "/oauth/consent"
#: How long the person has to decide, and how long the code then lives.
REQUEST_SECONDS = 600
CODE_SECONDS = 300
#: The audience of a signed authorization request — never a session's.
_AUDIENCE = "oauth-request"
_LOOPBACK = {"127.0.0.1", "localhost", "[::1]", "::1"}


def site() -> str:
    return settings.site_url.rstrip("/")


def issuer() -> str:
    return site() + ISSUER_PATH


def endpoint_urls() -> dict[str, str | None]:
    """Every MCP endpoint's address → its area (``None``: the whole set)."""
    from app.mcp import path_of

    return {site() + path_of(area): area for area in (None, *mcp_areas.area_keys())}


def _scopes(scope: str) -> list[str]:
    return [READ, WRITE] if scope == TokenScope.READ_WRITE else [READ]


def _token(row: PersonalToken, access: str, refresh: str) -> OAuthToken:
    lives = (row.access_expires_at or row.expires_at) - utcnow()
    return OAuthToken(
        access_token=access,
        token_type="Bearer",
        expires_in=max(int(lives.total_seconds()), 0),
        refresh_token=refresh,
        scope=" ".join(_scopes(row.scope)),
    )


class SiteAuthorization:
    """The storage behind the MCP SDK's authorization routes (module doc)."""

    # ---------------------------------------------------------------- clients

    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        async with SessionLocal() as session:
            row = await session.get(OAuthClient, client_id)
        return OAuthClientInformationFull.model_validate(row.info) if row else None

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        for uri in client_info.redirect_uris or []:
            parsed = urlparse(str(uri))
            if parsed.scheme != "https" and not (
                parsed.scheme == "http" and parsed.hostname in _LOOPBACK
            ):
                raise RegistrationError(
                    "invalid_redirect_uri", "A redirect address is https, or http to loopback."
                )
        async with SessionLocal() as session:
            session.add(
                OAuthClient(
                    client_id=client_info.client_id, info=client_info.model_dump(mode="json")
                )
            )
            await session.commit()

    # ---------------------------------------------------------------- the request

    async def authorize(
        self, client: OAuthClientInformationFull, params: AuthorizationParams
    ) -> str:
        """Sends the person to the consent page with the request, signed."""
        if params.resource is not None and params.resource.rstrip("/") not in endpoint_urls():
            raise AuthorizeError("invalid_target", "Not an MCP endpoint of this site.")
        request = {
            "aud": _AUDIENCE,
            "exp": int(time.time()) + REQUEST_SECONDS,
            "client_id": client.client_id,
            "redirect_uri": str(params.redirect_uri),
            "explicit": params.redirect_uri_provided_explicitly,
            "code_challenge": params.code_challenge,
            "state": params.state,
            "scopes": params.scopes or SCOPES,
            "resource": params.resource.rstrip("/") if params.resource else None,
        }
        token = jwt.encode(request, personal_tokens.secret(), algorithm="HS256")
        return construct_redirect_uri(site() + CONSENT_PATH, request=token)

    # ---------------------------------------------------------------- codes

    async def load_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: str
    ) -> AuthorizationCode | None:
        async with SessionLocal() as session:
            row = await _row(session, PersonalToken.code_hash == digest(authorization_code))
        if row is None or row.client_id != client.client_id:
            return None
        return AuthorizationCode(
            code=authorization_code,
            scopes=_scopes(row.scope),
            expires_at=row.code_expires_at.timestamp(),
            client_id=row.client_id,
            code_challenge=row.code_challenge,
            redirect_uri=row.redirect_uri or str(client.redirect_uris[0]),
            redirect_uri_provided_explicitly=row.redirect_uri is not None,
            resource=row.resource,
            subject=str(row.user_id),
        )

    async def exchange_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: AuthorizationCode
    ) -> OAuthToken:
        async with SessionLocal() as session:
            row = await _claimed(
                session, PersonalToken.code_hash == digest(authorization_code.code)
            )
            access, refresh = await personal_tokens.rotate(session, row)
            return _token(row, access, refresh)

    # ---------------------------------------------------------------- refresh

    async def load_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: str
    ) -> RefreshToken | None:
        async with SessionLocal() as session:
            row = await _row(session, PersonalToken.refresh_hash == digest(refresh_token))
        if row is None or row.client_id != client.client_id or row.expires_at <= utcnow():
            return None
        return RefreshToken(
            token=refresh_token,
            client_id=row.client_id,
            scopes=_scopes(row.scope),
            expires_at=int(row.expires_at.timestamp()),
            resource=row.resource,
            subject=str(row.user_id),
        )

    async def exchange_refresh_token(
        self,
        client: OAuthClientInformationFull,
        refresh_token: RefreshToken,
        scopes: list[str],
    ) -> OAuthToken:
        async with SessionLocal() as session:
            row = await _claimed(session, PersonalToken.refresh_hash == digest(refresh_token.token))
            access, refresh = await personal_tokens.rotate(session, row)
            return _token(row, access, refresh)

    # ---------------------------------------------------------------- access, revocation

    async def load_access_token(self, token: str) -> AccessToken | None:
        async with SessionLocal() as session:
            holder = await personal_tokens.valid(session, token=token)
            row = await session.get(PersonalToken, holder.token_id) if holder else None
        if row is None or row.client_id is None:
            return None
        return AccessToken(
            token=token,
            client_id=row.client_id,
            scopes=_scopes(row.scope),
            resource=row.resource,
            subject=str(row.user_id),
        )

    async def revoke_token(self, token: AccessToken | RefreshToken) -> None:
        """Either token ends the grant — the row, and with it the other one."""
        where = (
            PersonalToken.refresh_hash == digest(token.token)
            if isinstance(token, RefreshToken)
            else PersonalToken.token_hash == digest(token.token)
        )
        async with SessionLocal() as session:
            row = await _row(session, where)
            if row is not None:
                await personal_tokens.end(session, row, None)


async def _row(session: AsyncSession, where) -> PersonalToken | None:
    return (await session.execute(select(PersonalToken).where(where))).scalar_one_or_none()


async def _claimed(session: AsyncSession, where) -> PersonalToken:
    """The grant a code or refresh token is exchanged on, held until the exchange commits
    (review B.11): a second exchange of the same secret waits for the row, finds the
    secret gone (Postgres re-checks the condition after the lock) and is refused — the
    secret is used once, also when both arrive at the same moment."""
    row = (
        await session.execute(select(PersonalToken).where(where).with_for_update())
    ).scalar_one_or_none()
    if row is None:
        raise TokenError("invalid_grant", "the code or refresh token was already used")
    return row


# -------------------------------------------------------------------- the consent step


def _request(token: str) -> dict[str, Any]:
    try:
        return jwt.decode(token, personal_tokens.secret(), algorithms=["HS256"], audience=_AUDIENCE)
    except jwt.PyJWTError as error:
        raise Problem(
            400, "oauth-request-invalid", "The sign-in request is invalid or has expired."
        ) from error


async def asked(session: AsyncSession, token: str) -> dict[str, Any]:
    """What the consent page shows: the client, where it sends the person back, and the
    choice preselected from what it asked for."""
    request = _request(token)
    client = await session.get(OAuthClient, request["client_id"])
    if client is None:
        raise Problem(400, "oauth-request-invalid", "The sign-in request is invalid.")
    area = endpoint_urls().get(request["resource"]) if request["resource"] else None
    return {
        "client_name": client.info.get("client_name") or urlparse(request["redirect_uri"]).hostname,
        "redirect_host": urlparse(request["redirect_uri"]).hostname,
        "scope": TokenScope.READ_WRITE if WRITE in request["scopes"] else TokenScope.READ,
        "areas": [area] if area else None,
        "resource": request["resource"],
    }


async def decide(
    session: AsyncSession,
    user: User,
    token: str,
    *,
    allow: bool,
    scope: TokenScope,
    areas: list[str] | None,
    expires_on,
    target_id: int | None = None,
) -> str:
    """The person's answer, as the address to send them back to: with a code — the grant
    made, an access token of theirs — or with ``access_denied``."""
    request = _request(token)
    if not allow:
        return construct_redirect_uri(
            request["redirect_uri"], error="access_denied", state=request["state"]
        )
    shown = await asked(session, token)
    wanted = shown["areas"]
    # The endpoint asked for must be one the grant holds: an area among those chosen, the
    # whole set only with every area.
    if request["resource"] and (
        (wanted is None and areas is not None)
        or (wanted is not None and areas is not None and wanted[0] not in areas)
    ):
        raise Problem(
            422, "oauth-area-not-requested", "The areas chosen leave out the one asked for."
        )
    code = secrets.token_urlsafe(32)
    await personal_tokens.make(
        session,
        user,
        name=shown["client_name"][:120],
        scope=scope,
        expires_on=expires_on,
        areas=areas,
        target_id=target_id,
        client_id=request["client_id"],
        resource=request["resource"],
        code_hash=digest(code),
        code_challenge=request["code_challenge"],
        redirect_uri=request["redirect_uri"] if request["explicit"] else None,
        code_expires_at=utcnow() + timedelta(seconds=CODE_SECONDS),
    )
    return construct_redirect_uri(request["redirect_uri"], code=code, state=request["state"])
