"""The server's periodic loops, run by one API process of however many (issue #100).

The lifespan of every uvicorn worker starts this; the loops themselves — fetching SAP
results (``sap_scoring.poll``), purging expired rows (``retention.run``) — must run once,
not once per worker. Whichever process takes the Postgres advisory lock :data:`LOCK_KEY`
runs them; the others try again every :data:`RETRY_SECONDS`, so when the holder stops or
dies (its connection closes, the lock goes with it) another one takes over. No leader
election, no extra service: the lock is the database's.

The holder checks its connection every interval and stops its loops when it is lost. Until
it notices, another process may already have taken the lock — a few seconds of both
running, which the loops tolerate: each pass reads the state afresh and writes idempotently.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import zlib
from collections.abc import Awaitable, Callable, Sequence
from typing import Any

logger = logging.getLogger(__name__)

#: The advisory lock's key — a fixed number, the name's CRC so it reads as one.
LOCK_KEY = zlib.crc32(b"sbl-background-loops")
#: Seconds between a waiting process's tries, and between the holder's connection checks.
RETRY_SECONDS = 15.0


async def run_once_across_processes(
    dsn: str,
    loops: Sequence[Callable[[], Awaitable[None]]],
    *,
    key: int = LOCK_KEY,
    retry_seconds: float = RETRY_SECONDS,
) -> None:
    """Runs ``loops`` while this process holds the lock; forever, until cancelled."""
    import asyncpg

    while True:
        connection = None
        try:
            connection = await asyncpg.connect(dsn)
            if await connection.fetchval("SELECT pg_try_advisory_lock($1)", key):
                logger.info("this process runs the background loops")
                await _hold(connection, loops, retry_seconds)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("background loops: lost the lock's connection; trying again")
        finally:
            if connection is not None:
                with contextlib.suppress(Exception):
                    await connection.close()
        await asyncio.sleep(retry_seconds)


async def _hold(
    connection: Any, loops: Sequence[Callable[[], Awaitable[None]]], retry_seconds: float
) -> None:
    tasks = [asyncio.create_task(loop()) for loop in loops]
    try:
        while not all(task.done() for task in tasks):
            await asyncio.sleep(retry_seconds)
            await connection.fetchval("SELECT 1")
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
