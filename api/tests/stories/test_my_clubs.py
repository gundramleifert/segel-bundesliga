"""User Stories B-10 and V-12: the clubs this account has something to do with.

Two relationships that are deliberately not the same thing, and that this endpoint keeps
apart because the two screens reading it need different ones:

* **member** — the `member` tuple on the club (Story Z-5). That is what "my clubs" means
  on `/clubs` (B-10).
* **organizer** — `manager` or `admin` of that club. That is what `/club` needs (V-12), and it
  is often held by someone who never sails and is no member at all.

Neither implies the other, so an account appears here when either is true and each entry
says which. The club's series registrations come with it: the squad screen navigates by
them, and fetching them separately would mean a request per club.
"""

from datetime import date, timedelta

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Club, Series, Team
from app.models.auth import Role
from tests.accounts import join
from tests.stories.test_login_and_roles import login_as, make_user
from tests.stories.test_registration import auth_headers

MINE = "/api/clubs/mine"


async def _club(slug: str) -> Club:
    async with SessionLocal() as session:
        return (await session.execute(select(Club).where(Club.slug == slug))).scalar_one()


async def _as(client, caplog, email: str, *roles: str, club_id: int | None = None):
    await make_user(email, *roles, club_id=club_id)
    return auth_headers(await login_as(client, email, caplog))


async def _make_member(email: str, club_id: int) -> None:
    """The existing account's person becomes an active member of the club (Story Z-5)."""
    await join(email, club_id)


class TestMyClubs:
    """B-10/V-12: what this account may act for, in one request."""

    async def test_a_guest_is_not_answered_at_all(self, client):
        """No token, no list — this is about a specific person, so there is no public form."""
        response = await client.get(MINE)
        assert response.status_code == 401, response.text

    async def test_an_organizer_sees_the_club_they_manage_without_being_a_member(
        self, client, caplog
    ):
        """The case that makes `/club` reachable at all (Story V-12).

        A club's organizer is frequently not in the sailing squad, so requiring membership
        here would leave exactly the person who has the permission without a way in.

        The club's series registrations come with it — what V-12 navigates by: a squad
        belongs to one series registration, so the screen needs the team ids without a
        request per club. Each series is named once, and an event entry is not a series
        registration: `Team` carries both, only the one with no `event_id` has a squad
        (Story V-1), and offering the other would produce a panel every save refuses.
        """
        club = await _club("asvw")
        headers = await _as(
            client, caplog, "mine-organizer@example.com", Role.TEAM_MANAGER, club_id=club.id
        )

        response = await client.get(MINE, headers=headers)
        assert response.status_code == 200, response.text
        entries = response.json()
        assert [entry["club"]["slug"] for entry in entries] == ["asvw"]
        entry = entries[0]
        assert entry["may_manage"] is True
        assert entry["is_member"] is False
        assert entry["teams"], "the seeded club is registered for at least one series"

        async with SessionLocal() as session:
            registrations = (
                await session.execute(
                    select(Team.id, Series.slug)
                    .join(Series, Team.series_id == Series.id)
                    .where(Team.club_id == club.id, Team.event_id.is_(None))
                )
            ).all()
            event_team_ids = {
                team_id
                for (team_id,) in (
                    await session.execute(
                        select(Team.id).where(Team.club_id == club.id, Team.event_id.is_not(None))
                    )
                ).all()
            }
        ids = [team["team_id"] for team in entry["teams"]]
        assert len(ids) == len(set(ids))
        assert set(ids) == {team_id for team_id, _ in registrations}
        assert {team["series"]["slug"] for team in entry["teams"]} == {
            slug for _, slug in registrations
        }
        assert event_team_ids, "the seed enters this club into events"
        assert not set(ids) & event_team_ids

        team = entry["teams"][0]
        assert team["series"]["name"]
        # The size is on the row so the screen can show "7 of 10" without opening each
        # squad in turn.
        assert isinstance(team["squad_size"], int)

    async def test_an_admin_gets_the_clubs_they_belong_to_not_all_eighteen(self, client, caplog):
        """`admin` may manage every club, but this endpoint answers "mine", not "all" —
        and "you belong to nothing yet" is a normal answer, not a 404 (Story V-12).

        Handing an administrator all eighteen would make `/club` a second, worse copy of
        the admin screen, and would bury the one club they actually sail for.
        """
        headers = await _as(client, caplog, "mine-admin@example.com", Role.ADMIN)
        response = await client.get(MINE, headers=headers)
        assert response.status_code == 200, response.text
        assert response.json() == []


class TestMatchdays:
    """Story V-12: the club's matchdays come with the clubs, so the lineup screen (Story
    V-2) reaches an event entry without an admin-only list — the same defect the squad had."""

    async def test_the_clubs_matchdays_come_with_their_entries(self, client, caplog):
        club = await _club("kyc-sh")
        headers = await _as(
            client, caplog, "mine-matchdays@example.com", Role.TEAM_MANAGER, club_id=club.id
        )
        response = await client.get(MINE, headers=headers)
        assert response.status_code == 200, response.text
        mine = next(e for e in response.json() if e["club"]["slug"] == "kyc-sh")

        registration = next(t for t in mine["teams"] if t["series"]["slug"] == "dsbl-1-2026")
        acts = [e for e in mine["events"] if e["series"] and e["series"]["slug"] == "dsbl-1-2026"]
        # The three seeded acts are there — "at least", not "exactly": other stories add
        # events to this series, and the club is adopted into each (see docs/gotchas).
        assert {"dsbl-1-2026-act-1", "dsbl-1-2026-act-2", "dsbl-1-2026-act-3"} <= {
            a["slug"] for a in acts
        }
        for act in acts:
            # The row names the *entry* to the matchday (what the lineup is set on) and the
            # *registration* the crew is drawn from — two different teams of the same club.
            assert act["team_id"] != registration["team_id"]
            assert act["squad_team_id"] == registration["team_id"]
            assert act["status"] in {"planned", "live", "final", "cancelled"}
            assert act["crew_size"] == 4
            assert act["title"]
        # Whether each is published is reported, not asserted: another story unpublishes a
        # seeded act on the shared database, and the row is right to say so.
        assert all(isinstance(a["published"], bool) for a in acts)
        # The order (upcoming first, then the most recent) is TestOrder's.

    async def test_a_stand_alone_event_carries_its_own_squad(self, client, caplog):
        """An event in no series has no series registration, so its squad hangs off the
        entry itself (`squad_team`) — and the row says so, or the club could enter its own
        cup here and never register anyone for it."""
        admin = await _as(client, caplog, "mine-admin@example.com", Role.ADMIN)
        club = await _club("wyc")
        created = await client.post(
            "/api/admin/events",
            headers=admin,
            json={"title": "WYC Herbstcup", "starts_on": "2026-10-03"},
        )
        assert created.status_code == 201, created.text
        event_id = created.json()["id"]
        entered = await client.put(
            f"/api/admin/events/{event_id}/clubs",
            headers=admin,
            json={"clubs": [club.id]},
        )
        assert entered.status_code == 200, entered.text

        manager = await _as(
            client, caplog, "mine-wyc@example.com", Role.TEAM_MANAGER, club_id=club.id
        )
        entries = (await client.get(MINE, headers=manager)).json()
        mine = next(e for e in entries if e["club"]["slug"] == "wyc")
        cup = next(e for e in mine["events"] if e["event_id"] == event_id)
        assert cup["series"] is None
        assert cup["squad_team_id"] == cup["team_id"]
        # A draft is listed for its own participants — they are the ones who have to line
        # up before it is published — and marked as such.
        assert cup["published"] is False

        # The squad really is reachable there for the club's organizer.
        squad = await client.get(f"/api/admin/teams/{cup['team_id']}/members", headers=manager)
        assert squad.status_code == 200, squad.text
        assert squad.json()["team_id"] == cup["team_id"]


class TestMemberReadsTheSquad:
    async def test_a_plain_member_can_read_their_clubs_squad_but_not_change_it(
        self, client, caplog
    ):
        """Story V-12 promises a member the read-only squad on `/club`. The panel reads
        `/api/admin/teams/{id}/members`, so a member has to be allowed to — the squad is
        public on the club page anyway. Writing stays with the leadership (Story V-1)."""
        club = await _club("fsc")
        email = "mine-reader@example.com"
        headers = await _as(client, caplog, email)
        await _make_member(email, club.id)

        entries = (await client.get(MINE, headers=headers)).json()
        mine = next(e for e in entries if e["club"]["slug"] == "fsc")
        team_id = mine["teams"][0]["team_id"]
        seen = await client.get(f"/api/admin/teams/{team_id}/members", headers=headers)
        assert seen.status_code == 200, seen.text
        assert seen.json()["team_id"] == team_id

        changed = await client.put(
            f"/api/admin/teams/{team_id}/members", headers=headers, json={"members": []}
        )
        assert changed.status_code == 403


class TestOrder:
    """Story V-12 (2026-12-31): both tables come ordered from the server — what is still to
    come first, the soonest on top; then what is over, the most recent on top."""

    async def test_upcoming_first_then_the_most_recent(self, client, caplog):
        admin = await _as(client, caplog, "mine-order-admin@example.com", Role.ADMIN)
        club = await _club("wyc")
        today = date.today()
        # (name, starts in days, lasts days) — created out of order on purpose.
        plan = [
            ("Long ago", -40, 1),
            ("Far ahead", 30, 1),
            ("Running", -1, 3),
            ("Last week", -7, 1),
            ("Next week", 7, 2),
        ]
        ids = {}
        for name, starts, days in plan:
            created = await client.post(
                "/api/admin/events",
                headers=admin,
                json={
                    "title": f"Order {name}",
                    "starts_on": (today + timedelta(days=starts)).isoformat(),
                    "ends_on": (today + timedelta(days=starts + days - 1)).isoformat(),
                },
            )
            assert created.status_code == 201, created.text
            ids[name] = created.json()["id"]
            entered = await client.put(
                f"/api/admin/events/{ids[name]}/clubs", headers=admin, json={"clubs": [club.id]}
            )
            assert entered.status_code == 200, entered.text

        manager = await _as(
            client, caplog, "mine-order@example.com", Role.TEAM_MANAGER, club_id=club.id
        )
        mine = next(
            e
            for e in (await client.get(MINE, headers=manager)).json()
            if e["club"]["id"] == club.id
        )
        expected = ["Running", "Next week", "Far ahead", "Last week", "Long ago"]
        mine_ids = set(ids.values())

        events = [e["event_id"] for e in mine["events"] if e["event_id"] in mine_ids]
        assert events == [ids[name] for name in expected]

        # Squads: one list, every series registration and every stand-alone event's squad,
        # in the same order — each stand-alone squad carries its event and its size.
        squads = [s for s in mine["squads"] if s["event_id"] in mine_ids]
        assert [s["event_id"] for s in squads] == [ids[name] for name in expected]
        assert all(s["series"] is None and s["squad_size"] == 0 for s in squads)
        registrations = {t["team_id"] for t in mine["teams"]}
        assert registrations <= {s["team_id"] for s in mine["squads"]}

    async def test_a_series_with_no_event_yet_is_dated_by_nothing_but_its_year(
        self, client, caplog
    ):
        """V-12 (2026-12-31): a registration whose series has no event of the club yet has
        no dates — not an invented 1 January to 31 December — and counts as still to come
        only when its year lies ahead; this year's or an earlier one is among what is over,
        after every dated row still to come."""
        admin = await _as(client, caplog, "mine-year-admin@example.com", Role.ADMIN)
        club = await _club("wyc")
        this_year = date.today().year
        made = {}
        for name, year in (("Now", this_year), ("Ahead", this_year + 1)):
            series = await client.post(
                "/api/admin/series",
                headers=admin,
                json={"name": f"Undated {name} {year}", "year": year},
            )
            assert series.status_code == 201, series.text
            made[name] = series.json()["id"]
            entered = await client.put(
                f"/api/admin/series/{made[name]}/clubs", headers=admin, json={"clubs": [club.id]}
            )
            assert entered.status_code == 200, entered.text
        soon = await client.post(
            "/api/admin/events",
            headers=admin,
            json={
                "title": "Undated soon",
                "starts_on": (date.today() + timedelta(days=3)).isoformat(),
            },
        )
        await client.put(
            f"/api/admin/events/{soon.json()['id']}/clubs", headers=admin, json={"clubs": [club.id]}
        )

        manager = await _as(
            client, caplog, "mine-year@example.com", Role.TEAM_MANAGER, club_id=club.id
        )
        mine = next(
            e
            for e in (await client.get(MINE, headers=manager)).json()
            if e["club"]["id"] == club.id
        )
        order = [
            s.get("series", {}) and s["series"]["id"] if s["series"] else s["event_id"]
            for s in mine["squads"]
        ]
        now, ahead = (
            next(s for s in mine["squads"] if s["series"] and s["series"]["id"] == made[k])
            for k in ("Now", "Ahead")
        )
        assert now["starts_on"] is None and now["ends_on"] is None
        assert order.index(soon.json()["id"]) < order.index(made["Now"])
        assert order.index(made["Ahead"]) < order.index(made["Now"])
        assert ahead["starts_on"] is None
