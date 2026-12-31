"""Story S-11: the consent step of signing in from an AI app — what the site's consent
page (``/oauth/consent``) reads and answers between OAuth's ``/authorize`` and the code
(``app/services/oauth.py``). The person signed in decides; never through a token."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import current_user
from app.db import get_session
from app.models import TokenScope
from app.models.auth import User
from app.services import oauth

router = APIRouter(tags=["personal"])


class OAuthRequestOut(BaseModel):
    client_name: str = Field(description="The app as it registered itself.")
    redirect_host: str = Field(description="Where the answer is sent.")
    scope: TokenScope = Field(description="What it asked for: read, or read and write.")
    areas: list[str] | None = Field(description="The area it asked for; none: everything.")
    resource: str | None = Field(description="The MCP endpoint it asked for (RFC 8707).")


class OAuthDecision(BaseModel):
    request: str = Field(description="The signed request, as the consent page received it.")
    allow: bool
    scope: TokenScope = TokenScope.READ
    areas: list[str] | None = Field(default=None, description="Only these; none: all.")
    target_id: int | None = Field(
        default=None, description="With one area: the one object it applies to; none: all."
    )
    expires_on: date = Field(description="Valid through this day (UTC); a year ahead at most.")


class OAuthAnswer(BaseModel):
    redirect: str = Field(description="Where the browser goes next: back to the app.")


@router.get("/api/oauth/consent", response_model=OAuthRequestOut, summary="A sign-in request")
async def get_oauth_request(
    request: str = Query(description="The signed request from the consent page's address."),
    session: AsyncSession = Depends(get_session),
    _: User = Depends(current_user),
) -> dict:
    """What an AI app asks for, to show before the person decides."""
    return await oauth.asked(session, request)


@router.post("/api/oauth/consent", response_model=OAuthAnswer, summary="Answer a sign-in request")
async def decide_oauth_request(
    body: OAuthDecision,
    session: AsyncSession = Depends(get_session),
    acting: User = Depends(current_user),
) -> OAuthAnswer:
    """*Allow* makes the grant — an access token of the person's — and answers the app's
    address with a code; *Deny* answers it with ``access_denied``."""
    redirect = await oauth.decide(
        session,
        acting,
        body.request,
        allow=body.allow,
        scope=body.scope,
        areas=body.areas,
        target_id=body.target_id,
        expires_on=body.expires_on,
    )
    return OAuthAnswer(redirect=redirect)
