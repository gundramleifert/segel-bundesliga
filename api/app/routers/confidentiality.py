"""The confidentiality undertaking of the site's admin — Story A-17, `app/authz.py::in_effect`."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app import authz
from app.auth import current_user
from app.db import get_session
from app.models.auth import (
    CONFIDENTIAL,
    CONFIDENTIALITY_VERSION,
    ConfidentialityUndertaking,
    User,
)
from app.models.base import utcnow
from app.problems import Problem
from app.services.audit import EntityType, audit

router = APIRouter(prefix="/api/me/confidentiality", tags=["personal"])


class ConfidentialityOut(BaseModel):
    """Which version is in force, whether the account must accept it, and whether and
    when it did."""

    version: str
    required: bool = Field(description="The account holds a relation bound to confidentiality.")
    accepted: bool
    accepted_at: datetime | None = None


class ConfidentialityIn(BaseModel):
    version: str = Field(description="The version shown when accepting.")


def _bound_relation_held(user: User) -> bool:
    """Does the account hold a tuple that takes effect only once bound (``CONFIDENTIAL``)?"""
    return any((held.object.type, held.relation) in CONFIDENTIAL for held in authz.tuples(user))


def _out(user: User) -> ConfidentialityOut:
    row = next((u for u in user.undertakings if u.version == CONFIDENTIALITY_VERSION), None)
    return ConfidentialityOut(
        version=CONFIDENTIALITY_VERSION,
        required=_bound_relation_held(user),
        accepted=row is not None,
        accepted_at=row.accepted_at if row else None,
    )


@router.get("", response_model=ConfidentialityOut, summary="My confidentiality undertaking")
async def get_my_confidentiality(acting: User = Depends(current_user)) -> ConfidentialityOut:
    """Story A-17: the version in force and my acceptance — anyone signed in asks about
    themselves."""
    return _out(acting)


@router.post(
    "",
    response_model=ConfidentialityOut,
    status_code=status.HTTP_201_CREATED,
    summary="Accept the confidentiality undertaking",
)
async def accept_my_confidentiality(
    request: ConfidentialityIn,
    session: AsyncSession = Depends(get_session),
    acting: User = Depends(current_user),
) -> ConfidentialityOut:
    """Story A-17: the holder of the site's admin tuple accepts the version in force — the
    role takes effect from then on. Accepting it a second time changes nothing."""
    if not _bound_relation_held(acting):
        raise Problem(
            403,
            "confidentiality-forbidden",
            "Only someone holding the site's admin role accepts the undertaking.",
        )
    if request.version != CONFIDENTIALITY_VERSION:
        raise Problem(
            409,
            "confidentiality-version-outdated",
            "A newer version of the undertaking is in force; read it first.",
            version=CONFIDENTIALITY_VERSION,
        )
    if not acting.bound_to_confidentiality:
        acting.undertakings.append(
            ConfidentialityUndertaking(version=CONFIDENTIALITY_VERSION, accepted_at=utcnow())
        )
        audit(
            session,
            EntityType.USER,
            acting.id,
            "accept_confidentiality",
            acting,
            version=CONFIDENTIALITY_VERSION,
        )
        await session.commit()
    return _out(acting)
