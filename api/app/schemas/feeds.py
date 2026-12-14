"""The news of other sites, gathered from their feeds — Stories R-5, B-25
(`docs/club-site-architecture.md` § 4)."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.site import SiteClub


class FeedSource(BaseModel):
    """A feed as a reader sees it: the label beside a headline, the list's choice."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    label: str
    club: SiteClub | None = None


class FeedItemSource(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    label: str


class FeedItemOut(BaseModel):
    """One gathered headline — its link leads to the article on its own site."""

    id: int
    title: str
    link: str
    summary: str | None = Field(default=None, description="The feed's own, plain text, short.")
    published_at: datetime
    source: FeedItemSource


class FeedAdmin(FeedSource):
    """A feed as editorial keeps it, with how its last fetch went (Story R-5)."""

    url: str
    club_id: int | None = None
    position: int
    fetched_at: datetime | None = None
    error: str | None = Field(
        default=None,
        description="Why the last fetch failed: invalid, not-public, unreachable, "
        "too-large, not-a-feed; empty after a good one.",
    )
    error_detail: str | None = Field(default=None, description="What the other side said.")
    item_count: int


Url = Annotated[str, Field(min_length=1, max_length=2000)]
Label = Annotated[str, Field(min_length=1, max_length=80)]


class FeedCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    url: Url
    label: Label
    club_id: int | None = None
    position: int = 0


class FeedUpdate(BaseModel):
    """Only what is sent changes. Another address forgets what the old one gave."""

    model_config = ConfigDict(str_strip_whitespace=True)

    url: Url = None  # type: ignore[assignment]
    label: Label = None  # type: ignore[assignment]
    club_id: int | None = None
    position: int = None  # type: ignore[assignment]
