"""The names an object goes by, and the tolerant comparison with a name someone gives
(Story S-11, decided by the owner 2026-12-30): an assistant writing through MCP names the
object it means beside its id, and ``app/mcp.py`` refuses the call when the two disagree.

:func:`matches` is the one comparison. Case, accents and umlaut spellings (``ü``, ``ue``,
``u``; ``ß``, ``ss``), spaces and punctuation do not count, nor a legal form at the end
("e. V."). The given name matches when it is one of the object's names so flattened, or a
part of one — at least :data:`PART_LENGTH` characters with a letter in it, so that a bare
year matches nothing.

The loaders read the row by its id; an unknown id is the route's own 404
(:func:`app.services.lookup.get_or_404`). What the caller may *see* of the name is not
decided here: ``app/mcp.py`` tells it only through the person's own reading routes.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Club, Event, Person, Post, Series, User
from app.services.lookup import get_or_404

#: The shortest part of a name that counts as naming the object.
PART_LENGTH = 4

_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue"})
_LEGAL_FORM = re.compile(r"\be\.?\s*v\.?\s*$")
_NOT_A_LETTER = re.compile(r"[\W_]+")


def _flat(text: str, *, umlauts: bool) -> str:
    """``text`` without case, accents, spaces, punctuation and a closing legal form —
    umlauts spelled out (``ue``) or dropped to their letter (``u``)."""
    if umlauts:
        text = text.translate(_UMLAUTS)
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = _LEGAL_FORM.sub("", text.strip())
    return _NOT_A_LETTER.sub("", text)


def matches(given: str, names: Iterable[str]) -> bool:
    """Whether ``given`` names the object known by ``names`` (module doc)."""
    names = [name for name in names if name]
    for umlauts in (True, False):
        flat = _flat(given, umlauts=umlauts)
        if not flat:
            continue
        known = [_flat(name, umlauts=umlauts) for name in names]
        if flat in known:
            return True
        if len(flat) >= PART_LENGTH and any(c.isalpha() for c in flat):
            if any(flat in name for name in known):
                return True
    return False


@dataclass(frozen=True)
class Known:
    """An object as people name it: ``shown`` is how it is told, ``names`` all it goes by."""

    shown: str
    names: tuple[str, ...]


async def event(session: AsyncSession, event_id: int) -> Known:
    row = await get_or_404(session, Event, event_id)
    return Known(row.title, (row.title, row.slug))


async def club(session: AsyncSession, club_id: int) -> Known:
    row = await get_or_404(session, Club, club_id)
    return Known(row.name, (row.name, row.short_name, row.slug))


async def series(session: AsyncSession, series_id: int) -> Known:
    row = await get_or_404(session, Series, series_id)
    return Known(row.name, (row.name, row.short_name, row.slug))


async def person(session: AsyncSession, person_id: int) -> Known:
    row = await get_or_404(session, Person, person_id)
    full = f"{row.first_name} {row.last_name}"
    return Known(full, (full, f"{row.last_name} {row.first_name}"))


async def user(session: AsyncSession, user_id: int) -> Known:
    row = await get_or_404(session, User, user_id)
    return Known(row.display_name, (row.display_name, row.email))


async def post(session: AsyncSession, post_id: int) -> Known:
    row = await get_or_404(session, Post, post_id)
    return Known(row.title, (row.title, row.slug))
