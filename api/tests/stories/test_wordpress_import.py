"""Story A-17: a club's WordPress site — its posts, pages and pictures — brought over.

Never against the live sites: every answer comes from `tests/fixtures/wordpress/<host>/`,
recorded by `scripts/record-wordpress.py` on 2026-12-13 — a sample of the Rostocker
Regatta-Verein's and the ASVW's sites, paged three at a time as WordPress paged them
(`X-WP-TotalPages`). The pictures are not recorded: every address of the site answers a
small picture of its own (the same address, the same bytes), an outside one answers 404.

Each test imports into its own empty database, as the club's installation starts.
"""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path

import httpx
import pytest
from PIL import Image
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db import get_session
from app.imports import wordpress
from app.imports.wordpress import WordPressClient, import_wordpress
from app.models import Base, Club, ExternalId, MediaItem, Post, SitePage, SiteSettings
from app.services import media
from app.services import site as site_service
from app.services.site import WORDPRESS

FIXTURES = Path(__file__).parent.parent / "fixtures" / "wordpress"
RRV = "rostocker-regatta-verein.de"
ASVW = "asvw.de"


def _picture(path: str) -> bytes:
    """The same picture for the same address — so the library's own dedup is not what
    keeps a second run from fetching it again."""
    digest = hashlib.sha256(path.encode()).digest()
    buffer = io.BytesIO()
    Image.new("RGB", (64, 48), tuple(digest[:3])).save(buffer, format="JPEG")
    return buffer.getvalue()


class Site:
    """One recorded WordPress site behind an `httpx.MockTransport` — its API and its files.
    ``change(kind, items)`` alters an answer, as the site would after an edit there."""

    def __init__(self, host: str, change=None):
        self.host = host
        self.folder = FIXTURES / host
        self.headers = json.loads((self.folder / "headers.json").read_text())
        self.change = change
        self.pictures: list[str] = []
        self.transport = httpx.MockTransport(self._answer)

    def _answer(self, request: httpx.Request) -> httpx.Response:
        host, path = request.url.host, request.url.path
        if host == self.host and path == "/wp-json/":
            return httpx.Response(200, content=(self.folder / "root.json").read_bytes())
        if host == self.host and path.startswith("/wp-json/wp/v2/"):
            kind = path.removeprefix("/wp-json/wp/v2/")
            # Posts and pages were recorded three at a time, the sample's media in one page;
            # a client asking otherwise would be served pages WordPress never answered.
            if kind != "media":
                assert request.url.params["per_page"] == "3", request.url
            name = f"{kind}-{request.url.params.get('page', '1')}.json"
            if not (self.folder / name).exists():
                return httpx.Response(400, json={"code": "rest_post_invalid_page_number"})
            items = json.loads((self.folder / name).read_text())
            if self.change is not None:
                self.change(kind, items)
            return httpx.Response(200, json=items, headers=self.headers[name])
        if host == self.host or host.endswith(".wp.com"):
            self.pictures.append(str(request.url))
            return httpx.Response(200, content=_picture(path))
        return httpx.Response(404)


@pytest.fixture
async def db(empty_database):
    engine = create_async_engine(empty_database)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    yield async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)
    await engine.dispose()


@pytest.fixture
async def client(db):
    """The public API, reading the import's database."""
    from app.main import app

    async def session_override():
        async with db() as session:
            yield session

    app.dependency_overrides[get_session] = session_override
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_session, None)


@pytest.fixture
def online(monkeypatch):
    """Every outside request goes to the recorded site: the API through the import's
    client, the pictures through `media.fetch` — and the guard's look-up never to DNS."""

    async def public(host: str) -> bool:
        return host != "localhost"

    monkeypatch.setattr(media, "_public", public)

    def serve(site: Site) -> Site:
        monkeypatch.setattr(media, "_transport", site.transport)
        return site

    return serve


async def _import(db, site: Site, **kwargs):
    async with wordpress.open_client(transport=site.transport) as http:
        client = WordPressClient(http, f"https://{site.host}/", per_page=3)
        return await import_wordpress(db, client, log=lambda _: None, **kwargs)


async def _count(session, model) -> int:
    return await session.scalar(select(func.count()).select_from(model))


async def _post(session, wp_id: int, host: str = RRV) -> Post:
    entity_id = await session.scalar(
        select(ExternalId.entity_id).where(
            ExternalId.source == WORDPRESS,
            ExternalId.entity_type == "post",
            ExternalId.external_key == f"{host}:post:{wp_id}",
        )
    )
    return await session.get(Post, entity_id)


async def _page(session, slug: str) -> SitePage:
    return (await session.execute(select(SitePage).where(SitePage.slug == slug))).scalar_one()


class TestImportAClubSite:
    async def test_posts_pages_and_pictures_come_over(self, db, client, online):
        """A-17: every post a published news post with its date, title, lead, author and
        text; every page a page with its parent and order; every picture a library
        entry the text points at — and nothing on the old site's server."""
        site = online(Site(RRV))
        report = await _import(db, site)
        assert not report.errors, report.render()
        assert report.created["posts"] == 6
        assert report.created["pages"] == 7

        async with db() as session:
            assert await _count(session, Post) == 6
            assert await _count(session, SitePage) == 7

            tiled = await _post(session, 6727)
            assert tiled.published and tiled.kind == "news"
            assert tiled.slug == "erstes-surf-camp-beim-yachtclub-warnow"
            assert tiled.published_on.isoformat() == "2024-05-12"
            assert tiled.author == "Author 1"
            assert tiled.teaser and "[&hellip;]" not in tiled.teaser
            # The featured picture and the gallery's: library entries, the text theirs.
            assert tiled.photo_url.startswith("/api/media/")
            assert tiled.body.count("<img") >= 4
            assert "wp.com" not in tiled.body and RRV not in tiled.body

            # Entities read in the title, a [youtube …] shortcode a link; the table behind
            # a link to the club's former wordpress.com blog is the site's own upload
            # (`wp-image-825`), its caption kept.
            tutzing = await _post(session, 819)
            assert tutzing.title.startswith("Kampf & Krampf in Tutzing")
            assert '<a href="https://www.youtube.com/watch?v=HlE8oQBmWuM' in tutzing.body
            assert "[youtube" not in tutzing.body
            assert "files.wordpress.com" not in tutzing.body
            assert tutzing.photo_url in tutzing.body
            assert "<p><em>Quelle: https://twitter.com/SegelBundesliga" in tutzing.body

            foo = await _post(session, 6818)
            assert foo.title.startswith("Finale Nordic Championship & Surf Bundesliga")
            assert foo.body.count("<img") >= 2
            assert "fg-" not in foo.body and "<style" not in foo.body

            names = {name for (name,) in (await session.execute(select(MediaItem.name))).all()}
            for post in (tiled, tutzing, foo):
                for name in media._NAME_IN_URL.findall(post.body):
                    assert name in names
            assert await _count(session, MediaItem) == len(names) > 10

            # Pages: the slug is the path, the parent and order kept; the front page a draft.
            child = await _page(session, "kontakt")
            assert child.parent_id == (await _page(session, "ljm-2015")).id
            assert (await _page(session, "ueber-uns")).position == 1
            assert (await _page(session, "partner")).media_id is not None
            assert not (await _page(session, "home")).published
            assert (await _page(session, "impressum")).published
            assert "<form" not in child.body and "<input" not in child.body

    async def test_an_old_permalink_leads_to_the_new_post(self, db, client, online):
        """A-17: `/2026/06/01/midsummer-cup-2026/` → `/news/midsummer-cup-2026`; a page's
        old path to the page; the second post with the same permalink is reported."""
        site = online(Site(RRV))
        report = await _import(db, site)

        found = await client.get(
            "/api/site/old-address", params={"path": "/2026/06/01/midsummer-cup-2026/"}
        )
        assert found.json() == {"to": "/news/midsummer-cup-2026"}
        async with db() as session:
            first = await _post(session, 6951)
            second = await _post(session, 6952)
        assert (first.slug, second.slug) == ("midsummer-cup-2026", "midsummer-cup-2026-2")
        assert any("6952" in w and "/2026/06/01/midsummer-cup-2026" in w for w in report.warnings)

        page = await client.get("/api/site/old-address", params={"path": "/ljm-2015/kontakt/"})
        assert page.json() == {"to": "/kontakt"}

    async def test_a_member_list_is_never_imported(self, db, online):
        """A-17: the ASVW's *Mitgliederliste* and *Eintrag in Mitgliederliste*, and the
        password-protected *Liegeplatzverzeichnis*: skipped, reported, nowhere stored."""
        site = online(Site(ASVW))
        report = await _import(db, site)
        assert not report.errors, report.render()
        assert report.created["posts"] == 5
        assert report.created["pages"] == 9
        skipped = "\n".join(report.skipped)
        for wp_id in ("3623", "3607", "3549"):
            assert wp_id in skipped

        async with db() as session:
            slugs = set((await session.execute(select(SitePage.slug))).scalars())
            assert not {"mitgliederliste", "eintrag-mitgliederliste"} & slugs
            assert "liegeplatzverzeichnis" not in set(
                (await session.execute(select(Post.slug))).scalars()
            )
            keys = set((await session.execute(select(ExternalId.external_key))).scalars())
            assert not {k for k in keys if k.endswith((":3623", ":3607", ":3549"))}

            # The local date: written 00:48 on the 4th, UTC's 3rd.
            corona = await _post(session, 3268, ASVW)
            assert corona.published_on.isoformat() == "2020-08-04"
            # A bracket in prose is prose.
            mutafo = await _post(session, 174, ASVW)
            assert "[aus Ehm Welk" in mutafo.body
            # A child page and its parent.
            satzung = await _page(session, "satzung")
            assert satzung.parent_id == (await _page(session, "segelverein-warnemuende")).id
        # The statutes' PDF stays on the old site — and is named.
        assert any("2017-03-10_Satzung.pdf" in w for w in report.warnings)

    async def test_a_clashing_path_takes_its_alternative_and_is_reported(
        self, db, online, monkeypatch
    ):
        """A-17: a page this site already has at `/satzung`, and `/partner` made a path
        the site uses itself — the import goes on, takes the next path, says so."""
        async with db() as session:
            session.add(SitePage(slug="satzung", title="Unsere Satzung", body="", published=True))
            await session.commit()
        reserved = site_service.reserved() | {"partner"}
        monkeypatch.setattr(site_service, "reserved", lambda: reserved)
        report = await _import(db, online(Site(ASVW)))
        assert not report.errors, report.render()
        async with db() as session:
            moved = await _page(session, "segelverein-warnemuende-satzung")
            assert moved.title == "Satzung"
            assert (await _page(session, "partner-1523")).title == "Partner"
        warnings = "\n".join(report.warnings)
        assert "/segelverein-warnemuende-satzung" in warnings
        assert "/partner-1523" in warnings

    async def test_a_dry_run_writes_nothing_and_fetches_no_picture(self, db, online):
        """A-17: `--dry-run` reports what it would do — and does none of it."""
        site = online(Site(ASVW))
        report = await _import(db, site, dry_run=True)
        assert not report.errors, report.render()
        assert report.created["posts"] == 5
        assert report.created["pages"] == 9
        assert report.created["pictures"] > 10
        assert len(report.skipped) == 3
        assert site.pictures == []
        async with db() as session:
            for model in (Post, SitePage, MediaItem, ExternalId):
                assert await _count(session, model) == 0


class TestImportAgain:
    async def test_a_second_run_creates_nothing_and_fetches_nothing(self, db, client, online):
        """A-17: every post, page and picture is found by its WordPress id — nothing twice,
        no picture fetched again, the old addresses where they were."""
        site = online(Site(RRV))
        await _import(db, site)
        async with db() as session:
            before = {m: await _count(session, m) for m in (Post, SitePage, MediaItem, ExternalId)}
        fetched = len(site.pictures)

        again = await _import(db, site)
        assert not again.errors, again.render()
        assert not again.created, again.render()
        assert not again.updated, again.render()
        assert again.unchanged["posts"] == 6 and again.unchanged["pages"] == 7
        assert len(site.pictures) == fetched
        async with db() as session:
            after = {m: await _count(session, m) for m in (Post, SitePage, MediaItem, ExternalId)}
        assert after == before

    async def test_a_changed_post_is_updated(self, db, online):
        """A-17: a title and a text changed on the old site are changed here, on the same
        post — its slug stays as made."""
        await _import(db, online(Site(RRV)))

        def edited(kind, items):
            for item in items:
                if kind == "posts" and item["id"] == 3399:
                    item["title"]["rendered"] = "St&uuml;rmisches Wochenende &#8211; korrigiert"
                    item["content"]["rendered"] += "<p>Nachtrag: die Ergebnisse.</p>"

        site = online(Site(RRV, change=edited))
        report = await _import(db, site)
        assert report.updated["posts"] == 1, report.render()
        assert report.unchanged["posts"] == 5
        async with db() as session:
            post = await _post(session, 3399)
            assert post.title == "Stürmisches Wochenende – korrigiert"
            assert post.body.endswith("<p>Nachtrag: die Ergebnisse.</p>")
            assert post.slug == "sturmisches-wochenende-in-greifswald"
            assert await _count(session, Post) == 6


class TestProfile:
    async def test_the_profile_is_taken_from_the_site(self, db, client, online):
        """A-17: `--profile RRV` writes the settings row from the WordPress site — its name
        (never the leftover tagline "Zeitplan"), its logo into the library, contact and
        postal address from its Impressum, its Impressum and Datenschutz — and its club."""
        site = online(Site(RRV))
        report = await _import(db, site, profile="RRV")
        assert not report.errors, report.render()
        async with db() as session:
            row = await session.get(SiteSettings, 1)
            club = await session.get(Club, row.club_id)
            assert (row.name, row.short_name) == ("Rostocker Regatta Verein", "RRV")
            assert club.short_name == "RRV"
            assert row.logo_url.startswith("/api/media/")
            assert row.contact_email == "kontakt@rostocker-regatta-verein.de"
            assert row.address == (
                "Rostocker Regatta Verein e.V.\nWarnowufer 65\n"
                "c/o Büro Hanse Sail Rostock\n18057 Rostock"
            )
            assert (await session.get(SitePage, row.legal_notice_page_id)).slug == "impressum"
            assert (await session.get(SitePage, row.privacy_page_id)).slug == "datenschutz"

        answered = (await client.get("/api/site")).json()
        assert answered["legal_notice"]["path"] == "/impressum"
        assert answered["club"]["short_name"] == "RRV"

        again = await _import(db, site, profile="RRV")
        assert not again.errors
        async with db() as session:
            assert await _count(session, Club) == 1

    async def test_a_site_without_a_logo_takes_its_icon_and_its_heading_is_no_address(
        self, db, online
    ):
        """A-17: the ASVW's site names no logo, only an icon; its Impressum starts with
        "Angaben gemäß § 5 TMG:", which is no line of the address."""
        report = await _import(db, online(Site(ASVW)), profile="ASVW")
        assert not report.errors, report.render()
        async with db() as session:
            row = await session.get(SiteSettings, 1)
            assert row.name == "Akademischer Segelverein Warnemünde"
            assert row.logo_url.startswith("/api/media/")
            assert row.contact_email == "vorsitzender@asvw.de"
            assert row.address.splitlines()[0] == "Akademischer SegelVerein Warnemünde e.V."
            assert row.address.splitlines()[-1] == "18119 Rostock – Warnemünde"

    async def test_what_the_admin_wrote_is_never_overwritten(self, db, online):
        """A-17: only empty settings are filled — a re-run keeps what the admin changed,
        and a value the site does not say is left empty and reported."""
        async with db() as session:
            session.add(
                SiteSettings(
                    id=1, name="Unser Verein", short_name="UV", contact_email="a@example.com"
                )
            )
            await session.commit()

        def no_contact(kind, items):
            for item in items:
                if kind == "pages" and item["slug"] == "impressum":
                    item["content"]["rendered"] = "<p>Haftungsausschluss</p>"

        report = await _import(db, online(Site(RRV, change=no_contact)), profile="RRV")
        assert not report.errors, report.render()
        async with db() as session:
            row = await session.get(SiteSettings, 1)
            assert (row.name, row.short_name, row.contact_email) == (
                "Unser Verein",
                "UV",
                "a@example.com",
            )
            assert row.address is None
            assert row.logo_url.startswith("/api/media/")
            assert row.club_id is not None
        assert any("postal address" in w for w in report.warnings), report.render()


async def test_the_guard_refuses_a_site_on_the_own_network(db, online):
    """A-17: the API is asked only of a public host — as `media.fetch` asks of pictures."""
    asked = []
    transport = httpx.MockTransport(lambda request: asked.append(request) or httpx.Response(200))
    with pytest.raises(httpx.HTTPError):
        async with wordpress.open_client(transport=transport) as http:
            await WordPressClient(http, "http://localhost/").root()
    assert asked == []
