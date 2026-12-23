"""Story B-26: ``/llms.txt`` — what the site is and where to look, for an AI assistant,
generated from the published data (llmstxt.org)."""

from __future__ import annotations

from uuid import uuid4

from app import mcp
from app.config import settings
from tests.stories.test_create_event import admin


class TestLlmsTxt:
    async def test_it_names_the_site_its_leagues_news_and_the_mcp_endpoint(self, client):
        """B-26: the llmstxt.org shape — the site's name, a summary, sections of links — with
        the published leagues' pages, news, the legal pages, the MCP endpoint and SAP's
        credit (the seed's Junioren-Liga came from SAP)."""
        answer = await client.get("/llms.txt")
        assert answer.status_code == 200, answer.text
        assert answer.headers["content-type"].startswith("text/plain")
        text = answer.text
        lines = text.splitlines()
        assert lines[0] == f"# {settings.mail_from_name}"
        assert any(line.startswith("> ") for line in lines[1:4])
        site = settings.site_url
        for wanted in (
            "## Leagues",
            f"]({site}/1-liga)",
            f"({site}/1-liga/standings)",
            "## News",
            f"({site}/legal-notice)",
            f"({site}/privacy)",
            "## For AI assistants",
            f"({site}{mcp.PATH})",
            mcp.SAP_CREDIT.split(" — ")[0],
        ):
            assert wanted in text, wanted

    async def test_it_names_nothing_unpublished(self, client, caplog):
        """B-26: a draft post and an unpublished series stay out of it."""
        office = await admin(client, caplog, f"llms-{uuid4().hex[:6]}@example.com")
        tag = uuid4().hex[:8]
        post = await client.post(
            "/api/admin/posts", headers=office, json={"title": f"Draft {tag}", "body": "<p>x</p>"}
        )
        assert post.status_code == 201, post.text
        series = await client.post(
            "/api/admin/series", headers=office, json={"name": f"Hidden {tag}", "year": 2027}
        )
        assert series.status_code == 201, series.text

        text = (await client.get("/llms.txt")).text
        assert tag not in text

    async def test_the_mcp_endpoint_only_while_it_is_switched_on(self, client, monkeypatch):
        """B-26: with `mcp` off (`SBL_FEATURES` without it) the endpoint is not named —
        the text claims only what the site does; SAP's credit stays."""
        monkeypatch.setattr(settings, "features", "payments")
        text = (await client.get("/llms.txt")).text
        assert mcp.PATH not in text
        assert "MCP" not in text
        assert mcp.SAP_CREDIT.split(" — ")[0] in text
