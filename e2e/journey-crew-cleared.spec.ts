import type { Page } from "@playwright/test";

import { describeJourney, expect, siteNow, step, test } from "./fixtures";
import { openSection, openSwitcher } from "./layout";
import { freshAddress, tokenByMail } from "./mailbox";
import { officeSession } from "./staging-helpers";
import { browserWith, clubWithOfficials, type Headers, newPerson } from "./staging-people";

type Sailor = { id: number; email: string };

/** Journey J-5 (`docs/journeys/crew-cleared.md`): a club's crew is cleared for a matchday —
 * the main path, a series matchday with an adult crew.
 *
 * The club's team manager registers the squad for a series and names the crew for
 * one of its matchdays; each sailor's my space asks for the series' waiver, the manager's
 * says a crew member is not cleared; every sailor confirms it online, and the event's
 * organizer finds the whole squad cleared on the check-in list. Every actor in a browser
 * of their own; `api/tests/stories/test_journey_crew.py` walks the branches.
 *
 * The starting point is set up through the API by the league office (`LEAGUE_OFFICE`),
 * under fresh names per run and project, so a rerun starts from nothing on file: a club of
 * its own with its admin and team manager, the agreement accepted (`e2e/staging-people.ts`),
 * a series of its own with the club registered, one matchday of it a month ahead, three
 * adult members of the club with accounts, and an organizer holding `manager` on the
 * matchday. Everyone signs in by mail, nothing of `/api/dev` is used, so it is walked on
 * staging as well (`@staging`). The series and the matchday stay
 * unpublished — publication changes nothing here (my space and the check-in list read
 * drafts too), and a published series of its own would show up on public lists other
 * specs count.
 */

type Setting = {
  clubId: number;
  seriesId: number;
  teamId: number;
  eventId: number;
  manager: string;
  organizer: string;
  tokens: Map<string, string>;
  sailors: Sailor[];
  lastName: string;
};

function isoInDays(days: number): string {
  return new Date(siteNow().getTime() + days * 86_400_000).toISOString().slice(0, 10);
}

describeJourney("J-5: a club's crew is cleared for a matchday — adult crew", () => {
  test("squad, crew, every waiver online, the check-in list green", async ({ browser, baseURL, request }, testInfo) => {
    test.setTimeout(240_000);
    const stamp = `${testInfo.project.name} ${Date.now().toString(36)}`;
    const the = await setUp(request, stamp);
    const [helm, crew, reserve] = the.sailors as [Sailor, Sailor, Sailor];
    // Each person in a browser of their own, signed in with the token from their mail.
    const inBrowser = (email: string): Promise<Page> => browserWith(browser, baseURL!, the.tokens.get(email)!);

    const manager = await inBrowser(the.manager);
    const lineup = `my-club-lineup-${the.eventId}`;

    await step("J-5.1", "the team manager registers the squad for the series", async () => {
      await manager.goto(`/me/club/${the.clubId}`);
      await openSection(manager, "club", "squads");
      // The squad is a page of its own inside *Squads*, not a row opening in place.
      await manager.getByTestId(`my-club-team-open-${the.teamId}`).click();
      await expect(manager).toHaveURL(new RegExp(`/me/club/${the.clubId}/squads/${the.teamId}$`));
      await expect(manager.getByTestId("admin-squad-management")).toBeVisible();
      // Found by name, the search on the server: the register has hundreds of people.
      await manager.getByTestId("admin-squad-panes-filter-input").fill(the.lastName);
      for (const sailor of the.sailors) {
        await manager.getByTestId(`admin-squad-panes-available-${sailor.id}`).click();
        await expect(manager.getByTestId(`admin-squad-panes-selected-${sailor.id}`)).toBeVisible();
      }
      await manager.getByTestId(`admin-squad-role-${helm.id}`).selectOption("helm");
      await manager.getByTestId("admin-squad-save").click();
      await expect(manager.getByTestId("admin-squad-message-success")).toBeVisible();
      // Within the series' limits: neither below its minimum nor at its maximum.
      await expect(manager.getByTestId("admin-squad-min-hint")).toHaveCount(0);
      await manager.getByTestId("my-club-team-back").click();
      await expect(manager.getByTestId(`my-club-team-size-${the.teamId}`)).toContainText("3");
    });

    await step("J-5.5", "the team manager names the crew for the matchday, from the squad only", async () => {
      await openSection(manager, "club", "crews");
      await manager.getByTestId(`my-club-event-open-${the.eventId}`).click();
      await expect(manager).toHaveURL(new RegExp(`/me/club/${the.clubId}/crews/${the.eventId}$`));
      await expect(manager.getByTestId(lineup)).toBeVisible();
      // The left pane offers the squad and nobody else.
      const offered = manager.locator(`[data-testid^="${lineup}-panes-available-row-"]`);
      await expect(offered).toHaveCount(3);
      await manager.getByTestId(`${lineup}-panes-available-${helm.id}`).click();
      await manager.getByTestId(`${lineup}-panes-available-${crew.id}`).click();
      await expect(manager.getByTestId(`${lineup}-role-${helm.id}`)).toHaveValue("helm");
      await manager.getByTestId(`${lineup}-save`).click();
      await expect(manager.getByTestId(`${lineup}-message-success`)).toBeVisible();
      await expect(manager.getByTestId(`${lineup}-panes-selected-${reserve.id}`)).toHaveCount(0);
    });

    const sailorPages = new Map<number, Page>();
    await step("J-5.6", "each sailor's my space says the series' waiver is missing", async () => {
      for (const sailor of the.sailors) {
        const page = await inBrowser(sailor.email);
        sailorPages.set(sailor.id, page);
        await page.goto("/me");
        await expect(page.getByTestId(`me-todo-series-${the.seriesId}-waiver`)).toBeVisible();
      }
    });

    await step("J-5.17", "the team manager's my space says a crew member's waiver is not cleared", async () => {
      await manager.goto("/me");
      const todo = manager.getByTestId(`me-todo-club-${the.clubId}-crew_waiver_missing`);
      await expect(todo).toBeVisible();
      await todo.click();
      await expect(manager).toHaveURL(new RegExp(`/me/club/${the.clubId}/waivers`));
      for (const sailor of the.sailors) {
        await expect(
          manager.getByTestId(`my-club-waiver-row-series-${the.seriesId}-${sailor.id}`),
        ).toHaveAttribute("data-status", "missing");
      }
      // Nothing is locked: the crew stays named.
      await openSection(manager, "club", "crews");
      await manager.getByTestId(`my-club-event-open-${the.eventId}`).click();
      await expect(manager.getByTestId(`${lineup}-panes-selected-${helm.id}`)).toBeVisible();
      await expect(manager.getByTestId(`${lineup}-panes-selected-${crew.id}`)).toBeVisible();
    });

    await step("J-5.8", "each sailor reads the waiver and confirms it online", async () => {
      const id = `series-${the.seriesId}`;
      for (const sailor of the.sailors) {
        const page = sailorPages.get(sailor.id)!;
        // The to-do leads to the series' page, the waiver a notice above it.
        await page.getByTestId(`me-todo-series-${the.seriesId}-waiver`).click();
        await expect(page.getByTestId(`account-waiver-${id}`)).toHaveAttribute("data-status", "missing");
        await page.getByTestId(`account-waiver-read-${id}`).click();
        await expect(page.getByTestId(`account-waiver-text-${id}`)).toBeVisible();
        await expect(page.getByTestId(`account-waiver-confirm-${id}`)).toBeDisabled();
        await page.getByTestId(`account-waiver-agree-${id}`).check();
        await page.getByTestId(`account-waiver-confirm-${id}`).click();
        // The notice goes once signed; the sailor's own waiver tab keeps the record.
        await page.goto("/me/profile/waivers");
        await expect(page.getByTestId(`account-waiver-${id}`)).toHaveAttribute("data-status", "cleared");
        await page.goto("/me");
        await expect(page.getByTestId("me-todo")).toBeVisible();
        await expect(page.getByTestId(`me-todo-series-${the.seriesId}-waiver`)).toHaveCount(0);
        await page.context().close();
      }
    });

    await step("J-5.14", "the event organizer opens the check-in list — every squad member cleared", async () => {
      const organizer = await inBrowser(the.organizer);
      await organizer.goto("/me");
      await openSwitcher(organizer);
      await organizer.getByTestId(`workspace-switcher-event-${the.eventId}`).click();
      await expect(organizer).toHaveURL(new RegExp(`/me/event/${the.eventId}`));
      await openSection(organizer, "event", "check-in");
      await expect(organizer.getByTestId(`admin-manage-event-waivers-summary-${the.eventId}`)).toBeVisible();
      // The whole squad, not only the crew: the reserve may still be lined up.
      const rows = organizer.locator(`[data-testid^="admin-manage-event-waiver-row-${the.eventId}-"]`);
      await expect(rows).toHaveCount(3);
      for (const sailor of the.sailors) {
        await expect(
          organizer.getByTestId(`admin-manage-event-waiver-row-${the.eventId}-${sailor.id}`),
        ).toHaveAttribute("data-status", "cleared");
      }
      await organizer.context().close();
    });

    await manager.context().close();
  });
  },
  { staging: true },
);

/** The journey's starting point — not a step: a club of its own with its team manager,
 *  registered in a series of its own, a matchday of it with an organizer, and three adult
 *  members with accounts. */
async function setUp(request: Parameters<typeof newPerson>[0], stamp: string): Promise<Setting> {
  const headers: Headers = (await officeSession(request)).headers;
  const tag = stamp.replace(/[^a-z0-9]/gi, "").slice(-6).toUpperCase();
  const { club, teams } = await clubWithOfficials(request, headers, tag);
  const clubId = club.id;
  const lastName = `Cleared ${stamp}`;
  const tokens = new Map<string, string>([[teams.email, teams.token]]);

  const series = await request.post("/api/admin/series", {
    headers,
    data: { name: `J-5 series ${stamp}`, year: 2026, clubs: [clubId], squad_min: 3, squad_max: 10 },
  });
  expect(series.ok(), await series.text()).toBeTruthy();
  const { id: seriesId, clubs } = (await series.json()) as { id: number; clubs: { team_id: number }[] };

  const event = await request.post("/api/admin/events", {
    headers,
    data: { title: `J-5 matchday ${stamp}`, starts_on: isoInDays(30), series: seriesId, matchday: 1 },
  });
  expect(event.ok(), await event.text()).toBeTruthy();
  const eventId = ((await event.json()) as { id: number }).id;

  const organizer = await newPerson(request, headers, "j5-organizer", `Olga Organizer ${tag}`, {
    relation: "manager",
    object: `event:${eventId}`,
  });
  tokens.set(organizer.email, organizer.token);

  const sailors: Sailor[] = [];
  for (const [i, first] of ["Ada", "Ben", "Cleo"].entries()) {
    const email = freshAddress(`j5-sailor-${i}`);
    const created = await request.post("/api/admin/people", {
      headers,
      data: { first_name: first, last_name: lastName, email, birth_date: "1990-04-01", club_id: clubId },
    });
    expect(created.ok(), await created.text()).toBeTruthy();
    sailors.push({ id: ((await created.json()) as { id: number }).id, email });
    // Their account, signed in by mail as each will be in their own browser.
    tokens.set(email, await tokenByMail(request, email, first));
  }
  return { clubId, seriesId, teamId: clubs[0]!.team_id, eventId, manager: teams.email, organizer: organizer.email, tokens, sailors, lastName };
}
