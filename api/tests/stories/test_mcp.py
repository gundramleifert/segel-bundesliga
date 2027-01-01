"""Stories S-11, B-26: the MCP endpoint — an AI assistant acting with the rights of the
person whose access token it holds, or reading the public site without one (issue #97).

The endpoint is spoken to as a client does: JSON-RPC messages posted to ``/api/mcp``.
"""

from __future__ import annotations

import asyncio
import json
import re
from contextlib import AsyncExitStack
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select, update

from app import mcp
from app.db import SessionLocal
from app.main import app, mcp_endpoints
from app.mcp_areas import area_keys, area_operations, area_target
from app.models import AuditLog, Club, PersonalToken, TokenScope
from app.models.auth import Role
from app.models.base import utcnow
from app.services import personal_tokens, token_scope
from tests.architecture.test_access import OPEN
from tests.stories.test_create_event import admin
from tests.stories.test_login_and_roles import login_as, make_user
from tests.stories.test_registration import auth_headers

HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


@pytest.fixture(scope="session")
async def endpoint():
    """The endpoints' session managers, running for the whole run — each starts only once,
    and all are entered and left in one task of their own (anyio's cancel scopes insist)."""
    stop = asyncio.Event()
    started = asyncio.Event()

    async def run():
        async with AsyncExitStack() as stack:
            for endpoint in mcp_endpoints.values():
                await stack.enter_async_context(mcp.running(endpoint))
            started.set()
            await stop.wait()

    task = asyncio.create_task(run())
    await started.wait()
    yield
    stop.set()
    await task


async def rpc(
    client,
    method: str,
    params: dict | None = None,
    token: str | None = None,
    area: str | None = None,
):
    headers = HEADERS | ({"Authorization": f"Bearer {token}"} if token else {})
    message = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    return await client.post(mcp.path_of(area), headers=headers, json=message)


async def tools(client, token: str | None = None, area: str | None = None) -> list[str]:
    answer = await rpc(client, "tools/list", token=token, area=area)
    assert answer.status_code == 200, answer.text
    return [tool["name"] for tool in answer.json()["result"]["tools"]]


async def call(
    client,
    name: str,
    arguments: dict | None = None,
    token: str | None = None,
    area: str | None = None,
):
    """A tool's result — ``isError`` set when it was refused — or the JSON-RPC error."""
    answer = await rpc(
        client, "tools/call", {"name": name, "arguments": arguments or {}}, token=token, area=area
    )
    assert answer.status_code == 200, answer.text
    body = answer.json()
    return body.get("result") or {"isError": True, "error": body["error"]}


def text(result: dict) -> str:
    return json.dumps(result, ensure_ascii=False)


async def token_of(
    client, headers, scope: TokenScope = TokenScope.READ_WRITE, areas: list[str] | None = None
) -> str:
    made = await client.post(
        "/api/me/tokens",
        headers=headers,
        json={
            "name": "Claude",
            "scope": scope.value,
            "expires_on": str(utcnow().date() + timedelta(days=30)),
            **({"areas": areas} if areas is not None else {}),
        },
    )
    assert made.status_code == 201, made.text
    return made.json()["token"]


async def signed_in(client, caplog, *roles: str) -> dict[str, str]:
    email = f"mcp-{uuid4().hex[:8]}@example.com"
    await make_user(email, *roles)
    return auth_headers(await login_as(client, email, caplog))


class TestAccessTokens:
    """S-11: my tokens — made, listed and revoked by me; the secret shown once."""

    async def test_a_token_is_shown_once_listed_by_its_beginning_and_revoked(self, client, caplog):
        """S-11: the answer to making a token carries it once; the list shows its name,
        scope, expiry and first characters, never the token; revoking deletes it."""
        me = await signed_in(client, caplog)
        made = await client.post(
            "/api/me/tokens",
            headers=me,
            json={"name": "Claude Code", "scope": "read", "expires_on": str(utcnow().date())},
        )
        assert made.status_code == 201, made.text
        token = made.json()["token"]
        assert token.startswith("pat_") and token.startswith(made.json()["prefix"])

        listed = (await client.get("/api/me/tokens", headers=me)).json()
        assert [(t["name"], t["scope"], t["expired"]) for t in listed] == [
            ("Claude Code", "read", False)
        ]
        assert token not in json.dumps(listed)
        async with SessionLocal() as session:
            stored = await session.get(PersonalToken, listed[0]["id"])
            assert stored.token_hash != token and token not in stored.token_hash

        other = await signed_in(client, caplog)
        assert (await client.get("/api/me/tokens", headers=other)).json() == []
        url = f"/api/me/tokens/{listed[0]['id']}"
        assert (await client.delete(url, headers=other)).status_code == 404
        assert (await client.delete(url, headers=me)).status_code == 204
        assert (await client.get("/api/me/tokens", headers=me)).json() == []

    async def test_an_expiry_lies_ahead_and_within_a_year(self, client, caplog):
        """S-11: a token runs out on its expiry date, at most a year ahead."""
        me = await signed_in(client, caplog)
        today = utcnow().date()
        for day, code in (
            (today - timedelta(days=1), "token-expiry-past"),
            (today + timedelta(days=400), "token-expiry-too-far"),
        ):
            refused = await client.post(
                "/api/me/tokens",
                headers=me,
                json={"name": "x", "scope": "read_write", "expires_on": str(day)},
            )
            assert refused.status_code == 422 and refused.json()["type"] == f"/errors/{code}"

    async def test_a_token_is_no_session_on_the_rest_api(self, client, caplog):
        """S-11, decided 2026-12-23: a token works on the MCP endpoint only."""
        token = await token_of(client, await signed_in(client, caplog))
        answer = await client.get("/api/auth/me", headers=auth_headers(token))
        assert answer.status_code == 401

    async def test_revoked_or_expired_is_refused_at_the_next_call(self, client, caplog, endpoint):
        """S-11: the token is looked up on every call — revoked or expired, the next one is
        refused before anything runs."""
        me = await signed_in(client, caplog)
        token = await token_of(client, me)
        assert "my_contexts" in await tools(client, token)

        async with SessionLocal() as session:
            await session.execute(
                update(PersonalToken)
                .where(PersonalToken.token_hash == personal_tokens.digest(token))
                .values(expires_at=utcnow() - timedelta(seconds=1))
            )
            await session.commit()
        assert (await rpc(client, "tools/list", token=token)).status_code == 401

        token = await token_of(client, me)
        listed = (await client.get("/api/me/tokens", headers=me)).json()
        await client.delete(f"/api/me/tokens/{listed[0]['id']}", headers=me)
        refused = await rpc(client, "tools/list", token=token)
        assert refused.status_code == 401 and refused.json()["type"] == "/errors/token-invalid"


class TestMcpWithMyRights:
    """S-11: every tool is the real route, called as the token's person."""

    async def test_a_tool_acts_with_my_rights_and_is_refused_where_i_am(
        self, client, caplog, endpoint
    ):
        """S-11: the site's admin's token creates an event; a person without rights is
        refused with the route's own Problem."""
        office = await token_of(
            client, await admin(client, caplog, f"mcp-office-{uuid4().hex[:6]}@example.com")
        )
        body = {
            "title": "Assistant's act",
            "starts_on": "2027-05-01",
            "team_count": 6,
            "flight_count": 3,
        }
        created = await call(client, "create_event", body, token=office)
        assert not created.get("isError"), text(created)
        assert created["structuredContent"]["title"] == "Assistant's act"

        nobody = await token_of(client, await signed_in(client, caplog))
        refused = await call(client, "create_event", body, token=nobody)
        assert refused["isError"] and "403" in text(refused) and "forbidden" in text(refused)

    async def test_a_write_through_mcp_is_marked_in_the_audit_log(self, client, caplog, endpoint):
        """S-11: an operation reached through call_operation writes its audit row as
        "<address> via MCP"."""
        email = f"mcp-granter-{uuid4().hex[:6]}@example.com"
        office = await token_of(client, await admin(client, caplog, email))
        target = f"mcp-editor-{uuid4().hex[:6]}@example.com"
        await make_user(target)
        granted = await call(
            client,
            mcp.CALL,
            {
                "name": "write_tuple",
                "arguments": {"user": target, "relation": "editor", "object": "site"},
            },
            token=office,
        )
        assert not granted.get("isError"), text(granted)
        async with SessionLocal() as session:
            actors = (
                await session.execute(
                    select(AuditLog.actor)
                    .where(AuditLog.action == "grant")
                    .order_by(AuditLog.id.desc())
                    .limit(1)
                )
            ).scalar_one()
        assert actors == f"{email} via MCP"

    async def test_a_read_token_reads_and_is_refused_every_write(self, client, caplog, endpoint):
        """S-11: an r token sees only reading tools, finds only reading operations, and
        every writing one is refused — by the MCP layer, and by the route itself."""
        headers = await admin(client, caplog, f"mcp-reader-{uuid4().hex[:6]}@example.com")
        reader = await token_of(client, headers, TokenScope.READ)
        listed = await tools(client, reader)
        assert "list_all_events" in listed and "create_event" not in listed
        assert set(mcp.GENERIC_TOOLS) <= set(listed)

        refused = await call(client, "create_event", {"title": "x"}, token=reader)
        assert refused["isError"]
        through = await call(
            client, mcp.CALL, {"name": "write_tuple", "arguments": {}}, token=reader
        )
        assert through["isError"]
        found = await call(client, mcp.FIND, {"query": "write tuple grant"}, token=reader)
        assert "write_tuple" not in text(found)
        assert "read_tuples" in text(
            await call(client, mcp.FIND, {"query": "read tuples who holds"}, token=reader)
        )
        assert not (
            await call(
                client,
                mcp.CALL,
                {"name": "read_tuples", "arguments": {"object": "site"}},
                token=reader,
            )
        ).get("isError")

        # Should a writing call get through, the route refuses the forwarded session.
        async with SessionLocal() as session:
            holder = await personal_tokens.valid(session, token=reader)
        forwarded = auth_headers(personal_tokens.forwarded_session(holder))
        answer = await client.post("/api/admin/posts", headers=forwarded, json={"title": "x"})
        assert answer.status_code == 403 and answer.json()["type"] == "/errors/token-read-only"
        assert (await client.get("/api/auth/me", headers=forwarded)).status_code == 200

    async def test_describe_answers_an_operation_s_whole_input(self, client, caplog, endpoint):
        """S-11: describe_operation gives the full input schema of an operation."""
        token = await token_of(client, await signed_in(client, caplog))
        described = await call(client, mcp.DESCRIBE, {"name": "set_squad"}, token=token)
        assert "members" in text(described) and "person_id" in text(described)


#: The exclusions as Story S-11 names them (decided by the owner 2026-12-23) — the ratchet:
#: ``app/mcp.py::EXCLUDED`` is held to exactly this, so an operation is neither dropped
#: from MCP nor let in without the story changing first.
DOCUMENTED_EXCLUDED_PATHS = {"/api/dev"}
DOCUMENTED_EXCLUSIONS = {
    # deleting my account; my own declarations
    "delete_my_account",
    "accept_my_confidentiality",
    "accept_club_dpa",
    # how I sign in; my tokens
    "set_my_password",
    "remove_my_password",
    "list_my_tokens",
    "create_my_token",
    "revoke_my_token",
    "get_oauth_request",
    "decide_oauth_request",
    # money: the SEPA file, the GiroCode, marking paid
    "create_payment_run",
    "download_payment_run_sepa",
    "get_claim_girocode",
    "settle_payment_run",
    "pay_claim",
    "unpay_claim",
    # signing in, and the service routes
    "providers",
    "register_account",
    "email_request",
    "email_verify",
    "oidc_login",
    "password_login",
    "index",
    "health",
    "get_llms_txt",
    "get_share_head",
    "get_sitemap",
    "get_security_txt",
    "get_manifest",
}


class TestWhatIsReachable:
    """S-11: every operation but the excluded ones; a few listed, the rest found."""

    def test_the_exclusions_are_the_documented_ones(self):
        """S-11: ``EXCLUDED_PATHS`` and ``EXCLUDED`` are exactly the story's lists, each
        entry with its reason; no id is listed that a path rule already covers."""
        assert set(mcp.EXCLUDED_PATHS) == DOCUMENTED_EXCLUDED_PATHS
        assert set(mcp.EXCLUDED) == DOCUMENTED_EXCLUSIONS
        assert all(r.strip() for r in (*mcp.EXCLUDED.values(), *mcp.EXCLUDED_PATHS.values()))
        under_a_path = {
            op["operationId"]
            for path, ops in app.openapi()["paths"].items()
            if mcp.excluded_path(path)
            for op in ops.values()
        }
        assert under_a_path and not (under_a_path & set(mcp.EXCLUDED))

    async def test_the_tools_are_the_operations_minus_exactly_the_excluded(self):
        """S-11: generated tools = OpenAPI operations − those under ``EXCLUDED_PATHS`` −
        ``EXCLUDED``, and every excluded one is an operation (a stale entry fails too)."""
        operations = {
            op["operationId"]
            for path, ops in app.openapi()["paths"].items()
            if not mcp.excluded_path(path)
            for op in ops.values()
        }
        whole = frozenset(mcp.reachable(app.openapi()))
        generated = {tool.name for tool in await mcp.operations(app, whole).list_tools()}
        assert set(mcp.EXCLUDED) <= operations, set(mcp.EXCLUDED) - operations
        assert generated == operations - set(mcp.EXCLUDED), (
            f"reachable, not an operation: {sorted(generated - operations)}; "
            f"an operation, not reachable: {sorted(operations - set(mcp.EXCLUDED) - generated)}"
        )

    async def test_a_token_holder_sees_the_named_list(self, client, caplog, endpoint):
        """S-11: an rw token lists ``DIRECT_TOOLS`` and the three generic tools — nothing
        else; an r token their reading part."""
        headers = await signed_in(client, caplog)
        assert set(await tools(client, await token_of(client, headers))) == set(
            mcp.DIRECT_TOOLS
        ) | set(mcp.GENERIC_TOOLS)
        writing = {
            "create_event",
            "update_event",
            "publish_announcement",
            "create_post",
            "update_post",
            "set_squad",
            "set_crew",
            "put_race_result",
            "invite_judges",
        }
        assert set(await tools(client, await token_of(client, headers, TokenScope.READ))) == (
            set(mcp.DIRECT_TOOLS) - writing
        ) | set(mcp.GENERIC_TOOLS)

    async def test_find_reaches_an_operation_that_is_not_listed(self, client, caplog, endpoint):
        """S-11: my documents' routes are not listed, yet found and called."""
        token = await token_of(client, await signed_in(client, caplog))
        found = await call(client, mcp.FIND, {"query": "my documents"}, token=token)
        assert "list_my_documents" in text(found)
        mine = await call(
            client, mcp.CALL, {"name": "list_my_documents", "arguments": {}}, token=token
        )
        assert not mine.get("isError"), text(mine)
        excluded = await call(
            client, mcp.CALL, {"name": "delete_my_account", "arguments": {}}, token=token
        )
        assert excluded["isError"]


class TestAreas:
    """S-11: one endpoint per area of the site, the areas written once in workspace.json."""

    def test_every_reachable_operation_is_in_an_area(self):
        """S-11: the areas are ``workspace.json``'s, in its order, and together they hold
        every reachable operation — the whole set stays OpenAPI − ``EXCLUDED``."""
        spec = app.openapi()
        whole = mcp.reachable(spec)
        areas = area_operations(spec, whole)
        assert (
            tuple(areas)
            == area_keys()
            == ("office", "club", "event", "race", "jury", "editorial", "me")
        )
        assert set().union(*areas.values()) == whole, whole - set().union(*areas.values())
        assert set(mcp_endpoints) == {None, *area_keys()}

    def test_each_area_holds_what_the_declaration_says(self):
        """S-11: a section's route lands in its area (``sections``), a prefix brings what is
        under it (``paths``), and nothing strays into an area that does not name it."""
        areas = area_operations(app.openapi(), mcp.reachable(app.openapi()))
        assert {"put_race_result", "get_admin_races", "start_race"} <= areas["race"]
        assert {"create_post", "fetch_media", "list_posts"} <= areas["editorial"]
        assert {"set_squad", "list_club_people", "set_crew"} <= areas["club"]
        assert {"my_waivers", "get_my_jury", "list_my_claims"} <= areas["me"]
        assert {"invite_judges", "approve_judge"} <= areas["jury"]
        assert {"create_event", "pairing_from_catalog", "set_participants"} <= areas["event"]
        assert {"write_tuple", "list_users", "create_club"} <= areas["office"]
        assert "create_post" not in areas["race"] and "put_race_result" not in areas["editorial"]
        assert "set_squad" not in areas["me"] and "write_tuple" not in areas["club"]

    def test_my_space_holds_my_claims_not_deciding_others(self):
        """S-11: *Me* starts, changes, submits and withdraws my own claims; approving,
        rejecting and the claims waiting for a decision are where the deciders work."""
        areas = area_operations(app.openapi(), mcp.reachable(app.openapi()))
        mine = {"create_claim", "update_claim", "add_claim_item", "submit_claim", "withdraw_claim"}
        deciding = {"approve_claim", "reject_claim", "list_pending_claims"}
        assert mine <= areas["me"], mine - areas["me"]
        assert not deciding & areas["me"], deciding & areas["me"]
        assert deciding <= areas["club"] and deciding <= areas["event"]

    async def test_an_area_lists_all_its_operations_and_nothing_else(
        self, client, caplog, endpoint
    ):
        """S-11: an area's endpoint lists every one of its operations as a tool, and no
        generic tool (decided 2026-12-30); a read token the reading ones."""
        headers = await signed_in(client, caplog)
        token = await token_of(client, headers)
        reader = await token_of(client, headers, TokenScope.READ)
        spec = app.openapi()
        areas = area_operations(spec, mcp.reachable(spec))
        reading = {
            op["operationId"]
            for ops in spec["paths"].values()
            for method, op in ops.items()
            if method.upper() in {"GET", "HEAD", "OPTIONS"}
        }
        for area, only in areas.items():
            assert set(await tools(client, token, area)) == only, area
            assert set(await tools(client, reader, area)) == only & reading, area

    async def test_a_token_limited_to_areas_is_refused_elsewhere(self, client, caplog, endpoint):
        """S-11: a token made for the race area works there; on another area, and on the
        whole set, it is refused (403 ``token-area-refused``)."""
        headers = await signed_in(client, caplog)
        token = await token_of(client, headers, areas=["race"])
        assert "put_race_result" in await tools(client, token, "race")
        for area in ("editorial", None):
            refused = await rpc(client, "tools/list", token=token, area=area)
            assert refused.status_code == 403, refused.text
            assert refused.json()["type"] == "/errors/token-area-refused"
        listed = (await client.get("/api/me/tokens", headers=headers)).json()
        assert listed[0]["areas"] == ["race"]

    async def test_an_unknown_area_is_refused_when_the_token_is_made(self, client, caplog):
        """S-11: only the declared areas, and at least one."""
        headers = await signed_in(client, caplog)
        for areas in (["harbour"], []):
            made = await client.post(
                "/api/me/tokens",
                headers=headers,
                json={
                    "name": "x",
                    "scope": "read",
                    "expires_on": str(utcnow().date()),
                    "areas": areas,
                },
            )
            assert made.status_code == 422, made.text
            assert made.json()["type"] == "/errors/token-area-unknown"

    async def test_a_guest_on_an_area_is_asked_to_sign_in(self, client, endpoint):
        """S-11, B-26: an area is for a person — a guest gets a 401 there (so that an OAuth
        client signs in, ``test_mcp_oauth.py``); the public reading is ``/api/mcp``'s."""
        for area in area_keys():
            assert (await rpc(client, "tools/list", area=area)).status_code == 401, area


class TestToolAnnotations:
    """S-11: each tool says what it does to the site, from its HTTP method, in one place."""

    async def test_each_tool_is_annotated_by_its_method(self, client, caplog, endpoint):
        """S-11: GET reads, DELETE destroys, GET/PUT/PATCH/DELETE may be repeated, nothing
        reaches outside the site; the title is the operation's summary — on every area."""
        headers = await signed_in(client, caplog, "admin")
        token = await token_of(client, headers)
        spec = app.openapi()
        method_of = {
            op["operationId"]: (method.upper(), op.get("summary"))
            for ops in spec["paths"].values()
            for method, op in ops.items()
        }
        seen = 0
        for area in area_keys():
            answer = await rpc(client, "tools/list", token=token, area=area)
            for tool in answer.json()["result"]["tools"]:
                method, summary = method_of[tool["name"]]
                hints = tool.get("annotations") or {}
                assert hints.get("readOnlyHint") is (method == "GET"), tool["name"]
                assert hints.get("destructiveHint") is (method == "DELETE"), tool["name"]
                assert hints.get("idempotentHint") is (method != "POST"), tool["name"]
                assert hints.get("openWorldHint") is False, tool["name"]
                assert hints.get("title") == summary, tool["name"]
                seen += 1
        assert seen > 200

    def test_every_patch_is_one_that_sets_fields(self):
        """S-11: ``idempotentHint`` on a PATCH holds because a PATCH here sets the fields it
        is given, never appends or counts. A schema cannot show that, so each PATCH is read
        once and named here — a new one fails until someone has looked at it."""
        spec = app.openapi()
        patches = {
            op["operationId"]
            for ops in spec["paths"].values()
            for method, op in ops.items()
            if method == "patch"
        }
        assert patches == PATCHES_THAT_SET, patches ^ PATCHES_THAT_SET


async def event_named(client, headers, title: str, published: bool = True) -> int:
    made = await client.post(
        "/api/admin/events",
        headers=headers,
        json={
            "title": title,
            "starts_on": "2027-06-12",
            "team_count": 6,
            "flight_count": 3,
            "published": published,
        },
    )
    assert made.status_code == 201, made.text
    return made.json()["id"]


async def title_of(client, headers, event_id: int) -> str:
    return (await client.get(f"/api/admin/events/{event_id}", headers=headers)).json()["title"]


class TestNameCheck:
    """S-11 (decided by the owner 2026-12-30): a writing tool names the object it changes,
    and a name that is not the object's is refused before the route runs."""

    async def test_the_right_name_writes_a_wrong_one_changes_nothing(
        self, client, caplog, endpoint
    ):
        """S-11: ``update_event`` with the event's name (or a part of it, or its slug)
        writes; with another event's name it is refused with ``mcp-object-mismatch``,
        naming the event the id is, and the event is unchanged."""
        headers = await admin(client, caplog, f"mcp-names-{uuid4().hex[:6]}@example.com")
        token = await token_of(client, headers)
        tag = uuid4().hex[:4]
        warnemuende = await event_named(client, headers, f"Spieltag 3 · Warnemünde {tag}")
        kiel = await event_named(client, headers, f"Kiel {tag}")

        refused = await call(
            client,
            "update_event",
            {"event_id": kiel, "event": f"Warnemünde {tag}", "title": "Renamed"},
            token=token,
        )
        assert refused["isError"], text(refused)
        assert "409" in text(refused) and "mcp-object-mismatch" in text(refused)
        assert f"Kiel {tag}" in text(refused) and "do not change the name" in text(refused)
        assert await title_of(client, headers, kiel) == f"Kiel {tag}"

        for given in (
            f"spieltag 3 warnemuende {tag}",
            "Warnemünde",
            f"spieltag-3-warnemuende-{tag}",
        ):
            written = await call(
                client,
                "update_event",
                {"event_id": warnemuende, "event": given, "starts_on": "2027-06-13"},
                token=token,
            )
            assert not written.get("isError"), (given, text(written))

    async def test_the_name_is_required_and_an_unknown_id_is_the_route_s_404(
        self, client, caplog, endpoint
    ):
        """S-11: without the name nothing runs; an id that does not exist answers 404 as
        the route would."""
        headers = await admin(client, caplog, f"mcp-names-{uuid4().hex[:6]}@example.com")
        token = await token_of(client, headers)
        event_id = await event_named(client, headers, f"Nameless {uuid4().hex[:4]}")
        missing = await call(
            client, "update_event", {"event_id": event_id, "title": "Changed"}, token=token
        )
        assert missing["isError"] and "Missing required argument: event" in text(missing)
        assert (await title_of(client, headers, event_id)) != "Changed"
        unknown = await call(
            client,
            "update_event",
            {"event_id": 10**8, "event": "Anything", "title": "Changed"},
            token=token,
        )
        assert unknown["isError"] and "404" in text(unknown) and "event-not-found" in text(unknown)

    async def test_a_club_by_its_short_name_through_call_operation(
        self, client, caplog, endpoint, ids
    ):
        """S-11: the check holds for an operation called through ``call_operation`` too; a
        club is named by its name or its short name."""
        headers = await admin(client, caplog, f"mcp-names-{uuid4().hex[:6]}@example.com")
        token = await token_of(client, headers)
        clubs = (await client.get("/api/admin/clubs", headers=headers)).json()
        clubs = clubs["items"] if isinstance(clubs, dict) else clubs
        first, second = clubs[0], clubs[1]

        def update(club, name):
            arguments = {"club_id": club["id"], "club": name, "city": "Testhafen"}
            return call(
                client, mcp.CALL, {"name": "update_club", "arguments": arguments}, token=token
            )

        refused = await update(first, second["name"])
        assert refused["isError"] and "mcp-object-mismatch" in text(refused), text(refused)
        assert first["name"] in text(refused)
        written = await update(first, first["short_name"].lower())
        assert not written.get("isError"), text(written)

    async def test_the_name_of_what_i_may_not_read_is_not_told(self, client, caplog, endpoint):
        """S-11: the refusal names the object only where the person may read it — a draft
        event's title is not told to someone who is not its organizer."""
        office = await admin(client, caplog, f"mcp-names-{uuid4().hex[:6]}@example.com")
        secret = f"Secret draft {uuid4().hex[:4]}"
        draft = await event_named(client, office, secret, published=False)
        nobody = await token_of(client, await signed_in(client, caplog))
        refused = await call(
            client, "update_event", {"event_id": draft, "event": "Kiel", "title": "x"}, token=nobody
        )
        assert refused["isError"] and "mcp-object-mismatch" in text(refused), text(refused)
        assert secret not in text(refused)

    async def test_the_argument_is_in_the_schema_of_writing_tools_only(
        self, client, caplog, endpoint
    ):
        """S-11: a writing tool on an event lists ``event`` as required, described; a
        reading one has no such argument."""
        token = await token_of(client, await signed_in(client, caplog, "admin"))
        answer = await rpc(client, "tools/list", token=token, area="event")
        listed = {tool["name"]: tool for tool in answer.json()["result"]["tools"]}
        schema = listed["update_event"]["inputSchema"]
        assert "event" in schema["required"] and "event_id" in schema["required"]
        assert "checked against event_id" in schema["properties"]["event"]["description"]
        assert "event" not in listed["get_admin_event"]["inputSchema"].get("properties", {})

    async def test_every_writing_operation_with_an_object_id_has_the_argument(self):
        """S-11, the ratchet: derived from the OpenAPI document — every writing operation
        whose path carries a checked id has its argument, required; no other tool has one.
        So a new route gets the check without a line of its own."""
        spec = app.openapi()
        whole = frozenset(mcp.reachable(spec))
        tools = {tool.name: tool for tool in await mcp.operations(app, whole).list_tools()}
        seen = 0
        for path, ops in spec["paths"].items():
            in_path = re.findall(r"{(\w+)}", path)
            for method, op in ops.items():
                tool = tools.get(op["operationId"])
                if tool is None:
                    continue
                expected = {
                    mcp.CHECKED_PARAMS[p].argument: p
                    for p in in_path
                    if p in mcp.CHECKED_PARAMS and method.upper() != "GET"
                }
                properties = tool.parameters.get("properties", {})
                for argument, param in expected.items():
                    assert argument in tool.parameters.get("required", []), tool.name
                    described = properties[argument].get("description", "")
                    assert f"checked against {param}" in described, (tool.name, argument)
                for checked in mcp.CHECKED_PARAMS.values():
                    if checked.argument not in expected and checked.argument in properties:
                        described = properties[checked.argument].get("description") or ""
                        assert "checked against" not in described, tool.name
                seen += bool(expected)
        assert seen > 50

    def test_every_checked_parameter_reads_through_a_reading_route(self):
        """S-11: each checked id's name is told only through the person's own reading
        routes — each named one is a GET of exactly that id."""
        spec = app.openapi()
        gets = {
            op["operationId"]: path
            for path, ops in spec["paths"].items()
            for method, op in ops.items()
            if method == "get"
        }
        for param, checked in mcp.CHECKED_PARAMS.items():
            assert checked.readers, param
            for reader in checked.readers:
                assert re.findall(r"{(\w+)}", gets[reader]) == [param], reader

    def test_the_instructions_say_so(self):
        """S-11: the whole set's and each area's instructions tell an assistant to name the
        object."""
        assert "name" in mcp._INSTRUCTIONS and "id" in mcp._INSTRUCTIONS
        for area in (None, *area_keys()):
            assert "do not change the name" in mcp.instructions(area), area

    def test_each_area_says_what_it_is_for_and_where_to_start(self):
        """S-11: on connecting, an assistant is told what the area is for and which of its
        own tools to start with — every tool named is one the area lists; a narrowable
        area says how narrowing shows."""
        spec = app.openapi()
        areas = area_operations(spec, set(mcp.reachable(spec)))
        for area in area_keys():
            said = mcp.instructions(area)
            named = set(re.findall(r"\b[a-z]+(?:_[a-z]+)+\b", mcp._AREA_PURPOSE[area]))
            assert named and named <= areas[area], (area, named - areas[area])
            assert ("token-scope-outside" in said) == bool(area_target(area)), area


#: Every PATCH, read and found to set the fields it is given (2026-12-30).
PATCHES_THAT_SET = {
    "mark_feedback",
    "update_claim",
    "update_club",
    "update_club_page",
    "update_event",
    "update_many_media",
    "update_media",
    "update_my_person",
    "update_person",
    "update_post",
    "update_series",
}


class TestPublicMcp:
    """B-26: without a token, the public reading tools — nothing else."""

    async def test_a_guest_sees_the_public_tools_only(self, client, endpoint):
        """B-26: the anonymous list is exactly ``PUBLIC_TOOLS``; no generic tool; each
        backed by a route open to everyone (``test_access.py``)."""
        assert sorted(await tools(client)) == sorted(mcp.PUBLIC_TOOLS)
        routes = {
            op["operationId"]: f"{method.upper()} {path}"
            for path, ops in app.openapi()["paths"].items()
            for method, op in ops.items()
        }
        assert all(routes[name] in OPEN for name in mcp.PUBLIC_TOOLS)
        for name in (*mcp.GENERIC_TOOLS, "my_contexts", "list_all_events"):
            assert (await call(client, name, {}))["isError"], name

    async def test_a_guest_reads_published_data_only(self, client, caplog, endpoint, ids):
        """B-26: a published event is answered, a draft is a 404 as on the public page."""
        published = await call(client, "get_event", {"event_id": ids.event("dsbl-1-2026-act-1")})
        assert not published.get("isError"), text(published)
        office = await admin(client, caplog, f"mcp-drafter-{uuid4().hex[:6]}@example.com")
        draft = await client.post(
            "/api/admin/events",
            headers=office,
            json={"title": "Draft", "starts_on": "2027-06-01", "team_count": 6, "flight_count": 3},
        )
        assert draft.status_code == 201, draft.text
        hidden = await call(client, "get_event", {"event_id": draft.json()["id"]})
        assert hidden["isError"] and "404" in text(hidden)

    async def test_results_from_sap_are_credited(self, client, endpoint, ids):
        """B-26, B-21: an answer carrying SAP's results ends with the credit; one without
        does not."""
        juniors = await call(client, "get_series_table", {"series_id": ids.series("junioren-2026")})
        assert juniors["content"][-1]["text"] == mcp.SAP_CREDIT
        first = await call(client, "get_series_table", {"series_id": ids.series("dsbl-1-2026")})
        assert mcp.SAP_CREDIT not in text(first)


async def narrowed_token(
    client, headers, area: str, target_id: int, scope: TokenScope = TokenScope.READ_WRITE
):
    return await client.post(
        "/api/me/tokens",
        headers=headers,
        json={
            "name": "Narrowed",
            "scope": scope.value,
            "expires_on": str(utcnow().date() + timedelta(days=30)),
            "areas": [area],
            "target_id": target_id,
        },
    )


#: Per scoped area, the operations a token narrowed to one object cannot use — they name
#: nothing that places them (Story S-11). A new route lands here or is placed; either is a
#: decision someone made, never a route slipping past.
REFUSED_WHEN_NARROWED: dict[str, set[str]] = {
    "club": {
        "download_payment_run_xlsx", "fail_payment", "get_event", "list_clubs",
        "list_my_claims", "list_open_payment_runs", "list_own_applications",
        "list_pending_claims", "my_clubs",
    },
    "event": {
        "confirm_for_series", "create_event", "create_series", "event_create_options",
        "get_league_season", "get_live_now", "get_series_table", "list_all_series",
        "list_events", "list_leagues", "list_pairing_catalog", "list_pending_claims",
        "list_series", "list_series_documents", "publish_series", "read_tuples", "set_clubs",
        "unpublish_series", "update_series", "upload_series_waiver_scan",
    },
    "race": {"post_fixes"},
    "jury": {
        "add_judge", "invite_judges", "list_judges", "list_jury_candidates",
        "list_jury_events", "message_judges", "remove_judge",
    },
    "editorial": {
        "delete_many_media", "fetch_media", "get_media_by_name", "get_media_file", "get_post",
        "list_events", "list_league_media", "list_leagues", "list_posts", "list_series",
        "update_many_media",
    },
}  # fmt: skip


class TestAppliesTo:
    """S-11 (decided by the owner 2026-12-30): a token of one area applies to all of it or
    to exactly one club, event or series — reading and writing alike."""

    async def test_a_token_is_narrowed_only_to_what_i_hold(self, client, caplog, ids):
        """S-11: a club's admin narrows a club-area token to their club — listed with its
        name — and is refused another club, two areas, and an area with no choice."""
        mine, other = sorted(ids._clubs.values())[:2]
        email = f"mcp-scope-{uuid4().hex[:6]}@example.com"
        await make_user(email, Role.CLUB_ADMIN, club_id=mine)
        headers = auth_headers(await login_as(client, email, caplog))

        targets = await client.get(
            "/api/me/tokens/targets", params={"area": "club"}, headers=headers
        )
        assert targets.status_code == 200, targets.text
        assert [t["id"] for t in targets.json()["items"]] == [mine]

        made = await narrowed_token(client, headers, "club", mine)
        assert made.status_code == 201, made.text
        assert made.json()["target_kind"] == "club" and made.json()["target_name"]
        listed = (await client.get("/api/me/tokens", headers=headers)).json()
        assert listed[0]["target_id"] == mine

        refused = await narrowed_token(client, headers, "club", other)
        assert refused.status_code == 422 and "token-target-refused" in refused.text
        for areas in (["club", "event"], ["office"]):
            wrong = await client.post(
                "/api/me/tokens",
                headers=headers,
                json={
                    "name": "x",
                    "scope": "read",
                    "expires_on": str(utcnow().date() + timedelta(days=30)),
                    "areas": areas,
                    "target_id": mine,
                },
            )
            assert wrong.status_code == 422 and "token-target-none" in wrong.text, areas

    async def test_the_office_is_offered_its_own_clubs_and_may_name_any(self, client, caplog, ids):
        """S-11 (decided by the owner 2026-12-31): the choice offers only what I hold a
        relation on myself, searched on the server — the site's admin is not offered all
        77 clubs, yet may still narrow a token to any of them ("Alle" covers the rest)."""
        mine, other = sorted(ids._clubs.values())[:2]
        email = f"mcp-scope-{uuid4().hex[:6]}@example.com"
        headers = await admin(client, caplog, email)
        added = await client.post(
            f"/api/clubs/{mine}/members", headers=headers, json={"email": email}
        )
        assert added.status_code == 201, added.text

        offered = await client.get(
            "/api/me/tokens/targets", params={"area": "club"}, headers=headers
        )
        assert [t["id"] for t in offered.json()["items"]] == [mine]
        name = offered.json()["items"][0]["name"]
        found = await client.get(
            "/api/me/tokens/targets", params={"area": "club", "q": name[:5]}, headers=headers
        )
        assert [t["name"] for t in found.json()["items"]] == [name]
        made = await narrowed_token(client, headers, "club", other)
        assert made.status_code == 201, made.text

    async def test_reading_and_writing_stay_inside_the_event(self, client, caplog, endpoint):
        """S-11: a token narrowed to one event reads and writes it, is refused another
        event before anything runs (``token-scope-outside``), finds only its event in a
        list, and is not offered what names no event (``token-scope-unresolved``)."""
        headers = await admin(client, caplog, f"mcp-scope-{uuid4().hex[:6]}@example.com")
        tag = uuid4().hex[:4]
        mine = await event_named(client, headers, f"Mine {tag}")
        other = await event_named(client, headers, f"Other {tag}")
        made = await narrowed_token(client, headers, "event", mine)
        assert made.status_code == 201, made.text
        token = made.json()["token"]

        listed = await tools(client, token, "event")
        assert "get_admin_event" in listed and "create_series" not in listed
        read = await call(client, "get_admin_event", {"event_id": mine}, token=token, area="event")
        assert not read.get("isError"), text(read)
        outside = await call(
            client, "get_admin_event", {"event_id": other}, token=token, area="event"
        )
        assert outside["isError"] and "token-scope-outside" in text(outside), text(outside)
        written = await call(
            client,
            "update_event",
            {"event_id": other, "event": f"Other {tag}", "title": "Moved"},
            token=token,
            area="event",
        )
        assert written["isError"] and "token-scope-outside" in text(written)
        assert await title_of(client, headers, other) == f"Other {tag}"

        found = await call(client, "list_all_events", {"q": tag}, token=token, area="event")
        assert f"Mine {tag}" in text(found) and f"Other {tag}" not in text(found)
        unresolved = await call(client, "create_series", {"name": "x"}, token=token, area="event")
        assert unresolved["isError"] and "token-scope-unresolved" in text(unresolved)

    async def test_a_club_token_reads_its_club_alone(self, client, caplog, endpoint, ids):
        """S-11: narrowed to a club, its members are read and another club's are refused;
        a person is placed by the clubs they are an active member of."""
        headers = await admin(client, caplog, f"mcp-scope-{uuid4().hex[:6]}@example.com")
        mine, other = sorted(ids._clubs.values())[:2]
        token = (await narrowed_token(client, headers, "club", mine, TokenScope.READ)).json()[
            "token"
        ]
        own = await call(client, "list_club_members", {"club_id": mine}, token=token, area="club")
        assert not own.get("isError"), text(own)
        theirs = await call(
            client, "list_club_members", {"club_id": other}, token=token, area="club"
        )
        assert theirs["isError"] and "token-scope-outside" in text(theirs)
        assert "my_clubs" not in await tools(client, token, "club")

    async def test_a_name_outside_the_object_is_not_told(self, client, caplog, endpoint, ids):
        """S-11 (review B.12): the name check's refusal names the object only where it lies
        in the token's object — a club token is not told the name of another club's member,
        though the person behind it may read them."""
        headers = await admin(client, caplog, f"mcp-scope-{uuid4().hex[:6]}@example.com")
        mine, other = sorted(ids._clubs.values())[:2]
        secret = f"Outsider{uuid4().hex[:6]}"
        made = await client.post(
            "/api/admin/people",
            headers=headers,
            json={
                "first_name": secret,
                "last_name": "Elsewhere",
                "email": f"{secret.lower()}@example.com",
                "club_id": other,
            },
        )
        assert made.status_code == 201, made.text
        token = (await narrowed_token(client, headers, "club", mine)).json()["token"]
        arguments = {"club_id": mine, "club": "x", "person_id": made.json()["id"]}
        async with SessionLocal() as session:
            arguments["club"] = (await session.get(Club, mine)).name
        refused = await call(
            client,
            "remove_club_member",
            {**arguments, "person": "Someone Else"},
            token=token,
            area="club",
        )
        assert refused["isError"] and "mcp-object-mismatch" in text(refused), text(refused)
        assert secret not in text(refused)

    async def test_every_operation_of_a_narrowed_area_is_placed_or_refused(self):
        """S-11, the ratchet: per area with a kind, the operations that cannot be narrowed
        are exactly the named ones — derived from the OpenAPI document."""
        spec = app.openapi()
        whole = frozenset(mcp.reachable(spec))
        plans = token_scope.plans(spec, whole)
        for area, only in area_operations(spec, set(whole)).items():
            kind = area_target(area)
            if kind is None:
                assert area not in REFUSED_WHEN_NARROWED
                continue
            refused = {op for op in only if not plans[(op, kind)].narrowable}
            assert refused == REFUSED_WHEN_NARROWED[area], area
