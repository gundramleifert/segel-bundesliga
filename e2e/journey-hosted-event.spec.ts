import type { Browser, Page, Response } from "@playwright/test";

import { describeJourney, expect, step, test } from "./fixtures";
import { openSection } from "./layout";
import { freshAddress, signInByMail } from "./mailbox";
import { officeSession, useToken } from "./staging-helpers";

/** Journey J-8 (`docs/journeys/hosted-event.md`): a club hosts its own event — outside any
 * series, run by the club's own people. The club admin creates it in the wizard and names
 * the club's team manager its organizer and a race officer; the organizer publishes it,
 * enters the invited clubs and the host club twice, accepts another club's request, sets
 * the date; the league office draws; the organizer starts it, the race officer enters every
 * race and declares it final, and a visitor reads the results.
 *
 * The main path, every person in a browser of their own (signed in with the code from
 * Mailpit, `e2e/mailbox.ts`; the league office too, `officeSession`). The starting point is
 * made through the API under fresh names per run: twelve clubs, the host club's admin and
 * team manager (each holding their club relation, Journey J-2), two applicant clubs' team
 * managers, and the race officer's account with no relation yet.
 *
 * The applications are clicks too (2026-12-02): a team manager applies from their club's
 * *Squads* (J-8.6, J-8.8), the organizer decides on the event's *Clubs*, reached from the
 * to-do (J-8.7, J-8.9), and the turned-down club reads the reason in its own list. Through
 * the API only the refusals the screens never offer (a third host team, the organizer
 * writing an access tuple or entering a result). The branch "act of a series" (J-8.1) is
 * walked by `api/tests/stories/test_journey_hosted_event.py`.
 *
 * Needs nothing of `/api/dev`: everyone signs in with the code the site mails (`e2e/mailbox.ts`;
 * the league office once per walk, `officeSession`), and everything it touches it makes
 * itself, under fresh names — so it is walked on staging as well (`scripts/staging-journeys.sh`,
 * tag `@staging`). */

const TEAMS = 12;
const BOATS = 6;
const FLIGHTS = 8;
const TOTAL_RACES = FLIGHTS * 2; // two races of six boats make a flight of twelve teams

type Club = { id: number; name: string; short: string };

async function browserOf(browser: Browser, baseURL: string, signInAs: (page: Page) => Promise<void>): Promise<Page> {
  const page = await (await browser.newContext({ baseURL })).newPage();
  await signInAs(page);
  return page;
}

/** The headers a person's own browser sends — for the steps no screen offers yet. */
async function tokenOf(page: Page): Promise<Record<string, string>> {
  const token = await page.evaluate(() => window.localStorage.getItem("sbl.token"));
  return { Authorization: `Bearer ${token}` };
}

describeJourney("J-8: a club hosts its own event", () => {
  test("from the club's wizard to the public results, no series and no league office but the draw", async ({
    browser,
    baseURL,
    page,
    request,
  }) => {
    test.setTimeout(480_000);
    const stamp = (Date.now().toString(36).slice(-4) + Math.floor(Math.random() * 1296).toString(36)).toUpperCase();
    const TITLE = `Club Cup ${stamp}`;
    const leagueOffice = await officeSession(request);
    const office = leagueOffice.headers;

    // ------------------------------------------------------------- the starting point
    const clubs: Club[] = [];
    for (let n = 0; n < TEAMS; n++) {
      const club = { name: `Hosting Club ${n} ${stamp}`, short: `H${n}${stamp}` };
      const created = await request.post("/api/admin/clubs", {
        headers: office,
        data: { name: club.name, short_name: club.short, city: "Kiel" },
      });
      expect(created.status(), await created.text()).toBe(201);
      clubs.push({ ...club, id: ((await created.json()) as { id: number }).id });
    }
    const [host, ...rest] = clubs as [Club, ...Club[]];
    const invited = rest.slice(0, 9);
    const applicant = rest[9]!;
    const late = rest[10]!; // the second request, turned down (J-8.8, J-8.9)

    const boardEmail = freshAddress("hosted-board");
    const managerEmail = freshAddress("hosted-teams");
    const applicantEmail = freshAddress("hosted-applicant");
    const lateEmail = freshAddress("hosted-late");
    const officerEmail = freshAddress("hosted-officer");
    const board = await browserOf(browser, baseURL!, (p) => signInByMail(p, boardEmail, `Bea Board ${stamp}`));
    const organizer = await browserOf(browser, baseURL!, (p) => signInByMail(p, managerEmail, `Tom Teams ${stamp}`));
    const other = await browserOf(browser, baseURL!, (p) => signInByMail(p, applicantEmail, `Ada Applicant ${stamp}`));
    const latecomer = await browserOf(browser, baseURL!, (p) => signInByMail(p, lateEmail, `Lou Late ${stamp}`));
    const officer = await browserOf(browser, baseURL!, (p) => signInByMail(p, officerEmail, `Rita Race ${stamp}`));
    const league = await browserOf(browser, baseURL!, (p) => useToken(p, leagueOffice.token));
    const visitor = page;
    for (const [user, relation, club] of [
      [boardEmail, "admin", host],
      [managerEmail, "manager", host],
      [applicantEmail, "manager", applicant],
      [lateEmail, "manager", late],
    ] as const) {
      const granted = await request.post("/api/auth/tuples", {
        headers: office,
        data: { user, relation, object: `club:${club.id}` },
      });
      expect(granted.status(), await granted.text()).toBe(201);
    }
    // The pages are opened once so each browser holds its token for the API steps.
    for (const p of [board, organizer, other, latecomer, officer]) await p.goto("/me");
    // The clubs that act here have accepted the data processing agreement (Journey J-2,
    // step J-2.11): the host club by its admin, the applicants' by the league office.
    for (const [club, headers] of [
      [host, await tokenOf(board)],
      [applicant, office],
      [late, office],
    ] as const) {
      const version = ((await (await request.get(`/api/clubs/${club.id}/dpa`, { headers })).json()) as { version: string }).version;
      const accepted = await request.post(`/api/clubs/${club.id}/dpa`, { headers, data: { version, authorized: true } });
      expect(accepted.status(), await accepted.text()).toBe(201);
    }

    const eventId = await step("J-8.2", "the host club's admin creates the event outside a series and names its organizer", async () => {
      // The team manager alone may not: hosting makes them nobody's organizer (review 4.1).
      await organizer.goto("/me/event/new");
      await expect(organizer.getByTestId("admin-access-error")).toBeVisible();
      await expect(organizer.getByTestId("admin-events-create-button")).toHaveCount(0);

      await board.goto(`/me/club/${host.id}`);
      await openSection(board, "club", "hosting");
      await board.getByTestId("my-club-hosting-new-event").click();
      await expect(board).toHaveURL(/\/me\/event\/new$/);
      await expect(board.getByTestId("admin-events-catalog-select")).toBeVisible();
      await board.getByTestId("admin-events-title-input").fill(TITLE);
      // Outside a series: the club's own events only, and the host is the club itself.
      await expect(board.getByTestId("admin-events-series-select")).toHaveValue("");
      await expect(board.getByTestId("admin-events-host-select")).toHaveValue(String(host.id));
      await board.getByTestId("admin-events-catalog-select").selectOption(`${TEAMS}-${BOATS}`);
      await board.getByTestId("admin-events-flights-select").selectOption(String(FLIGHTS));
      await expect(board.getByTestId("admin-events-format-text")).toContainText(`${TOTAL_RACES} races in ${FLIGHTS} flights`);
      const answer = board.waitForResponse((r) => r.request().method() === "POST" && new URL(r.url()).pathname.endsWith("/admin/events"));
      await board.getByTestId("admin-events-create-button").click();
      const response = await answer;
      expect(response.status(), await response.text()).toBe(201);
      const event = (await response.json()) as { id: number; series: unknown; matchday: unknown; published: boolean };
      expect(event.series).toBeNull();
      expect(event.matchday).toBeNull();
      expect(event.published).toBe(false);

      // Step 2: no series, so nobody was adopted; two teams per club, and no club yet.
      await expect(board.getByTestId("admin-events-steps-2")).toHaveAttribute("data-state", "current");
      await expect(board.getByTestId("admin-events-clubs-selected-list").getByRole("listitem")).toHaveCount(0);
      // Every club is a candidate of a stand-alone event.
      await board.getByTestId("admin-events-clubs-filter-input").fill(stamp);
      for (const club of clubs) await expect(board.getByTestId(`admin-events-clubs-available-${club.id}`)).toBeVisible();
      await board.getByTestId("admin-events-clubs-teams-per-club").fill("2");
      await board.getByTestId("admin-events-clubs-next-button").click();
      await expect(board.getByTestId("admin-events-steps-3")).toHaveAttribute("data-state", "current");
      await board.getByTestId("admin-events-draw-skip-button").click();
      await expect(board.getByTestId("admin-events-ready")).toHaveAttribute("data-ready", "false");

      await board.goto(`/me/event/${event.id}`);
      await openSection(board, "event", "people");
      const access = `me-event-access-${event.id}`;
      await board.getByTestId(`${access}-open`).click();
      await board.getByTestId(`${access}-email`).fill(managerEmail);
      await board.getByTestId(`${access}-relation-manager`).check();
      await board.getByTestId(`${access}-add`).click();
      await expect(board.getByTestId(`${access}-form`)).toHaveCount(0);
      await expect(board.getByTestId(`${access}-list`)).toContainText(managerEmail);
      return event.id;
    });

    await step("J-8.3", "the host club's admin names the event's race officer", async () => {
      const access = `me-event-access-${eventId}`;
      await board.getByTestId(`${access}-open`).click();
      await board.getByTestId(`${access}-email`).fill(officerEmail);
      await board.getByTestId(`${access}-relation-race_officer`).check();
      await board.getByTestId(`${access}-add`).click();
      await expect(board.getByTestId(`${access}-form`)).toHaveCount(0);
      await expect(board.getByTestId(`${access}-list`)).toContainText(officerEmail);
      // The event's own manager organizes it but keeps no access list (`admin from own_club`).
      const refused = await organizer.request.post("/api/auth/tuples", {
        headers: await tokenOf(organizer),
        data: { user: officerEmail, relation: "race_officer", object: `event:${eventId}` },
      });
      expect(refused.status()).toBe(403);
    });

    await step("J-8.4", "the organizer publishes the event early — in the calendar, in no series", async () => {
      await organizer.goto(`/me/event/${eventId}`);
      await openSection(organizer, "event", "publication");
      await organizer.getByTestId(`admin-manage-event-publish-${eventId}`).click();
      await expect(organizer.getByTestId(`admin-manage-event-publish-${eventId}`)).toHaveText(/withdraw|unpublish/i);

      await visitor.goto("/events");
      await visitor.getByTestId("events-search-input").fill(TITLE);
      await expect(visitor.getByTestId(`event-card-${eventId}`)).toBeVisible();
      const listed = (await (await visitor.request.get("/api/events", { params: { q: TITLE } })).json()) as {
        items: { id: number; series: unknown }[];
      };
      expect(listed.items.find((e) => e.id === eventId)?.series).toBeNull();
    });

    await step("J-8.5", "the organizer enters the invited clubs, and the host club twice", async () => {
      await openSection(organizer, "event", "clubs");
      const clubsTestId = `admin-manage-event-clubs-${eventId}`;
      await expect(organizer.getByTestId(`${clubsTestId}-teams-per-club`)).toHaveValue("2");
      await organizer.getByTestId(`${clubsTestId}-filter-input`).fill(stamp);
      for (const club of [host, ...invited]) {
        await organizer.getByTestId(`${clubsTestId}-available-${club.id}`).click();
        await expect(organizer.getByTestId(`${clubsTestId}-selected-${club.id}`)).toBeVisible();
      }
      await organizer.getByTestId(`${clubsTestId}-team-count-${host.id}`).selectOption("2");
      await organizer.getByTestId(`admin-manage-event-save-clubs-${eventId}`).click();
      await expect(organizer.getByTestId(`admin-manage-event-clubs-message-${eventId}-success`)).toBeVisible();

      const headers = await tokenOf(organizer);
      const entered = (await (await organizer.request.get(`/api/admin/events/${eventId}/clubs`, { headers })).json()) as {
        number: number | null;
        name: string;
        club: { id: number };
      }[];
      expect(entered).toHaveLength(TEAMS - 1);
      expect(entered.filter((p) => p.club.id === host.id).map((p) => p.name).sort()).toEqual([host.short, `${host.short} 2`]);
      // A third team of the host is more than the event allows; no screen offers it.
      const tooMany = await organizer.request.put(`/api/admin/events/${eventId}/clubs`, {
        headers,
        data: { clubs: [host.id, host.id, host.id, ...invited.map((c) => c.id)] },
      });
      expect([409, 422]).toContain(tooMany.status());
      expect(((await tooMany.json()) as { type: string }).type).toMatch(/\/errors\/too-many-teams-per-club$/);
    });

    /** A team manager applies for the event from their club's *Squads* — the event is
     *  offered there once published — and the request stands in the club's list, waiting. */
    async function applyFor(page: Page, club: Club): Promise<number> {
      await page.goto(`/me/club/${club.id}/squads`);
      const choice = page.getByTestId(`my-club-apply-event-${club.id}`);
      await expect(choice.locator(`option[value="${eventId}"]`)).toHaveCount(1);
      await choice.selectOption(String(eventId));
      const answer = page.waitForResponse((r) => r.request().method() === "POST" && new URL(r.url()).pathname === "/api/applications");
      await page.getByTestId(`my-club-apply-event-${club.id}-button`).click();
      const response = await answer;
      expect(response.status(), await response.text()).toBe(201);
      const teamId = ((await response.json()) as { team_id: number }).team_id;
      await expect(page.getByTestId(`my-club-application-${teamId}-status`)).toHaveText(/waiting/i);
      // Applied for, so no longer offered.
      await expect(page.getByTestId(`my-club-apply-event-${club.id}`).locator(`option[value="${eventId}"]`)).toHaveCount(0);
      return teamId;
    }

    const application = await step("J-8.6", "a team manager of another club asks to take part — a request, not an entry", async () => {
      const teamId = await applyFor(other, applicant);
      // The organizer's readiness still counts eleven teams.
      await organizer.goto(`/me/event/${eventId}`);
      await openSection(organizer, "event", "publication");
      await expect(organizer.getByTestId("admin-readiness-reason-pairing-team-count-mismatch")).toBeVisible();
      return teamId;
    });

    await step("J-8.7", "the organizer sees the request and accepts it — the club is entered", async () => {
      // The to-do leads to the event's *Clubs*, where the request waits above the field.
      await organizer.goto("/me");
      await organizer.getByTestId(`me-todo-event-${eventId}-registrations_open`).click();
      await expect(organizer).toHaveURL(new RegExp(`/me/event/${eventId}/clubs$`));
      const row = organizer.getByTestId(`me-event-application-${application}`);
      await expect(row).toContainText(applicant.name);
      await row.getByTestId(`me-event-application-${application}-accept`).click();
      await expect(organizer.getByTestId(`me-event-applications-${eventId}`)).toHaveCount(0);
      await expect(organizer.getByTestId(`admin-manage-event-clubs-${eventId}-selected-${applicant.id}`)).toBeVisible();
    });

    const refused = await step("J-8.8", "a team manager of a second club asks to take part", async () => applyFor(latecomer, late));

    await step("J-8.9", "the organizer turns the request down, saying why — the club reads the reason", async () => {
      await organizer.goto(`/me/event/${eventId}/clubs`);
      const id = `me-event-application-${refused}`;
      await expect(organizer.getByTestId(id)).toContainText(late.name);
      await organizer.getByTestId(`${id}-note`).fill("The field is full.");
      await organizer.getByTestId(`${id}-reject`).click();
      await expect(organizer.getByTestId(`me-event-applications-${eventId}`)).toHaveCount(0);

      await latecomer.goto(`/me/club/${late.id}/squads`);
      await expect(latecomer.getByTestId(`my-club-application-${refused}-status`)).toHaveText(/rejected/i);
      await expect(latecomer.getByTestId(`my-club-application-${refused}-note`)).toHaveText("The field is full.");
    });

    await step("J-8.10", "the organizer sets the date — the event is ready", async () => {
      await openSection(organizer, "event", "general");
      await organizer.getByTestId(`admin-manage-event-starts-${eventId}`).fill("2026-11-07");
      await organizer.getByTestId(`admin-manage-event-ends-${eventId}`).fill("2026-11-08");
      await organizer.getByTestId(`admin-manage-event-save-dates-${eventId}`).click();
      await expect(organizer.getByTestId(`admin-manage-event-dates-message-${eventId}-success`)).toBeVisible();
      await openSection(organizer, "event", "publication");
      await expect(organizer.getByTestId(`admin-readiness-ready-${eventId}`)).toBeVisible();
    });

    await step("J-8.11", "the organizer draws the pairing list from the catalog", async () => {
      // Every organizer of the event draws (decided 2026-12-03): no step for the league office.
      await organizer.goto(`/me/event/${eventId}`);
      await openSection(organizer, "event", "pairing");
      await organizer.getByTestId(`admin-manage-event-seed-${eventId}`).fill("1240");
      await organizer.getByTestId(`admin-manage-event-draw-${eventId}`).click();
      await expect(organizer.getByTestId(`admin-manage-event-draw-message-${eventId}-success`)).toBeVisible();

      await visitor.goto(`/events/${eventId}/pairing`);
      const pairing = visitor.getByTestId("site-act-pairing");
      for (const name of [host.short, `${host.short} 2`, applicant.short]) await expect(pairing).toContainText(name);
      await expect(pairing).not.toContainText(late.short);
    });

    await step("J-8.12", "the organizer starts the event", async () => {
      await organizer.goto(`/me/event/${eventId}`);
      await openSection(organizer, "event", "race-control");
      await organizer.getByTestId(`admin-manage-event-start-${eventId}`).click();
      await expect(organizer.getByTestId(`admin-manage-event-lifecycle-message-${eventId}-success`)).toBeVisible();
      await expect(organizer.getByTestId(`admin-manage-event-start-${eventId}`)).toBeDisabled();
    });

    await step("J-8.13", "the race officer enters every race; the organizer enters none", async () => {
      // Organizing is not racing: no entry tab for the organizer, and the server refuses.
      await organizer.goto(`/events/${eventId}`);
      await expect(organizer.getByTestId("site-act-bar")).toBeVisible();
      await expect(organizer.getByTestId("site-act-tab-entry")).toHaveCount(0);
      const races = (await (
        await officer.request.get(`/api/admin/events/${eventId}/races`, { headers: await tokenOf(officer) })
      ).json()) as { races: { id: number }[] };
      expect(races.races).toHaveLength(TOTAL_RACES);
      const refused = await organizer.request.put(`/api/admin/events/${eventId}/races/${races.races[0]!.id}/result`, {
        headers: await tokenOf(organizer),
        data: { results: [{ boat_number: 1, code: "FINISHED", finish_position: 1 }] },
      });
      expect(refused.status()).toBe(403);

      await officer.goto(`/me/event/${eventId}`);
      await openSection(officer, "event", "results");
      await officer.getByTestId("me-event-results-entry-link").click();
      await expect(officer).toHaveURL(new RegExp(`/events/${eventId}/entry$`));
      await officer.getByTestId("matchday-results-show-all-toggle").click();
      // Each race by the finish order, boat after boat, as the committee taps it — each tap
      // waits for its own save only (Results.tsx, `SteadyRaceRow`).
      for (const race of races.races) {
        const taps = officer.getByTestId(`matchday-results-row-${race.id}`).locator('[data-testid^="matchday-results-tap-"]');
        await expect(taps).toHaveCount(BOATS);
        for (let i = 0; i < BOATS; i++) {
          const put = officer.waitForResponse(
            (r: Response) => r.request().method() === "PUT" && r.url().endsWith(`/races/${race.id}/result`),
          );
          await taps.nth(i).click();
          expect((await put).status()).toBe(200);
          await expect(taps.nth(i)).toHaveAttribute("aria-pressed", "true");
        }
      }
      const scored = (await (await officer.request.get(`/api/events/${eventId}`)).json()) as { races_scored: number };
      expect(scored.races_scored).toBe(TOTAL_RACES);
    });

    await step("J-8.14", "the race officer declares the event final", async () => {
      await officer.goto(`/me/event/${eventId}`);
      await openSection(officer, "event", "race-control");
      await officer.getByTestId(`admin-manage-event-finish-${eventId}`).click();
      await expect(officer.getByTestId(`admin-manage-event-reopen-${eventId}`)).toBeVisible();
    });

    await step("J-8.15", "a visitor reads the results — twelve teams, both of the host's, its host club, no series", async () => {
      await visitor.goto(`/events/${eventId}/results`);
      await expect(visitor.getByTestId("matchday-races-count")).toContainText(String(TOTAL_RACES));
      await expect(visitor.getByTestId("site-act-meta")).toContainText(host.name);
      // The host's crest stands beside it and opens its club's page (feedback #8, 2026-12-22).
      await expect(visitor.getByTestId("site-act-hosts").getByRole("link")).toHaveCount(1);
      await expect(visitor.getByTestId("site-act-hosts").getByRole("link")).toHaveAttribute("href", /\/clubs\/\d+$/);
      const table = visitor.getByTestId("matchday-standings-table");
      await expect(table.locator('[data-testid^="matchday-standings-row-"]')).toHaveCount(TEAMS);
      for (const name of [host.short, `${host.short} 2`, applicant.short]) await expect(table).toContainText(name);
      // In no league, so no league's crumbs above it, and no series in its data.
      await expect(visitor).toHaveURL(new RegExp(`/events/${eventId}/results$`));
      const detail = (await (await visitor.request.get(`/api/events/${eventId}`)).json()) as {
        event: { series: unknown; status: string; host_club: { id: number } };
      };
      expect(detail.event.series).toBeNull();
      expect(detail.event.status).toBe("final");
      expect(detail.event.host_club.id).toBe(host.id);
    });

    for (const p of [board, organizer, other, latecomer, officer, league]) await p.context().close();
  });
}, { staging: true });
