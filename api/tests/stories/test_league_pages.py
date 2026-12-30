"""User stories of the league pages — the public site's top level (docs/site-structure.md).

Each test describes what someone wants to achieve — not what function is called.
"""

import asyncio

import pytest
from sqlalchemy import update

from app.db import SessionLocal
from app.models import League
from tests.stories.test_create_event import admin


class TestLeagueSeason:
    """As a fan, I want a league's page to show its current year — Story B-14."""

    async def test_the_leagues_are_listed_in_the_order_of_the_top_row(self, client):
        """B-14: the top row names whatever leagues exist, in their set order."""
        response = await client.get("/api/leagues")
        assert response.status_code == 200
        assert [league["slug"] for league in response.json()][:4] == [
            "1-liga",
            "2-liga",
            "junioren-liga",
            "dsl-pokal",
        ]

    async def test_the_first_and_second_division_are_two_leagues(self, client):
        """B-14: the 1. and 2. Liga are each a league of their own, one series a year.

        Its events are the year's, in date order, each with its matchday — an act is the
        events that share one.
        """
        season = (await client.get("/api/leagues/1-liga")).json()

        assert season["league"]["short_name"] == "1. Liga"
        assert season["year"] == 2026
        assert [s["slug"] for s in season["series"]] == ["dsbl-1-2026"]
        assert 2026 in season["years"]

        events = season["events"]
        assert events, "the seed sails acts in the 1. Liga"
        assert all(e["matchday"] is not None for e in events)
        dates = [e["starts_on"] for e in events]
        assert dates == sorted(dates)
        assert {e["series"]["league_id"] for e in events} == {season["league"]["id"]}

        second = (await client.get("/api/leagues/2-liga")).json()
        assert [s["slug"] for s in second["series"]] == ["dsbl-2-2026"]
        assert second["series"][0]["level"] == 2
        assert (await client.get("/api/leagues/dsbl")).status_code == 404

    async def test_the_season_names_its_clubs(self, client, ids):
        """B-14: each series carries its registered clubs, the season all of them once."""
        season = (await client.get("/api/leagues/1-liga")).json()
        table = (await client.get(f"/api/series/{ids.series('dsbl-1-2026')}/table")).json()

        series_clubs = {club["id"] for club in season["series"][0]["clubs"]}
        assert series_clubs == {row["team"]["club"]["id"] for row in table["rows"]}
        assert {club["id"] for club in season["clubs"]} == series_clubs
        names = [club["name"] for club in season["clubs"]]
        assert names == sorted(names)

    async def test_before_the_first_race_only_the_season_is_shown(self, client, pre_season, season):
        """B-14: each series says whether racing has started — the page shows the season,
        not a table, until it has (2026-12-29)."""
        before = (await client.get(f"/api/leagues/{pre_season.league}")).json()
        assert [s["slug"] for s in before["series"]] == [pre_season.label]
        assert before["series"][0]["racing_started"] is False
        # The season itself is all there: its acts with their hosts, its entered clubs.
        assert [e["id"] for e in before["events"]] == pre_season.acts
        assert all(e["host_club"] for e in before["events"])
        assert {c["id"] for c in before["series"][0]["clubs"]} == set(pre_season.clubs)
        # The teams entered so far: one per club, and a club's second team in an act too
        # — the page names it under its club.
        teams = before["series"][0]["teams"]
        first = pre_season.clubs[0]
        assert sorted(t["number"] for t in teams if t["club_id"] == first) == [1, 2]
        assert {t["club_id"] for t in teams} == set(pre_season.clubs)
        assert len(teams) == len(pre_season.clubs) + 1

        # A season with one act sailed has started — however many are still planned.
        practice = (await client.get("/api/leagues/practice")).json()
        started = {s["slug"]: s["racing_started"] for s in practice["series"]}
        assert started[season.label] is True
        assert (await client.get("/api/leagues/2-liga")).json()["series"][0]["racing_started"]

    async def test_an_unknown_league_is_not_found(self, client):
        response = await client.get("/api/leagues/no-such-league")
        assert response.status_code == 404
        assert response.json()["type"].endswith("/league-not-found")

    async def test_a_league_without_series_is_an_empty_year_not_an_error(self, client):
        """B-14: a league's page exists before anyone has set up its series."""
        async with SessionLocal() as session:
            league = League(slug="empty-league", short_name="Empty", name="Empty")
            session.add(league)
            await session.commit()
            try:
                season = (await client.get("/api/leagues/empty-league")).json()
            finally:
                await session.delete(league)
                await session.commit()
        assert season["series"] == []
        assert season["events"] == []

    async def test_a_draft_series_stays_off_the_league_page(self, client, caplog):
        """B-14, VA-8: next year's series is planned in the league long before it shows."""
        headers = await admin(client, caplog, "league-draft@sbl.example.com")
        first = next(
            league
            for league in (await client.get("/api/leagues")).json()
            if league["slug"] == "1-liga"
        )
        created = await client.post(
            "/api/admin/series",
            json={"name": "1. Segel-Bundesliga 2025 Draft", "year": 2025, "league_id": first["id"]},
            headers=headers,
        )
        assert created.status_code == 201, created.text

        season = (await client.get("/api/leagues/1-liga")).json()
        assert 2025 not in season["years"]
        assert (await client.get("/api/leagues/1-liga?year=2025")).json()["series"] == []

    async def test_a_series_cannot_name_a_league_that_does_not_exist(self, client, caplog):
        headers = await admin(client, caplog, "league-missing@sbl.example.com")
        response = await client.post(
            "/api/admin/series",
            json={"name": "Nowhere League 2026", "year": 2026, "league_id": 999999},
            headers=headers,
        )
        assert response.status_code == 422
        assert response.json()["type"].endswith("/league-not-found")


class TestEventTerm:
    """As a fan, I want each league to call its events by its own word — Story B-22."""

    async def test_each_league_says_its_word(self, client):
        """B-22: Spieltag for the 1. and 2. Liga, Act for the Junioren, the name for the Pokal."""
        # The seeded four: other tests' leagues join them, in whatever order tests run.
        seeded = {"1-liga", "2-liga", "junioren-liga", "dsl-pokal"}
        leagues = {
            league["slug"]: league["event_term"]
            for league in (await client.get("/api/leagues")).json()
            if league["slug"] in seeded
        }
        assert leagues == {
            "1-liga": "matchday",
            "2-liga": "matchday",
            "junioren-liga": "act",
            "dsl-pokal": "name",
        }

    async def test_every_series_and_its_events_carry_the_word(self, client):
        """B-22: the series says its league's word, on the league's page and on each event."""
        for slug, term in [("1-liga", "matchday"), ("junioren-liga", "act"), ("dsl-pokal", "name")]:
            season = (await client.get(f"/api/leagues/{slug}")).json()
            assert season["league"]["event_term"] == term
            assert {s["event_term"] for s in season["series"]} == {term}
            assert {e["series"]["event_term"] for e in season["events"]} == {term}
            event = (await client.get(f"/api/events/{season['events'][0]['id']}")).json()
            assert event["event"]["series"]["event_term"] == term

    async def test_a_series_without_a_league_names_its_events(self):
        """B-22: no league, no word — the event's own name stands."""
        from types import SimpleNamespace

        from app.schemas.public import SeriesOut

        series = SimpleNamespace(
            id=1, slug="club-cup", name="Club Cup", short_name="Cup", league=None
        )
        assert SeriesOut.model_validate(series, from_attributes=True).event_term == "name"


@pytest.fixture
def computations(monkeypatch):
    """The league years computed during the test, from an empty cache."""
    from app.routers import public

    public._league_seasons.clear()
    real = public._league_season
    calls = []

    async def counted(session, slug, year):
        calls.append((slug, year))
        await asyncio.sleep(0.05)  # long enough for every concurrent ask to arrive meanwhile
        return await real(session, slug, year)

    monkeypatch.setattr(public, "_league_season", counted)
    return calls


class TestLeagueSeasonUnderLoad:
    """As a spectator on a matchday, I want the site to answer while everyone follows the
    results — Story B-5, issue #100: every open act page asks for its league's year after
    each result, and that answer is computed, never stored."""

    async def test_many_asking_at_once_cost_one_computation(self, client, computations):
        """B-5: twenty concurrent asks for a league's year compute it once, and every one
        gets the same answer."""
        responses = await asyncio.gather(
            *(client.get("/api/leagues/1-liga", params={"year": 2026}) for _ in range(20))
        )
        assert {r.status_code for r in responses} == {200}
        assert len({r.content for r in responses}) == 1
        assert computations == [("1-liga", 2026)]

    async def test_a_committed_change_shows_at_once(self, client, computations):
        """B-5: a committed change is answered by the next ask, not after the window."""
        before = (await client.get("/api/leagues/1-liga")).json()
        name = before["league"]["name"]
        await client.get("/api/leagues/1-liga")
        assert len(computations) == 1, "asked again without a change: the cached answer"
        try:
            async with SessionLocal() as session:
                await session.execute(
                    update(League).where(League.slug == "1-liga").values(name="Renamed")
                )
                await session.commit()
            after = (await client.get("/api/leagues/1-liga")).json()
            assert after["league"]["name"] == "Renamed"
        finally:
            async with SessionLocal() as session:
                await session.execute(
                    update(League).where(League.slug == "1-liga").values(name=name)
                )
                await session.commit()

    async def test_a_change_announced_live_shows_at_once(self, client, computations):
        """B-5: a change the live hub hears of — this process's, or another API process's
        received over NOTIFY — moves the version too: the next ask computes afresh."""
        from app.live import event_topic, hub

        await client.get("/api/leagues/1-liga")
        hub.publish(event_topic(0))
        await client.get("/api/leagues/1-liga")
        assert len(computations) == 2
