import os
from enum import StrEnum

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Docker Secrets and Kubernetes mount secret files here, one file per
# secret, named exactly like the env var it replaces (e.g. a file literally named
# "SBL_JWT_SECRET"). pydantic-settings reads it under that name automatically — this is
# the mechanism, not a convention invented here. Used only for the fields that are
# genuine credentials (jwt_secret, smtp_password); everything else stays a plain,
# non-sensitive env var. An explicit env var still wins if both are
# set, and fields fall back to their defaults if the file is absent (e.g. local
# development, where the directory itself usually doesn't exist at all). Guarded on
# existence purely to skip pydantic-settings' otherwise-harmless "directory does not
# exist" warning locally.
_SECRETS_DIR = "/etc/secrets" if os.path.isdir("/etc/secrets") else None


class StorageBackend(StrEnum):
    """Where uploads are kept — see app/storage.py."""

    LOCAL = "local"
    S3 = "s3"


class S3AddressingStyle(StrEnum):
    """How a bucket is named in a request: ``path`` (``host/bucket/key`` — SeaweedFS,
    MinIO, most providers) or ``virtual`` (``bucket.host/key`` — what AWS prefers)."""

    PATH = "path"
    VIRTUAL = "virtual"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_prefix="SBL_", extra="ignore", secrets_dir=_SECRETS_DIR
    )

    # Postgres, everywhere: the default is compose.dev.yml's development server. A URL a
    # host hands out (`postgres://…`, `postgresql://…` — Render's) is taken as it comes and
    # given the async driver (`_async_driver` below).
    database_url: str = "postgresql+asyncpg://sbl:sbl@localhost:5432/sbl"

    @field_validator("database_url")
    @classmethod
    def _async_driver(cls, url: str) -> str:
        for plain in ("postgres://", "postgresql://"):
            if url.startswith(plain):
                return "postgresql+asyncpg://" + url.removeprefix(plain)
        return url

    cors_origins: list[str] = ["http://localhost:5173"]
    # A developer's machine: on (the default), a mail without SBL_SMTP_HOST is written to
    # the log; off (the Compose stack), the API does not start without one (`app/mail.py`).
    debug: bool = True

    # Where runtime uploads (sailor photos, club crests, ...) are stored on local disk. A
    # file's mere existence at a deterministic path (e.g. "sailors/{person_id}.jpg",
    # "clubs/{club_id}.png") *is* the "has an image" state — no database column needed.
    # Not versioned (see .gitignore). Read only while `storage` below is "local".
    uploads_dir: str = "uploads"

    # Where uploads go (app/storage.py): "local" — under uploads_dir above — or "s3", an
    # S3-compatible object store (SeaweedFS in deploy/compose/, MinIO, AWS). The bucket is
    # created on first write. The two keys are credentials, so they may come from Secret
    # Files like jwt_secret. s3_cache_seconds bounds how long the API trusts what it last
    # learned about an object it did not write itself (a crest's existence is asked on
    # every serialized club).
    storage: StorageBackend = StorageBackend.LOCAL
    s3_endpoint_url: str = ""
    s3_region: str = "us-east-1"
    s3_bucket: str = ""
    s3_prefix: str = ""
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    s3_cache_seconds: float = 300
    s3_addressing_style: S3AddressingStyle = S3AddressingStyle.PATH

    # Signature for access tokens. Empty means: no tokens are issued and none accepted
    # — the protected area is closed, not open.
    jwt_secret: str = ""
    jwt_lifetime_minutes: int = 720

    # Parts of the site switched on per installation, comma-separated — the same
    # `SBL_FEATURES` the web container reads (web/src/lib/features.ts). Unset, as in
    # development and the tests: everything is on; set, only what it names. The API asks it
    # for `mcp` (Story S-11): off, the MCP endpoint does not exist.
    features: str | None = None
    # The MCP endpoint's rate limit per token, or per client address without one (Stories
    # S-11, B-26): a bucket of `mcp_burst` messages, refilled at `mcp_rate_per_second`.
    # In-process — per API process, forgotten at a restart.
    mcp_rate_per_second: float = 10
    mcp_burst: int = 60
    # OAuth client registrations per client address an hour (Story S-11), counted in
    # Postgres across the API's processes; 0 is no limit (the tests).
    mcp_registrations_per_hour: int = 20

    # Development aid: issues access tokens without verification (app/routers/dev.py).
    # Intentionally a separate setting and not tied to debug — it must never be active
    # accidentally in a reachable environment.
    dev_login: bool = False

    # Identity providers. Without a registered application ID, the respective path is closed.
    google_client_id: str = ""
    microsoft_client_id: str = ""
    microsoft_tenant: str = "common"

    # One-time code via email
    otp_length: int = 6
    otp_lifetime_minutes: int = 10
    # How long a club's invitation link works (Story V-16, decided 2026-10-28): a sailor
    # does not read mail daily off-season, and the link is single-use and resent at will.
    invitation_lifetime_days: int = 14

    # SAP Sailing, which scores the league's events (Stories VA-15, WL-5; decided
    # 2026-11-01). The API root, and the account the site sends events with — the
    # password a secret (`secrets.sops.env`). `sap_boats`: our boat colour → SAP's id of
    # the league's boats, which SAP makes once per server (`deploy/sap-local/boats.sh`).
    sap_base_url: str = "https://www.sapsailing.com/sailingserver/api"
    sap_user: str | None = None
    sap_password: str | None = None
    sap_boats: dict[str, str] = {}
    # How often the results of a live event on SAP are fetched; 0 turns that off (tests).
    sap_poll_seconds: int = 20
    # How often expired login codes and old audit rows are deleted (B-9); 0 turns it off (tests).
    retention_purge_hours: int = 24
    # How long a public answer many visitors ask for at once — a league's year — is kept in
    # each API process (issue #100, `app/cache.py`); keyed by the data's version, so a change
    # shows at once; the window bounds only a write in another process. 0 turns it off.
    public_cache_seconds: float = 5.0
    # How long a browser keeps a guest's public answer that no live change refetches — the
    # league list, clubs, news (REVIEW_2027-01 L.7, `app/http_cache.py`); twice that it may
    # still show it while asking again.
    public_http_cache_seconds: int = 30
    otp_max_attempts: int = 5
    # How many sign-in codes and registrations one address, and one client address, may ask
    # for in a quarter of an hour and in a day (Stories Z-1, Z-4). Counted in Postgres, so
    # they hold across the API's processes; 0 switches one off (the tests, the e2e stacks).
    # A client is the address the API sees — behind proxies, the one they pass on.
    sign_in_per_address_15min: int = 5
    sign_in_per_address_day: int = 20
    sign_in_per_client_15min: int = 30
    sign_in_per_client_day: int = 200

    # Accounts normally arise through creation or import, not through login.
    # This affects the **implicit** creation when logging in with an unknown address
    # — not explicit registration.
    allow_self_signup: bool = False
    # Whether someone can register themselves (POST /api/auth/register). An account created
    # this way has no role and no club: it can only request admission to a club. Everything
    # else depends on this admission.
    allow_registration: bool = True
    # Whether someone can set a password and sign in with it (Story Z-9). On by default;
    # off closes login and setting alike, and the sign-in card stops offering the tab.
    allow_password_login: bool = True

    # Addresses that automatically become `admin` the moment they successfully sign in
    # (any provider) — a fresh deployment otherwise has no admin at all and nothing else
    # in the interface can grant that first role. Compared case-insensitively; harmless to
    # list the same address after it already has the role (see app.services.login).
    admin_emails: list[str] = []

    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    # Two different ways providers expect encryption on the wire — not interchangeable:
    # STARTTLS upgrades a plaintext connection (typically port 587/25); implicit TLS/SSL
    # encrypts from the first byte (typically port 465). STRATO, for example, documents
    # 465/SSL as the path for normal mail clients and 587/STARTTLS as relay-only — check
    # your provider's docs rather than assuming. smtp_ssl wins if both were set.
    smtp_starttls: bool = True
    smtp_ssl: bool = False
    # The association is the Deutsche Segel-Liga and its domain is deutsche-segelliga.de —
    # "segelbundesliga" is the name of one *series*, not of the association or this site
    # (see CLAUDE.md). Whatever stands here must also be verified as a sender with the mail
    # provider, or login codes are accepted and then silently dropped.
    mail_from: str = "website@deutsche-segelliga.de"
    # The name a mail program shows for that address.
    mail_from_name: str = "Deutsche Segel-Liga"
    # Where a reader of a mail can write to a person — the footer of every mail names it,
    # because `mail_from` is a sending address nobody is promised to read.
    mail_contact: str = "vorstand@deutsche-segelliga.de"
    # The address this site is reached at, without a trailing slash: the links in a mail
    # (privacy, legal notice) point here. The development frontend by default.
    site_url: str = "http://localhost:5173"
    # Whom to tell about a security problem, for `/.well-known/security.txt` (RFC 9116,
    # REVIEW_2027-01 L.4): an address or a `https://` page. Unset: no such file (404).
    security_contact: str | None = None

    def feature_on(self, feature: str) -> bool:
        """Whether a part of the site is switched on (``features`` above)."""
        if self.features is None:
            return True
        return feature in {f.strip() for f in self.features.split(",")}


settings = Settings()
