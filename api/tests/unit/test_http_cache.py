"""REVIEW_2027-01 L.7: public answers are cacheable, live ones always revalidated, signed-in
ones left alone (`app/http_cache.py`)."""

import pytest
from fastapi.routing import iter_route_contexts

from app import http_cache
from app.main import app
from tests.architecture.test_access import OPEN
from tests.stories.test_create_event import admin


async def test_a_public_read_is_kept_briefly_and_revalidated_with_its_etag(client):
    first = await client.get("/api/leagues")
    assert first.status_code == 200
    cache_control = first.headers["cache-control"]
    assert cache_control.startswith("public, max-age=")
    assert "stale-while-revalidate=" in cache_control
    assert "Authorization" in first.headers["vary"]
    etag = first.headers["etag"]
    assert etag.startswith('W/"')

    again = await client.get("/api/leagues", headers={"If-None-Match": etag})
    assert again.status_code == 304
    assert again.content == b""
    assert again.headers["etag"] == etag
    assert again.headers["cache-control"] == cache_control

    other = await client.get("/api/leagues", headers={"If-None-Match": 'W/"something-else"'})
    assert other.status_code == 200
    assert other.json() == first.json()


async def test_a_live_answer_is_revalidated_every_time(client):
    """A league's year changes with every result, and a live change refetches it: a browser
    may keep it, but must ask first — and the answer to that is a 304 while nothing moved."""
    first = await client.get("/api/leagues/1-liga")
    assert first.status_code == 200
    assert first.headers["cache-control"] == "public, no-cache"
    etag = first.headers["etag"]
    again = await client.get("/api/leagues/1-liga", headers={"If-None-Match": etag})
    assert again.status_code == 304


async def test_a_signed_in_answer_gets_no_public_cache(client, caplog):
    headers = await admin(client, caplog, "http-cache-admin@example.com")
    response = await client.get("/api/leagues", headers=headers)
    assert response.status_code == 200
    assert "etag" not in response.headers
    assert "public" not in response.headers.get("cache-control", "")


async def test_an_error_is_not_cached(client):
    response = await client.get("/api/leagues/no-such-league")
    assert response.status_code == 404
    assert "etag" not in response.headers
    assert "cache-control" not in response.headers


async def test_the_stream_is_not_touched():
    """The live stream is not in either list, so no answer of it is ever held back."""
    assert "/api/live" not in http_cache.KEPT | http_cache.REVALIDATED


@pytest.mark.parametrize("path", sorted(http_cache.KEPT | http_cache.REVALIDATED))
def test_only_public_reads_are_cached(path):
    """Every cached path is an open GET that shows published data only — never a route
    behind sign-in, a credential in the URL, or an answer about the caller."""
    assert OPEN.get(f"GET {path}", "").startswith("public"), path
    routes = {route.path for route in iter_route_contexts(app.routes)}
    assert path in routes


def test_a_path_is_kept_or_revalidated_not_both():
    assert not http_cache.KEPT & http_cache.REVALIDATED
