"""User stories B-7 and B-8: club page and sailor page.

Both show personal data — but only what appears on every results list anyway.
Email and birth year do not belong on a public page.
"""

import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.models import Club

# Deliberately a fixed club from the seed instead of "the first": other stories add clubs
# that would sort alphabetically before it. ASVW is registered in three leagues.
CLUB = "asvw"

# The squads live in the 2. Liga's practice season — the seed names nobody who sailed.
pytestmark = pytest.mark.usefixtures("season_2")


def squad_team(club: dict) -> dict:
    """The club's entry with a squad: the practice season's — the real 2026 series have
    none, no source says who sailed (docs/PLAN_SEEDING.md)."""
    return next(t for t in club["teams"] if t["series"]["slug"].startswith("practice-"))


async def first_club() -> int:
    """The club ID — routes address via the primary key."""
    async with SessionLocal() as session:
        return (await session.execute(select(Club.id).where(Club.slug == CLUB))).scalar_one()


class TestClubPage:
    """B-7: As a visitor, I want to see a club's page."""

    async def test_page_shows_teams_of_the_year(self, client):
        club = (await client.get(f"/api/clubs/{await first_club()}")).json()

        assert club["teams"], "Club should have at least one team"
        for team in club["teams"]:
            assert team["series"]["year"] == 2026
            # Series name includes the year.
            assert "2026" in team["series"]["name"]

    async def test_club_in_multiple_series_shows_all(self, client):
        """ASVW is also registered in Juniors and SCL."""
        club = (await client.get(f"/api/clubs/{await first_club()}")).json()
        series = {m["series"]["slug"] for m in club["teams"]}
        assert len(series) >= 2, f"Only one series found: {series}"

    async def test_page_shows_squad(self, client):
        """Names are on every results list anyway — email addresses are not."""
        club = (await client.get(f"/api/clubs/{await first_club()}")).json()
        first = squad_team(club)

        assert len(first["members"]) == 10, "Ten members per season (Story V-1)"
        # Helm first — the order a crew is announced.
        assert first["members"][0]["role"] == "helm"
        assert set(first["members"][0]) == {
            "id",
            "first_name",
            "last_name",
            "role",
            "profile_public",
        }

    async def test_different_year_can_be_retrieved(self, client):
        response = await client.get(f"/api/clubs/{await first_club()}", params={"year": 1999})
        assert response.status_code == 200
        # 1999 the series didn't exist — the page is still retrievable.
        assert response.json()["teams"] == []


class TestClubPageTabs:
    """B-11: the Competition tab answers "how did they do" — computed, never stored."""

    async def test_a_series_team_carries_the_clubs_place_in_the_series(self, client, season_2):
        """B-11: once an act is scored, the club's place in its series table, out of how many."""
        club = (await client.get(f"/api/clubs/{await first_club()}")).json()
        team = squad_team(club)

        assert team["id"] == season_2.registrations[club["id"]]
        assert team["of"] >= len(season_2.registrations)
        assert 1 <= team["rank"] <= team["of"]

    async def test_a_scored_event_carries_the_clubs_place_and_a_planned_one_none(
        self, client, season_2
    ):
        """B-11: the final and the live act name the club's place; the planned act none."""
        club = (await client.get(f"/api/clubs/{await first_club()}")).json()
        events = {entry["event"]["id"]: entry for entry in squad_team(club)["events"]}

        for scored in (season_2.final, season_2.live):
            placings = events[scored]["placings"]
            assert len(placings) == 1, placings
            assert 1 <= placings[0]["rank"] <= placings[0]["of"]
            assert placings[0]["team_name"]
        assert events[season_2.planned]["placings"] == []

    async def test_a_standalone_event_the_club_enters_is_listed(self, client):
        """B-11: beside the series, the events of no series the club hosts *or enters* —
        an accepted entry only; a request still waiting is not public."""
        from app.models import Event, Team
        from app.models.org import TeamStatus

        club_id = await first_club()
        async with SessionLocal() as session:
            host = (
                await session.execute(select(Club.id).where(Club.id != club_id).limit(1))
            ).scalar_one()
            entered = Event(
                slug="b11-entered-regatta",
                title="B-11 Entered Regatta",
                host_club_id=host,
                published=True,
            )
            waiting = Event(
                slug="b11-waiting-regatta",
                title="B-11 Waiting Regatta",
                host_club_id=host,
                published=True,
            )
            session.add_all([entered, waiting])
            await session.flush()
            session.add_all(
                [
                    Team(name="ASVW", club_id=club_id, event_id=entered.id),
                    Team(
                        name="ASVW",
                        club_id=club_id,
                        event_id=waiting.id,
                        status=TeamStatus.REQUESTED,
                    ),
                ]
            )
            await session.commit()
            entered_id, waiting_id = entered.id, waiting.id

        club = (await client.get(f"/api/clubs/{club_id}")).json()
        listed = {entry["event"]["id"] for entry in club["events"]}
        assert entered_id in listed
        assert waiting_id not in listed


class TestSailorPage:
    """B-8: As a visitor, I want to see who someone is registered with and where they sail."""

    async def _first_person(self, client) -> dict:
        club = (await client.get(f"/api/clubs/{await first_club()}")).json()
        return squad_team(club)["members"][0]

    async def test_page_names_club_and_series(self, client):
        member = await self._first_person(client)
        person = (await client.get(f"/api/people/{member['id']}")).json()

        assert person["first_name"] == member["first_name"]
        assert person["teams"], "Person should be registered for at least one series"
        entry = person["teams"][0]
        assert entry["club"]["name"]
        assert "2026" in entry["series"]["name"]
        # No contact data on a public page.
        assert "email" not in person
        assert "birth_date" not in person

    async def test_page_shows_matchdays_they_are_lined_up_for(self, client):
        member = await self._first_person(client)
        person = (await client.get(f"/api/people/{member['id']}")).json()

        # The helm sails all three matchdays.
        assert len(person["events"]) == 3
        for entry in person["events"]:
            assert entry["event"]["title"]
            assert entry["role"] == "helm"

    async def test_in_the_squad_but_lined_up_nowhere(self, client):
        """Ten on the squad, four in the lineup — that's a difference. There is no reserve
        role (V-1): who sails nowhere is simply crew in no lineup, and registered all the same."""
        club = (await client.get(f"/api/clubs/{await first_club()}")).json()
        members = squad_team(club)["members"]
        assert {m["role"] for m in members} <= {"helm", "crew"}
        people = [(await client.get(f"/api/people/{m['id']}")).json() for m in members]
        idle = [p for p in people if not p["events"]]
        assert idle, "Seed should contain squad members lined up nowhere"
        assert idle[0]["teams"], "Registered nonetheless"
