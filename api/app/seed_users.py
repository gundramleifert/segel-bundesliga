"""Create the test accounts — a small cast: one club, one series, one event.

    uv run python -m app.seed_users

All 18 clubs, their sailors, the series and their events stay as data (`app.seed`): the
league, its pairing lists and its standings need them. The people who sign in are
concentrated on **one of each**:

* the **club** ASVW: its board (the club's ``admin`` — who is in the club), its team
  manager (``manager`` — who sails), its treasurer, and every sailor of its squads — all
  of them ``member`` of it. A sailor needs an account to sign their waiver (Story S-1),
  and the specs pick their adults and juniors from this squad;
* the **series** 2. Segel-Bundesliga 2026 (the test club's division): its manager; and
  the juniors' manager, for 2026 and the 2027 draft;
* the **event** act 3 of that series, still planned: its organizer, race officer, jury
  and helper. The club **hosts** it (`app.seed`), so the club's admin, manager and
  treasurer are the event's too, and its claims are the club's to pay (Story F-2).

Beyond these: the league office (``admin``, ``editor``, ``race_officer`` on the site) and
a guest with no relation.
Tuples are written through `app/services/grants.py`, like every other tuple, so the run
is repeatable: an existing account is updated and a tuple it holds is not written twice.
"""

from __future__ import annotations

import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import authz
from app.auth import create_access_token
from app.authz import ObjectRef
from app.db import SessionLocal
from app.models import Club, ClubDpa, Event, Person, Series, Team, TeamMembership
from app.models.auth import (
    CONFIDENTIAL,
    CONFIDENTIALITY_VERSION,
    ConfidentialityUndertaking,
    ObjectType,
    Relation,
    User,
)
from app.models.base import utcnow
from app.problems import Problem
from app.services import dpa, grants, people
from app.services.participation import activate

#: The one club, series and event the cast is about.
TEST_CLUB = "asvw"
TEST_SERIES = "dsbl-2-2026"
#: …and next year's, a draft to practise preparing a season on.
TEST_SERIES_ALL = [TEST_SERIES, "dsbl-1-2027", "dsbl-2-2027"]
#: The club's own act next year, Warnemünde, to prepare for real (no SAP) — the demo's
#: invented act 3 it was beside is gone (2026-11-06).
TEST_EVENTS = ["dsbl-1-2027-warnemuende"]

#: The league office and a guest: (email, name, site relations). Everyone with a role
#: is named for it (Alina Admin, Tom Teammanager, …); everyone else — the sailors — is a
#: pseudonym, `{Alice,Bob}<n> <club code>` (`app.seed.pseudonym`).
SITE_ACCOUNTS: list[tuple[str, str, list[Relation]]] = [
    ("admin@sbl.example.com", "Alina Admin", [Relation.ADMIN]),
    ("redaktion@sbl.example.com", "Rita Redaktion", [Relation.EDITOR]),
    ("wl@sbl.example.com", "Lars Ligawettfahrtleiter", [Relation.RACE_OFFICER]),
    ("gast@sbl.example.com", "Gerd Gast", []),
]
#: The test series' manager (Story Z-2), and its editor — who writes about its matchdays
#: and keeps their pictures, and organizes nothing (Stories R-1, R-2).
SERIES_ACCOUNTS: list[tuple[str, str, Relation]] = [
    ("serie@sbl.example.com", "Sabine Serie", Relation.MANAGER),
    ("presse@sbl.example.com", "Paula Presse", Relation.EDITOR),
]
#: Who runs the juniors, this year and the next one being prepared: (email, name,
#: relation, the series' slugs).
JUNIOR_ACCOUNTS: list[tuple[str, str, Relation, list[str]]] = [
    (
        "junioren@sbl.example.com",
        "Jana Junioren",
        Relation.MANAGER,
        ["junioren-2026", "junioren-2027"],
    ),
]
#: One tuple each on the test event (Story Z-2).
EVENT_ACCOUNTS: list[tuple[str, str, Relation]] = [
    ("regatta@sbl.example.com", "Willy Wettfahrtleiter", Relation.RACE_OFFICER),
    ("orga@sbl.example.com", "Martin Manager", Relation.MANAGER),
    ("jury@sbl.example.com", "Jan Jury", Relation.JURY),
    ("helfer@sbl.example.com", "Holger Helfer", Relation.HELPER),
]
#: The test club's officials: (address before the @, what they are, their name — else
#: what they are and the club's code — relation).
CLUB_OFFICIALS: list[tuple[str, str, str | None, Relation]] = [
    ("board", "Club admin", "Vera Vorstand", Relation.ADMIN),
    ("teams", "Team manager", "Tom Teammanager", Relation.MANAGER),
    ("treasurer", "Treasurer", "Sven Schatzmeister", Relation.TREASURER),
]


async def _account(session: AsyncSession, email: str, name: str) -> User:
    """The account under this address — created verified (test accounts redeem no code),
    or brought back to active."""
    user = (await session.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if user is None:
        user = User(email=email, display_name=name, email_verified=True)
        # Empty, not unloaded: writing a tuple reads the collection, and a lazy load fails
        # in the async session.
        user.grants = []
        user.undertakings = []
        session.add(user)
        await session.flush()
    else:
        user.display_name = name
        user.is_active = True
        user.email_verified = True
    # Every account has its person (#52): a sailor's was made with them by the seed,
    # everyone else's is created here.
    await people.person_for(session, user)
    return user


async def _tuple(session: AsyncSession, user: User, relation: Relation, obj: ObjectRef) -> None:
    if not authz.read(user, relation, obj):
        await grants.grant(session, user, relation, obj.type, obj.id, actor=None)


async def seed_users() -> None:
    async with SessionLocal() as session:
        club = (
            await session.execute(select(Club).where(Club.slug == TEST_CLUB))
        ).scalar_one_or_none()
        if club is None:
            raise SystemExit("No clubs yet. Run 'uv run python -m app.seed' first.")

        for email, name, relations in SITE_ACCOUNTS:
            user = await _account(session, email, name)
            for relation in relations:
                await _tuple(session, user, relation, authz.SITE)
                # The site's admin has accepted the confidentiality undertaking (Story
                # A-18), so the cast works with the clubs' data from the start.
                if (ObjectType.SITE, relation) in CONFIDENTIAL and not (
                    user.bound_to_confidentiality
                ):
                    user.undertakings.append(
                        ConfidentialityUndertaking(
                            version=CONFIDENTIALITY_VERSION, accepted_at=utcnow()
                        )
                    )

        # The test series and next year's, being prepared (`app.seed`).
        for each in (
            await session.execute(select(Series).where(Series.slug.in_(TEST_SERIES_ALL)))
        ).scalars():
            for email, name, relation in SERIES_ACCOUNTS:
                if relation == Relation.EDITOR and each.slug != TEST_SERIES:
                    continue  # the press writes about this year's matchdays only
                user = await _account(session, email, name)
                await _tuple(session, user, relation, ObjectRef(ObjectType.SERIES, each.id))

        for email, name, relation, slugs in JUNIOR_ACCOUNTS:
            user = await _account(session, email, name)
            for juniors in (
                await session.execute(select(Series).where(Series.slug.in_(slugs)))
            ).scalars():
                await _tuple(session, user, relation, ObjectRef(ObjectType.SERIES, juniors.id))

        for event in (
            await session.execute(select(Event).where(Event.slug.in_(TEST_EVENTS)))
        ).scalars():
            for email, name, relation in EVENT_ACCOUNTS:
                user = await _account(session, email, name)
                await _tuple(session, user, relation, ObjectRef(ObjectType.EVENT, event.id))

        here = ObjectRef(ObjectType.CLUB, club.id)
        for local, what, name, relation in CLUB_OFFICIALS:
            user = await _account(
                session, f"{local}@{club.slug}.example.com", name or f"{what} {club.short_name}"
            )
            await _tuple(session, user, relation, here)
            # Officials belong to their club, like everyone in it.
            await activate(session, user.person, club.id)
            # Its board accepted the data processing agreement (Story V-17), so the cast can
            # work with the club's people.
            if relation == Relation.ADMIN and await dpa.current(session, club.id) is None:
                session.add(
                    ClubDpa(
                        club_id=club.id,
                        version=dpa.DPA_VERSION,
                        accepted_by_user_id=user.id,
                        accepted_by_name=user.display_name,
                        accepted_at=utcnow(),
                    )
                )
        # Every sailor of the club's squads and entries, as a member of it.
        rows = (
            await session.execute(
                select(Person)
                .join(TeamMembership, TeamMembership.person_id == Person.id)
                .join(Team, TeamMembership.team_id == Team.id)
                .where(Team.club_id == club.id, Person.email.is_not(None))
                .distinct()
                .order_by(Person.id)
            )
        ).scalars()
        members = 0
        for person in rows:
            assert person.email is not None
            await _account(session, person.email, person.full_name)
            await activate(session, person, club.id)
            members += 1

        await session.commit()
        admin = (
            await session.execute(select(User).where(User.email == SITE_ACCOUNTS[0][0]))
        ).scalar_one()
        _report(club, members, admin)


def _report(club: Club, people: int, admin: User) -> None:
    print("League office and guest:")
    for email, name, relations in SITE_ACCOUNTS:
        print(f"  {email:30s} {', '.join(relations) or 'no relation':22s} {name}")
    print(f"On the series {TEST_SERIES}:")
    for email, name, relation in SERIES_ACCOUNTS:
        print(f"  {email:30s} {relation:22s} {name}")
    for email, name, relation, slugs in JUNIOR_ACCOUNTS:
        print(f"  {email:30s} {relation:22s} {name} — {', '.join(slugs)}")
    print(f"On the events {', '.join(TEST_EVENTS)}:")
    for email, name, relation in EVENT_ACCOUNTS:
        print(f"  {email:30s} {relation:22s} {name}")
    print(f"{club.name}:")
    for local, what, name, relation in CLUB_OFFICIALS:
        print(f"  {local + '@' + club.slug + '.example.com':30s} {relation:22s} {name or what}")
    print(f"…and {people} sailors of the club, each a member.")
    # A convenience line, and nothing the seed depends on — so a missing signing secret
    # must not take the whole seeding down with it. It used to: `create_access_token`
    # raises 503 without `SBL_JWT_SECRET`, which made `seed_test_setup` exit 1 *after*
    # writing every row correctly, and `scripts/dev-stack.sh` then refused to start
    # servers against a database that was in fact complete.
    try:
        token, _ = create_access_token(admin)
    except Problem:
        print("\nNo SBL_JWT_SECRET is configured, so no example token is printed here.")
        print("Set one to sign in — the seeded data itself is complete either way.")
    else:
        print("\nAccess via curl (administration):")
        print(f'  curl -s http://127.0.0.1:8000/api/auth/me -H "Authorization: Bearer {token}"')
    print("\nIn the interface: the role switcher at the bottom right (dev only).")


if __name__ == "__main__":
    asyncio.run(seed_users())
