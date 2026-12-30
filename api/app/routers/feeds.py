"""The news of other sites, gathered from their feeds — Stories R-5, B-25.

The public reads the headlines and the list of sources; the site's editorial (``editor``,
and ``admin`` through the model) keeps the feeds. Queries live in `app/services/feeds.py`;
the hourly fetching runs there too, started in `app/main.py`.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import require_editor
from app.db import get_session
from app.filters import FeedItemFilter
from app.listing import ListDepends
from app.models import Feed, FeedItem
from app.pagination import Page, PageInput, PageParams, paginate
from app.schemas.feeds import (
    FeedAdmin,
    FeedCreate,
    FeedItemOut,
    FeedItemSource,
    FeedSource,
    FeedUpdate,
)
from app.services import feeds as service

router = APIRouter(prefix="/api/site", tags=["site"])
admin_router = APIRouter(prefix="/api/admin/site/feeds", tags=["admin"])
#: The site's editorial — never a series' or an event's editor: the feeds are the site's.
EDITORIAL = [Depends(require_editor)]


def _admin(feed: Feed, count: int) -> FeedAdmin:
    return FeedAdmin(
        **FeedSource.model_validate(feed).model_dump(),
        url=feed.url,
        club_id=feed.club_id,
        position=feed.position,
        fetched_at=feed.fetched_at,
        error=feed.error,
        error_detail=feed.error_detail,
        item_count=count,
    )


def _item(item: FeedItem) -> FeedItemOut:
    return FeedItemOut(
        id=item.id,
        title=item.title,
        link=item.link,
        summary=item.summary,
        published_at=item.published_at,
        source=FeedItemSource.model_validate(item.feed),
    )


# ---------------------------------------------------------------- public


@router.get("/feeds", response_model=list[FeedSource], summary="The feeds the site gathers")
async def list_feed_sources(session: AsyncSession = Depends(get_session)) -> list[FeedSource]:
    """Their labels in their order — the list's choice of source (Story B-25)."""
    return [FeedSource.model_validate(f) for f in await service.sources(session)]


@router.get(
    "/feed-items", response_model=Page[FeedItemOut], summary="The headlines gathered from feeds"
)
async def list_feed_items(
    filters: FeedItemFilter = ListDepends(FeedItemFilter),
    params: PageParams = PageInput,
    session: AsyncSession = Depends(get_session),
) -> Page[FeedItemOut]:
    """Newest first, a page at a time; ``feed_id`` narrows to one source (Story B-25).
    Each links out — nothing of the article is kept but its feed's short summary."""
    return await paginate(
        session,
        filters.sort(filters.filter(service.items())),
        params,
        transformer=lambda rows: [_item(r) for r in rows],
    )


# ---------------------------------------------------------------- editorial


@admin_router.get(
    "",
    response_model=list[FeedAdmin],
    dependencies=EDITORIAL,
    summary="The feeds, with their status",
)
async def admin_list_feeds(session: AsyncSession = Depends(get_session)) -> list[FeedAdmin]:
    """Each with when it was last fetched, its last error and its headlines' count."""
    return [_admin(f, n) for f, n in await service.all_feeds(session)]


@admin_router.post(
    "",
    response_model=FeedAdmin,
    status_code=status.HTTP_201_CREATED,
    dependencies=EDITORIAL,
    summary="Add a feed",
)
async def create_feed(body: FeedCreate, session: AsyncSession = Depends(get_session)) -> FeedAdmin:
    """Not fetched yet: the next round does, or *fetch now* (Story R-5)."""
    return _admin(await service.save(session, Feed(), body.model_dump()), 0)


@admin_router.patch(
    "/{feed_id}", response_model=FeedAdmin, dependencies=EDITORIAL, summary="Change a feed"
)
async def update_feed(
    feed_id: int, body: FeedUpdate, session: AsyncSession = Depends(get_session)
) -> FeedAdmin:
    row = await service.feed(session, feed_id)
    row = await service.save(session, row, body.model_dump(exclude_unset=True))
    return _admin(row, await service.item_count(session, row.id))


@admin_router.delete(
    "/{feed_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=EDITORIAL,
    summary="Remove a feed",
)
async def delete_feed(feed_id: int, session: AsyncSession = Depends(get_session)) -> Response:
    """The feed and its headlines."""
    await service.remove(session, await service.feed(session, feed_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@admin_router.post(
    "/{feed_id}/fetch", response_model=FeedAdmin, dependencies=EDITORIAL, summary="Fetch a feed now"
)
async def fetch_feed(feed_id: int, session: AsyncSession = Depends(get_session)) -> FeedAdmin:
    """As the hourly round does, at once. A feed that fails answers 200 with its error —
    the failure is the feed's, not the request's."""
    row = await service.fetch_now(session, await service.feed(session, feed_id))
    return _admin(row, await service.item_count(session, row.id))
