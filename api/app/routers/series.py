"""Series creation and management — Story A-6.

A series is a set of events scored together ("DSBL 2026").
When creating, admin selects from existing clubs which ones participate; this generates
the teams (`Team`).

This is the inverse of `PUT /api/admin/clubs/{id}/series`: there a club is attached to
multiple series, here a series is attached to multiple clubs. Both write the same rows.
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import authz
from app.auth import current_user, forbidden, require_admin, require_series_manager_for
from app.db import get_session
from app.filters import SeriesFilter
from app.listing import ListDepends
from app.models import Club, Event, League, Series, Team, TeamStatus
from app.models.auth import ObjectType, Relation, User
from app.pagination import (
    Page,
    PageInput,
    PageParams,
    paginate,
)
from app.problems import Problem
from app.schemas.admin import ScoringIn
from app.schemas.public import ClubOut, SeriesOut
from app.services import check_squad_limits, require_editable_scoring
from app.services.lookup import get_or_404
from app.services.registrations import Registration, RegistrationHasResults, sync_registrations
from app.text import slugify

router = APIRouter(prefix="/api/admin/series", tags=["admin"])


class SeriesCreate(BaseModel):
    """Name and year suffice for creation; clubs can be selected immediately."""

    name: str = Field(min_length=3, max_length=160, description='e.g., "1. Segel-Bundesliga 2026"')
    short_name: str | None = Field(
        default=None, max_length=48, description="Abbreviation. If absent, the name is used."
    )
    year: int | None = Field(default=None, ge=1900, le=2200)
    starts_on: date | None = None
    ends_on: date | None = None
    level: int | None = Field(
        default=None, description="Rank in the year: 1 for the first, 2 for the second league"
    )
    league_id: int | None = Field(
        default=None,
        description="The league this is a year of; without one it is not on a league's page",
    )
    clubs: list[int] = Field(default_factory=list, description="Clubs participating in this series")
    scoring: ScoringIn | None = None
    published: bool = Field(
        default=False,
        description=(
            "Whether the series is visible on the public site right away. A series is "
            "usually planned first and published once the field is settled; publishing "
            "locks nothing."
        ),
    )
    slug: str | None = Field(default=None, description="If absent, it is generated from the name.")
    description: str | None = Field(
        default=None,
        max_length=4000,
        description="Markdown, shown on the public standings page.",
    )
    squad_min: int = Field(default=4, ge=1, le=50, description="Fewest people a club registers.")
    squad_max: int = Field(
        default=10, ge=1, le=50, description="Most people a club registers — enforced on save."
    )


class SeriesUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=3, max_length=160)
    short_name: str | None = Field(default=None, max_length=48)
    year: int | None = Field(default=None, ge=1900, le=2200)
    starts_on: date | None = None
    ends_on: date | None = None
    level: int | None = None
    league_id: int | None = None
    scoring: ScoringIn | None = None
    published: bool | None = None
    description: str | None = Field(default=None, max_length=4000)
    squad_min: int | None = Field(default=None, ge=1, le=50)
    squad_max: int | None = Field(default=None, ge=1, le=50)
    # Story V-18: the oldest age class (the year minus the year of birth); null: no limit.
    max_age_class: int | None = Field(default=None, ge=1, le=99)


class SetClubs(BaseModel):
    clubs: list[int] = Field(
        description="The clubs in this series. An empty list removes all assignments."
    )


class SeriesParticipantOut(ClubOut):
    """A registered club — along with its team ID.

    The squad hangs off the team; without its ID, the UI couldn't reach it without
    querying each club individually.
    """

    team_id: int


class SeriesAdminOut(SeriesOut):
    """Like SeriesOut, plus participants and how many events have been scheduled."""

    clubs: list[SeriesParticipantOut] = Field(default_factory=list)
    event_count: int = 0
    # Story V-18 — internal: the public series carries no age limit.
    max_age_class: int | None = None


@router.get("", response_model=Page[SeriesAdminOut], summary="All series")
async def list_all_series(
    filters: SeriesFilter = ListDepends(SeriesFilter),
    params: PageParams = PageInput,
    session: AsyncSession = Depends(get_session),
    acting: User = Depends(current_user),
) -> Page[SeriesAdminOut]:
    """All years, not just the current one — admin plans ahead, so this grows every year.

    Both names are searched because both are used: the list shows "1. Segel-Bundesliga
    2026", and the person looking for it types "1. Liga".

    The league office sees every series; whoever holds a tuple on one series (Story
    Z-2) sees that series and nothing else — the same list, narrowed.
    """
    stmt = filters.filter(select(Series))
    # Editorial reads them to name a post's or a picture's regatta; it changes none.
    if not authz.check(acting, Relation.ADMIN, Relation.EDITOR):
        reach = authz.list_objects(
            acting,
            (
                Relation.ADMIN,
                Relation.MANAGER,
                Relation.RACE_OFFICER,
                Relation.JURY,
                Relation.EDITOR,
            ),
            ObjectType.SERIES,
        )
        if not reach:
            raise forbidden("this", [Relation.ADMIN])
        stmt = stmt.where(Series.id.in_(reach))
    return await paginate(
        session, filters.sort(stmt), params, transformer=lambda rows: _compose(session, rows)
    )


async def _compose(session: AsyncSession, series: list[Series]) -> list[SeriesAdminOut]:
    """Adds each series' participants and its event count — for these series only.

    Split out from the route by Story A-13, and the split is the point: the route now
    answers with one *page*, so `_series_out`'s old trick of composing every series and
    picking the one it wanted would either miss it or have to read the whole table to find
    it.
    """
    if not series:
        return []
    ids = [s.id for s in series]

    participants = (
        await session.execute(
            select(Team.series_id, Team.id, Club)
            .join(Club, Team.club_id == Club.id)
            .where(
                Team.status == TeamStatus.ACCEPTED,
                Team.event_id.is_(None),
                Team.series_id.in_(ids),
            )
            .order_by(Club.name)
        )
    ).all()
    by_series: dict[int, list[SeriesParticipantOut]] = {}
    for series_id, team_id, club in participants:
        by_series.setdefault(series_id, []).append(
            SeriesParticipantOut(**ClubOut.model_validate(club).model_dump(), team_id=team_id)
        )

    events = dict(
        (
            await session.execute(
                select(Event.series_id, func.count(Event.id))
                .where(Event.series_id.in_(ids))
                .group_by(Event.series_id)
            )
        ).all()
    )

    return [
        SeriesAdminOut(
            **SeriesOut.model_validate(s).model_dump(),
            clubs=by_series.get(s.id, []),
            event_count=events.get(s.id, 0),
            max_age_class=s.max_age_class,
        )
        for s in series
    ]


@router.post(
    "",
    response_model=SeriesAdminOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
)
async def create_series(
    request: SeriesCreate,
    session: AsyncSession = Depends(get_session),
) -> SeriesAdminOut:
    """Creates a series and registers the selected clubs immediately."""
    slug = slugify(request.slug or request.name)
    if await _slug_taken(session, slug):
        raise Problem(
            409,
            "slug-taken",
            f"The URL '{slug}' is already taken. Please provide your own slug.",
            slug=slug,
        )

    clubs = await _resolve_clubs(session, request.clubs)
    check_squad_limits(request.squad_min, request.squad_max)
    await _check_league(session, request.league_id)

    series = Series(
        slug=slug,
        name=request.name.strip(),
        # Without its own abbreviation, use the name — better than a guessed one.
        short_name=(request.short_name or request.name).strip()[:48],
        year=request.year,
        starts_on=request.starts_on,
        ends_on=request.ends_on,
        level=request.level,
        league_id=request.league_id,
        published=request.published,
        scoring=(request.scoring or ScoringIn()).model_dump(),
        description=request.description.strip() if request.description else None,
        squad_min=request.squad_min,
        squad_max=request.squad_max,
    )
    session.add(series)
    await session.flush()

    session.add_all(
        Team(
            name=club.short_name,
            club_id=club.id,
            series_id=series.id,
            status=TeamStatus.ACCEPTED,
        )
        for club in clubs
    )
    await session.commit()
    return await _series_out(session, series.id)


@router.patch(
    "/{series_id}",
    response_model=SeriesAdminOut,
    dependencies=[Depends(require_series_manager_for)],
)
async def update_series(
    series_id: int,
    request: SeriesUpdate,
    session: AsyncSession = Depends(get_session),
) -> SeriesAdminOut:
    series = await _get_series(session, series_id)
    changes = request.model_dump(exclude_unset=True)
    if request.scoring is not None:
        # Whole, with defaults: ``exclude_unset`` would otherwise store a partial object.
        changes["scoring"] = request.scoring.model_dump()
        if changes["scoring"] != series.scoring:
            await require_editable_scoring(session, series.id)
    check_squad_limits(
        changes.get("squad_min", series.squad_min), changes.get("squad_max", series.squad_max)
    )
    await _check_league(session, changes.get("league_id"))
    for field, value in changes.items():
        setattr(series, field, value.strip() if isinstance(value, str) else value)
    await session.commit()
    return await _series_out(session, series.id)


@router.post(
    "/{series_id}/publish",
    response_model=SeriesAdminOut,
    dependencies=[Depends(require_series_manager_for)],
    summary="Publish series",
)
async def publish_series(
    series_id: int,
    session: AsyncSession = Depends(get_session),
) -> SeriesAdminOut:
    """Makes the series visible on the public site — Story VA-8.

    A series is planned long before anyone should read about it: clubs are still being
    assigned, the name is still being argued over. Publishing **locks nothing** — the
    series stays as editable as it was, and the events in it keep their own publication
    state.
    """
    return await _set_published(session, series_id, True)


@router.post(
    "/{series_id}/unpublish",
    response_model=SeriesAdminOut,
    dependencies=[Depends(require_series_manager_for)],
    summary="Unpublish series",
)
async def unpublish_series(
    series_id: int,
    session: AsyncSession = Depends(get_session),
) -> SeriesAdminOut:
    """Back to a draft. Standings and events stay — only the public view ends."""
    return await _set_published(session, series_id, False)


async def _set_published(session: AsyncSession, series_id: int, published: bool) -> SeriesAdminOut:
    series = await _get_series(session, series_id)
    series.published = published
    await session.commit()
    return await _series_out(session, series.id)


@router.put(
    "/{series_id}/clubs",
    response_model=SeriesAdminOut,
    dependencies=[Depends(require_series_manager_for)],
    summary="Set participants",
)
async def set_clubs(
    series_id: int,
    request: SetClubs,
    session: AsyncSession = Depends(get_session),
    acting: User = Depends(current_user),
) -> SeriesAdminOut:
    """Sets the clubs participating in this series.

    A club that has already raced in this series cannot be removed — results depend on it.
    """
    series = await _get_series(session, series_id)
    desired = {club.id: club for club in await _resolve_clubs(session, request.clubs)}

    existing = (
        await session.execute(
            select(Team).where(Team.series_id == series.id, Team.event_id.is_(None))
        )
    ).scalars()
    try:
        await sync_registrations(
            session,
            existing,
            (Registration(club.id, series.id, club.short_name) for club in desired.values()),
            acting,
        )
    except RegistrationHasResults:
        raise Problem(
            409,
            "registration-has-results",
            "This club cannot be removed: this series already has race results for it.",
        ) from None
    await session.commit()
    return await _series_out(session, series.id)


# ------------------------------------------------------------------ Helper functions


async def _get_series(session: AsyncSession, series_id: int) -> Series:
    """Fetch a series by ID, raising 404 if not found."""
    series = await get_or_404(session, Series, series_id)
    return series


async def _resolve_clubs(session: AsyncSession, club_ids: list[int]) -> list[Club]:
    """Resolve selected clubs by ID — and report which is missing rather than silently skip."""
    unique = list(dict.fromkeys(club_ids))
    if not unique:
        return []

    found = {
        club.id: club
        for club in (await session.execute(select(Club).where(Club.id.in_(unique)))).scalars()
    }
    missing = [club_id for club_id in unique if club_id not in found]
    if missing:
        raise Problem(
            404, "clubs-not-found", f"These clubs do not exist: {missing}", club_ids=missing
        )
    return [found[club_id] for club_id in unique]


async def _slug_taken(session: AsyncSession, slug: str) -> bool:
    """Check if a slug is already taken."""
    hit = (await session.execute(select(Series.id).where(Series.slug == slug))).scalar_one_or_none()
    return hit is not None


async def _series_out(session: AsyncSession, series_id: int) -> SeriesAdminOut:
    """The current state of one series, in the same shape the list answers with."""
    series = (await session.execute(select(Series).where(Series.id == series_id))).scalar_one()
    return (await _compose(session, [series]))[0]


async def _check_league(session: AsyncSession, league_id: int | None) -> None:
    """A series names an existing league, or none."""
    if league_id is not None and await session.get(League, league_id) is None:
        raise Problem(
            422, "league-not-found", f"League {league_id} not found.", league_id=league_id
        )
