"""Story B-28: what a shared link and a search engine see without running the page —
an article's head tags, and ``/sitemap.xml`` (``app/services/share.py``)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.services import share

router = APIRouter(tags=["public"])

#: Read by Caddy and crawlers, changed by editorial now and then.
_CACHE = {"Cache-Control": "public, max-age=300"}


@router.get(
    "/api/share/head",
    response_class=HTMLResponse,
    summary="The head tags of a post's page, for link previews",
)
async def get_share_head(
    path: str = Query(max_length=300, description="The page's path, e.g. /1-liga/news/<slug>"),
    session: AsyncSession = Depends(get_session),
) -> HTMLResponse:
    """A published post's title, description and Open Graph tags; empty — never an error —
    for anything else, since Caddy includes the answer into ``index.html`` as it is."""
    return HTMLResponse(await share.head(session, path), headers=_CACHE)


@router.get("/sitemap.xml", summary="The public pages, for search engines (sitemaps.org)")
async def get_sitemap(session: AsyncSession = Depends(get_session)) -> Response:
    """Published data only."""
    return Response(await share.sitemap(session), media_type="application/xml", headers=_CACHE)
