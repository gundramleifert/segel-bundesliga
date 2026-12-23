"""The MCP endpoint (Stories S-11, B-26; issue #97): an AI assistant works on the site
with the rights of the person whose access token it holds — or, without one, reads what
the public pages show.

**Generated from the app's own routes, then curated** (decided 2026-12-23). FastMCP
(``FastMCP.from_fastapi``) turns every OpenAPI operation into a tool named by its
operation id — the handler's name (``app/main.py::_operation_id``) — and every tool
**calls the real route in-process** (an httpx client on the app's ASGI transport). So the
route's guards, ``app/authz.py``, the who-may rows and its Problems apply unchanged; this
module adds no permission of its own and takes none away.

**Who calls.** FastMCP does not forward the ``Authorization`` header to the routes it
calls (``fastmcp.server.dependencies.get_http_headers`` strips it), so the identity
travels like this: :class:`_Tokens`, an ASGI middleware in front of the endpoint, looks the
token up (``app/services/personal_tokens.py``) on every HTTP message and puts it into the
request scope as FastMCP's ``AccessToken`` (scopes ``read``, or ``read`` and ``write``);
an unknown, expired or revoked token is a 401 there. No token is a guest. The client's
:class:`_ForwardedSession` (an ``httpx2.Auth``) then gives each in-process call a session
of a minute naming that token, which ``app/auth.py::current_user`` checks again.

**Few tools, all operations** (decided 2026-12-23: ~230 tool definitions would fill an
assistant's context and blur its choice). ``tools/list`` shows

* a guest: :data:`PUBLIC_TOOLS` alone — no generic tools at all (Story B-26);
* a token holder: :data:`DIRECT_TOOLS` and the three generic tools — ``find_operations``
  (FastMCP's own BM25 search transform, renamed), ``describe_operation`` (one operation's
  full input schema) and ``call_operation`` (the transform's call proxy, renamed);
* a ``read`` token: of these only the reading ones; the search finds, and the proxy
  calls, only reading operations — every tool carries a FastMCP ``auth`` check
  (``require_scopes``), which FastMCP applies to the listing, the search catalog and
  every call alike.

**What is out**: :data:`EXCLUDED`, each with its reason. Everything else the API offers
is reachable; ``tests/stories/test_mcp.py::TestWhatIsReachable`` holds the two lists
against the OpenAPI document.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Annotated, Any

import httpx2
from fastmcp import FastMCP
from fastmcp.exceptions import NotFoundError
from fastmcp.server.auth import AccessToken, require_scopes
from fastmcp.server.context import Context
from fastmcp.server.dependencies import get_access_token, get_http_request
from fastmcp.server.middleware import Middleware, MiddlewareContext
from fastmcp.server.middleware.rate_limiting import RateLimitingMiddleware
from fastmcp.server.providers.openapi import MCPType, OpenAPIProvider, RouteMap
from fastmcp.server.transforms.search import (
    BM25SearchTransform,
    serialize_tools_for_output_markdown,
)
from fastmcp.tools.base import Tool, ToolResult
from mcp.server.auth.middleware.bearer_auth import AuthenticatedUser
from mcp.types import TextContent
from starlette.authentication import AuthCredentials
from starlette.responses import JSONResponse

from app.config import settings
from app.db import SessionLocal
from app.models import TokenScope
from app.problems import CONTENT_TYPE
from app.services import personal_tokens
from app.services.personal_tokens import READING_METHODS, Holder

#: Where the endpoint is mounted.
PATH = "/api/mcp"

#: Operation id → why no token reaches it (decided by the owner 2026-12-23, and the two
#: lines below it that follow from them). Everything else is reachable.
EXCLUDED: dict[str, str] = {
    # Development only — never on a reachable server, never for an assistant.
    "list_test_users": "development route (/api/dev)",
    "dev_login": "development route (/api/dev)",
    "smtp_config": "development route (/api/dev)",
    "test_email": "development route (/api/dev)",
    "network_probe": "development route (/api/dev)",
    "start_emulation": "development route (/api/dev)",
    "practice_season": "development route (/api/dev)",
    # A person's own declarations and their account's end.
    "delete_my_account": "deleting the account is the person's own act",
    "accept_my_confidentiality": "a person's own declaration (A-18)",
    "accept_club_dpa": "a club's declaration, made by its admin in person (V-14)",
    # How the person signs in: a token that sets a password would become the account,
    # and could then do everything excluded here.
    "set_my_password": "a token never changes how the person signs in",
    "remove_my_password": "a token never changes how the person signs in",
    # The token routes: a token never makes, lists or revokes tokens.
    "list_my_tokens": "a token never manages tokens",
    "create_my_token": "a token never manages tokens",
    "revoke_my_token": "a token never manages tokens",
    # Money that leaves the bank: the SEPA file and marking a payment paid.
    "create_payment_run": "creates a SEPA file (money)",
    "download_payment_run_sepa": "hands out the SEPA file (money)",
    "settle_payment_run": "marks a payment paid (money)",
    "pay_claim": "marks a payment paid (money)",
    "get_claim_girocode": "issues the transfer, though a GET (F-8; money)",
}

#: What a guest's assistant sees (Story B-26): exactly what the public pages show, each
#: backed by a route open to everyone (``tests/architecture/test_access.py``).
PUBLIC_TOOLS: tuple[str, ...] = (
    "list_leagues",
    "get_league_season",
    "list_series",
    "get_series_table",
    "list_events",
    "get_event",
    "get_pairing",
    "list_event_documents",
    "list_series_documents",
    "list_event_announcements",
    "list_posts",
    "get_post",
)

#: What a token holder sees listed, beyond the public tools: the frequent jobs (reviewed
#: 2026-12-23). Every other operation is one ``find_operations`` away.
MEMBER_TOOLS: tuple[str, ...] = (
    "my_contexts",
    "list_all_events",
    "create_event",
    "update_event",
    "publish_announcement",
    "list_all_posts",
    "create_post",
    "update_post",
    "get_squad",
    "set_squad",
    "set_crew",
    "get_admin_races",
    "put_race_result",
    "list_jury_events",
    "invite_judges",
)

DIRECT_TOOLS: tuple[str, ...] = PUBLIC_TOOLS + MEMBER_TOOLS

FIND = "find_operations"
DESCRIBE = "describe_operation"
CALL = "call_operation"
GENERIC_TOOLS: tuple[str, ...] = (FIND, DESCRIBE, CALL)

#: Under every answer carrying results from SAP Sailing (Story B-21) — the public pages'
#: phrase.
SAP_CREDIT = "Results powered by SAP Sailing Analytics — https://www.sapsailing.com"

#: Token scopes as FastMCP's checks name them.
READ, WRITE = "read", "write"
_SIGNED_IN = require_scopes(READ)
_WRITING = require_scopes(WRITE)

_INSTRUCTIONS = (
    "A sailing league's site: its series, events, results and news. With an access "
    "token, every tool acts with the rights of the person who made the token — refused "
    "where they would be refused in the browser. The listed tools are the frequent ones; "
    f"for anything else use {FIND} (search by words), {DESCRIBE} (its parameters) and "
    f"{CALL}. An error carries the API's problem: its status and code."
)


# ------------------------------------------------------------------ identity


def _holder(token: AccessToken | None) -> Holder | None:
    if token is None or not token.claims:
        return None
    claims = token.claims
    return Holder(claims["pat"], claims["sub"], TokenScope(claims["scope"]), claims["name"])


class _ForwardedSession(httpx2.Auth):
    """Gives each in-process call the caller's forwarded session (module doc); a guest's
    call goes without one, and the route answers as to a guest."""

    def auth_flow(self, request):
        holder = _holder(get_access_token())
        if holder is not None:
            request.headers["Authorization"] = f"Bearer {personal_tokens.forwarded_session(holder)}"
        yield request


class _Tokens:
    """ASGI middleware before the endpoint: a bearer token is looked up on every message;
    unknown, expired or revoked is a 401 Problem, none is a guest."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        header = dict(scope.get("headers") or ()).get(b"authorization", b"").decode()
        if header:
            kind, _, secret = header.partition(" ")
            holder = None
            if kind.lower() == "bearer" and secret:
                async with SessionLocal() as session:
                    holder = await personal_tokens.valid(session, token=secret.strip())
            if holder is None:
                response = JSONResponse(
                    {
                        "type": "/errors/token-invalid",
                        "title": "Invalid access token.",
                        "status": 401,
                    },
                    status_code=401,
                    media_type=CONTENT_TYPE,
                    headers={"WWW-Authenticate": "Bearer"},
                )
                return await response(scope, receive, send)
            scopes = [READ, WRITE] if holder.scope == TokenScope.READ_WRITE else [READ]
            token = AccessToken(
                token=secret,
                client_id=f"pat:{holder.token_id}",
                scopes=scopes,
                claims={
                    "pat": holder.token_id,
                    "sub": holder.user_id,
                    "scope": holder.scope.value,
                    "name": holder.name,
                },
            )
            scope["user"] = AuthenticatedUser(token)
            scope["auth"] = AuthCredentials(scopes)
        return await self.app(scope, receive, send)


def _client_key(_: MiddlewareContext) -> str:
    """Whose bucket a message comes out of: the token's, else the client address's."""
    token = get_access_token()
    if token is not None:
        return token.client_id
    try:
        client = get_http_request().client
    except RuntimeError:
        return "local"
    return f"ip:{client.host if client else 'unknown'}"


# ------------------------------------------------------------------ the tools


def _route_map(route, mcp_type: MCPType) -> MCPType:
    return MCPType.EXCLUDE if route.operation_id in EXCLUDED else MCPType.TOOL


def _component(route, component) -> None:
    """Who may see and call each generated tool: anyone for a public one, a token for a
    reading one, a ``read_write`` token for a writing one."""
    if route.operation_id in PUBLIC_TOOLS:
        component.auth = None
    elif route.method.upper() in READING_METHODS:
        component.auth = _SIGNED_IN
    else:
        component.auth = _WRITING
        component.tags = {*component.tags, WRITE}


def _for_token_holders(tool: Tool, description: str) -> Tool:
    return tool.model_copy(update={"auth": _SIGNED_IN, "description": description})


class _Operations(BM25SearchTransform):
    """FastMCP's search transform, renamed, with ``describe_operation`` beside it, and all
    three for token holders only (Story B-26: a guest has none)."""

    def __init__(self) -> None:
        super().__init__(
            max_results=8,
            always_visible=list(DIRECT_TOOLS),
            search_tool_name=FIND,
            call_tool_name=CALL,
            search_result_serializer=serialize_tools_for_output_markdown,
        )

    def _make_search_tool(self) -> Tool:
        return _for_token_holders(
            super()._make_search_tool(),
            "Find operations of the site's API that are not listed as tools — by words "
            "(English: 'squad', 'waiver', 'club members', 'picture'). Answers each "
            f"one's name, summary and parameters; call it with {CALL}.",
        )

    def _make_call_tool(self) -> Tool:
        return _for_token_holders(
            super()._make_call_tool(),
            f"Call an operation found with {FIND} by its name, with its arguments.",
        )

    def _make_describe_tool(self) -> Tool:
        transform = self

        async def describe_operation(
            name: Annotated[str, "The operation's name, as find_operations answers it"],
            ctx: Context = None,  # type: ignore[assignment]
        ) -> dict[str, Any]:
            for tool in await transform.get_tool_catalog(ctx):
                if tool.name == name:
                    return {
                        "name": tool.name,
                        "description": tool.description,
                        "input_schema": tool.parameters,
                    }
            raise NotFoundError(f"Unknown operation: {name!r}")

        return _for_token_holders(
            Tool.from_function(fn=describe_operation, name=DESCRIBE),
            "One operation's full input schema (JSON Schema), for a body with nested "
            f"fields that {FIND}'s summary does not spell out.",
        )

    async def transform_tools(self, tools: Sequence[Tool]) -> Sequence[Tool]:
        listed = await super().transform_tools(tools)
        return [*listed, self._make_describe_tool()]

    async def get_tool(self, name, call_next, *, version=None):
        if name == DESCRIBE:
            return self._make_describe_tool()
        return await super().get_tool(name, call_next, version=version)


def _carries_sap_results(value: Any) -> bool:
    if isinstance(value, dict):
        return value.get("results_from_sap") is True or any(
            _carries_sap_results(v) for v in value.values()
        )
    if isinstance(value, list):
        return any(_carries_sap_results(v) for v in value)
    return False


class _SapCredit(Middleware):
    """Story B-21 for an assistant: an answer with an event scored on SAP Sailing ends
    with the credit the public pages show."""

    async def on_call_tool(self, context: MiddlewareContext, call_next):
        result: ToolResult = await call_next(context)
        if not _carries_sap_results(result.structured_content):
            return result
        return ToolResult(
            content=[*result.content, TextContent(type="text", text=SAP_CREDIT)],
            structured_content=result.structured_content,
            meta=result.meta,
        )


def operations(app) -> OpenAPIProvider:
    """Every operation of ``app`` but the excluded ones, as tools calling it in-process.

    What ``FastMCP.from_fastapi`` does, with a transport of our own: an exception inside
    a route answers 500 as on the wire, instead of reaching the assistant with its SQL."""
    client = httpx2.AsyncClient(
        transport=httpx2.ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://api",
        auth=_ForwardedSession(),
        timeout=60,
    )
    return OpenAPIProvider(
        openapi_spec=app.openapi(),
        client=client,
        route_maps=[RouteMap(mcp_type=MCPType.TOOL)],
        route_map_fn=_route_map,
        mcp_component_fn=_component,
        forward_client_headers=False,
    )


def build(app) -> FastMCP:
    """The MCP server for ``app`` — built once its routes are all registered."""
    server = FastMCP(
        # The site's name from configuration, never from code (one code, several sites).
        name=settings.mail_from_name,
        instructions=_INSTRUCTIONS,
        providers=[operations(app)],
    )
    server.add_transform(_Operations())
    server.add_middleware(
        RateLimitingMiddleware(
            max_requests_per_second=settings.mcp_rate_per_second,
            burst_capacity=settings.mcp_burst,
            get_client_id=_client_key,
        )
    )
    server.add_middleware(_SapCredit())
    return server


def http_app(server: FastMCP):
    """The endpoint as an ASGI app routed at :data:`PATH`: streamable HTTP, stateless
    (every message stands alone, so a token is checked on each), answered as JSON."""
    inner = server.http_app(path=PATH, stateless_http=True, json_response=True)
    return _Tokens(inner)


def running(endpoint: _Tokens):
    """The endpoint's lifespan — its session manager. Starlette runs no mounted app's
    lifespan, so ``app/main.py``'s enters this one."""
    return endpoint.app.lifespan(endpoint.app)
