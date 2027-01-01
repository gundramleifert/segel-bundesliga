"""Story Z-2: the authorization facade (`app/authz.py`) answers from the model alone.

No database: a person is a ``User`` with its tuples in memory, which is all the in-process
backend reads — and what an OpenFGA server would hold instead.
"""

import pytest

from app import authz
from app.authz import SITE, ObjectRef
from app.models import Club, Event
from app.models.auth import (
    CONFIDENTIALITY_VERSION,
    ConfidentialityUndertaking,
    Grant,
    ObjectType,
    Relation,
    User,
    writable,
)

CLUB = ObjectRef(ObjectType.CLUB, 3)


def person(*tuples: Grant, bound: bool = True) -> User:
    """Bound to confidentiality (Story A-18) unless ``bound=False``."""
    undertakings = [ConfidentialityUndertaking(version=CONFIDENTIALITY_VERSION)] if bound else []
    return User(
        email="p@example.com", display_name="P", grants=list(tuples), undertakings=undertakings
    )


def test_objects_are_written_and_read_in_fga_notation():
    assert str(CLUB) == "club:3" and str(SITE) == "site"
    assert ObjectRef.parse("event:7") == ObjectRef(ObjectType.EVENT, 7)
    assert ObjectRef.parse("site") is SITE
    for bad in ("club", "club:x", "site:1", "boat:2"):
        with pytest.raises(ValueError):
            ObjectRef.parse(bad)
    # A loaded object, a ref and its notation name the same thing.
    assert authz.ref(Club(id=3)) == authz.ref("club:3") == CLUB


def test_a_clubs_admin_is_its_manager_but_holds_no_manager_tuple():
    admin = person(Grant(relation=Relation.ADMIN, club_id=3))
    assert authz.check(admin, Relation.MANAGER, on=CLUB)
    assert not authz.read(admin, Relation.MANAGER, CLUB)
    assert not authz.check(admin, Relation.MANAGER, on=ObjectRef(ObjectType.CLUB, 4))
    # Listing follows the same rule on the object itself …
    assert authz.list_objects(admin, Relation.MANAGER, ObjectType.CLUB) == {3}
    # … and a member is no manager.
    member = person(Grant(relation=Relation.MEMBER, club_id=3))
    assert not authz.check(member, Relation.MANAGER, on=CLUB)
    assert authz.list_objects(member, Relation.MANAGER, ObjectType.CLUB) == set()


def test_the_sites_admin_reaches_everything_but_lists_nothing():
    site_admin = person(Grant(relation=Relation.ADMIN))
    assert authz.check(site_admin, Relation.MANAGER, on=CLUB)
    assert authz.check(site_admin, Relation.ADMIN, on=ObjectRef(ObjectType.PERSON, 9))
    # "Every club" is a query, not a list of tuples.
    assert authz.list_objects(site_admin, Relation.MANAGER, ObjectType.CLUB) == set()


def test_the_sites_admin_waits_for_the_undertaking():
    """Story A-18: unbound, the site's admin reaches nothing through the tuple — nor does
    an undertaking of an older version bind."""
    unbound = person(Grant(relation=Relation.ADMIN), bound=False)
    assert not authz.check(unbound, Relation.ADMIN)
    assert not authz.check(unbound, Relation.MANAGER, on=CLUB)
    assert not authz.check(unbound, Relation.ADMIN, on=ObjectRef(ObjectType.PERSON, 9))
    assert authz.read(unbound, Relation.ADMIN)  # the tuple is written all the same
    old = person(Grant(relation=Relation.ADMIN), bound=False)
    old.undertakings = [ConfidentialityUndertaking(version="2000-01-01")]
    assert not authz.check(old, Relation.MANAGER, on=CLUB)
    # Other relations are not bound.
    editor = person(Grant(relation=Relation.EDITOR), bound=False)
    assert authz.check(editor, Relation.EDITOR)


def test_an_event_reaches_its_series_and_host_club():
    event = Event(id=5, title="Act", series_id=2, host_club_id=3)
    own = Event(id=6, title="Club Cup", host_club_id=3)
    host_admin = person(Grant(relation=Relation.ADMIN, club_id=3))
    host_manager = person(Grant(relation=Relation.MANAGER, club_id=3))
    series_officer = person(Grant(relation=Relation.RACE_OFFICER, series_id=2))
    # The host club's admin organizes the club's own event, never a series' (2026-12-16).
    assert authz.check(host_admin, Relation.ADMIN, on=own)
    assert not authz.check(host_admin, Relation.ADMIN, Relation.MANAGER, on=event)
    # It pays for both: the club's purse is its admin's too.
    assert authz.check(host_admin, Relation.TREASURER, on=event)
    # The club's team manager organizes none of the events it hosts (review 4.1).
    assert not authz.check(host_manager, Relation.MANAGER, on=event)
    assert not authz.check(host_manager, Relation.MANAGER, on=own)
    assert authz.check(series_officer, Relation.RACE_OFFICER, on=event)
    assert not authz.check(series_officer, Relation.MANAGER, on=event)
    # Named only by its ref, an event brings no containers: refused, pass the event itself.
    with pytest.raises(TypeError):
        authz.check(host_admin, Relation.MANAGER, on=ObjectRef(ObjectType.EVENT, 6))


def test_a_sailors_admin_is_derived_and_cannot_be_written():
    assert Relation.ADMIN not in writable(ObjectType.PERSON)
    assert writable(ObjectType.PERSON) == [Relation.GUARDIAN]


def test_ensure_refuses_with_a_typed_problem():
    from app.problems import Problem

    with pytest.raises(Problem) as refused:
        authz.ensure(person(), Relation.MANAGER, on=CLUB, code="club-not-yours")
    assert (refused.value.status, refused.value.code) == (403, "club-not-yours")
    authz.ensure(person(Grant(relation=Relation.MANAGER, club_id=3)), Relation.MANAGER, on=CLUB)


# ---- The model, rule by rule (review 4.7) ----------------------------------------------
#
# Built from `SCHEMA`, so a new relation or a new term is tested the day it is written:
# every term of every `define` is one case — a person holding exactly what the term names,
# on the object it names, holds the relation; moved to another object, they do not.

from app.models import Person  # noqa: E402
from app.models.auth import GRANT_COLUMN, SCHEMA  # noqa: E402
from app.models.org import ClubMembership, MembershipStatus  # noqa: E402

SERIES_ID, HOST_ID, EVENT_ID, PERSON_ID, OTHER = 2, 3, 5, 9, 77


def grant(relation: str, on: ObjectRef) -> Grant:
    column = GRANT_COLUMN.get(on.type)
    return Grant(relation=relation, **({column: on.id} if column else {}))


def loaded(object_type: ObjectType, *, in_series: bool = True):
    """The object a check is asked on, loaded, with every container an edge can reach: an
    event of series 2 hosted by club 3 (or the club's own event), a sailor in club 3."""
    if object_type is ObjectType.EVENT:
        return Event(
            id=EVENT_ID, title="E", series_id=SERIES_ID if in_series else None, host_club_id=HOST_ID
        )
    if object_type is ObjectType.PERSON:
        return Person(
            id=PERSON_ID,
            first_name="S",
            club_memberships=[ClubMembership(club_id=HOST_ID, status=MembershipStatus.ACTIVE)],
        )
    return {
        ObjectType.SITE: SITE,
        ObjectType.CLUB: ObjectRef(ObjectType.CLUB, HOST_ID),
        ObjectType.SERIES: ObjectRef(ObjectType.SERIES, SERIES_ID),
    }[object_type]


#: Where each edge leads from the objects `loaded` builds.
EDGE_TARGET = {
    "site": SITE,
    "series": ObjectRef(ObjectType.SERIES, SERIES_ID),
    "host_club": ObjectRef(ObjectType.CLUB, HOST_ID),
    "own_club": ObjectRef(ObjectType.CLUB, HOST_ID),
    "club": ObjectRef(ObjectType.CLUB, HOST_ID),
}


def _elsewhere(target: ObjectRef) -> ObjectRef:
    return target if target.type is ObjectType.SITE else ObjectRef(target.type, OTHER)


CASES = [
    pytest.param(
        object_type,
        relation,
        term,
        id=f"{object_type}.{relation}<-{term.relation}"
        + (f" from {term.edge}" if term.edge else ""),
    )
    for object_type, relations in SCHEMA.items()
    for relation, terms in relations.items()
    for term in terms
]


def witness(object_type: ObjectType, relation: str, here: ObjectRef, term=None) -> Grant:
    """The one tuple through which ``relation`` holds on ``here`` by ``term`` (its first
    term when none is given), followed down to a relation that can be written."""
    term = term or SCHEMA[object_type][Relation(relation)][0]
    if term.relation == "direct":
        return grant(relation, here)
    if term.edge is None:
        return witness(object_type, term.relation, here)
    target = EDGE_TARGET[term.edge]
    return witness(target.type, term.relation, target)


@pytest.mark.parametrize(("object_type", "relation", "term"), CASES)
def test_every_term_of_the_model_holds_and_only_where_it_points(object_type, relation, term):
    on = loaded(object_type, in_series=term.edge != "own_club")
    through = witness(object_type, relation, authz.ref(on), term)
    assert authz.check(person(through), relation, on=on)
    target = through.ref
    if target.type is not ObjectType.SITE:
        moved = grant(through.relation, _elsewhere(target))
        assert not authz.check(person(moved), relation, on=on)


@pytest.mark.parametrize(
    ("object_type", "relation"),
    [(t, r) for t, relations in SCHEMA.items() for r in relations],
    ids=lambda v: str(v),
)
def test_nobody_holds_anything_without_a_tuple(object_type, relation):
    assert not authz.check(person(), relation, on=loaded(object_type))


def test_a_series_event_is_not_its_host_clubs_own():
    """`own_club` is the host club of an event outside a series only (2026-12-16): the
    club's admin administers its own cup, not the series' act it hosts — but pays for both."""
    host_admin = person(grant(Relation.ADMIN, ObjectRef(ObjectType.CLUB, HOST_ID)))
    assert authz.check(host_admin, Relation.ADMIN, on=loaded(ObjectType.EVENT, in_series=False))
    assert not authz.check(host_admin, Relation.ADMIN, on=loaded(ObjectType.EVENT))
    assert authz.check(host_admin, Relation.TREASURER, on=loaded(ObjectType.EVENT))


def test_a_sailors_manager_comes_from_an_active_membership_only():
    club_manager = person(grant(Relation.MANAGER, ObjectRef(ObjectType.CLUB, HOST_ID)))
    sailor = loaded(ObjectType.PERSON)
    assert authz.check(club_manager, Relation.MANAGER, on=sailor)
    sailor.club_memberships[0].status = MembershipStatus.INVITED
    assert not authz.check(club_manager, Relation.MANAGER, on=sailor)


def test_a_container_reaches_no_further_than_the_site():
    """From an event one step up, then only the site: a series' race officer is the event's,
    but a relation the series only holds *from the site* is not carried twice over."""
    site_officer = person(grant(Relation.RACE_OFFICER, SITE))
    # race_officer from site on the event directly, and through the series' own rule.
    assert authz.check(site_officer, Relation.RACE_OFFICER, on=loaded(ObjectType.EVENT))
    assert authz.check(site_officer, Relation.MANAGER, on=loaded(ObjectType.EVENT))
    assert not authz.check(site_officer, Relation.ADMIN, on=loaded(ObjectType.EVENT))


# ---- The two traps of review 4.4 --------------------------------------------------------


@pytest.mark.parametrize(
    "named",
    [
        ObjectRef(ObjectType.EVENT, EVENT_ID),
        f"event:{EVENT_ID}",
        ObjectRef(ObjectType.PERSON, PERSON_ID),
        f"person:{PERSON_ID}",
    ],
)
def test_a_check_on_an_object_with_containers_needs_the_object_itself(named):
    """An event's series and host club, a sailor's clubs, are columns and rows of the loaded
    object; a ref cannot bring them, and answering anyway would silently deny what comes
    from them. So a ref is refused — `read` (the tuple itself) still takes one."""
    holder = person(
        grant(Relation.ADMIN, ObjectRef(ObjectType.SERIES, SERIES_ID)),
        grant(Relation.MANAGER, ObjectRef(ObjectType.CLUB, HOST_ID)),
    )
    relation = Relation.ADMIN if "event" in str(named) else Relation.MANAGER
    assert authz.check(holder, relation, on=loaded(authz.ref(named).type))
    with pytest.raises(TypeError, match="loaded"):
        authz.check(holder, relation, on=named)
    with pytest.raises(TypeError, match="loaded"):
        holder.can(relation, on=named)
    assert not authz.read(holder, relation, named)


def test_a_ref_is_enough_where_only_the_site_is_above():
    """Where every rule of the relation stays on the object or goes to the site — a club, a
    series, a sailor's derived admin — a ref answers as the object would."""
    assert authz.check(person(grant(Relation.ADMIN, SITE)), Relation.ADMIN, on="person:9")
    club_admin = person(grant(Relation.ADMIN, ObjectRef(ObjectType.CLUB, HOST_ID)))
    assert authz.check(club_admin, Relation.MANAGER, on=f"club:{HOST_ID}")
    assert authz.check(person(grant(Relation.ADMIN, SITE)), Relation.EDITOR, on="series:2")


#: What `list_objects` does not see: it lists tuples on the object itself (and what they
#: imply there), never what comes from a container. Every such edge is listed here, so a
#: new one fails this test and its author decides how the lists that depend on it —
#: `routers/events.py::_reach_of`, `services/expenses.py` — reach it.
NOT_LISTED = {
    (ObjectType.CLUB, Relation.ADMIN, "admin", "site"),
    (ObjectType.SERIES, Relation.ADMIN, "admin", "site"),
    (ObjectType.SERIES, Relation.RACE_OFFICER, "race_officer", "site"),
    (ObjectType.SERIES, Relation.EDITOR, "editor", "site"),
    (ObjectType.EVENT, Relation.ADMIN, "admin", "series"),
    (ObjectType.EVENT, Relation.ADMIN, "admin", "own_club"),
    (ObjectType.EVENT, Relation.ADMIN, "admin", "site"),
    (ObjectType.EVENT, Relation.MANAGER, "manager", "series"),
    (ObjectType.EVENT, Relation.MANAGER, "race_officer", "site"),
    (ObjectType.EVENT, Relation.RACE_OFFICER, "race_officer", "series"),
    (ObjectType.EVENT, Relation.RACE_OFFICER, "race_officer", "site"),
    (ObjectType.EVENT, Relation.JURY, "jury", "series"),
    (ObjectType.EVENT, Relation.TREASURER, "treasurer", "host_club"),
    (ObjectType.EVENT, Relation.EDITOR, "editor", "series"),
    (ObjectType.EVENT, Relation.EDITOR, "editor", "site"),
    (ObjectType.PERSON, Relation.ADMIN, "admin", "site"),
    (ObjectType.PERSON, Relation.MANAGER, "manager", "club"),
}


def test_list_objects_names_every_edge_it_does_not_follow():
    edges = {
        (object_type, relation, term.relation, term.edge)
        for object_type, relations in SCHEMA.items()
        if object_type is not ObjectType.SITE
        for relation, terms in relations.items()
        for term in terms
        if term.edge is not None
    }
    assert edges == NOT_LISTED
    for object_type, relation, holder, edge in NOT_LISTED:
        through_container = person(grant(holder, EDGE_TARGET[edge]))
        assert authz.list_objects(through_container, relation, object_type) == set()


@pytest.mark.parametrize(
    ("object_type", "relation"),
    [(t, r) for t, relations in SCHEMA.items() if t is not ObjectType.SITE for r in relations],
    ids=lambda v: str(v),
)
def test_list_objects_agrees_with_check_on_the_object_itself(object_type, relation):
    """Whatever a tuple on the object itself gives, `list_objects` lists — the same answer
    `check` gives, restricted to same-object terms."""
    on = loaded(object_type)
    here = authz.ref(on)
    for holder, terms in SCHEMA[object_type].items():
        if not any(t.relation == "direct" for t in terms):
            continue  # derived only, never a tuple on the object
        someone = person(grant(holder, here))
        listed = here.id in authz.list_objects(someone, relation, object_type)
        assert listed == authz.check(someone, relation, on=on), (holder, relation)
