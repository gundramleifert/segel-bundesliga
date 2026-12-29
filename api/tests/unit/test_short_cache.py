"""The short public cache (issue #100, ``app/cache.py``): one computation for many askers,
never an answer older than the data's version."""

import asyncio

import pytest

from app.cache import ShortCache


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def counting(value="answer", *, delay=0.01):
    calls = []

    async def compute():
        calls.append(1)
        await asyncio.sleep(delay)
        return value

    return compute, calls


async def test_concurrent_misses_compute_once():
    """B-5: twenty spectators asking at once cost one computation."""
    cache = ShortCache(lambda: 5.0, version=lambda: 1)
    compute, calls = counting()
    answers = await asyncio.gather(*(cache.get("1-liga", compute) for _ in range(20)))
    assert answers == ["answer"] * 20
    assert len(calls) == 1
    await cache.get("1-liga", compute)
    assert len(calls) == 1, "within the window, a hit"


async def test_a_new_version_is_never_answered_from_the_old_one():
    """B-5: a change committed or announced moves the version, and the next ask computes."""
    version = [1]
    cache = ShortCache(lambda: 5.0, version=lambda: version[0])
    compute, calls = counting()
    await cache.get("k", compute)
    version[0] = 2
    await cache.get("k", compute)
    assert len(calls) == 2


async def test_the_window_ends():
    clock = Clock()
    cache = ShortCache(lambda: 5.0, version=lambda: 1, clock=clock)
    compute, calls = counting()
    await cache.get("k", compute)
    clock.now = 4.9
    await cache.get("k", compute)
    clock.now = 5.1
    await cache.get("k", compute)
    assert len(calls) == 2


async def test_zero_seconds_turns_it_off():
    cache = ShortCache(lambda: 0, version=lambda: 1)
    compute, calls = counting()
    await asyncio.gather(cache.get("k", compute), cache.get("k", compute))
    assert len(calls) == 2


async def test_an_error_reaches_every_waiter_and_is_not_kept():
    cache = ShortCache(lambda: 5.0, version=lambda: 1)
    calls = []

    async def failing():
        calls.append(1)
        await asyncio.sleep(0.01)
        raise LookupError("league-not-found")

    results = await asyncio.gather(
        *(cache.get("k", failing) for _ in range(3)), return_exceptions=True
    )
    assert all(isinstance(r, LookupError) for r in results)
    assert len(calls) == 1
    with pytest.raises(LookupError):
        await cache.get("k", failing)
    assert len(calls) == 2, "an error is not cached"


async def test_a_waiter_takes_over_when_the_computing_request_goes_away():
    """The client whose request computes disconnects: the others still get an answer."""
    cache = ShortCache(lambda: 5.0, version=lambda: 1)
    compute, calls = counting(delay=0.05)
    leader = asyncio.create_task(cache.get("k", compute))
    await asyncio.sleep(0.01)
    waiter = asyncio.create_task(cache.get("k", compute))
    await asyncio.sleep(0.01)
    leader.cancel()
    assert await waiter == "answer"
    assert len(calls) == 2
