"""What the site is, and its own pages — Stories A-16, R-4, A-17, B-24.

``GET /api/site`` is every visitor's first request: the frontend's frame, footer, home
page and title read it, so nothing of one site is named in the code
(`docs/club-site-architecture.md`). The pages are the site's editorial's — the site's
``editor`` (and ``admin`` through the model); the settings its ``admin``'s. Queries live in
`app/services/site.py`.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import require_admin, require_editor
from app.db import get_session
from app.models import SitePage, SiteSettings
from app.schemas.site import (
    OldAddress,
    PageAdmin,
    PageCreate,
    PageLink,
    PageOut,
    PagePicture,
    PageSummary,
    PageUpdate,
    SiteAbout,
    SiteClub,
    SiteOut,
    SiteUpdate,
)
from app.services import media
from app.services import site as service

router = APIRouter(prefix="/api/site", tags=["site"])
admin_router = APIRouter(prefix="/api/admin/site", tags=["admin"])


async def _site_out(session: AsyncSession, row: SiteSettings) -> SiteOut:
    def published(page: SitePage | None) -> PageLink | None:
        return PageLink.model_validate(page) if page is not None and page.published else None

    return SiteOut(
        name=row.name or "",
        short_name=row.short_name or "",
        logo_url=row.logo_url,
        accent=row.accent,
        contact_email=row.contact_email,
        press_email=row.press_email,
        address=row.address,
        legal_notice=published(row.legal_notice_page),
        privacy=published(row.privacy_page),
        club=SiteClub.model_validate(row.club) if row.club is not None else None,
        pages=[PageLink.model_validate(p) for p in await service.top_pages(session)],
        about=SiteAbout.model_validate(row.about) if row.about else None,
    )


def _picture(page: SitePage) -> PagePicture | None:
    item = page.media
    if item is None:
        return None
    return PagePicture(
        url=item.url,
        srcset=media.srcset(item),
        alt=item.alt,
        width=item.width,
        height=item.height,
        credit=item.credit,
    )


def _summary(page: SitePage) -> PageSummary:
    return PageSummary(
        id=page.id,
        slug=page.slug,
        title=page.title,
        preview=page.preview,
        parent_id=page.parent_id,
        position=page.position,
        picture=_picture(page),
        shows_feeds=page.shows_feeds,
    )


def _admin(page: SitePage) -> PageAdmin:
    return PageAdmin(
        **_summary(page).model_dump(),
        body=page.body,
        media_id=page.media_id,
        published=page.published,
        updated_at=page.updated_at,
    )


# ---------------------------------------------------------------- public


@router.get("", response_model=SiteOut, summary="What the site is")
async def get_site(session: AsyncSession = Depends(get_session)) -> SiteOut:
    """Name, logo, contact, the legal pages, the club whose site it is, the top row's pages
    (Story A-16). Empty on a fresh installation that has no settings yet."""
    return await _site_out(session, await service.settings(session))


@router.get("/pages", response_model=list[PageSummary], summary="The site's published pages")
async def list_pages(session: AsyncSession = Depends(get_session)) -> list[PageSummary]:
    """Every published page in their order, without text — the home page's chapters are
    the ones without a parent (Story B-24). The legal pages are the footer's, not here."""
    return [_summary(p) for p in await service.published_pages(session)]


@router.get("/pages/{slug}", response_model=PageOut, summary="One published page")
async def get_page(slug: str, session: AsyncSession = Depends(get_session)) -> PageOut:
    """The page at ``/<slug>`` with its text and its published children; 404 for a draft
    and for a path no page has — the frontend then asks ``/api/site/old-address``."""
    page = await service.published_page(session, slug)
    parent = await session.get(SitePage, page.parent_id) if page.parent_id else None
    return PageOut(
        **_summary(page).model_dump(),
        body=await media.for_readers(session, page.body),
        parent=PageLink.model_validate(parent) if parent is not None and parent.published else None,
        children=[_summary(c) for c in await service.children(session, page.id)],
    )


@router.get("/old-address", response_model=OldAddress, summary="Where an old address leads")
async def old_address(
    path: str = Query(max_length=2000, description="The path asked for, e.g. /2026/06/01/cup/"),
    session: AsyncSession = Depends(get_session),
) -> OldAddress:
    """An address the site once had — a WordPress permalink, a page's former path — and
    the current address of what it became (Story A-17). 404 for any other path."""
    return OldAddress(to=await service.old_address(session, path))


# ---------------------------------------------------------------- the site's admin


@admin_router.put(
    "",
    response_model=SiteOut,
    summary="Change what the site is",
    dependencies=[Depends(require_admin)],
)
async def update_site(body: SiteUpdate, session: AsyncSession = Depends(get_session)) -> SiteOut:
    """The whole settings row (Story A-16) — the site's admin only."""
    return await _site_out(session, await service.save_settings(session, body.model_dump()))


# ---------------------------------------------------------------- editorial


@admin_router.get(
    "/pages",
    response_model=list[PageAdmin],
    summary="Every page, drafts too",
    dependencies=[Depends(require_editor)],
)
async def admin_list_pages(session: AsyncSession = Depends(get_session)) -> list[PageAdmin]:
    return [_admin(p) for p in await service.all_pages(session)]


@admin_router.post(
    "/pages",
    response_model=PageAdmin,
    status_code=status.HTTP_201_CREATED,
    summary="Write a new page",
    dependencies=[Depends(require_editor)],
)
async def create_page(body: PageCreate, session: AsyncSession = Depends(get_session)) -> PageAdmin:
    """A new page, a draft unless published (Story R-4). Its path is made from the title
    unless one is given; a path the app uses itself is refused."""
    fields = body.model_dump()
    return _admin(await service.save_page(session, SitePage(), fields))


@admin_router.patch(
    "/pages/{page_id}",
    response_model=PageAdmin,
    summary="Change a page",
    dependencies=[Depends(require_editor)],
)
async def update_page(
    page_id: int, body: PageUpdate, session: AsyncSession = Depends(get_session)
) -> PageAdmin:
    """Only what is sent changes. A new path leaves the old one leading here; the legal
    notice and the privacy policy cannot be unpublished."""
    row = await service.page(session, page_id)
    return _admin(await service.save_page(session, row, body.model_dump(exclude_unset=True)))


@admin_router.delete(
    "/pages/{page_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a page",
    dependencies=[Depends(require_editor)],
)
async def delete_page(page_id: int, session: AsyncSession = Depends(get_session)) -> Response:
    """Its children move up to its parent. Never the legal notice or the privacy policy."""
    await service.delete_page(session, await service.page(session, page_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
