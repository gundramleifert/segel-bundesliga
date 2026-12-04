"""Stories VA-15 and WL-5 against the fake SAP Sailing (`api/sap_fake/`), which stands in
for SAP on staging and in the e2e stacks (decided 2026-12-02).

The fake is believed only as far as the real one agrees: the same send, the same race
committee's finish and the same fetch run against the fake **and** the local SAP
(`deploy/sap-local/`, skipped when it does not answer), and both must leave the same
results on our draw. The integration's own tests stay against the local SAP
(`test_sap_send.py`); this one keeps the fake honest and the round trip tested where no
SAP runs at all.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass

import httpx
import pytest
from sqlalchemy import select

import sap_fake
from app.config import settings
from app.imports.sap_send import SapWriter, send_event
from app.models import Boat, Event, Race, RaceEntry, Team
from app.services.sap_scoring import fetch_results
from tests import sap_double
from tests.sap_double import LocalSap
from tests.stories.test_sap_send import BOATS, city, db, name  # noqa: F401 — fixtures

FAKE_API = "http://sap-fake/sailingserver/api"


@dataclass
class Sap:
    """One SAP, as the site and as the race committee at the regatta see it."""

    api: str
    http: httpx.AsyncClient
    #: (column, fleet, short names in finishing order)
    finish: Callable[[str, str, list[str]], Awaitable[None]]


@pytest.fixture(params=["fake", "local"])
async def sap(request, name) -> AsyncIterator[Sap]:  # noqa: F811
    if request.param == "fake":
        sap_fake.store.__init__()
        transport = httpx.ASGITransport(app=sap_fake.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://sap-fake") as http:

            async def finish(column: str, fleet: str, order: list[str]) -> None:
                answer = await http.post(
                    "/fake/races",
                    json={"leaderboard": name, "column": column, "fleet": fleet, "order": order},
                )
                assert answer.status_code == 200, answer.text

            yield Sap(FAKE_API, http, finish)
        return
    if not sap_double.available():
        pytest.skip("no local SAP Sailing (deploy/sap-local/README.md)")
    local = LocalSap(name)
    async with httpx.AsyncClient(auth=sap_double.AUTH, timeout=60) as http:

        async def finish(column: str, fleet: str, order: list[str]) -> None:
            ids = local.competitors()
            local.enter(column, fleet, [(ids[s], k, "NONE") for k, s in enumerate(order, 1)])

        yield Sap(sap_double.API, http, finish)
    local.delete()
    local.close()


class TestTheFakeAgreesWithSap:
    async def test_send_finish_and_fetch_leave_the_same_results(self, db, sap, monkeypatch):  # noqa: F811
        """VA-15, WL-5: the act and its draw go to SAP; the race committee confirms two
        races there; the fetch puts the places onto the teams and boats of our draw and
        creates nothing — the same on the fake as on the local SAP."""
        monkeypatch.setattr(settings, "sap_base_url", sap.api)
        async with db() as session:
            event_id = (await session.execute(select(Event.id))).scalar_one()
            sent = await send_event(session, SapWriter(sap.http, sap.api), event_id, BOATS)
        assert sent.errors == [] and sent.teams_created == 4 and sent.races == 4

        await sap.finish("F1", "Race 1", ["ASVW", "NRV"])
        await sap.finish("F1", "Race 2", ["KYC 2", "KYC 1"])
        async with db() as session:
            event = await session.get(Event, event_id)
        report = await fetch_results(db, sap.http, event)

        assert report.errors == [] and report.conflicts == [] and report.unassigned == []
        async with db() as session:
            assert len((await session.execute(select(Team))).scalars().all()) == 4
            rows = (
                await session.execute(
                    select(Team.name, Race.sequence, RaceEntry.finish_position, Boat.color)
                    .join(RaceEntry, RaceEntry.team_id == Team.id)
                    .join(Race, Race.id == RaceEntry.race_id)
                    .join(Boat, Boat.id == RaceEntry.boat_id)
                    .where(RaceEntry.finish_position.is_not(None))
                    .order_by(Race.sequence, RaceEntry.finish_position)
                )
            ).all()
        assert [tuple(r) for r in rows] == [
            ("ASVW 1", 1, 1, "BLACK"),
            ("NRV 1", 1, 2, "GREEN"),
            ("KYC 2", 2, 1, "GREEN"),
            ("KYC 1", 2, 2, "BLACK"),
        ]

    async def test_sending_again_keeps_the_teams(self, db, sap, monkeypatch):  # noqa: F811
        """VA-15: a second send finds the act and its teams at SAP and makes none twice."""
        async with db() as session:
            event_id = (await session.execute(select(Event.id))).scalar_one()
            await send_event(session, SapWriter(sap.http, sap.api), event_id, BOATS)
        async with db() as session:
            again = await send_event(session, SapWriter(sap.http, sap.api), event_id, BOATS)
        assert again.errors == [] and again.teams_created == 0 and again.teams_kept == 4

    async def test_a_send_after_publishing_shows_the_event_at_sap(self, db, sap, name):  # noqa: F811
        """VA-15: SAP shows the act publicly only once it is published here — sent as a
        draft it is hidden there, and the send after publishing brings SAP along."""

        async def public_at_sap() -> bool:
            listed = await sap.http.get(f"{sap.api}/v1/events")
            return name in [e["name"] for e in listed.raise_for_status().json()]

        async with db() as session:
            event_id = (await session.execute(select(Event.id))).scalar_one()
            await send_event(session, SapWriter(sap.http, sap.api), event_id, BOATS)
        assert not await public_at_sap()

        async with db() as session:
            event = await session.get(Event, event_id)
            event.published = True
            await session.commit()
            again = await send_event(session, SapWriter(sap.http, sap.api), event_id, BOATS)
        assert again.errors == []
        assert await public_at_sap()

    async def test_a_difference_in_points_stays_on_the_event_until_it_is_gone(
        self,
        db,  # noqa: F811
        sap,
        monkeypatch,
    ):
        """WL-5, J-10.9: SAP's net points not ours are kept on the event for its race
        officers, organizers and the league office to see — never taken; once the two agree
        again, the event says nothing. Here the difference is a result only this site has."""
        monkeypatch.setattr(settings, "sap_base_url", sap.api)
        async with db() as session:
            event_id = (await session.execute(select(Event.id))).scalar_one()
            await send_event(session, SapWriter(sap.http, sap.api), event_id, BOATS)
        await sap.finish("F1", "Race 1", ["ASVW", "NRV"])
        async with db() as session:
            # F2's first race, ASVW first: a result SAP does not have.
            entries = (
                await session.execute(
                    select(RaceEntry).join(Race).where(Race.sequence == 3).order_by(RaceEntry.id)
                )
            ).scalars()
            for place, entry in enumerate(entries, start=1):
                entry.finish_position, entry.code = place, "NONE"
            await session.commit()

        async with db() as session:
            event = await session.get(Event, event_id)
        await fetch_results(db, sap.http, event)
        async with db() as session:
            event = await session.get(Event, event_id)
            differences = {d["team"]: (d["ours"], d["theirs"]) for d in event.sap_differences}
        assert differences["ASVW 1"] == (2.0, 1.0)
        assert "NRV 1" not in differences

        async with db() as session:
            for entry in (
                await session.execute(select(RaceEntry).join(Race).where(Race.sequence == 3))
            ).scalars():
                entry.finish_position, entry.code = None, None
            await session.commit()
            event = await session.get(Event, event_id)
        await fetch_results(db, sap.http, event)
        async with db() as session:
            assert not (await session.get(Event, event_id)).sap_differences


class TestTheFakesOwnPage:
    async def test_sail_gives_every_drawn_race_a_finish(self, db, name):  # noqa: F811
        """The fake's race committee, as staging's testers use it: “sail every race”
        scores each drawn race once, its teams in some order."""
        sap_fake.store.__init__()
        transport = httpx.ASGITransport(app=sap_fake.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://sap-fake") as http:
            async with db() as session:
                event_id = (await session.execute(select(Event.id))).scalar_one()
                await send_event(session, SapWriter(http, FAKE_API), event_id, BOATS)
            sailed = await http.post("/fake/sail", params={"leaderboard": name})
            assert sailed.json() == {"sailed": 4}
            board = (await http.get(f"/sailingserver/api/v2/leaderboards/{name}")).json()
            assert sum(len(c["columns"]) for c in board["competitors"]) == 8
            assert (await http.get("/fake/")).text.count("<tr>") == 1 + 4
