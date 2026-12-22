"""Stories A-16, R-4, A-17: what a site is, its own pages, its old addresses.

The same code runs the association's site and the clubs' (`docs/club-site-architecture.md`);
what differs is the settings row and the pages. The shared seeded database is the
association's installation — its row and its two legal pages, as migration
`0009_site_profile` wrote them on the running site.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import create_async_engine

from app.db import SessionLocal
from app.models import Post, SitePage, SiteSettings
from app.models.auth import Role
from app.services import site as site_service
from tests.stories.test_create_event import admin
from tests.stories.test_login_and_roles import login_as, make_user
from tests.stories.test_registration import auth_headers


async def editor(client, caplog) -> dict[str, str]:
    email = "site-editor@example.com"
    await make_user(email, Role.EDITOR)
    return auth_headers(await login_as(client, email, caplog))


def _slug() -> str:
    return f"page-{uuid4().hex[:8]}"


async def _page(client, headers, **fields) -> dict:
    created = await client.post(
        "/api/admin/site/pages", headers=headers, json={"title": "A page", **fields}
    )
    assert created.status_code == 201, created.text
    return created.json()


class TestWhatTheSiteIs:
    """A-16: the site's name, logo, contact and legal pages come from its settings row."""

    async def test_the_association_s_site_is_its_settings_row(self, client):
        """A-16: what the code named until now is the association's row — and its legal
        notice and privacy policy are pages at their own paths."""
        site = (await client.get("/api/site")).json()

        assert site["name"] == "Deutsche Segel-Liga e.V."
        assert site["short_name"] == "Deutsche Segel-Liga"
        assert site["logo_url"] == "/brand/deutsche-segelliga-logo.webp"
        assert site["contact_email"] == "vorstand@deutsche-segelliga.de"
        assert site["club"] is None, "the association's site is no club's"
        assert site["legal_notice"]["path"] == "/impressum"
        assert site["privacy"]["path"] == "/datenschutz"
        notice = (await client.get("/api/site/pages/impressum")).json()
        assert "Rotterdamer Straße 30" in notice["body"]
        assert "«folgt»" in notice["body"], "a value still to follow stays marked, never invented"
        # The footer's pages, not the top row's or a chapter's.
        assert "impressum" not in [p["slug"] for p in site["pages"]]
        assert "impressum" not in [p["slug"] for p in (await client.get("/api/site/pages")).json()]

    async def test_only_the_site_s_admin_changes_it(self, client, caplog):
        """A-16: the whole row is the site's admin's; editorial is refused."""
        before = (await client.get("/api/site")).json()
        async with SessionLocal() as session:
            row = await session.get(SiteSettings, 1)
            legal_ids = (row.legal_notice_page_id, row.privacy_page_id)
        body = {
            "name": "Probe e.V.",
            "short_name": "Probe",
            "accent": "#123456",
            "contact_email": "probe@example.com",
            "legal_notice_page_id": legal_ids[0],
            "privacy_page_id": legal_ids[1],
        }
        refused = await client.put(
            "/api/admin/site", headers=await editor(client, caplog), json=body
        )
        assert refused.status_code == 403

        headers = await admin(client, caplog, "site-admin@example.com")
        try:
            saved = await client.put("/api/admin/site", headers=headers, json=body)
            assert saved.status_code == 200, saved.text
            assert (await client.get("/api/site")).json()["short_name"] == "Probe"
            assert saved.json()["accent"] == "#123456"
        finally:
            restore = {k: before[k] for k in ("name", "short_name", "logo_url", "accent")}
            restore |= {k: before[k] for k in ("contact_email", "press_email", "address")}
            restore |= {"legal_notice_page_id": legal_ids[0], "privacy_page_id": legal_ids[1]}
            assert (await client.put("/api/admin/site", headers=headers, json=restore)).is_success

    async def test_the_legal_pages_are_never_a_draft(self, client, caplog):
        """A-16: a site is never without its legal notice and privacy policy — the page the
        settings name cannot be unpublished or deleted, and a draft cannot be named."""
        headers = await admin(client, caplog, "site-admin@example.com")
        site = (await client.get("/api/site")).json()
        async with SessionLocal() as session:
            notice_id = (await session.get(SiteSettings, 1)).legal_notice_page_id

        unpublished = await client.patch(
            f"/api/admin/site/pages/{notice_id}", headers=headers, json={"published": False}
        )
        assert unpublished.status_code == 409
        assert unpublished.json()["type"].endswith("/site-page-is-legal")
        deleted = await client.delete(f"/api/admin/site/pages/{notice_id}", headers=headers)
        assert deleted.status_code == 409
        assert deleted.json()["type"].endswith("/site-page-is-legal")
        assert (await client.get("/api/site/pages/impressum")).status_code == 200

        draft = await _page(client, headers, slug=_slug())
        named = await client.put(
            "/api/admin/site",
            headers=headers,
            json={
                "name": site["name"],
                "short_name": site["short_name"],
                "legal_notice_page_id": draft["id"],
            },
        )
        assert named.status_code == 409
        assert named.json()["type"].endswith("/site-legal-page-draft")


class TestTheSitesPages:
    """R-4: editorial writes the site's own pages, each at its own path."""

    async def test_a_page_is_a_draft_until_published_and_then_in_the_top_row(self, client, caplog):
        """R-4, B-24: a draft is invisible; a published top page is an entry of the top row
        and a chapter; its children are listed on it; the text is cleaned on write."""
        headers = await editor(client, caplog)
        top = await _page(
            client,
            headers,
            title="Über uns",
            slug=_slug(),
            preview="Wer wir sind.",
            body='<p>Hallo<script>alert(1)</script></p><h3 onclick="x()">Vorstand</h3>',
            position=3,
        )
        assert top["body"] == "<p>Hallo</p><h2>Vorstand</h2>"
        assert (await client.get(f"/api/site/pages/{top['slug']}")).status_code == 404
        child = await _page(
            client, headers, title="Satzung", slug=_slug(), parent_id=top["id"], published=True
        )

        published = await client.patch(
            f"/api/admin/site/pages/{top['id']}", headers=headers, json={"published": True}
        )
        assert published.status_code == 200, published.text
        site = (await client.get("/api/site")).json()
        assert {"slug": top["slug"], "title": "Über uns", "path": f"/{top['slug']}"} in site[
            "pages"
        ]
        assert child["slug"] not in [p["slug"] for p in site["pages"]], "a child is no entry"
        page = (await client.get(f"/api/site/pages/{top['slug']}")).json()
        assert [c["slug"] for c in page["children"]] == [child["slug"]]
        assert page["preview"] == "Wer wir sind."
        child_page = (await client.get(f"/api/site/pages/{child['slug']}")).json()
        assert child_page["parent"]["path"] == f"/{top['slug']}"

    async def test_a_page_never_takes_a_path_the_app_uses(self, client, caplog):
        """R-4: the app's own first segments (derived from its routes) and the leagues'
        are refused, and so is another page's path."""
        headers = await editor(client, caplog)
        for reserved in ("office", "me", "news", "api", "legal-notice", "1-liga"):
            refused = await client.post(
                "/api/admin/site/pages", headers=headers, json={"title": "x", "slug": reserved}
            )
            assert refused.status_code == 409, reserved
            assert refused.json()["type"].endswith("/site-page-path-reserved")
        taken = await client.post(
            "/api/admin/site/pages", headers=headers, json={"title": "x", "slug": "impressum"}
        )
        assert taken.status_code == 409
        assert taken.json()["type"].endswith("/site-page-path-taken")

    async def test_a_changed_path_leaves_the_old_one_leading_here(self, client, caplog):
        """R-4, A-17: the old path is an old address of the page's."""
        headers = await editor(client, caplog)
        page = await _page(client, headers, slug=_slug(), published=True)
        new = _slug()
        moved = await client.patch(
            f"/api/admin/site/pages/{page['id']}", headers=headers, json={"slug": new}
        )
        assert moved.json()["slug"] == new
        old = await client.get("/api/site/old-address", params={"path": f"/{page['slug']}/"})
        assert old.json() == {"to": f"/{new}"}

    async def test_a_parent_is_never_its_own_child(self, client, caplog):
        headers = await editor(client, caplog)
        parent = await _page(client, headers, slug=_slug())
        child = await _page(client, headers, slug=_slug(), parent_id=parent["id"])
        loop = await client.patch(
            f"/api/admin/site/pages/{parent['id']}",
            headers=headers,
            json={"parent_id": child["id"]},
        )
        assert loop.status_code == 422
        assert loop.json()["type"].endswith("/site-page-parent-loop")


class TestOldAddresses:
    """A-17: an address of the club's former site leads to what it became."""

    async def test_a_wordpress_permalink_leads_to_the_post(self, client):
        """A-17: the old path is an `ExternalId` of the post; it leads to the post's address
        while the post is published, and nowhere for a draft or an unknown path."""
        async with SessionLocal() as session:
            post = (
                await session.execute(select(Post).where(Post.published.is_(True)).limit(1))
            ).scalar_one()
            key = site_service.wordpress_key("www.Example.com", "post", 812)
            assert key == "example.com:post:812"
            assert await site_service.keep_old_address(
                session, post, "https://example.com/2026/06/01/cup/?x=1"
            )
            assert not await site_service.keep_old_address(session, post, "/2026/06/01/cup")
            await session.commit()
            slug = post.slug

        found = await client.get("/api/site/old-address", params={"path": "/2026/06/01/cup/"})
        assert found.json() == {"to": f"/news/{slug}"}
        unknown = await client.get("/api/site/old-address", params={"path": "/nothing/here"})
        assert unknown.status_code == 404
        assert unknown.json()["type"].endswith("/old-address-not-found")


async def test_the_migration_writes_the_association_s_row_only_where_it_runs(
    empty_database, monkeypatch
):
    """A-16: migration `0009_site_profile` gives the running installation — a database
    with leagues — its settings row and legal pages, and a fresh one nothing."""
    from alembic.config import Config

    from alembic import command
    from app.config import settings

    # alembic/env.py migrates the database the settings name.
    monkeypatch.setattr(settings, "database_url", empty_database)
    config = Config(str(Path(__file__).parents[2] / "alembic.ini"))
    config.set_main_option("script_location", str(Path(__file__).parents[2] / "alembic"))
    config.set_main_option("sqlalchemy.url", empty_database)
    config.attributes["configure_logger"] = False
    engine = create_async_engine(empty_database)
    try:
        await asyncio.to_thread(command.upgrade, config, "0008_series_max_age_class")
        async with engine.begin() as connection:
            await connection.execute(
                text(
                    "INSERT INTO league (slug, short_name, name, position, event_term,"
                    " created_at, updated_at) VALUES ('x', 'X', 'X', 1, 'matchday', now(), now())"
                )
            )
        await asyncio.to_thread(command.upgrade, config, "head")
        async with engine.connect() as connection:
            row = (
                await connection.execute(
                    text("SELECT name, legal_notice_page_id FROM site_settings")
                )
            ).one()
            notice = (
                await connection.execute(
                    text("SELECT slug, published FROM site_page WHERE id = :id"), {"id": row[1]}
                )
            ).one()
        assert row[0] == "Deutsche Segel-Liga e.V."
        assert tuple(notice) == ("impressum", True)

        await asyncio.to_thread(command.downgrade, config, "0008_series_max_age_class")
        async with engine.begin() as connection:
            await connection.execute(text("DELETE FROM league"))
        await asyncio.to_thread(command.upgrade, config, "head")
        async with engine.connect() as connection:
            assert (
                await connection.execute(text("SELECT count(*) FROM site_settings"))
            ).scalar() == 0
    finally:
        await engine.dispose()


@pytest.fixture(autouse=True)
async def _no_pages_left(seeded):
    """The pages a test wrote go again — the association's two legal pages stay."""
    yield
    async with SessionLocal() as session:
        for page in (
            await session.execute(select(SitePage).where(SitePage.slug.like("page-%")))
        ).scalars():
            await session.delete(page)
        await session.commit()
