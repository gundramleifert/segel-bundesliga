import { readFileSync } from "node:fs";

import type { Browser, Page } from "@playwright/test";

import { describeJourney, expect, step, test } from "./fixtures";
import { officeSession, useToken } from "./staging-helpers";

/** Journey J-1 (`docs/journeys/lifecycle.md`): from an empty series to a scored matchday,
 * in a real browser — the walk `api/tests/stories/test_complete_lifecycle.py` makes through
 * the HTTP API, now through the screens. `lifecycle.spec.ts` proves each story's buttons
 * on its own (VA-6, VA-8, VA-10); this proves they fit together in the order they happen.
 *
 * As in the journey, one league-office account acts as organizer, race officer and jury
 * (the site's admin holds every relation); a second browser, signed in as nobody, is the
 * visitor. Everything is made fresh under one stamp: the clubs, the series (in a year of
 * its own, far from the seeded and practice seasons, in no league) and its event.
 *
 * What is not clicked, and why:
 * - J-1.1: the first club is created through the office's form; the other eleven through
 *   the same endpoint, because clicking one form twelve times proves nothing the first
 *   time did not.
 * - J-1.15: the screen never lets the draw be fired — the button is disabled while the
 *   reasons stand — so "draws anyway" is the request the button would send, and the
 *   refusal is read off the answer.
 * - J-1.12: the frozen configuration is shown on screen; that the server refuses a change
 *   to it too is one request, since the screen offers no way to send one.
 * - J-1.13: there is no separate jury screen for a decision — the jury's DSQ is entered on
 *   the race committee's result entry, which is where it is clicked here. (The *Jury*
 *   feature, JU-1…JU-5, is the pool of judges, not the decisions.)
 *
 * The race ids and boat numbers for the 16 races are read from the admin races endpoint;
 * every result itself is tapped on the entry screen.
 *
 * Needs nothing of `/api/dev`: everyone signs in with the code the site mails (`e2e/mailbox.ts`;
 * the league office once per walk, `officeSession`), and everything it touches it makes
 * itself, under fresh names — so it is walked on staging as well (`scripts/staging-journeys.sh`,
 * tag `@staging`). */

const BOATS = ["Black Seven", "Green Henry", "Blue Peter", "Red Baron", "Gray Mouse", "Yellow Submarine"];
const TEAMS = 12;
const FLIGHTS = 8;
const RACES = 16;

type AdminRaces = {
  races: { id: number; sequence: number; entries: { boat_number: number; team: { id: number } }[] }[];
};

async function guest(browser: Browser, baseURL: string): Promise<Page> {
  return (await browser.newContext({ baseURL })).newPage();
}

/** The office's manage panel of one event, opened — searched for, the list is paged. */
async function openPanel(page: Page, title: string, eventId: number): Promise<void> {
  await page.goto("/office/events");
  await expect(page.getByTestId("admin-manage-events-list")).toBeVisible();
  await page.getByTestId("admin-manage-events-search-input").fill(title);
  await expect(page.getByTestId(`admin-manage-event-row-${eventId}`)).toBeVisible();
  await page.getByTestId(`admin-manage-event-toggle-${eventId}`).click();
  await expect(page.getByTestId(`admin-manage-event-status-${eventId}`)).toBeVisible();
}

describeJourney("J-1: from an empty series to a scored matchday", () => {
  test("clubs, series, event, draw, start, 16 races, standings, freeze, protest, final", async ({ browser, baseURL, request }) => {
    test.setTimeout(300_000);
    const stamp = (Date.now().toString(36).slice(-4) + Math.floor(Math.random() * 1296).toString(36)).toUpperCase();
    // The series form takes years up to 2200.
    const YEAR = 2100 + (Date.now() % 100);
    const SERIES = `Lifecycle Trophy ${stamp}`;
    const EVENT = `${SERIES} Act 1`;
    const league = await officeSession(request);
    const admin = league.headers;

    const office = await guest(browser, baseURL!);
    await useToken(office, league.token);
    const visitor = await guest(browser, baseURL!);

    const clubIds = await step("J-1.1", "the league office creates 12 clubs; none is public yet", async () => {
      const ids: number[] = [];
      await office.goto("/office/clubs");
      await expect(office.getByTestId("admin-clubs-list")).toBeVisible();
      await office.getByTestId("admin-clubs-new-button").click();
      await office.getByTestId("admin-clubs-name-input").fill(`Lifecycle Sailing Club 1 ${stamp}`);
      await office.getByTestId("admin-clubs-short-name-input").fill(`L1${stamp}`);
      await office.getByTestId("admin-clubs-city-input").fill("Kiel");
      const answer = office.waitForResponse(
        (r) => r.request().method() === "POST" && new URL(r.url()).pathname.endsWith("/admin/clubs"),
      );
      await office.getByTestId("admin-clubs-create-button").click();
      const created = await answer;
      expect(created.status(), await created.text()).toBe(201);
      await expect(office.getByTestId("admin-clubs-create-message-success")).toBeVisible();
      ids.push(((await created.json()) as { id: number }).id);
      for (let n = 2; n <= TEAMS; n++) {
        const more = await request.post("/api/admin/clubs", {
          headers: admin,
          data: { name: `Lifecycle Sailing Club ${n} ${stamp}`, short_name: `L${n}${stamp}`, city: "Kiel" },
        });
        expect(more.status(), await more.text()).toBe(201);
        ids.push(((await more.json()) as { id: number }).id);
      }
      await office.getByTestId("admin-clubs-back-button").click();
      // A page of every club: the new one is found by the server's search (#90).
      await office.getByTestId("admin-clubs-search-input").fill(`Lifecycle Sailing Club 1 ${stamp}`);
      await expect(office.getByTestId(`admin-club-row-${ids[0]}`)).toBeVisible();

      // A club appears publicly only through a series it is enrolled in.
      await visitor.goto("/clubs");
      await expect(visitor.getByTestId("clubs-list")).toBeVisible();
      await expect(visitor.getByTestId("clubs-list")).not.toContainText(stamp);
      return ids;
    });

    const seriesId = await step("J-1.2", "the league office creates the series with the 12 clubs, as a draft", async () => {
      await office.goto("/office/series/new");
      await office.getByTestId("admin-series-name-input").fill(SERIES);
      await office.getByTestId("admin-series-year-input").fill(String(YEAR));
      const picker = "admin-series-clubs-select";
      await office.getByTestId(`${picker}-filter-input`).fill(stamp);
      for (const id of clubIds) {
        await office.getByTestId(`${picker}-available-${id}`).click();
        await expect(office.getByTestId(`${picker}-selected-${id}`)).toBeVisible();
      }
      const answer = office.waitForResponse(
        (r) => r.request().method() === "POST" && new URL(r.url()).pathname.endsWith("/admin/series"),
      );
      await office.getByTestId("admin-series-create-button").click();
      const created = await answer;
      expect(created.status(), await created.text()).toBe(201);
      const series = (await created.json()) as { id: number; clubs: unknown[] };
      expect(series.clubs).toHaveLength(TEAMS);
      await expect(office.getByTestId("admin-series-create-message-success")).toContainText(SERIES);

      await office.getByTestId("admin-series-back-button").click();
      await expect(office.getByTestId(`admin-series-publication-${series.id}`)).toHaveText(/draft/i);
      // A draft does not exist publicly (Story VA-8).
      await visitor.goto(`/series/${series.id}`);
      await expect(visitor.getByTestId("standings-error")).toBeVisible();
      return series.id;
    });

    await step("J-1.3", "the league office publishes the series; it is listed", async () => {
      await office.getByTestId(`admin-series-publish-button-${seriesId}`).click();
      await expect(office.getByTestId(`admin-series-publication-${seriesId}`)).toHaveText(/public/i);
      await visitor.goto("/series");
      await expect(visitor.getByTestId(`series-list-${seriesId}`)).toBeVisible();
    });

    const eventId = await step("J-1.4", "the organizer creates the event — a title and boats only", async () => {
      await office.goto("/office/events/new");
      await expect(office.getByTestId("admin-events-catalog-select")).toBeVisible();
      await office.getByTestId("admin-events-title-input").fill(EVENT);
      await office.getByTestId("admin-events-series-select").selectOption({ label: SERIES });
      // The size the league usually sails, not the series' twelve — the organizer has not
      // looked yet, which is what J-1.5 then says. No date: the host has not confirmed it.
      await office.getByTestId("admin-events-catalog-select").selectOption("18-6");
      for (const [index, name] of BOATS.entries()) {
        await office.getByTestId(`admin-events-boat-name-input-${index}`).fill(name);
      }
      const answer = office.waitForResponse(
        (r) => r.request().method() === "POST" && new URL(r.url()).pathname.endsWith("/admin/events"),
      );
      await office.getByTestId("admin-events-create-button").click();
      const created = await answer;
      expect(created.status(), await created.text()).toBe(201);
      await expect(office.getByTestId("admin-events-steps-2")).toHaveAttribute("data-state", "current");
      // The series' registrations are its entries.
      for (const id of clubIds) {
        await expect(office.getByTestId(`admin-events-clubs-selected-${id}`)).toBeVisible();
      }
      return ((await created.json()) as { id: number }).id;
    });

    await step("J-1.5", "the readiness says what is missing: team count and date", async () => {
      await openPanel(office, EVENT, eventId);
      await expect(office.getByTestId(`admin-manage-event-publication-${eventId}`)).toHaveText("Draft");
      await expect(office.getByTestId(`admin-readiness-reasons-${eventId}`)).toBeVisible();
      await expect(office.getByTestId("admin-readiness-reason-pairing-team-count-mismatch")).toBeVisible();
      await expect(office.getByTestId("admin-readiness-reason-event-dates-missing")).toBeVisible();
    });

    await step("J-1.15", "the organizer draws anyway — refused, with the same reasons", async () => {
      await expect(office.getByTestId(`admin-manage-event-draw-${eventId}`)).toBeDisabled();
      const refused = await request.post(`/api/admin/events/${eventId}/pairing/from-catalog`, {
        headers: admin,
        data: { seed: 7 },
      });
      expect(refused.status()).toBe(409);
      expect(((await refused.json()) as { type: string }).type).toMatch(/\/errors\/event-not-ready$/);
    });

    await step("J-1.16", "the organizer fixes team count and date — the event is ready", async () => {
      await office.goto(`/me/event/${eventId}/general`);
      await expect(office.getByTestId("workspace-content-event-general")).toBeVisible();
      await office.getByTestId("me-event-general-size").selectOption("12-6");
      await office.getByTestId("me-event-general-flights").selectOption(String(FLIGHTS));
      await office.getByTestId("me-event-general-save").click();
      await expect(office.getByTestId("me-event-general-message-success")).toBeVisible();

      await office.getByTestId(`admin-manage-event-starts-${eventId}`).fill(`${YEAR}-08-15`);
      await office.getByTestId(`admin-manage-event-ends-${eventId}`).fill(`${YEAR}-08-16`);
      await office.getByTestId(`admin-manage-event-save-dates-${eventId}`).click();
      await expect(office.getByTestId(`admin-manage-event-dates-message-${eventId}-success`)).toBeVisible();

      await openPanel(office, EVENT, eventId);
      await expect(office.getByTestId(`admin-readiness-ready-${eventId}`)).toBeVisible();
      await expect(office.getByTestId(`admin-manage-event-draw-${eventId}`)).toBeEnabled();
    });

    await step("J-1.6", "the organizer draws the pairing list from the catalog, and again", async () => {
      await office.getByTestId(`admin-manage-event-draw-${eventId}`).click();
      await expect(office.getByTestId(`admin-manage-event-draw-message-${eventId}-success`)).toBeVisible();
      // Nothing sailed yet, so a second draw replaces the first.
      await office.getByTestId(`admin-manage-event-seed-${eventId}`).fill("8");
      const redraw = office.waitForResponse(
        (r) => r.request().method() === "POST" && new URL(r.url()).pathname.endsWith(`/events/${eventId}/pairing/from-catalog`),
      );
      await office.getByTestId(`admin-manage-event-draw-${eventId}`).click();
      expect((await redraw).status()).toBe(200);
      await expect(office.getByTestId(`admin-manage-event-draw-message-${eventId}-success`)).toBeVisible();
    });

    await step("J-1.7", "the organizer publishes the event — it is in the public calendar", async () => {
      await office.getByTestId(`admin-manage-event-publish-${eventId}`).click();
      await expect(office.getByTestId(`admin-manage-event-publication-${eventId}`)).toHaveText("Public");
      await visitor.goto("/events");
      await visitor.getByTestId("events-search-input").fill(EVENT);
      await expect(visitor.getByTestId("events-list")).toContainText(EVENT);
    });

    await step("J-1.8", "a visitor prints the pairing list", async () => {
      await visitor.goto(`/events/${eventId}/pairing`);
      await expect(visitor.getByTestId("matchday-pairing-table")).toBeVisible();
      const link = visitor.getByTestId("matchday-pairing-pdf-link");
      const [download] = await Promise.all([visitor.waitForEvent("download"), link.click()]);
      expect(await download.failure()).toBeNull();
      expect(readFileSync(await download.path()).subarray(0, 4).toString()).toBe("%PDF");
    });

    await step("J-1.9", "the organizer starts the event", async () => {
      await office.getByTestId(`admin-manage-event-start-${eventId}`).click();
      await expect(office.getByTestId(`admin-manage-event-status-${eventId}`)).toHaveText("live");
    });

    const races = await step("J-1.10", "the race officer enters all 16 races", async () => {
      const listed = (await (
        await request.get(`/api/admin/events/${eventId}/races`, { headers: admin })
      ).json()) as AdminRaces;
      expect(listed.races).toHaveLength(RACES);

      await office.goto(`/events/${eventId}/entry`);
      await expect(office.getByTestId("matchday-results-table")).toBeVisible();
      await office.getByTestId("matchday-results-show-all-toggle").click();
      for (const race of listed.races) {
        await expect(office.getByTestId(`matchday-results-row-${race.id}`)).toBeVisible();
        // Finishing order = boat order, so the points below are arithmetic. Tapped as a
        // race committee types in a list from paper: each tap waits for its own save only.
        // Until 2026-12-02 the refetch after one tap re-mounted the row from a race read
        // before the next, and that tap's finish was lost (Results.tsx, `SteadyRaceRow`).
        const order = race.entries.map((e) => e.boat_number).sort((a, b) => a - b);
        for (const boat of order) {
          const saved = office.waitForResponse(
            (r) => r.request().method() === "PUT" && new URL(r.url()).pathname.endsWith(`/races/${race.id}/result`),
          );
          await office.getByTestId(`matchday-results-tap-${race.id}-${boat}`).click();
          expect((await saved).status()).toBe(200);
        }
        await expect(office.getByTestId(`matchday-results-code-select-${race.id}-${race.entries[0]!.boat_number}`)).not.toHaveValue("");
      }

      // Points are derived: 16 races handing out 1..6 each.
      await visitor.goto(`/events/${eventId}/results`);
      await expect(visitor.getByTestId("matchday-races-count")).toContainText(`${RACES}`);
      const detail = (await (await request.get(`/api/events/${eventId}`)).json()) as {
        races_scored: number;
        standings: { total: number; races_scored: number }[];
      };
      expect(detail.races_scored).toBe(RACES);
      expect(detail.standings).toHaveLength(TEAMS);
      expect(detail.standings.every((row) => row.races_scored === FLIGHTS)).toBe(true);
      expect(detail.standings.reduce((sum, row) => sum + row.total, 0)).toBe(RACES * (1 + 2 + 3 + 4 + 5 + 6));
      return listed.races;
    });

    await step("J-1.11", "a visitor reads the series table — the act in it, every club placed", async () => {
      await visitor.goto(`/series/${seriesId}`);
      await expect(visitor.getByTestId("standings-table")).toBeVisible();
      await expect(visitor.getByTestId(`standings-event-link-${eventId}`)).toBeVisible();
      await expect(visitor.locator('[data-testid^="standings-row-"]')).toHaveCount(TEAMS);
    });

    await step("J-1.12", "the organizer tries to change the configuration — frozen; the title still changes", async () => {
      await office.goto(`/me/event/${eventId}/general`);
      // On staging (a copy of production) the page can stay "Loading …" past the default
      // five seconds (seen 2026-12-22): the frozen notice is given time to arrive.
      await expect(office.getByTestId("me-event-general-frozen")).toBeVisible({ timeout: 30_000 });
      await expect(office.getByTestId("me-event-general-size")).toBeDisabled();
      await expect(office.getByTestId("me-event-general-flights")).toBeDisabled();
      const frozen = await request.patch(`/api/admin/events/${eventId}`, {
        headers: admin,
        data: { flight_count: FLIGHTS - 1 },
      });
      expect(frozen.status()).toBe(409);
      expect(((await frozen.json()) as { type: string }).type).toMatch(/\/errors\/event-configuration-frozen$/);

      await office.getByTestId("me-event-general-title").fill(`${SERIES} · Act 1`);
      await office.getByTestId("me-event-general-save").click();
      await expect(office.getByTestId("me-event-general-message-success")).toBeVisible();
    });

    await step("J-1.13", "the jury disqualifies a winner months later — the points follow", async () => {
      const first = races[0]!;
      const winner = first.entries.reduce((a, b) => (a.boat_number < b.boat_number ? a : b));
      const before = (await (await request.get(`/api/events/${eventId}`)).json()) as {
        standings: { team: { id: number }; total: number }[];
      };
      const was = before.standings.find((row) => row.team.id === winner.team.id)!.total;

      await office.goto(`/events/${eventId}/entry`);
      await office.getByTestId("matchday-results-show-all-toggle").click();
      const saved = office.waitForResponse(
        (r) => r.request().method() === "PUT" && new URL(r.url()).pathname.endsWith(`/races/${first.id}/result`),
      );
      await office.getByTestId(`matchday-results-code-select-${first.id}-${winner.boat_number}`).selectOption("DSQ");
      expect((await saved).status()).toBe(200);

      // DSQ scores starters + 1 = 7 where the win scored 1: recounted on write.
      const after = (await (await request.get(`/api/events/${eventId}`)).json()) as typeof before;
      expect(after.standings.find((row) => row.team.id === winner.team.id)!.total).toBe(was + 6);
    });

    await step("J-1.14", "the race officer declares the event final", async () => {
      await openPanel(office, `${SERIES} · Act 1`, eventId);
      await office.getByTestId(`admin-manage-event-finish-${eventId}`).click();
      await expect(office.getByTestId(`admin-manage-event-status-${eventId}`)).toHaveText("final");
    });

    await office.context().close();
    await visitor.context().close();
  });
}, { staging: true });
