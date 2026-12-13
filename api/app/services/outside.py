"""Fetching from another site — the one guard every outside request of the site's goes
through: a picture from a web address (Story R-2, `media.fetch`) and a feed (Story R-5,
`feeds.fetch`).

http or https only, a host on the public internet — checked again on every redirect, so
an address cannot make the server fetch from itself or its network (SSRF) — at most a
given number of bytes, within a given time, and a User-Agent that names the site, never a
person. The caller words the refusal: :class:`Refused` carries a reason, not a sentence.
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from collections.abc import Awaitable, Callable
from urllib.parse import urljoin, urlsplit

import httpx

from app.config import settings

REDIRECTS = 3


class Refused(Exception):
    """Why an address gave nothing: ``invalid`` (no web address), ``not-public``,
    ``unreachable`` (a failed connection, an answer other than 200, too many redirects),
    ``too-large``. ``detail`` is what the other side said, for the one who reads the log."""

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


def user_agent() -> str:
    """The site's own name for itself — its address, as every crawler gives one."""
    return f"Mozilla/5.0 (compatible; site-feed-reader/1.0; +{settings.site_url})"


async def is_public(host: str) -> bool:
    """Whether every address the name resolves to is on the public internet. The name is
    resolved again when httpx connects; a host that answers differently the second time
    (DNS rebinding) is the remaining gap, acceptable for addresses only editorial names."""
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except OSError:
        return False
    return bool(infos) and all(ipaddress.ip_address(info[4][0]).is_global for info in infos)


def web_address(url: str) -> bool:
    """Whether ``url`` is an http or https address with a host."""
    parts = urlsplit(url.strip())
    return parts.scheme in ("http", "https") and bool(parts.hostname)


async def get(
    url: str,
    *,
    max_bytes: int,
    seconds: float,
    transport: httpx.AsyncBaseTransport | None = None,
    public: Callable[[str], Awaitable[bool]] = is_public,
) -> tuple[bytes, str]:
    """The body at ``url`` and the address it finally came from. ``transport`` and
    ``public`` are the callers' to swap in tests — no test calls a live server."""
    current = url.strip()
    async with httpx.AsyncClient(
        transport=transport,
        timeout=seconds,
        follow_redirects=False,
        headers={"User-Agent": user_agent()},
    ) as client:
        for _ in range(REDIRECTS + 1):
            parts = urlsplit(current)
            if not web_address(current) or parts.hostname is None:
                raise Refused("invalid")
            if not await public(parts.hostname):
                raise Refused("not-public", parts.hostname)
            try:
                async with client.stream("GET", current) as answer:
                    if answer.is_redirect and "location" in answer.headers:
                        current = urljoin(current, answer.headers["location"])
                        continue
                    if answer.status_code != 200:
                        raise Refused("unreachable", f"HTTP {answer.status_code}")
                    raw = bytearray()
                    async for chunk in answer.aiter_bytes():
                        raw += chunk
                        if len(raw) > max_bytes:
                            raise Refused("too-large", f"more than {max_bytes} bytes")
            except httpx.HTTPError as error:
                raise Refused("unreachable", type(error).__name__) from error
            return bytes(raw), current
    raise Refused("unreachable", "too many redirects")
