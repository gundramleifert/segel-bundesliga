import type { APIRequestContext, Browser, Page } from "@playwright/test";

import { describeJourney, expect, step, test } from "./fixtures";
import { officeSession, useToken } from "./staging-helpers";
import { browserWith, newClub, newPerson } from "./staging-people";

/** Journey J-10 (`docs/journeys/sap-scored.md`): an act scored on SAP Sailing, in a real
 * browser — against the fake of SAP (`api/sap_fake/`) that the e2e stacks and staging run
 * (docs/decisions.md § A fake SAP Sailing). `api/tests/stories/test_journey_sap_scored.py`
 * walks the same hand-over against the local real SAP; this walks it through the screens.
 *
 * Who: the league office is the organizer (it holds every relation, as in J-1); a race
 * officer of the event is a person of their own, signed in by mail; a second browser,
 * signed in as nobody, is the visitor. SAP's race committee and jury work in SAP's own
 * app at the regatta — here the fake's `/fake/sail` and `/fake/races`, its stand-in for
 * that app, reached at `SAP_FAKE_URL` (locally the stack's fake on :8890; on staging the
 * server's loopback through the SSH tunnel `scripts/staging-journeys.sh` opens).
 *
 * The starting point is made through the API, as J-1 leaves it: twelve clubs, a published
 * series of them in a year of its own, its first act published with its pairing list
 * drawn — everything under one fresh stamp, so the act's leaderboard at SAP is this walk's
 * alone.
 *
 * What is not clicked, and why:
 * - J-10.5, J-10.13: SAP's race committee and jury — not this site's screens.
 * - J-10.6: the screen offers no result entry on an event scored on SAP (the race-control
 *   section says where results are entered), so "enters a result here" is the request the
 *   entry screen would send, and the refusal is read off the answer.
 * - J-10.7: the site's own poll, every `SBL_SAP_POLL_SECONDS`; nobody clicks.
 * Branches "SAP unreachable" (J-10.8) and "points differ" (J-10.9) are not walked: the fake
 * is never down and agrees with our points; both are in `api/tests/stories/test_sap_fake.py`
 * and `test_sap_send.py`.
 *
 * Needs nothing of `/api/dev`, so it is walked on staging too (`@staging`). */

const SAP_FAKE = process.env.SAP_FAKE_URL ?? "http://127.0.0.1:8890";
const TEAMS = 12;
const FLIGHTS = 8;
const RACES = 16;

type Standing = { team: { id: number; club: { short_name: string } }; total: number };
type Detail = { races_scored: number; event: { status: string }; standings: Standing[] };
type Board = {
  competitors: { shortName: string; columns: Record<string, { fleet: string; rank: number | null }> }[];
};

async function fakeAnswers(request: APIRequestContext): Promise<boolean> {
  try {
    return (await request.get(`${SAP_FAKE}/gwt/status`, { timeout: 3000 })).ok();
  } catch {
    return false;
  }
}

async function guest(browser: Browser, baseURL: string): Promise<Page> {
  return (await browser.newContext({ baseURL })).newPage();
}

describeJourney("J-10: a matchday scored live on SAP Sailing", () => {
  test("choose SAP, send, results from SAP, live pages, close, a protest later, the table", async ({ browser, baseURL, request }) => {
    test.setTimeout(240_000);
    test.skip(
      !(await fakeAnswers(request)),
      `no SAP fake at ${SAP_FAKE} — locally scripts/dev-stack.sh starts one; on staging set SAP_FAKE_URL (scripts/staging-journeys.sh does)`,
    );
    const stamp = (Date.now().toString(36).slice(-4) + Math.floor(Math.random() * 1296).toString(36)).toUpperCase();
    const YEAR = 2100 + (Date.now() % 100);
    const SERIES = `SAP Trophy ${stamp}`;
    const league = await officeSession(request);
    const admin = league.headers;

    // The starting point (J-1's end): clubs, a published series, its act drawn and published.
    const clubs: number[] = [];
    for (let n = 1; n <= TEAMS; n++) clubs.push((await newClub(request, admin, `SAP Sailing Club ${n} ${stamp}`, `S${n}${stamp}`)).id);
    const series = await request.post("/api/admin/series", {
      headers: admin,
      data: { name: SERIES, year: YEAR, clubs, published: true },
    });
    expect(series.status(), await series.text()).toBe(201);
    const seriesId = ((await series.json()) as { id: number }).id;
    const created = await request.post("/api/admin/events", {
      headers: admin,
      data: {
        title: `${SERIES} Act 1`,
        series: seriesId,
        matchday: 1,
        team_count: TEAMS,
        boat_count: 6,
        flight_count: FLIGHTS,
        starts_on: `${YEAR}-06-12`,
        ends_on: `${YEAR}-06-13`,
        published: true,
      },
    });
    expect(created.status(), await created.text()).toBe(201);
    const eventId = ((await created.json()) as { id: number }).id;
    const drawn = await request.post(`/api/admin/events/${eventId}/pairing/from-catalog`, { headers: admin, data: { seed: 3 } });
    expect(drawn.ok(), await drawn.text()).toBeTruthy();
    const access = (await (await request.get(`/api/events/${eventId}/access`, { headers: admin })).json()) as { sap: boolean };
    test.skip(!access.sap, "this site has no SAP Sailing account configured (SBL_SAP_USER)");

    const officer = await newPerson(request, admin, "j10-race-officer", `Rita Race ${stamp}`, {
      relation: "race_officer",
      object: `event:${eventId}`,
    });
    const office = await guest(browser, baseURL!);
    await useToken(office, league.token);
    const raceOfficer = await browserWith(browser, baseURL!, officer.token);
    const visitor = await guest(browser, baseURL!);
    const detail = async (): Promise<Detail> => (await (await request.get(`/api/events/${eventId}`)).json()) as Detail;

    await step("J-10.1", "the organizer says the event is scored on SAP Sailing", async () => {
      await office.goto(`/me/event/${eventId}/scoring`);
      const source = office.getByTestId("me-event-scoring-source");
      await expect(source).toBeEnabled();
      await source.selectOption("sap");
      await expect(office.getByTestId("me-event-scoring-leaderboard")).toBeVisible();
      await expect(office.getByTestId("me-event-scoring-send")).toBeVisible();
    });

    const leaderboard = await step("J-10.16", "the organizer sends the event and its pairing list to SAP Sailing", async () => {
      await office.getByTestId("me-event-scoring-send").click();
      await expect(office.getByTestId("me-event-scoring-send-success")).toContainText(`${TEAMS}`);
      await expect(office.getByTestId("me-event-scoring-leaderboard")).toContainText(SERIES);
      const event = (await (await request.get(`/api/admin/events/${eventId}`, { headers: admin })).json()) as {
        sap_leaderboard: string;
        results_source: string;
      };
      expect(event.results_source).toBe("sap");
      // SAP holds the act: its leaderboard with our twelve teams, shown publicly (published here).
      const board = await request.get(`${SAP_FAKE}/sailingserver/api/v2/leaderboards/${encodeURIComponent(event.sap_leaderboard)}`);
      expect(board.ok(), await board.text()).toBeTruthy();
      expect(((await board.json()) as Board).competitors).toHaveLength(TEAMS);
      const listed = (await (await request.get(`${SAP_FAKE}/sailingserver/api/v1/events`)).json()) as { name: string }[];
      expect(listed.map((e) => e.name)).toContain(event.sap_leaderboard);
      return event.sap_leaderboard;
    });

    await step("J-10.4", "the organizer starts the event", async () => {
      await office.goto(`/me/event/${eventId}/race-control`);
      await expect(office.getByTestId("me-event-race-control-on-sap")).toBeVisible();
      await office.getByTestId(`admin-manage-event-start-${eventId}`).click();
      await expect.poll(async () => (await detail()).event.status).toBe("live");
      // The visitor has the act's results open from here on.
      await visitor.goto(`/events/${eventId}/results`);
      await expect(visitor.getByTestId("matchday-races-count")).toBeVisible();
    });

    await step("J-10.5", "the race committee enters the races' results in SAP Sailing", async () => {
      const sailed = await request.post(`${SAP_FAKE}/fake/sail`, { params: { leaderboard } });
      expect(sailed.ok(), await sailed.text()).toBeTruthy();
      expect(((await sailed.json()) as { sailed: number }).sailed).toBe(RACES);
    });

    await step("J-10.6", "the race officer tries to enter a result here — refused, results are entered at SAP", async () => {
      await raceOfficer.goto(`/me/event/${eventId}/race-control`);
      await expect(raceOfficer.getByTestId("me-event-race-control-on-sap")).toBeVisible();
      await expect(raceOfficer.getByTestId("me-event-race-control-screen")).toHaveCount(0);
      const races = (await (await request.get(`/api/admin/events/${eventId}/races`, { headers: admin })).json()) as {
        races: { id: number; entries: { boat_number: number }[] }[];
      };
      const first = races.races[0]!;
      const refused = await request.put(`/api/admin/events/${eventId}/races/${first.id}/result`, {
        headers: { Authorization: `Bearer ${officer.token}` },
        data: { results: [{ boat_number: first.entries[0]!.boat_number, code: "FINISHED", finish_position: 1 }] },
      });
      expect(refused.status()).toBe(409);
      expect(((await refused.json()) as { type: string }).type).toMatch(/\/errors\/event-scored-on-sap$/);
    });

    await step("J-10.7", "the site asks SAP, takes the results and derives the points", async () => {
      // The server's own poll, every SBL_SAP_POLL_SECONDS (20 s on staging, 5 s locally).
      await expect.poll(async () => (await detail()).races_scored, { timeout: 90_000, intervals: [2000] }).toBe(RACES);
      const { standings } = await detail();
      expect(standings).toHaveLength(TEAMS);
      // Every race hands out 1..6, derived here.
      expect(standings.reduce((sum, row) => sum + row.total, 0)).toBe(RACES * (1 + 2 + 3 + 4 + 5 + 6));
    });

    await step("J-10.10", "the visitor's open page shows the results without reloading", async () => {
      await expect(visitor.getByTestId("matchday-races-count")).toContainText(`${RACES}`, { timeout: 30_000 });
      await expect(visitor.getByTestId("matchday-sap-attribution")).toBeVisible();
    });

    await step("J-10.11", "the visitor finds SAP's view of the race on the act's page", async () => {
      await visitor.goto(`/events/${eventId}/live`);
      await expect(visitor.getByTestId("matchday-live-sap-link")).toHaveAttribute(
        "href",
        /\/gwt\/Home\.html#\/regatta\/leaderboard\/:eventId=[0-9a-f-]+&regattaId=/,
      );
    });

    await step("J-10.12", "the race officer closes the day", async () => {
      await raceOfficer.getByTestId(`admin-manage-event-finish-${eventId}`).click();
      await expect.poll(async () => (await detail()).event.status).toBe("final");
    });

    const winner = await step("J-10.13", "the jury's decision is entered in SAP Sailing: the first race's winner disqualified", async () => {
      const board = (await (
        await request.get(`${SAP_FAKE}/sailingserver/api/v2/leaderboards/${encodeURIComponent(leaderboard)}`)
      ).json()) as Board;
      const order = board.competitors
        .filter((c) => c.columns.F1?.fleet === "Race 1")
        .sort((a, b) => a.columns.F1!.rank! - b.columns.F1!.rank!)
        .map((c) => c.shortName);
      const decided = await request.post(`${SAP_FAKE}/fake/races`, {
        data: { leaderboard, column: "F1", fleet: "Race 1", order, penalties: { [order[0]!]: "DSQ" } },
      });
      expect(decided.ok(), await decided.text()).toBeTruthy();
      return order[0]!;
    });

    await step("J-10.14", "the race officer asks the site to take the final event's results once more", async () => {
      // SAP knows the team by its club's code, the short name the send gave it.
      const row = (rows: Standing[]) => rows.find((r) => r.team.club.short_name === winner)!;
      const before = row((await detail()).standings);
      expect(before, `no standing for ${winner}`).toBeTruthy();
      await raceOfficer.goto(`/me/event/${eventId}/results`);
      await raceOfficer.getByTestId("me-event-scoring-fetch").click();
      await expect(raceOfficer.getByTestId("me-event-scoring-fetch-success")).toBeVisible();
      await expect(raceOfficer.getByTestId("me-event-scoring-synced")).toBeVisible();
      // DSQ scores the race's six starters + 1 = 7, where the win scored 1.
      expect(row((await detail()).standings).total).toBe(before.total + 6);
    });

    await step("J-10.15", "the visitor reads the year's table with the act in it", async () => {
      await visitor.goto(`/series/${seriesId}`);
      await expect(visitor.getByTestId("standings-table")).toBeVisible();
      await expect(visitor.getByTestId(`standings-event-link-${eventId}`)).toBeVisible();
      await expect(visitor.locator('[data-testid^="standings-row-"]')).toHaveCount(TEAMS);
      await expect(visitor.getByTestId("standings-sap-attribution")).toBeVisible();
    });

    for (const page of [office, raceOfficer, visitor]) await page.context().close();
  });
}, { staging: true });
