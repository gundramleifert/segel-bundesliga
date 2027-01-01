import type { Browser, Page } from "@playwright/test";

import { describeJourney, expect, siteNow, step, test } from "./fixtures";
import { openSection, openSwitcher } from "./layout";
import { freshAddress, signInByMail } from "./mailbox";
import { officeSession, useToken } from "./staging-helpers";

/** Journey J-2 (`docs/journeys/club.md`): a new club gets going and runs itself — the
 * league office sets it up once and makes its first person the admin; the admin keeps the
 * crest and names the team manager; the team manager applies for a series; the league
 * office accepts, and from then on a visitor finds the club.
 *
 * Four people, four browsers: the league office (`LEAGUE_OFFICE`, by mail), the
 * club's admin and its team manager (each registered on their own beforehand — the
 * journey's starting point, Story Z-4 — by the code from Mailpit, `e2e/mailbox.ts`), and a
 * visitor, signed in as nobody. The one thing made through the API is the published series
 * of this year the club applies for, the other half of the starting point: a fresh one per
 * run, so the stack's reused database never offers a series the club is already in.
 *
 * Needs nothing of `/api/dev`: everyone signs in with the code the site mails (`e2e/mailbox.ts`;
 * the league office once per walk, `officeSession`), and everything it touches it makes
 * itself, under fresh names — so it is walked on staging as well (`scripts/staging-journeys.sh`,
 * tag `@staging`). */

const PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==",
  "base64",
);

async function browserOf(browser: Browser, baseURL: string, signInAs: (page: Page) => Promise<void>): Promise<Page> {
  const page = await (await browser.newContext({ baseURL })).newPage();
  await signInAs(page);
  return page;
}

describeJourney("J-2: a new club gets going and runs itself", () => {
  test("from nothing to a club listed in public, run by its own people", async ({ browser, baseURL, page, request }) => {
    test.setTimeout(180_000);
    // Fresh per test, not per module: both projects walk it against the same database.
    const stamp = (Date.now().toString(36).slice(-4) + Math.floor(Math.random() * 1296).toString(36)).toUpperCase();
    const CLUB = { name: `Segelclub Neustart ${stamp}`, short: `SCN${stamp}`, city: "Plön" };
    const adminEmail = freshAddress("journey-chair");
    const managerEmail = freshAddress("journey-sport");
    const year = siteNow().getFullYear();

    // The starting point: a published series of this year, and both people registered.
    const league = await officeSession(request);
    const created = await request.post("/api/admin/series", {
      headers: league.headers,
      data: { name: `Journey-Serie ${stamp}`, year, starts_on: `${year}-05-01`, published: true },
    });
    expect(created.ok(), await created.text()).toBeTruthy();
    const series = (await created.json()) as { id: number; name: string };
    const office = await browserOf(browser, baseURL!, (p) => useToken(p, league.token));
    const chair = await browserOf(browser, baseURL!, (p) => signInByMail(p, adminEmail, `Clara Chair ${stamp}`));
    const sport = await browserOf(browser, baseURL!, (p) => signInByMail(p, managerEmail, `Sam Sport ${stamp}`));
    const visitor = page;

    const clubId = await step("J-2.1", "the league office creates the club — name, abbreviation, city", async () => {
      await office.goto("/office/clubs");
      await office.getByTestId("admin-clubs-new-button").click();
      await office.getByTestId("admin-clubs-name-input").fill(CLUB.name);
      await office.getByTestId("admin-clubs-short-name-input").fill(CLUB.short);
      await office.getByTestId("admin-clubs-city-input").fill(CLUB.city);
      const answer = office.waitForResponse((r) => r.request().method() === "POST" && new URL(r.url()).pathname.endsWith("/clubs"));
      await office.getByTestId("admin-clubs-create-button").click();
      const response = await answer;
      expect(response.status(), await response.text()).toBe(201);
      await expect(office.getByTestId("admin-clubs-create-message-success")).toContainText(CLUB.name);
      const club = (await response.json()) as { id: number; slug: string };
      // Its address is made from the abbreviation.
      expect(club.slug).toBe(CLUB.short.toLowerCase());
      return club.id;
    });

    const notListed = async () => {
      await visitor.goto("/clubs");
      await visitor.getByTestId("clubs-search-input").fill(CLUB.name);
      await expect(visitor.getByTestId("clubs-no-matches")).toBeVisible();
      await expect(visitor.getByTestId(`club-card-${clubId}`)).toHaveCount(0);
    };

    await step("J-2.2", "a visitor looks for it in the club list — not listed, it competes nowhere yet", notListed);

    await step("J-2.3", "the league office makes the first person's account the club's admin", async () => {
      await office.goto("/office");
      await openSection(office, "office", "accounts");
      await office.getByTestId("admin-accounts-search-input").fill(adminEmail);
      const add = office.locator('[data-testid^="admin-accounts-tuple-add-"]');
      await expect(add).toHaveCount(1);
      const userId = (await add.getAttribute("data-testid"))!.replace("admin-accounts-tuple-add-", "");
      await add.click();
      await office.getByTestId(`admin-accounts-tuple-type-${userId}`).selectOption("club");
      await office.getByTestId(`admin-accounts-tuple-relation-${userId}`).selectOption("admin");
      await office.getByTestId(`admin-accounts-tuple-object-${userId}-search`).fill(CLUB.name);
      await office.getByTestId(`admin-accounts-tuple-object-${userId}`).selectOption(String(clubId));
      await office.getByTestId(`admin-accounts-tuple-submit-${userId}`).click();
      await expect(office.getByTestId(`admin-accounts-tuples-${userId}`)).toContainText(CLUB.name);
    });

    await step("J-2.4", "the club admin opens my space — the club is there, marked admin", async () => {
      await chair.goto("/me");
      await openSwitcher(chair);
      await expect(chair.getByTestId(`workspace-switcher-club-${clubId}-relations-admin`)).toBeVisible();
      await chair.getByTestId(`workspace-switcher-club-${clubId}`).click();
      await expect(chair).toHaveURL(new RegExp(`/me/club/${clubId}`));
    });

    await step("J-2.11", "the club admin accepts the data processing agreement", async () => {
      await openSection(chair, "club", "people");
      await expect(chair.getByTestId("club-dpa-text")).toBeVisible();
      await chair.getByTestId("club-dpa-authorized").check();
      await chair.getByTestId("club-dpa-accept").click();
      await expect(chair.getByTestId("club-dpa-accepted")).toBeVisible();
    });

    await step("J-2.5", "the club admin uploads the crest", async () => {
      // My space's club page leads to the public page, where the crest is kept.
      await openSection(chair, "club", "club-page");
      await chair.getByTestId(`my-club-page-${clubId}-open`).click();
      await expect(chair.getByTestId(`club-crest-${clubId}`)).toHaveCount(0);
      await chair.getByTestId(`club-crest-input-${clubId}`).setInputFiles({
        name: "stander.png",
        mimeType: "image/png",
        buffer: PNG,
      });
      const crest = chair.getByTestId(`club-crest-${clubId}`);
      await expect(crest).toBeVisible();
      await expect(crest).toHaveAttribute("src", new RegExp(`/api/clubs/${clubId}/logo\\?v=`));
      await chair.goto(`/me/club/${clubId}`); // back to the club's space for the next steps
    });

    await step("J-2.6", "the only admin tries to step down — refused, the club keeps its admin", async () => {
      await openSection(chair, "club", "people");
      await chair.getByTestId("my-club-people-search-input").fill(adminEmail);
      const own = chair.locator('[data-testid^="my-club-member-relation-"][data-testid$="-admin"]');
      await expect(own).toHaveCount(1);
      await chair.locator('[data-testid^="my-club-member-actions-"]').click();
      await chair.locator('[data-testid^="my-club-member-revoke-admin-"]').click();
      await expect(chair.locator('[data-testid^="my-club-member-error-"]')).toContainText("At least one admin must remain");
      await expect(own).toHaveCount(1);
    });

    await step("J-2.7", "the club admin names the team manager, by email", async () => {
      await chair.getByTestId(`my-club-access-${clubId}-open`).click();
      await chair.getByTestId(`my-club-access-${clubId}-mode-email`).check();
      await chair.getByTestId(`my-club-access-${clubId}-email`).fill(managerEmail);
      await chair.getByTestId(`my-club-access-${clubId}-relation-manager`).check();
      // A club's manager is always its member (A-8): for someone outside the club the role
      // is an invitation, held once accepted (REVIEW_2027-01 B.1).
      const member = chair.getByTestId(`my-club-access-${clubId}-relation-member`);
      await expect(member).toBeChecked();
      await expect(member).toBeDisabled();
      await chair.getByTestId(`my-club-access-${clubId}-add`).click();
      await expect(chair.getByTestId(`my-club-access-${clubId}-invited`)).toBeVisible();
      // The team manager accepts in My clubs: a member now, holding the role.
      await sport.goto("/me/profile/clubs");
      await sport.getByTestId(`me-club-accept-${clubId}`).click();
      await expect(sport.getByTestId(`me-club-leave-${clubId}`)).toBeVisible();
      await chair.goto(`/me/club/${clubId}/people`);
      await chair.getByTestId("my-club-people-search-input").fill(managerEmail);
      await expect(chair.locator('[data-testid^="my-club-member-relation-"][data-testid$="-manager"]')).toHaveCount(1);
      await expect(chair.locator('[data-testid^="my-club-member-relation-"][data-testid$="-member"]')).toHaveCount(1);
    });

    await step("J-2.8", "the team manager applies for the series — waiting, still not public", async () => {
      // Accepted in J-2.7: the club is in the team manager's switcher.
      await sport.goto("/me");
      await openSwitcher(sport);
      await expect(sport.getByTestId(`workspace-switcher-club-${clubId}-relations-manager`)).toBeVisible();
      await sport.getByTestId(`workspace-switcher-club-${clubId}`).click();
      await openSection(sport, "club", "squads");
      await sport.getByTestId(`my-club-apply-series-${clubId}`).selectOption({ label: series.name });
      await sport.getByTestId(`my-club-apply-${clubId}`).click();
      const applications = sport.getByTestId(`my-club-applications-${clubId}`);
      await expect(applications.locator('[data-testid^="my-club-application-"][data-testid$="-status"]')).toHaveText(/waiting/i);
      await notListed();
    });

    await step("J-2.9", "the league office accepts the application", async () => {
      await office.goto(`/me/series/${series.id}`);
      await openSection(office, "series", "registrations");
      const row = office.getByTestId(`me-series-applications-${series.id}`).locator("li").filter({ hasText: CLUB.name });
      await expect(row).toHaveCount(1);
      await row.locator('[data-testid$="-accept"]').click();
      await expect(row).toHaveCount(0);
      await expect(office.getByTestId(`me-series-clubs-${series.id}`)).toContainText(CLUB.name);
    });

    await step("J-2.10", "a visitor finds the club in the list and opens its page — it shows the series", async () => {
      // Someone who has not looked before: a guest's browser keeps the club list it was
      // given for 30 s and may show it a minute longer (`app/http_cache.py`, REVIEW_2027-01
      // L.7), so the visitor of J-2.8, who was told "no match" moments ago, is told so
      // again. On the stack's clock this went unseen (docs/gotchas).
      const newcomer = await browserOf(browser, baseURL!, async () => {});
      await newcomer.goto("/clubs");
      await newcomer.getByTestId("clubs-search-input").fill(CLUB.name);
      await newcomer.getByTestId(`club-card-${clubId}`).click();
      await expect(newcomer).toHaveURL(new RegExp(`/clubs/${clubId}$`));
      await expect(newcomer.getByTestId("club-title")).toHaveText(CLUB.name);
      // Info names the series it sails in; Competition carries its acts (Story B-11).
      await expect(newcomer.getByTestId("club-glance-series")).toContainText(series.name);
      await newcomer.getByTestId("club-competition-tab").click();
      await expect(newcomer.getByTestId("club-teams-section")).toContainText(series.name);
      await newcomer.context().close();
    });

    for (const p of [office, chair, sport]) await p.context().close();
  });
}, { staging: true });
