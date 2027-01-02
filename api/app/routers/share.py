"""Story B-28: what a shared link and a search engine see without running the page —
an article's head tags, and ``/sitemap.xml`` (``app/services/share.py``) — and the two
service files a browser or a researcher asks the site for, ``/.well-known/security.txt``
and ``/manifest.webmanifest``, from the configuration."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_session
from app.problems import Problem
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


@router.get(
    "/.well-known/security.txt",
    response_class=PlainTextResponse,
    summary="Whom to tell about a security problem (RFC 9116)",
)
async def get_security_txt() -> PlainTextResponse:
    """``SBL_SECURITY_CONTACT``; without one there is no file (404) — never an address
    made up."""
    contact = (settings.security_contact or "").strip()
    if not contact:
        raise Problem(404, "http-404", "Not found")
    return PlainTextResponse(share.security_txt(contact), headers=_CACHE)


@router.get("/manifest.webmanifest", summary="The site as a web app (name and icons)")
async def get_manifest() -> JSONResponse:
    """The site's name from the configuration, the icons the SPA ships."""
    return JSONResponse(share.manifest(), media_type="application/manifest+json", headers=_CACHE)
