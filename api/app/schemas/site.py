"""What `GET /api/site` and the pages' routes answer and take — Stories A-16, R-4, B-24.

The contract the frontend and the WordPress import build on (`docs/club-site-architecture.md`
§ API). Every name and text of a site comes through here, never from the code.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator


class SiteClub(BaseModel):
    """The club whose site this is."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    slug: str
    name: str
    short_name: str


class PageLink(BaseModel):
    """A page as a link: the top row's entry, a page's parent."""

    model_config = ConfigDict(from_attributes=True)

    slug: str
    title: str

    @computed_field  # type: ignore[prop-decorator]
    @property
    def path(self) -> str:
        """Where it is: ``/<slug>``, flat — a child's too."""
        return f"/{self.slug}"


class Localized(BaseModel):
    """A text in both of the site's languages — content that stands where interface copy
    would (a home page's chapter), so it is given in both."""

    en: str
    de: str


class AboutPhoto(BaseModel):
    """A picture the installation ships (`web/public/`), in its sizes."""

    src: str
    srcset: str | None = None


class BoardMember(BaseModel):
    name: str
    role: Localized
    photo: AboutPhoto | None = None


class SiteAbout(BaseModel):
    """What the site says about itself on its home page (Story A-16) — content, from the
    settings row, never the code. Each text may be missing; the page leaves it out."""

    founded: Localized | None = None
    history: Localized | None = None
    record: Localized | None = None
    #: What the site offers clubs — the home page's *For clubs* chapter and the footer.
    service: Localized | None = None
    board: list[BoardMember] = Field(default_factory=list)


class LeagueAbout(BaseModel):
    """What a league is and what is at stake (Story A-16) — the league's row."""

    intro: Localized
    facts: list[Localized] = Field(default_factory=list)


class SiteOut(BaseModel):
    """What the site is — the first request of every visitor (Story A-16). Empty strings
    and ``null`` on a fresh installation that has no settings yet."""

    name: str = Field(description="The full name — the legal notice's, the home page's heading.")
    short_name: str = Field(description="The top row's, the crumb's and the browser tab's name.")
    logo_url: str | None = Field(
        default=None, description="A file the installation ships, or a library picture."
    )
    accent: str | None = Field(
        default=None, description="`#rrggbb` over the stylesheet's accent; null keeps it."
    )
    contact_email: str | None = None
    press_email: str | None = None
    address: str | None = Field(default=None, description="Postal address, one line per line.")
    legal_notice: PageLink | None = Field(
        default=None, description="The page that is the legal notice (§ 5 DDG), e.g. `/impressum`."
    )
    privacy: PageLink | None = Field(
        default=None, description="The page that is the privacy policy, e.g. `/datenschutz`."
    )
    club: SiteClub | None = Field(
        default=None,
        description="The club whose site this is: then `/` is the club's home (Story B-24).",
    )
    pages: list[PageLink] = Field(
        default_factory=list,
        description="The published top pages, in their order — the top row's entries.",
    )
    about: SiteAbout | None = Field(
        default=None, description="What the home page says about the site; null: nothing."
    )


Email = Annotated[str | None, Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+$")]


class SiteUpdate(BaseModel):
    """The whole settings row, as the site's admin saves it (Story A-16)."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=200)
    short_name: str = Field(min_length=1, max_length=80)
    logo_url: str | None = Field(default=None, max_length=500)
    accent: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    contact_email: Email = None
    press_email: Email = None
    address: str | None = Field(default=None, max_length=500)
    legal_notice_page_id: int | None = Field(
        default=None, description="A published page of the site's: its legal notice."
    )
    privacy_page_id: int | None = Field(
        default=None, description="A published page of the site's: its privacy policy."
    )
    club_id: int | None = None

    @field_validator("logo_url", "accent", "contact_email", "press_email", "address", mode="before")
    @classmethod
    def _none_if_empty(cls, value: str | None) -> str | None:
        return value or None


class PagePicture(BaseModel):
    """A page's picture from the library, in every size it is served."""

    url: str
    srcset: str
    alt: str
    width: int
    height: int
    credit: str | None = None


class PageSummary(BaseModel):
    """A page as a chapter, an entry or a child shows it — no text."""

    id: int
    slug: str
    title: str
    preview: str | None = None
    parent_id: int | None = None
    position: int = 0
    picture: PagePicture | None = None
    shows_feeds: bool = Field(
        default=False, description="Lists the news gathered from feeds under its text (R-5)."
    )


class PageOut(PageSummary):
    """A published page as its own page shows it (Story B-24)."""

    body: str = Field(description="Cleaned HTML, library pictures with their sizes and credit.")
    parent: PageLink | None = None
    children: list[PageSummary] = Field(
        default_factory=list, description="Its published children, in their order."
    )


class PageAdmin(PageSummary):
    """A page as editorial keeps it — drafts too, the text as stored."""

    body: str
    media_id: int | None = None
    published: bool
    updated_at: datetime


Title = Annotated[str, Field(min_length=1, max_length=200)]
Slug = Annotated[str | None, Field(max_length=120)]
Preview = Annotated[str | None, Field(max_length=600)]
Body = Annotated[str, Field(max_length=100_000)]


class PageCreate(BaseModel):
    """A new page. Its address is made from the title unless one is given."""

    model_config = ConfigDict(str_strip_whitespace=True)

    title: Title
    slug: Slug = None
    preview: Preview = None
    body: Body = ""
    media_id: int | None = None
    position: int = 0
    parent_id: int | None = None
    published: bool = False
    shows_feeds: bool = False


class PageUpdate(BaseModel):
    """Only what is sent changes; an explicit ``null`` for a required field is a 422."""

    model_config = ConfigDict(str_strip_whitespace=True)

    title: Title = None  # type: ignore[assignment]
    slug: Slug = None
    preview: Preview = None
    body: Body = None  # type: ignore[assignment]
    media_id: int | None = None
    position: int = None  # type: ignore[assignment]
    parent_id: int | None = None
    published: bool = None  # type: ignore[assignment]
    shows_feeds: bool = None  # type: ignore[assignment]


class OldAddress(BaseModel):
    """Where an address of the club's former site leads now (Story A-17)."""

    to: str
