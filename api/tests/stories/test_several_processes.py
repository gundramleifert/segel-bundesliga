"""The API as several processes (issue #100): a change reaches every process's streams, and
the periodic loops run in one of them.

Each "process" here is a hub with its own relay and its own Postgres connection — what a
uvicorn worker has — side by side in one test, against the test database's server.
"""

import asyncio

import asyncpg
import pytest

from app.background import run_once_across_processes
from app.db import asyncpg_dsn
from app.live import Hub, Relay


async def next_frames(hub: Hub, topic: str, count: int, *, timeout: float = 5.0) -> list[bytes]:
    """The first ``count`` frames after the ``retry:`` line of a stream opened now."""
    stream = hub.stream(topic, heartbeat=60)
    frames: list[bytes] = []
    try:
        await anext(stream)  # retry:
        async with asyncio.timeout(timeout):
            async for chunk in stream:
                frames.append(chunk)
                if len(frames) == count:
                    break
    finally:
        await stream.aclose()
    return frames


async def subscribed(hub: Hub, topic: str) -> None:
    while hub.subscribers(topic) == 0:
        await asyncio.sleep(0.01)


@pytest.fixture
async def processes(seeded):
    """Two API processes' hubs, each relayed — ``a`` and ``b``."""
    hubs = (Hub(), Hub())
    relays = [Relay(hub, asyncpg_dsn(), reconnect_seconds=0.05) for hub in hubs]
    for relay in relays:
        await relay.start()
    async with asyncio.timeout(5):
        for relay in relays:
            await relay.listening.wait()
    yield hubs
    for relay in relays:
        await relay.stop()


class TestAChangeReachesEveryProcess:
    """As a spectator, I want the act page to follow the results whichever API process my
    stream landed in — Story B-5."""

    async def test_a_change_published_in_one_process_reaches_a_stream_in_another(self, processes):
        """B-5: the race committee's result is committed in process a; a spectator's
        stream held by process b hears it, over Postgres NOTIFY."""
        a, b = processes
        listening = asyncio.create_task(next_frames(b, "event:7", 1))
        await subscribed(b, "event:7")
        generation = b.generation

        a.publish("event:7")

        [frame] = await listening
        assert frame.startswith(b"event: change\n")
        assert b'"topic":"event:7"' in frame
        assert b.generation == generation + 1, "the cached league answers move on too"

    async def test_a_process_does_not_hear_its_own_change_twice(self, processes):
        """B-5: the publishing process delivered at once; the NOTIFY echo is ignored."""
        a, b = processes
        listening = asyncio.create_task(next_frames(b, "event:8", 1))
        await subscribed(b, "event:8")
        a.publish("event:8")
        await listening
        assert a.version("event:8") == 1
        assert b.version("event:8") == 1

    async def test_a_payload_frame_reaches_the_other_process(self, processes):
        """B-5: an inline frame (boat positions, L-1) travels the same way."""
        a, b = processes
        listening = asyncio.create_task(next_frames(b, "event:9", 1))
        await subscribed(b, "event:9")
        a.send("event:9", "positions", {"boats": [1, 2]})
        [frame] = await listening
        assert frame == b'event: positions\ndata: {"boats":[1,2]}\n\n'

    async def test_a_process_cut_off_refetches_what_it_may_have_missed(self, processes):
        """B-5: when a process's relay loses its connection, it cannot know what it
        missed — on reconnecting, every stream it holds is told to refetch once."""
        _, b = processes
        listening = asyncio.create_task(next_frames(b, "event:10", 1))
        await subscribed(b, "event:10")
        killer = await asyncpg.connect(asyncpg_dsn())
        try:
            await killer.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity"
                " WHERE query LIKE 'LISTEN%' AND datname = current_database()"
            )
        finally:
            await killer.close()
        [frame] = await listening
        assert b'"topic":"event:10"' in frame


class TestTheLoopsRunOnce:
    """As the association, I want SAP's results fetched and expired rows purged once, not
    once per API process — Stories WL-5, B-9."""

    async def test_only_the_process_holding_the_lock_runs_them_and_another_takes_over(self, seeded):
        """WL-5, B-9: of two processes, one runs the loops; when it stops, the other
        takes the lock and runs them."""
        started: list[str] = []

        def loop(name: str):
            async def run() -> None:
                started.append(name)
                await asyncio.Event().wait()  # a loop runs until cancelled

            return run

        key = 424242
        first = asyncio.create_task(
            run_once_across_processes(asyncpg_dsn(), [loop("a")], key=key, retry_seconds=0.05)
        )
        async with asyncio.timeout(5):
            while not started:
                await asyncio.sleep(0.01)
        second = asyncio.create_task(
            run_once_across_processes(asyncpg_dsn(), [loop("b")], key=key, retry_seconds=0.05)
        )
        try:
            await asyncio.sleep(0.5)  # ten of b's tries
            assert started == ["a"]

            first.cancel()
            await asyncio.gather(first, return_exceptions=True)
            async with asyncio.timeout(5):
                while len(started) < 2:
                    await asyncio.sleep(0.01)
            assert started == ["a", "b"]
        finally:
            for task in (first, second):
                task.cancel()
            await asyncio.gather(first, second, return_exceptions=True)
