import type { Browser, Page } from "@playwright/test";

import { describeJourney, expect, step, test } from "./fixtures";
import { freshAddress, signInByMail } from "./mailbox";
import { officeSession, useToken } from "./staging-helpers";
import { openSection, openSwitcher } from "./layout";

/** Journey J-4 (`docs/journeys/series.md`): the league office creates a series as a draft
 * and names its manager; from then on the series manager sets it up in the series' own
 * context — dates, clubs, the first matchday, publication — and a visitor opens its table.
 *
 * Everything it touches it makes itself, under fresh names: two clubs (the starting point,
 * not a step), the series manager's account (registered, no relation yet) and a series in
 * a year of its own, far from the seeded and practice seasons, in no league — so it keeps
 * its own page and leaves the league pages other specs read alone.
 *
 * The branch "club applies" (J-4.4, J-4.5) is not walked: a club's *Squads* offers only
 * published series of this year and the next, and this walk's series lies far ahead so it
 * never meets the seeded ones (the pytest walk covers the branch).
 *
 * Needs nothing of `/api/dev`: everyone signs in with the code the site mails (`e2e/mailbox.ts`;
 * the league office once per walk, `officeSession`), and everything it touches it makes
 * itself, under fresh names — so it is walked on staging as well (`scripts/staging-journeys.sh`,
 * tag `@staging`). */

const stamp = Date.now().toString(36).slice(-5).toUpperCase();
const YEAR = 2100 + (Date.now() % 100);
const SERIES = `Journey Cup ${stamp}`;

async function context(browser: Browser, baseURL: string): Promise<Page> {
  return (await browser.newContext({ baseURL })).newPage();
}

async function tokenOf(page: Page): Promise<Record<string, string>> {
  const token = await page.evaluate(() => window.localStorage.getItem("sbl.token"));
  return { Authorization: `Bearer ${token}` };
}

describeJourney("J-4: An organizer sets up a series", () => {
  test("from a draft to the public table, run by its own manager", async ({ browser, baseURL, request }) => {
    test.setTimeout(180_000);

    // Starting point: the clubs exist; the series manager has an account and no relation.
    const league = await officeSession(request);
    const admin = league.headers;
    const clubs: { id: number; name: string }[] = [];
    for (const n of [1, 2]) {
      const name = `Journey Club ${n} ${stamp}`;
      const created = await request.post("/api/admin/clubs", {
        headers: admin,
        data: { name, short_name: `JC${n}${stamp}`, city: "Kiel" },
      });
      expect(created.status(), await created.text()).toBe(201);
      clubs.push({ id: ((await created.json()) as { id: number }).id, name });
    }
    const managerEmail = freshAddress("journey-series-manager");
    const manager = await context(browser, baseURL!);
    await signInByMail(manager, managerEmail, `Serena Series ${stamp}`);

    const office = await context(browser, baseURL!);
    await useToken(office, league.token);

    const seriesId = await step("J-4.1", "the league office creates the series as a draft, with its squad limits", async () => {
      await office.goto("/office");
      await openSection(office, "office", "series");
      await office.getByTestId("admin-series-new-button").click();
      await office.getByTestId("admin-series-name-input").fill(SERIES);
      await office.getByTestId("admin-series-year-input").fill(String(YEAR));
      const created = office.waitForResponse(
        (r) => r.request().method() === "POST" && new URL(r.url()).pathname.endsWith("/admin/series"),
      );
      await office.getByTestId("admin-series-create-button").click();
      const response = await created;
      expect(response.status(), await response.text()).toBe(201);
      await expect(office.getByTestId("admin-series-create-message-success")).toContainText(SERIES);
      const id = ((await response.json()) as { id: number }).id;

      await office.getByTestId("admin-series-back-button").click();
      await office.getByTestId("admin-series-search-input").fill(SERIES);
      await expect(office.getByTestId(`admin-series-row-${id}`)).toBeVisible();
      await expect(office.getByTestId(`admin-series-publication-${id}`)).toHaveText(/draft/i);
      await office.getByTestId(`admin-series-edit-button-${id}`).click();
      await office.getByTestId(`admin-series-squad-min-${id}`).fill("5");
      await office.getByTestId(`admin-series-squad-max-${id}`).fill("8");
      await office.getByTestId(`admin-series-save-squad-limits-${id}`).click();
      await expect(office.getByTestId(`admin-series-squad-limits-message-${id}-success`)).toBeVisible();

      // A draft does not exist publicly (Story VA-8).
      const guest = await context(browser, baseURL!);
      await guest.goto(`/series/${id}`);
      await expect(guest.getByTestId("standings-error")).toBeVisible();
      await guest.context().close();
      return id;
    });

    await step("J-4.2", "the league office names the series manager", async () => {
      const access = `admin-series-access-${seriesId}`;
      await office.getByTestId(`${access}-open`).click();
      await office.getByTestId(`${access}-email`).fill(managerEmail);
      await office.getByTestId(`${access}-relation-manager`).check();
      await office.getByTestId(`${access}-add`).click();
      await expect(office.getByTestId(`${access}-list`)).toContainText(managerEmail);

      // The series is in their switcher, and no other.
      await manager.goto("/me");
      await openSwitcher(manager);
      await expect(manager.getByTestId(`workspace-switcher-series-${seriesId}`)).toBeVisible();
      const theirs = (await (
        await manager.request.get("/api/admin/series", { headers: await tokenOf(manager) })
      ).json()) as { items: { id: number }[] };
      expect(theirs.items.map((s) => s.id)).toEqual([seriesId]);
    });

    await step("J-4.3", "the series manager sets the dates and the clubs", async () => {
      await manager.getByTestId(`workspace-switcher-series-${seriesId}`).click();
      await expect(manager).toHaveURL(new RegExp(`/me/series/${seriesId}`));

      await openSection(manager, "series", "dates");
      const dates = manager.locator(`[data-testid$="-starts-on"]`);
      const id = (await dates.getAttribute("data-testid"))!.replace(/-starts-on$/, "");
      await manager.getByTestId(`${id}-starts-on`).fill(`${YEAR}-06-01`);
      await manager.getByTestId(`${id}-ends-on`).fill(`${YEAR}-09-30`);
      await manager.getByTestId(`${id}-save`).click();
      await expect(manager.getByTestId(`${id}-message-success`)).toBeVisible();

      await openSection(manager, "series", "registrations");
      const selector = `admin-series-edit-clubs-${seriesId}`;
      for (const club of clubs) {
        await manager.getByTestId(`${selector}-filter-input`).fill(club.name);
        await manager.getByTestId(`${selector}-available-${club.id}`).click();
        await expect(manager.getByTestId(`${selector}-selected-${club.id}`)).toBeVisible();
      }
      await manager.getByTestId(`admin-series-save-clubs-button-${seriesId}`).click();
      await expect(manager.getByTestId(`admin-series-save-clubs-message-${seriesId}-success`)).toBeVisible();

      // Creating another series stays the league office's.
      const refused = await manager.request.post("/api/admin/series", {
        headers: await tokenOf(manager),
        data: { name: `Own Cup ${stamp}`, year: YEAR },
      });
      expect(refused.status()).toBe(403);
    });

    await step("J-4.7", "the series manager publishes the series", async () => {
      await manager.goto(`/me/series/${seriesId}`);
      await openSection(manager, "series", "dates");
      await manager.getByTestId(`admin-series-publish-button-${seriesId}`).click();
      await expect(manager.getByTestId(`admin-series-publication-${seriesId}`)).toHaveText(/public/i);
    });

    await step("J-4.6", "the series manager creates the first matchday, hosted by a club", async () => {
      await openSection(manager, "series", "events");
      await manager.getByTestId("me-series-new-event").click();
      await expect(manager).toHaveURL(/\/me\/event\/new$/);
      await expect(manager.getByTestId("admin-events-catalog-select")).toBeVisible();
      await manager.getByTestId("admin-events-title-input").fill(`${SERIES} — Act 1`);
      await manager.getByTestId("admin-events-starts-input").fill(`${YEAR}-06-13`);
      await manager.getByTestId("admin-events-series-select").selectOption(String(seriesId));
      await manager.getByTestId("admin-events-host-select").selectOption(String(clubs[0]!.id));
      await manager.getByTestId("admin-events-create-button").click();
      await expect(manager.getByTestId("admin-events-steps-2")).toHaveAttribute("data-state", "current");
      // The series' clubs are its entries.
      for (const club of clubs) {
        await expect(manager.getByTestId(`admin-events-clubs-selected-${club.id}`)).toBeVisible();
      }
    });

    await step("J-4.8", "a visitor finds the series of the year and opens its table", async () => {
      const visitor = await context(browser, baseURL!);
      // Listed for its year — the public site has no list of series in no league to click
      // through (`/series` leads home), so the year's list is read where the site serves it.
      const listed = (await (await visitor.request.get("/api/series", { params: { year: YEAR } })).json()) as { id: number }[];
      expect(listed.map((s) => s.id)).toContain(seriesId);
      await visitor.goto(`/series/${seriesId}`);
      await expect(visitor.getByTestId("layout-breadcrumb")).toContainText(SERIES);
      await expect(visitor.getByTestId("standings-results-section")).toBeVisible();
      await visitor.context().close();
    });

    await office.context().close();
    await manager.context().close();
  });
}, { staging: true });
