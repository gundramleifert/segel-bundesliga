"""User story V-11: the club's admin keeps the club page where it is shown.

City, website and description — not name and abbreviation, which stay the league office's
(A-1). The right is the club's ``admin`` relation, held per club; the site's admin holds it
on every club through the model.
"""

from app.models.auth import Role
from tests.stories.test_login_and_roles import login_as, make_user
from tests.stories.test_registration import auth_headers


async def _headers(client, caplog, email: str, *roles: str, club_id: int | None = None):
    await make_user(email, *roles, club_id=club_id)
    return auth_headers(await login_as(client, email, caplog))


async def _new_club(client, admin, short_name: str) -> dict:
    response = await client.post(
        "/api/admin/clubs",
        headers=admin,
        json={"name": f"Segelclub {short_name}", "short_name": short_name, "city": "Altstadt"},
    )
    assert response.status_code == 201, response.text
    return response.json()


class TestKeepTheClubPage:
    """V-11: As a club admin, I want to edit our club page where it is shown."""

    async def test_the_club_admin_edits_city_website_and_description(self, client, caplog):
        """V-11: the club's own admin writes the three fields; the public page shows them."""
        office = await _headers(client, caplog, "page-office@example.com", Role.ADMIN)
        club = await _new_club(client, office, "PGA")
        chair = await _headers(
            client, caplog, "page-chair@example.com", Role.CLUB_ADMIN, club_id=club["id"]
        )

        response = await client.patch(
            f"/api/admin/clubs/{club['id']}/page",
            headers=chair,
            json={
                "city": "  Neustadt ",
                "website": "https://pga.example.com",
                "description": "We sail.\n\nAnd we train on Tuesdays.",
            },
        )
        assert response.status_code == 200, response.text

        page = (await client.get(f"/api/clubs/{club['id']}")).json()
        assert page["city"] == "Neustadt"
        assert page["website"] == "https://pga.example.com"
        assert page["description"] == "We sail.\n\nAnd we train on Tuesdays."
        # Name and abbreviation are not the club admin's to change.
        assert page["name"] == "Segelclub PGA"
        assert page["short_name"] == "PGA"

    async def test_an_emptied_field_is_cleared_and_name_cannot_be_sent(self, client, caplog):
        """V-11: empty clears; a name in the body is not a field of this endpoint."""
        office = await _headers(client, caplog, "page-office2@example.com", Role.ADMIN)
        club = await _new_club(client, office, "PGB")

        cleared = await client.patch(
            f"/api/admin/clubs/{club['id']}/page", headers=office, json={"city": ""}
        )
        assert cleared.status_code == 200, cleared.text
        assert cleared.json()["city"] is None

        renamed = await client.patch(
            f"/api/admin/clubs/{club['id']}/page", headers=office, json={"name": "Other"}
        )
        assert renamed.status_code == 422

    async def test_a_website_must_be_a_web_address(self, client, caplog):
        """V-11: a link a visitor clicks is http(s), never `javascript:`."""
        office = await _headers(client, caplog, "page-office3@example.com", Role.ADMIN)
        club = await _new_club(client, office, "PGC")

        response = await client.patch(
            f"/api/admin/clubs/{club['id']}/page",
            headers=office,
            json={"website": "javascript:alert(1)"},
        )
        assert response.status_code == 422
        assert response.json()["type"] == "/errors/club-website-invalid"

    async def test_the_team_manager_and_another_clubs_admin_are_refused(self, client, caplog):
        """V-11: the team manager organizes the sailing, not the page; another club's admin
        has no say here."""
        office = await _headers(client, caplog, "page-office4@example.com", Role.ADMIN)
        club = await _new_club(client, office, "PGD")
        other = await _new_club(client, office, "PGE")
        manager = await _headers(
            client, caplog, "page-manager@example.com", Role.TEAM_MANAGER, club_id=club["id"]
        )
        stranger = await _headers(
            client, caplog, "page-stranger@example.com", Role.CLUB_ADMIN, club_id=other["id"]
        )

        for headers in (manager, stranger):
            response = await client.patch(
                f"/api/admin/clubs/{club['id']}/page",
                headers=headers,
                json={"description": "Hijacked"},
            )
            assert response.status_code == 403
            assert response.json()["type"] == "/errors/club-page-not-yours"

        missing = await client.patch(
            "/api/admin/clubs/999999/page", headers=office, json={"city": "X"}
        )
        assert missing.status_code == 404
