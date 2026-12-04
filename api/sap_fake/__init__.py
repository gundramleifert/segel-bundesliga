"""A fake SAP Sailing: the few endpoints the site talks to, in memory (decided 2026-12-02).

The real one is SAP's hosted server, and for building the integration the local SAP of
`deploy/sap-local/`, which needs 8 GB and 3.5 GB of images. This stands in for it where
neither is at hand: on staging, where anyone can try scoring an act on SAP, and in the
e2e stacks, where journey J-10 walks it in the browser. It answers what
`app/imports/sap_send.py` (the send) and `app/imports/sap.py::SapClient` (the results)
ask, in the shapes the local SAP answered, and nothing more. The integration's own tests
still run against the local SAP; `tests/stories/test_sap_fake.py` runs the same send and
fetch against both, so the fake is believed only as far as the real one agrees.

What SAP's race committee app does at the regatta — confirming a race's finish — is
``POST /fake/races`` here, and the page at ``/fake/`` does it with a click. Everything is
lost when the process stops: on staging that is every deploy, which also copies the
database afresh from production.

    uv run uvicorn sap_fake:app --port 8890      # API at http://127.0.0.1:8890/sailingserver/api
"""

from __future__ import annotations

import random
import uuid
from dataclasses import dataclass, field
from html import escape
from typing import Any
from urllib.parse import quote

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel

API = "/sailingserver/api"
PENALTIES = {"DNS", "DNC", "DNF", "RET", "RAF", "OCS", "DSQ", "DNE", "DGM", "UFD", "BFD"}


@dataclass
class Regatta:
    name: str
    event_id: str
    public: bool
    start: str | None = None
    end: str | None = None
    fleets: list[dict[str, Any]] = field(default_factory=list)  # {"name", "color"}
    columns: list[str] = field(default_factory=list)
    competitors: dict[str, dict[str, Any]] = field(default_factory=dict)  # id → competitor
    # (column, fleet) → competitor id → boat id, as the send registered the race's teams
    draws: dict[tuple[str, str], dict[str, str]] = field(default_factory=dict)
    # (column, fleet) → competitor id → (place, reason), as the race committee confirmed
    finishes: dict[tuple[str, str], dict[str, tuple[int | None, str]]] = field(default_factory=dict)


@dataclass
class Group:
    id: str
    name: str
    leaderboards: list[str] = field(default_factory=list)


@dataclass
class Store:
    regattas: dict[str, Regatta] = field(default_factory=dict)
    groups: dict[str, Group] = field(default_factory=dict)  # id → group
    event_groups: dict[str, list[str]] = field(default_factory=dict)  # event id → group ids

    def group(self, key: str) -> Group | None:
        return self.groups.get(key) or next(
            (g for g in self.groups.values() if g.name == key), None
        )


store = Store()
app = FastAPI(title="SAP Sailing (fake)", docs_url=None, redoc_url=None, openapi_url=None)


def _missing(what: str) -> JSONResponse:
    return JSONResponse({"message": f"{what} not found"}, status_code=404)


def _hex(color: dict[str, int] | str) -> str:
    return color if isinstance(color, str) else "#{r:02X}{g:02X}{b:02X}".format(**color)


def _rgb(color: str) -> dict[str, int]:
    h = color.lstrip("#")
    return {"r": int(h[0:2], 16), "g": int(h[2:4], 16), "b": int(h[4:6], 16)}


def _regatta_json(r: Regatta) -> dict[str, Any]:
    return {
        "name": r.name,
        "startDate": r.start,
        "endDate": r.end,
        "boatclass": "J/70",
        "series": [
            {
                "name": "Flights",
                "races": list(r.columns),
                "fleets": [{"name": f["name"], "color": _rgb(f["color"])} for f in r.fleets],
            }
        ]
        if r.fleets or r.columns
        else [],
    }


def _points(r: Regatta, race: tuple[str, str], place: int | None, reason: str) -> float:
    """Low point: the place; a penalty, the race's teams and one more."""
    if reason in PENALTIES or place is None:
        return float(len(r.draws.get(race) or r.finishes[race]) + 1)
    return float(place)


def leaderboard(r: Regatta) -> dict[str, Any]:
    """The leaderboard as SAP's ``v2/leaderboards/{name}`` shows it — the fields the site
    reads (`app/imports/sap.py::cells`, `result_of`, `sap_results._compare`)."""
    rows = []
    for cid, c in r.competitors.items():
        columns: dict[str, Any] = {}
        for (column, fleet), finish in r.finishes.items():
            if cid not in finish:
                continue
            place, reason = finish[cid]
            points = _points(r, (column, fleet), place, reason)
            boat = r.draws.get((column, fleet), {}).get(cid)
            columns[column] = {
                "boat": {"id": boat} if boat else None,
                "fleet": fleet,
                "totalPoints": points,
                "uncorrectedTotalPoints": points,
                "netPoints": points,
                "maxPointsReason": reason,
                "isDiscarded": False,
                "rank": place,
                "finished": reason == "NONE",
            }
        net = sum(cell["netPoints"] for cell in columns.values())
        rows.append({**c, "carriedPoints": None, "netPoints": net, "columns": columns})
    rows.sort(key=lambda row: row["netPoints"])
    for rank, row in enumerate(rows, start=1):
        row["rank"] = row["overallRank"] = rank
    return {
        "name": r.name,
        "displayName": r.name,
        "boatClass": "J/70",
        "columnNames": list(r.columns),
        "trackedRacesInfo": [
            {"raceColumnName": column, "fleets": [{"name": f["name"]} for f in r.fleets]}
            for column in r.columns
        ],
        "competitors": rows,
    }


# ---------------------------------------------------------------- what the site reads


@app.get("/gwt/status")
async def status() -> dict[str, str]:
    return {"buildVersion": "fake"}


@app.get(f"{API}/v1/regattas")
async def regattas() -> list[dict[str, Any]]:
    return [_regatta_json(r) for r in store.regattas.values()]


@app.get(f"{API}/v1/regattas/{{name}}")
async def regatta(name: str):
    r = store.regattas.get(name)
    return _regatta_json(r) if r else _missing(name)


@app.delete(f"{API}/v1/regattas/{{name}}")
async def delete_regatta(name: str):
    if store.regattas.pop(name, None) is None:
        return _missing(name)
    for group in store.groups.values():
        if name in group.leaderboards:
            group.leaderboards.remove(name)
    return {}


@app.get(f"{API}/v1/regattas/{{name}}/competitors")
async def competitors(name: str):
    r = store.regattas.get(name)
    return list(r.competitors.values()) if r else _missing(name)


@app.get(f"{API}/v1/leaderboards")
async def leaderboards() -> list[str]:
    return list(store.regattas)


@app.get(f"{API}/v2/leaderboards/{{name}}")
async def leaderboard_v2(name: str):
    r = store.regattas.get(name)
    return leaderboard(r) if r else _missing(name)


@app.get(f"{API}/v1/events")
async def events(showNonPublic: bool = False) -> list[dict[str, Any]]:
    return [
        {
            "id": r.event_id,
            "name": r.name,
            "leaderboardGroups": [
                {"id": g, "name": store.groups[g].name}
                for g in store.event_groups.get(r.event_id, [])
                if g in store.groups
            ],
        }
        for r in store.regattas.values()
        if r.public or showNonPublic
    ]


@app.put(f"{API}/v1/events/{{event_id}}/update")
async def update_event(event_id: str, request: Request):
    """What a send changes on an event it made before: its dates, whether it is public."""
    r = next((r for r in store.regattas.values() if r.event_id == event_id), None)
    if r is None:
        return _missing(event_id)
    form = await request.form()
    if form.get("ispublic") is not None:
        r.public = form["ispublic"] == "true"
    r.start = str(form["startdate"]) if form.get("startdate") else r.start
    r.end = str(form["enddate"]) if form.get("enddate") else r.end
    return {}


@app.delete(f"{API}/v1/events/{{event_id}}")
async def delete_event(event_id: str):
    store.event_groups.pop(event_id, None)
    return {}


@app.get(f"{API}/v1/leaderboardgroups/{{key}}")
async def leaderboard_group(key: str):
    g = store.group(key)
    if g is None:
        return _missing(key)
    return {"id": g.id, "name": g.name, "leaderboards": [{"name": n} for n in g.leaderboards]}


# ------------------------------------------------------------------ what the site sends


@app.post(f"{API}/v1/leaderboardgroups")
async def create_group(name: str):
    if store.group(name) is not None:
        return JSONResponse({"message": f"{name} exists"}, status_code=409)
    g = Group(id=str(uuid.uuid4()), name=name)
    store.groups[g.id] = g
    return {"id": g.id, "name": g.name}


@app.post(f"{API}/v1/leaderboardgroups/{{key}}/leaderboards")
async def add_to_group(key: str, leaderboardName: str):
    g = store.group(key)
    if g is None:
        return _missing(key)
    if leaderboardName not in g.leaderboards:
        g.leaderboards.append(leaderboardName)
    return {}


@app.post(f"{API}/v1/events/createEvent")
async def create_event(request: Request):
    form = await request.form()
    name = str(form["eventName"])
    if name in store.regattas:
        return JSONResponse({"message": f"{name} exists"}, status_code=409)
    r = Regatta(
        name=name,
        event_id=str(uuid.uuid4()),
        public=form.get("ispublic") == "true",
        start=str(form["startdate"]) if form.get("startdate") else None,
        end=str(form["enddate"]) if form.get("enddate") else None,
    )
    store.regattas[name] = r
    groups = [str(g) for g in str(form.get("leaderboardgroupids") or "").split(",") if g]
    if form.get("createleaderboardgroup") == "true":
        own = Group(id=str(uuid.uuid4()), name=name, leaderboards=[name])
        store.groups[own.id] = own
        groups.append(own.id)
    store.event_groups[r.event_id] = groups
    return {"eventid": r.event_id, "eventname": name, "regatta": name, "leaderboard": name}


class SeriesIn(BaseModel):
    regattaName: str
    seriesName: str
    fleets: list[dict[str, Any]] = []


@app.post(f"{API}/v1/regattas/updateOrCreateSeries")
async def update_series(body: SeriesIn):
    r = store.regattas.get(body.regattaName)
    if r is None:
        return _missing(body.regattaName)
    r.fleets = [{"name": f["fleetName"], "color": _hex(f["htmlColor"])} for f in body.fleets]
    return {}


@app.post(f"{API}/v1/regattas/{{name}}/addracecolumns")
async def add_columns(name: str, numberofraces: int, prefix: str = "R", toseries: str = ""):
    r = store.regattas.get(name)
    if r is None:
        return _missing(name)
    start = len(r.columns)
    r.columns += [f"{prefix}{start + k}" for k in range(1, numberofraces + 1)]
    return [{"seriesname": toseries, "racename": c} for c in r.columns[start:]]


@app.post(f"{API}/v1/regattas/{{name}}/removeracecolumn")
async def remove_column(name: str, racecolumn: str):
    r = store.regattas.get(name)
    if r is None or racecolumn not in r.columns:
        return _missing(f"{name}/{racecolumn}")
    r.columns.remove(racecolumn)
    for races in (r.draws, r.finishes):
        for race in [race for race in races if race[0] == racecolumn]:
            del races[race]
    return {}


@app.post(f"{API}/v1/regattas/{{name}}/competitors/createandadd")
async def create_competitor(
    name: str, competitorName: str, competitorShortName: str, sailid: str = ""
):
    r = store.regattas.get(name)
    if r is None:
        return _missing(name)
    c = {
        "id": str(uuid.uuid4()),
        "name": competitorName,
        "shortName": competitorShortName,
        "displayName": competitorName,
        "sailID": sailid or None,
        "nationality": "GER",
    }
    r.competitors[c["id"]] = c
    return c


@app.post(f"{API}/v1/leaderboards/{{name}}/enableRaceLogForCompetitorRegistration")
async def enable_registration(name: str, raceColumnName: str, fleetName: str):
    return {} if name in store.regattas else _missing(name)


class DrawIn(BaseModel):
    leaderboardName: str
    raceColumnName: str
    fleetName: str
    competitors: list[dict[str, str]]


@app.post(f"{API}/v1/mark/addCompetitorToRace")
async def add_to_race(body: DrawIn):
    r = store.regattas.get(body.leaderboardName)
    if r is None:
        return _missing(body.leaderboardName)
    race = r.draws.setdefault((body.raceColumnName, body.fleetName), {})
    race.update({c["competitorId"]: c["boatId"] for c in body.competitors})
    return {}


# ------------------------------------------------- the race committee at the regatta


class FinishIn(BaseModel):
    """One race's confirmed finish: short names (the club codes the site sent) in the
    order they crossed; ``penalties`` maps a short name to SAP's code, e.g. ``DSQ``.
    Without ``order``, the race's drawn teams finish in a random order."""

    leaderboard: str
    column: str
    fleet: str
    order: list[str] | None = None
    penalties: dict[str, str] = {}


def _finish(r: Regatta, column: str, fleet: str, order: list[str] | None, penalties) -> int:
    by_short = {c["shortName"]: cid for cid, c in r.competitors.items()}
    drawn = list(r.draws.get((column, fleet), {}))
    if order is None:
        ids = random.sample(drawn, len(drawn))
    else:
        ids = [by_short[s] for s in order]
    penalised = {by_short[s]: code for s, code in penalties.items()}
    places = [cid for cid in ids if cid not in penalised]
    result = {cid: (k, "NONE") for k, cid in enumerate(places, start=1)}
    result.update({cid: (None, code) for cid, code in penalised.items()})
    r.finishes[(column, fleet)] = result
    return len(result)


@app.post("/fake/races")
async def confirm_finish(body: FinishIn):
    r = store.regattas.get(body.leaderboard)
    if r is None:
        return _missing(body.leaderboard)
    if (body.column, body.fleet) not in r.draws and body.order is None:
        return JSONResponse({"message": "no teams drawn for this race"}, status_code=409)
    try:
        count = _finish(r, body.column, body.fleet, body.order, body.penalties)
    except KeyError as unknown:
        return JSONResponse({"message": f"no competitor {unknown}"}, status_code=422)
    return {"scored": count}


@app.post("/fake/sail")
async def sail(request: Request, leaderboard: str, races: int = 0, back: bool = False):
    """Every drawn race not scored yet gets a random finish — or only the next ``races``;
    ``back`` returns to the page, for its buttons."""
    r = store.regattas.get(leaderboard)
    if r is None:
        return _missing(leaderboard)
    open_races = [race for race in _drawn_in_order(r) if race not in r.finishes]
    for column, fleet in open_races[: races or None]:
        _finish(r, column, fleet, None, {})
    if back:
        return RedirectResponse(f"{request.scope.get('root_path', '')}/fake/", status_code=303)
    return {"sailed": len(open_races[: races or None])}


def _drawn_in_order(r: Regatta) -> list[tuple[str, str]]:
    columns = {c: i for i, c in enumerate(r.columns)}
    return sorted(r.draws, key=lambda race: (columns.get(race[0], 999), race[1]))


@app.get("/fake/", response_class=HTMLResponse)
async def page(request: Request) -> str:
    """For trying it by hand on staging: each regatta, its races, a button to sail them."""
    base = escape(str(request.scope.get("root_path", "")))
    parts = [
        "<!doctype html><meta charset=utf-8><title>SAP Sailing (fake)</title>",
        "<style>body{font:15px system-ui;margin:2rem;max-width:60rem}"
        "td,th{padding:.2rem .6rem;text-align:left}button{margin:.2rem}</style>",
        "<h1>SAP Sailing — fake</h1>",
        "<p>Stands in for SAP's server on staging. An act sent from the site appears here; "
        "“sail” gives its drawn races a random finish, as SAP's race committee app would, "
        "and the site takes the results at its next poll.</p>",
    ]
    if not store.regattas:
        parts.append("<p><em>Nothing sent yet.</em></p>")
    for r in store.regattas.values():
        q = quote(r.name, safe="")
        done = sum(1 for race in r.draws if race in r.finishes)
        parts.append(
            f"<h2>{escape(r.name)}</h2><p>{len(r.competitors)} teams, "
            f"{done} of {len(r.draws)} drawn races sailed. "
            f'<form method=post action="{base}/fake/sail?leaderboard={q}&races=1&back=1" '
            f"style=display:inline><button data-testid=sap-fake-sail-one>sail the next race"
            f'</button></form><form method=post action="{base}/fake/sail?leaderboard={q}&back=1" '
            f"style=display:inline><button data-testid=sap-fake-sail-all>sail every race"
            f"</button></form></p><table><tr><th>#</th><th>Team</th><th>Points</th></tr>"
        )
        for row in leaderboard(r)["competitors"]:
            parts.append(
                f"<tr><td>{row['rank']}</td><td>{escape(row['name'])}</td>"
                f"<td>{row['netPoints']:g}</td></tr>"
            )
        parts.append("</table>")
    return "".join(parts)


@app.post("/fake/reset")
async def reset() -> dict[str, str]:
    store.regattas.clear()
    store.groups.clear()
    store.event_groups.clear()
    return {}
