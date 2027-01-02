"""Read-only endpoints of the public website.

All routes address via the primary key; the slug appears in responses and is used for
display, not as an address. See ``docs/concepts.md`` for terminology.

**Only published data appears here** (Story VA-8). A series and an event each carry a
``published`` flag; while it is false the thing is a draft — planned, edited, discussed —
and this router behaves as if it did not exist, down to answering 404 rather than
admitting that it is there. The ``/api/admin/...`` routers show everything, drafts
included; that is where the work happens.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import date

from fastapi import APIRouter, Depends, Header, Query
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app import authz
from app.auth import current_user, optional_user
from app.cache import ShortCache
from app.config import settings
from app.crests import crest_key
from app.db import get_session
from app.filters import ClubFilter, PublicEventFilter
from app.listing import ListDepends, announce_order, upcoming_first
from app.live import hub
from app.models import (
    AnnouncementIssuer,
    Boat,
    Club,
    Event,
    EventAnnouncement,
    EventCrew,
    EventDocument,
    EventStatus,
    Flight,
    League,
    Person,
    Race,
    RaceEntry,
    ResultsSource,
    Series,
    Team,
    TeamMembership,
    TeamStatus,
)
from app.models.auth import ObjectType, Relation, User
from app.pagination import (
    Page,
    PageInput,
    PageParams,
    empty_page,
    paginate,
)
from app.pairing.pdf import render_pdf
from app.problems import Problem
from app.routers.people import connected_to_person
from app.schemas.public import (
    AnnouncementOut,
    BoatOut,
    ClubCrewOut,
    ClubDetail,
    ClubEventOut,
    ClubOut,
    ClubPlacingOut,
    ClubTeamOut,
    EventAccess,
    EventCrewList,
    EventDetail,
    EventDocumentOut,
    EventOut,
    EventStandingRow,
    LeagueOut,
    LeagueSeason,
    LiveNowOut,
    MemberOut,
    MyClubOut,
    MyEventOut,
    MySeriesOut,
    MySquadOut,
    MyTeamOut,
    PairingList,
    PairingRow,
    PersonDetail,
    PersonEventOut,
    PersonTeamOut,
    PictureOut,
    SeasonSeriesOut,
    SeasonTeamOut,
    SeriesOut,
    SeriesStandingRow,
    SeriesTable,
    TeamCrewOut,
    TeamOut,
    VenueOut,
)
from app.services import (
    club_page,
    compute_event,
    compute_series,
    current_year,
    event_entries,
    lookup,
    published_series_of_every_year,
    registrations,
    sized,
)
from app.services.announcements import issuers_for
from app.services.contexts import NeedCode
from app.services.event_readiness import series_racing_started
from app.services.lookup import get_or_404
from app.services.pairing_service import TeamNotInPairing, stored_pairing
from app.services.sap_scoring import (
    results_from_sap,
    sap_configured,
    sap_leaderboard_url,
    sap_stale,
    sap_viewer_url,
)
from app.services.series import entered_teams
from app.services.standings import points_by_flight, race_flights
from app.text import slugify

router = APIRouter(prefix="/api", tags=["public"])

# Relationships every Event response needs — otherwise lazy loading fails in async context.
_EVENT_RELATIONSHIPS = ("series", "venue", "host_club")
_EVENT_LOAD = tuple(selectinload(getattr(Event, name)) for name in _EVENT_RELATIONSHIPS)

# Helm first, then crew — the order a crew is announced.


def _only_public_events(stmt):
    """Narrows an ``Event`` query to what a visitor may see.

    Two conditions, because an event hangs off a series: the event itself must be
    published, and it must not belong to an **unpublished** series — otherwise publishing
    a single matchday would leak the draft series it belongs to through
    ``EventOut.series``. A standalone event has no series and passes on its own flag.

    ``correlate(Event)`` is load-bearing: a query that also **joins** ``Series`` — the
    calendar filtered by year does — otherwise has SQLAlchemy correlate the subquery's own
    ``Series`` to the outer one, leaving it with no FROM at all and raising rather than
    answering. Naming the one table to correlate keeps ``Series`` inside the subquery
    whatever the caller joined outside it.
    """
    draft_series = (
        select(Series.id)
        .where(Series.id == Event.series_id, Series.published.is_(False))
        .correlate(Event)
        .exists()
    )
    return stmt.where(Event.published.is_(True), ~draft_series)


# -------------------------------------------------------------------------- Leagues


@router.get("/leagues", response_model=list[LeagueOut], summary="The leagues")
async def list_leagues(session: AsyncSession = Depends(get_session)) -> list[League]:
    """Every league, in the order of the site's top row."""
    stmt = select(League).order_by(League.position, League.id)
    return list((await session.execute(stmt)).scalars())


#: A league's year, serialized, for a few seconds — every open act page asks for it after
#: each result of a matchday (issue #100). The answer is the same for everyone who asks:
#: no user, no language, published data only.
_league_seasons: ShortCache[bytes] = ShortCache(lambda: settings.public_cache_seconds)


@router.get("/leagues/{slug}", response_model=LeagueSeason, summary="One year of a league")
async def get_league_season(
    slug: str,
    year: int | None = Query(default=None, description="Year; otherwise the league's current one"),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """A league's series of one year and their events — what `/dsbl` is built from.

    Addressed by **slug**, unlike the rest of this router: the league's path is the
    public URL (`docs/site-structure.md`), stable across years, and the slug is data an
    admin chooses once. Published series and events only, as everywhere here.

    Answered from a short cache keyed by the data's version (`app/cache.py`): many asking
    at once cost one computation, and a change is never served stale.
    """

    async def compute() -> bytes:
        return (await _league_season(session, slug, year)).model_dump_json().encode()

    return Response(await _league_seasons.get((slug, year), compute), media_type="application/json")


async def _league_season(session: AsyncSession, slug: str, year: int | None) -> LeagueSeason:
    league = (await session.execute(select(League).where(League.slug == slug))).scalar_one_or_none()
    if league is None:
        raise Problem(404, "league-not-found", f"League {slug} not found.", league=slug)

    years = list(
        (
            await session.execute(
                select(Series.year)
                .where(
                    Series.league_id == league.id,
                    Series.published.is_(True),
                    Series.year.is_not(None),
                )
                .distinct()
                .order_by(Series.year.desc())
            )
        ).scalars()
    )
    effective_year = (
        year
        if year is not None
        else await current_year(session, published_only=True, league_id=league.id)
    )
    series = list(
        (
            await session.execute(
                select(Series)
                .where(
                    Series.league_id == league.id,
                    Series.published.is_(True),
                    Series.year == effective_year,
                )
                .order_by(Series.level.nulls_last(), Series.name)
            )
        ).scalars()
    )
    events = (
        list(
            (
                await session.execute(
                    _only_public_events(
                        select(Event)
                        .options(*_EVENT_LOAD)
                        .where(Event.series_id.in_([s.id for s in series]))
                        .order_by(Event.starts_on.nulls_last(), Event.matchday, Event.id)
                    )
                )
            ).scalars()
        )
        if series
        else []
    )
    clubs_of, every_club = await _registered_clubs(session, [s.id for s in series])
    teams_of = await entered_teams(session, [s.id for s in series])
    return LeagueSeason(
        league=LeagueOut.model_validate(league),
        year=effective_year,
        years=years,
        series=[
            SeasonSeriesOut(
                **SeriesOut.model_validate(s).model_dump(),
                clubs=clubs_of.get(s.id, []),
                racing_started=await series_racing_started(session, s.id),
                teams=[SeasonTeamOut.model_validate(t) for t in teams_of.get(s.id, [])],
            )
            for s in series
        ],
        events=[_event_out(e) for e in events],
        clubs=every_club,
    )


async def _registered_clubs(
    session: AsyncSession, series_ids: list[int]
) -> tuple[dict[int, list[ClubOut]], list[ClubOut]]:
    """Series ID -> the clubs registered and accepted for it, by name (Story B-14) — and
    every one of them once, in the same order: one query, so the database's name order
    holds across the series too."""
    if not series_ids:
        return {}, []
    rows = (
        await session.execute(
            select(Team.series_id, Club)
            .join(Club, Team.club_id == Club.id)
            .where(
                Team.series_id.in_(series_ids),
                Team.event_id.is_(None),
                Team.status == TeamStatus.ACCEPTED,
            )
            .order_by(Club.name, Club.id)
        )
    ).all()
    clubs: dict[int, list[ClubOut]] = {}
    every: dict[int, ClubOut] = {}
    for series_id, club in rows:
        out = every.setdefault(club.id, ClubOut.model_validate(club))
        clubs.setdefault(series_id, []).append(out)
    return clubs, list(every.values())


# -------------------------------------------------------------------------- Series


@router.get("/series", response_model=list[SeriesOut], summary="Series of a year")
async def list_series(
    year: int | None = Query(default=None, description="Year; otherwise the current one"),
    all_years: bool = Query(
        default=False, description="Every year, newest first — the page /series (Story B-16)"
    ),
    session: AsyncSession = Depends(get_session),
) -> list[Series]:
    """A series is a set of events that are scored together. Published ones only."""
    if all_years:
        return await published_series_of_every_year(session)
    effective_year = year if year is not None else await current_year(session, published_only=True)
    stmt = (
        select(Series)
        .where(Series.published.is_(True))
        .order_by(Series.level.nulls_last(), Series.name)
    )
    if effective_year is not None:
        stmt = stmt.where(Series.year == effective_year)
    return list((await session.execute(stmt)).scalars())


@router.get("/series/{series_id}/table", response_model=SeriesTable)
async def get_series_table(
    series_id: int,
    session: AsyncSession = Depends(get_session),
    user: User | None = Depends(optional_user),
) -> SeriesTable:
    """The series standings table: the placements of all matchdays, summed. Lower is better.

    Anyone who missed a matchday gets participant count + 1 for that matchday — failing to
    compete must never be better than competing and placing last.
    """
    series = (
        await session.execute(
            # An unpublished series is not a 403 but a 404: a draft's existence is itself
            # not public.
            select(Series).where(Series.id == series_id, Series.published.is_(True))
        )
    ).scalar_one_or_none()
    if series is None:
        raise await lookup.hidden(session, Series, series_id, user)

    events = list(
        (
            await session.execute(
                _only_public_events(
                    select(Event)
                    .options(*_EVENT_LOAD)
                    .where(Event.series_id == series.id)
                    .order_by(Event.matchday.nulls_last(), Event.starts_on)
                )
            )
        ).scalars()
    )
    matchday_by_event = {event.id: event.matchday for event in events}
    teams = await _teams_of_series(session, series.id)

    rows = []
    for row in await compute_series(session, series.id):
        # Only published matchdays are broken out. The **points** still come from every
        # event of the series — that is the sporting truth, and a sailed matchday someone
        # forgot to publish must not silently change a standing — but its column would
        # give away an event the visitor is not meant to see yet.
        acts = {
            matchday_by_event[event_id] or 0: rank
            for event_id, rank in row.event_ranks.items()
            if event_id in matchday_by_event
        }
        rows.append(
            SeriesStandingRow(
                rank=row.rank,
                team=teams[row.team_id],
                points=row.points,
                ranks_by_matchday=acts,
                missed_matchdays=sorted(
                    matchday_by_event[event_id] or 0
                    for event_id in row.missed_events
                    if event_id in matchday_by_event
                ),
                events_sailed=row.events_sailed,
            )
        )

    return SeriesTable(
        series=SeriesOut.model_validate(series),
        rows=rows,
        events=[_event_out(event) for event in events],
    )


# -------------------------------------------------------------------------- Live


#: The one topic a browser may listen to. Live is an event — a series only has one that is.
_LIVE_TOPIC = re.compile(r"^event:(?P<id>\d+)$")


@router.get(
    "/live",
    summary="Live updates for one event",
    # Deliberately kept out of the OpenAPI document: the generated client would turn a
    # text/event-stream into a query hook that resolves once, with a body it cannot parse
    # — a trap, not a convenience. The browser side is `EventSource` in
    # `web/src/api/useLive.ts`, which is the one place this path is written by hand.
    include_in_schema=False,
)
async def live_stream(
    topic: str = Query(description="`event:{id}`"),
    last_event_id: int | None = Header(default=None, alias="Last-Event-ID"),
    session: AsyncSession = Depends(get_session),
) -> StreamingResponse:
    """Server-Sent Events: a ``change`` frame whenever the event's data changed — Story B-5.

    The frame carries a version, never the data: the browser refetches through the
    generated client, so this stream can never disagree with the tables it announces.

    A draft has no stream, and "draft" is the public router's own predicate,
    ``_only_public_events`` — the event published **and** its series not a draft — so
    this endpoint cannot leak an event the calendar hides.
    """
    match = _LIVE_TOPIC.match(topic)
    if match is None:
        raise Problem(422, "live-topic-invalid", "A live topic is `event:{id}`.", topic=topic)
    event_id = int(match["id"])
    stmt = _only_public_events(select(Event.id).where(Event.id == event_id))
    if (await session.execute(stmt)).scalar_one_or_none() is None:
        raise Problem(404, "event-not-found", f"Event {event_id} not found.")

    return StreamingResponse(
        hub.stream(topic, last_event_id=last_event_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            # nginx-style proxies buffer responses by default, which turns a stream into
            # a response that arrives when the connection closes. This header asks them
            # not to; the browser's polling fallback covers the ones that ignore it.
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/live/now", response_model=LiveNowOut, summary="Where /live should lead now")
async def get_live_now(session: AsyncSession = Depends(get_session)) -> LiveNowOut:
    """The running event, else the next published date — Story B-5.

    The live page must never open on an empty table: if nothing is being sailed right
    now, it leads to the next date instead. Published events only, as everywhere here.
    """
    public_events = _only_public_events(select(Event).options(*_EVENT_LOAD))
    running = (
        await session.execute(
            public_events.where(Event.status == EventStatus.LIVE)
            .order_by(Event.starts_on.nulls_last(), Event.id)
            .limit(1)
        )
    ).scalar_one_or_none()
    if running is not None:
        return LiveNowOut(event=_event_out(running), running=True)

    upcoming = (
        await session.execute(
            public_events.where(
                Event.status == EventStatus.PLANNED,
                Event.starts_on.is_not(None),
                Event.starts_on >= date.today(),
            )
            .order_by(Event.starts_on, Event.id)
            .limit(1)
        )
    ).scalar_one_or_none()
    return LiveNowOut(event=_event_out(upcoming) if upcoming else None, running=False)


# -------------------------------------------------------------------------- Clubs


#: Story A-13 — the columns this list may be sorted by.
@router.get("/clubs", response_model=Page[ClubOut])
async def list_clubs(
    year: int | None = Query(default=None, description="Year; otherwise the current one"),
    series: int | None = Query(default=None, description="ID of a series"),
    filters: ClubFilter = ListDepends(ClubFilter),
    params: PageParams = PageInput,
    session: AsyncSession = Depends(get_session),
) -> Page[ClubOut]:
    """Clubs assigned to at least one **published** series in the year.

    A newly created club does **not** appear here as long as it is not assigned to a
    series — and an assignment always applies only to one year. An assignment to a series
    still in draft counts just as little: the club page would otherwise name a competition
    nobody is supposed to know about yet.

    Searchable since Story A-13, and that is the half the visitor notices: the club page
    used to fetch a page of clubs and filter it in the browser, which can only ever find
    what happened to be on the page it was holding. ``q`` narrows, it never widens — a
    club that is not public is not found by naming it either.
    """
    registered = (
        select(Team.club_id)
        .join(Series, Team.series_id == Series.id)
        # A pending club is not yet a participant. We count registration for the series,
        # not participation in a single event.
        .where(
            Team.status == TeamStatus.ACCEPTED,
            Team.event_id.is_(None),
            Series.published.is_(True),
        )
    )
    if series is not None:
        registered = registered.where(Series.id == series)
    else:
        effective_year = (
            year if year is not None else await current_year(session, published_only=True)
        )
        if effective_year is None:
            return empty_page(params)
        registered = registered.where(Series.year == effective_year)

    # `IN`, not a join and `DISTINCT`: a club registered in two series would otherwise come
    # twice, and Postgres cannot `DISTINCT` a row holding a JSON column (`expense_policy`).
    stmt = select(Club).where(Club.id.in_(registered))
    return await paginate(
        session,
        filters.sort(filters.filter(stmt)),
        params,
        transformer=lambda clubs: [ClubOut.model_validate(club) for club in clubs],
    )


@router.get(
    "/clubs/mine",
    response_model=list[MyClubOut],
    tags=["membership"],
    summary="The clubs this account belongs to or may manage",
)
async def my_clubs(
    session: AsyncSession = Depends(get_session),
    acting: User = Depends(current_user),
) -> list[MyClubOut]:
    """Stories B-10 and V-12: one request for "the clubs that are something to me".

    Two independent relationships, both reported, because the two screens reading this
    need different ones — `/clubs` lists what someone *belongs to*, `/club` opens what
    they may *act for* — and because they genuinely do not imply each other. Deciding
    here which of the two counts would force the other screen into a second endpoint.

    **`admin` gets no shortcut.** The role may manage every club, but this route answers
    "mine", not "all": handing an administrator eighteen clubs would make the club screen
    a worse copy of the admin screen and bury the one club they actually sail for. The
    admin screen is where all eighteen belong.

    Registered above `/clubs/{club_id}` on purpose — Starlette matches in registration
    order, so "mine" would otherwise be read as a club id (the same reason
    `sailors.me_router` is included before `public.router` in `app/main.py`).
    """
    member_of = authz.list_objects(acting, Relation.MEMBER, ObjectType.CLUB)
    manages = authz.list_objects(acting, Relation.MANAGER, ObjectType.CLUB)
    administers = authz.list_objects(acting, Relation.ADMIN, ObjectType.CLUB)
    club_ids = member_of | manages
    if not club_ids:
        return []

    clubs = list(
        (
            await session.execute(select(Club).where(Club.id.in_(club_ids)).order_by(Club.name))
        ).scalars()
    )

    # Series registrations only — a `Team` with an `event_id` is an entry in one event and
    # carries no squad (Story V-1), so offering it would produce a panel every save
    # refuses.
    rows = (
        await session.execute(
            select(Team.id, Team.club_id, Series, func.count(TeamMembership.id))
            .join(Series, Team.series_id == Series.id)
            .outerjoin(TeamMembership, TeamMembership.team_id == Team.id)
            .where(Team.club_id.in_(club_ids), Team.event_id.is_(None))
            .group_by(Team.id, Team.club_id, Series.id)
            .order_by(Series.year.desc(), Series.name)
        )
    ).all()

    teams_by_club: dict[int, list[MyTeamOut]] = {}
    registration_by_series: dict[tuple[int, int], int] = {}
    for team_id, club_id, series, squad_size in rows:
        registration_by_series[(club_id, series.id)] = team_id
        teams_by_club.setdefault(club_id, []).append(
            MyTeamOut(
                team_id=team_id,
                series=MySeriesOut.model_validate(series, from_attributes=True),
                squad_size=squad_size,
                squad_min=series.squad_min,
                squad_max=series.squad_max,
            )
        )

    # Event entries — the rows a lineup is set on (Stories V-2, V-12). Drafts included:
    # the participants of an unpublished event are exactly the people who have to line
    # up before it is published, and a `team_manager` sees only their own clubs here.
    entries = (
        await session.execute(
            select(
                Team.id,
                Team.club_id,
                Team.number,
                Team.name,
                Event,
                Series,
                func.count(TeamMembership.id),
            )
            .join(Event, Team.event_id == Event.id)
            .outerjoin(Series, Event.series_id == Series.id)
            .outerjoin(TeamMembership, TeamMembership.team_id == Team.id)
            .where(Team.club_id.in_(club_ids), Team.status == TeamStatus.ACCEPTED)
            .group_by(Team.id, Event.id, Series.id)
            .order_by(Event.starts_on.is_(None), Event.starts_on, Event.title, Team.number)
        )
    ).all()
    # Story V-12: the row that waits carries what the section's badge counts for it — the
    # same functions, for the clubs whose organizer the badge is for.
    managed = sorted(manages & club_ids)
    short_squads = {team for _, team in await registrations.squads_below_min(session, managed)}
    uncrewed = {team for _, team, _ in await registrations.entries_without_crew(session, managed)}

    # Story V-12: upcoming first, the soonest on top, then the most recent — a stable sort,
    # so the query's order breaks ties.
    today = date.today()
    entries.sort(key=lambda row: upcoming_first([(row[4].starts_on, row[4].ends_on)], today))
    # An event in no series has its squad on the club's first team there (Story VA-13).
    first_entry = {
        (club_id, event.id): team_id
        for team_id, club_id, number, _, event, _, _ in entries
        if number == 1
    }
    events_by_club: dict[int, list[MyEventOut]] = {}
    # A squad sails the events it is drawn on: a registration the club's events in its
    # series, a stand-alone event's squad that event (Story V-12's order of *Squads*).
    spans: dict[int, list[tuple[date | None, date | None]]] = {}
    standalone: list[tuple[int, int, Event, int]] = []
    for team_id, club_id, number, name, event, series, size in entries:
        squad_team_id = (
            registration_by_series.get((club_id, series.id))
            if series is not None
            else first_entry.get((club_id, event.id))
        )
        if series is not None and squad_team_id is None:
            # Entered in a series event without being registered for the series — the
            # lineup endpoint refuses that anyway (`squad_team`); nothing to draw from.
            continue
        spans.setdefault(squad_team_id, []).append((event.starts_on, event.ends_on))
        if series is None and number == 1:
            standalone.append((team_id, club_id, event, size))
        events_by_club.setdefault(club_id, []).append(
            MyEventOut(
                event_id=event.id,
                slug=event.slug,
                title=event.title,
                starts_on=event.starts_on,
                ends_on=event.ends_on,
                status=event.status,
                published=event.published,
                matchday=event.matchday,
                crew_size=event.crew_size,
                series=(
                    MySeriesOut.model_validate(series, from_attributes=True)
                    if series is not None
                    else None
                ),
                team_id=team_id,
                squad_team_id=squad_team_id if squad_team_id is not None else team_id,
                number=number,
                team_name=name,
                needs=[NeedCode.CREW_MISSING] if team_id in uncrewed else [],
            )
        )

    squads_by_club: dict[int, list[tuple[tuple, MySquadOut]]] = {}
    for team_id, club_id, series, squad_size in rows:
        dates = spans.get(team_id) or []
        # No event yet: dated by nothing but its year — still to come only when the year
        # lies ahead, else among what is over, as of its year's end (decided 2026-12-31:
        # an invented 1 January–31 December put a season without events on top).
        key = upcoming_first(dates, today)
        if not dates and series.year:
            first, last = date(series.year, 1, 1), date(series.year, 12, 31)
            key = (0, first.toordinal()) if first > today else (1, -last.toordinal())
        squads_by_club.setdefault(club_id, []).append(
            (
                key,
                MySquadOut(
                    team_id=team_id,
                    title=series.name,
                    series=MySeriesOut.model_validate(series, from_attributes=True),
                    starts_on=min((s for s, _ in dates if s), default=None),
                    ends_on=max((e or s for s, e in dates if s), default=None),
                    squad_size=squad_size,
                    squad_min=series.squad_min,
                    squad_max=series.squad_max,
                    needs=[NeedCode.SQUAD_BELOW_MIN] if team_id in short_squads else [],
                ),
            )
        )
    for team_id, club_id, event, squad_size in standalone:
        squads_by_club.setdefault(club_id, []).append(
            (
                upcoming_first([(event.starts_on, event.ends_on)], today),
                MySquadOut(
                    team_id=team_id,
                    title=event.title,
                    event_id=event.id,
                    starts_on=event.starts_on,
                    ends_on=event.ends_on,
                    squad_size=squad_size,
                    squad_min=event.squad_min,
                    squad_max=event.squad_max,
                ),
            )
        )

    return [
        MyClubOut(
            club=ClubOut.model_validate(club, from_attributes=True),
            is_member=club.id in member_of,
            may_manage=club.id in manages,
            may_admin=club.id in administers,
            teams=teams_by_club.get(club.id, []),
            events=events_by_club.get(club.id, []),
            squads=[
                squad
                # Stable: equal keys keep the queries' order (the reader's collation).
                for _, squad in sorted(squads_by_club.get(club.id, []), key=lambda pair: pair[0])
            ],
        )
        for club in clubs
    ]


@router.get("/clubs/{club_id}", response_model=ClubDetail)
async def get_club(
    club_id: int,
    year: int | None = Query(default=None, description="Year; otherwise the current one"),
    session: AsyncSession = Depends(get_session),
) -> ClubDetail:
    """The club page: master data, emblem, brief description, and teams.

    A club can participate in multiple series — so this is a list. The events of a series
    appear under their team; events hosted by the club without a series appear separately.
    """
    club = await get_or_404(session, Club, club_id)

    effective_year = year if year is not None else await current_year(session, published_only=True)

    teams: list[ClubTeamOut] = []
    if effective_year is not None:
        rows = (
            await session.execute(
                select(Team, Series)
                .join(Series, Team.series_id == Series.id)
                .where(
                    Team.club_id == club.id,
                    Team.event_id.is_(None),
                    Series.year == effective_year,
                    Series.published.is_(True),
                    Team.status == TeamStatus.ACCEPTED,
                )
                .order_by(Series.level.nulls_last(), Series.name)
            )
        ).all()

        squad = await _squad(session, [team.id for team, _ in rows])
        events_by_team = await _events_by_team(
            session, club.id, [(team.id, team.series_id) for team, _ in rows]
        )
        teams = [
            ClubTeamOut(
                id=team.id,
                name=team.name,
                series=SeriesOut.model_validate(series),
                members=squad.get(team.id, []),
                events=events_by_team.get(team.id, []),
            )
            for team, series in rows
        ]

    # Events without a series cannot be grouped under a team — they appear separately:
    # those the club hosts or enters (Story B-11).
    standalone_events = (
        (
            await session.execute(
                _only_public_events(
                    select(Event)
                    .options(*_EVENT_LOAD)
                    .where(
                        Event.series_id.is_(None),
                        or_(
                            Event.host_club_id == club.id,
                            Event.id.in_(club_page.entered_events(club.id)),
                        ),
                    )
                    .order_by(Event.starts_on)
                )
            )
        )
        .scalars()
        .all()
    )
    standalone = [ClubEventOut(event=_event_out(e)) for e in standalone_events]

    # "How did they do" (Story B-11): computed on read, never stored.
    entries = [entry for team in teams for entry in team.events] + standalone
    placings, scores = await club_page.event_placings(
        session, club.id, [(entry.event.id, entry.event.status) for entry in entries]
    )
    for entry in entries:
        entry.placings = [ClubPlacingOut(**vars(p)) for p in placings.get(entry.event.id, [])]
    places = await club_page.series_places(
        session, [(team.id, team.series.id) for team in teams], scores
    )
    for team in teams:
        team.rank, team.of = places.get(team.id, (None, None))

    header = await club_page.header_of(session, club)
    return ClubDetail(
        **ClubOut.model_validate(club).model_dump(),
        teams=teams,
        events=standalone,
        header=PictureOut.of(header) if header is not None else None,
    )


@router.get("/clubs/{club_id}/logo", summary="A club's crest")
async def get_club_logo(
    club_id: int,
    w: int | None = Query(
        default=None, ge=1, le=4096, description="As WebP, at most this many px (Story B-23)"
    ),
) -> Response:
    """Serves the uploaded crest — Story V-3.

    Public, like the rest of this router: a club emblem is on every table row and every
    matchday card. No placeholder is invented here (same as the sailor photo): a club
    without an uploaded crest simply has no file, and its `logo_url` then either points at
    an external image or is empty, which the frontend already handles by showing the
    abbreviation.

    Needs no database round-trip — the file's presence answers the question. A club id
    that does not exist and a club without a crest are the same 404 here.

    ``w``: the crest as WebP in the size it is drawn, transparency kept (Story B-23) —
    without it the stored PNG, as every consumer had it.
    """
    found = await sized.respond_sized(crest_key(club_id), "image/png", w, alpha=True)
    if found is None:
        raise Problem(404, "club-crest-not-found", "This club has no uploaded crest.")
    return found


# ----------------------------------------------------------------------- Sailors


@router.get("/people/{person_id}", response_model=PersonDetail)
async def get_person(
    person_id: int,
    year: int | None = Query(default=None, description="Year; otherwise the current one"),
    session: AsyncSession = Depends(get_session),
    acting: User | None = Depends(optional_user),
) -> PersonDetail:
    """The sailor page: which club and series someone is registered with, where they compete.

    Two levels: the **series registration** (squad) and the **lineup for a single event**.
    Being on the squad does not mean sailing every event.

    Deliberately no email or birth year — same as on the club page.

    A sailor who switched their page off (Story S-4) gets the **same** 404 as nobody at
    all, so the page does not confirm to a guesser that the person exists; the people
    connected to them (`connected_to_person`) still open it.
    """
    person = (
        await session.execute(select(Person).where(Person.id == person_id))
    ).scalar_one_or_none()
    if person is None or (
        not person.profile_public and not await connected_to_person(session, acting, person)
    ):
        raise Problem(404, "person-not-found", "This person is not registered.", id=person_id)

    effective_year = year if year is not None else await current_year(session, published_only=True)
    teams: list[PersonTeamOut] = []
    events: list[PersonEventOut] = []

    if effective_year is not None:
        rows = (
            await session.execute(
                select(TeamMembership, Team, Club, Series)
                .join(Team, TeamMembership.team_id == Team.id)
                .join(Club, Team.club_id == Club.id)
                .join(Series, Team.series_id == Series.id)
                .where(
                    TeamMembership.person_id == person.id,
                    Team.event_id.is_(None),
                    Series.year == effective_year,
                    Series.published.is_(True),
                    Team.status == TeamStatus.ACCEPTED,
                )
                .order_by(Series.level.nulls_last(), Series.name)
            )
        ).all()
        teams = [
            PersonTeamOut(
                team_id=team.id,
                role=membership.role,
                club=ClubOut.model_validate(club),
                series=SeriesOut.model_validate(series),
            )
            for membership, team, club, series in rows
        ]

        lineups = (
            await session.execute(
                _only_public_events(
                    select(EventCrew, Event)
                    .join(Event, EventCrew.event_id == Event.id)
                    .options(*_EVENT_LOAD)
                    .where(EventCrew.person_id == person.id)
                    .order_by(Event.starts_on)
                )
            )
        ).all()
        events = [
            PersonEventOut(event=_event_out(event), team_id=crew.team_id, role=crew.role)
            for crew, event in lineups
        ]

    return PersonDetail(
        id=person.id,
        first_name=person.first_name,
        last_name=person.last_name,
        profile_public=person.profile_public,
        teams=teams,
        events=events,
    )


# ----------------------------------------------------------------------- Events


#: Story A-13 — the columns this list may be sorted by.
@router.get("/events", response_model=Page[EventOut])
async def list_events(
    year: int | None = Query(default=None, description="Year of the series"),
    series: int | None = Query(default=None, description="ID of a series"),
    filters: PublicEventFilter = ListDepends(PublicEventFilter),
    params: PageParams = PageInput,
    session: AsyncSession = Depends(get_session),
) -> Page[EventOut]:
    """The public calendar. Paged since Story A-13 — it gains a season every year.

    Searching it stays on the server for the same reason the paging does: a draft event
    is not in the answer at all, so a term that names one finds nothing here however it
    is spelled.
    """
    stmt = _only_public_events(select(Event).options(*_EVENT_LOAD))
    if series is not None:
        stmt = stmt.where(Event.series_id == series)
    elif year is not None:
        stmt = stmt.join(Series, Event.series_id == Series.id).where(Series.year == year)
    return await paginate(
        session,
        filters.sort(filters.filter(stmt)),
        params,
        transformer=lambda events: [_event_out(e) for e in events],
    )


@router.get("/events/{event_id}", response_model=EventDetail)
async def get_event(
    event_id: int,
    session: AsyncSession = Depends(get_session),
    user: User | None = Depends(optional_user),
) -> EventDetail:
    event = await _event_by_id(session, event_id, user)
    teams = await _teams_of_event(session, event.id)

    scores = await compute_event(session, event.id)
    races_total = await _count_races(session, event.id)
    # Get the race ID -> race number mapping once, rather than repeatedly for each team.
    sequences = await _race_sequences(session, event.id)
    flights = await race_flights(session, event.id)
    penalty_notes = dict(
        (
            await session.execute(
                select(Team.id, Team.penalty_note).where(
                    Team.event_id == event.id, Team.penalty_note.is_not(None)
                )
            )
        ).all()
    )

    rows = [
        EventStandingRow(
            rank=score.rank,
            team=teams[score.team_id],
            total=score.total,
            net=score.net,
            races_scored=len(score.points_by_race),
            points_by_race={
                sequences[race_id]: points for race_id, points in score.points_by_race.items()
            },
            points_by_flight=points_by_flight(score, flights),
            discarded_races=sorted(sequences[race_id] for race_id in score.discarded_races),
            penalty_points=score.penalty,
            penalty_note=penalty_notes.get(score.team_id) if score.penalty else None,
        )
        for score in scores
        if score.team_id in teams
    ]

    return EventDetail(
        event=_event_out(event),
        standings=rows,
        races_total=races_total,
        races_scored=await _count_scored_races(session, event.id),
    )


@router.get(
    "/events/{event_id}/access",
    response_model=EventAccess,
    summary="What the person asking may do on this event",
)
async def get_event_access(
    event_id: int,
    session: AsyncSession = Depends(get_session),
    user: User | None = Depends(optional_user),
) -> EventAccess:
    """Story WL-2: the race committee's tools appear on the events a person runs.

    A request of its own rather than a field on the event detail: the detail is the same
    for everyone and cached as such, this answer depends on who asks. Same visibility as
    the detail — what a visitor cannot see is a 404 — except a draft, answered to its
    own organizers and race officers.
    """
    try:
        event = await _event_by_id(session, event_id)
    except Problem:
        # A draft is answered to those who run it — the organizer's screen asks about the
        # 2027 acts long before they are published (VA-14) — and stays a 404 for anyone
        # else, so its existence is still not public.
        event = await session.get(Event, event_id, options=list(_EVENT_LOAD))
        if (
            event is None
            or user is None
            or not authz.check(user, Relation.MANAGER, Relation.RACE_OFFICER, on=event)
        ):
            raise
    if user is None:
        return EventAccess()
    manage = authz.check(user, Relation.MANAGER, on=event)
    return EventAccess(
        record_results=event.results_source != ResultsSource.SAP
        and authz.check(user, Relation.RACE_OFFICER, on=event),
        control=authz.check(user, Relation.MANAGER, Relation.RACE_OFFICER, on=event),
        manage=manage,
        sap=manage and sap_configured(),
        announce_as=issuers_for(user, event),
    )


@router.get(
    "/events/{event_id}/crew",
    response_model=EventCrewList,
    summary="Who sails for each team at this matchday",
)
async def get_event_crew(
    event_id: int,
    session: AsyncSession = Depends(get_session),
) -> EventCrewList:
    """The lineups of one matchday, per team — Story B-12.

    Public, with no login: whoever is entered is named on the pairing list, the results and
    the standings anyway, so putting the lineup behind a session would hide nothing. Club
    **membership** is the private thing (Story V-10), and this is not that.

    A team that is entered but has nobody named yet is listed with an **empty** crew rather
    than left out — "not named yet" is the answer to the question, while a missing row would
    read as "this club is not sailing here".

    Separate from ``get_event`` on purpose: the standings are what the page opens with, and
    every visitor would otherwise pay for a join most of them never look at.
    """
    event = await _event_by_id(session, event_id)
    teams = await _teams_of_event(session, event.id)

    rows = (
        await session.execute(
            select(EventCrew, Person)
            .join(Person, EventCrew.person_id == Person.id)
            .where(EventCrew.event_id == event.id)
            .order_by(*announce_order(EventCrew.role))
        )
    ).all()

    crew_by_team: dict[int, list[MemberOut]] = {}
    for crew, person in rows:
        crew_by_team.setdefault(crew.team_id, []).append(MemberOut.of(person, crew.role))

    return EventCrewList(
        event=_event_out(event),
        teams=[
            TeamCrewOut(team=team, crew=crew_by_team.get(team.id, []))
            # The entries come in name order (`participation.event_entries`).
            for team in teams.values()
        ],
    )


@router.get(
    "/events/{event_id}/documents",
    response_model=list[EventDocumentOut],
    summary="The documents on an event's notice board",
)
async def list_event_documents(
    event_id: int,
    session: AsyncSession = Depends(get_session),
) -> list[EventDocument]:
    """Notice of race, sailing instructions, notices — as links to where they were
    published (Story A-14), in the source's own order. A draft event is a 404 here too."""
    event = await _event_by_id(session, event_id)
    return list(
        (
            await session.execute(
                select(EventDocument)
                .where(EventDocument.event_id == event.id)
                .order_by(EventDocument.position, EventDocument.id)
            )
        ).scalars()
    )


@router.get(
    "/series/{series_id}/documents",
    response_model=list[EventDocumentOut],
    summary="The documents on a series' notice board",
)
async def list_series_documents(
    series_id: int,
    session: AsyncSession = Depends(get_session),
) -> list[EventDocument]:
    """The season's own documents — the notice of race of the whole league year — as links
    to where they were published (Story A-14); an act's are on the act. A draft series is a
    404, as anywhere public."""
    series = (
        await session.execute(
            select(Series).where(Series.id == series_id, Series.published.is_(True))
        )
    ).scalar_one_or_none()
    if series is None:
        raise Problem(404, "series-not-found", f"Series {series_id} not found.", id=series_id)
    return list(
        (
            await session.execute(
                select(EventDocument)
                .where(EventDocument.series_id == series.id)
                .order_by(EventDocument.position, EventDocument.id)
            )
        ).scalars()
    )


@router.get(
    "/events/{event_id}/announcements",
    response_model=list[AnnouncementOut],
    summary="The announcements on an event's notice board",
)
async def list_event_announcements(
    event_id: int,
    session: AsyncSession = Depends(get_session),
) -> list[AnnouncementOut]:
    """What the race committee, the jury and the organizer announced, newest first
    (Story VA-11). A draft event is a 404 here too; the live stream tells an open page
    when a new one arrives."""
    event = await _event_by_id(session, event_id)
    return [
        announcement_out(a)
        for a in (
            await session.execute(
                select(EventAnnouncement)
                .options(selectinload(EventAnnouncement.author))
                .where(EventAnnouncement.event_id == event.id)
                .order_by(EventAnnouncement.number.desc())
            )
        ).scalars()
    ]


def announcement_out(announcement: EventAnnouncement) -> AnnouncementOut:
    return AnnouncementOut(
        id=announcement.id,
        event_id=announcement.event_id,
        number=announcement.number,
        issuer=AnnouncementIssuer(announcement.issuer),
        title=announcement.title,
        body=announcement.body,
        created_at=announcement.created_at,
        author=announcement.author.display_name if announcement.author else None,
    )


@router.get("/events/{event_id}/pairing", response_model=PairingList)
async def get_pairing(
    event_id: int,
    session: AsyncSession = Depends(get_session),
) -> PairingList:
    """The pairing list: which team sails when on which boat."""
    event = await _event_by_id(session, event_id)
    teams = await _teams_of_event(session, event.id)

    boats = list(
        (
            await session.execute(
                select(Boat).where(Boat.event_id == event.id).order_by(Boat.number)
            )
        ).scalars()
    )
    boat_number = {boat.id: boat.number for boat in boats}

    stmt = (
        select(Race, RaceEntry, Flight)
        .join(Flight, Race.flight_id == Flight.id)
        .join(RaceEntry, RaceEntry.race_id == Race.id)
        .where(Flight.event_id == event.id)
        .order_by(Race.sequence)
    )
    rows: dict[int, PairingRow] = {}
    for race, entry, flight in (await session.execute(stmt)).all():
        if entry.team_id not in teams:
            continue
        row = rows.get(race.sequence)
        if row is None:
            row = PairingRow(
                sequence=race.sequence,
                flight=flight.number,
                race_in_flight=race.number_in_flight,
                status=race.status,
                teams_by_boat={},
            )
            rows[race.sequence] = row
        row.teams_by_boat[boat_number[entry.boat_id]] = teams[entry.team_id]

    return PairingList(
        event=_event_out(event),
        boats=[BoatOut.model_validate(boat) for boat in boats],
        races=[rows[key] for key in sorted(rows)],
    )


@router.get(
    "/events/{event_id}/pairing.pdf",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}, "description": "The printable list"}},
    summary="Pairing list as PDF",
)
async def download_pairing_pdf(
    event_id: int,
    team: int | None = Query(
        default=None,
        description="Print only this team's own page instead of the whole sheet",
    ),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """The pairing list as the sheet that is printed and handed out (Story B-3).

    Same data as ``get_pairing``, same visibility — a draft is a 404 here as it is
    everywhere public. It is rendered by the Java tool that owns the print layout; see
    ``app.pairing.pdf`` for why this one may run inside a request while a draw may not.

    With ``team``, the answer is that club's own page: its races marked and the teams it
    shares a shuttle with. That is the sheet one crew wants — finding its page among
    eighteen is what a crew does at the dock, in the wind, on paper.
    """
    event = await _event_by_id(session, event_id)

    try:
        request = await stored_pairing(session, event, title=_pdf_title(event), team_id=team)
    except TeamNotInPairing as error:
        raise Problem(
            404,
            "team-not-in-pairing-list",
            "This team has no place in the pairing list of this event.",
            event_id=event.id,
            team_id=team,
        ) from error
    if request is None:
        raise Problem(
            404,
            "pairing-list-missing",
            "This event has no pairing list yet, so there is nothing to print.",
            event_id=event.id,
        )

    pdf = await render_pdf(request)

    # A crew's own sheet is named after the club, so eighteen downloads in one folder stay
    # apart. `request.team_index` is set exactly when `team` was given.
    name = event.slug
    if request.team_index is not None:
        name = f"{event.slug}-{slugify(request.teams[request.team_index])}"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{name}-pairing-list.pdf"'},
    )


# ---------------------------------------------------------------------- Helpers


def _pdf_title(event: Event) -> str:
    """What is printed above the grid.

    The series carries the year and the league, the event the occasion — on a sheet pinned
    to a clubhouse wall, neither alone says which matchday it is.
    """
    if event.series is not None:
        return f"{event.series.name} — {event.title}"
    return event.title


async def _event_by_id(session: AsyncSession, event_id: int, user: User | None = None) -> Event:
    """The event, if a visitor may see it — a draft is a 404 here, like anywhere public
    (to the league office one that says so, given ``user``)."""
    event = (
        await session.execute(
            _only_public_events(select(Event).options(*_EVENT_LOAD).where(Event.id == event_id))
        )
    ).scalar_one_or_none()
    if event is None:
        raise await lookup.hidden(session, Event, event_id, user)
    return event


async def _teams_of_event(session: AsyncSession, event_id: int) -> dict[int, TeamOut]:
    """The teams participating in this event.

    Event standings and pairing list depend on the event — so do the teams in them.
    If no one participates, both remain empty.
    """
    return _team_outs(await event_entries(session, event_id, with_club=True))


async def _teams_of_series(session: AsyncSession, series_id: int) -> dict[int, TeamOut]:
    """Everything in the series — registrations and participations — indexed by ID.

    The series standings table is at the registration level. A participation without
    registration would be against the rules, but would still generate a row. To give it
    a name, both levels are included in this mapping.
    """
    return await _as_teamout(
        session, Team.series_id == series_id, Team.status == TeamStatus.ACCEPTED
    )


async def _as_teamout(session: AsyncSession, *conditions) -> dict[int, TeamOut]:
    result = await session.execute(select(Team).options(selectinload(Team.club)).where(*conditions))
    return _team_outs(result.scalars())


def _team_outs(teams: Iterable[Team]) -> dict[int, TeamOut]:
    return {
        team.id: TeamOut(
            id=team.id, name=team.name, club=ClubOut.model_validate(team.club), number=team.number
        )
        for team in teams
    }


async def _squad(session: AsyncSession, team_ids: list[int]) -> dict[int, list[MemberOut]]:
    """The registered members of each team.

    No email or birth year: names appear on every results list anyway, contact data do not
    belong on a public page.
    """
    if not team_ids:
        return {}

    rows = (
        await session.execute(
            select(TeamMembership, Person)
            .join(Person, TeamMembership.person_id == Person.id)
            .where(TeamMembership.team_id.in_(team_ids))
            .order_by(*announce_order(TeamMembership.role))
        )
    ).all()

    by_team: dict[int, list[MemberOut]] = {}
    for membership, person in rows:
        by_team.setdefault(membership.team_id, []).append(MemberOut.of(person, membership.role))
    return by_team


async def _events_by_team(
    session: AsyncSession, club_id: int, teams: list[tuple[int, int]]
) -> dict[int, list[ClubEventOut]]:
    """The events of a series along with this club's lineups.

    The schedule is tied to the series, not the club: all events are shown, along with who
    from the club sails in them. If no one is assigned yet, the lineup remains empty —
    that is the message, not a missing entry.

    ``teams`` are the **series registrations** of the club; the lineup is tied to **participation**
    in a single event. Both are linked through the club.
    """
    series_ids = {series_id for _, series_id in teams}
    if not series_ids:
        return {}

    events = (
        (
            await session.execute(
                _only_public_events(
                    select(Event)
                    .options(*_EVENT_LOAD)
                    .where(Event.series_id.in_(series_ids))
                    .order_by(Event.starts_on)
                )
            )
        )
        .scalars()
        .all()
    )

    lineups = (
        await session.execute(
            select(EventCrew, Person, Team)
            .join(Person, EventCrew.person_id == Person.id)
            .join(Team, EventCrew.team_id == Team.id)
            .where(Team.club_id == club_id)
            .order_by(Team.number, *announce_order(EventCrew.role))
        )
    ).all()

    # One crew per team the club entered (Story VA-13) — a club's second team is its own
    # crew, never merged into the first's.
    crews_by_event: dict[int, dict[int, ClubCrewOut]] = {}
    for crew, person, team in lineups:
        crews = crews_by_event.setdefault(crew.event_id, {})
        crews.setdefault(team.id, ClubCrewOut(team_id=team.id, team_name=team.name)).members.append(
            MemberOut.of(person, crew.role)
        )

    return {
        team_id: [
            ClubEventOut(
                event=_event_out(event),
                crews=list(crews_by_event.get(event.id, {}).values()),
            )
            for event in events
            if event.series_id == series_id
        ]
        for team_id, series_id in teams
    }


async def _count_races(session: AsyncSession, event_id: int) -> int:
    stmt = (
        select(func.count(Race.id))
        .join(Flight, Race.flight_id == Flight.id)
        .where(Flight.event_id == event_id)
    )
    return int((await session.execute(stmt)).scalar_one())


async def _count_scored_races(session: AsyncSession, event_id: int) -> int:
    """Races of the event for which results are already available."""
    stmt = (
        select(func.count(func.distinct(Race.id)))
        .join(Flight, Race.flight_id == Flight.id)
        .join(RaceEntry, RaceEntry.race_id == Race.id)
        .where(Flight.event_id == event_id, RaceEntry.code.is_not(None))
    )
    return int((await session.execute(stmt)).scalar_one())


async def _race_sequences(session: AsyncSession, event_id: int) -> dict[int, int]:
    """Race ID -> race number (1..48), as shown on results lists."""
    stmt = (
        select(Race.id, Race.sequence)
        .join(Flight, Race.flight_id == Flight.id)
        .where(Flight.event_id == event_id)
    )
    return dict((await session.execute(stmt)).all())


def _event_out(event: Event) -> EventOut:
    host_club = ClubOut.model_validate(event.host_club) if event.host_club else None
    return EventOut(
        id=event.id,
        slug=event.slug,
        title=event.title,
        matchday=event.matchday,
        starts_on=event.starts_on,
        ends_on=event.ends_on,
        status=event.status,
        published=event.published,
        series=SeriesOut.model_validate(event.series) if event.series else None,
        venue=VenueOut.model_validate(event.venue) if event.venue else None,
        host_club=host_club,
        # Without its own logo, the host club's emblem takes its place — taken from the
        # serialized `ClubOut`, not the ORM column, so an uploaded crest (Story V-3,
        # `ClubOut._prefer_uploaded_crest`) wins here too.
        logo_url=event.logo_url or (host_club.logo_url if host_club else None),
        live_url=event.live_url,
        squad_min=event.squad_min,
        squad_max=event.squad_max,
        team_count=event.team_count,
        boat_count=event.boat_count,
        flight_count=event.flight_count,
        teams_per_club=event.teams_per_club,
        races_per_flight=event.races_per_flight if event.boat_count >= 1 else 0,
        crew_size=event.crew_size,
        print_settings=event.print_settings,
        results_source=event.results_source,
        sap_leaderboard=event.sap_leaderboard,
        sap_viewer_url=sap_viewer_url(event),
        results_from_sap=results_from_sap(event),
        sap_leaderboard_url=sap_leaderboard_url(event),
        sap_stale=sap_stale(event),
        sap_synced_at=event.sap_synced_at,
        sap_differences=event.sap_differences or [],
    )
