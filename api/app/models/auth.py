"""User accounts, identities and roles.

Whoever signs in proves themselves via an identity provider (Google, Microsoft), a
one-time code to their email address, or a password (Story Z-9). Passwords were long
kept out — no hashes, no reset flow, no liability — and came in on 2026-10-05 because not
every sailor has a Google or Microsoft account and a code on every sign-in is slow on a
pontoon. The code stays the reset, so there is still no reset flow of its own.

An account (``User``) can have several ``Identity`` entries: the same person signs in
with Google one day and by email code the next, landing in the same account. Linked via
the **verified** email address.

**Permissions are relation tuples** (Story Z-2): ``user:relation:object`` — this person
is ``manager`` of club A, ``race_officer`` of event C, ``admin`` of the site. That is the
Zanzibar/OpenFGA model at the size this site needs: the model in OpenFGA's DSL
(:data:`MODEL`, parsed into :data:`SCHEMA`) says which relations each object type has and
what implies what, and the tuples themselves are :class:`Grant` rows. One person holds as
many tuples as they have responsibilities: manager of two clubs and race officer of two
events is four rows. Club **membership** is the ``member`` tuple on the club (Story Z-5).
This module is the data; the questions are asked through `app/authz.py`, the one facade.
"""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from typing import TYPE_CHECKING, NamedTuple

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    and_,
)
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import Mapped, mapped_column, relationship, selectinload

from app.models.base import Base, TimestampMixin, reading, utcnow

if TYPE_CHECKING:
    from app.models.competition import Event, Series
    from app.models.org import Club, Person


class Relation(StrEnum):
    """What a person can *be* to an object — the relation of a tuple (Story Z-2)."""

    ADMIN = "admin"
    """Everything within the object — the site, or one club, series or event — including
    who else holds what on it. The site's admin is admin of every object."""

    EDITOR = "editor"
    """Site, series or event: editorial — news, press releases and pictures, and nothing
    else (decided 2026-10-24). The site's for the association and every league; a
    series' or an event's for posts and pictures about that regatta."""

    MANAGER = "manager"
    """Club, series or event: the organizer. Runs the thing, names its people."""

    RACE_OFFICER = "race_officer"
    """Site, series or event: the race committee — results, race control, trackers. A
    club has none of its own: the events it hosts get theirs from the event, the series
    or the site."""

    JURY = "jury"
    """Series or event: the protest committee. Publishes announcements, hears protests."""

    MEMBER = "member"
    """Club: belongs to it. Implies nothing else, and nothing implies it."""

    GUARDIAN = "guardian"
    """Person: a parent or legal guardian, linked by the child's club (Story V-13) — may
    accept the liability waiver for the child while the child is a minor (Story S-8)."""

    HELPER = "helper"
    """Event: works the day — RIB driver, pontoon, boat handling (Story VA-12). Grants no
    power on the event; it entitles the person to an expense claim on it (Story F-2) and
    lets the event's organizers see their documents (Story S-5)."""

    JURY_ORGANIZER = "jury_organizer"
    """Site: keeps the league's pool of judges and staffs every event's jury from it —
    asks judges, approves them, and so writes the event's ``jury`` (Stories JU-1–JU-5)."""

    JUDGE = "judge"
    """Site: in the league's pool of judges (Story JU-1). Grants nothing on any event; it
    is whom the jury organizer may ask and write to. Written by the jury organizer."""

    FEEDBACK_RECEIVER = "feedback_receiver"
    """Site: reads what people send with *Feedback* and is mailed each new message
    (Stories S-9, A-15). The site's ``admin`` reads it too, but is mailed only when it holds
    this tuple itself."""

    TREASURER = "treasurer"
    """Club or event: holds the money — checks and pays the expense claims of an event
    (Story F-1). The host club pays its events' costs, so the host club's treasurer is
    the treasurer of every event it hosts. Neither a series nor the site pays."""


class ObjectType(StrEnum):
    SITE = "site"
    CLUB = "club"
    SERIES = "series"
    EVENT = "event"
    PERSON = "person"


class ObjectRef(NamedTuple):
    """An object a relation is held on: ``club:3``, or the ``site``. FGA's object
    notation, never an ORM instance's class name. Defined with the tuples it names and
    re-exported by `app/authz.py`, where callers take it from."""

    type: ObjectType
    id: int | None = None

    def __str__(self) -> str:
        return "site" if self.type is ObjectType.SITE else f"{self.type.value}:{self.id}"

    @classmethod
    def parse(cls, text: str) -> ObjectRef:
        """``"event:3"`` → ``ObjectRef(EVENT, 3)``; ``"site"`` → :data:`SITE`."""
        if text == "site":
            return SITE
        kind, _, ident = text.partition(":")
        if not ident.isdigit() or kind not in {t.value for t in ObjectType} or kind == "site":
            raise ValueError(f"not an object: {text!r} (expected type:id, e.g. event:3, or site)")
        return cls(ObjectType(kind), int(ident))


SITE = ObjectRef(ObjectType.SITE)


#: The authorization model, in OpenFGA's DSL — and this string *is* the definition:
#: :func:`_parse_model` reads it at import and :meth:`User.can` interprets it. What the
#: syntax means here:
#:
#: * ``[user]`` — the relation can be written directly as a tuple (all of ours can).
#: * ``or <relation>`` — another relation on the same object satisfies it.
#: * ``or <relation> from <edge>`` — the relation on the object at the end of ``edge``:
#:   ``site`` (every object hangs off the one site), and for an event ``series`` and
#:   ``host_club`` — its two containers, both foreign keys on the row — and ``own_club``:
#:   the host club of an event **outside a series**. A series' event is organized by the
#:   series, whoever hosts it (decided 2026-12-16).
#: * A line starting with ``or`` continues the ``define`` above it (our one addition to
#:   the DSL, so a long rule stays under the line length).
#:
#: Read: almost every relation is scoped by a club, a series or an event. ``admin`` of an
#: object is everything within it — including who else holds what on it — and a series'
#: admin is admin of its events, a club's admin of the club's own events, the site's
#: admin of all. ``manager`` is the setup work (clubs, events, schedules) without the
#: people. On a club the split reads: the ``admin`` decides who is *in* the club —
#: members, organizers, the club's tuples (among its members, Story A-8) — the ``manager``
#: decides who *sails* — squads, lineups, registrations. The league's site-wide race
#: committee keeps the setup rights it always had (``manager: … or race_officer from
#: site``); a race officer appointed for one event only runs its races. A club's
#: ``member`` is a tuple like every other (#52, decided 2026-10-28: every person has an
#: account), but it is **written only by the membership** — accepting writes it, leaving
#: or removal deletes it (`app/services/participation.py`) — never through the tuple API
#: (:data:`MEMBERSHIP`). Whether someone is invited or asked to join stays outside the
#: model, on the ``ClubMembership`` row. ``member`` implies nothing else. ``treasurer``
#: holds the money: the host club pays its events' costs, so the club's treasurer is
#: that of every event it hosts (Story F-1). ``helper`` works one event's day and holds
#: no power on it (Story VA-12). The site's ``jury_organizer`` keeps the pool of judges —
#: ``judge`` on the site, which grants nothing on an event — and whom they approve gets the
#: event's ``jury`` tuple, written by `app/services/jury.py` (Stories JU-1–JU-5). The site's
#: ``feedback_receiver`` reads the feedback and is mailed each one; the admin reads it as
#: well, but only a written tuple is mailed (Stories S-9, A-15). A
#: person's ``manager`` is the organizer of a club they are an active member of (``club``
#: — the clubs of their active ``ClubMembership`` rows, Story V-4): who puts them in a
#: squad, changes them, signs their waiver forms and links their parents.
MODEL = """
model
  schema 1.1

type user

type site
  relations
    define admin: [user]
    define editor: [user] or admin
    define race_officer: [user] or admin
    define jury_organizer: [user] or admin
    define judge: [user]
    define feedback_receiver: [user] or admin

type club
  relations
    define admin: [user] or admin from site
    define manager: [user] or admin
    define member: [user]
    define treasurer: [user] or admin

type series
  relations
    define admin: [user] or admin from site
    define manager: [user] or admin
    define race_officer: [user] or admin or race_officer from site
    define jury: [user] or admin
    define editor: [user] or admin or editor from site

type event
  relations
    define admin: [user] or admin from series or admin from own_club or admin from site
    define manager: [user] or admin or manager from series or race_officer from site
    define race_officer: [user] or admin or race_officer from series
      or race_officer from site
    define jury: [user] or admin or jury from series
    define helper: [user] or admin
    define treasurer: [user] or admin or treasurer from host_club
    define editor: [user] or admin or editor from series or editor from site

type person
  relations
    define admin: admin from site
    define manager: admin or manager from club
    define guardian: [user]
"""


class Term(NamedTuple):
    """One term of a ``define``: ``direct`` for ``[user]``, else the relation to check on
    ``self`` or on the object behind ``edge``."""

    relation: str
    edge: str | None = None


def _parse_model(text: str) -> dict[ObjectType, dict[Relation, tuple[Term, ...]]]:
    schema: dict[ObjectType, dict[Relation, tuple[Term, ...]]] = {}
    current: ObjectType | None = None
    lines: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("or ") and lines:
            lines[-1] += " " + line
        else:
            lines.append(line)
    for line in lines:
        if line.startswith("type "):
            name = line.split()[1]
            current = None if name == "user" else ObjectType(name)
            if current is not None:
                schema[current] = {}
        elif line.startswith("define ") and current is not None:
            head, expr = line[len("define ") :].split(":", 1)
            terms: list[Term] = []
            for part in expr.split(" or "):
                part = part.strip()
                if part == "[user]":
                    terms.append(Term("direct"))
                elif " from " in part:
                    relation, edge = part.split(" from ")
                    terms.append(Term(relation.strip(), edge.strip()))
                else:
                    terms.append(Term(part))
            schema[current][Relation(head.strip())] = tuple(terms)
    return schema


#: ``SCHEMA[object_type][relation]`` — the parsed model.
SCHEMA = _parse_model(MODEL)


#: Relations the model types as ``[user]`` whose tuples only their own workflow writes,
#: never the tuple API: a club's ``member`` comes and goes with the person's
#: ``ClubMembership`` (#52).
MEMBERSHIP: frozenset[tuple[ObjectType, Relation]] = frozenset({(ObjectType.CLUB, Relation.MEMBER)})

#: The association's own relations that reach the clubs' data, and so take effect only
#: once their holder accepted the confidentiality undertaking in force (Story A-18,
#: issue #84). A later site-wide relation reaching clubs' data joins by one line.
CONFIDENTIAL: frozenset[tuple[ObjectType, Relation]] = frozenset(
    {(ObjectType.SITE, Relation.ADMIN)}
)

# shortcut: the text lives in the `legal` locale (confidentiality.*) beside this version,
# like the DPA's (`app/services/dpa.py`); bump this with every change of that text.
CONFIDENTIALITY_VERSION = "2026-12-22"


def writable(object_type: ObjectType) -> list[Relation]:
    """The relations the tuple API may write on this object type: those with a ``[user]``
    term, less the membership's. A relation that is only derived (a person's ``admin``)
    is not among them, nor a club's ``member`` (written by accepting a membership)."""
    return [
        relation
        for relation, terms in SCHEMA[object_type].items()
        if any(term == "direct" for term, _ in terms) and (object_type, relation) not in MEMBERSHIP
    ]


#: Which column of a :class:`Grant` holds the object of each type — the site has none.
GRANT_COLUMN = {
    ObjectType.CLUB: "club_id",
    ObjectType.SERIES: "series_id",
    ObjectType.EVENT: "event_id",
    ObjectType.PERSON: "person_id",
}


class Role(StrEnum):
    """The **summary** roles — what the navigation and the help page call a person.

    Derived from the tuples, never stored: ``club_admin`` means "admin of some club",
    ``team_manager`` "manager or admin of some club" (the model makes an admin a manager),
    ``series_manager`` and ``event_manager`` the same for a series or an event,
    ``race_officer``, ``jury``, ``treasurer`` and ``helper`` "held on anything". The site
    relations keep their names.
    """

    ADMIN = "admin"
    EDITOR = "editor"
    RACE_OFFICER = "race_officer"
    CLUB_ADMIN = "club_admin"
    TEAM_MANAGER = "team_manager"
    SERIES_MANAGER = "series_manager"
    EVENT_MANAGER = "event_manager"
    JURY = "jury"
    TREASURER = "treasurer"
    HELPER = "helper"
    JURY_ORGANIZER = "jury_organizer"
    JUDGE = "judge"
    FEEDBACK_RECEIVER = "feedback_receiver"


class IdentityProvider(StrEnum):
    GOOGLE = "google"
    MICROSOFT = "microsoft"
    EMAIL = "email"
    """One-time code to the email address — for anyone without a Google or Microsoft account."""
    PASSWORD = "password"
    """A password the person set themselves (Story Z-9); the hash is a ``PasswordCredential``."""


class User(Base, TimestampMixin):
    __tablename__ = "app_user"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Stored lowercase; identity providers link via this.
    email: Mapped[str] = mapped_column(reading(254), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(reading(120))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Whether the address is verified. If someone self-registers, they've only claimed
    # it initially; only a redeemed one-time code (or a provider token) proves it.
    # Without this verification, the account cannot request membership.
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)

    @hybrid_property
    def signs_in(self) -> bool:
        """The account can sign in: its address proven, not deactivated. Every person has
        an account (#52) — one made by a club can't, until a code or the club's invitation
        proves the address; one that was ended can't either. The one definition, in
        Python and in SQL."""
        return self.email_verified and self.is_active

    @signs_in.inplace.expression
    @classmethod
    def _signs_in(cls):
        return and_(cls.email_verified.is_(True), cls.is_active.is_(True))

    grants: Mapped[list[Grant]] = relationship(
        back_populates="user", cascade="all, delete-orphan", lazy="selectin"
    )
    identities: Mapped[list[Identity]] = relationship(
        back_populates="user", cascade="all, delete-orphan", lazy="selectin"
    )
    # Only so the credential goes with a deleted account — its foreign key would refuse
    # the delete otherwise. Plain lazy
    # loading on purpose — the delete cascade loads it inside the flush, and nothing else
    # ever reads it through here (`app/services/passwords.py` queries it by `user_id`).
    password_credential: Mapped[PasswordCredential | None] = relationship(
        cascade="all, delete-orphan"
    )
    # Who this account is (#40): every account has exactly one person, whose active
    # memberships make it a club's ``member`` (`app/authz.py`). Loaded with the account,
    # like its tuples — every permission check may ask.
    person: Mapped[Person | None] = relationship(back_populates="user", lazy="selectin")
    # The confidentiality undertakings accepted (Story A-18): loaded with the account like
    # its tuples, because the model asks on every check through the site's admin.
    undertakings: Mapped[list[ConfidentialityUndertaking]] = relationship(
        cascade="all, delete-orphan", lazy="selectin"
    )

    @property
    def bound_to_confidentiality(self) -> bool:
        """Has this account accepted the confidentiality undertaking in force (A-18)?"""
        return any(u.version == CONFIDENTIALITY_VERSION for u in self.undertakings)

    def can(self, *relations: Relation | str, on: object = ObjectType.SITE) -> bool:
        """``authz.check(self, …)`` — the one permission check, in the form the routers
        read best. Everything else about permissions is `app/authz.py`."""
        # Imported here: `app.authz` interprets this module's model, so it imports this
        # module, and a top-level import back would be a cycle.
        from app import authz

        return authz.check(self, *relations, on=on)

    @property
    def roles(self) -> set[str]:
        """The summary roles (:class:`Role`) — derived, for the navigation and the help.
        Never a permission: that is ``can``."""
        out: set[str] = set()
        organizer = {
            ObjectType.CLUB: Role.TEAM_MANAGER,
            ObjectType.SERIES: Role.SERIES_MANAGER,
            ObjectType.EVENT: Role.EVENT_MANAGER,
        }
        for g in self.grants:
            if g.relation in (Relation.MEMBER, Relation.GUARDIAN):
                continue
            if (g.object_type, g.relation) in CONFIDENTIAL and not self.bound_to_confidentiality:
                continue  # not in effect yet (Story A-18)
            if g.object_type is ObjectType.SITE:
                out.add(g.relation)
            elif g.relation in (Relation.MANAGER, Relation.ADMIN):
                out.add(organizer[g.object_type])
                if g.relation == Relation.ADMIN and g.object_type is ObjectType.CLUB:
                    out.add(Role.CLUB_ADMIN)
            else:
                out.add(g.relation)
        return out


class Grant(Base, TimestampMixin):
    """One tuple: ``user`` is ``relation`` of the site, a club, a series, an event or a
    sailor (a guardian, Story V-13).

    ``user:relation:object`` in the FGA notation; here the object is one of four foreign
    keys (all NULL for the site, :data:`GRANT_COLUMN`), so the database cascades and joins.
    At most one is set. The uniqueness constraint cannot see two site tuples as
    equal (NULLs are distinct in SQL), so `app/services/grants.py` checks for a duplicate
    before inserting.
    """

    __tablename__ = "access_grant"
    __table_args__ = (
        UniqueConstraint("user_id", "relation", "club_id", "series_id", "event_id", "person_id"),
        # CASE, not `(club_id IS NOT NULL) + …`: Postgres has no `boolean + boolean`.
        CheckConstraint(
            "(CASE WHEN club_id IS NULL THEN 0 ELSE 1 END)"
            " + (CASE WHEN series_id IS NULL THEN 0 ELSE 1 END)"
            " + (CASE WHEN event_id IS NULL THEN 0 ELSE 1 END)"
            " + (CASE WHEN person_id IS NULL THEN 0 ELSE 1 END) <= 1",
            name="one_object",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id"), index=True)
    relation: Mapped[str] = mapped_column(String(32), index=True)
    club_id: Mapped[int | None] = mapped_column(ForeignKey("club.id"), default=None, index=True)
    series_id: Mapped[int | None] = mapped_column(ForeignKey("series.id"), default=None, index=True)
    event_id: Mapped[int | None] = mapped_column(ForeignKey("event.id"), default=None, index=True)
    person_id: Mapped[int | None] = mapped_column(
        ForeignKey("person.id", ondelete="CASCADE"), default=None, index=True
    )

    user: Mapped[User] = relationship(back_populates="grants")
    # Only to *name* a tuple in a response ("race_officer · Act 2 Kiel"). Not loaded with
    # the user: a permission check needs the ids alone, and every request loads the user.
    # Whoever names tuples loads these (`grant_names()`).
    club: Mapped[Club | None] = relationship(lazy="raise")
    series: Mapped[Series | None] = relationship(lazy="raise")
    event: Mapped[Event | None] = relationship(lazy="raise")
    person: Mapped[Person | None] = relationship(lazy="raise")

    @property
    def object_type(self) -> ObjectType:
        for object_type, column in GRANT_COLUMN.items():
            if getattr(self, column) is not None:
                return object_type
        return ObjectType.SITE

    @property
    def object_id(self) -> int | None:
        return self.club_id or self.series_id or self.event_id or self.person_id

    @property
    def ref(self) -> ObjectRef:
        """The tuple's object as an :class:`ObjectRef`."""
        return ObjectRef(self.object_type, self.object_id)

    @property
    def object(self) -> str:
        """FGA's notation: ``event:3``, or ``site``."""
        return str(self.ref)

    @property
    def object_name(self) -> str | None:
        """The object's name — needs :func:`grant_names` loaded."""
        if self.object_type is ObjectType.SITE:
            return None
        obj = getattr(self, GRANT_COLUMN[self.object_type].removesuffix("_id"))
        return getattr(obj, _NAME_FIELD[self.object_type]) if obj is not None else None


#: What a tuple's object is called by.
_NAME_FIELD = {
    ObjectType.CLUB: "name",
    ObjectType.SERIES: "name",
    ObjectType.EVENT: "title",
    ObjectType.PERSON: "full_name",
}


def grant_names() -> tuple:
    """Loader options for a query that *names* tuples (``Grant.object_name``) — a function,
    because the mappers are not configured yet while this module is imported."""
    return (
        selectinload(Grant.club),
        selectinload(Grant.series),
        selectinload(Grant.event),
        selectinload(Grant.person),
    )


class ConfidentialityUndertaking(Base):
    """An account accepted one version of the confidentiality undertaking (Story A-18).

    Append-only evidence like ``ClubDpa``: a new version is a new row."""

    __tablename__ = "confidentiality_undertaking"
    __table_args__ = (UniqueConstraint("user_id", "version"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id", ondelete="CASCADE"), index=True)
    version: Mapped[str] = mapped_column(String(32))
    accepted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Identity(Base, TimestampMixin):
    """A way an account proves itself."""

    __tablename__ = "identity"
    __table_args__ = (UniqueConstraint("provider", "subject"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id"), index=True)
    provider: Mapped[str] = mapped_column(String(32), index=True)
    # The immutable identifier with the provider ("sub" in the ID token); for EMAIL, the address.
    subject: Mapped[str] = mapped_column(String(254))

    user: Mapped[User] = relationship(back_populates="identities")


class LoginCode(Base, TimestampMixin):
    """One-time code for email login.

    The code exists **only as a hash** in the database: someone reading the database
    should not be able to sign in with it. ``attempts`` limits brute-forcing, ``consumed_at``
    makes each code single-use.
    """

    __tablename__ = "login_code"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), index=True)
    code_hash: Mapped[str] = mapped_column(String(255))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    attempts: Mapped[int] = mapped_column(default=0)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    # A registration's name and date of birth (Story Z-4), kept here until the code is
    # redeemed — only then is there an account to carry them — and deleted with the code
    # when it never is (`app/services/retention.py`).
    first_name: Mapped[str | None] = mapped_column(String(80), default=None)
    last_name: Mapped[str | None] = mapped_column(String(80), default=None)
    birth_date: Mapped[date | None] = mapped_column(Date, default=None)


class SignInAttempt(Base):
    """One code or registration asked for, counted against its address and its client
    (Stories Z-1, Z-4; `app/services/sign_in_limits.py`). ``key`` is a keyed hash of
    either — never the address itself. Kept a day, the longest window
    (`app/services/retention.py`)."""

    __tablename__ = "sign_in_attempt"
    __table_args__ = (Index("ix_sign_in_attempt_key_created_at", "key", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PasswordCredential(Base, TimestampMixin):
    """The password of one account (Story Z-9) — an Argon2id hash, never the password.

    Its own table rather than a column on ``User`` or ``Identity``: every serializer that
    lists an account or its identities reads those, and none of them can carry a hash it
    never sees. ``failed_attempts`` and ``locked_until`` slow guessing per account
    (`app/services/passwords.py`).
    """

    __tablename__ = "password_credential"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id"), unique=True)
    hash: Mapped[str] = mapped_column(String(255))
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    failed_attempts: Mapped[int] = mapped_column(default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
