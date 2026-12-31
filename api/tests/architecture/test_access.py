"""Who may reach which route without signing in — the API's whole open surface, listed.

Every route either requires a signed-in account (a ``current_user`` or ``require_*``
dependency) or stands in ``OPEN`` with the reason it may be reached by anyone. A new
route nobody thought about fails here — the one place a forgotten ``Depends`` shows
before a stranger finds it. ``OPEN`` is a ratchet like ``test_rules.py``'s lists: a
route that now requires sign-in must leave it too.

This is the first of two layers. Being signed in says nothing about *which* club or
event: that is ``app/authz.py``, asked inside the handler, and held by the story tests
of each role. The list here only keeps the door count honest — the inventory found
``GET /api/admin/events/{id}/crew/{team}`` answering anyone, draft events included.
"""

from __future__ import annotations

from fastapi.routing import APIRoute, iter_route_contexts
from starlette.routing import Route

from app.main import app
from app.mcp import path_of as mcp_path_of
from app.mcp_areas import area_keys

#: Method and path → why anyone may call it. "public" means published data only — the
#: handler answers 404 for a draft (CLAUDE.md: publication decides who sees it).
OPEN: dict[str, str] = {
    "GET /": "the API's signpost",
    "GET /health": "the health check",
    # The public site: published data only.
    "GET /api/leagues": "public",
    "GET /api/leagues/{slug}": "public",
    "GET /api/series": "public",
    "GET /api/series/{series_id}/table": "public",
    "GET /api/series/{series_id}/documents": "public — the notice board",
    "GET /api/live": "public — the live stream (B-5), version tokens only",
    "GET /api/live/now": "public",
    "GET /api/clubs": "public — enrolled clubs only",
    "GET /api/clubs/{club_id}": "public",
    "GET /api/clubs/{club_id}/logo": "public — the crest",
    "GET /api/people/{person_id}": "public profile, or 404 when switched off (S-4)",
    "GET /api/people/{person_id}/photo": "public profile's photo, under the same switch",
    "GET /api/events": "public",
    "GET /api/events/{event_id}": "public",
    "GET /api/events/{event_id}/access": "answers what the caller may do; a guest nothing",
    "GET /api/events/{event_id}/crew": "public — participation is public (B-12)",
    "GET /api/events/{event_id}/documents": "public — the notice board",
    "GET /api/events/{event_id}/announcements": "public",
    "GET /api/events/{event_id}/pairing": "public",
    "GET /api/events/{event_id}/pairing.pdf": "public",
    "GET /api/events/{event_id}/live": "public — boats on the water",
    "GET /api/admin/events/{event_id}/crew/{team_id}": (
        "a published event's lineup; a draft's only for its organizers and the club"
    ),
    "GET /api/posts": "public — published posts",
    "GET /api/posts/{slug}": "public",
    "GET /api/media": "public — the library's published pictures",
    "GET /api/media/{file_name}": "public — the served sizes, never the original",
    "GET /api/waiver": "the waiver's text, read before signing",
    # What the site is — every visitor's first request: name, logo, legal pages (A-16).
    "GET /api/site": "public — the site's profile, every visitor's first request",
    "GET /api/site/pages": "public — published pages only (R-4)",
    "GET /api/site/pages/{slug}": "public — 404 for a draft (R-4)",
    "GET /api/site/old-address": "public — where an old address leads, published targets only",
    # The news gathered from other sites' feeds — public on those sites already (B-25).
    "GET /api/site/feeds": "public — the gathered feeds' labels, the list's choice of source",
    "GET /api/site/feed-items": "public — headlines other sites publish, linking out (B-25)",
    "GET /llms.txt": "public — the site described for AI assistants (B-26), published only",
    # Signing in — nobody is signed in yet.
    "GET /api/auth/providers": "sign-in",
    "POST /api/auth/register": "sign-in (SBL_ALLOW_REGISTRATION)",
    "POST /api/auth/email/request": "sign-in",
    "POST /api/auth/email/verify": "sign-in",
    "POST /api/auth/oidc/{provider}": "sign-in",
    "POST /api/auth/password/login": "sign-in",
    "GET /api/invitations/{token}": "the invitation's token is the credential",
    "POST /api/invitations/{token}/redeem": "the invitation's token is the credential",
    # Machines with credentials of their own.
    "POST /api/track/fixes": "a tracker's token is the credential (L-1)",
    "GET /api/import/key": "an import key is the credential (R-2)",
    "POST /api/import/media": "an import key is the credential (R-2)",
    # Development only: the router exists only with SBL_DEV_LOGIN (never in production).
    "GET /api/dev/users": "dev login only",
    "POST /api/dev/login": "dev login only",
    "GET /api/dev/smtp-config": "dev login only",
    "POST /api/dev/test-email": "dev login only",
    "GET /api/dev/network-probe": "dev login only",
    "POST /api/dev/emulate": "dev login only",
    "POST /api/dev/season": "dev login only",
    "POST /api/dev/pre-season": "dev login only",
}


def _dependencies(dependant, names: set[str]) -> set[str]:
    for sub in dependant.dependencies:
        names.add(getattr(sub.call, "__name__", ""))
        _dependencies(sub, names)
    return names


def _signs_in(route) -> bool:
    names = _dependencies(route.dependant, set())
    return "current_user" in names or any(name.startswith("require") for name in names)


def test_every_open_route_is_listed_with_its_reason():
    found = {
        f"{method} {route.path}"
        for route in iter_route_contexts(app.routes)
        if getattr(route, "dependant", None) is not None and not _signs_in(route)
        for method in route.methods or ()
        if method != "HEAD"
    }
    new = sorted(found - OPEN.keys())
    gone = sorted(OPEN.keys() - found)
    message = ["Rule: a route without sign-in is listed in OPEN with its reason"]
    message += [f"  open, not listed: {route}" for route in new]
    message += [f"  listed, no longer open — delete it: {route}" for route in gone]
    assert not new and not gone, "\n".join(message)


#: What is routed beside the API's operations — the framework's documentation and whole
#: apps — by path, with why anyone may reach it. A ratchet like ``OPEN``.
OPEN_APPS: dict[str, str] = {
    "/openapi.json": "the API's description, generated",
    "/docs": "the API's documentation",
    "/docs/oauth2-redirect": "the API's documentation",
    "/redoc": "the API's documentation",
    **{
        mcp_path_of(area): (
            "an MCP endpoint (S-11, B-26), the whole set or one area's: a personal access "
            "token is the credential, looked up on every message, refused on an area it "
            "does not hold; without one only the public reading tools, called as a guest"
        )
        for area in (None, *area_keys())
    },
    # Signing in from an AI app (S-11): OAuth's own endpoints and the metadata, open by the
    # protocol — the client authenticates by its registration and PKCE, the person on the
    # site's consent page.
    **{
        path: "OAuth 2.1 authorization server metadata (RFC 8414)"
        for path in (
            "/.well-known/oauth-authorization-server",
            "/.well-known/oauth-authorization-server/api/oauth",
        )
    },
    **{
        f"/.well-known/oauth-protected-resource{mcp_path_of(area)}": (
            "an MCP endpoint's protected-resource metadata (RFC 9728)"
        )
        for area in (None, *area_keys())
    },
    "/api/oauth/authorize": "OAuth: sends the person to the site's consent page",
    "/api/oauth/token": "OAuth: a code or refresh token, checked by PKCE and its client",
    "/api/oauth/register": "OAuth: dynamic client registration (RFC 7591), rate-limited",
    "/api/oauth/revoke": "OAuth: revocation (RFC 7009) by the token's own client",
}


def test_every_app_beside_the_operations_is_listed_with_its_reason():
    found = {
        route.path
        for route in app.routes
        if isinstance(route, Route) and not isinstance(route, APIRoute)
    }
    new = sorted(found - OPEN_APPS.keys())
    gone = sorted(OPEN_APPS.keys() - found)
    message = ["Rule: what is routed beside the operations is listed in OPEN_APPS"]
    message += [f"  routed, not listed: {path}" for path in new]
    message += [f"  listed, no longer routed — delete it: {path}" for path in gone]
    assert not new and not gone, "\n".join(message)
