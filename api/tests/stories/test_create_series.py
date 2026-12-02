"""User-Story A-6: As admin, create a series and select clubs.

A series is a set of events scored together. When creating, you select from existing clubs
which ones participate — this generates the teams.
"""

from app.db import SessionLocal
from app.models import Series
from app.models.auth import Role
from tests.pages import all_items
from tests.stories.test_create_event import admin
from tests.stories.test_login_and_roles import login_as, make_user


async def as_role(client, caplog, email: str, *roles: str) -> dict[str, str]:
    await make_user(email, *roles)
    return {"Authorization": f"Bearer {await login_as(client, email, caplog)}"}


async def clubs(client, count: int = 3) -> list[dict]:
    return (await all_items(client, "/api/clubs"))[:count]


class TestSeriesCreation:
    async def test_name_and_year_suffice(self, client, caplog):
        headers = await as_role(client, caplog, "se1@example.com", Role.ADMIN)
        response = await client.post(
            "/api/admin/series",
            headers=headers,
            json={"name": "Test Series 2028", "year": 2028},
        )
        assert response.status_code == 201, response.text
        series = response.json()

        assert series["slug"] == "test-series-2028"
        assert series["year"] == 2028
        # Without its own abbreviation, the name is used.
        assert series["short_name"] == "Test Series 2028"
        assert series["clubs"] == []
        assert series["event_count"] == 0

        # The URL comes from the name, so the same name twice is refused.
        second = await client.post(
            "/api/admin/series",
            headers=headers,
            json={"name": "Test Series 2028", "year": 2028},
        )
        assert second.status_code == 409
        assert second.json()["type"] == "/errors/slug-taken"

    async def test_scoring_that_would_break_the_standings_is_refused(self, client, caplog):
        # Every standings read parses the stored scoring; junk saved here would fail them
        # all, so it is refused at the door instead.
        headers = await as_role(client, caplog, "se2@example.com", Role.ADMIN)
        for scoring in (
            {"discard_after": ["x"]},
            {"discard_after": [8, 4]},
            {"penalty_percent": 150},
        ):
            response = await client.post(
                "/api/admin/series",
                headers=headers,
                json={"name": "Scored Series 2029", "year": 2029, "scoring": scoring},
            )
            assert response.status_code == 422, (scoring, response.text)

        created = await client.post(
            "/api/admin/series",
            headers=headers,
            json={"name": "Scored Series 2029", "year": 2029, "scoring": {"discard_after": [8]}},
        )
        assert created.status_code == 201, created.text
        patched = await client.patch(
            f"/api/admin/series/{created.json()['id']}",
            headers=headers,
            json={"scoring": {"penalty_percent": "lots"}},
        )
        assert patched.status_code == 422, patched.text

    async def test_selected_clubs_appear_in_series(self, client, caplog):
        headers = await as_role(client, caplog, "se3@example.com", Role.ADMIN)
        selected = await clubs(client, 2)

        series = (
            await client.post(
                "/api/admin/series",
                headers=headers,
                json={
                    "name": "Visible Series 2026",
                    "year": 2026,
                    "clubs": [v["id"] for v in selected],
                    # Public visibility takes publication (Story VA-8); an unpublished
                    # series is a draft and shows nobody.
                    "published": True,
                },
            )
        ).json()

        public = await all_items(client, "/api/clubs", params={"series": series["id"]})
        assert {c["id"] for c in public} == {v["id"] for v in selected}

    async def test_participants_can_be_changed_later(self, client, caplog):
        headers = await as_role(client, caplog, "se4@example.com", Role.ADMIN)
        all_clubs = await clubs(client, 4)

        series = (
            await client.post(
                "/api/admin/series",
                headers=headers,
                json={
                    "name": "Changing Series 2028",
                    "year": 2028,
                    "clubs": [all_clubs[0]["id"], all_clubs[1]["id"]],
                },
            )
        ).json()

        changed = await client.put(
            f"/api/admin/series/{series['id']}/clubs",
            headers=headers,
            json={"clubs": [all_clubs[2]["id"], all_clubs[3]["id"]]},
        )
        assert changed.status_code == 200
        club_ids = {c["id"] for c in changed.json()["clubs"]}
        assert club_ids == {all_clubs[2]["id"], all_clubs[3]["id"]}

    async def test_club_with_results_cannot_be_removed(self, client, caplog, ids):
        """Results are attached to a team that raced under it."""
        headers = await as_role(client, caplog, "se5@example.com", Role.ADMIN)

        response = await client.put(
            f"/api/admin/series/{ids.series('dsbl-1-2026')}/clubs",
            headers=headers,
            json={"clubs": []},
        )
        assert response.status_code == 409
        assert response.json()["type"] == "/errors/registration-has-results"

    async def test_unknown_club_is_reported(self, client, caplog):
        headers = await as_role(client, caplog, "se6@example.com", Role.ADMIN)
        response = await client.post(
            "/api/admin/series",
            headers=headers,
            json={"name": "Wrong Series 2028", "year": 2028, "clubs": [999999]},
        )
        assert response.status_code == 404
        assert response.json()["type"] == "/errors/clubs-not-found"
        assert response.json()["club_ids"] == [999999]

    async def test_admin_sees_all_years(self, client, caplog):
        """They plan ahead — not just the current year counts."""
        headers = await as_role(client, caplog, "se8@example.com", Role.ADMIN)
        await client.post(
            "/api/admin/series",
            headers=headers,
            json={"name": "Future 2030", "year": 2030},
        )

        all_series = await all_items(client, "/api/admin/series", headers=headers)
        years = {s["year"] for s in all_series}
        assert 2026 in years and 2030 in years

        # Publicly, only the current year appears.
        public = {s["year"] for s in (await client.get("/api/series")).json()}
        assert public == {2026}

    async def test_every_published_series_of_every_year_can_be_listed(self, client, caplog):
        """B-16 (2026-12-01): `/series` lists every series — all years, newest first, drafts
        left out."""
        headers = await as_role(client, caplog, "se-all@example.com", Role.ADMIN)
        old = await client.post(
            "/api/admin/series", headers=headers, json={"name": "Old Cup 2019", "year": 2019}
        )
        draft = await client.post(
            "/api/admin/series", headers=headers, json={"name": "Draft Cup 2031", "year": 2031}
        )
        published = await client.post(
            f"/api/admin/series/{old.json()['id']}/publish", headers=headers
        )
        assert published.status_code == 200, published.text

        listed = (await client.get("/api/series", params={"all_years": True})).json()
        ids = [s["id"] for s in listed]
        assert old.json()["id"] in ids
        assert draft.json()["id"] not in ids
        years = [s["year"] for s in listed]
        assert years == sorted(years, reverse=True)
        assert 2026 in years

    async def test_editors_cannot_create_series(self, client, caplog):
        headers = await as_role(client, caplog, "se10@example.com", Role.EDITOR)
        response = await client.post(
            "/api/admin/series",
            headers=headers,
            json={"name": "Forbidden Series 2028", "year": 2028},
        )
        assert response.status_code == 403

    async def test_unauthenticated_access_fails(self, client):
        response = await client.post(
            "/api/admin/series", json={"name": "Anonymous Series 2028", "year": 2028}
        )
        assert response.status_code == 401


class TestTheSeasonsRulesStay:
    async def test_a_series_scoring_is_frozen_once_an_act_is_scored(self, client, caplog, season):
        """A-6, review 2.2: changing the discards after act 3 would re-score acts 1–3
        without a word. Once an act of the series is sailed, its rules are the season's."""
        headers = await admin(client, caplog, "frozen-scoring@example.com")
        async with SessionLocal() as session:
            before = (await session.get(Series, season.series)).scoring

        response = await client.patch(
            f"/api/admin/series/{season.series}",
            json={"scoring": {"discard_after": [4]}},
            headers=headers,
        )
        try:
            assert response.status_code == 409, response.text
        finally:
            async with SessionLocal() as session:
                (await session.get(Series, season.series)).scoring = before
                await session.commit()
