"""The authorization facade — every permission question goes through here (Story Z-2).

The model is OpenFGA's: relation tuples ``user:relation:object`` and the rewrite rules in
:data:`app.models.auth.MODEL`. This module is its API, named after OpenFGA's own, so that
the in-process interpreter behind it could one day be an OpenFGA server and the callers
would not notice:

* :class:`ObjectRef` — an object as ``type:id`` (``club:3``; the site has no id). FGA's
  object notation, never an ORM instance's class name. Defined in `app/models/auth.py`
  (a ``Grant`` names its object with it) and taken from here.
* :func:`check` — FGA ``Check``: does any of these relations hold on the object, directly
  or through the rewrite rules? The one answer to "may this person …".
* :func:`read` — FGA ``Read``: is this exact tuple written? For the few places where the
  tuple itself is the fact (an expense claim is filed by those *named* on the event, not by
  everyone the model lets act there — Stories F-2, F-3).
* :func:`list_objects` — FGA ``ListObjects``, for "everything I organize" listings.
* :func:`ensure` — :func:`check`, or the typed 403.
* :func:`in_effect` — the one gate on a written tuple: the site's ``admin`` takes effect
  once its holder accepted the confidentiality undertaking (Story A-18); a request
  refused for want of it answers ``confidentiality-required`` (``begin_request``,
  :func:`refused_for_confidentiality`).
* Writing and deleting tuples — FGA ``Write``/``Delete`` — is `app/services/grants.py`,
  which also owns the schema check, the audit log and the last-organizer rule.

What the in-process backend needs from its callers: the person's tuples are loaded with
the ``User`` (one query), and an event is passed as the ``Event`` itself, because its two
containers (``series``, ``host_club``) are foreign keys on the row — on an FGA server they
would be tuples of their own — and a person as the ``Person``, which brings the clubs they
are in (``ClubMembership``). :func:`check` refuses a ref where a rule of the relation
reaches such a container (:data:`NEEDS_LOADED`, review 4.4) instead of answering without
it. :func:`list_objects` never follows a container; the edges it leaves out are listed in
``tests/unit/test_authz.py::NOT_LISTED``. Summary roles (``User.roles``) are for the navigation and
never answer a permission question.

A club's ``member`` is a written tuple like every other (#52: every person has an
account); only the membership writes it (`app/services/participation.py`).
"""

from __future__ import annotations

from contextvars import ContextVar
from typing import TYPE_CHECKING, NamedTuple

from app.models.auth import CONFIDENTIAL, SCHEMA, SITE, ObjectRef, ObjectType, Relation
from app.problems import Problem

if TYPE_CHECKING:
    from app.models.auth import User


class RelationTuple(NamedTuple):
    """A tuple as FGA's ``Read`` returns it, the user left implicit."""

    relation: str
    object: ObjectRef


#: What may name an object: a ref, ``"club:3"``, ``ObjectType.SITE``, or a loaded
#: ``Club``/``Series``/``Event``/``Person`` (an event this way brings its containers).
On = object

_KIND = {
    "Club": ObjectType.CLUB,
    "Series": ObjectType.SERIES,
    "Event": ObjectType.EVENT,
    "Person": ObjectType.PERSON,
}


def ref(on: On) -> ObjectRef:
    """The object, as a ref."""
    if isinstance(on, ObjectRef):
        return on
    if on is ObjectType.SITE or on == "site":
        return SITE
    if isinstance(on, str):
        return ObjectRef.parse(on)
    kind = _KIND.get(type(on).__name__)
    if kind is None:
        raise TypeError(f"not an object a relation can be held on: {type(on).__name__}")
    return ObjectRef(kind, on.id)  # type: ignore[attr-defined]


#: The objects a rule's ``from <edge>`` reaches — an edge may reach several (a sailor
#: sails for every club they are connected to).
Edges = dict[str, tuple[ObjectRef, ...]]


def _edges(on: On) -> Edges:
    """The site always; for a loaded event its series and host club — ``own_club`` too when
    it is the club's own event, outside any series; for a loaded sailor
    the clubs they sail for."""
    edges: Edges = {"site": (SITE,)}
    kind = type(on).__name__
    if kind == "Event":
        if on.series_id is not None:  # type: ignore[attr-defined]
            edges["series"] = (ObjectRef(ObjectType.SERIES, on.series_id),)  # type: ignore[attr-defined]
        if on.host_club_id is not None:  # type: ignore[attr-defined]
            edges["host_club"] = (ObjectRef(ObjectType.CLUB, on.host_club_id),)  # type: ignore[attr-defined]
            if on.series_id is None:  # type: ignore[attr-defined]
                edges["own_club"] = edges["host_club"]
    elif kind == "Person":
        edges["club"] = tuple(ObjectRef(ObjectType.CLUB, c) for c in on.club_ids)  # type: ignore[attr-defined]
    return edges


def _reaches_a_container(object_type: ObjectType, relation: Relation) -> bool:
    terms = SCHEMA[object_type].get(relation, ())
    return any(
        edge not in (None, "site")
        or (edge is None and term != "direct" and _reaches_a_container(object_type, Relation(term)))
        for term, edge in terms
    )


#: The relations whose rules reach a container other than the site — on an event its
#: series and host club, on a sailor their clubs. Those containers are columns and rows of
#: the loaded object, so :func:`check` refuses a mere ref for these rather than silently
#: answering without them (review 4.4).
NEEDS_LOADED = frozenset(
    (object_type, relation)
    for object_type, relations in SCHEMA.items()
    for relation in relations
    if _reaches_a_container(object_type, relation)
)


def read(user: User, relation: Relation | str, on: On = SITE) -> bool:
    """Is exactly this tuple written — this relation, on this object, no rewrite? An admin
    does not *hold* ``manager`` on a club, they may merely act as one (:func:`check`)."""
    return RelationTuple(Relation(relation), ref(on)) in tuples(user)


def tuples(user: User) -> list[RelationTuple]:
    """FGA ``Read`` by user: every tuple this person holds, as ``(relation, object)``."""
    return [RelationTuple(g.relation, g.ref) for g in user.grants]


def check(user: User, *relations: Relation | str, on: On = SITE) -> bool:
    """Does any of ``relations`` hold on ``on`` — directly, or through the model's rewrite
    rules (an admin is a manager, a series' manager manages its events, the site's admin
    is admin of everything)?"""
    target, edges = ref(on), _edges(on)
    if isinstance(on, (ObjectRef, str)) and any(
        (target.type, Relation(r)) in NEEDS_LOADED for r in relations
    ):
        raise TypeError(
            f"check on {target} needs the loaded {target.type.value}: a ref brings none of "
            "the containers its rules reach (review 4.4)"
        )
    if any(_check(user, Relation(r), target, edges) for r in relations):
        return True
    if not user.bound_to_confidentiality and any(
        _check(user, Relation(r), target, edges, gated=False) for r in relations
    ):
        _note_waiting()
    return False


#: Per request (``begin_request``): whether a check failed only because a tuple waits for
#: the confidentiality undertaking — a 403 of that request then answers
#: ``confidentiality-required`` (`app/problems.py::problem_handler`, Story A-18). A list,
#: so a check run in the thread pool (a copied context) still marks the request's.
_waiting: ContextVar[list[bool] | None] = ContextVar("confidentiality_waiting", default=None)


def begin_request() -> None:
    """Starts a request's record of refusals for want of the undertaking — called where
    the account is loaded (`app/auth.py`)."""
    _waiting.set([])


def _note_waiting() -> None:
    box = _waiting.get()
    if box is not None:
        box.append(True)


def refused_for_confidentiality() -> bool:
    """Did a check of this request fail only for want of the undertaking (Story A-18)?"""
    return bool(_waiting.get())


def in_effect(user: User, relation: Relation | str, on: On = SITE) -> bool:
    """Does a written tuple take effect? One bound to confidentiality (``CONFIDENTIAL``,
    the site's ``admin``) only once its holder accepted the undertaking in force (Story
    A-18) — **the** gate: every check resolves a written tuple here, so what comes *from*
    the site's admin on a club, a series, an event or a person follows."""
    if (ref(on).type, Relation(relation)) not in CONFIDENTIAL:
        return True
    return user.bound_to_confidentiality


def _check(
    user: User, relation: Relation, target: ObjectRef, edges: Edges, *, gated: bool = True
) -> bool:
    for term, edge in SCHEMA[target.type].get(relation, ()):
        if term == "direct":
            if read(user, relation, target) and (not gated or in_effect(user, relation, target)):
                return True
        elif edge is None:
            if _check(user, Relation(term), target, edges, gated=gated):
                return True
        else:
            # A container has only the site above it.
            for container in edges.get(edge, ()):
                if _check(user, Relation(term), container, {"site": (SITE,)}, gated=gated):
                    return True
    return False


def list_objects(
    user: User, relations: Relation | str | tuple, object_type: ObjectType
) -> set[int]:
    """The objects of this type on which one of ``relations`` holds through a tuple on the
    object itself — a club's ``manager`` includes its ``admin`` (the model's ``or admin``).
    What comes from *above* is not listed: the site's admin may act on every club, but
    "every club" is a query of its own, not a list of tuples; ask :func:`check` for it."""
    wanted = {Relation(r) for r in ((relations,) if isinstance(relations, str) else relations)}
    implied = set()
    while wanted - implied:
        relation = (wanted - implied).pop()
        implied.add(relation)
        for term, edge in SCHEMA.get(object_type, {}).get(relation, ()):
            if term != "direct" and edge is None:
                wanted.add(Relation(term))
    return {
        held.object.id
        for held in tuples(user)
        if held.relation in implied
        and held.object.type is object_type
        and held.object.id is not None
    }


def ensure(
    user: User,
    *relations: Relation | str,
    on: On = SITE,
    code: str = "forbidden",
    title: str = "You lack the permission for this.",
) -> None:
    """:func:`check`, or a typed 403 (`app/problems.py`) naming what was required."""
    if not check(user, *relations, on=on):
        required = sorted(str(r) for r in relations)
        raise Problem(
            403,
            code,
            title,
            detail="Required: " + ", ".join(required) + f" on {ref(on)}.",
            required=required,
        )
