"""What a browser may keep of a public answer (REVIEW_2027-01 L.7).

The league pages fetch the same public answers on every page; without a validator each one
is sent in full every time. :class:`PublicCache` adds, to a guest's successful ``GET`` of a
listed route:

* a weak **ETag** over the body, and a ``304 Not Modified`` when ``If-None-Match`` names it;
* ``Cache-Control`` — for :data:`KEPT` a short ``max-age`` plus ``stale-while-revalidate``,
  for :data:`REVALIDATED` ``no-cache``: what a live change refetches (``useLive`` targets,
  ``web/src/lib/site.ts::eventLiveTargets``) must never come from the browser's cache, or
  the page would show the old table until the next change;
* ``Vary: Authorization``, so a browser never answers a signed-in request from a guest's
  copy.

Everything else passes untouched: a request with a token (a signed-in answer may show more
and is never marked public), an error, a route in neither list — the live stream among them,
whose body is never held back. The lists name only routes ``tests/architecture/test_access.py``
calls public, which ``tests/unit/test_http_cache.py`` checks.

Weak, because Caddy compresses ``/api/*`` (``encode``) and a strong ETag would then name
bytes the browser never received.
"""

from __future__ import annotations

import hashlib

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.config import settings

#: Public reads no live change refetches: a browser keeps them for the window.
KEPT = frozenset(
    {
        "/api/leagues",
        "/api/series",
        "/api/series/{series_id}/documents",
        "/api/clubs",
        "/api/clubs/{club_id}",
        "/api/events",
        "/api/posts",
        "/api/posts/{slug}",
        "/api/media",
    }
)

#: Public reads a live change refetches: kept, but asked about every time (a 304 while
#: nothing moved).
REVALIDATED = frozenset(
    {
        "/api/leagues/{slug}",
        "/api/series/{series_id}/table",
        "/api/live/now",
        "/api/events/{event_id}",
        "/api/events/{event_id}/crew",
        "/api/events/{event_id}/documents",
        "/api/events/{event_id}/announcements",
        "/api/events/{event_id}/pairing",
    }
)


def cache_control(path: str) -> str | None:
    """The ``Cache-Control`` a guest's answer on this route gets, or ``None`` for none."""
    if path in REVALIDATED:
        return "public, no-cache"
    if path in KEPT:
        seconds = settings.public_http_cache_seconds
        return f"public, max-age={seconds}, stale-while-revalidate={2 * seconds}"
    return None


def etag_of(body: bytes) -> str:
    return f'W/"{hashlib.sha256(body).hexdigest()[:32]}"'


def _matches(if_none_match: str | None, etag: str) -> bool:
    if not if_none_match:
        return False
    if if_none_match.strip() == "*":
        return True
    # Weak comparison (RFC 9110 8.8.3.2): the opaque tag, prefix or not.
    wanted = etag.removeprefix("W/")
    return any(tag.strip().removeprefix("W/") == wanted for tag in if_none_match.split(","))


class PublicCache:
    """ASGI middleware — see the module."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] != "GET":
            await self.app(scope, receive, send)
            return
        request_headers = Headers(scope=scope)
        if "authorization" in request_headers or not scope["path"].startswith("/api/"):
            await self.app(scope, receive, send)
            return

        start: Message | None = None
        policy: str | None = None
        chunks: list[bytes] = []

        async def wrapped(message: Message) -> None:
            nonlocal start, policy
            if message["type"] == "http.response.start":
                route = scope.get("route")
                headers = Headers(raw=message.get("headers", []))
                policy = (
                    cache_control(route.path)
                    if route is not None
                    and message["status"] == 200
                    and "cache-control" not in headers
                    else None
                )
                if policy is None:
                    await send(message)
                else:
                    start = message
                return
            if message["type"] != "http.response.body" or start is None:
                await send(message)
                return
            chunks.append(message.get("body", b""))
            if message.get("more_body", False):
                return
            body = b"".join(chunks)
            etag = etag_of(body)
            headers = MutableHeaders(raw=list(start.get("headers", [])))
            headers["ETag"] = etag
            headers["Cache-Control"] = policy
            headers.add_vary_header("Authorization")
            if _matches(request_headers.get("if-none-match"), etag):
                for name in ("content-length", "content-type", "content-encoding"):
                    if name in headers:
                        del headers[name]
                await send({**start, "status": 304, "headers": headers.raw})
                await send({"type": "http.response.body", "body": b""})
                return
            await send({**start, "headers": headers.raw})
            await send({"type": "http.response.body", "body": body})

        await self.app(scope, receive, wrapped)
