"""Stories S-11, B-26: the MCP endpoint — an AI assistant acting with the rights of the
person whose access token it holds, or reading the public site without one (issue #97).

The endpoint is spoken to as a client does: JSON-RPC messages posted to ``/api/mcp``.
"""

from __future__ import annotations

import asyncio
import json
from contextlib import AsyncExitStack
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select, update

from app import mcp
from app.db import SessionLocal
from app.main import app, mcp_endpoints
from app.mcp_areas import area_keys, area_operations
from app.models import AuditLog, PersonalToken, TokenScope
from app.models.base import utcnow
from app.services import personal_tokens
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
        assert token.startswith("sbl_pat_") and token.startswith(made.json()["prefix"])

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
DOCUMENTED_EXCLUSIONS = {
    # the development routes
    "list_test_users",
    "dev_login",
    "smtp_config",
    "test_email",
    "network_probe",
    "start_emulation",
    "practice_season",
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
}


class TestWhatIsReachable:
    """S-11: every operation but the excluded ones; a few listed, the rest found."""

    def test_the_exclusions_are_the_documented_ones(self):
        """S-11: ``EXCLUDED`` is exactly the story's list, each entry with its reason."""
        assert set(mcp.EXCLUDED) == DOCUMENTED_EXCLUSIONS
        assert all(reason.strip() for reason in mcp.EXCLUDED.values())

    async def test_the_tools_are_the_operations_minus_exactly_the_excluded(self):
        """S-11: generated tools = OpenAPI operations − ``EXCLUDED``, and every excluded one
        is an operation (a stale entry fails too)."""
        operations = {
            op["operationId"] for path in app.openapi()["paths"].values() for op in path.values()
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
            "answer_jury_request",
            "write_tuple",
            "submit_application",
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

    async def test_an_area_lists_all_its_operations_or_its_curated_ones(
        self, client, caplog, endpoint
    ):
        """S-11: an area of at most ``ALL_DIRECT`` operations lists them all; a bigger one
        its curated tools and the generic three, searching that area alone."""
        token = await token_of(client, await signed_in(client, caplog))
        areas = area_operations(app.openapi(), mcp.reachable(app.openapi()))
        for area, only in areas.items():
            listed = set(await tools(client, token, area))
            if len(only) <= mcp.ALL_DIRECT:
                assert listed - set(mcp.GENERIC_TOOLS) == only, area
            else:
                assert listed == (set(mcp.DIRECT_TOOLS) & only) | set(mcp.GENERIC_TOOLS), area
        found = await call(client, mcp.FIND, {"query": "delete post"}, token=token)
        assert "delete_post" in text(found)
        # The race committee's endpoint searches its own operations alone.
        answer = await rpc(
            client,
            "tools/call",
            {"name": mcp.CALL, "arguments": {"name": "delete_post", "arguments": {"post_id": 1}}},
            token=token,
            area="race",
        )
        assert answer.json().get("error") or answer.json()["result"]["isError"]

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
