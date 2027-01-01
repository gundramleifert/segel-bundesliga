"""Sign-in and account management.

Four paths to the same account: Google, Microsoft, a one-time code via email, or a
password (Story Z-9). All end with a session token that carries roles.
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request, Response, status
from pydantic import BaseModel, EmailStr, Field, model_validator
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app import authz
from app.auth import (
    create_access_token,
    current_user,
    require_admin,
)
from app.authz import ObjectRef
from app.config import settings
from app.db import get_session
from app.filters import UserFilter
from app.i18n import Locale, resolve_locale, t
from app.listing import ListDepends
from app.models import WaiverConfirmation
from app.models.auth import (
    MODEL,
    SCHEMA,
    Grant,  # noqa: TID251 — REVIEW 4.5
    ObjectType,
    Relation,
    Role,
    User,
    writable,
)
from app.pagination import Page, PageInput, PageParams, paginate
from app.problems import Problem
from app.schemas.auth import TokenOut
from app.services import (
    dpa,
    grants,
    participation,
    passwords,
    people,
    personal,
    sign_in_limits,
)
from app.services.login import (
    login_with_oidc,
    login_with_password,
    register,
    request_email_code,
    verify_email_code,
)
from app.services.lookup import get_or_404

router = APIRouter(prefix="/api/auth", tags=["authentication"])


class EmailRequest(BaseModel):
    email: EmailStr


class Registration(BaseModel):
    email: EmailStr
    # Asked apart (Story Z-4, 2026-12-01): one field split at its last space misread a
    # two-word last name. The account's display name is both together.
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    # Required since 2026-12-01 (Story Z-4): the waiver's path depends on age.
    birth_date: date


class EmailVerify(BaseModel):
    email: EmailStr
    code: str


class PasswordLogin(BaseModel):
    email: EmailStr
    # Bounded only so nobody makes the server hash a megabyte; the rule is on setting.
    password: str = Field(max_length=1024)


class PasswordSet(BaseModel):
    current_password: str | None = Field(
        default=None,
        max_length=1024,
        description="Required when the account already has a password",
    )
    new_password: str = Field(
        max_length=1024,
        description=f"{passwords.MIN_LENGTH} to {passwords.MAX_LENGTH} characters; no other rule",
    )


class OidcLogin(BaseModel):
    id_token: str = Field(description="The ID token issued by the provider in the browser")


class IdentityOut(BaseModel):
    provider: str
    subject: str


class ProviderInfo(BaseModel):
    available: bool
    client_id: str | None = Field(
        default=None, description="Public OAuth client ID, only set when available"
    )


class MicrosoftProviderInfo(ProviderInfo):
    tenant: str | None = Field(
        default=None, description="Azure AD tenant to sign in against, e.g. 'common'"
    )


class ProvidersOut(BaseModel):
    """Everything the sign-in UI needs to decide which buttons to show and how to
    initialize each provider's SDK — one call instead of separate build-time config."""

    google: ProviderInfo
    microsoft: MicrosoftProviderInfo
    email: ProviderInfo
    password: ProviderInfo
    allow_registration: bool = Field(
        description="Whether POST /api/auth/register is open, i.e. a 'create an account' "
        "link makes sense to show"
    )


class TupleOut(BaseModel):
    """One relation tuple in FGA's notation — ``user`` · ``relation`` · ``object`` — plus
    the names a screen shows without a lookup per row."""

    id: int
    user_id: int
    user: str = Field(description="The account's email — the user identifier of the tuple")
    user_name: str
    relation: Relation
    object: str = Field(description='"site", or "<type>:<id>" such as "event:3"')
    object_type: ObjectType
    object_id: int | None
    object_name: str | None = Field(
        default=None, description="Name of the club, series or event; null for the site"
    )

    @classmethod
    def of(cls, row: Grant, user: User) -> TupleOut:
        return cls(
            id=row.id,
            user_id=user.id,
            user=user.email,
            user_name=user.display_name,
            relation=row.relation,
            object=row.object,
            object_type=row.object_type,
            object_id=row.object_id,
            object_name=row.object_name,
        )


class UserOut(BaseModel):
    id: int
    email: str
    display_name: str
    is_active: bool
    email_verified: bool
    roles: list[Role] = Field(
        description="The summary roles derived from the tuples — what the navigation shows tabs by"
    )
    tuples: list[TupleOut]
    identities: list[IdentityOut]

    @classmethod
    def of(cls, user: User) -> UserOut:
        return cls(
            id=user.id,
            email=user.email,
            display_name=user.display_name,
            is_active=user.is_active,
            email_verified=user.email_verified,
            roles=sorted(user.roles),
            tuples=[TupleOut.of(row, user) for row in sorted(user.grants, key=lambda r: r.id)],
            identities=[
                IdentityOut(provider=row.provider, subject=row.subject) for row in user.identities
            ],
        )


class UserCreate(BaseModel):
    email: EmailStr
    # First and last name apart (Story A-8, 2026-12-01), as registration asks them; a
    # `display_name` alone is still taken (imports, older callers) and split as before.
    first_name: str | None = Field(default=None, min_length=1, max_length=80)
    last_name: str | None = Field(default=None, min_length=1, max_length=80)
    display_name: str | None = None

    @model_validator(mode="after")
    def _named(self) -> UserCreate:
        if not (self.first_name and self.last_name) and not self.display_name:
            raise ValueError("Give first_name and last_name (or display_name).")
        return self

    roles: list[Relation] = Field(
        default_factory=list, description="Site relations to start with; object tuples come after"
    )


class TupleWrite(BaseModel):
    """FGA's write: ``user`` (the account's email), ``relation``, ``object`` (``site`` or
    ``<type>:<id>``)."""

    user: EmailStr
    relation: Relation
    object: str = Field(examples=["event:3", "club:7", "site"])


@router.get(
    "/providers", response_model=ProvidersOut, summary="Which sign-in methods are available"
)
async def providers() -> ProvidersOut:
    """So the interface only shows buttons that actually work, and can initialize the
    Google/Microsoft SDKs without its own build-time configuration — the client ID is a
    public value, not a secret (the actual check is the ID-token signature verification
    against the provider's JWKS, done server-side in `app.services.login`)."""
    from app.config import settings

    return ProvidersOut(
        google=ProviderInfo(
            available=bool(settings.google_client_id),
            client_id=settings.google_client_id or None,
        ),
        microsoft=MicrosoftProviderInfo(
            available=bool(settings.microsoft_client_id),
            client_id=settings.microsoft_client_id or None,
            tenant=settings.microsoft_tenant if settings.microsoft_client_id else None,
        ),
        email=ProviderInfo(available=True),
        password=ProviderInfo(available=settings.allow_password_login),
        allow_registration=settings.allow_registration,
    )


@router.post(
    "/register",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Create an account",
)
async def register_account(
    request: Registration,
    http: Request,
    session: AsyncSession = Depends(get_session),
    locale: Locale = Depends(resolve_locale),
) -> dict[str, str]:
    """Creates an account and sends a confirmation code to the provided address.

    Confirmation works via the same path as sign-in: enter the code at
    ``POST /api/auth/email/verify``. Before confirmation, the address is considered
    merely claimed.

    The account initially has neither role nor club. A club's admin then makes it a
    member by writing the ``member`` tuple on the club (Story Z-5).
    """
    # A refusal is a typed 400 (`LoginError`): registration closed, or no name; 429
    # `sign-in-limited` before anything is hashed or sent (Story Z-4).
    await sign_in_limits.admit(session, email=request.email, client=_client(http))
    await register(
        session, request.email, request.first_name, request.last_name, request.birth_date
    )
    return {"detail": t(locale, "auth.register.sent", minutes=settings.otp_lifetime_minutes)}


@router.post(
    "/email/request",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Request a one-time code",
)
async def email_request(
    request: EmailRequest,
    http: Request,
    session: AsyncSession = Depends(get_session),
    locale: Locale = Depends(resolve_locale),
) -> dict[str, str]:
    """Always responds the same — regardless of whether an account exists for this address.

    Otherwise, this endpoint could be used to enumerate existing accounts. A few codes per
    address and per client, then 429 `sign-in-limited` (Story Z-1) — for any address alike.
    """
    await sign_in_limits.admit(session, email=request.email, client=_client(http))
    await request_email_code(session, request.email)
    return {"detail": t(locale, "auth.email_request.sent", minutes=settings.otp_lifetime_minutes)}


@router.post("/email/verify", response_model=TokenOut, summary="Redeem a one-time code")
async def email_verify(
    request: EmailVerify, session: AsyncSession = Depends(get_session)
) -> TokenOut:
    user = await verify_email_code(session, request.email, request.code)
    token, expires_in = create_access_token(user)
    return TokenOut(access_token=token, expires_in=expires_in)


@router.post(
    "/oidc/{provider}",
    response_model=TokenOut,
    summary="Sign in with Google or Microsoft",
)
async def oidc_login(
    provider: str, request: OidcLogin, session: AsyncSession = Depends(get_session)
) -> TokenOut:
    user = await login_with_oidc(session, provider, request.id_token)
    await session.commit()
    token, expires_in = create_access_token(user)
    return TokenOut(access_token=token, expires_in=expires_in)


def _password_login_open() -> None:
    from app.config import settings

    if not settings.allow_password_login:
        raise Problem(403, "password-login-disabled", "Password sign-in is switched off here.")


@router.post(
    "/password/login",
    response_model=TokenOut,
    responses={401: {"description": "login-failed — the same for every wrong combination"}},
    summary="Sign in with a password",
)
async def password_login(
    request: PasswordLogin, session: AsyncSession = Depends(get_session)
) -> TokenOut:
    """Story Z-9. Unknown address, no password set, wrong password, a locked or suspended
    account: one answer, ``login-failed``, so the endpoint cannot enumerate accounts."""
    _password_login_open()
    try:
        user = await login_with_password(session, request.email, request.password)
    except passwords.LoginFailed as exc:
        raise Problem(401, "login-failed", "Email address or password is not correct.") from exc
    token, expires_in = create_access_token(user)
    return TokenOut(access_token=token, expires_in=expires_in)


@router.put(
    "/password",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Set or change my password",
)
async def set_my_password(
    request: PasswordSet,
    session: AsyncSession = Depends(get_session),
    user: User = Depends(current_user),
) -> None:
    """Story Z-9. Only for a verified address. Changing needs the current password, and
    a wrong one counts towards the lock like a failed sign-in."""
    _password_login_open()
    try:
        await passwords.set_password(session, user, request.new_password, request.current_password)
    except passwords.EmailUnverified as exc:
        raise Problem(
            403,
            "password-email-unverified",
            "Confirm your email address with a one-time code before setting a password.",
        ) from exc
    except passwords.PasswordRejected as exc:
        raise Problem(
            422,
            "password-length",
            "A password needs a certain length.",
            min_length=passwords.MIN_LENGTH,
            max_length=passwords.MAX_LENGTH,
        ) from exc
    except passwords.CurrentPasswordWrong as exc:
        await session.commit()  # the failure counted
        raise Problem(
            403, "password-current-wrong", "The current password is not correct."
        ) from exc
    await session.commit()


@router.delete(
    "/password",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove my password",
)
async def remove_my_password(
    session: AsyncSession = Depends(get_session), user: User = Depends(current_user)
) -> None:
    """Story Z-9. Never refused as "the last way in": the one-time code always is one.
    Removing a password that is not there is not an error."""
    await passwords.remove_password(session, user)
    await session.commit()


@router.get("/me", response_model=UserOut, summary="Get my account")
async def me(
    user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> UserOut:
    await grants.named(session, user)
    return UserOut.of(user)


@router.delete(
    "/me",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete my account",
)
async def delete_my_account(
    session: AsyncSession = Depends(get_session),
    acting: User = Depends(current_user),
) -> None:
    """Story Z-7: I end my account. Since #52 every person has an account, so it is
    **deactivated**, never deleted: it can no longer sign in — its identities, password
    and roles go, and so do my documents, bank account and unsent claims (Stories S-5,
    S-6, F-2). Since review 5.5 the person is erased too (`people.end_account`): address,
    birth date, federation id and memberships go; the name stays for the results, and
    the rows squads, results and waivers point at.
    """
    # A club this account is the last admin of would be left unmanaged (Story A-8) — the
    # account going is one way past `grants.revoke`'s guard.
    await grants.require_not_last_organizer(session, acting)
    # A waiver confirmation is someone else's evidence that they agreed to the waiver —
    # it must not disappear just because the staff member who recorded it ended their
    # own account. Drop the reference, keep the confirmation.
    await session.execute(
        update(WaiverConfirmation)
        .where(WaiverConfirmation.recorded_by_user_id == acting.id)
        .values(recorded_by_user_id=None)
    )
    await personal.forget(session, acting)
    await people.end_account(session, acting)
    await session.commit()


@router.get(
    "/users",
    response_model=Page[UserOut],
    dependencies=[Depends(require_admin)],
    summary="List accounts",
)
async def list_users(
    filters: UserFilter = ListDepends(UserFilter),
    params: PageParams = PageInput,
    session: AsyncSession = Depends(get_session),
) -> Page[UserOut]:
    """The league office's alone: every account with every tuple, so who is in which club
    — affiliation, which is not public (Story V-10). A club's admin adds members by
    address on the club's own page, never by browsing this list.

    Paged since Story A-13 — there is one account per registered sailor, so this list is
    as long as the sailor register and had no limit at all.
    """

    async def accounts(users):
        await grants.named(session, *users)
        return [UserOut.of(user) for user in users]

    stmt = filters.sort(filters.filter(select(User)))
    return await paginate(session, stmt, params, transformer=accounts)


@router.post(
    "/users",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create an account",
)
async def create_user(
    request: UserCreate,
    session: AsyncSession = Depends(get_session),
    acting: User = Depends(require_admin),
) -> UserOut:
    email = request.email.lower()
    if (
        await session.execute(select(User).where(User.email == email))
    ).scalar_one_or_none() is not None:
        raise Problem(409, "account-exists", "An account already exists for this address.")

    # Created by administration: the address is considered verified because it comes from
    # an entry or import and was not claimed by the person themselves.
    named = request.first_name and request.last_name
    user = User(
        email=email,
        display_name=f"{request.first_name} {request.last_name}" if named else request.display_name,
        email_verified=True,
    )
    # A fresh account has no tuples and no sign-in method yet — the identity is created
    # only on first sign-in. Explicitly empty, otherwise the response tries to load them.
    user.grants = []
    user.identities = []
    user.undertakings = []
    session.add(user)
    await session.flush()
    # Their person (#40) — the one a club already has under this address, or a new one.
    person = await people.person_for(session, user)
    if named:
        # The names as given, not split again from the display name. (An address a club
        # already has is an account already — refused above — so the person is new.)
        person.first_name, person.last_name = request.first_name, request.last_name
    # Relations at creation are site tuples: a club or event tuple names an object, which
    # the "＋" on the Accounts tab writes one at a time. Written like every other tuple —
    # checked against the model and in the audit log.
    for relation in dict.fromkeys(request.roles):
        await grants.grant(session, user, relation, ObjectType.SITE, None, actor=acting)
    await session.commit()
    return UserOut.of(user)


@router.delete(
    "/users/{user_id}",
    response_model=UserOut,
    dependencies=[Depends(require_admin)],
    summary="Remove an account",
)
async def remove_user(
    user_id: int,
    session: AsyncSession = Depends(get_session),
    acting: User = Depends(require_admin),
) -> UserOut:
    """Removing an account never deletes its row — too much points at it by id (audit
    log entries, past decisions, results someone entered) for that to be safe. Instead
    it's deactivated: `is_active=False` blocks sign-in immediately, same as a suspended
    account, and the row — along with its history — stays intact.
    """
    user = await get_or_404(session, User, user_id)
    if user.id == acting.id:
        raise Problem(409, "account-self-removal", "You cannot remove your own account.")
    # A deactivated admin still holds the tuple but can no longer sign in to use it.
    await grants.require_not_last_organizer(session, user)

    user.is_active = False
    await session.commit()
    await grants.named(session, user)
    return UserOut.of(user)


@router.delete(
    "/users/{user_id}/password",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Clear someone's password",
)
async def clear_password(
    user_id: int,
    session: AsyncSession = Depends(get_session),
    acting: User = Depends(require_admin),
) -> None:
    """Story Z-9: the site's admin clears a password, audited. The person
    then signs in by code and sets a new one — there is no reset flow of its own."""
    user = await get_or_404(session, User, user_id)
    await passwords.remove_password(session, user, actor=acting)
    await session.commit()


class ModelTypeOut(BaseModel):
    type: ObjectType
    relations: list[Relation]


class ModelOut(BaseModel):
    """The authorization model: the DSL as written, and per object type the relations
    that can be written on it — what the "＋" offers."""

    dsl: str
    types: list[ModelTypeOut]


@router.get(
    "/model",
    response_model=ModelOut,
    dependencies=[Depends(current_user)],
    summary="The authorization model (OpenFGA DSL)",
)
async def get_model() -> ModelOut:
    """One table, read here rather than copied into the frontend, so a relation added to
    a type is offered without a release there."""
    return ModelOut(
        dsl=MODEL.strip(),
        types=[
            ModelTypeOut(
                type=object_type, relations=sorted(writable(object_type), key=list(Relation).index)
            )
            for object_type in SCHEMA
        ],
    )


@router.get(
    "/users/{user_id}",
    response_model=UserOut,
    dependencies=[Depends(require_admin)],
    summary="One account with its tuples",
)
async def get_user(
    user_id: int,
    session: AsyncSession = Depends(get_session),
) -> UserOut:
    user = await get_or_404(session, User, user_id)
    await grants.named(session, user)
    return UserOut.of(user)


@router.get(
    "/tuples",
    response_model=list[TupleOut],
    summary="Who holds what on one object (FGA read)",
)
async def read_tuples(
    object: str = Query(description='"site" or "<type>:<id>", e.g. "event:3"'),
    session: AsyncSession = Depends(get_session),
    acting: User = Depends(current_user),
) -> list[TupleOut]:
    """The access list of one object — the event panel shows its managers, race officers
    and jury here. Open to the site's admin and to the object's own admins."""
    object_type, object_id = _object(object)
    obj = await grants.resolve(session, object_type, object_id)
    _may_administer(acting, object_type, obj)
    rows = await grants.grants_on(session, object_type, object_id)
    return [TupleOut.of(row, row.user) for row in rows]


class TupleInvitation(BaseModel):
    """A club role named for someone outside the club (Stories A-8, V-15): an invitation,
    the role granted when they accept. Answered alike whether an account has the address."""

    kind: Literal["invited"] = "invited"
    user: str = Field(description="The address the role was named for")
    relation: Relation
    object: str


@router.post(
    "/tuples",
    response_model=TupleOut | TupleInvitation,
    status_code=status.HTTP_201_CREATED,
    responses={202: {"model": TupleInvitation, "description": "Invited to the club role"}},
    summary="Write one tuple (FGA write)",
)
async def write_tuple(
    request: TupleWrite,
    response: Response,
    session: AsyncSession = Depends(get_session),
    acting: User = Depends(current_user),
) -> TupleOut | TupleInvitation:
    """Story Z-2. The rules — the schema, the object must exist, no duplicate — live in
    `app/services/grants.py`, shared with the club screen. The site's admin writes any
    tuple; an object's admin writes tuples on that object — a series' admin or the host
    club's admin names the race officers and the jury of an event without administration.
    An event's own `manager` sets it up and names nobody.

    On a club, anyone but the site's admin names roles among its active members only: a
    `manager` or `admin` for someone outside it is an invitation (202, Stories A-8, V-15),
    granted when they accept — the same answer for an address no account has."""
    object_type, object_id = _object(request.object)
    grants.check_schema(request.relation, object_type)
    obj = await grants.resolve(session, object_type, object_id)
    _may_administer(acting, object_type, obj)
    target = (
        await session.execute(select(User).where(User.email == request.user.lower()))
    ).scalar_one_or_none()
    if object_type == ObjectType.CLUB and object_id is not None:
        # Naming the club's organizers is the club's side too (Story V-17, 2026-12-01);
        # the league office naming the first admin passes.
        await dpa.ensure(session, acting, object_id)
        outside = target is None or not authz.read(
            target, Relation.MEMBER, ObjectRef(ObjectType.CLUB, object_id)
        )
        if outside and not acting.can(Relation.ADMIN):
            if request.relation not in grants.ORGANIZING:
                raise grants.not_a_member()
            if target is None or await participation.invite_to_organize(
                session, target, object_id, request.relation, actor=acting
            ):
                await session.commit()
                response.status_code = status.HTTP_202_ACCEPTED
                return TupleInvitation(
                    user=request.user.lower(), relation=request.relation, object=request.object
                )
    if target is None:
        raise Problem(404, "account-unknown", "No account with this address. Create it first.")
    row = await grants.grant(
        session, target, request.relation, object_type, object_id, actor=acting
    )
    await session.commit()
    return TupleOut.of(row, target)


@router.delete(
    "/tuples/{tuple_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete one tuple (FGA delete)",
)
async def delete_tuple(
    tuple_id: int,
    session: AsyncSession = Depends(get_session),
    acting: User = Depends(current_user),
) -> None:
    """Exactly this tuple goes; every other one the person holds stays. Refuses to delete
    the caller's own `admin` and a club's last organizer (Story A-8). Leaving a club is
    not a tuple any more (#40): `DELETE /api/clubs/{id}/members/{person_id}`."""
    row = await get_or_404(session, Grant, tuple_id, code="tuple-not-found")
    obj = await grants.resolve(session, row.object_type, row.object_id)
    _may_administer(acting, row.object_type, obj)
    if row.object_type == ObjectType.CLUB and row.object_id is not None:
        await dpa.ensure(session, acting, row.object_id)
    await grants.revoke_row(session, row, actor=acting)
    await session.commit()


def _client(http: Request) -> str | None:
    """The client's address as the API sees it — behind the proxies, the one they pass on."""
    return http.client.host if http.client else None


def _object(text: str) -> tuple[ObjectType, int | None]:
    try:
        target = ObjectRef.parse(text)
    except ValueError as exc:
        raise Problem(422, "tuple-object-invalid", "Not an object.", detail=str(exc)) from exc
    return target.type, target.id


def _may_administer(acting: User, object_type: ObjectType, obj) -> None:
    if not grants.may_administer(acting, object_type, obj):
        raise Problem(
            403,
            "tuple-forbidden",
            "Only the site's admin or the object's admin may change who holds what on it.",
            object=object_type.value,
        )
