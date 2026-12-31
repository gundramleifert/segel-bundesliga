"""A person's own space (Stories S-5, S-6, S-11): their documents, their bank account and
the access tokens they give an AI assistant.

Both hang off the **account**, not the person record: a helper or a jury member may never
have sailed in a result, and still has a boat licence and costs to be paid back.
"""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import JSON, CheckConstraint, Date, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin

#: The largest document a person keeps — the same limit as a waiver scan or a receipt.
PERSONAL_DOCUMENT_MAX_BYTES = 10 * 1024 * 1024


class DocumentKind(StrEnum):
    """The label of a personal document — a fixed list, so an organizer can look for
    "boat licence" across people instead of reading free text."""

    BOAT_LICENCE_SEA = "boat_licence_sea"
    """Sportbootführerschein See."""

    BOAT_LICENCE_INLAND = "boat_licence_inland"
    """Sportbootführerschein Binnen."""

    RADIO_CERTIFICATE = "radio_certificate"
    """SRC, UBI or another radio operator's certificate."""

    FIRST_AID = "first_aid"

    JURY_LICENCE = "jury_licence"
    """A judge's or umpire's licence (DSV, World Sailing)."""

    RACE_OFFICER_LICENCE = "race_officer_licence"
    """A race officer's licence (DSV, World Sailing). Its own label, not one "official's
    licence" with the jury's: an organizer looking for the jury does not want the race
    officers."""

    OTHER = "other"
    """Anything else — then the title says what it is."""


class PersonalDocument(Base, TimestampMixin):
    """A licence or certificate a person keeps on the site (Story S-5).

    Stored under a random name like a waiver scan; the uploaded file name is only shown.
    Seen by the owner and the person's organizers (``app/services/personal.py``), and
    every look by anyone but the owner goes to the audit log.
    """

    __tablename__ = "personal_document"
    __table_args__ = (
        CheckConstraint(
            f"size_bytes > 0 AND size_bytes <= {PERSONAL_DOCUMENT_MAX_BYTES}",
            name="size_within_limit",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id"), index=True)
    kind: Mapped[str] = mapped_column(String(32))
    # Required for ``other``; for a listed kind a free addition ("SRC, issued in Kiel").
    title: Mapped[str | None] = mapped_column(String(200), default=None)
    # Empty: does not expire. Past: shown as expired, never hidden.
    valid_until: Mapped[date | None] = mapped_column(Date, default=None)
    stored_name: Mapped[str] = mapped_column(String(64), unique=True)
    original_name: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column()

    @property
    def expired(self) -> bool:
        return self.valid_until is not None and self.valid_until < date.today()


class BankAccount(Base, TimestampMixin):
    """Where a person's costs are paid back to (Story S-6) — one per account.

    Its own table rather than columns on ``User``, for the reason ``PasswordCredential``
    is: every serializer that lists an account reads ``User``, and none of them can carry
    an IBAN it never sees. A claim copies holder and IBAN at submission (Story F-2), so
    changing this later changes no claim already filed.
    """

    __tablename__ = "bank_account"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id"), unique=True)
    holder: Mapped[str] = mapped_column(String(160))
    # Compact form, validated by schwifty (country length, check digits, bank code).
    iban: Mapped[str] = mapped_column(String(34))
    bic: Mapped[str | None] = mapped_column(String(11), default=None)


class TokenScope(StrEnum):
    """What a personal access token may do (Story S-11, decided 2026-12-23)."""

    READ = "read"
    """Every reading operation the person may make — refused every writing one."""

    READ_WRITE = "read_write"
    """Everything the person may do, but the excluded operations (``app/mcp.py``)."""


class OAuthClient(Base, TimestampMixin):
    """An AI app registered to sign people in to the MCP endpoints (Story S-11, RFC 7591):
    its registration as the MCP SDK keeps it (``OAuthClientInformationFull``)."""

    __tablename__ = "oauth_client"

    client_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    info: Mapped[dict] = mapped_column(JSON)


class PersonalToken(Base, TimestampMixin):
    """A key a person gives an AI assistant to act with their rights on the MCP endpoint
    (Story S-11). Like an import key (``ImportKey``) only its SHA-256 is kept and the token
    itself is answered once; unlike one it belongs to a person, who alone lists and
    revokes it — revoking deletes the row, so the next call is refused."""

    __tablename__ = "personal_token"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("app_user.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    scope: Mapped[str] = mapped_column(String(16))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    # The token's first characters, so the person can tell two tokens apart in the list.
    prefix: Mapped[str] = mapped_column(String(16))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # The MCP areas it may be used on (``app/mcp_areas.py``); ``None``: every one, and the
    # whole set at ``/api/mcp``.
    areas: Mapped[list[str] | None] = mapped_column(JSON, default=None)
    # "Applies to": the one club, event or series a token of one area is narrowed to
    # (``app/services/token_scope.py``); ``None``: everything the area reaches.
    target_kind: Mapped[str | None] = mapped_column(String(16), default=None)
    target_id: Mapped[int | None] = mapped_column(default=None)
    # A grant made by signing in from an AI app (OAuth, ``app/services/oauth.py``): its
    # client, the endpoint asked for (RFC 8707), the refresh token's hash, and the access
    # token's own short life within ``expires_at``. Until the code is exchanged, the code's
    # hash, its PKCE challenge, the redirect it was asked for and its deadline.
    client_id: Mapped[str | None] = mapped_column(
        ForeignKey("oauth_client.client_id", ondelete="CASCADE"), index=True, default=None
    )
    resource: Mapped[str | None] = mapped_column(String(500), default=None)
    refresh_hash: Mapped[str | None] = mapped_column(String(64), unique=True, default=None)
    access_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )
    code_hash: Mapped[str | None] = mapped_column(String(64), unique=True, default=None)
    code_challenge: Mapped[str | None] = mapped_column(String(128), default=None)
    redirect_uri: Mapped[str | None] = mapped_column(String(500), default=None)
    code_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
