"""Sign-in via identity provider, one-time code or password.

Whoever signs in proves their identity through

* **Google** or **Microsoft** — we verify their ID token against the provider's public
  keys,
* **Email** — we send a six-digit code valid for ten minutes, or
* **Password** — one the person set on a verified account (Story Z-9,
  `app/services/passwords.py`).

All paths are linked via the **verified** email address: signing in with Google today
and by code tomorrow lands in the same account.

Accounts don't spring into existence on their own here. Whoever shows up must already
have been created, or imported from manage2sail — otherwise anyone could get themselves
an account on an official league site with any address. Controlled via
``allow_self_signup``.
"""

from __future__ import annotations

import asyncio
import secrets
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from functools import cache

import jwt
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app import authz
from app.config import settings
from app.mail import MailError, send_login_code
from app.models.auth import Identity, IdentityProvider, LoginCode, ObjectType, Relation, User
from app.problems import Problem
from app.services import grants, passwords, people


class LoginError(Problem):
    """Sign-in failed: a typed problem (``app/problems.py``), 401 unless said otherwise.

    The ``code`` is what the sign-in screen words; the English ``title`` is for logs.
    """

    def __init__(self, code: str, title: str, *, status: int = 401, **extra: object) -> None:
        super().__init__(status, code, title, **extra)


@dataclass(frozen=True)
class OidcProvider:
    name: str
    jwks_uri: str
    issuers: tuple[str, ...]
    client_id: str


def _providers() -> dict[str, OidcProvider]:
    return {
        IdentityProvider.GOOGLE: OidcProvider(
            name=IdentityProvider.GOOGLE,
            jwks_uri="https://www.googleapis.com/oauth2/v3/certs",
            issuers=("https://accounts.google.com", "accounts.google.com"),
            client_id=settings.google_client_id,
        ),
        IdentityProvider.MICROSOFT: OidcProvider(
            name=IdentityProvider.MICROSOFT,
            jwks_uri=(
                f"https://login.microsoftonline.com/{settings.microsoft_tenant}/discovery/v2.0/keys"
            ),
            # With tenant "common", the issuer depends on the signing-in user's own
            # tenant, so verification only checks signature and audience. Anyone who
            # wants this narrower sets their tenant in SBL_MICROSOFT_TENANT.
            issuers=(
                (f"https://login.microsoftonline.com/{settings.microsoft_tenant}/v2.0",)
                if settings.microsoft_tenant != "common"
                else ()
            ),
            client_id=settings.microsoft_client_id,
        ),
    }


async def login_with_oidc(session: AsyncSession, provider_name: str, id_token: str) -> User:
    provider = _providers().get(provider_name)
    if provider is None:
        raise LoginError(
            "login-provider-unknown", f"Unknown provider: {provider_name}", provider=provider_name
        )
    if not provider.client_id:
        raise LoginError(
            "login-provider-unconfigured",
            f"No application ID is configured for {provider_name}. "
            "Please add one to the configuration.",
            provider=provider_name,
        )

    claims = await asyncio.to_thread(_verify_id_token, provider, id_token)

    if not claims.get("email"):
        raise LoginError("login-provider-no-email", "The provider didn't supply an email address.")
    if claims.get("email_verified") is False:
        raise LoginError(
            "login-provider-email-unverified",
            "The email address isn't confirmed with the provider.",
        )

    return await _resolve_user(
        session,
        email=str(claims["email"]).lower(),
        provider=provider.name,
        subject=str(claims["sub"]),
        display_name=str(claims.get("name") or claims["email"]),
    )


@cache
def _jwks_client(jwks_uri: str) -> jwt.PyJWKClient:
    """One client per provider key set, kept for the process: ``PyJWKClient`` caches the
    keys it fetched, which a client built per sign-in would throw away each time."""
    return jwt.PyJWKClient(jwks_uri)


def _verify_id_token(provider: OidcProvider, id_token: str) -> dict:
    try:
        signing_key = _jwks_client(provider.jwks_uri).get_signing_key_from_jwt(id_token)
        options = {"verify_iss": bool(provider.issuers)}
        return jwt.decode(
            id_token,
            signing_key.key,
            algorithms=["RS256"],
            audience=provider.client_id,
            issuer=list(provider.issuers) if provider.issuers else None,
            options=options,
        )
    except jwt.ExpiredSignatureError as exc:
        raise LoginError(
            "login-provider-token-expired", "The provider's token has expired."
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise LoginError(
            "login-provider-token-invalid", "The provider's token is invalid."
        ) from exc
    except Exception as exc:  # Network error while fetching keys
        raise LoginError(
            "login-provider-unreachable", "The provider could not be reached.", detail=str(exc)
        ) from exc


async def request_email_code(session: AsyncSession, email: str) -> None:
    """Creates a one-time code and sends it.

    Deliberately reports **nothing** back about whether an account exists for the
    address — otherwise this endpoint could be used to enumerate accounts.
    """
    email = email.strip().lower()
    user = (await session.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if user is None or not user.is_active:
        return
    await _send_code(session, email)


async def _send_code(
    session: AsyncSession,
    email: str,
    *,
    first_name: str | None = None,
    last_name: str | None = None,
    birth_date: date | None = None,
) -> None:
    """A new code for ``email``, stored as a hash — with a registration's name and date of
    birth when it carries one (Story Z-4) — and mailed."""
    code = "".join(secrets.choice("0123456789") for _ in range(settings.otp_length))
    session.add(
        LoginCode(
            email=email,
            code_hash=await passwords.hash_secret(code),
            expires_at=datetime.now(UTC) + timedelta(minutes=settings.otp_lifetime_minutes),
            first_name=first_name,
            last_name=last_name,
            birth_date=birth_date,
        )
    )
    await session.commit()
    try:
        await send_login_code(email, code)
    except MailError:
        # Swallowed deliberately, not a bug: for a nonexistent address this function
        # already returns before this point without a trace, so surfacing a send failure
        # only here would itself reveal that the address has an account. mail.py already
        # logged the failure (recipient, host, the underlying error) — that's how a broken
        # SBL_SMTP_* configuration is diagnosed, not via this function's return value.
        pass


async def verify_email_code(session: AsyncSession, email: str, code: str) -> User:
    email = email.strip().lower()
    now = datetime.now(UTC)

    entry = (
        await session.execute(
            select(LoginCode)
            .where(
                LoginCode.email == email,
                LoginCode.consumed_at.is_(None),
                LoginCode.expires_at > now,
            )
            .order_by(LoginCode.id.desc())
            .limit(1)
        )
    ).scalar_one_or_none()

    if entry is None:
        raise LoginError("login-code-expired", "This code has expired or was already used.")
    # The attempt is counted in the database before the code is checked, and only while
    # attempts are left: requests arriving at once are each counted, none past the limit.
    counted = (
        await session.execute(
            update(LoginCode)
            .where(
                LoginCode.id == entry.id,
                LoginCode.consumed_at.is_(None),
                LoginCode.attempts < settings.otp_max_attempts,
            )
            .values(attempts=LoginCode.attempts + 1)
            .returning(LoginCode.id)
            .execution_options(synchronize_session=False)
        )
    ).scalar_one_or_none()
    await session.commit()
    if counted is None:
        raise LoginError(
            "login-code-attempts-exceeded", "Too many failed attempts. Please request a new code."
        )

    if not await passwords.verify_secret(entry.code_hash, code.strip()):
        raise LoginError("login-code-wrong", "That code isn't correct.")

    # Used once: of two right answers at once, one redeems it.
    consumed = (
        await session.execute(
            update(LoginCode)
            .where(LoginCode.id == entry.id, LoginCode.consumed_at.is_(None))
            .values(consumed_at=now)
            .returning(LoginCode.id)
            .execution_options(synchronize_session=False)
        )
    ).scalar_one_or_none()
    if consumed is None:
        raise LoginError("login-code-expired", "This code has expired or was already used.")
    registered = entry.first_name is not None and entry.last_name is not None
    known = (await session.execute(select(User.id).where(User.email == email))).first()
    user = await _resolve_user(
        session,
        email=email,
        provider=IdentityProvider.EMAIL,
        subject=email,
        display_name=email,
        enrolled=registered,
    )
    if registered and known is None:
        # The registration's account, made now that the address is proven (Story Z-4);
        # an address that had one meanwhile keeps what it has.
        await _take_registration(session, user, entry)
    # Proving the address lifts a password lock — that is the reset path (Story Z-9).
    credential = await passwords.credential_of(session, user.id)
    if credential is not None:
        passwords.clear_failures(credential)
    await session.commit()
    return user


async def login_with_password(session: AsyncSession, email: str, password: str) -> User:
    """Story Z-9. Raises :class:`passwords.LoginFailed` — one answer for every wrong
    combination — and commits either way, because a failure counts towards the lock."""
    try:
        user = await passwords.login(session, email, password)
    except passwords.LoginFailed:
        await session.commit()
        raise
    user = await _resolve_user(
        session,
        email=user.email,
        provider=IdentityProvider.PASSWORD,
        subject=user.email,
        display_name=user.display_name,
    )
    await session.commit()
    return user


async def sign_in_invited(session: AsyncSession, email: str, display_name: str) -> User:
    """Story V-16: the account a club's invitation link creates — or the one the person
    registered meanwhile and never confirmed. The link reaching the address proves it, as
    a redeemed code does; and the invitation is the enrollment, so self-signup being off
    does not refuse it. Flushes, never commits."""
    email = email.strip().lower()
    user = await _resolve_user(
        session,
        email=email,
        provider=IdentityProvider.EMAIL,
        subject=email,
        display_name=display_name,
        enrolled=True,
    )
    user.display_name = display_name
    return user


async def _resolve_user(
    session: AsyncSession,
    *,
    email: str,
    provider: str,
    subject: str,
    display_name: str,
    enrolled: bool = False,
) -> User:
    user = (await session.execute(select(User).where(User.email == email))).scalar_one_or_none()

    if user is None:
        if not settings.allow_self_signup and not enrolled:
            raise LoginError(
                "login-account-unknown",
                "There's no account for this address. Please contact the league office.",
            )
        # Its collections start empty rather than unloaded: reading one below would
        # lazy-load outside the async context (MissingGreenlet).
        user = User(
            email=email, display_name=display_name, identities=[], grants=[], undertakings=[]
        )
        session.add(user)
        await session.flush()

    if not user.is_active:
        raise LoginError("login-account-suspended", "This account is suspended.")

    # Whoever proves themselves here has claimed the address — via a one-time code sent to
    # it, or via a provider that already verified it. That counts as a confirmed sign-up.
    user.email_verified = True
    # Every account has its person (#40) — created, or the one under this address now
    # that the address is proven.
    await people.person_for(session, user)

    known = {(row.provider, row.subject) for row in user.identities}
    if (provider, subject) not in known:
        session.add(Identity(user_id=user.id, provider=provider, subject=subject))

    await _grant_whitelisted_admin(session, user)

    user.last_login_at = datetime.now(UTC)
    await session.flush()
    return user


async def _grant_whitelisted_admin(session: AsyncSession, user: User) -> None:
    """Deployment bootstrap: an address listed in ``SBL_ADMIN_EMAILS`` becomes `admin` the
    moment it signs in, so a fresh deployment has someone who can grant every other role
    (Story Z-2) without needing direct database access first. Checked on every sign-in,
    not just account creation, so adding an address to the list later still takes effect.
    Written like every tuple, in the audit log as the system's."""
    whitelist = {address.strip().lower() for address in settings.admin_emails}
    if user.email in whitelist and not authz.read(user, Relation.ADMIN):
        await grants.grant(session, user, Relation.ADMIN, ObjectType.SITE, None, actor=None)


async def register(
    session: AsyncSession, email: str, first_name: str, last_name: str, birth_date: date
) -> None:
    """Sends the confirmation code of a registration — Story Z-4.

    Reports **nothing** about whether the address already had an account: otherwise this
    endpoint could be used to enumerate accounts. Either way, the flow looks the same to
    whoever's signing up — a code arrives, they enter it.

    The account is made when the code is redeemed (:func:`verify_email_code`), with the
    name and date of birth given here, and with neither role nor club: it can ask to join
    a club (Story Z-5).
    """
    if not settings.allow_registration:
        raise LoginError("registration-disabled", "Self-registration is disabled.", status=400)

    email = email.strip().lower()
    first, last = first_name.strip(), last_name.strip()
    if not first or not last:
        raise LoginError("registration-name-required", "Please provide a name.", status=400)
    # A date of birth (Story Z-4): tomorrow or more than 120 years back is a typo.
    today = date.today()
    if not (today - timedelta(days=round(120 * 365.25)) <= birth_date <= today):
        raise LoginError(
            "registration-birth-date-invalid", "That date of birth is not possible.", status=400
        )

    user = (await session.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if user is None:
        # No account yet: the name and the date of birth wait with the code, and the
        # account is made only when it is redeemed — an address merely typed in makes
        # nothing. Never redeemed, they go with the code (`retention.py`).
        await _send_code(session, email, first_name=first, last_name=last, birth_date=birth_date)
        return
    # A known address keeps what it has (Z-4) and gets an ordinary code — the flow must be
    # indistinguishable from the outside.
    await request_email_code(session, email)


async def _take_registration(session: AsyncSession, user: User, entry: LoginCode) -> None:
    """The names as given, not split again from the display name, and the date of birth —
    on the account just made and its person (#40)."""
    person = await people.person_for(session, user)
    person.first_name, person.last_name = entry.first_name or "", entry.last_name or ""
    person.birth_date = entry.birth_date
    user.display_name = person.full_name
