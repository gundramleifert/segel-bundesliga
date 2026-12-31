"""Story VA-8: a draft does not exist publicly — but the league office is told it is a
draft, not missing (decided by the owner 2026-12-31)."""

from __future__ import annotations

from uuid import uuid4

from app.models.auth import Role
from tests.stories.test_create_event import admin
from tests.stories.test_login_and_roles import login_as, make_user
from tests.stories.test_mcp import event_named
from tests.stories.test_registration import auth_headers


async def test_the_league_office_is_told_a_draft_is_unpublished(client, caplog):
    """VA-8: a draft series' table and a draft event's page answer the site's admin 404
    ``…-unpublished``; a guest and a non-admin signed in still get ``…-not-found``; an id
    that does not exist is ``…-not-found`` for the admin too."""
    tag = uuid4().hex[:6]
    office = await admin(client, caplog, f"draft-office-{tag}@example.com")
    made = await client.post(
        "/api/admin/series", headers=office, json={"name": f"Draft {tag} 2027", "year": 2027}
    )
    assert made.status_code == 201, made.text
    series_id = made.json()["id"]
    event_id = await event_named(client, office, f"Draft act {tag}", published=False)
    email = f"draft-other-{tag}@example.com"
    await make_user(email, Role.RACE_OFFICER)
    other = auth_headers(await login_as(client, email, caplog))

    for url, kind in (
        (f"/api/series/{series_id}/table", "series"),
        (f"/api/events/{event_id}", "event"),
    ):
        told = await client.get(url, headers=office)
        assert told.status_code == 404 and told.json()["type"].endswith(f"/{kind}-unpublished"), (
            told.text
        )
        for headers in ({}, other):
            hidden = await client.get(url, headers=headers)
            assert hidden.status_code == 404 and hidden.json()["type"].endswith(
                f"/{kind}-not-found"
            )
    missing = await client.get("/api/series/999999/table", headers=office)
    assert missing.json()["type"] == "/errors/series-not-found"
