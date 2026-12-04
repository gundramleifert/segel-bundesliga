"""A stored picture in the size it is shown — Story B-23.

A crest (V-3) is kept as a PNG up to 512 px, a sailor's photo (S-2) as a 512 px JPEG
square; a page draws them at 32 to 128 px. Sending the stored file there is several times
the bytes the screen can show, so a route answers ``?w=<px>`` with a WebP at most that
large (rounded up to one of :data:`EDGES`, never blown up), the crest's transparency kept.

**Made on read, kept as a cache.** A size is made from the stored file on its first
request and kept in the store under ``sized/<stored key>-<stamp>-<edge>.webp``. The stamp
is when the stored file was written, so a replaced picture never answers in its old
sizes; :func:`forget` drops them when it is replaced or removed. Nothing stored is
rewritten — the crests and photos already on the site are sized without a migration.
"""

from __future__ import annotations

import asyncio

from fastapi import Response

from app.services import pictures
from app.storage import respond, storage

#: The longer edges kept — a crest's 32 px beside a name up to a 256 px portrait on a sharp
#: screen; 512 is the largest anything is stored at.
EDGES = (32, 64, 128, 256, 512)
_PREFIX = "sized"


def edge_for(width: int) -> int:
    """The smallest kept edge at least ``width`` — the largest for anything above."""
    return next((edge for edge in EDGES if edge >= width), EDGES[-1])


def _key(source: str, stamp: int, edge: int) -> str:
    return f"{_PREFIX}/{source}-{stamp}-{edge}.webp"


def key_for(source: str, width: int, *, alpha: bool = False) -> str | None:
    """The stored key of ``source`` at ``width`` as WebP, made if it is not there yet —
    ``None`` when ``source`` is gone."""
    stamp = storage().stamp(source)
    if stamp is None:
        return None
    key = _key(source, stamp, edge_for(width))
    if storage().exists(key):
        return key
    raw = storage().get(source)
    if raw is None:
        return None
    image = pictures.upright(raw, code="picture", alpha=alpha)
    storage().put(key, pictures.webp(pictures.bounded(image, edge_for(width)), alpha=alpha))
    return key


def forget(source: str) -> None:
    """Drops every size made of ``source`` — called when it is replaced or removed."""
    for key in storage().keys(f"{_PREFIX}/{source}-"):
        storage().delete(key)


async def respond_sized(
    source: str, media_type: str, width: int | None, *, alpha: bool = False
) -> Response | None:
    """The picture as a response: WebP at ``width`` when one is asked for, else the stored
    file as ``media_type`` — ``None`` when there is none."""
    if width is None:
        return await respond(source, media_type)
    key = await asyncio.to_thread(key_for, source, width, alpha=alpha)
    return None if key is None else await respond(key, "image/webp")
