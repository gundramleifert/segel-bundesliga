"""Story B-28: a shared page names itself — an article's preview tags for readers that run
no JavaScript, and ``/sitemap.xml`` for search engines; published data only."""

from __future__ import annotations

from uuid import uuid4

from app.config import settings
from tests.stories.test_posts import editor, league_id, photo


async def _post(client, headers, **fields) -> dict:
    answer = await client.post("/api/admin/posts", headers=headers, json=fields)
    assert answer.status_code == 201, answer.text
    return answer.json()


async def _head(client, path: str) -> str:
    answer = await client.get("/api/share/head", params={"path": path})
    assert answer.status_code == 200, answer.text
    assert answer.headers["content-type"].startswith("text/html")
    return answer.text


class TestPreview:
    async def test_an_article_carries_its_title_lead_picture_and_address(self, client, caplog):
        """B-28: title, description, og:* with the picture in a kept WebP size and the
        article's own address."""
        headers = await editor(client, caplog, "share-editor@example.com")
        item = (
            await client.post(
                "/api/admin/media",
                headers=headers,
                files={"file": ("start.jpg", photo((2000, 1000)), "image/jpeg")},
                data={"alt": "The start"},
            )
        ).json()
        tag = uuid4().hex[:8]
        post = await _post(
            client,
            headers,
            title=f"Kiel decides {tag}",
            teaser="The last act & the title",
            body="<p>Text</p>",
            photo_url=item["url"],
            league_ids=[await league_id(client, "1-liga")],
            published=True,
        )
        site = settings.site_url.rstrip("/")
        head = await _head(client, f"/1-liga/news/{post['slug']}")
        assert f"<title>Kiel decides {tag} – {settings.mail_from_name}</title>" in head
        assert f'<meta property="og:title" content="Kiel decides {tag}" />' in head
        assert '<meta name="description" content="The last act &amp; the title" />' in head
        assert f'<meta property="og:url" content="{site}/1-liga/news/{post["slug"]}" />' in head
        name = item["url"].removeprefix("/api/media/").split(".")[0]
        assert f'content="{site}/api/media/{name}-1600.webp"' in head
        assert '<meta property="og:image:width" content="1600" />' in head

    async def test_a_release_is_at_its_press_address_and_its_text_is_the_description(
        self, client, caplog
    ):
        """B-28, L.3: a release without a lead is described by its text, its address the
        press centre's."""
        headers = await editor(client, caplog, "share-press@example.com")
        post = await _post(
            client,
            headers,
            kind="press",
            title=f"Release {uuid4().hex[:8]}",
            body="<p>First <strong>words</strong> of it.</p>" + "<p>More text.</p>" * 60,
            league_ids=[await league_id(client, "1-liga")],
            published=True,
        )
        head = await _head(client, f"/1-liga/press/{post['slug']}")
        assert f'/1-liga/press/{post["slug"]}" />' in head
        description = head.split('<meta name="description" content="', 1)[1].split('"', 1)[0]
        assert description.startswith("First words of it.")
        assert description.endswith("…") and len(description) <= 200
        assert "og:image" not in head, "no picture, none stands in"

    async def test_a_draft_an_unknown_slug_and_another_path_get_nothing(self, client, caplog):
        """B-28: published only; an empty answer, never an error, since it is included as
        it is."""
        headers = await editor(client, caplog, "share-draft@example.com")
        draft = await _post(client, headers, title=f"Draft {uuid4().hex[:8]}")
        assert await _head(client, f"/news/{draft['slug']}") == ""
        assert await _head(client, "/news/no-such-post") == ""
        assert await _head(client, "/1-liga/standings") == ""

    async def test_an_editors_braces_stay_words(self, client, caplog):
        """B-28: Caddy's template engine reads the included tags — a title with ``{{`` is
        escaped, never run."""
        headers = await editor(client, caplog, "share-braces@example.com")
        post = await _post(
            client, headers, title=f"{{{{ .Req.Header }}}} {uuid4().hex[:6]}", published=True
        )
        head = await _head(client, f"/news/{post['slug']}")
        assert "{" not in head and "}" not in head
        assert "&#123;&#123; .Req.Header &#125;&#125;" in head


class TestSitemap:
    async def test_it_lists_the_public_pages_and_no_draft(self, client, caplog):
        """B-28: the leagues' pages, their years, the published posts at their own
        addresses; a draft never."""
        headers = await editor(client, caplog, "share-sitemap@example.com")
        tag = uuid4().hex[:8]
        draft = await _post(client, headers, title=f"Hidden {tag}")
        release = await _post(
            client,
            headers,
            kind="press",
            title=f"Listed {tag}",
            league_ids=[await league_id(client, "1-liga")],
            published=True,
        )
        answer = await client.get("/sitemap.xml")
        assert answer.status_code == 200, answer.text
        assert answer.headers["content-type"].startswith("application/xml")
        text = answer.text
        site = settings.site_url.rstrip("/")
        assert text.startswith('<?xml version="1.0" encoding="UTF-8"?>')
        for wanted in (
            f"<loc>{site}/</loc>",
            f"<loc>{site}/1-liga</loc>",
            f"<loc>{site}/1-liga/standings</loc>",
            f"<loc>{site}/1-liga/press/{release['slug']}</loc>",
            f"<loc>{site}/legal-notice</loc>",
        ):
            assert wanted in text, wanted
        assert draft["slug"] not in text
