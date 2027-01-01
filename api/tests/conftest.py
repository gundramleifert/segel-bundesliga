"""Common test setup.

Each test run gets a fresh Postgres database with the complete seed: the real 2026 season
of every league. What needs squads, crews or a live act asks for the practice season
(`season`, `season_2`) — three acts, one final, one live, one planned. Story tests check
against realistic data volumes — 18 teams and 48 races per matchday — rather than
hand-crafted minimal cases where scoring errors would go unnoticed.
"""

import asyncio
import hashlib
import json
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path

import pytest
import time_machine

# The suite's world is the seed's: the real seasons up to 2026, the 1. and 2. Liga 2027 as
# drafts, the practice season in 2026 (`app/practice.py::YEAR`). "This year" is read from
# the clock (`app/services/series.py::current_year`), so on 2027-01-01 every test that
# takes 2026 for the current season went red at once, in CI as at a desk. The clock is
# set to a day of that world instead — still ticking, so durations and expiries work —
# and moves on when the seed gets a new season.
TODAY = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
time_machine.travel(TODAY, tick=True).start()

# Must come at the very top, not in a fixture: app.config builds its settings on
# import, and the engine depends on it. Once any test module imports app.config,
# the database URL is fixed. The suite runs on a Postgres server — compose.dev.yml's
# unless `SBL_TEST_DATABASE_URL` names another — and each xdist worker gets fresh
# databases of its own there, dropped and created at the start of the run.
_TEST_DB_DIR = Path(tempfile.mkdtemp(prefix="sbl-tests-"))
_SERVER_URL = os.environ.get(
    "SBL_TEST_DATABASE_URL", "postgresql+asyncpg://sbl:sbl@localhost:5432/sbl"
)
_WORKER = os.environ.get("PYTEST_XDIST_WORKER", "main")
# The databases are named for the checkout, so two runs at once — two worktrees, two agents —
# never drop each other's (REVIEW_2027-01 T.2). `SBL_TEST_RUN` names a run explicitly.
_RUN = (
    os.environ.get("SBL_TEST_RUN")
    or hashlib.sha1(str(Path(__file__).resolve().parents[2]).encode()).hexdigest()[:8]
)


async def _fresh_database(name: str) -> str:
    """The database `name` on the test server, dropped and created empty, as a URL. The
    server's own database is only used to issue the CREATE DATABASE."""
    import asyncpg
    from sqlalchemy.engine import make_url

    server = make_url(_SERVER_URL)
    dsn = server.set(drivername="postgresql").render_as_string(hide_password=False)
    try:
        connection = await asyncpg.connect(dsn)
    except OSError as error:
        raise RuntimeError(
            f"No Postgres for the tests at {server.host}:{server.port} — start it with "
            "`docker compose -f compose.dev.yml up -d db` (or set SBL_TEST_DATABASE_URL)."
        ) from error
    try:
        # WITH (FORCE): a run that crashed may have left a connection open.
        await connection.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        await connection.execute(f'CREATE DATABASE "{name}"')
    finally:
        await connection.close()
    return server.set(database=name).render_as_string(hide_password=False)


os.environ["SBL_DATABASE_URL"] = asyncio.run(_fresh_database(f"sbl_test_{_RUN}_{_WORKER}"))
os.environ.setdefault("SBL_JWT_SECRET", "testgeheimnis-nur-fuer-die-testsuite")
# The development routes are part of what the suite checks (test_access.py lists /api/dev):
# assigned, not left to the shell, so a run in CI — where nobody exports it — checks the same
# routes as a run at a desk (2026-12-22; CI had been red on this alone since 2026-12-03).
os.environ["SBL_DEV_LOGIN"] = "true"
# Uploads (sailor photos, Story S-2) also get their own throwaway directory — otherwise
# a test run would leave files behind under the real api/uploads/, and a fresh database's
# ids (see test_login_and_roles.py::make_user) could make one run's leftover photo look
# like it belongs to an unrelated sailor in the next.
# Assigned, not `setdefault`: pytest-xdist's workers inherit the environment of the
# process that started them, so a default would hand every worker the first one's
# directory — while each has its own database with the same ids.
os.environ["SBL_UPLOADS_DIR"] = str(_TEST_DB_DIR / "uploads")
# SAP Sailing is never called live: no polling, and the tests put a simulated SAP behind
# the client (`app/routers/sap.py::sap_client`).
os.environ["SBL_SAP_POLL_SECONDS"] = "0"
os.environ["SBL_RETENTION_PURGE_HOURS"] = "0"
# Every test signs in from the same client, many times over: the sign-in limits are off,
# and `test_sign_in_limits.py` switches them on.
for _limit in ("ADDRESS_15MIN", "ADDRESS_DAY", "CLIENT_15MIN", "CLIENT_DAY"):
    os.environ[f"SBL_SIGN_IN_PER_{_limit}"] = "0"
os.environ["SBL_MCP_REGISTRATIONS_PER_HOUR"] = "0"
os.environ["SBL_SAP_BOATS"] = json.dumps(
    {c: f"sap-boat-{c.lower()}" for c in ("BLACK", "GREEN", "DARKBLUE", "RED", "GRAY", "ORANGE")}
)


@pytest.fixture
async def empty_database() -> str:
    """A database of no tables, apart from the seeded one — for a test that builds its own
    small world (an import into nothing, a send to SAP). Emptied again for each test."""
    return await _fresh_database(f"sbl_test_{_RUN}_{_WORKER}_empty")


@pytest.fixture(scope="session")
def database_url() -> str:
    return os.environ["SBL_DATABASE_URL"]


@pytest.fixture(scope="session")
async def seeded(database_url: str):
    from alembic.config import Config

    from alembic import command
    from app.db import engine
    from app.seed import seed

    config = Config(str(Path(__file__).parent.parent / "alembic.ini"))
    config.set_main_option("script_location", str(Path(__file__).parent.parent / "alembic"))
    config.set_main_option("sqlalchemy.url", database_url)
    # Without this, alembic's `fileConfig` swaps out the root handlers in the middle of
    # the first test's setup — and with them `caplog`'s, so a fixture that signs in
    # there (`login_as` reads the code from the log) found no record.
    config.attributes["configure_logger"] = False
    # Deliberately use real migrations instead of create_all: this catches when a migration
    # drifts from the models. Alembic calls asyncio.run internally, so run in a separate
    # thread — can't do that from an active loop.
    await asyncio.to_thread(command.upgrade, config, "head")

    await seed()
    yield
    await engine.dispose()


@pytest.fixture(scope="session")
async def season(seeded):
    """The practice season of the 1. Liga's clubs (`app.practice`): a published series,
    a squad of ten per club, a final, a live and a planned act with crews and results.
    Built once for the run — the seed has nothing invented."""
    from app.db import SessionLocal
    from app.practice import season as practice_season

    async with SessionLocal() as session:
        return await practice_season(session, level=1)


@pytest.fixture(scope="session")
async def season_2(seeded):
    """The same for the 2. Liga's clubs — the test club ASVW's; its planned act is
    ASVW's to host."""
    from app.db import SessionLocal
    from app.practice import season as practice_season

    async with SessionLocal() as session:
        return await practice_season(session, level=2)


@pytest.fixture(scope="session")
async def pre_season(seeded):
    """A published season with acts and entered clubs, and no race started
    (`app.practice.pre_season`) — what a league page shows before the first start."""
    from app.db import SessionLocal
    from app.practice import pre_season as practice_pre_season

    async with SessionLocal() as session:
        return await practice_pre_season(session)


@pytest.fixture
async def client(seeded):
    from httpx import ASGITransport, AsyncClient

    from app.main import app

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as client:
        yield client
    # Live positions are published by a task after the ingest request answered (Story
    # L-1); let it finish inside this test's loop rather than be destroyed with it.
    from app.tracking.service import position_publisher

    await position_publisher.drain()


class Identifiers:
    """Slug -> primary key for seed data.

    Routes address via primary key; in stories a readable slug is much more
    legible than a number. This bridge keeps them separate.
    """

    def __init__(self, clubs: dict[str, int], events: dict[str, int], series: dict[str, int]):
        self._clubs = clubs
        self._events = events
        self._series = series

    def club(self, slug: str) -> int:
        return self._clubs[slug]

    def event(self, slug: str) -> int:
        return self._events[slug]

    def series(self, slug: str) -> int:
        return self._series[slug]


@pytest.fixture
async def ids(seeded) -> Identifiers:
    from sqlalchemy import select

    from app.db import SessionLocal
    from app.models import Club, Event, Series

    async with SessionLocal() as session:
        return Identifiers(
            clubs={c.slug: c.id for c in (await session.execute(select(Club))).scalars()},
            events={e.slug: e.id for e in (await session.execute(select(Event))).scalars()},
            series={s.slug: s.id for s in (await session.execute(select(Series))).scalars()},
        )


# ---- Allure: every test labelled with the stories it names ---------------------------
#
# `pytest --alluredir=../allure-results` (or `scripts/allure-report.sh`) writes Allure
# results; without the flag these hooks cost nothing. No test carries an Allure decorator:
# the story IDs are already in the docstrings (and `scripts/check-docs.py` keeps them
# real), so this reads them there — the test's own docstring, else its class's, else its
# module's — and labels it with each story, its role and its phase, the same names
# `docs/stories.json` has (`allurerc.mjs` says why the report groups by story alone).

import json  # noqa: E402
import re  # noqa: E402

import allure  # noqa: E402

from tests import journeys  # noqa: E402

_STORIES = json.loads((Path(__file__).parents[2] / "docs" / "stories.json").read_text("utf-8"))
_STORY_MENTION = re.compile(
    r"\b(?:Stor(?:y|ies)|Journeys?)\s+((?:[A-Z]+-\d+)(?:(?:[,/\s]+|\s+and\s+)[A-Z]+-\d+)*)"
)
_REPOSITORY = "https://github.com/gundramleifert/segel-bundesliga/blob/main"
#: The group for tests that name no story — unit tests mostly; one place to see them all.
NO_STORY = "(no story)"


#: "Journey step J-5.6" — a test covering one step of a journey without walking it; it is
#: labelled with the journey and with the step's story (`docs/journeys/`).
_STEP_MENTION = re.compile(
    r"\bJourney steps?\s+((?:J-\d+\.\d+)(?:(?:[,\s]+|\s+and\s+)J-\d+\.\d+)*)"
)


def _stories_of(item: pytest.Item) -> list[str]:
    for owner in (getattr(item, "function", None), getattr(item, "cls", None), item.module):
        doc = (owner.__doc__ or "") if owner else ""
        ids = [
            sid for group in _STORY_MENTION.findall(doc) for sid in re.findall(r"[A-Z]+-\d+", group)
        ]
        for group in _STEP_MENTION.findall(doc):
            for step_id in re.findall(r"J-\d+\.\d+", group):
                entry = _STORIES.get(step_id, {})
                ids += [sid for sid in (entry.get("journey"), entry.get("story")) if sid]
        if ids:
            return list(dict.fromkeys(sid for sid in ids if sid in _STORIES))
    return []


@pytest.fixture(autouse=True)
def _allure_story_labels(request):
    stories = _stories_of(request.node)
    if not stories:
        allure.dynamic.story(NO_STORY)
    for sid in stories:
        story = _STORIES[sid]
        allure.dynamic.epic(story["role"])
        allure.dynamic.feature(story["phase"])
        allure.dynamic.story(f"{sid} · {story['title']}")
        allure.dynamic.tag(sid)
        allure.dynamic.link(f"{_REPOSITORY}/{story['file']}#{story['anchor']}", name=sid)
    yield


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_call(item):
    """A journey's last `step()` is still open when the test ends — close it, with the
    failure if the test failed inside it, so the report marks the step that broke."""
    outcome = yield
    journeys.close(outcome.excinfo)


@pytest.fixture(autouse=True)
def _cheap_argon2(monkeypatch):
    """Argon2 at its weakest for the suite: every sign-in hashes a one-time code, and at
    production strength that was ~0.14 s per login — over a third of the whole run.
    A test about the real parameters puts the real hasher back itself
    (test_password_login.py)."""
    from argon2 import PasswordHasher

    from app.services import passwords

    # One hasher for passwords and one-time codes alike (login.py borrows passwords').
    cheap = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
    monkeypatch.setattr(passwords, "_hasher", cheap)
