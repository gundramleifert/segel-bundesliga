"""One way to ask for part of a list, and one shape to answer with — Story A-13, on
`fastapi-pagination` (decided 2026-12-23, `docs/decisions.md` § Lists).

Every list endpoint that grows with the database takes the same two parameters
(``limit``, ``offset``) and answers with the same envelope, ``{items, total, limit,
offset}`` — the library's limit-offset page, which is exactly the shape the project had
built by hand. Lists bounded by their own subject — an event's participants, its boats, a
club's members — stay plain arrays: they have no page two, and an envelope would only cost
every caller an ``.items``.

A route reads::

    @router.get("", response_model=Page[ClubAdminOut])
    async def list_all_clubs(
        filters: ClubFilter = ListDepends(ClubFilter),
        params: PageParams = PageInput,
        session: AsyncSession = Depends(get_session),
    ) -> Page[ClubAdminOut]:
        stmt = filters.sort(filters.filter(select(Club)))
        return await paginate(
            session, stmt, params, transformer=lambda rows: _compose(session, rows)
        )

**Sorting, searching and filtering** are the list's :class:`app.listing.ListFilter` (on
`fastapi-filter`), applied to the statement before it reaches :func:`paginate`, which
counts and cuts **in the database**. A screen never fetches a page of everything and
filters or sorts it in the browser, which silently stops at the page's end
(`web/scripts/check-lists.mjs` keeps the frontend to that).

What this module adds to the library is only the project's numbers and the rules that are
easy to get wrong:

* **``total`` counts what the filter matched**, not what the table holds: the library
  counts over the *same* statement as the page, its ordering stripped.
* **An offset past the end is an empty page, not a 404.** Someone on page 8 of a list that
  just lost half its rows has not made an error.
* **A sort column that does not exist is refused**, never ignored (`app.listing`).
* **The transformer turns the page's rows into the answer's items** — sync or async, so a
  route that composes (a club's series, a series' clubs) does it for this page's rows only.
"""

from __future__ import annotations

import inspect
from collections.abc import Awaitable, Callable, Sequence
from typing import Any

from fastapi import Depends, Query
from fastapi_pagination.ext.sqlalchemy import apaginate
from fastapi_pagination.limit_offset import LimitOffsetPage, LimitOffsetParams
from pydantic import Field
from sqlalchemy import Select, func, or_
from sqlalchemy.ext.asyncio import AsyncSession

__all__ = ["Page", "PageInput", "PageParams", "apply_search", "empty_page", "paginate"]

# 25 fills a screen without filling a scrollbar; the cap keeps one client from asking for
# the whole table by way of a query parameter.
DEFAULT_LIMIT = 25
MAX_LIMIT = 100


class PageParams(LimitOffsetParams):
    """Which part of the list the caller asked for — the library's, with our numbers."""

    limit: int = Field(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT)
    offset: int = Field(0, ge=0)


class Page[T](LimitOffsetPage[T]):
    """One page of a list, and how much there is of it.

    ``total`` is in the body rather than in a header because the generated frontend client
    types the body: a count in ``X-Total-Count`` would arrive as a string nobody checks,
    and the screen that says "26-50 of 180" would need a second request to learn the 180.
    Named ``Page`` so the generated client keeps its ``PageClubAdminOut`` types.
    """

    __params_type__ = PageParams

    total: int = Field(ge=0, description="Rows matching the filter, not rows on this page")


def page_params(
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT, description="Rows per page"),
    offset: int = Query(0, ge=0, description="Rows to skip"),
) -> PageParams:
    # A function rather than ``Depends(PageParams)``: FastAPI drops a model field's
    # description from the query parameter, and the generated client documents these.
    return PageParams(limit=limit, offset=offset)


#: Use as ``params: PageParams = PageInput`` in a route signature.
PageInput = Depends(page_params)


async def paginate(
    session: AsyncSession,
    stmt: Select,
    params: PageParams,
    *,
    transformer: Callable[[Sequence[Any]], Sequence[Any] | Awaitable[Sequence[Any]]] | None = None,
) -> Any:
    """``stmt`` — narrowed and ordered by the list's filter — as one :class:`Page`, counted
    and cut by the database (the library's ``apaginate``); ``transformer`` turns this
    page's rows into the answer's items.

    The transformer is awaited whenever it answers an awaitable — the library tells a sync
    one from an async one by the function, so ``lambda rows: _compose(session, rows)``
    would reach the page as a coroutine."""

    async def items(rows: Sequence[Any]) -> Sequence[Any]:
        if transformer is None:
            return rows
        out = transformer(rows)
        return await out if inspect.isawaitable(out) else out

    return await apaginate(session, stmt, params, transformer=items, unique=False)


def empty_page(params: PageParams) -> Any:
    """A page of nothing — for a route that knows before asking that nothing matches."""
    return Page.create([], params, total=0)


def apply_search(stmt: Select, q: str | None, *columns: Any) -> Select:
    """Narrows ``stmt`` to rows where any of ``columns`` contains ``q``.

    Apply it to the statement **before** handing it to :func:`paginate`, so that ``total``
    counts what the search matched rather than what the table holds.

    One function rather than the same eight lines in every router, because each of its
    three decisions is one a copy got wrong at least once:

    * **Case-insensitive, matching anywhere in the field.** Someone searching for a club
      types the half of the name they remember, in whatever case the keyboard was in.
    * **A blank search is no search.** An empty or whitespace-only ``q`` returns the
      statement untouched. The tempting shortcut — letting it become a ``%%`` pattern —
      looks like "match everything" but silently drops every row whose searched columns
      are all NULL.
    * **A NULL column simply does not match**, which SQL gives us for free: a club with no
      city stays findable by its name.
    """
    term = (q or "").strip().lower()
    if not term:
        return stmt
    pattern = f"%{term}%"
    return stmt.where(or_(*(func.lower(column).like(pattern) for column in columns)))
