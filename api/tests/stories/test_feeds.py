"""Stories R-5, B-25: the news of other sites, gathered from their feeds.

Every fetch is answered from the recordings in `tests/fixtures/feeds/` through an
`httpx.MockTransport` (`feeds._transport`), with the public-address check answered by the
test (`feeds._public`) — no test reads the network. The database is shared with the other
stories, so each test works with its own feeds and asks the list for them by id.
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import func, select

from app.db import SessionLocal
from app.models import Feed, FeedItem
from app.models.base import utcnow
from app.services import feeds
from tests.stories.test_site import _page, _slug, editor

FIXTURES = Path(__file__).parent.parent / "fixtures" / "feeds"

#: The recordings by the address they were fetched from. Ghost answers `/feed/` with a
#: redirect to `/rss/`, as www.rsc92.de did.
RECORDED = {
    "https://rostocker-regatta-verein.de/feed/": "rostocker-regatta-verein.de.rss.xml",
    "https://mycr.de/feed/": "mycr.de.rss.xml",
    "https://mycr.de/feed/atom/": "mycr.de.atom.xml",
    "https://www.rsc92.de/rss/": "www.rsc92.de.rss.xml",
    "https://asvw.de/feed/": "asvw.de.rss.xml",
}


class Sites:
    """The outside world as the tests see it: recorded answers, a switch to break one."""

    def __init__(self) -> None:
        self.broken: set[str] = set()
        self.extra: dict[str, bytes] = {}
        self.asked: list[httpx.Request] = []

    def answer(self, request: httpx.Request) -> httpx.Response:
        self.asked.append(request)
        url = str(request.url)
        if url in self.broken:
            return httpx.Response(500, text="Internal Server Error")
        if url == "https://www.rsc92.de/feed/":
            return httpx.Response(301, headers={"location": "/rss/"})
        if url in self.extra:
            return httpx.Response(200, content=self.extra[url])
        if url in RECORDED:
            return httpx.Response(200, content=(FIXTURES / RECORDED[url]).read_bytes())
        return httpx.Response(404, text="Not Found")


@pytest.fixture
def sites(monkeypatch) -> Sites:
    world = Sites()

    async def public(host: str) -> bool:
        return host != "intranet.example.com"

    monkeypatch.setattr(feeds, "_transport", httpx.MockTransport(world.answer))
    monkeypatch.setattr(feeds, "_public", public)
    return world


def _rfc822(when) -> str:
    return when.strftime("%a, %d %b %Y %H:%M:%S +0000")


def _label() -> str:
    return f"Feed {uuid4().hex[:6]}"


async def _add(client, headers, url: str, **fields) -> dict:
    # A query string makes the address the test's own: the feeds' addresses are unique.
    created = await client.post(
        "/api/admin/site/feeds", headers=headers, json={"url": url, "label": _label(), **fields}
    )
    assert created.status_code == 201, created.text
    return created.json()


async def _fetch(client, headers, feed: dict) -> dict:
    fetched = await client.post(f"/api/admin/site/feeds/{feed['id']}/fetch", headers=headers)
    assert fetched.status_code == 200, fetched.text
    return fetched.json()


async def _items(client, feed_id: int, **params) -> dict:
    answer = await client.get("/api/site/feed-items", params={"feed_id": feed_id, **params})
    assert answer.status_code == 200, answer.text
    return answer.json()


async def _remove(client, headers, *feeds_: dict) -> None:
    for feed in feeds_:
        await client.delete(f"/api/admin/site/feeds/{feed['id']}", headers=headers)


class TestKeepingFeeds:
    """R-5: editorial names the feeds; the site keeps them in order."""

    async def test_an_editor_adds_relabels_orders_and_removes_a_feed(self, client, caplog, sites):
        """R-5: a feed is an address, a label, its place; a new one has never been fetched."""
        headers = await editor(client, caplog)
        feed = await _add(client, headers, "https://mycr.de/feed/?a", position=2)
        assert feed["fetched_at"] is None and feed["error"] is None
        assert feed["item_count"] == 0

        changed = await client.patch(
            f"/api/admin/site/feeds/{feed['id']}",
            headers=headers,
            json={"label": "MYCR", "position": 1},
        )
        assert changed.status_code == 200, changed.text
        assert (changed.json()["label"], changed.json()["position"]) == ("MYCR", 1)
        listed = (await client.get("/api/admin/site/feeds", headers=headers)).json()
        assert feed["id"] in [f["id"] for f in listed]
        sources = (await client.get("/api/site/feeds")).json()
        assert {"id": feed["id"], "label": "MYCR", "club": None} in sources

        await _fetch(client, headers, feed)
        removed = await client.delete(f"/api/admin/site/feeds/{feed['id']}", headers=headers)
        assert removed.status_code == 204
        async with SessionLocal() as session:
            left = await session.scalar(
                select(func.count()).select_from(FeedItem).where(FeedItem.feed_id == feed["id"])
            )
        assert left == 0, "its headlines go with it"
        assert (await _items(client, feed["id"]))["total"] == 0

    async def test_a_feed_may_belong_to_a_club(self, client, caplog, sites):
        """R-5: optionally the club whose news it is — named in the list of sources."""
        headers = await editor(client, caplog)
        clubs = (await client.get("/api/clubs", params={"limit": 1})).json()["items"]
        feed = await _add(client, headers, "https://mycr.de/feed/?club", club_id=clubs[0]["id"])
        assert feed["club"]["id"] == clubs[0]["id"]
        unknown = await client.post(
            "/api/admin/site/feeds",
            headers=headers,
            json={"url": "https://mycr.de/feed/?x", "label": "X", "club_id": 999999},
        )
        assert unknown.status_code == 404 and unknown.json()["type"].endswith("/club-not-found")
        await _remove(client, headers, feed)

    async def test_a_refusal_is_worded(self, client, caplog, sites):
        """R-5: no web address, a feed the site has, an unknown feed — each a code."""
        headers = await editor(client, caplog)
        for url in ("ftp://mycr.de/feed/", "mycr.de/feed", "javascript:alert(1)"):
            refused = await client.post(
                "/api/admin/site/feeds", headers=headers, json={"url": url, "label": "X"}
            )
            assert refused.status_code == 422, (url, refused.text)
            assert refused.json()["type"].endswith("/feed-url-invalid"), url
        feed = await _add(client, headers, "https://mycr.de/feed/?taken")
        taken = await client.post(
            "/api/admin/site/feeds",
            headers=headers,
            json={"url": "https://mycr.de/feed/?taken", "label": "again"},
        )
        assert taken.status_code == 409 and taken.json()["type"].endswith("/feed-url-taken")
        missing = await client.patch(
            "/api/admin/site/feeds/999999", headers=headers, json={"label": "X"}
        )
        assert missing.status_code == 404 and missing.json()["type"].endswith("/feed-not-found")
        await _remove(client, headers, feed)


class TestFetching:
    """R-5: the site fetches each feed and keeps its newest headlines, linking out."""

    async def test_a_fetch_stores_the_headlines_and_a_second_adds_nothing_twice(
        self, client, caplog, sites
    ):
        """R-5: title, date, short summary, link — and a re-fetch finds them again."""
        headers = await editor(client, caplog)
        feed = await _add(client, headers, "https://rostocker-regatta-verein.de/feed/")
        status = await _fetch(client, headers, feed)
        assert status["error"] is None and status["fetched_at"] is not None
        # Six items in the recording, one of them twice under its GUID.
        assert status["item_count"] == 5

        status = await _fetch(client, headers, feed)
        assert status["item_count"] == 5, "nothing is kept twice"
        items = (await _items(client, feed["id"]))["items"]
        assert len(items) == 5
        first = items[0]
        assert set(first) == {"id", "title", "link", "summary", "published_at", "source"}
        assert first["link"].startswith("https://rostocker-regatta-verein.de/")
        assert first["source"] == {"id": feed["id"], "label": feed["label"]}
        # The request names the site, never a person.
        agent = sites.asked[-1].headers["user-agent"]
        assert "@" not in agent and "feed" in agent.lower()
        await _remove(client, headers, feed)

    async def test_a_redirect_is_followed_and_atom_is_read(self, client, caplog, sites):
        """R-5: Ghost's `/feed/` leads to `/rss/`; WordPress's Atom feed reads as its RSS."""
        headers = await editor(client, caplog)
        ghost = await _add(client, headers, "https://www.rsc92.de/feed/")
        atom = await _add(client, headers, "https://mycr.de/feed/atom/")
        assert (await _fetch(client, headers, ghost))["item_count"] == 15
        assert (await _fetch(client, headers, atom))["item_count"] == 10
        summary = (await _items(client, ghost["id"]))["items"][0]["summary"]
        assert "<" not in summary, "a summary is plain text, never markup"
        await _remove(client, headers, ghost, atom)

    async def test_the_newest_are_kept_and_older_ones_dropped(self, client, caplog, sites):
        """R-5: at most `ITEMS_PER_FEED` per feed — a newer headline pushes the oldest out."""
        headers = await editor(client, caplog)
        url = f"https://example.org/{uuid4().hex[:6]}/feed/"

        def document(newest: int) -> bytes:
            items = "".join(
                f"<item><title>Item {n}</title><link>https://example.org/{n}/</link>"
                f"<pubDate>{_rfc822(utcnow() - timedelta(days=100 - n))}</pubDate></item>"
                for n in range(newest - feeds.ITEMS_PER_FEED + 1, newest + 1)
            )
            return f'<rss version="2.0"><channel><title>P</title>{items}</channel></rss>'.encode()

        sites.extra[url] = document(30)
        feed = await _add(client, headers, url)
        assert (await _fetch(client, headers, feed))["item_count"] == feeds.ITEMS_PER_FEED
        sites.extra[url] = document(32)
        assert (await _fetch(client, headers, feed))["item_count"] == feeds.ITEMS_PER_FEED
        titles = [i["title"] for i in (await _items(client, feed["id"], limit=100))["items"]]
        assert titles[0] == "Item 32" and "Item 12" not in titles
        assert titles[-1] == "Item 13"
        await _remove(client, headers, feed)

    async def test_a_broken_feed_shows_its_error_and_keeps_its_headlines(
        self, client, caplog, sites
    ):
        """R-5, B-25: a failing feed keeps what it had; editorial reads why it failed."""
        headers = await editor(client, caplog)
        feed = await _add(client, headers, "https://asvw.de/feed/")
        assert (await _fetch(client, headers, feed))["item_count"] == 10

        sites.broken.add("https://asvw.de/feed/")
        status = await _fetch(client, headers, feed)
        assert status["error"] == "unreachable"
        assert "500" in status["error_detail"]
        assert status["item_count"] == 10
        assert (await _items(client, feed["id"]))["total"] == 10, "the page keeps showing them"

        sites.broken.clear()
        assert (await _fetch(client, headers, feed))["error"] is None, "a good fetch clears it"
        await _remove(client, headers, feed)

    @pytest.mark.parametrize(
        ("url", "code"),
        [
            ("https://intranet.example.com/feed/", "not-public"),
            ("https://example.org/missing/feed/", "unreachable"),
            ("https://example.org/page/", "not-a-feed"),
        ],
    )
    async def test_each_failure_has_its_reason(self, client, caplog, sites, url, code):
        """R-5: not on the public internet, unreachable, not a feed — each its own code."""
        headers = await editor(client, caplog)
        sites.extra["https://example.org/page/"] = b"<!DOCTYPE html><html><body>Hi</body></html>"
        feed = await _add(client, headers, url)
        status = await _fetch(client, headers, feed)
        assert status["error"] == code
        assert status["fetched_at"] is not None
        await _remove(client, headers, feed)

    async def test_too_large_a_feed_is_refused(self, client, caplog, sites, monkeypatch):
        """R-5: a size limit, as for a picture from a web address."""
        monkeypatch.setattr(feeds, "MAX_BYTES", 1000)
        headers = await editor(client, caplog)
        feed = await _add(client, headers, "https://www.rsc92.de/rss/")
        assert (await _fetch(client, headers, feed))["error"] == "too-large"
        await _remove(client, headers, feed)

    async def test_the_hourly_poll_fetches_what_is_due(self, client, caplog, sites):
        """R-5: the server's own round fetches a feed never fetched or fetched an hour
        ago, and leaves one fetched a minute ago alone."""
        headers = await editor(client, caplog)
        due = await _add(client, headers, "https://mycr.de/feed/")
        fresh = await _add(client, headers, "https://asvw.de/feed/")
        async with SessionLocal() as session:
            (await session.get(Feed, fresh["id"])).fetched_at = utcnow() - timedelta(minutes=1)
            await session.commit()

        await feeds.poll_once(SessionLocal, every=timedelta(hours=1))

        listed = {
            f["id"]: f for f in (await client.get("/api/admin/site/feeds", headers=headers)).json()
        }
        assert listed[due["id"]]["item_count"] == 10
        assert listed[fresh["id"]]["item_count"] == 0, "fetched a minute ago: not due"
        await _remove(client, headers, due, fresh)


class TestReading:
    """B-25: a visitor reads the gathered headlines, newest first, each leading out."""

    async def test_the_list_is_newest_first_and_narrowed_by_source(self, client, caplog, sites):
        """B-25: two feeds' headlines merged by date; a source asked of the server."""
        headers = await editor(client, caplog)
        mycr = await _add(client, headers, "https://mycr.de/feed/?read")
        rrv = await _add(client, headers, "https://rostocker-regatta-verein.de/feed/?read")
        sites.extra["https://mycr.de/feed/?read"] = (
            FIXTURES / RECORDED["https://mycr.de/feed/"]
        ).read_bytes()
        sites.extra["https://rostocker-regatta-verein.de/feed/?read"] = (
            FIXTURES / RECORDED["https://rostocker-regatta-verein.de/feed/"]
        ).read_bytes()
        await _fetch(client, headers, mycr)
        await _fetch(client, headers, rrv)

        everything = (await client.get("/api/site/feed-items", params={"limit": 100})).json()
        mine = [i for i in everything["items"] if i["source"]["id"] in (mycr["id"], rrv["id"])]
        assert len(mine) == 15
        dates = [i["published_at"] for i in everything["items"]]
        assert dates == sorted(dates, reverse=True), "newest first"
        assert {i["source"]["label"] for i in mine} == {mycr["label"], rrv["label"]}

        only = await _items(client, mycr["id"], limit=100)
        assert only["total"] == 10
        assert {i["source"]["id"] for i in only["items"]} == {mycr["id"]}
        page = await _items(client, mycr["id"], limit=3, offset=3)
        assert [i["id"] for i in page["items"]] == [i["id"] for i in only["items"][3:6]]
        await _remove(client, headers, mycr, rrv)

    async def test_a_page_shows_the_gathered_news_when_editorial_says_so(
        self, client, caplog, sites
    ):
        """R-5, B-25: the page that lists them is the site's choice — any page, marked."""
        headers = await editor(client, caplog)
        page = await _page(client, headers, title="Vereinsleben", slug=_slug(), published=True)
        assert page["shows_feeds"] is False
        marked = await client.patch(
            f"/api/admin/site/pages/{page['id']}", headers=headers, json={"shows_feeds": True}
        )
        assert marked.status_code == 200 and marked.json()["shows_feeds"] is True
        public = (await client.get(f"/api/site/pages/{page['slug']}")).json()
        assert public["shows_feeds"] is True
        summary = next(
            p for p in (await client.get("/api/site/pages")).json() if p["id"] == page["id"]
        )
        assert summary["shows_feeds"] is True, "the home's chapter knows it too"
        await client.delete(f"/api/admin/site/pages/{page['id']}", headers=headers)
