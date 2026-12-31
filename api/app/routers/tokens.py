"""Story S-11: my access tokens — the keys I give an AI assistant to act on the MCP
endpoint with my rights (``app/mcp.py``). Mine alone: listed, made and revoked by the
person signed in, never through a token (the MCP endpoint does not reach these routes)."""

from __future__ import annotations

from datetime import date, datetime

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import current_user
from app.db import get_session
from app.models import TokenScope
from app.models.auth import User
from app.models.base import utcnow
from app.pagination import Page, PageInput, PageParams
from app.services import personal_tokens, token_scope

router = APIRouter(tags=["personal"])


class PersonalTokenOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    scope: TokenScope
    prefix: str = Field(description="The token's first characters, to tell tokens apart.")
    expires_at: datetime
    areas: list[str] | None = Field(
        default=None, description="The MCP areas it may be used on; none: all of them."
    )
    target_kind: str | None = Field(
        default=None, description="What it applies to — club, event or series; none: all."
    )
    target_id: int | None = None
    target_name: str | None = None
    signed_in_from_app: bool = Field(
        default=False, description="Granted by signing in from an AI app (OAuth); named by it."
    )
    expired: bool
    created_at: datetime


class PersonalTokenCreated(PersonalTokenOut):
    token: str = Field(description="The token itself — answered this once, never again.")


class PersonalTokenCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=120, description="What it is for.")
    scope: TokenScope
    expires_on: date = Field(description="Valid through this day (UTC); a year ahead at most.")
    areas: list[str] | None = Field(
        default=None,
        description="Only these MCP areas (`workspace.json` `areas`); left out: all of them.",
    )
    target_id: int | None = Field(
        default=None,
        description="With one area: the one club, event or series it applies to "
        "(`GET /api/me/tokens/targets`); left out: all.",
    )


class TokenTargetOut(BaseModel):
    id: int
    name: str


async def _out(session: AsyncSession, row) -> PersonalTokenOut:
    target_name = (
        await token_scope.shown(session, row.target_kind, row.target_id)
        if row.target_kind
        else None
    )
    return PersonalTokenOut(
        id=row.id,
        name=row.name,
        scope=TokenScope(row.scope),
        prefix=row.prefix,
        expires_at=row.expires_at,
        areas=row.areas,
        target_kind=row.target_kind,
        target_id=row.target_id,
        target_name=target_name,
        signed_in_from_app=row.client_id is not None,
        expired=row.expires_at <= utcnow(),
        created_at=row.created_at,
    )


@router.get("/api/me/tokens", response_model=list[PersonalTokenOut], summary="My access tokens")
async def list_my_tokens(
    session: AsyncSession = Depends(get_session),
    acting: User = Depends(current_user),
) -> list[PersonalTokenOut]:
    """Newest first; an expired one stays listed until revoked."""
    return [await _out(session, row) for row in await personal_tokens.mine(session, acting)]


@router.get(
    "/api/me/tokens/targets",
    response_model=Page[TokenTargetOut],
    summary="What a token of an area may apply to",
)
async def list_token_targets(
    area: str = Query(
        "club", description="An MCP area with something to choose: `club`, `event`, …"
    ),
    q: str | None = Query(None, description="Search by name."),
    id: int | None = Query(None, description="Only this one — the chosen one's name."),
    params: PageParams = PageInput,
    session: AsyncSession = Depends(get_session),
    acting: User = Depends(current_user),
) -> Page[TokenTargetOut]:
    """The clubs, events or series I hold a relation on — every one, holding the area's
    relation on the whole site; events the latest first."""
    return await token_scope.targets(session, acting, area, params, q=q, object_id=id)


@router.post(
    "/api/me/tokens",
    response_model=PersonalTokenCreated,
    status_code=status.HTTP_201_CREATED,
    summary="Make an access token",
)
async def create_my_token(
    body: PersonalTokenCreate,
    session: AsyncSession = Depends(get_session),
    acting: User = Depends(current_user),
) -> PersonalTokenCreated:
    """The answer carries the token itself, the only time it is shown."""
    made = await personal_tokens.make(
        session,
        acting,
        name=body.name,
        scope=body.scope,
        expires_on=body.expires_on,
        areas=body.areas,
        target_id=body.target_id,
    )
    return PersonalTokenCreated(**(await _out(session, made.row)).model_dump(), token=made.token)


@router.delete(
    "/api/me/tokens/{token_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke an access token",
)
async def revoke_my_token(
    token_id: int,
    session: AsyncSession = Depends(get_session),
    acting: User = Depends(current_user),
) -> Response:
    """Refused from the next call on."""
    await personal_tokens.revoke(session, acting, token_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
