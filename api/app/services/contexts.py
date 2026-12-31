"""Stories Z-8, Z-10: every club, series and event a person is part of, and what waits.

The one answer to "which clubs, series and events are mine". The account page, the club
screen and the reimbursements page each used to compute their own, and the three
disagreed — a club's treasurer had no club, a helper no event, and sailing was nowhere,
because a squad or a crew is not a tuple.

**Part of** is therefore two sources, merged per object:

* a **relation** held directly on a club, series or event (Story Z-2). Only direct tuples:
  a host club's admin *may* act on each of its events through the model, but the club
  is where they look, and listing every event they could reach would bury the ones they
  were actually named for. Site relations are not "mine" either — they are the league
  **office**, reported beside the contexts, not among them (Story Z-10).
* **sailing** — a place in a series' squad, or in an event's crew (Stories V-1, V-2),
  reported as the pseudo-relation ``sailor``.

**Needs** are counts with a code, never sentences — the page words them (i18n). Each
names the **section** that clears it and a **severity** (Story Z-10, the plan's §4), and
appears only for whoever holds that section — asked of the model (`app/authz.py`), never
of a summary role. Computed on every request, never stored: something no longer true is
no longer listed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from enum import StrEnum

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import authz
from app.models import (
    Club,
    ClubDpa,
    ClubMembership,
    Event,
    EventCrew,
    Flight,
    Grant,  # noqa: TID251 — REVIEW 4.5
    ImportRun,
    Payment,
    PaymentRun,
    Person,
    PersonalDocument,
    Race,
    RaceEntry,
    Series,
    Team,
    TeamMembership,
    WaiverText,
)
from app.models.auth import ObjectType, Relation, User
from app.models.base import utcnow
from app.models.competition import EventStatus
from app.models.finance import PaymentStatus
from app.models.org import MembershipStatus, TeamStatus
from app.models.racing import RaceStatus
from app.problems import Problem
from app.services import dpa, expenses, jury
from app.services.event_readiness import event_readiness, series_racing_started
from app.services.waivers import (
    WaiverStatus,
    current_waiver_text,
    event_waiver_status,
    is_minor,
    person_waivers,
)


class ContextRelation(StrEnum):
    """What I am to a context — a tuple's relation, or ``sailor`` for a squad or a crew.
    Declared in reading order: what I *am* there, then what I *do* there."""

    MEMBER = "member"
    SAILOR = "sailor"
    ADMIN = "admin"
    MANAGER = "manager"
    EDITOR = "editor"
    TREASURER = "treasurer"
    RACE_OFFICER = "race_officer"
    JURY = "jury"
    HELPER = "helper"
    # Site only: opens the jury office (Story JU-1, #91).
    JURY_ORGANIZER = "jury_organizer"
    # Site only: opens the league office's Feedback section (Story A-15).
    FEEDBACK_RECEIVER = "feedback_receiver"
    # Site only, and *Me*'s, never the office's: a judge has *Me › Jury* (Story JU-1).
    JUDGE = "judge"


SAILOR = ContextRelation.SAILOR
#: The chips, in reading order.
RELATION_ORDER = list(ContextRelation)


class NeedCode(StrEnum):
    """What waits — the page words it as ``needs.<code>``."""

    WAIVER = "waiver"
    WARD_WAIVER = "ward_waiver"
    DOCUMENTS_EXPIRED = "documents_expired"
    CLAIM_REJECTED = "claim_rejected"
    CLAIMS = "claims"
    SQUAD_BELOW_MIN = "squad_below_min"
    CREW_MISSING = "crew_missing"
    CREW_WAIVER_MISSING = "crew_waiver_missing"
    MINOR_WITHOUT_GUARDIAN = "minor_without_guardian"
    PERSON_WITHOUT_BIRTH_DATE = "person_without_birth_date"
    PAYMENT_RUN_OPEN = "payment_run_open"
    EVENT_NOT_READY = "event_not_ready"
    EVENT_UNPUBLISHED = "event_unpublished"
    CHECKIN_WAIVERS_MISSING = "checkin_waivers_missing"
    RESULTS_MISSING = "results_missing"
    REGISTRATIONS_OPEN = "registrations_open"
    IMPORTS_FAILED = "imports_failed"
    MEMBERSHIP_INVITED = "membership_invited"
    MEMBERSHIP_REQUESTED = "membership_requested"
    INVITATION_EXPIRED = "invitation_expired"
    DPA_MISSING = "dpa_missing"
    CONFIDENTIALITY_MISSING = "confidentiality_missing"
    JURY_INVITED = "jury_invited"


class Section(StrEnum):
    """The sidebar's section keys (Story Z-10, the declaration of #30) — every key of
    every context kind, since a need links to one of them."""

    OVERVIEW = "overview"
    # Me
    ACCOUNT = "account"
    WAIVERS = "waivers"
    CLAIMS = "claims"
    DOCUMENTS = "documents"
    BANK = "bank"
    TOKENS = "tokens"
    CHILDREN = "children"
    JURY = "jury"
    # Club (its `people` is the event's key too, below)
    MINORS = "minors"
    SQUADS = "squads"
    CREWS = "crews"
    HOSTING = "hosting"
    MY_CLAIMS = "my-claims"
    DECIDE_CLAIMS = "decide-claims"
    PAYMENT_RUNS = "payment-runs"
    BANK_ACCOUNT = "bank-account"
    CLUB_PAGE = "club-page"
    # Series
    TEAM = "team"
    EVENTS = "events"
    STANDINGS = "standings"
    REGISTRATIONS = "registrations"
    DATES = "dates"
    SCORING = "scoring"
    OFFICIALS = "officials"
    NEWS = "news"
    # Event
    CREW = "crew"
    GENERAL = "general"
    CLUBS = "clubs"
    BOATS = "boats"
    PAIRING = "pairing"
    PUBLICATION = "publication"
    PEOPLE = "people"
    CHECK_IN = "check-in"
    RACE_CONTROL = "race-control"
    RESULTS = "results"
    TRACKERS = "trackers"
    NOTICE_BOARD = "notice-board"
    # League office
    SERIES = "series"
    ACCOUNTS = "accounts"
    MEDIA = "media"
    IMPORTS = "imports"
    FEEDBACK = "feedback"
    # The jury office (#91) — its `events` is the series' key above
    POOL = "pool"
    SEASON = "season"


class Severity(StrEnum):
    """How soon (Story Z-10): orders the to-dos, it does not shout."""

    NOW = "now"
    SOON = "soon"
    INFO = "info"


#: Where each need is cleared, per kind of card it sits on.
SECTION_OF: dict[tuple[str, NeedCode], Section] = {
    ("me", NeedCode.WAIVER): Section.WAIVERS,
    ("series", NeedCode.WAIVER): Section.TEAM,
    ("event", NeedCode.WAIVER): Section.CREW,
    ("me", NeedCode.WARD_WAIVER): Section.CHILDREN,
    ("me", NeedCode.DOCUMENTS_EXPIRED): Section.DOCUMENTS,
    ("me", NeedCode.CLAIM_REJECTED): Section.CLAIMS,
    ("club", NeedCode.CLAIM_REJECTED): Section.MY_CLAIMS,
    ("event", NeedCode.CLAIM_REJECTED): Section.MY_CLAIMS,
    ("club", NeedCode.CLAIMS): Section.DECIDE_CLAIMS,
    ("event", NeedCode.CLAIMS): Section.DECIDE_CLAIMS,
    ("club", NeedCode.SQUAD_BELOW_MIN): Section.SQUADS,
    ("club", NeedCode.CREW_MISSING): Section.CREWS,
    ("club", NeedCode.CREW_WAIVER_MISSING): Section.WAIVERS,
    ("club", NeedCode.MINOR_WITHOUT_GUARDIAN): Section.MINORS,
    ("club", NeedCode.PERSON_WITHOUT_BIRTH_DATE): Section.PEOPLE,
    ("club", NeedCode.PAYMENT_RUN_OPEN): Section.PAYMENT_RUNS,
    ("event", NeedCode.EVENT_NOT_READY): Section.OVERVIEW,
    ("event", NeedCode.EVENT_UNPUBLISHED): Section.PUBLICATION,
    ("series", NeedCode.EVENT_UNPUBLISHED): Section.DATES,
    ("event", NeedCode.CHECKIN_WAIVERS_MISSING): Section.CHECK_IN,
    ("event", NeedCode.RESULTS_MISSING): Section.RESULTS,
    ("series", NeedCode.REGISTRATIONS_OPEN): Section.REGISTRATIONS,
    ("event", NeedCode.REGISTRATIONS_OPEN): Section.CLUBS,
    ("office", NeedCode.IMPORTS_FAILED): Section.IMPORTS,
    ("me", NeedCode.MEMBERSHIP_INVITED): Section.CLUBS,
    ("club", NeedCode.MEMBERSHIP_REQUESTED): Section.PEOPLE,
    ("club", NeedCode.INVITATION_EXPIRED): Section.PEOPLE,
    ("club", NeedCode.DPA_MISSING): Section.PEOPLE,
    ("me", NeedCode.CONFIDENTIALITY_MISSING): Section.ACCOUNT,
    ("me", NeedCode.JURY_INVITED): Section.JURY,
}

#: Race day itself: the check-in and the results are always *now*.
ALWAYS_NOW = {NeedCode.CHECKIN_WAIVERS_MISSING, NeedCode.RESULTS_MISSING}
#: Undated, but someone waits on it — *soon*; every other undated need is *info*.
WAITED_ON = {
    NeedCode.WAIVER,
    NeedCode.WARD_WAIVER,
    NeedCode.DOCUMENTS_EXPIRED,
    NeedCode.CLAIM_REJECTED,
    NeedCode.CLAIMS,
    NeedCode.SQUAD_BELOW_MIN,
    NeedCode.MINOR_WITHOUT_GUARDIAN,
    NeedCode.PERSON_WITHOUT_BIRTH_DATE,
    NeedCode.REGISTRATIONS_OPEN,
    NeedCode.IMPORTS_FAILED,
    NeedCode.MEMBERSHIP_INVITED,
    NeedCode.MEMBERSHIP_REQUESTED,
    NeedCode.INVITATION_EXPIRED,
    NeedCode.DPA_MISSING,
    NeedCode.CONFIDENTIALITY_MISSING,
    NeedCode.JURY_INVITED,
}
#: A race day this close makes what it needs *now*; this close, *soon*.
NOW_WITHIN = timedelta(days=7)
SOON_WITHIN = timedelta(days=30)
SEVERITY_ORDER = list(Severity)

KIND_OF = {ObjectType.CLUB: "club", ObjectType.SERIES: "series", ObjectType.EVENT: "event"}


def severity_of(code: NeedCode, due: date | None, today: date) -> Severity:
    """*now*: race day itself, or a race day within 7 days (deadlines would be too — none
    is modelled yet); *soon*: a race day within 30 days, or undated work someone waits on;
    *info*: the rest."""
    if code in ALWAYS_NOW:
        return Severity.NOW
    if due is not None and due <= today + NOW_WITHIN:
        return Severity.NOW
    if due is not None and due <= today + SOON_WITHIN:
        return Severity.SOON
    return Severity.SOON if code in WAITED_ON else Severity.INFO


@dataclass
class Need:
    code: NeedCode
    count: int
    section: Section
    #: The date it is tied to — the race day it is for — if any.
    due: date | None = None

    @property
    def severity(self) -> Severity:
        return severity_of(self.code, self.due, date.today())

    @property
    def rank(self) -> tuple:
        """Severity, then date (undated last)."""
        return (
            SEVERITY_ORDER.index(self.severity),
            self.due is None,
            self.due or date.min,
            self.code,
        )


@dataclass
class Needs:
    """The needs of one card (*Me*, the office, a club, a series, an event), one per code."""

    kind: str
    by_code: dict[NeedCode, Need] = field(default_factory=dict)

    def add(self, code: NeedCode, count: int = 1, *, due: date | None = None) -> None:
        if count <= 0:
            return
        need = self.by_code.get(code)
        if need is None:
            self.by_code[code] = Need(code, count, SECTION_OF[(self.kind, code)], due)
            return
        need.count += count
        if due is not None and (need.due is None or due < need.due):
            need.due = due

    def get(self, code: NeedCode) -> Need | None:
        return self.by_code.get(code)

    @property
    def total(self) -> int:
        return sum(need.count for need in self.by_code.values())

    @property
    def ordered(self) -> list[Need]:
        return sorted(self.by_code.values(), key=lambda need: need.rank)


@dataclass
class TeamRef:
    """A team I sail in — the squad of a series, or the crew of an event."""

    team_id: int
    club_id: int
    club_name: str


@dataclass
class Context:
    kind: str
    id: int
    name: str
    relations: set[ContextRelation] = field(default_factory=set)
    needs: Needs = field(init=False)
    teams: list[TeamRef] = field(default_factory=list)
    short_name: str | None = None
    starts_on: date | None = None
    ends_on: date | None = None
    status: str | None = None
    published: bool = True
    series_id: int | None = None
    year: int | None = None

    def __post_init__(self) -> None:
        self.needs = Needs(self.kind)

    def need(self, code: NeedCode, count: int = 1, *, due: date | None = None) -> None:
        self.needs.add(code, count, due=due)

    @property
    def ordered_relations(self) -> list[ContextRelation]:
        return sorted(self.relations, key=RELATION_ORDER.index)

    @property
    def ordered_needs(self) -> list[Need]:
        return self.needs.ordered


@dataclass
class Office:
    """The league office (Story Z-10): there for anyone with a site relation — not one of
    "my" contexts, the site's reach is not a list of objects."""

    relations: list[ContextRelation]
    needs: Needs = field(default_factory=lambda: Needs("office"))


@dataclass
class TodoContext:
    """Where a to-do is: ``me`` and ``office`` have no id."""

    kind: str
    id: int | None = None


@dataclass
class Todo:
    """One row of the plan's §4: a need, and the card it sits on."""

    context: TodoContext
    need: Need


@dataclass
class MySpace:
    name: str
    needs: list[Need]
    contexts: list[Context]
    #: What I am on *Me* itself — ``judge`` (Story JU-1).
    relations: list[ContextRelation] = field(default_factory=list)
    #: Everything that needs me, each thing once — what the account button's badge shows.
    total: int = 0
    office: Office | None = None
    #: Every need of every card, most urgent first.
    todos: list[Todo] = field(default_factory=list)


@dataclass
class Loaded:
    """The rows behind the contexts, for the questions asked of the model on them."""

    series: dict[int, Series] = field(default_factory=dict)
    events: dict[int, Event] = field(default_factory=dict)


ContextKey = tuple[str, int]
Contexts = dict[ContextKey, Context]


async def linked_person(session: AsyncSession, user: User) -> Person | None:
    """The account's person (``Person.user_id``). Every account has one (#52) — made with
    it at registration, enrollment or a club's entry — so ``None`` means a row the
    invariant missed."""
    return user.person


async def require_linked_person(session: AsyncSession, user: User) -> Person:
    """:func:`linked_person`, for a page about *my* person record — the profile, my
    waivers. The 404 guards the invariant, it is not a state a person meets."""
    person = await linked_person(session, user)
    if person is None:
        raise Problem(
            404,
            "no-linked-person-record",
            "No person record is linked to this account yet.",
            detail=(
                "An administrator or your club's leadership can create your person "
                "record and link it to this email address."
            ),
        )
    return person


async def my_space(session: AsyncSession, user: User) -> MySpace:
    contexts: Contexts = {}

    def at(kind: str, object_id: int) -> Context:
        key = (kind, object_id)
        if key not in contexts:
            contexts[key] = Context(kind=kind, id=object_id, name="")
        return contexts[key]

    site_relations: set[ContextRelation] = set()
    me_relations: list[ContextRelation] = []
    unbound = 0
    for relation, obj in authz.tuples(user):
        if not authz.in_effect(user, relation, obj):
            unbound += 1  # Story A-18: not in effect until the undertaking is accepted
            continue
        if obj.type is ObjectType.SITE and relation == ContextRelation.JUDGE:
            me_relations.append(ContextRelation.JUDGE)
        elif obj.type is ObjectType.SITE and relation in ContextRelation.__members__.values():
            site_relations.add(ContextRelation(relation))
        kind = KIND_OF.get(obj.type)
        if kind is not None and obj.id is not None:
            at(kind, obj.id).relations.add(ContextRelation(relation))

    # Read once for the whole page: every waiver question below is judged against it.
    required = await current_waiver_text(session)
    person = await linked_person(session, user)
    if person is not None:
        await _sailing(session, person, at)
        await _waivers(session, person, required, at)

    loaded = await _fill(session, contexts)
    echoed = _series_waiver_on_events(contexts)
    _date_waivers(contexts)
    _claims(await expenses.pending(session, user), contexts)
    rejected = _rejected(await expenses.rejected_of(session, user), contexts)
    await _organizer(session, user, required, contexts)
    await _club_people(session, user, contexts)
    await _membership_requests(session, user, contexts)
    await _expired_invitations(session, user, contexts)
    await _dpa_missing(session, user, contexts)
    await _payment_runs(session, user, contexts)
    await _events(session, user, required, contexts, loaded)
    await _series(session, user, contexts, loaded)

    me = Needs("me")
    me.add(NeedCode.CONFIDENTIALITY_MISSING, min(unbound, 1))
    me.add(NeedCode.CLAIM_REJECTED, rejected)
    me.add(NeedCode.DOCUMENTS_EXPIRED, await _expired_documents(session, user))
    me.add(NeedCode.WARD_WAIVER, await _ward_waivers(session, user, required))
    # Story JU-4: a jury request not yet answered.
    me.add(NeedCode.JURY_INVITED, await jury.unanswered(session, user.id))
    if person is not None:
        # Story V-15: a club invited me — mine to accept or decline in *My clubs*.
        me.add(
            NeedCode.MEMBERSHIP_INVITED,
            sum(m.status == MembershipStatus.INVITED for m in person.club_memberships),
        )

    office = None
    if site_relations:
        office = Office(relations=sorted(site_relations, key=RELATION_ORDER.index))
        if authz.check(user, Relation.ADMIN):
            await _league_office(session, office.needs)

    ordered = sorted(contexts.values(), key=_order)
    cards: list[tuple[TodoContext, Needs]] = [(TodoContext("me"), me)]
    if office is not None:
        cards.append((TodoContext("office"), office.needs))
    cards += [(TodoContext(c.kind, c.id), c.needs) for c in ordered]
    todos = [Todo(where, need) for where, needs in cards for need in needs.ordered]
    # Stable: within one rank, the order of the cards (me, office, clubs, series, events).
    todos.sort(key=lambda todo: todo.need.rank[:3])

    # Things to do, each once: a series' waiver asked again on its events is one signature.
    total = sum(needs.total for _, needs in cards) - echoed
    return MySpace(
        name=person.full_name if person is not None else user.display_name,
        needs=me.ordered,
        contexts=ordered,
        total=total,
        office=office,
        todos=todos,
        relations=me_relations,
    )


#: The kinds of context, and the object type each is.
OBJECT_OF = {kind: object_type for object_type, kind in KIND_OF.items()}


async def reached_context(
    session: AsyncSession, user: User, kind: str, object_id: int
) -> Context | None:
    """One club, series or event as a context of mine, by the model rather than the list
    (Story Z-10): a series manager opening one of its events, the league office opening
    anything. Relations are the **effective** ones — what `authz.check` answers on the
    object — so the sidebar shows what this person may do there; ``None`` when that is
    nothing, or the object does not exist. A context in my list is answered from it, with
    its sailing and its to-dos as the list has them."""
    if kind not in OBJECT_OF:
        return None
    space = await my_space(session, user)
    for context in space.contexts:
        if context.kind == kind and context.id == object_id:
            return context
    # The loaded object, not a bare ref: an event's series and host club are edges of the
    # model (`authz._edges`), and only a loaded event carries them.
    target = await session.get({"club": Club, "series": Series, "event": Event}[kind], object_id)
    if target is None:
        return None
    held = {
        relation
        for relation in ContextRelation
        if relation is not ContextRelation.SAILOR
        and authz.check(user, Relation(relation.value), on=target)
    }
    if not held:
        return None
    contexts: Contexts = {
        (kind, object_id): Context(kind=kind, id=object_id, name="", relations=held)
    }
    required = await current_waiver_text(session)
    loaded = await _fill(session, contexts)
    if not contexts:
        return None
    # The to-dos the organizer's side computes, for this one object — the same functions
    # the list uses, so a reached event says what a listed one would.
    await _organizer(session, user, required, contexts)
    await _club_people(session, user, contexts)
    await _membership_requests(session, user, contexts)
    await _expired_invitations(session, user, contexts)
    await _dpa_missing(session, user, contexts)
    await _payment_runs(session, user, contexts)
    await _events(session, user, required, contexts, loaded)
    await _series(session, user, contexts, loaded)
    return contexts[(kind, object_id)]


async def _sailing(session: AsyncSession, person: Person, at) -> None:
    """A squad is a series registration (no event), a crew an event entry (Story V-1)."""
    rows = (
        await session.execute(
            select(Team.id, Team.series_id, Team.event_id, Club.id, Club.name)
            .join(TeamMembership, TeamMembership.team_id == Team.id)
            .join(Club, Team.club_id == Club.id)
            .where(TeamMembership.person_id == person.id, Team.status == TeamStatus.ACCEPTED)
            .order_by(Club.name)
        )
    ).all()
    # A series matchday's entry holds no members: its crew is the `EventCrew` (Story V-2),
    # and being named there is what puts me in the event.
    crews = (
        await session.execute(
            select(Team.id, Team.series_id, EventCrew.event_id, Club.id, Club.name)
            .join(EventCrew, EventCrew.team_id == Team.id)
            .join(Club, Team.club_id == Club.id)
            .where(EventCrew.person_id == person.id)
            .order_by(Club.name)
        )
    ).all()
    for team_id, series_id, event_id, club_id, club_name in [*rows, *crews]:
        context = at("event", event_id) if event_id is not None else at("series", series_id)
        context.relations.add(SAILOR)
        if all(team.team_id != team_id for team in context.teams):
            context.teams.append(TeamRef(team_id, club_id, club_name))


async def _waivers(session: AsyncSession, person: Person, required: WaiverText | None, at) -> None:
    """Where the signature is given — the series, or an event in no series (S-1). The
    series' events I sail in ask for it too (`_series_waiver_on_events`)."""
    for competition, judged in await person_waivers(session, person, required):
        if judged.status not in (WaiverStatus.CLEARED, WaiverStatus.NOT_REQUIRED):
            at(competition.scope, competition.scope_id).need(NeedCode.WAIVER)


def _series_waiver_on_events(contexts: Contexts) -> int:
    """A series' waiver is signed once, on the series — but a sailor meets it on the
    matchday, so each event of the series I sail in asks for it too (Story S-1). Signing
    once clears all of them: they read the series' status, they keep none of their own."""
    unsigned = {
        object_id
        for (kind, object_id), context in contexts.items()
        if kind == "series" and context.needs.get(NeedCode.WAIVER)
    }
    echoed = 0
    for (kind, _), context in contexts.items():
        if kind == "event" and SAILOR in context.relations and context.series_id in unsigned:
            context.need(NeedCode.WAIVER)
            echoed += 1
    return echoed


def _date_waivers(contexts: Contexts) -> None:
    """A waiver is due on the race day I meet it: an event's own date, and on the series
    the next of its events I sail in (Story Z-10)."""
    today = date.today()
    for context in contexts.values():
        need = context.needs.get(NeedCode.WAIVER)
        if context.kind == "event" and need and context.starts_on and context.starts_on >= today:
            need.due = context.starts_on
            series = contexts.get(("series", context.series_id or 0))
            on_series = series.needs.get(NeedCode.WAIVER) if series else None
            if on_series and (on_series.due is None or need.due < on_series.due):
                on_series.due = need.due


async def _fill(session: AsyncSession, contexts: Contexts) -> Loaded:
    """Names and dates, one query per kind."""
    loaded = Loaded()

    def ids(kind: str) -> list[int]:
        return [object_id for (k, object_id) in contexts if k == kind]

    if club_ids := ids("club"):
        for club in (await session.execute(select(Club).where(Club.id.in_(club_ids)))).scalars():
            context = contexts[("club", club.id)]
            context.name, context.short_name = club.name, club.short_name
    if series_ids := ids("series"):
        rows = (await session.execute(select(Series).where(Series.id.in_(series_ids)))).scalars()
        for series in rows:
            loaded.series[series.id] = series
            context = contexts[("series", series.id)]
            context.name, context.short_name = series.name, series.short_name
            context.starts_on, context.ends_on = series.starts_on, series.ends_on
            context.year, context.published = series.year, series.published
    if event_ids := ids("event"):
        for event in (
            await session.execute(select(Event).where(Event.id.in_(event_ids)))
        ).scalars():
            loaded.events[event.id] = event
            context = contexts[("event", event.id)]
            context.name = event.title
            context.starts_on, context.ends_on = event.starts_on, event.ends_on
            context.status, context.published = event.status, event.published
            context.series_id = event.series_id
    # A tuple on an object that has since gone is nobody's context.
    for key in [key for key, context in contexts.items() if not context.name]:
        del contexts[key]
    return loaded


def _claims(pending: list, contexts: Contexts) -> None:
    """Each claim waiting for me, on the card I would open to deal with it: the event when
    I hold the event, else the club that pays (Story F-6)."""
    for claim in pending:
        for key in (
            ("event", claim.event_id),
            ("club", claim.payer_club_id),
            ("club", claim.club_id),
        ):
            if key[1] is not None and key in contexts:
                contexts[key].need(NeedCode.CLAIMS)
                break


def _rejected(claims: list, contexts: Contexts) -> int:
    """Each of my rejected claims, on the card of the event or club it is on — it waits on
    me now, with the decider's message (Story F-2). Returns how many have no card there,
    which the page then shows under "Me"."""
    elsewhere = 0
    for claim in claims:
        key = ("event", claim.event_id) if claim.event_id is not None else ("club", claim.club_id)
        if key in contexts:
            contexts[key].need(NeedCode.CLAIM_REJECTED)
        else:
            elsewhere += 1
    return elsewhere


def _my_clubs(user: User, relations: Relation | tuple, contexts: Contexts) -> list[int]:
    """The clubs among my contexts on which I hold one of ``relations`` (an admin
    included, as the model says)."""
    return [
        club_id
        for club_id in authz.list_objects(user, relations, ObjectType.CLUB)
        if ("club", club_id) in contexts
    ]


async def squads_below_min(session: AsyncSession, clubs: list[int]) -> list[tuple[int, int]]:
    """Story V-1: the series registrations (club id, team id) of a running series whose
    squad is below its minimum, before the season only — once an act has started, the
    squad is what was sailed. The *Squads* badge counts them, the table marks them (V-12)."""
    today = date.today()
    size = (
        select(func.count(TeamMembership.id))
        .where(TeamMembership.team_id == Team.id)
        .correlate(Team)
        .scalar_subquery()
    )
    short = (
        await session.execute(
            select(Team.club_id, Team.id, Team.series_id)
            .join(Series, Team.series_id == Series.id)
            .where(
                Team.club_id.in_(clubs),
                Team.event_id.is_(None),
                Team.status == TeamStatus.ACCEPTED,
                (Series.ends_on.is_(None)) | (Series.ends_on >= today),
                size < Series.squad_min,
            )
        )
    ).all()
    return [
        (club_id, team_id)
        for club_id, team_id, series_id in short
        if not await series_racing_started(session, series_id)
    ]


async def entries_without_crew(
    session: AsyncSession, clubs: list[int]
) -> list[tuple[int, int, date | None]]:
    """Story V-2: the upcoming entries (club id, team id, first day) with nobody named.
    The *Events & crews* badge counts them, the table marks them (V-12).

    The crew is the matchday's `EventCrew`, never the entry's `TeamMembership`: a series
    matchday's entry holds no members at all (its squad is the series registration's),
    and a stand-alone event's entry holds the squad — neither says who is named."""
    crewed = (
        select(func.count(EventCrew.id))
        .where(EventCrew.event_id == Team.event_id, EventCrew.team_id == Team.id)
        .correlate(Team)
        .scalar_subquery()
    )
    rows = (
        await session.execute(
            select(Team.club_id, Team.id, Event.starts_on)
            .join(Event, Team.event_id == Event.id)
            .where(
                Team.club_id.in_(clubs),
                Team.status == TeamStatus.ACCEPTED,
                Event.status == EventStatus.PLANNED,
                Event.starts_on >= date.today(),
                crewed == 0,
            )
        )
    ).all()
    return [(club_id, team_id, starts_on) for club_id, team_id, starts_on in rows]


async def _organizer(
    session: AsyncSession,
    user: User,
    required: WaiverText | None,
    contexts: Contexts,
) -> None:
    """What only a club's organizer can fix: a running series' squad below its minimum,
    an upcoming entry with nobody named (Stories V-1, V-2)."""
    clubs = _my_clubs(user, Relation.MANAGER, contexts)
    if not clubs:
        return
    for club_id, _ in await squads_below_min(session, clubs):
        contexts[("club", club_id)].need(NeedCode.SQUAD_BELOW_MIN)
    for club_id, _, starts_on in await entries_without_crew(session, clubs):
        contexts[("club", club_id)].need(NeedCode.CREW_MISSING, due=starts_on)
    today = date.today()

    # Story VA-5: a crew may be named before its waivers are in — the lineup stays open —
    # but the organizer is told, once per upcoming matchday with someone not cleared.
    crews = (
        await session.execute(
            select(Event, Team.club_id, EventCrew.person_id)
            .join(EventCrew, EventCrew.event_id == Event.id)
            .join(Team, EventCrew.team_id == Team.id)
            .where(
                Team.club_id.in_(clubs),
                Event.status == EventStatus.PLANNED,
                Event.starts_on >= today,
            )
        )
    ).all()
    by_event: dict[tuple[int, int], tuple[Event, list[int]]] = {}
    for event, club_id, person_id in crews:
        by_event.setdefault((event.id, club_id), (event, []))[1].append(person_id)
    for (_, club_id), (event, person_ids) in by_event.items():
        if await _not_cleared(session, event, person_ids, required):
            contexts[("club", club_id)].need(NeedCode.CREW_WAIVER_MISSING, due=event.starts_on)


async def _not_cleared(
    session: AsyncSession, event: Event, person_ids: list[int], required: WaiverText | None
) -> int:
    """How many of these sailors are not cleared to sail this event (Story VA-5)."""
    judged = await event_waiver_status(session, event, person_ids, required)
    return sum(
        j.status not in (WaiverStatus.CLEARED, WaiverStatus.NOT_REQUIRED) for j in judged.values()
    )


async def _club_people(session: AsyncSession, user: User, contexts: Contexts) -> None:
    """Story Z-10, for a club's organizers: its minors with no guardian linked (V-13), and
    its sailors without a date of birth, for whom no waiver can be confirmed (S-3)."""
    clubs = _my_clubs(user, Relation.MANAGER, contexts)
    if not clubs:
        return
    today = date.today()
    guarded = select(Grant.person_id).where(
        Grant.relation == Relation.GUARDIAN, Grant.person_id.is_not(None)
    )
    rows = (
        await session.execute(
            select(ClubMembership.club_id, Person.birth_date)
            .join(Person, ClubMembership.person_id == Person.id)
            .where(ClubMembership.club_id.in_(clubs))
            .where(ClubMembership.status == MembershipStatus.ACTIVE)
            .where(Person.birth_date.is_(None) | Person.id.not_in(guarded))
        )
    ).all()
    for club_id, birth_date in rows:
        if birth_date is None:
            contexts[("club", club_id)].need(NeedCode.PERSON_WITHOUT_BIRTH_DATE)
        elif is_minor(birth_date, today):
            contexts[("club", club_id)].need(NeedCode.MINOR_WITHOUT_GUARDIAN)


async def _membership_requests(session: AsyncSession, user: User, contexts: Contexts) -> None:
    """Story V-15, for a club's admin: people who asked to join, waiting for an answer."""
    clubs = _my_clubs(user, Relation.ADMIN, contexts)
    if not clubs:
        return
    rows = (
        await session.execute(
            select(ClubMembership.club_id).where(
                ClubMembership.club_id.in_(clubs),
                ClubMembership.status == MembershipStatus.REQUESTED,
            )
        )
    ).scalars()
    for club_id in rows:
        contexts[("club", club_id)].need(NeedCode.MEMBERSHIP_REQUESTED)


async def _expired_invitations(session: AsyncSession, user: User, contexts: Contexts) -> None:
    """Story V-16, for a club's admin: an invitation to an account whose link lapsed
    unopened — to resend or withdraw."""
    clubs = _my_clubs(user, Relation.ADMIN, contexts)
    if not clubs:
        return
    rows = (
        await session.execute(
            select(ClubMembership.club_id).where(
                ClubMembership.club_id.in_(clubs),
                ClubMembership.invitation_token_hash.is_not(None),
                ClubMembership.invitation_used_at.is_(None),
                ClubMembership.invitation_expires_at <= utcnow(),
            )
        )
    ).scalars()
    for club_id in rows:
        contexts[("club", club_id)].need(NeedCode.INVITATION_EXPIRED)


async def _dpa_missing(session: AsyncSession, user: User, contexts: Contexts) -> None:
    """Story V-17, for a club's admin: the data processing agreement in force is not
    accepted yet, and the club's side waits on it."""
    clubs = _my_clubs(user, Relation.ADMIN, contexts)
    if not clubs:
        return
    accepted = set(
        (
            await session.execute(
                select(ClubDpa.club_id).where(
                    ClubDpa.club_id.in_(clubs), ClubDpa.version == dpa.DPA_VERSION
                )
            )
        ).scalars()
    )
    for club_id in clubs:
        if club_id not in accepted:
            contexts[("club", club_id)].need(NeedCode.DPA_MISSING)


async def _payment_runs(session: AsyncSession, user: User, contexts: Contexts) -> None:
    """Story Z-10: a payment run with a payment still issued — the file went to the bank,
    the statement has not booked it (F-7) — for the club's treasurer (and admin)."""
    clubs = _my_clubs(user, Relation.TREASURER, contexts)
    if not clubs:
        return
    rows = (
        await session.execute(
            select(PaymentRun.payer_club_id, func.count(func.distinct(PaymentRun.id)))
            .join(Payment, Payment.run_id == PaymentRun.id)
            .where(PaymentRun.payer_club_id.in_(clubs), Payment.status == PaymentStatus.ISSUED)
            .group_by(PaymentRun.payer_club_id)
        )
    ).all()
    for club_id, count in rows:
        contexts[("club", club_id)].need(NeedCode.PAYMENT_RUN_OPEN, count)


async def _events(
    session: AsyncSession,
    user: User,
    required: WaiverText | None,
    contexts: Contexts,
    loaded: Loaded,
) -> None:
    """Story Z-10, per event of mine: what its organizers and its race committee hold —
    asked of the model on the event (its series' and host club's people included)."""
    today = date.today()
    for event in loaded.events.values():
        context = contexts.get(("event", event.id))
        if context is None:
            continue
        organizer = authz.check(user, Relation.MANAGER, on=event)
        committee = organizer or authz.check(user, Relation.RACE_OFFICER, on=event)
        live = event.status == EventStatus.LIVE
        open_ = event.status in (EventStatus.PLANNED, EventStatus.LIVE)
        if organizer and event.status == EventStatus.PLANNED:
            reasons = await event_readiness(session, event)
            context.need(NeedCode.EVENT_NOT_READY, len(reasons), due=event.starts_on)
        if organizer and open_ and not event.published and event.starts_on is not None:
            context.need(NeedCode.EVENT_UNPUBLISHED, due=event.starts_on)
        if organizer:
            context.need(
                NeedCode.REGISTRATIONS_OPEN,
                await _applications(session, Team.event_id == event.id),
                due=event.starts_on,
            )
        race_week = event.starts_on is not None and event.starts_on <= today + NOW_WITHIN
        ongoing = event.ends_on is None or event.ends_on >= today
        if committee and open_ and (live or (race_week and ongoing)):
            crew = (
                await session.execute(
                    select(EventCrew.person_id).where(EventCrew.event_id == event.id).distinct()
                )
            ).scalars()
            context.need(
                NeedCode.CHECKIN_WAIVERS_MISSING,
                await _not_cleared(session, event, list(crew), required),
                due=event.starts_on,
            )
        if committee and live:
            missing = (
                await session.execute(
                    select(func.count(func.distinct(Race.id)))
                    .join(Flight, Race.flight_id == Flight.id)
                    .join(RaceEntry, RaceEntry.race_id == Race.id)
                    .where(
                        Flight.event_id == event.id,
                        Race.status == RaceStatus.FINISHED,
                        RaceEntry.finish_position.is_(None),
                        RaceEntry.code.is_(None),
                    )
                )
            ).scalar_one()
            context.need(NeedCode.RESULTS_MISSING, missing, due=event.starts_on)


async def _series(session: AsyncSession, user: User, contexts: Contexts, loaded: Loaded) -> None:
    """Story Z-10, per series I organize: a dated draft, and clubs' applications (V-5)
    waiting for my decision (A-9)."""
    today = date.today()
    for series in loaded.series.values():
        context = contexts.get(("series", series.id))
        if context is None or not authz.check(user, Relation.MANAGER, on=series):
            continue
        running = series.ends_on is None or series.ends_on >= today
        if not series.published and series.starts_on is not None and running:
            context.need(NeedCode.EVENT_UNPUBLISHED, due=series.starts_on)
        context.need(
            NeedCode.REGISTRATIONS_OPEN,
            await _applications(session, (Team.series_id == series.id) & Team.event_id.is_(None)),
        )


async def _applications(session: AsyncSession, where) -> int:
    """Applications still to decide (Stories V-5, A-9)."""
    return (
        await session.execute(
            select(func.count(Team.id)).where(where, Team.status == TeamStatus.REQUESTED)
        )
    ).scalar_one()


async def _league_office(session: AsyncSession, needs: Needs) -> None:
    """Story Z-10, for the site's admin: imports whose latest run failed. (A club in no
    league is no to-do — 2026-12-01: the site serves clubs outside the leagues too.)"""
    latest: dict[tuple[str, str], bool] = {}
    runs = await session.execute(
        select(ImportRun.source, ImportRun.reference, ImportRun.ok).order_by(
            ImportRun.started_at, ImportRun.id
        )
    )
    for source, reference, ok in runs:
        latest[(source, reference)] = ok
    needs.add(NeedCode.IMPORTS_FAILED, sum(not ok for ok in latest.values()))


async def _ward_waivers(session: AsyncSession, user: User, required: WaiverText | None) -> int:
    """Story S-8: the competitions of the sailors I am guardian of whose waiver is not
    cleared yet and which I can sign — the child is a minor there (or of unknown age,
    which the club has to fix: the page says so)."""
    ward_ids = authz.list_objects(user, Relation.GUARDIAN, ObjectType.PERSON)
    if not ward_ids:
        return 0
    count = 0
    wards = (await session.execute(select(Person).where(Person.id.in_(ward_ids)))).scalars()
    for ward in wards:
        for _, judged in await person_waivers(session, ward, required):
            if (
                judged.status not in (WaiverStatus.CLEARED, WaiverStatus.NOT_REQUIRED)
                and judged.minor is not False
            ):
                count += 1
    return count


async def _expired_documents(session: AsyncSession, user: User) -> int:
    return (
        await session.execute(
            select(func.count(PersonalDocument.id)).where(
                PersonalDocument.user_id == user.id,
                PersonalDocument.valid_until < date.today(),
            )
        )
    ).scalar_one()


def _order(context: Context) -> tuple:
    """Clubs by name, series newest year first, events by date (undated last)."""
    kind = ["club", "series", "event"].index(context.kind)
    if context.kind == "series":
        return (kind, -(context.year or 0), context.name.lower())
    if context.kind == "event":
        return (
            kind,
            context.starts_on is None,
            context.starts_on or date.min,
            context.name.lower(),
        )
    return (kind, context.name.lower())
