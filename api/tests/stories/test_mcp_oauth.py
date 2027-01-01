# ruff: noqa: F811 — the imported `endpoint` fixture is requested by parameter name.
"""Story S-11: signing in to the MCP endpoints from an AI app — OAuth 2.1 with PKCE, the
grant an access token like the others (issue #97, decided 2026-12-30).

The flow is walked as a client walks it: discovery, registration, the authorization
request, the person's consent, the code exchange, the MCP call, refresh, revocation.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import secrets
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, update
from starlette.responses import Response

from app import mcp
from app.config import settings
from app.db import SessionLocal
from app.models import AuditLog, PersonalToken
from app.models.base import utcnow
from app.services import oauth
from tests.concurrency import Meeting

# `endpoint` is test_mcp.py's session fixture (the MCP endpoints running), used by name.
from tests.stories.test_mcp import call, endpoint, rpc, signed_in, tools  # noqa: F401

SITE = settings.site_url.rstrip("/")
ISSUER = f"{SITE}/api/oauth"
CALLBACK = "https://client.example.com/callback"
RACE = f"{SITE}{mcp.path_of('race')}"


def pkce() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
    return verifier, challenge.decode().rstrip("=")


async def register(client, redirect: str = CALLBACK):
    return await client.post(
        "/api/oauth/register",
        json={
            "redirect_uris": [redirect],
            "client_name": "Example Assistant",
            "token_endpoint_auth_method": "none",
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
        },
    )


async def authorize(client, client_id: str, challenge: str, *, resource=RACE, redirect=CALLBACK):
    return await client.get(
        "/api/oauth/authorize",
        params={
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": "st4te",
            "scope": "read write",
            "resource": resource,
        },
    )


def query(location: str) -> dict[str, str]:
    return {k: v[0] for k, v in parse_qs(urlparse(location).query).items()}


async def consent(client, headers, client_id: str, challenge: str, **choice):
    """Up to the person's decision: the authorization request, then the consent page's
    two calls. Answers the redirect back to the client."""
    asked = await authorize(client, client_id, challenge)
    assert asked.status_code == 302, asked.text
    location = asked.headers["location"]
    assert location.startswith(f"{SITE}/oauth/consent?")
    request = query(location)["request"]
    shown = await client.get("/api/oauth/consent", params={"request": request}, headers=headers)
    assert shown.status_code == 200, shown.text
    decision = {
        "request": request,
        "allow": True,
        "scope": "read_write",
        "areas": ["race"],
        "expires_on": str(utcnow().date() + timedelta(days=30)),
        **choice,
    }
    decided = await client.post("/api/oauth/consent", json=decision, headers=headers)
    assert decided.status_code == 200, decided.text
    return shown.json(), decided.json()["redirect"]


async def exchange(client, client_id: str, code: str, verifier: str):
    return await client.post(
        "/api/oauth/token",
        data={
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": CALLBACK,
            "client_id": client_id,
            "code_verifier": verifier,
            "resource": RACE,
        },
    )


async def granted(client, caplog, **choice):
    """A registered client holding tokens of a fresh person's: (client_id, tokens, headers)."""
    headers = await signed_in(client, caplog)
    client_id = (await register(client)).json()["client_id"]
    verifier, challenge = pkce()
    _, back = await consent(client, headers, client_id, challenge, **choice)
    answer = await exchange(client, client_id, query(back)["code"], verifier)
    assert answer.status_code == 200, answer.text
    return client_id, answer.json(), headers


class TestDiscovery:
    async def test_an_area_asks_for_sign_in_and_names_its_metadata(self, client, endpoint):
        """S-11: a guest on an area gets a 401 naming the protected-resource metadata, which
        names the endpoint and the authorization server; that one's metadata names PKCE S256,
        registration, the token and revocation endpoints."""
        guest = await rpc(client, "tools/list", area="race")
        assert guest.status_code == 401
        challenge = guest.headers["www-authenticate"]
        metadata_url = f"{SITE}/.well-known/oauth-protected-resource/api/mcp/race"
        assert f'resource_metadata="{metadata_url}"' in challenge

        resource = await client.get("/.well-known/oauth-protected-resource/api/mcp/race")
        assert resource.status_code == 200, resource.text
        assert resource.json()["resource"] == RACE
        assert resource.json()["authorization_servers"] == [ISSUER]

        server = await client.get("/.well-known/oauth-authorization-server/api/oauth")
        assert server.status_code == 200, server.text
        meta = server.json()
        assert meta["issuer"] == ISSUER
        assert meta["code_challenge_methods_supported"] == ["S256"]
        for key, path in (
            ("authorization_endpoint", "/authorize"),
            ("token_endpoint", "/token"),
            ("registration_endpoint", "/register"),
            ("revocation_endpoint", "/revoke"),
        ):
            assert meta[key] == ISSUER + path

    async def test_the_whole_set_stays_open_to_guests(self, client, endpoint):
        """B-26: ``/api/mcp`` answers a guest with the public tools, not a 401."""
        assert sorted(await tools(client)) == sorted(mcp.PUBLIC_TOOLS)


class TestTheFlow:
    async def test_register_authorize_consent_exchange_call_refresh_revoke(
        self, client, caplog, endpoint
    ):
        """S-11: the whole way, and the grant is one of my access tokens."""
        headers = await signed_in(client, caplog)
        registered = await register(client)
        assert registered.status_code == 201, registered.text
        client_id = registered.json()["client_id"]

        verifier, challenge = pkce()
        shown, back = await consent(client, headers, client_id, challenge)
        assert shown["client_name"] == "Example Assistant"
        assert shown["redirect_host"] == "client.example.com"
        assert shown["areas"] == ["race"] and shown["scope"] == "read_write"
        assert back.startswith(CALLBACK) and query(back)["state"] == "st4te"

        answer = await exchange(client, client_id, query(back)["code"], verifier)
        assert answer.status_code == 200, answer.text
        tokens = answer.json()
        assert tokens["token_type"].lower() == "bearer" and tokens["expires_in"] <= 3600
        access, refresh = tokens["access_token"], tokens["refresh_token"]

        assert "put_race_result" in await tools(client, access, "race")
        mine = (await client.get("/api/me/tokens", headers=headers)).json()
        assert [(t["name"], t["signed_in_from_app"], t["areas"]) for t in mine] == [
            ("Example Assistant", True, ["race"])
        ]

        renewed = await client.post(
            "/api/oauth/token",
            data={"grant_type": "refresh_token", "refresh_token": refresh, "client_id": client_id},
        )
        assert renewed.status_code == 200, renewed.text
        fresh = renewed.json()
        assert fresh["refresh_token"] != refresh and fresh["access_token"] != access
        # Rotation: the old refresh token is spent, the old access token gone with it.
        again = await client.post(
            "/api/oauth/token",
            data={"grant_type": "refresh_token", "refresh_token": refresh, "client_id": client_id},
        )
        assert again.status_code == 400 and again.json()["error"] == "invalid_grant"
        assert (await rpc(client, "tools/list", token=access, area="race")).status_code == 401
        assert "put_race_result" in await tools(client, fresh["access_token"], "race")

        revoked = await client.post(
            "/api/oauth/revoke",
            # The MCP SDK's revocation form wants the field even from a public client.
            data={"token": fresh["refresh_token"], "client_id": client_id, "client_secret": ""},
        )
        assert revoked.status_code == 200, revoked.text
        gone = await rpc(client, "tools/list", token=fresh["access_token"], area="race")
        assert gone.status_code == 401
        assert (await client.get("/api/me/tokens", headers=headers)).json() == []

    async def test_revoking_under_me_ends_the_refresh_token(self, client, caplog, endpoint):
        """S-11: revoked in *Me › Access tokens*, the refresh token is refused too."""
        client_id, tokens, headers = await granted(client, caplog)
        row = (await client.get("/api/me/tokens", headers=headers)).json()[0]
        assert (
            await client.delete(f"/api/me/tokens/{row['id']}", headers=headers)
        ).status_code == 204
        renewed = await client.post(
            "/api/oauth/token",
            data={
                "grant_type": "refresh_token",
                "refresh_token": tokens["refresh_token"],
                "client_id": client_id,
            },
        )
        assert renewed.status_code == 400 and renewed.json()["error"] == "invalid_grant"

    async def test_denying_sends_the_client_back_with_access_denied(self, client, caplog):
        """S-11: *Deny* is the client's ``access_denied``, and no token is made."""
        headers = await signed_in(client, caplog)
        client_id = (await register(client)).json()["client_id"]
        _, back = await consent(client, headers, client_id, pkce()[1], allow=False)
        assert query(back) == {"error": "access_denied", "state": "st4te"}
        assert (await client.get("/api/me/tokens", headers=headers)).json() == []


class TestRefusals:
    async def test_a_wrong_verifier_is_refused(self, client, caplog):
        """S-11: PKCE — the code is worth nothing without its verifier."""
        headers = await signed_in(client, caplog)
        client_id = (await register(client)).json()["client_id"]
        _, back = await consent(client, headers, client_id, pkce()[1])
        answer = await exchange(client, client_id, query(back)["code"], pkce()[0])
        assert answer.status_code == 400 and answer.json()["error"] == "invalid_grant"

    async def test_a_code_is_used_once(self, client, caplog):
        """S-11: the second exchange of a code is refused."""
        headers = await signed_in(client, caplog)
        client_id = (await register(client)).json()["client_id"]
        verifier, challenge = pkce()
        _, back = await consent(client, headers, client_id, challenge)
        code = query(back)["code"]
        assert (await exchange(client, client_id, code, verifier)).status_code == 200
        reused = await exchange(client, client_id, code, verifier)
        assert reused.status_code == 400 and reused.json()["error"] == "invalid_grant"

    async def test_a_code_exchanged_twice_at_once_gives_one_grant(
        self, client, caplog, monkeypatch
    ):
        """S-11 (review B.11): two exchanges of one code at the same moment — each waits,
        with the grant in hand, until the other has it too (for at most a second) — give
        one pair of tokens; the other is refused."""
        headers = await signed_in(client, caplog)
        client_id = (await register(client)).json()["client_id"]
        verifier, challenge = pkce()
        _, back = await consent(client, headers, client_id, challenge)
        code = query(back)["code"]

        rotate, both = oauth.personal_tokens.rotate, Meeting(2)

        async def dawdling(*args, **kwargs):
            await both.arrive()
            return await rotate(*args, **kwargs)

        monkeypatch.setattr(oauth.personal_tokens, "rotate", dawdling)
        answers = await asyncio.gather(
            *(exchange(client, client_id, code, verifier) for _ in range(2))
        )
        assert sorted(a.status_code for a in answers) == [200, 400], [a.text for a in answers]
        assert [a.json()["error"] for a in answers if a.status_code == 400] == ["invalid_grant"]

    async def test_an_expired_code_is_refused(self, client, caplog):
        """S-11: a code lives minutes."""
        headers = await signed_in(client, caplog)
        client_id = (await register(client)).json()["client_id"]
        verifier, challenge = pkce()
        _, back = await consent(client, headers, client_id, challenge)
        async with SessionLocal() as session:
            await session.execute(
                update(PersonalToken)
                .where(PersonalToken.client_id == client_id)
                .values(code_expires_at=utcnow() - timedelta(seconds=1))
            )
            await session.commit()
        answer = await exchange(client, client_id, query(back)["code"], verifier)
        assert answer.status_code == 400 and answer.json()["error"] == "invalid_grant"

    async def test_an_unregistered_redirect_is_refused(self, client):
        """S-11: the redirect address must be one registered, exactly."""
        client_id = (await register(client)).json()["client_id"]
        asked = await authorize(
            client, client_id, pkce()[1], redirect="https://client.example.com/other"
        )
        assert asked.status_code == 400, asked.text

    async def test_registration_takes_https_or_loopback_only(self, client):
        """S-11: a plain-http redirect to another host is refused; loopback is fine."""
        refused = await register(client, "http://client.example.com/callback")
        assert refused.status_code == 400
        assert refused.json()["error"] == "invalid_redirect_uri"
        assert (await register(client, "http://127.0.0.1:33418/callback")).status_code == 201

    async def test_a_resource_that_is_not_ours_is_refused(self, client):
        """S-11: RFC 8707 — the grant is for one of our MCP endpoints, or none at all."""
        client_id = (await register(client)).json()["client_id"]
        asked = await authorize(
            client, client_id, pkce()[1], resource="https://elsewhere.example.com/api/mcp"
        )
        assert asked.status_code == 302
        assert query(asked.headers["location"])["error"] == "invalid_target"

    async def test_the_grant_holds_its_areas_and_its_scope(self, client, caplog, endpoint):
        """S-11: a read grant for the race area is refused another area and every write."""
        _, tokens, _ = await granted(client, caplog, scope="read")
        access = tokens["access_token"]
        refused = await rpc(client, "tools/list", token=access, area="editorial")
        assert refused.status_code == 403
        assert refused.json()["type"] == "/errors/token-area-refused"
        listed = await tools(client, access, "race")
        assert "get_admin_races" in listed and "put_race_result" not in listed
        writing = await call(
            client,
            "put_race_result",
            {"event_id": 1, "race_id": 1, "body": {}},
            token=access,
            area="race",
        )
        assert writing["isError"]

    async def test_the_grant_applies_to_the_event_chosen(self, client, caplog, endpoint, ids):
        """S-11: consenting, the person narrows the grant to one event; the grant then
        reads that event alone."""
        headers = await signed_in(client, caplog, "race_officer")
        mine, other = ids.event("dsbl-1-2026-act-1"), ids.event("dsbl-1-2026-act-2")
        client_id = (await register(client)).json()["client_id"]
        verifier, challenge = pkce()
        _, back = await consent(client, headers, client_id, challenge, target_id=mine)
        access = (await exchange(client, client_id, query(back)["code"], verifier)).json()[
            "access_token"
        ]
        own = await call(client, "get_admin_races", {"event_id": mine}, token=access, area="race")
        assert not own.get("isError"), own
        theirs = await call(
            client, "get_admin_races", {"event_id": other}, token=access, area="race"
        )
        assert theirs["isError"] and "token-scope-outside" in str(theirs)

    async def test_the_areas_chosen_must_hold_the_requested_endpoint(self, client, caplog):
        """S-11: consenting to areas that leave out the requested one is refused."""
        headers = await signed_in(client, caplog)
        client_id = (await register(client)).json()["client_id"]
        asked = await authorize(client, client_id, pkce()[1])
        request = query(asked.headers["location"])["request"]
        decided = await client.post(
            "/api/oauth/consent",
            json={
                "request": request,
                "allow": True,
                "scope": "read",
                "areas": ["editorial"],
                "expires_on": str(utcnow().date()),
            },
            headers=headers,
        )
        assert decided.status_code == 422, decided.text
        assert decided.json()["type"] == "/errors/oauth-area-not-requested"

    async def test_registration_is_rate_limited(self, seeded, monkeypatch):
        """S-11: a client address registers a few apps an hour, then is told to slow down —
        counted across the API's processes, so a second process refuses it as well."""
        monkeypatch.setattr(settings, "mcp_registrations_per_hour", 1)

        accepted = Response(status_code=201)  # the registration behind the middleware
        processes = [mcp._Registrations(accepted), mcp._Registrations(accepted)]
        answers = []
        for process in processes:
            transport = ASGITransport(app=process, client=("198.51.100.23", 4711))
            async with AsyncClient(transport=transport, base_url="http://testserver") as other:
                answers.append(await other.post("/register", json={}))
        assert answers[0].status_code == 201
        assert answers[1].status_code == 429 and answers[1].json()["error"] == "slow_down"


class TestAudit:
    async def test_granting_and_revoking_are_in_the_audit_log(self, client, caplog, endpoint):
        """S-11: the grant is written as made by the person, its end as revoked."""
        client_id, tokens, headers = await granted(client, caplog)
        token_id = (await client.get("/api/me/tokens", headers=headers)).json()[0]["id"]
        await client.post(
            "/api/oauth/revoke",
            data={"token": tokens["access_token"], "client_id": client_id, "client_secret": ""},
        )
        async with SessionLocal() as session:
            actions = (
                await session.execute(
                    select(AuditLog.action, AuditLog.payload).where(
                        AuditLog.entity_type == "personal_token", AuditLog.entity_id == token_id
                    )
                )
            ).all()
        assert sorted(a for a, _ in actions) == ["token_made", "token_revoked"]
        assert all(p["client"] == client_id for _, p in actions)
