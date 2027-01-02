"""*Applies to*: an access token narrowed to one club, event or series (Story S-11,
decided by the owner 2026-12-30) — all of its area, or exactly one object of the area's
kind (``workspace.json`` ``areas.*.target``, :func:`app.mcp_areas.area_target`).

**One table, read two ways.** :data:`LIES_IN` names, per argument of an operation, how its
value is placed: ``club_id`` is a club, ``event_id`` an event and its series, a ``team_id``
its club, event and series, a ``person_id`` the clubs the person is an active member of, …
From the OpenAPI document :func:`plan` derives, per operation and kind, which arguments
are checked and which one is narrowed; :func:`narrow` applies that plan to one call. So
a new route is placed by its parameters' names, without a line of its own, and an
operation that names nothing is refused (``app/mcp.py`` hides it from the token).

Reading and writing alike: every argument the plan names must lie in the token's object,
and a list's filter of the kind (``club_id``, ``host_club_id``, ``event_id``,
``series_id``) is set to it, whatever was asked.

:func:`targets` is what a person may narrow a token to: objects of the kind they hold a
relation on — or, holding the area's relation on the whole site, every one (though
the choice offers only their own).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Select, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import authz
from app.authz import SITE, ObjectType
from app.mcp_areas import area_target
from app.models import (
    Club,
    ClubMembership,
    Event,
    ExpenseClaim,
    MediaItem,
    MembershipStatus,
    Person,
    Post,
    Series,
    Team,
)
from app.models.auth import Relation, User
from app.models.racing import Flight, Race
from app.pagination import PageParams, apply_search, paginate
from app.problems import Problem

#: Where an object lies: kind → the ids of that kind it is in (an event: itself and its
#: series).
Lies = dict[str, set[int]]

KINDS = ("club", "event", "series")


@dataclass(frozen=True)
class Placed:
    """An argument whose value is an object: the ``kinds`` it can lie in, and ``load``,
    answering where one lies (``None``: no such object — the route's own 404)."""

    kinds: tuple[str, ...]
    load: Callable[[AsyncSession, int], Awaitable[Lies | None]]
    #: Placed only through others (a person through their clubs): checked only where no
    #: other argument places the call — beside a ``club_id`` the route decides whether the
    #: person belongs (being added, asking to join).
    weak: bool = False


def _lies(kinds: tuple[str, ...]) -> Lies:
    return {kind: set() for kind in kinds}


async def _club(session: AsyncSession, club_id: int) -> Lies | None:
    return {"club": {club_id}}


async def _series(session: AsyncSession, series_id: int) -> Lies | None:
    return {"series": {series_id}}


async def _event(session: AsyncSession, event_id: int) -> Lies | None:
    found = (await session.execute(select(Event.series_id).where(Event.id == event_id))).first()
    if found is None:
        return None
    return {"event": {event_id}, "series": {found[0]} if found[0] else set()}


def _merge(into: Lies, more: Lies | None) -> Lies:
    for kind, ids in (more or {}).items():
        into.setdefault(kind, set()).update(ids)
    return into


async def _of_event_or_series(
    session: AsyncSession, event_id: int | None, series_id: int | None, kinds: tuple[str, ...]
) -> Lies:
    lies = _lies(kinds)
    if event_id is not None:
        _merge(lies, await _event(session, event_id))
    if series_id is not None:
        lies["series"].add(series_id)
    return lies


async def _team(session: AsyncSession, team_id: int) -> Lies | None:
    found = (
        await session.execute(
            select(Team.club_id, Team.event_id, Team.series_id).where(Team.id == team_id)
        )
    ).first()
    if found is None:
        return None
    lies = await _of_event_or_series(session, found[1], found[2], ("club", "event", "series"))
    lies["club"].add(found[0])
    return lies


async def _race(session: AsyncSession, race_id: int) -> Lies | None:
    found = (
        await session.execute(
            select(Flight.event_id)
            .join(Race, Race.flight_id == Flight.id)
            .where(Race.id == race_id)
        )
    ).first()
    return None if found is None else await _event(session, found[0])


async def _claim(session: AsyncSession, claim_id: int) -> Lies | None:
    found = (
        await session.execute(
            select(ExpenseClaim.event_id, ExpenseClaim.club_id).where(ExpenseClaim.id == claim_id)
        )
    ).first()
    if found is None:
        return None
    lies = await _of_event_or_series(session, found[0], None, ("club", "event", "series"))
    if found[1] is not None:
        lies["club"].add(found[1])
    return lies


def _tagged(model) -> Callable[[AsyncSession, int], Awaitable[Lies | None]]:
    """A post or a picture: in its event (and that event's series) or in its series."""

    async def load(session: AsyncSession, object_id: int) -> Lies | None:
        found = (
            await session.execute(
                select(model.event_id, model.series_id).where(model.id == object_id)
            )
        ).first()
        if found is None:
            return None
        return await _of_event_or_series(session, found[0], found[1], ("event", "series"))

    return load


async def _clubs_of(session: AsyncSession, where) -> Lies:
    rows = await session.execute(
        select(ClubMembership.club_id)
        .join(Person, Person.id == ClubMembership.person_id)
        .where(where, ClubMembership.status == MembershipStatus.ACTIVE)
    )
    return {"club": set(rows.scalars())}


async def _person(session: AsyncSession, person_id: int) -> Lies | None:
    return await _clubs_of(session, Person.id == person_id)


async def _user(session: AsyncSession, user_id: int) -> Lies | None:
    return await _clubs_of(session, Person.user_id == user_id)


#: Argument → where its object lies (module doc). An argument not named here places
#: nothing — an announcement, a document, a claim's item are reached through the object
#: their path names beside them.
LIES_IN: dict[str, Placed] = {
    "club_id": Placed(("club",), _club),
    "host_club_id": Placed(("club",), _club),
    "event_id": Placed(("event", "series"), _event),
    "series_id": Placed(("series",), _series),
    "team_id": Placed(("club", "event", "series"), _team),
    "race_id": Placed(("event", "series"), _race),
    "claim_id": Placed(("club", "event", "series"), _claim),
    "post_id": Placed(("event", "series"), _tagged(Post)),
    "media_id": Placed(("event", "series"), _tagged(MediaItem)),
    "person_id": Placed(("club",), _person, weak=True),
    "user_id": Placed(("club",), _user, weak=True),
}

#: Per writing operation, the ids it takes that place nothing, each with its reason
#: (review B.14). Every id of a writing operation is in :data:`LIES_IN` or here
#: (``tests/architecture/test_mcp_scope.py``), so a new argument of another name is a
#: decision, never a silent gap in the narrowing.
NOT_PLACING: dict[tuple[str, str], str] = {
    ("create_event", "venue_id"): "a venue is shared by every club and series",
    ("update_event", "venue_id"): "a venue is shared by every club and series",
    ("create_series", "league_id"): "a league links the years of series; no kind of its own",
    ("update_series", "league_id"): "a league links the years of series; no kind of its own",
    ("create_post", "league_ids"): "a league tag; the post is placed by its event or series",
    ("update_post", "league_ids"): "a league tag; the post is placed by its event or series",
    ("preview_post", "league_ids"): "a league tag; the post is placed by its event or series",
    (
        "retract_announcement",
        "announcement_id",
    ): "a part of the object its path names beside it, which places it (event_id)",
    (
        "update_claim_item",
        "item_id",
    ): "a part of the object its path names beside it, which places it (claim_id)",
    (
        "delete_claim_item",
        "item_id",
    ): "a part of the object its path names beside it, which places it (claim_id)",
    (
        "upload_claim_document",
        "item_id",
    ): "a part of the object its path names beside it, which places it (claim_id)",
    (
        "delete_claim_document",
        "document_id",
    ): "a part of the object its path names beside it, which places it (claim_id)",
    (
        "unlink_guardian",
        "tuple_id",
    ): "a part of the object its path names beside it, which places it (person_id)",
    ("delete_tuple", "tuple_id"): "places nothing: refused to a narrowed token",
    ("delete_my_document", "document_id"): "the caller's own; refused to a narrowed token",
    ("fail_payment", "payment_id"): "places nothing: refused to a narrowed token",
    ("revoke_import_key", "key_id"): "the site's editorial; refused to a narrowed token",
    ("mark_feedback", "feedback_id"): "the site's feedback; refused to a narrowed token",
    ("import_media", "external_id"): "an outside system's id, not an object here",
    ("invite_judges", "event_ids"): "several events; refused to a narrowed token",
    ("invite_judges", "user_ids"): "accounts invited; refused to a narrowed token",
    ("message_judges", "user_ids"): "accounts written to; refused to a narrowed token",
}

#: A list's filter naming the kind — set to the token's object (module doc).
FILTERS: dict[str, tuple[str, ...]] = {
    "club": ("club_id", "host_club_id"),
    "event": ("event_id",),
    "series": ("series_id",),
}
#: Where a list names its own kind ``id``.
OWN_ID_FILTER: dict[tuple[str, str], str] = {
    ("list_all_events", "event"): "id",
    ("list_all_series", "series"): "id",
}


@dataclass(frozen=True)
class Plan:
    """One operation for one kind: the arguments checked when given, and the one set to
    the token's object — a list's filter (``query``), or what a new thing's body names
    when nothing else places it. Neither: the operation cannot be narrowed."""

    checked: tuple[str, ...] = ()
    narrowed: str | None = None
    narrowed_in_query: bool = False
    #: Of ``checked``, those every call gives (in the path, or required in the body).
    checked_required: tuple[str, ...] = ()

    @property
    def narrowable(self) -> bool:
        return bool(self.checked_required) or self.narrowed is not None


def _body_schema(spec: dict[str, Any], operation: dict[str, Any]) -> dict[str, Any]:
    content = operation.get("requestBody", {}).get("content", {})
    schema = next(iter(content.values()), {}).get("schema", {})
    if "$ref" in schema:
        schema = spec["components"]["schemas"][schema["$ref"].rsplit("/", 1)[1]]
    return schema


def plan(spec: dict[str, Any], method: str, path: str, operation_id: str, kind: str) -> Plan:
    """How one operation of the OpenAPI ``spec`` is narrowed to one object of ``kind``."""
    operation = spec["paths"][path][method.lower()]
    params = operation.get("parameters", [])
    in_path = [p["name"] for p in params if p["in"] == "path"]
    in_query = [p["name"] for p in params if p["in"] == "query"]
    body = _body_schema(spec, operation)
    body_props = list(body.get("properties", {}))
    required = set(in_path) | set(body.get("required", []))

    def places(name: str) -> bool:
        return name in LIES_IN and kind in LIES_IN[name].kinds

    checked = tuple(name for name in [*in_path, *body_props] if places(name))
    strong = tuple(name for name in checked if not LIES_IN[name].weak)
    checked = strong or checked
    checked_required = tuple(name for name in checked if name in required)
    if checked_required:
        return Plan(checked, checked_required=checked_required)
    names = (OWN_ID_FILTER.get((operation_id, kind)), *FILTERS[kind])
    for name in names:
        if name is None:
            continue
        if method.upper() == "GET" and name in in_query:
            return Plan(checked, name, narrowed_in_query=True)
        if method.upper() == "POST" and name in body_props and name not in required:
            return Plan(checked, name)
    return Plan(checked)


def plans(spec: dict[str, Any], only: frozenset[str]) -> dict[tuple[str, str], Plan]:
    """(operation id, kind) → its plan, for the operations ``only``."""
    return {
        (operation["operationId"], kind): plan(spec, method, path, operation["operationId"], kind)
        for path, item in spec["paths"].items()
        for method, operation in item.items()
        if operation.get("operationId") in only
        for kind in KINDS
    }


def outside(kind: str, target_id: int, shown: str) -> Problem:
    return Problem(
        403,
        "token-scope-outside",
        "This connection applies to another object.",
        detail=f"This connection applies to {kind} {target_id} ('{shown}') alone.",
        kind=kind,
        id=target_id,
    )


def unresolved(kind: str, target_id: int, operation: str) -> Problem:
    return Problem(
        403,
        "token-scope-unresolved",
        "This operation cannot be narrowed to the object the connection applies to.",
        detail=f"{operation} names no {kind}; this connection applies to {kind} {target_id}.",
        kind=kind,
        id=target_id,
    )


async def narrow(
    session: AsyncSession,
    the_plan: Plan,
    kind: str,
    target_id: int,
    arguments: dict[str, Any],
    *,
    operation: str,
    shown: str,
) -> dict[str, Any]:
    """One call's arguments narrowed to the token's object — or a refusal (module doc)."""
    if not the_plan.narrowable:
        raise unresolved(kind, target_id, operation)
    arguments = dict(arguments)
    if the_plan.narrowed is not None:
        if the_plan.narrowed_in_query:
            arguments[the_plan.narrowed] = target_id
        elif not any(arguments.get(name) is not None for name in the_plan.checked):
            # A new thing placed by nothing else is placed in the object.
            arguments[the_plan.narrowed] = target_id
    for name in the_plan.checked:
        value = arguments.get(name)
        if value is None:
            continue
        try:
            object_id = int(value)
        except (TypeError, ValueError):
            continue  # the route refuses it (422)
        lies = await LIES_IN[name].load(session, object_id)
        if lies is not None and target_id not in lies.get(kind, set()):
            raise outside(kind, target_id, shown)
    return arguments


# ------------------------------------------------------------- what a token may name

#: Per area, the relations on the whole site that make every object of its kind
#: choosable — the site's admin everywhere, the race committee its events, …
SITE_WIDE: dict[str, tuple[Relation, ...]] = {
    "club": (Relation.ADMIN,),
    "event": (Relation.ADMIN, Relation.RACE_OFFICER),
    "race": (Relation.ADMIN, Relation.RACE_OFFICER),
    "jury": (Relation.ADMIN, Relation.JURY_ORGANIZER),
    "editorial": (Relation.ADMIN, Relation.EDITOR),
}

_TABLES = {"club": Club, "event": Event, "series": Series}
_OBJECT_TYPES = {"club": ObjectType.CLUB, "event": ObjectType.EVENT, "series": ObjectType.SERIES}


def kind_of(area: str) -> str:
    kind = area_target(area)
    if kind is None:
        raise Problem(422, "token-target-none", "This area has nothing to narrow to.", area=area)
    return kind


def _held(user: User, object_type: ObjectType) -> set[int]:
    return {
        held.object.id
        for held in authz.tuples(user)
        if held.object.type is object_type
        and held.object.id is not None
        and authz.in_effect(user, held.relation, held.object)
    }


def _choosable(user: User, area: str, *, own: bool = False) -> Select:
    """What ``user`` may narrow a token of ``area`` to; ``own``: only what they hold a
    relation on themselves — what the choice offers, even to the site's admin, whose
    "all" covers the rest (decided by the owner 2026-12-31)."""
    kind = kind_of(area)
    table = _TABLES[kind]
    name = table.title if kind == "event" else table.name
    stmt = select(table.id, name.label("name"))
    if own or not authz.check(user, *SITE_WIDE[area], on=SITE):
        mine = _held(user, _OBJECT_TYPES[kind])
        if kind == "event":
            series = _held(user, ObjectType.SERIES)
            stmt = stmt.where(or_(Event.id.in_(mine), Event.series_id.in_(series)))
        else:
            stmt = stmt.where(table.id.in_(mine))
    return stmt


async def targets(
    session: AsyncSession,
    user: User,
    area: str,
    params: PageParams,
    *,
    q: str | None = None,
    object_id: int | None = None,
) -> Any:
    """What the choice offers ``user`` for a token of ``area`` — their own objects, searched
    by name; events the latest first, the rest by name. ``object_id``: that one, if they
    may name it at all (the chosen one is shown even when not their own)."""
    kind = kind_of(area)
    table = _TABLES[kind]
    stmt = _choosable(user, area, own=object_id is None)
    if object_id is not None:
        stmt = stmt.where(table.id == object_id)
    stmt = apply_search(stmt, q, table.title if kind == "event" else table.name)
    if kind == "event":
        stmt = stmt.order_by(Event.starts_on.desc().nulls_last(), Event.id.desc())
    elif kind == "series":
        stmt = stmt.order_by(Series.year.desc().nulls_last(), Series.name)
    else:
        stmt = stmt.order_by(Club.name)
    return await paginate(
        session, stmt, params, transformer=lambda rows: [{"id": r.id, "name": r.name} for r in rows]
    )


async def accepted(session: AsyncSession, user: User, area: str, object_id: int) -> str:
    """The kind of a target ``user`` may name for ``area`` — or a refusal."""
    kind = kind_of(area)
    found = (
        await session.execute(_choosable(user, area).where(_TABLES[kind].id == object_id))
    ).first()
    if found is None:
        raise Problem(
            422, "token-target-refused", "You cannot narrow a token to this object.", id=object_id
        )
    return kind


async def shown(session: AsyncSession, kind: str, object_id: int) -> str:
    """How the object is told — its name, or its id once it is gone."""
    table = _TABLES[kind]
    name = table.title if kind == "event" else table.name
    found = (await session.execute(select(name).where(table.id == object_id))).first()
    return found[0] if found else f"#{object_id}"
