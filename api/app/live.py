"""Live updates over Server-Sent Events, fanned out in this process (Story B-5).

The page a spectator has open must change within seconds of the race committee entering a
result — without a reload, and without every visitor polling the standings. This module is
the server half of that: a ``Hub`` of topics, each with the queues of the browsers
currently listening.

**Live is an event.** The one topic is ``event:{id}``: a series is never "live", it only
has an event that is, and a result changes the series table *because* it changes that
event. A page showing a series table therefore listens on the series' running event (or
the next planned one, so it hears the start) and refetches its own table — there is no
``series:`` topic to keep in step with the event's. Boat positions (Story L-1) will ride
the same topic.

Four rules, decided in ``docs/PLAN_LIVE_IMPLEMENTATION.md`` §3 and worth restating where
they are enforced:

* **SSE, not WebSocket.** Traffic is one-directional, ``EventSource`` reconnects by itself
  with ``Last-Event-ID``, it rides the plain HTTP path through every proxy, and it needs no
  bearer token — which it *cannot* send, and live spectator data is public anyway.
* **A ``change`` frame carries a version token, not the payload.** The browser invalidates
  the query keys it holds and refetches through the generated client, so the stream never
  ships a second serialization of a table that could disagree with the first. Boat
  positions (Story L-1) are the one inline payload, sent with :meth:`Hub.send`.
* **Publish after the commit, never inside the transaction.** A subscriber that refetches
  while the writer's transaction is still open reads the *old* rows and stays stale until
  the next change. Routers therefore call :meth:`Hub.publish` on the line *after*
  ``await session.commit()``; nothing here can enforce that, so it is said here.
* **Every API process hears every change** (issue #100). The server runs several uvicorn
  workers (``SBL_API_WORKERS``), and a browser's stream sits in whichever one took it. So
  :meth:`Hub.publish` delivers here at once and hands the change to the :class:`Relay`,
  which sends it over Postgres ``NOTIFY`` on channel :data:`CHANNEL`; every other
  process's relay ``LISTEN``s and delivers it to its own streams. No new service — the
  database is already there. Still after the commit: the relay sends what was published,
  and publishing comes after ``commit()``. Without a relay (tests, a script) the hub is
  what it always was, one process's fan-out.

A slow subscriber never stalls a writer: queues are bounded and the oldest frame is
dropped — a ``change`` frame is idempotent (refetch once), so losing one to a newer one
costs nothing. A heartbeat comment every :data:`HEARTBEAT_SECONDS` keeps proxies from
closing a stream that happens to be quiet between races.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import math
import time
import uuid
from collections import defaultdict
from collections.abc import AsyncIterator, Awaitable, Callable, Iterable
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)

#: Frames a subscriber may fall behind before the oldest is dropped.
QUEUE_SIZE = 64
#: Seconds between heartbeat comments on an otherwise quiet stream.
HEARTBEAT_SECONDS = 15.0
#: What the browser is told to wait before reconnecting, in milliseconds.
RETRY_MILLIS = 3000


@dataclass(frozen=True)
class Frame:
    """One SSE message: an ``event:`` name, a JSON ``data:`` line, optionally an ``id:``."""

    event: str
    data: dict[str, object]
    id: int | None = None

    def encode(self) -> bytes:
        lines = [f"event: {self.event}"]
        if self.id is not None:
            lines.append(f"id: {self.id}")
        lines.append(f"data: {json.dumps(self.data, separators=(',', ':'))}")
        return ("\n".join(lines) + "\n\n").encode()


def change_frame(topic: str, version: int) -> Frame:
    return Frame("change", {"topic": topic, "version": version}, id=version)


class Hub:
    def __init__(self, queue_size: int = QUEUE_SIZE) -> None:
        self._queues: dict[str, set[asyncio.Queue[Frame | None]]] = defaultdict(set)
        self._versions: dict[str, int] = defaultdict(int)
        self._queue_size = queue_size
        #: Changes heard of, on any topic — part of ``app/cache.py::data_version``, so a
        #: cached public answer never outlives a change the streams announce.
        self.generation = 0
        #: Carries publishes to the other API processes; set while the server runs.
        self.relay: Relay | None = None
        #: Frames dropped because a subscriber fell behind. Observability, and the unit
        #: test's proof that a slow reader costs the writer nothing.
        self.dropped = 0

    def version(self, topic: str) -> int:
        """The topic's change counter — what the last ``change`` frame carried."""
        return self._versions[topic]

    def subscribers(self, topic: str) -> int:
        return len(self._queues.get(topic, ()))

    def publish(self, *topics: str) -> None:
        """Something about each topic changed: bump its version, tell every listener —
        here, and through the relay in every other API process.

        Call this **after** ``await session.commit()`` — see the module docstring.
        """
        self._publish_here(topics)
        if self.relay is not None:
            self.relay.send({"publish": list(topics)})

    def _publish_here(self, topics: Iterable[str]) -> None:
        for topic in topics:
            self._versions[topic] += 1
            self.generation += 1
            self._deliver(topic, change_frame(topic, self._versions[topic]))

    def send(self, topic: str, event: str, data: dict[str, object]) -> None:
        """A payload frame — boat positions. Leaves the version alone: nothing to refetch."""
        self._deliver(topic, Frame(event, data))
        if self.relay is not None:
            self.relay.send({"send": [topic, event, data]})

    def receive(self, message: dict[str, Any]) -> None:
        """What another process published or sent, from the relay: delivered here only."""
        if "publish" in message:
            self._publish_here(message["publish"])
        elif "send" in message:
            topic, event, data = message["send"]
            self._deliver(topic, Frame(event, data))

    def resync(self) -> None:
        """The relay was cut off and may have missed changes: every topic with a listener
        here gets a ``change`` — one refetch each, which costs less than a stale page."""
        self._publish_here(list(self._queues))

    def _deliver(self, topic: str, frame: Frame | None) -> None:
        for queue in list(self._queues.get(topic, ())):
            if queue.full():
                queue.get_nowait()
                self.dropped += 1
            queue.put_nowait(frame)

    async def stream(
        self,
        topic: str,
        *,
        last_event_id: int | None = None,
        heartbeat: float = HEARTBEAT_SECONDS,
    ) -> AsyncIterator[bytes]:
        """The bytes of one subscriber's stream, until shutdown or the client goes away.

        ``last_event_id`` is what a reconnecting browser sends. When it differs from the
        version the hub knows, a ``change`` frame goes out first: the browser missed
        something while it was away — or the server restarted and counts from zero again,
        which to the browser is the same thing — and one refetch settles it.
        """
        queue: asyncio.Queue[Frame | None] = asyncio.Queue(self._queue_size)
        self._queues[topic].add(queue)
        try:
            yield f"retry: {RETRY_MILLIS}\n\n".encode()
            current = self.version(topic)
            if last_event_id is not None and last_event_id != current:
                yield change_frame(topic, current).encode()
            while True:
                try:
                    frame = await asyncio.wait_for(queue.get(), heartbeat)
                except TimeoutError:
                    yield b": keep-alive\n\n"
                    continue
                if frame is None:
                    return
                yield frame.encode()
        finally:
            queues = self._queues.get(topic)
            if queues is not None:
                queues.discard(queue)
                if not queues:
                    del self._queues[topic]

    async def shutdown(self) -> None:
        """Ends every open stream, so the server stops instead of waiting on them.

        The hub stays usable afterwards — a new subscriber simply starts a new stream —
        which is what lets a test end the streams it opened without a server restart.
        """
        for topic in list(self._queues):
            self._deliver(topic, None)


class Coalescer:
    """Runs ``work(key)`` at most once per ``interval`` seconds per key, however often asked.

    Seven phones posting a batch every few seconds each must not cost seven full live
    snapshots per interval (Story L-1): :meth:`request` only marks the key dirty, and one
    in-process task per key does the work — at once when the key has been quiet for an
    interval (the leading edge, so the first batch reaches spectators promptly), then once
    more after the interval for everything that arrived meanwhile (the trailing edge, so
    the last batch is never left unpublished). The task ends when nothing is dirty.

    Per process: the positions a process ingests are published from it, and the relay
    carries the frame to the others. ``clock`` and ``sleep`` are injectable so a test
    drives time instead of waiting for it.
    """

    def __init__(
        self,
        work: Callable[[int], Awaitable[None]],
        interval: Callable[[], float],
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._work = work
        self._interval = interval
        self._clock = clock
        self._sleep = sleep
        self._dirty: set[int] = set()
        self._last: dict[int, float] = {}
        self._tasks: dict[int, asyncio.Task[None]] = {}

    def request(self, key: int) -> None:
        """Something changed for ``key``; its work will run, soon and once."""
        self._dirty.add(key)
        if key not in self._tasks:
            self._tasks[key] = asyncio.create_task(self._run(key), name=f"coalesce:{key}")

    async def _run(self, key: int) -> None:
        try:
            while key in self._dirty:
                wait = self._last.get(key, -math.inf) + self._interval() - self._clock()
                if wait > 0:
                    await self._sleep(wait)
                self._dirty.discard(key)
                self._last[key] = self._clock()
                try:
                    await self._work(key)
                except Exception:
                    logger.exception("coalesced work for %s failed", key)
        finally:
            self._tasks.pop(key, None)

    async def drain(self) -> None:
        """Waits until every pending run has happened — for tests, and an orderly stop."""
        while self._tasks:
            await asyncio.gather(*list(self._tasks.values()), return_exceptions=True)

    async def shutdown(self) -> None:
        """Cancels pending runs; the next :meth:`request` starts afresh."""
        tasks = list(self._tasks.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self._dirty.clear()


#: The Postgres channel the API processes tell each other about changes on.
CHANNEL = "sbl_live"
#: Postgres refuses a NOTIFY payload of 8000 bytes or more.
MAX_PAYLOAD = 7900
#: Seconds before a lost relay connection is tried again.
RECONNECT_SECONDS = 2.0


class Relay:
    """One API process's line to the others: Postgres ``LISTEN``/``NOTIFY`` on
    :data:`CHANNEL` (issue #100).

    One connection per process, opened by :meth:`start` in the server's lifespan, does
    both: it listens, and a single sender task sends what :meth:`send` queued, in order.
    A message carries the sending process's ``origin``, so a process ignores its own echo
    — it already delivered locally. ``send`` may be called from any thread (a storage
    write runs in one), so it only queues.

    Handlers by kind: ``hub`` gets ``publish``/``send``; anything else registered with
    :meth:`on` — the storage's ``forget`` — gets its value. When the connection drops, the
    relay reconnects, and calls :meth:`Hub.resync`: what it missed meanwhile is unknown,
    so every listened topic refetches once.
    """

    def __init__(
        self,
        hub: Hub,
        dsn: str,
        *,
        reconnect_seconds: float = RECONNECT_SECONDS,
    ) -> None:
        self.hub = hub
        self.origin = uuid.uuid4().hex
        self._dsn = dsn
        self._reconnect_seconds = reconnect_seconds
        self._handlers: dict[str, Callable[[Any], None]] = {}
        self._loop: asyncio.AbstractEventLoop | None = None
        self._outbox: asyncio.Queue[str] | None = None
        self._task: asyncio.Task[None] | None = None
        self._pending: str | None = None
        #: Set while the connection listens — for tests, and an orderly start.
        self.listening = asyncio.Event()

    def on(self, kind: str, handler: Callable[[Any], None]) -> None:
        self._handlers[kind] = handler

    def send(self, message: dict[str, Any]) -> None:
        payload = json.dumps({"origin": self.origin, **message}, separators=(",", ":"))
        if len(payload.encode()) > MAX_PAYLOAD:
            logger.warning("live message too large for NOTIFY, not relayed: %s", payload[:80])
            return
        if self._loop is None or self._outbox is None:
            return
        self._loop.call_soon_threadsafe(self._outbox.put_nowait, payload)

    async def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._outbox = asyncio.Queue()
        self.hub.relay = self
        self._task = asyncio.create_task(self._run(), name="live-relay")

    async def stop(self) -> None:
        if self.hub.relay is self:
            self.hub.relay = None
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
        self._task = None

    def _received(self, _connection: object, _pid: int, _channel: str, payload: str) -> None:
        try:
            message = json.loads(payload)
        except ValueError:
            return
        if message.pop("origin", None) == self.origin:
            return
        for kind, value in message.items():
            if kind in ("publish", "send"):
                self.hub.receive({kind: value})
            elif (handler := self._handlers.get(kind)) is not None:
                handler(value)

    async def _run(self) -> None:
        import asyncpg

        first = True
        while True:
            connection = None
            try:
                connection = await asyncpg.connect(self._dsn)
                lost = asyncio.Event()
                connection.add_termination_listener(lambda _, lost=lost: lost.set())
                await connection.add_listener(CHANNEL, self._received)
                self.listening.set()
                if not first:
                    self.hub.resync()
                first = False
                await self._send_until(connection, lost)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("live relay lost its connection; retrying")
            finally:
                self.listening.clear()
                if connection is not None and not connection.is_closed():
                    with contextlib.suppress(Exception):
                        await connection.close()
            await asyncio.sleep(self._reconnect_seconds)

    async def _send_until(self, connection: Any, lost: asyncio.Event) -> None:
        """Sends the outbox in order until the connection is lost. A message whose send
        failed is kept and goes first on the next connection."""
        assert self._outbox is not None
        while not lost.is_set():
            if self._pending is None:
                getting = asyncio.ensure_future(self._outbox.get())
                losing = asyncio.ensure_future(lost.wait())
                try:
                    await asyncio.wait({getting, losing}, return_when=asyncio.FIRST_COMPLETED)
                finally:
                    got = getting.done()
                    losing.cancel()
                    if not got:
                        getting.cancel()
                if not got:
                    return
                self._pending = getting.result()
            await connection.execute("SELECT pg_notify($1, $2)", CHANNEL, self._pending)
            self._pending = None


def event_topic(event_id: int) -> str:
    """The topic of one event — the only shape a topic has, written in one place."""
    return f"event:{event_id}"


hub = Hub()
