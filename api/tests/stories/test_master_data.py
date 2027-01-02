"""Admin user stories: create clubs and events.

Clubs are master data — they appear later in the choice of host for an event.
"""

from sqlalchemy import delete, select

from app.db import SessionLocal
from app.models import AuditLog, Team
from app.models.auth import Role
from tests.pages import all_items
from tests.stories.test_login_and_roles import login_as, make_user


async def as_role(client, caplog, email: str, *roles: str) -> dict[str, str]:
    await make_user(email, *roles)
    token = await login_as(client, email, caplog)
    return {"Authorization": f"Bearer {token}"}


class TestClubCreation:
    """As admin or editor I want to create clubs."""

    async def test_a_club_can_be_created_with_required_info(self, client, caplog):
        headers = await as_role(client, caplog, "sd1@example.com", Role.ADMIN)
        response = await client.post(
            "/api/admin/clubs",
            headers=headers,
            json={
                "name": "Segelclub Musterhafen",
                "short_name": "SCM",
                "city": "Musterhafen",
                "logo_url": "https://scm.example.com/marke.png",
            },
        )
        assert response.status_code == 201, response.text
        club = response.json()
        assert club["slug"] == "scm"
        assert club["logo_url"] == "https://scm.example.com/marke.png"

        # But not public yet: series assignment decides that (Story A-3).
        clubs = await all_items(client, "/api/clubs")
        assert not any(v["slug"] == "scm" for v in clubs)

    async def test_website_and_crest_address_are_web_addresses(self, client, caplog):
        """Story A-1 (review B.8): the master data's website and crest address go through
        the same cleaning as the club page's website (V-11) — ``http(s)://`` only, on
        creation and on change."""
        headers = await as_role(client, caplog, "sd8@example.com", Role.ADMIN)
        for field, code in (("website", "club-website-invalid"), ("logo_url", "media-url-invalid")):
            refused = await client.post(
                "/api/admin/clubs",
                headers=headers,
                json={"name": f"Bad {field}", "short_name": "BAD", field: "javascript:alert(1)"},
            )
            assert refused.status_code == 422, refused.text
            assert refused.json()["type"] == f"/errors/{code}"

        created = await client.post(
            "/api/admin/clubs",
            headers=headers,
            json={
                "name": "Clean Club",
                "short_name": "CLC",
                "website": " https://clc.example.com ",
            },
        )
        assert created.status_code == 201, created.text
        assert created.json()["website"] == "https://clc.example.com"
        club_id = created.json()["id"]
        for field in ("website", "logo_url"):
            refused = await client.patch(
                f"/api/admin/clubs/{club_id}", headers=headers, json={field: "/relative.png"}
            )
            assert refused.status_code == 422, refused.text
        cleared = await client.patch(
            f"/api/admin/clubs/{club_id}", headers=headers, json={"website": ""}
        )
        assert cleared.status_code == 200 and cleared.json()["website"] is None

    async def test_race_officers_cannot_create_clubs(self, client, caplog):
        headers = await as_role(client, caplog, "sd3@example.com", Role.RACE_OFFICER)
        response = await client.post(
            "/api/admin/clubs",
            headers=headers,
            json={"name": "Forbidden Club", "short_name": "VBC", "city": "Nowhere"},
        )
        assert response.status_code == 403

    async def test_abbreviation_with_umlaut_keeps_own_url(self, client, caplog):
        """'BYCÜ' and 'BYC' are different clubs — their URLs must not collide."""
        headers = await as_role(client, caplog, "sd4@example.com", Role.ADMIN)
        response = await client.post(
            "/api/admin/clubs",
            headers=headers,
            json={"name": "Musterclub Überlingen", "short_name": "MCÜ", "city": "Überlingen"},
        )
        assert response.status_code == 201
        assert response.json()["slug"] == "mcue"

    async def test_taken_url_is_detected(self, client, caplog):
        headers = await as_role(client, caplog, "sd5@example.com", Role.ADMIN)
        data = {"name": "Duplicate Club", "short_name": "DPC", "city": "Double City"}
        first = await client.post("/api/admin/clubs", headers=headers, json=data)
        assert first.status_code == 201

        second = await client.post("/api/admin/clubs", headers=headers, json=data)
        assert second.status_code == 409
        assert second.json()["type"] == "/errors/slug-taken"

    async def test_a_change_of_a_club_is_in_the_audit_log(self, client, caplog):
        """Story A-1 (found on production 2026-12-30): a PATCH writes one ``club_updated``
        row — who, and each changed field's old and new value; one that changes nothing
        writes none."""
        headers = await as_role(client, caplog, "sd7@example.com", Role.ADMIN)
        created = await client.post(
            "/api/admin/clubs",
            headers=headers,
            json={"name": "Audited Club", "short_name": "AUDC", "city": "Kiel"},
        )
        club_id = created.json()["id"]

        async def rows():
            async with SessionLocal() as session:
                return (
                    await session.scalars(
                        select(AuditLog)
                        .where(AuditLog.entity_type == "club", AuditLog.entity_id == club_id)
                        .order_by(AuditLog.id)
                    )
                ).all()

        changed = await client.patch(
            f"/api/admin/clubs/{club_id}",
            headers=headers,
            json={"name": "Audited Club e. V.", "city": "Kiel"},
        )
        assert changed.status_code == 200, changed.text
        (row,) = await rows()
        assert (row.action, row.actor) == ("club_updated", "sd7@example.com")
        assert row.payload == {"name": {"old": "Audited Club", "new": "Audited Club e. V."}}

        same = await client.patch(
            f"/api/admin/clubs/{club_id}", headers=headers, json={"city": "Kiel"}
        )
        assert same.status_code == 200 and len(await rows()) == 1

    async def test_a_new_abbreviation_reaches_the_tables(self, client, caplog, ids):
        """Story A-1: a team is named with its club's abbreviation when it is entered, and
        every table shows the team's name. A new abbreviation therefore renames the
        club's teams, the second team's number kept, a name of another kind left alone."""
        headers = await as_role(client, caplog, "sd6@example.com", Role.ADMIN)
        created = await client.post(
            "/api/admin/clubs",
            headers=headers,
            json={"name": "Renamed Club", "short_name": "RNCB", "city": "Berlin"},
        )
        club_id, event_id = created.json()["id"], ids.event("dsbl-1-2026-act-1")
        async with SessionLocal() as session:
            session.add_all(
                Team(club_id=club_id, event_id=event_id, number=number, name=name)
                for number, name in ((1, "RNCB"), (2, "RNCB 2"), (3, "Youth"))
            )
            await session.commit()

        changed = await client.patch(
            f"/api/admin/clubs/{club_id}", headers=headers, json={"short_name": " RNC (BE) "}
        )
        assert changed.status_code == 200, changed.text
        assert changed.json()["short_name"] == "RNC (BE)"
        assert changed.json()["slug"] == "rncb"  # the address stays: links keep working
        async with SessionLocal() as session:
            names = (
                await session.scalars(
                    select(Team.name).where(Team.club_id == club_id).order_by(Team.number)
                )
            ).all()
            await session.execute(delete(Team).where(Team.club_id == club_id))
            await session.commit()
        assert names == ["RNC (BE)", "RNC (BE) 2", "Youth"]


class TestCreatingAMatchday:
    """As an organizer I want to create a matchday with a name, a date and a host club."""

    async def _host_club(self, client) -> dict:
        return (await all_items(client, "/api/clubs"))[0]

    async def test_name_date_and_host_club_are_enough(self, client, caplog, ids):
        headers = await as_role(client, caplog, "ev1@example.com", Role.ADMIN)
        club = await self._host_club(client)

        response = await client.post(
            "/api/admin/events",
            headers=headers,
            json={
                "title": "Autumn Matchday Sampleport",
                "starts_on": "2026-09-18",
                "series": ids.series("dsbl-1-2026"),
                "host_club_id": club["id"],
            },
        )
        assert response.status_code == 201, response.text
        event = response.json()

        assert event["title"] == "Autumn Matchday Sampleport"
        assert event["host_club"]["id"] == club["id"]
        # With no end date the matchday counts as a single day.
        assert event["ends_on"] == event["starts_on"] == "2026-09-18"
        # The venue is often not settled yet when the event is created.
        assert event["venue"] is None
        assert event["status"] == "planned"

    async def test_the_act_number_counts_on(self, client, caplog, ids):
        """Two creations in a row: the second carries the next number.

        This used to read the highest number off `/api/events`, which no longer works: the
        public list shows published events only (Story VA-8), while a draft very much does
        count when the numbering continues. Comparing two consecutive creations checks the
        same thing and depends on no visibility at all.
        """
        headers = await as_role(client, caplog, "ev2@example.com", Role.ADMIN)

        async def create(title: str, tag: str) -> int:
            response = await client.post(
                "/api/admin/events",
                headers=headers,
                json={
                    "title": title,
                    "starts_on": tag,
                    "series": ids.series("dsbl-1-2026"),
                },
            )
            assert response.status_code == 201, response.text
            return response.json()["matchday"]

        first = await create("Next Matchday", "2026-10-02")
        assert await create("The Matchday After", "2026-10-09") == first + 1

    async def test_without_its_own_logo_the_host_clubs_crest_applies(self, client, caplog, ids):
        headers = await as_role(client, caplog, "ev3@example.com", Role.ADMIN)
        club = await self._host_club(client)
        await client.patch(
            f"/api/admin/clubs/{club['id']}",
            headers=headers,
            json={"logo_url": "https://host.example.com/crest.png"},
        )

        response = await client.post(
            "/api/admin/events",
            headers=headers,
            json={
                "title": "Spieltag mit Vereinswappen",
                "starts_on": "2026-10-16",
                "series": ids.series("dsbl-1-2026"),
                "host_club_id": club["id"],
            },
        )
        assert response.json()["logo_url"] == "https://host.example.com/crest.png"

        # An event's own logo takes precedence.
        response = await client.post(
            "/api/admin/events",
            headers=headers,
            json={
                "title": "Spieltag mit eigenem Logo",
                "starts_on": "2026-10-30",
                "series": ids.series("dsbl-1-2026"),
                "host_club_id": club["id"],
                "logo_url": "/marke/spieltag.png",
            },
        )
        assert response.json()["logo_url"] == "/marke/spieltag.png"

    async def test_the_race_committee_may_too_but_not_editorial(self, client, caplog, ids):
        """Editorial writes news; it creates no events (decided 2026-10-24)."""
        editor = await as_role(client, caplog, "ev4@example.com", Role.EDITOR)
        refused = await client.post(
            "/api/admin/events",
            headers=editor,
            json={"title": "Spieltag der Redaktion", "series": ids.series("dsbl-1-2026")},
        )
        assert refused.status_code == 403, refused.text
        headers = await as_role(client, caplog, "ev5@example.com", Role.RACE_OFFICER)
        response = await client.post(
            "/api/admin/events",
            headers=headers,
            json={
                "title": "Spieltag der Wettfahrtleitung",
                "starts_on": "2026-11-13",
                "series": ids.series("dsbl-1-2026"),
            },
        )
        assert response.status_code == 201, response.text

    async def test_a_club_account_cannot_create_matchdays(self, client, caplog, ids):
        headers = await as_role(client, caplog, "ev7@example.com", Role.TEAM_MANAGER)
        response = await client.post(
            "/api/admin/events",
            headers=headers,
            json={
                "title": "Unerlaubt",
                "starts_on": "2026-11-20",
                "series": ids.series("dsbl-1-2026"),
            },
        )
        assert response.status_code == 403

    async def test_an_unknown_host_club_is_refused(self, client, caplog, ids):
        headers = await as_role(client, caplog, "ev8@example.com", Role.ADMIN)
        response = await client.post(
            "/api/admin/events",
            headers=headers,
            json={
                "title": "Spieltag ohne Verein",
                "starts_on": "2026-11-27",
                "series": ids.series("dsbl-1-2026"),
                "host_club_id": 999999,
            },
        )
        assert response.status_code == 404
        assert response.json()["type"] == "/errors/club-not-found"

    async def test_an_end_before_the_start_is_refused(self, client, caplog, ids):
        headers = await as_role(client, caplog, "ev9@example.com", Role.ADMIN)
        response = await client.post(
            "/api/admin/events",
            headers=headers,
            json={
                "title": "Backwards",
                "starts_on": "2026-12-04",
                "ends_on": "2026-12-01",
                "series": ids.series("dsbl-1-2026"),
            },
        )
        assert response.status_code == 422


class TestStandaloneEvent:
    """A-2: an event may belong to a series — but need not.

    A cup, a training weekend or an invitational regatta stands on its own: it appears in
    the calendar and counts in no series table.
    """

    async def test_an_event_without_a_series_can_be_created(self, client, caplog, ids):
        """It appears in the calendar, counts in no series table, and its page still works."""
        headers = await as_role(client, caplog, "fr1@example.com", Role.ADMIN)
        response = await client.post(
            "/api/admin/events",
            headers=headers,
            # Published — the calendar shows what is public (Story VA-8).
            json={"title": "Autumn Cup Sampleport", "starts_on": "2026-10-24", "published": True},
        )
        assert response.status_code == 201, response.text
        event = response.json()

        assert event["series"] is None
        assert event["matchday"] is None
        # The URL comes from title and year, not from the series and an act number.
        assert event["slug"] == "autumn-cup-sampleport-2026"

        calendar = await all_items(client, "/api/events")
        assert event["slug"] in {e["slug"] for e in calendar}

        table = (await client.get(f"/api/series/{ids.series('dsbl-1-2026')}/table")).json()
        assert "Autumn Cup Sampleport" not in {e["title"] for e in table["events"]}

        # With no series there are no teams, so the results table is simply empty.
        response = await client.get(f"/api/events/{event['id']}")
        assert response.status_code == 200
        detail = response.json()
        assert detail["standings"] == []
        assert detail["races_total"] == 0

    async def test_an_unknown_series_is_refused(self, client, caplog):
        headers = await as_role(client, caplog, "fr5@example.com", Role.ADMIN)
        response = await client.post(
            "/api/admin/events",
            headers=headers,
            json={"title": "Falsche Serie", "starts_on": "2026-12-12", "series": 999999},
        )
        assert response.status_code == 404
        assert response.json()["type"] == "/errors/series-not-found"
