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

**One endpoint per area** (decided 2026-12-29): beside :data:`PATH` with everything,
``/api/mcp/<area>`` for each area of ``app/mcp_areas.py`` (written in
``web/src/lib/workspace.json``). Every endpoint — the whole set and each area — is built
by the one :func:`build`, from its set of operations: an area's endpoint lists **all** of
its operations as tools and has no generic tools (decided by the owner 2026-12-30); the
whole set lists the curated :data:`DIRECT_TOOLS` and the generic tools. A token limited
to areas is refused (403 ``token-area-refused``) on any other endpoint. One rate limiter
serves them all — per API process: with ``SBL_API_WORKERS`` processes a client may get up
to that many times the rate.

**A writing tool names its object** (decided by the owner 2026-12-30): a writing
operation whose path carries an id of :data:`CHECKED_PARAMS` gets one more required
argument, the object's name (``event`` beside ``event_id``), added to its schema by
:func:`_component`. :class:`_NameCheck` compares it with the object's names
(``app/services/object_names.py::matches``) before the route runs, strips it, and refuses
a mismatch as 409 ``mcp-object-mismatch`` — telling the object's real name only when one
of the person's own reading routes answers it. The REST API knows nothing of it.

**What is out**: :data:`EXCLUDED_PATHS` and :data:`EXCLUDED`, each with its reason.
Everything else the API offers is reachable; ``tests/stories/test_mcp.py::
TestWhatIsReachable`` holds the lists against the OpenAPI document.
"""

from __future__ import annotations

import copy
import json
import re
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import timedelta
from http import HTTPStatus
from typing import Annotated, Any

import httpx2
from fastmcp import FastMCP
from fastmcp.exceptions import NotFoundError, ToolError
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
from mcp.server.auth.routes import (
    REGISTRATION_PATH,
    build_resource_metadata_url,
    create_auth_routes,
    create_protected_resource_routes,
)
from mcp.server.auth.settings import ClientRegistrationOptions, RevocationOptions
from mcp.types import TextContent, ToolAnnotations
from pydantic import AnyHttpUrl
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.authentication import AuthCredentials
from starlette.responses import JSONResponse
from starlette.routing import Route

from app.config import settings
from app.db import SessionLocal
from app.mcp_areas import area_operations, area_target
from app.models import TokenScope
from app.problems import CONTENT_TYPE, Problem
from app.services import oauth, object_names, personal_tokens, sign_in_limits, token_scope
from app.services.object_names import Known
from app.services.personal_tokens import READING_METHODS, Holder

#: Where the endpoint is mounted.
PATH = "/api/mcp"

#: Path prefix → why no token reaches anything under it: whole routers, so that a route
#: added there is out without a line of its own.
EXCLUDED_PATHS: dict[str, str] = {
    # Development only — never on a reachable server, never for an assistant.
    "/api/dev": "development routes",
}

#: Operation id → why no token reaches it (decided by the owner 2026-12-23, and the
#: lines below that follow from them). Everything else is reachable.
EXCLUDED: dict[str, str] = {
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
    "get_oauth_request": "a token never grants tokens (OAuth's consent is the person's)",
    "decide_oauth_request": "a token never grants tokens (OAuth's consent is the person's)",
    # Money that leaves the bank: the SEPA file and marking a payment paid.
    "create_payment_run": "creates a SEPA file (money)",
    "download_payment_run_sepa": "hands out the SEPA file (money)",
    "settle_payment_run": "marks a payment paid (money)",
    "pay_claim": "marks a payment paid (money)",
    "unpay_claim": "takes a payment back (money)",
    "get_claim_girocode": "issues the transfer, though a GET (F-8; money)",
    # Signing in: a token holder is signed in already, and a token never becomes another
    # way into an account.
    "providers": "signing in is done in the browser",
    "register_account": "signing in is done in the browser",
    "email_request": "signing in is done in the browser",
    "email_verify": "signing in is done in the browser",
    "oidc_login": "signing in is done in the browser",
    "password_login": "signing in is done in the browser",
    # The service routes: nothing of the site's data.
    "index": "a service route",
    "health": "a service route",
    "get_llms_txt": "a service route (the site described for crawlers)",
    "get_share_head": "a service route (a post's link preview, for Caddy)",
    "get_sitemap": "a service route (the public pages for search engines)",
    "get_security_txt": "a service route (the security contact, RFC 9116)",
    "get_manifest": "a service route (the web app manifest)",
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


@dataclass(frozen=True)
class Checked:
    """A path parameter a writing tool is checked on by name: the tool's extra
    ``argument``, the ``noun`` it is told as, how the object's names are read, and the
    reading routes (operation ids, each a GET of exactly that id) through which the caller
    may be told its real name."""

    argument: str
    noun: str
    names: Callable[[AsyncSession, int], Awaitable[Known]]
    readers: tuple[str, ...]


#: Path parameter → its name check (Story S-11, decided 2026-12-30): the top-level objects
#: people know by name. An id inside one (a race, a team, a claim, an announcement, a
#: picture) is not checked — where its path carries the parent's id, the parent is.
CHECKED_PARAMS: dict[str, Checked] = {
    "event_id": Checked("event", "event", object_names.event, ("get_admin_event", "get_event")),
    "club_id": Checked("club", "club", object_names.club, ("get_club",)),
    "series_id": Checked("series", "series", object_names.series, ("get_series_table",)),
    "person_id": Checked("person", "person", object_names.person, ("get_person",)),
    "user_id": Checked("user", "account", object_names.user, ("get_user",)),
    "post_id": Checked("post", "post", object_names.post, ("get_admin_post",)),
}

#: Under every answer carrying results from SAP Sailing (Story B-21) — the public pages'
#: phrase.
SAP_CREDIT = "Results powered by SAP Sailing Analytics — https://www.sapsailing.com"

#: Token scopes as FastMCP's checks name them.
READ, WRITE = "read", "write"
_SIGNED_IN = require_scopes(READ)
_WRITING = require_scopes(WRITE)

_COMMON = (
    "Every tool acts with the rights of the person who connected you — refused wherever "
    "they would be refused in the browser. A read-only connection lists no writing tools. "
    "Errors are the API's problems: status and code (e.g. 403 forbidden, 404 not-found, "
    "409 conflict, 422 with the field at fault); read the code before trying again. Ids "
    "come from list and get tools — never guess one. "
)

_NAMING = (
    "A tool that changes an event, a club, a series, a person, an account or a post asks "
    "for its name beside its id: give the name as you know it. Refused as naming another "
    "object (mcp-object-mismatch), look up the id of the one you mean — do not change the "
    "name to fit."
)

_NARROWED = (
    " A connection may apply to exactly one club, event or series: lists then show only "
    "it, another is refused (token-scope-outside), and tools that cannot be narrowed are "
    "not listed."
)

#: The words the site's people use, as the API names them — a person writes in German.
_TERMS = (
    " Terms: Serie = series (a league's year, e.g. a 1st league season); Veranstaltung / "
    "Spieltag / Act = event; Verein = club; Ausrichter = host club; Mannschaft / Meldung "
    "= team (a club's entry in a series or event); Kader = squad; Aufstellung = lineup; "
    "Wettfahrt = race; Wettfahrtleitung = race committee; Schiedsgericht = jury."
)

#: What each area is for and where to start — said to the assistant on connecting.
_AREA_PURPOSE = {
    "office": "The league office: series, events, clubs, accounts and roles of the whole "
    "site. Start with list_all_series, list_all_events, list_all_clubs or list_users.",
    "club": "Running a club: its members and people, guardians, squads and lineups, "
    "entries for series and events, its claims and payment runs. Start with my_clubs "
    "(the clubs this person acts for), then list_club_members or list_open_events.",
    "event": "Organizing events and series: settings, participants, boats, the draw "
    "(pairing list), notice board, documents and claims to decide. Start with "
    "list_events or list_series.",
    "race": "The race committee on the day: races, results, penalties and notices of "
    "an event. Start with list_all_events and pick the event.",
    "jury": "The jury office: the pool of judges, requests and who sits on an event's "
    "jury. Start with list_jury_events.",
    "editorial": "News, press releases and pictures of the site, a series or an event. "
    "Start with list_posts or list_media.",
    "me": "The person's own space: profile, memberships, waivers, documents, bank "
    "account, expense claims and jury answers. Start with me or my_contexts.",
}

_INSTRUCTIONS = (
    "A sailing league's site: its series, events, results and news. The listed tools are "
    f"the frequent ones; for anything else use {FIND} (search by words), {DESCRIBE} (its "
    f"parameters) and {CALL}. " + _COMMON + _NAMING + _TERMS
)


def instructions(area: str | None) -> str:
    """What the assistant is told on connecting to the endpoint of ``area`` (``None``: the
    whole set) — what it is for, where to start, the rules every call keeps."""
    if area is None:
        return _INSTRUCTIONS
    narrowed = _NARROWED if area_target(area) else ""
    return (
        f"One area of a sailing league's site. {_AREA_PURPOSE[area]} "
        + _COMMON
        + _NAMING
        + narrowed
        + _TERMS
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


def _problem(status: int, code: str, title: str, **headers: str) -> JSONResponse:
    return JSONResponse(
        {"type": f"/errors/{code}", "title": title, "status": status},
        status_code=status,
        media_type=CONTENT_TYPE,
        headers=headers,
    )


class _Tokens:
    """ASGI middleware before an endpoint: a bearer token is looked up on every message;
    unknown, expired or revoked is a 401 Problem, one not holding this endpoint's area a
    403, none is a guest. ``area`` is the endpoint's (``None``: the whole set)."""

    def __init__(self, app, area: str | None):
        self.app = app
        self.area = area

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
                return await self._challenge("token-invalid", "Invalid access token.")(
                    scope, receive, send
                )
            if holder.areas is not None and self.area not in holder.areas:
                refusal = _problem(403, "token-area-refused", "This token does not hold this area.")
                return await refusal(scope, receive, send)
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
                    "target": list(holder.target) if holder.target else None,
                },
            )
            scope["user"] = AuthenticatedUser(token)
            scope["auth"] = AuthCredentials(scopes)
        elif self.area is not None:
            # An area is for a person: a guest is asked to sign in, so that an OAuth client
            # starts there (the public reading is the whole set's).
            return await self._challenge("token-missing", "Sign in to use this area.")(
                scope, receive, send
            )
        return await self.app(scope, receive, send)

    def _challenge(self, code: str, title: str) -> JSONResponse:
        """A 401 naming where to sign in (RFC 9728: the endpoint's resource metadata)."""
        metadata = build_resource_metadata_url(AnyHttpUrl(oauth.site() + path_of(self.area)))
        return _problem(
            401,
            code,
            title,
            **{"WWW-Authenticate": f'Bearer error="invalid_token", resource_metadata="{metadata}"'},
        )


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


def _component(route, component) -> None:
    """Who may see and call each generated tool: anyone for a public one, a token for a
    reading one, a ``read_write`` token for a writing one. And what it does to the site,
    from its method (Story S-11, 2026-12-30): a GET reads, a DELETE destroys, all but a POST
    may be repeated (a PATCH here sets fields — ``test_every_patch_is_one_that_sets_fields``),
    none reaches outside the site; its title is the operation's summary."""
    method = route.method.upper()
    component.annotations = ToolAnnotations(
        title=route.summary,
        readOnlyHint=method == "GET",
        destructiveHint=method == "DELETE",
        idempotentHint=method != "POST",
        openWorldHint=False,
    )
    _ask_for_names(route, component)
    if route.operation_id in PUBLIC_TOOLS:
        component.auth = None
    elif route.method.upper() in READING_METHODS:
        component.auth = _SIGNED_IN
    else:
        component.auth = _WRITING
        component.tags = {*component.tags, WRITE}


def checked_params(method: str, path: str) -> list[str]:
    """The parameters of ``path`` a ``method`` call is checked on by name — none for a
    reading one."""
    if method.upper() in READING_METHODS:
        return []
    return [param for param in re.findall(r"{(\w+)}", path) if param in CHECKED_PARAMS]


def _ask_for_names(route, component) -> None:
    """The extra argument per checked parameter, required, in the tool's schema; a body
    field already of that name is left alone (``test_mcp.py::TestNameCheck`` then fails)."""
    params = checked_params(route.method, route.path)
    if not params:
        return
    schema = copy.deepcopy(component.parameters)
    properties = schema.setdefault("properties", {})
    required = schema.setdefault("required", [])
    for param in params:
        checked = CHECKED_PARAMS[param]
        if checked.argument in properties:
            continue
        properties[checked.argument] = {
            "type": "string",
            "minLength": 1,
            "description": (
                f"The name of the {checked.noun} as you know it (from my_contexts, a search "
                f"or reading it) — checked against {param}: naming another {checked.noun} "
                "is refused."
            ),
        }
        required.append(checked.argument)
        component.description += (
            f"\n\nName the {checked.noun} in `{checked.argument}`; it is checked against `{param}`."
        )
    component.parameters = schema


def _for_token_holders(tool: Tool, description: str) -> Tool:
    return tool.model_copy(update={"auth": _SIGNED_IN, "description": description})


class _Operations(BM25SearchTransform):
    """FastMCP's search transform, renamed, with ``describe_operation`` beside it, and all
    three for token holders only (Story B-26: a guest has none)."""

    def __init__(self, direct: Sequence[str]) -> None:
        super().__init__(
            max_results=8,
            always_visible=list(direct),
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


def _tool_error(problem: Problem) -> ToolError:
    """A refusal shaped like a route's, as the generated tools word one."""
    body = json.dumps(problem.body(), ensure_ascii=False)
    return ToolError(f"HTTP error {problem.status}: {HTTPStatus(problem.status).phrase} - {body}")


class _NameCheck(Middleware):
    """Story S-11: a writing tool's names checked against its ids before the route runs,
    then stripped (module doc). ``checks``: operation id → its checked parameters;
    ``readers``: parameter → the path templates of its reading routes."""

    def __init__(
        self,
        checks: dict[str, list[str]],
        readers: dict[str, tuple[str, ...]],
        client: httpx2.AsyncClient,
    ) -> None:
        self.checks = checks
        self.readers = readers
        self.client = client

    async def on_call_tool(self, context: MiddlewareContext, call_next):
        params = self.checks.get(context.message.name)
        token = get_access_token()
        if not params or token is None or WRITE not in token.scopes:
            # Nothing to check, or a call the tool's own check refuses anyway.
            return await call_next(context)
        arguments = dict(context.message.arguments or {})
        for param in params:
            checked = CHECKED_PARAMS[param]
            given = arguments.pop(checked.argument, None)
            if not isinstance(given, str) or not given.strip():
                raise ToolError(
                    f"Missing required argument: {checked.argument} — the name of the "
                    f"{checked.noun} you mean, checked against {param}."
                )
            try:
                object_id = int(arguments.get(param))  # type: ignore[arg-type]
            except (TypeError, ValueError):
                continue  # the route refuses it (422)
            await self._check(param, checked, object_id, given.strip())
        message = context.message.model_copy(update={"arguments": arguments})
        return await call_next(context.copy(message=message))

    async def _check(self, param: str, checked: Checked, object_id: int, given: str) -> None:
        try:
            async with SessionLocal() as session:
                known = await checked.names(session, object_id)
        except Problem as problem:
            raise _tool_error(problem) from None
        if object_names.matches(given, known.names):
            return
        told = await self._may_read(param, object_id)
        what = f"'{known.shown}', not '{given}'" if told else f"not '{given}'"
        raise _tool_error(
            Problem(
                409,
                "mcp-object-mismatch",
                "The name given is not the name of the object the id names.",
                detail=(
                    f"{param} {object_id} is {what}. Look up the id of the {checked.noun} "
                    "you mean — do not change the name to fit."
                ),
                parameter=param,
                id=object_id,
                given=given,
                **({"name": known.shown} if told else {}),
            )
        )

    async def _may_read(self, param: str, object_id: int) -> bool:
        """Whether one of the person's own reading routes answers the object — and, for a
        token narrowed to one object, whether the object lies in it (review B.12): such a
        token is told nothing outside its object, whatever the person may read."""
        target = _AppliesTo.target()
        if target is not None:
            kind, target_id = target
            placed = token_scope.LIES_IN.get(param)
            if placed is None:
                return False
            async with SessionLocal() as session:
                lies = await placed.load(session, object_id)
            if lies is None or target_id not in lies.get(kind, set()):
                return False
        for template in self.readers[param]:
            answer = await self.client.get(template.replace("{" + param + "}", str(object_id)))
            if answer.status_code == 200:
                return True
        return False


class _AppliesTo(Middleware):
    """Story S-11: a token narrowed to one object (``app/services/token_scope.py``) —
    lists only the tools that can be narrowed to it, and narrows each call before the
    route runs: arguments placed in the object, a list's filter set to it; anything else
    refused. ``plans``: (operation id, kind) → its plan."""

    def __init__(self, plans: dict[tuple[str, str], token_scope.Plan]) -> None:
        self.plans = plans

    @staticmethod
    def target() -> tuple[str, int] | None:
        token = get_access_token()
        target = token.claims.get("target") if token is not None and token.claims else None
        return (target[0], int(target[1])) if target else None

    async def on_list_tools(self, context: MiddlewareContext, call_next):
        listed = await call_next(context)
        target = self.target()
        if target is None:
            return listed
        kind = target[0]
        return [
            tool
            for tool in listed
            if (plan := self.plans.get((tool.name, kind))) is not None and plan.narrowable
        ]

    async def on_call_tool(self, context: MiddlewareContext, call_next):
        target = self.target()
        if target is None:
            return await call_next(context)
        kind, target_id = target
        name = context.message.name
        plan = self.plans.get((name, kind)) or token_scope.Plan()
        try:
            async with SessionLocal() as session:
                shown = await token_scope.shown(session, kind, target_id)
                arguments = await token_scope.narrow(
                    session,
                    plan,
                    kind,
                    target_id,
                    dict(context.message.arguments or {}),
                    operation=name,
                    shown=shown,
                )
        except Problem as problem:
            raise _tool_error(problem) from None
        message = context.message.model_copy(update={"arguments": arguments})
        return await call_next(context.copy(message=message))


def excluded_path(path: str) -> bool:
    return any(path == p or path.startswith(p + "/") for p in EXCLUDED_PATHS)


def reachable(spec: dict[str, Any]) -> set[str]:
    """Every operation id of the OpenAPI ``spec`` but the excluded ones — by path
    (:data:`EXCLUDED_PATHS`) or by id (:data:`EXCLUDED`)."""
    return {
        operation["operationId"]
        for path, item in spec["paths"].items()
        if not excluded_path(path)
        for operation in item.values()
        if operation["operationId"] not in EXCLUDED
    }


def _client(app) -> httpx2.AsyncClient:
    """Calls ``app`` in-process as the caller. A transport of our own: an exception inside
    a route answers 500 as on the wire, instead of reaching the assistant with its SQL."""
    return httpx2.AsyncClient(
        transport=httpx2.ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://api",
        auth=_ForwardedSession(),
        timeout=60,
    )


def operations(
    app, only: frozenset[str], client: httpx2.AsyncClient | None = None
) -> OpenAPIProvider:
    """The operations ``only`` of ``app``, as tools calling it in-process — what
    ``FastMCP.from_fastapi`` does, with :func:`_client`."""
    return OpenAPIProvider(
        openapi_spec=app.openapi(),
        client=client or _client(app),
        route_maps=[RouteMap(mcp_type=MCPType.TOOL)],
        route_map_fn=lambda route, _: (
            MCPType.TOOL if route.operation_id in only else MCPType.EXCLUDE
        ),
        mcp_component_fn=_component,
        forward_client_headers=False,
    )


def build(
    app, only: frozenset[str], limiter: Middleware, *, curated: bool, area: str | None = None
) -> FastMCP:
    """The MCP server of the operations ``only`` — the one way every endpoint is made.
    ``curated`` (the whole set): :data:`DIRECT_TOOLS` listed and the rest behind the
    generic tools; else (an area) every operation listed as a tool."""
    client = _client(app)
    server = FastMCP(
        # The site's name from configuration, never from code (one code, several sites).
        name=settings.mail_from_name,
        instructions=instructions(None if curated else area),
        providers=[operations(app, only, client)],
    )
    if curated:
        server.add_transform(_Operations([t for t in DIRECT_TOOLS if t in only]))
    server.add_middleware(limiter)
    server.add_middleware(_AppliesTo(token_scope.plans(app.openapi(), only)))
    server.add_middleware(_name_check(app.openapi(), only, client))
    server.add_middleware(_SapCredit())
    return server


def _name_check(spec: dict[str, Any], only: frozenset[str], client) -> _NameCheck:
    operations = [
        (method, path, operation["operationId"])
        for path, item in spec["paths"].items()
        for method, operation in item.items()
    ]
    gets = {op: path for method, path, op in operations if method.upper() == "GET"}
    checks = {
        op: params
        for method, path, op in operations
        if op in only and (params := checked_params(method, path))
    }
    readers = {
        param: tuple(gets[reader] for reader in checked.readers)
        for param, checked in CHECKED_PARAMS.items()
    }
    return _NameCheck(checks, readers, client)


def path_of(area: str | None) -> str:
    return PATH if area is None else f"{PATH}/{area}"


class _Registrations:
    """ASGI middleware before OAuth's client registration: a few per client address an
    hour (``SBL_MCP_REGISTRATIONS_PER_HOUR``, 0 no limit), counted in Postgres, so the
    limit holds across the API's processes (`app/services/sign_in_limits.py`)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["method"] == "POST":
            client = (scope.get("client") or ("unknown", 0))[0]
            async with SessionLocal() as session:
                admitted = await sign_in_limits.take(
                    session,
                    "oauth-registration",
                    client,
                    settings.mcp_registrations_per_hour,
                    timedelta(hours=1),
                )
            if not admitted:
                refusal = JSONResponse(
                    {"error": "slow_down", "error_description": "Too many registrations."},
                    status_code=429,
                )
                return await refusal(scope, receive, send)
        return await self.app(scope, receive, send)


def oauth_routes() -> list[Route]:
    """Signing in from an AI app (``app/services/oauth.py``): the MCP SDK's authorization
    server routes under :data:`oauth.ISSUER_PATH` — their metadata at RFC 8414's address
    for that issuer, and at the bare one for clients that look only there — and every
    endpoint's protected-resource metadata (RFC 9728)."""
    issuer = AnyHttpUrl(oauth.issuer())
    routes = []
    for route in create_auth_routes(
        oauth.SiteAuthorization(),
        issuer,
        client_registration_options=ClientRegistrationOptions(
            enabled=True, valid_scopes=oauth.SCOPES, default_scopes=oauth.SCOPES
        ),
        revocation_options=RevocationOptions(enabled=True),
    ):
        if route.path.startswith("/.well-known/"):
            paths = [route.path + oauth.ISSUER_PATH, route.path]
        else:
            paths = [oauth.ISSUER_PATH + route.path]
        endpoint = route.endpoint
        if route.path == REGISTRATION_PATH:
            endpoint = _Registrations(endpoint)
        routes += [Route(path, endpoint=endpoint, methods=route.methods) for path in paths]
    for url in oauth.endpoint_urls():
        routes += create_protected_resource_routes(
            AnyHttpUrl(url), [issuer], oauth.SCOPES, resource_name=settings.mail_from_name
        )
    return routes


def endpoints(app) -> dict[str | None, _Tokens]:
    """Every endpoint — ``None`` the whole set, then each area's — as an ASGI app routed at
    :func:`path_of` its key: streamable HTTP, stateless (every message stands alone, so a
    token is checked on each), answered as JSON. Built once ``app``'s routes are all
    registered."""
    spec = app.openapi()
    whole = frozenset(reachable(spec))
    sets: dict[str | None, frozenset[str]] = {None: whole, **area_operations(spec, set(whole))}
    limiter = RateLimitingMiddleware(
        max_requests_per_second=settings.mcp_rate_per_second,
        burst_capacity=settings.mcp_burst,
        get_client_id=_client_key,
    )
    return {
        area: _Tokens(
            build(app, only, limiter, curated=area is None, area=area).http_app(
                path=path_of(area), stateless_http=True, json_response=True
            ),
            area,
        )
        for area, only in sets.items()
    }


def running(endpoint: _Tokens):
    """An endpoint's lifespan — its session manager. Starlette runs no added app's
    lifespan, so ``app/main.py``'s enters each."""
    return endpoint.app.lifespan(endpoint.app)
