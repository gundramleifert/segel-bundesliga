"""A short in-process cache for public answers many visitors ask for at once (issue #100).

On a matchday every open act page asks for its league's year after each result, and that
answer is built in Python every time — points are computed, never stored, and the clubs'
crests are looked up on read. CPU-bound work, so ``async`` does not spread it: N spectators
meant N identical computations queued in one process. :class:`ShortCache` makes it one.

Three properties, each tested in ``tests/unit/test_short_cache.py``:

* **Keyed by the data's version**, so a change is never served stale. :func:`data_version`
  moves when this process commits a write (a SQLAlchemy ``after_commit`` that saw a flush
  or a DML statement) — bookkeeping no public answer reads excepted (:data:`UNSEEN`: a
  sign-in, an audit row, a token used; review B.10) — and when the live hub hears a
  change — its own or, with several processes, another one's over Postgres ``NOTIFY``
  (``app/live.py``). A cached answer outlives neither.
* **Briefly** — ``SBL_PUBLIC_CACHE_SECONDS`` (a few seconds; 0 turns it off). The window
  only matters for what the version cannot see: a write in *another* API process that
  publishes nothing live (an admin renaming a club), or a crest file replaced on storage.
  Those show within the window.
* **Single-flight**: concurrent misses of one key await the one computation in flight
  instead of each starting their own. If the request computing it goes away (the client
  disconnected), a waiter takes over rather than failing.

The cache lives in each process, which is fine: every process keys on its own view of the
version, and a process that has not heard of a change yet has not told its streams either.

Only for answers that do not depend on who asks — the caller says so by using it.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable, Hashable

from sqlalchemy import event, inspect
from sqlalchemy.orm import ORMExecuteState, Session

#: Commits of this process that wrote something.
_write_count = 0

#: Writes no public answer reads, so they leave the version alone (review B.10): table →
#: the columns ignored, ``None`` for the whole table. A sign-in writes a code, an attempt,
#: an audit row and the account's ``last_login_at``; a token's use writes the token.
UNSEEN: dict[str, frozenset[str] | None] = {
    "audit_log": None,
    "login_code": None,
    "sign_in_attempt": None,
    "password_credential": None,
    "identity": None,
    "personal_token": None,
    "oauth_client": None,
    "feedback": None,
    "import_key": None,
    "app_user": frozenset({"last_login_at"}),
}


def _seen(instance: object, new_or_gone: bool) -> bool:
    table = getattr(instance, "__tablename__", None)
    if table not in UNSEEN:
        return True
    ignored = UNSEEN[table]
    if ignored is None:
        return False
    if new_or_gone:
        return True
    changed = {a.key for a in inspect(instance).attrs if a.history.has_changes()}
    return bool(changed - ignored)


def _note_write(session: Session, *_: object) -> None:
    if any(_seen(o, True) for o in (*session.new, *session.deleted)) or any(
        _seen(o, False) for o in session.dirty
    ):
        session.info["sbl_wrote"] = True


def _note_dml(state: ORMExecuteState) -> None:
    if state.is_insert or state.is_update or state.is_delete:
        table = getattr(state.statement, "table", None)
        if getattr(table, "name", None) not in UNSEEN or UNSEEN[table.name] is not None:
            state.session.info["sbl_wrote"] = True


def _after_commit(session: Session) -> None:
    global _write_count
    if session.info.pop("sbl_wrote", False):
        _write_count += 1


def _after_rollback(session: Session) -> None:
    session.info.pop("sbl_wrote", None)


event.listen(Session, "after_flush", _note_write)
event.listen(Session, "do_orm_execute", _note_dml)
event.listen(Session, "after_commit", _after_commit)
event.listen(Session, "after_soft_rollback", lambda session, _: _after_rollback(session))


def data_version() -> tuple[int, int]:
    """What a cached answer is keyed by: this process's committed writes, and the changes
    the live hub has heard of (local and, over ``NOTIFY``, every other process's)."""
    from app.live import hub

    return (_write_count, hub.generation)


class ShortCache[T]:
    """``await cache.get(key, compute)`` — ``compute()`` at most once per key, version and
    window, however many ask at the same time."""

    def __init__(
        self,
        ttl: Callable[[], float],
        *,
        version: Callable[[], Hashable] = data_version,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ttl = ttl
        self._version = version
        self._clock = clock
        self._values: dict[Hashable, tuple[float, T]] = {}
        self._flights: dict[Hashable, asyncio.Future[T]] = {}

    async def get(self, key: Hashable, compute: Callable[[], Awaitable[T]]) -> T:
        ttl = self._ttl()
        if ttl <= 0:
            return await compute()
        while True:
            full = (key, self._version())
            hit = self._values.get(full)
            if hit is not None and hit[0] > self._clock():
                return hit[1]
            flight = self._flights.get(full)
            if flight is None:
                break
            try:
                return await asyncio.shield(flight)
            except asyncio.CancelledError:
                if flight.cancelled():
                    continue  # the request computing it went away; ask again
                raise

        flight = asyncio.get_running_loop().create_future()
        # An error nobody waited for is still retrieved, so asyncio does not log it.
        flight.add_done_callback(lambda f: f.cancelled() or f.exception())
        self._flights[full] = flight
        try:
            value = await compute()
        except asyncio.CancelledError:
            flight.cancel()
            raise
        except BaseException as error:
            flight.set_exception(error)
            raise
        finally:
            if self._flights.get(full) is flight:
                del self._flights[full]
        now = self._clock()
        # What another version or an expired window holds is never asked for again.
        self._values = {k: v for k, v in self._values.items() if v[0] > now and k[1] == full[1]}
        self._values[full] = (now + ttl, value)
        flight.set_result(value)
        return value

    def clear(self) -> None:
        self._values.clear()
