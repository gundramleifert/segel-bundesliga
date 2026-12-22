from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.auth import User
    from app.models.org import Club, Team
    from app.models.racing import Boat, Flight


class EventStatus(StrEnum):
    """Where an event stands **sportingly** — deliberately not whether it is public.

    ``planned`` → ``live`` → ``final``, with ``cancelled`` as the way out. Publication is
    a separate flag (``published``): the two are orthogonal, so a published event can still
    be ``planned``, and a draft can be worked on for weeks without anyone seeing it. See
    ``app/services/event_readiness.py`` for what has to be true before an event may go
    ``live``.
    """

    PLANNED = "planned"
    LIVE = "live"
    FINAL = "final"
    CANCELLED = "cancelled"


class ResultsSource(StrEnum):
    """Where an event's results come from (Story VA-14) — entered here, or scored on SAP
    Sailing and taken from there (Story WL-5). For an event on SAP the site refuses result
    entry: two places to type a result would be two results."""

    SITE = "site"
    SAP = "sap"


class EventTerm(StrEnum):
    """What a league calls the numbered events of a series (decided 2026-11-19): the
    1. and 2. Liga a *Spieltag* (Matchday), the Junioren-Liga an *Act*, the DSL-Pokal
    neither — there an event is its name. A series without a league says its event's name
    too. Only the screen's word; the code keeps ``matchday`` throughout."""

    MATCHDAY = "matchday"
    ACT = "act"
    NAME = "name"


class League(Base, TimestampMixin):
    """A competition that runs year after year: DSBL, Junioren-Liga, DSL-Pokal.

    The public site is built around it (``docs/site-structure.md``): ``/dsbl`` is the
    league's page, and what it shows is the league's series of the current year — for the
    DSBL two of them, the 1. and 2. Liga, sailed at the same acts. A series names its year;
    the league is what links the years together.

    A series need not belong to one: a club's own competition has no league, and neither
    has a standalone event.
    """

    __tablename__ = "league"

    id: Mapped[int] = mapped_column(primary_key=True)
    # The address on the public site — `/dsbl`, `/junioren-liga` — so it is stable.
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    short_name: Mapped[str] = mapped_column(String(48))
    name: Mapped[str] = mapped_column(String(160))
    # One line under the league's name where the leagues are listed side by side.
    tagline: Mapped[str | None] = mapped_column(String(200), default=None)
    # The order of the top navigation row.
    position: Mapped[int] = mapped_column(default=0, server_default="0")
    # What its series call their numbered events on screen (`EventTerm`).
    event_term: Mapped[str] = mapped_column(
        String(16), default=EventTerm.NAME, server_default=EventTerm.NAME
    )

    series: Mapped[list[Series]] = relationship(back_populates="league")


class Series(Base, TimestampMixin):
    """A series: a set of events that are scored together.

    "1st Sailing Bundesliga 2026", "Juniors 2026", "Sailing Champions League 2026". The
    name carries the year — a series **is** the competition for a given year. The earlier
    split into league and season was redundant: it always meant a given year's league
    anyway, and clubs had to be reassigned every year regardless.

    As a rule, the same clubs enter every event. If one misses an event, it gets
    **field size + 1** there — the same logic as an unsailed race, see
    ``app/services/standings.py``.

    Scoring parameters hang off the series, not the code: women's and youth series score
    differently, and regulations change between years.
    """

    __tablename__ = "series"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    # The full name including the year: "1st Sailing Bundesliga 2026".
    name: Mapped[str] = mapped_column(String(160))
    short_name: Mapped[str] = mapped_column(String(48))
    # For sorting and finding the current series.
    year: Mapped[int | None] = mapped_column(default=None, index=True)
    # The series' date range — same as for an event. Both are optional: when creating one,
    # often only the name is settled yet.
    starts_on: Mapped[date | None] = mapped_column(Date, default=None)
    ends_on: Mapped[date | None] = mapped_column(Date, default=None)
    # Rank within a year: 1 for the top division, 2 for the second.
    level: Mapped[int | None] = mapped_column(default=None)
    scoring: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    # The league this is a year of. Empty for a competition that belongs to none.
    league_id: Mapped[int | None] = mapped_column(ForeignKey("league.id"), index=True, default=None)
    # Whether the series is visible on the public site. A series is planned long before
    # anyone should see it: clubs get assigned, dates move, the name is still being argued
    # over. Publishing is therefore an explicit act — and it locks nothing, a published
    # series stays fully editable.
    published: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    # How many people a club registers for this series (Story V-1). The maximum is
    # enforced when a squad is saved; the minimum is guidance the club screen shows.
    squad_min: Mapped[int] = mapped_column(default=4, server_default="4")
    squad_max: Mapped[int] = mapped_column(default=10, server_default="10")
    # The oldest age class that may sail (Story V-18): the juniors' 23 in 2027 — the year
    # minus the year of birth. Empty: no limit. Only marks, never refuses.
    max_age_class: Mapped[int | None] = mapped_column(default=None)
    # Free-text description for the public standings page, written and rendered as
    # Markdown. Longer than a club's — this is where the scoring can be explained, sponsors
    # thanked, or a season recapped, so `Text` rather than a bounded `String`.
    description: Mapped[str | None] = mapped_column(Text, default=None)

    # Loaded with every series (one more query, never a join that changes the SQL): every
    # `SeriesOut` says its league's `event_term`, and a lazy load
    # in an async session is an error, not a query.
    league: Mapped[League | None] = relationship(back_populates="series", lazy="selectin")
    events: Mapped[list[Event]] = relationship(back_populates="series")
    teams: Mapped[list[Team]] = relationship(back_populates="series")


class Venue(Base, TimestampMixin):
    __tablename__ = "venue"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(160))
    city: Mapped[str] = mapped_column(String(120))
    water: Mapped[str | None] = mapped_column(String(120), default=None)
    lat: Mapped[float | None] = mapped_column(Numeric(9, 6), default=None)
    lon: Mapped[float | None] = mapped_column(Numeric(9, 6), default=None)

    events: Mapped[list[Event]] = relationship(back_populates="venue")


class Event(Base, TimestampMixin):
    """An event.

    The normal case is an **act of a series**: then ``series_id`` and ``matchday`` are
    set, and the results count toward the series standings.

    But an event can also **stand on its own** — a cup, a training weekend, an invitational
    regatta. Then the series stays empty; it shows up in the calendar but flows into no
    series standings.
    """

    __tablename__ = "event"
    # Only applies to acts of a series; for standalone events these columns are NULL, and
    # multiple NULL combinations aren't considered equal in SQL.
    __table_args__ = (UniqueConstraint("series_id", "matchday"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(200))
    # Which act of the series this is. Only assigned for series events.
    matchday: Mapped[int | None] = mapped_column(default=None)

    # The matchday's format. Everything else follows from this: 18 teams on 6 boats means
    # 3 races per flight, 17 teams still 3 (with one empty slot), 12 teams on 6 boats
    # only 2.
    team_count: Mapped[int] = mapped_column(default=18)
    boat_count: Mapped[int] = mapped_column(default=6)
    flight_count: Mapped[int] = mapped_column(default=16)
    # How many teams one club may enter (Story VA-13): one is the normal case; a
    # Junioren-Liga act has clubs sailing `KiYC 1` and `KiYC 2`.
    teams_per_club: Mapped[int] = mapped_column(default=1, server_default="1")
    # How many people a club fields for this matchday. They must come from the team's
    # squad (Story V-2). A guideline, not a hard limit.
    crew_size: Mapped[int] = mapped_column(default=4)
    # The squad's size for an event that belongs to **no** series — its squad hangs off
    # the entry itself (Story V-1). Ignored for an event within a series, whose series
    # carries the limits.
    squad_min: Mapped[int] = mapped_column(default=4, server_default="4")
    squad_max: Mapped[int] = mapped_column(default=10, server_default="10")

    # Optional, like every other part of the setup: an event must be **savable while
    # incomplete** (a date still being negotiated with the host is the normal early
    # state). Missing dates are one of the reasons the event isn't ready to start yet —
    # see ``app/services/event_readiness.py``.
    starts_on: Mapped[date | None] = mapped_column(Date, default=None)
    ends_on: Mapped[date | None] = mapped_column(Date, default=None)
    status: Mapped[str] = mapped_column(String(16), default=EventStatus.PLANNED)
    # Public visibility, orthogonal to ``status``: an event is published when the calendar
    # entry should be readable, which is usually long before it goes ``live``, and
    # publishing never freezes anything. What freezes the setup is the **first race** —
    # see ``app/services/event_readiness.py::configuration_frozen``.
    published: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")

    # Empty when the event stands on its own.
    series_id: Mapped[int | None] = mapped_column(ForeignKey("series.id"), index=True, default=None)
    # The venue is often not yet settled when creating an event — the host and date
    # usually already are.
    venue_id: Mapped[int | None] = mapped_column(ForeignKey("venue.id"), index=True, default=None)
    # The hosting club. Not the same as the venue: DTYC hosts in Tutzing, but a club can
    # also host elsewhere.
    host_club_id: Mapped[int | None] = mapped_column(
        ForeignKey("club.id"), index=True, default=None
    )
    # The event's own logo. If missing, the host club's crest is shown instead.
    logo_url: Mapped[str | None] = mapped_column(String(300), default=None)
    #: Set when the live view is hosted elsewhere (SAP Sailing, a club's own page): the
    #: site's live links lead there instead of to the internal map (Story L-1).
    live_url: Mapped[str | None] = mapped_column(String(300), default=None)

    # How this event's pairing list is printed (Story B-3) — font size, landscape, whether
    # the per-team pages are included. JSON like ``Series.scoring``, and for the same
    # reason: a handful of print settings that nothing queries or sorts by do not each earn
    # a column. Empty is the normal case and means "whatever the configuration implies";
    # ``app/pairing/pdf.py::PrintSettings`` reads it and tolerates anything unexpected in
    # it, because a sheet that will not print is worse than one printed at the wrong size.
    print_settings: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)

    # SAP Sailing access is a value per regatta, not a global secret.
    sap_leaderboard: Mapped[str | None] = mapped_column(String(200), default=None)
    # The last time this event's results were read from SAP, and what went wrong the last
    # time it failed (cleared by the next success) — so a stale page says so (review 6.3).
    sap_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    sap_sync_error: Mapped[str | None] = mapped_column(String(300), default=None)
    # The SAP server that leaderboard lives on — its site, ``https://hnv.sapsailing.com``:
    # an imported act's is the host it came from, a sent one's our configured server. The
    # credit under the act links its results there (Story B-21).
    sap_server: Mapped[str | None] = mapped_column(String(200), default=None)
    # SAP's id of the event the leaderboard belongs to — its event page is where the credit
    # leads (B-21): kept from ``createEvent`` on a send, found in the event list on import.
    sap_event_id: Mapped[str | None] = mapped_column(String(64), default=None)
    # Where SAP's net points are not ours, as of the last fetch — ``{"team_id", "team",
    # "ours", "theirs"}`` per team; empty when they agree. Ours stand; this is shown to whoever
    # runs the event, never taken (Story WL-5, J-10.9). JSON, like ``print_settings``:
    # nothing queries it.
    sap_differences: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, default=None)
    results_source: Mapped[str] = mapped_column(
        String(8), default=ResultsSource.SITE, server_default=ResultsSource.SITE
    )
    # The links of the event's chat groups, ``{ChatGroup: "https://…"}`` (Story VA-16):
    # the groups stay on WhatsApp, the event keeps where to find them. Each is shown only
    # to its group (`app/services/chat_groups.py`), never in the public event. JSON, like
    # ``print_settings``: nothing queries it.
    chat_groups: Mapped[dict[str, str] | None] = mapped_column(JSON, default=None)

    @property
    def races_per_flight(self) -> int:
        """How many races a flight comprises, so every team sails exactly once."""
        if self.boat_count < 1:
            raise ValueError("A matchday needs at least one boat")
        return -(-self.team_count // self.boat_count)

    @property
    def races_total(self) -> int:
        return self.races_per_flight * self.flight_count

    series: Mapped[Series | None] = relationship(back_populates="events")
    venue: Mapped[Venue | None] = relationship(back_populates="events")
    host_club: Mapped[Club | None] = relationship()
    # The clubs entered in this event. The pairing list hangs off the event — and so do
    # the teams that appear in it.
    teams: Mapped[list[Team]] = relationship(back_populates="event")
    flights: Mapped[list[Flight]] = relationship(
        back_populates="event", cascade="all, delete-orphan", order_by="Flight.number"
    )
    boats: Mapped[list[Boat]] = relationship(
        back_populates="event", cascade="all, delete-orphan", order_by="Boat.number"
    )
    announcements: Mapped[list[EventAnnouncement]] = relationship(
        back_populates="event", cascade="all, delete-orphan"
    )
    documents: Mapped[list[EventDocument]] = relationship(
        back_populates="event", cascade="all, delete-orphan", order_by="EventDocument.position"
    )


class EventDocumentKind(StrEnum):
    """What an event document is, as far as its title tells (Story A-14)."""

    NOTICE_OF_RACE = "notice_of_race"
    SAILING_INSTRUCTIONS = "sailing_instructions"
    NOTICE = "notice"
    OTHER = "other"


class EventDocument(Base, TimestampMixin):
    """A document on an event's notice board — notice of race, sailing instructions, a
    notice to competitors (Story A-14) — or on a **series'** notice board, the season's
    own: the notice of race of a whole league year is no one act's. Exactly one of the two.

    A **link**, not a copy: the file stays where it was published (Manage2Sail today), so
    the version a competitor reads here is the one the organizer published there. An
    imported document is keyed by an ``ExternalId`` like everything else imported.
    """

    __tablename__ = "event_document"
    __table_args__ = (
        CheckConstraint("(event_id IS NULL) <> (series_id IS NULL)", name="one_owner"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int | None] = mapped_column(ForeignKey("event.id"), index=True)
    series_id: Mapped[int | None] = mapped_column(ForeignKey("series.id"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    kind: Mapped[str] = mapped_column(String(32), default=EventDocumentKind.OTHER)
    url: Mapped[str] = mapped_column(String(500))
    # The file's extension as the source reports it — "pdf", "docx" — for the icon.
    extension: Mapped[str | None] = mapped_column(String(16), default=None)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    # The source's own order on its notice board.
    position: Mapped[int] = mapped_column(default=0)

    event: Mapped[Event | None] = relationship(back_populates="documents")


class AnnouncementIssuer(StrEnum):
    """Who an announcement speaks for (Story VA-11) — each one a relation on the event.

    A hearing notice reads differently from the committee's "last race of the day", so
    the issuer is shown with the text; one person holding several relations chooses.
    """

    RACE_COMMITTEE = "race_committee"
    JURY = "jury"
    ORGANIZER = "organizer"


class ChatGroup(StrEnum):
    """An event's chat groups (Story VA-16) — each one's link is shown to its members."""

    UMPIRES = "umpires"
    ORGANIZATION = "organization"
    SAILORS = "sailors"


class EventAnnouncement(Base, TimestampMixin):
    """A notice the race committee, the jury or the organizer publishes on an event's
    notice board during the day — first warning signal at 10:30, a hearing at 17:00
    (Story VA-11).

    Plain text, not HTML: a notice is typed on a phone on the water, and plain text needs
    no cleaner between the form and the public page. Retracted by deleting it. When it went
    up is ``created_at``.
    """

    __tablename__ = "event_announcement"
    __table_args__ = (UniqueConstraint("event_id", "number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("event.id"), index=True)
    # "Notice 3": numbered per event, 1, 2, 3 … in the order published, so a sailor can
    # name the one they mean. Assigned in the insert itself (``publish_announcement``).
    number: Mapped[int]
    issuer: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text, default="")
    # Who published it. The account may go; the notice stays, unsigned.
    author_id: Mapped[int | None] = mapped_column(
        ForeignKey("app_user.id", ondelete="SET NULL"), index=True, default=None
    )

    event: Mapped[Event] = relationship(back_populates="announcements")
    author: Mapped[User | None] = relationship()
