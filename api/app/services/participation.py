"""Participation: who is registered for a series, and who is entered in an event.

Both are ``Team`` rows; ``event_id`` tells them apart (see ``app/models/org.py``). The
rules live here in one place because four routers need them:

* Whoever enters an act **must be registered for its series**.
* A participation that has already been raced under can no longer be withdrawn.
* When a series event is created, the **same clubs** enter by default as in the series;
  the admin can deviate afterwards.
* A club enters one team, or as many as the event's ``teams_per_club`` allows (Story
  VA-13) — numbered, and all lined up from the club's one squad.
"""

from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app import authz
from app.authz import ObjectRef
from app.models import (
    Club,
    ClubMembership,
    Event,
    EventStatus,
    MembershipStatus,
    Person,
    RaceEntry,
    Team,
    TeamStatus,
)
from app.models.auth import ObjectType, Relation, User
from app.models.base import utcnow
from app.problems import Problem
from app.services import grants
from app.services.audit import EntityType, audit


class ParticipationError(Problem):
    """A participation that isn't allowed to exist like this — a typed 422."""

    def __init__(self, code: str, title: str, **extra: object) -> None:
        super().__init__(422, code, title, **extra)


async def series_registrations(
    session: AsyncSession, series_id: int, *, accepted_only: bool = True
) -> list[Team]:
    """The clubs registered for the series — not their entries in individual acts."""
    stmt = select(Team).where(Team.series_id == series_id, Team.event_id.is_(None))
    if accepted_only:
        stmt = stmt.where(Team.status == TeamStatus.ACCEPTED)
    return list((await session.execute(stmt.order_by(Team.name, Team.id))).scalars())


async def event_entries(
    session: AsyncSession, event_id: int, *, accepted_only: bool = True, with_club: bool = False
) -> list[Team]:
    """The teams entered in this event — the one query for it.

    The pairing list belongs to the event, and so do the teams in it: the draw is among
    those entering *here*, not among everyone registered for the series. Sorted by name so
    the same input always produces the same pairing — a draw has to be reproducible.
    ``with_club`` loads each team's club with it, for a page that names it.
    """
    stmt = select(Team).where(Team.event_id == event_id)
    if with_club:
        stmt = stmt.options(selectinload(Team.club))
    if accepted_only:
        stmt = stmt.where(Team.status == TeamStatus.ACCEPTED)
    return list((await session.execute(stmt.order_by(Team.name, Team.id))).scalars())


async def series_registration(session: AsyncSession, series_id: int, club_id: int) -> Team | None:
    return (
        await session.execute(
            select(Team).where(
                Team.series_id == series_id,
                Team.event_id.is_(None),
                Team.club_id == club_id,
            )
        )
    ).scalar_one_or_none()


async def event_entry(
    session: AsyncSession, event_id: int, club_id: int, number: int = 1
) -> Team | None:
    """The club's team ``number`` in this event — its first unless it enters several."""
    return (
        await session.execute(
            select(Team).where(
                Team.event_id == event_id, Team.club_id == club_id, Team.number == number
            )
        )
    ).scalar_one_or_none()


def team_name(club: Club, number: int = 1) -> str:
    """`KYC (SH)`, and from the second team on `KYC (SH) 2` (Story VA-13)."""
    return club.short_name if number == 1 else f"{club.short_name} {number}"


async def rename_teams(session: AsyncSession, club: Club, called: str) -> None:
    """The club has a new abbreviation; ``called`` is the one before. Its teams carry the
    abbreviation as their name (:func:`team_name`), which every table, pairing list and
    crew page shows — so they follow, in past seasons too (Story A-1). A team named
    otherwise keeps its name."""
    before = Club(short_name=called)
    for team in (await session.scalars(select(Team).where(Team.club_id == club.id))).all():
        if team.name == team_name(before, team.number):
            team.name = team_name(club, team.number)


def membership_of(person: Person, club_id: int) -> ClubMembership | None:
    """The person's row for this club, whatever its status."""
    return next((link for link in person.club_memberships if link.club_id == club_id), None)


async def activate(session: AsyncSession, person: Person, club_id: int) -> None:
    """The person is an active member of this club from now on (Stories V-4, Z-5) — and
    sails for it: the ``club`` edge their permissions walk, and their account's ``member``
    tuple (#52). An invitation or a request there becomes the membership. The one place
    a row turns active, so row and tuple never disagree. Idempotent; who may do it is the
    caller's to check."""
    row = membership_of(person, club_id)
    if row is not None and row.status == MembershipStatus.ACTIVE:
        return  # and so its tuple is written already
    if row is None:
        person.club_memberships.append(
            ClubMembership(club_id=club_id, status=MembershipStatus.ACTIVE)
        )
    else:
        row.status = MembershipStatus.ACTIVE
    await grants.set_member(session, person.user_id, club_id, member=True)
    if row is not None and row.invited_role is not None:
        role, inviter_id = Relation(row.invited_role), row.invited_by_id
        row.invited_role = None
        await _grant_invited_role(session, person, club_id, role, inviter_id)


async def _grant_invited_role(
    session: AsyncSession, person: Person, club_id: int, role: Relation, inviter_id: int | None
) -> None:
    """The role an accepted invitation carried (Stories A-8, V-15), granted by whoever
    invited — only while they may still name it: an inviter no longer the club's admin
    hands on nothing."""
    inviter = await session.get(User, inviter_id) if inviter_id is not None else None
    club = await session.get(Club, club_id)
    if inviter is None or not grants.may_administer(inviter, ObjectType.CLUB, club):
        return
    target = await session.get(User, person.user_id)
    assert target is not None
    if authz.read(target, role, ObjectRef(ObjectType.CLUB, club_id)):
        return
    await grants.grant(session, target, role, ObjectType.CLUB, club_id, actor=inviter)


async def invite_to_organize(
    session: AsyncSession, user: User, club_id: int, role: Relation, *, actor: User
) -> bool:
    """The club's admin names someone who is not an active member of the club its
    ``manager`` or ``admin`` (Stories A-8, V-15): that is an invitation, the role granted
    when they accept (:func:`activate`). ``True`` while it waits; ``False`` when the person
    had asked to join — accepted now, a member, the role theirs to be granted at once.
    Their consent, never the granter's alone."""
    from app.services import people  # people imports this module

    person = await people.person_for(session, user)
    row = membership_of(person, club_id)
    if row is not None and row.status == MembershipStatus.REQUESTED:
        await activate(session, person, club_id)
        audit(session, EntityType.PERSON, person.id, "accept", actor, club_id=club_id)
        return False
    if row is None:
        row = ClubMembership(club_id=club_id, status=MembershipStatus.INVITED)
        person.club_memberships.append(row)
    # A second role named meanwhile: the admin's includes the manager's.
    if row.invited_role != Relation.ADMIN:
        row.invited_role = role
    row.invited_by_id = actor.id
    audit(
        session, EntityType.PERSON, person.id, "invite", actor,
        club_id=club_id, role=str(role),
    )  # fmt: skip
    return True


async def end(
    session: AsyncSession, person: Person, club_id: int, *, actor: User | None
) -> ClubMembership | None:
    """The person's row for the club goes, whatever its status — leaving, removed,
    declined, withdrawn — and with an active one the ``member`` tuple and the person's
    ``admin`` and ``manager`` on the club (Story A-8: they are always members; refused
    for its last admin, ``last-organizer``). Returns the row that went, ``None`` if there
    was none."""
    row = membership_of(person, club_id)
    if row is None:
        return None
    if row.status == MembershipStatus.ACTIVE:
        await grants.end_organizing(session, person.user_id, club_id, actor=actor)
    person.club_memberships = [link for link in person.club_memberships if link is not row]
    if row.status == MembershipStatus.ACTIVE:
        await grants.set_member(session, person.user_id, club_id, member=False)
    return row


async def squad_team(session: AsyncSession, team: Team) -> Team:
    """The team the squad hangs off.

    For an act, that's the same club's series registration: you register for the series,
    and field a lineup for the individual matchday — every team the club enters there,
    from the one squad (Story VA-13). If the event stands on its own, the squad hangs off
    the club's first team there.
    """
    if team.is_series_registration:
        return team
    if team.series_id is None:
        if team.number == 1 or team.event_id is None:
            return team
        first = await event_entry(session, team.event_id, team.club_id)
        return first or team
    registration = await series_registration(session, team.series_id, team.club_id)
    if registration is None:
        raise ParticipationError(
            "squad-without-series-registration",
            "This club is entered in the event but isn't registered for its series — "
            "so there's no squad.",
        )
    return registration


async def candidate_clubs(session: AsyncSession, event: Event) -> list[Club]:
    """The clubs that may be entered in this event — the rule ``new_event_entry`` enforces.

    For an act of a series, its **accepted** registrations; for an event standing alone,
    every club, which is what makes the site a service to clubs outside the association's
    own series. Asked by the organizer's clubs step, so the screen offers exactly what the
    server will accept rather than recomputing the rule from every series and every club.
    """
    if event.series_id is None:
        stmt = select(Club)
    else:
        stmt = (
            select(Club)
            .join(Team, Team.club_id == Club.id)
            .where(
                Team.series_id == event.series_id,
                Team.event_id.is_(None),
                Team.status == TeamStatus.ACCEPTED,
            )
        )
    return list((await session.execute(stmt.order_by(Club.name, Club.id))).scalars())


async def open_events(session: AsyncSession, club_id: int) -> list[Event]:
    """The events this club can apply to — candidate_clubs seen from the club's side
    (Story V-6 on screen).

    Published (a draft takes no application, ``application-event-not-public``), still
    ``planned``, the club in no row of it yet — requested, accepted or rejected, a rejected
    one is withdrawn first — and either standing alone or an act of a series the club is
    registered for and accepted in (the rule ``new_event_entry`` enforces).
    """
    registered = select(Team.series_id).where(
        Team.club_id == club_id, Team.event_id.is_(None), Team.status == TeamStatus.ACCEPTED
    )
    entered = select(Team.event_id).where(Team.club_id == club_id, Team.event_id.is_not(None))
    stmt = (
        select(Event)
        .where(
            Event.published.is_(True),
            Event.status == EventStatus.PLANNED,
            Event.id.not_in(entered),
            or_(Event.series_id.is_(None), Event.series_id.in_(registered)),
        )
        .order_by(Event.starts_on.asc().nulls_last(), Event.id)
    )
    return list((await session.execute(stmt)).scalars())


async def new_event_entry(
    session: AsyncSession,
    event: Event,
    club: Club,
    *,
    status: str = TeamStatus.ACCEPTED,
    number: int = 1,
) -> Team:
    """Creates a club's entry in an event — its team ``number``.

    The rule at stake: if the event belongs to a series, the club must be **registered
    and accepted** for it there. Otherwise it would show up in the daily standings but in
    no series table. And it enters no more teams than the event allows (Story VA-13).
    """
    if number > event.teams_per_club:
        raise ParticipationError(
            "too-many-teams-per-club",
            f"{club.short_name} may enter {event.teams_per_club} team(s) in this event.",
            club=club.short_name,
            teams_per_club=event.teams_per_club,
        )
    if event.series_id is not None:
        registration = await series_registration(session, event.series_id, club.id)
        if registration is None or registration.status != TeamStatus.ACCEPTED:
            raise ParticipationError(
                "series-registration-required",
                f"{club.short_name} isn't registered for this event's series. "
                "Register for the series first, then enter the act.",
                club=club.short_name,
            )

    team = Team(
        name=team_name(club, number),
        number=number,
        club_id=club.id,
        series_id=event.series_id,
        event_id=event.id,
        status=status,
    )
    session.add(team)
    return team


async def adopt_series_registrations(session: AsyncSession, event: Event) -> list[Team]:
    """Enters the series' registered clubs as participants of the event.

    The normal case: the same clubs enter every act of a series. Deviations are then
    tracked by the admin via ``PUT /api/admin/events/{id}/clubs``.
    """
    if event.series_id is None:
        return []

    already_entered = {
        team.club_id for team in await event_entries(session, event.id, accepted_only=False)
    }
    new_teams = [
        Team(
            name=registration.name,
            club_id=registration.club_id,
            series_id=event.series_id,
            event_id=event.id,
            status=TeamStatus.ACCEPTED,
        )
        for registration in await series_registrations(session, event.series_id)
        if registration.club_id not in already_entered
    ]
    session.add_all(new_teams)
    return new_teams


async def has_results(session: AsyncSession, team: Team) -> bool:
    """Whether a result was recorded under this participation — a draw's empty rows are
    not results (review 3.2).

    Results hang off the entry in an event. For a series registration, that means whether
    any of its acts have been raced — otherwise a club could be removed from a series
    whose results still appear in the table.
    """
    team_ids = [team.id]
    if team.is_series_registration and team.series_id is not None:
        team_ids += list(
            (
                await session.execute(
                    select(Team.id).where(
                        Team.series_id == team.series_id,
                        Team.club_id == team.club_id,
                        Team.event_id.is_not(None),
                    )
                )
            ).scalars()
        )

    hit = (
        await session.execute(
            select(RaceEntry.id)
            .where(RaceEntry.team_id.in_(team_ids), RaceEntry.code.is_not(None))
            .limit(1)
        )
    ).scalar_one_or_none()
    return hit is not None


def check_squad_limits(squad_min: int | None, squad_max: int | None) -> None:
    """A minimum above the maximum is a typo, not a rule — refused (Story V-1)."""
    from app.problems import Problem

    if squad_min is not None and squad_max is not None and squad_min > squad_max:
        raise Problem(
            422,
            "squad-limits-invalid",
            "The squad's minimum cannot be larger than its maximum.",
            squad_min=squad_min,
            squad_max=squad_max,
        )


async def expired_by_club(session: AsyncSession, club_ids: list[int]) -> list[int]:
    """The club of every invitation among these clubs that lapsed unopened — one entry per
    invitation (Story V-16's to-do); ``state_of`` is ``EXPIRED`` for each."""
    if not club_ids:
        return []
    return list(
        (
            await session.execute(
                select(ClubMembership.club_id).where(
                    ClubMembership.club_id.in_(club_ids),
                    ClubMembership.invitation_token_hash.is_not(None),
                    ClubMembership.invitation_used_at.is_(None),
                    ClubMembership.invitation_expires_at <= utcnow(),
                )
            )
        ).scalars()
    )


async def requests_by_club(session: AsyncSession, club_ids: list[int]) -> list[int]:
    """The club of every request to join among these clubs still waiting for an answer —
    one entry per request (Story V-15's to-do)."""
    if not club_ids:
        return []
    return list(
        (
            await session.execute(
                select(ClubMembership.club_id).where(
                    ClubMembership.club_id.in_(club_ids),
                    ClubMembership.status == MembershipStatus.REQUESTED,
                )
            )
        ).scalars()
    )
