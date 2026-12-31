import type { Browser, Page } from "@playwright/test";

import { describeJourney, expect, step, test } from "./fixtures";
import { openSection } from "./layout";
import { acceptConfidentialityIfAsked, codeFor, freshAddress, LEAGUE_OFFICE, mailMark, tokenByMail } from "./mailbox";

/** Journey J-11 (`docs/journeys/onboarding.md`): a club from nothing to its first member —
 * the league office creates it, the person who will run it registers herself, is made its
 * admin, accepts the DPA and takes in the first member.
 *
 * Needs nothing of `/api/dev`: everyone signs in with the code the site mails, read from
 * Mailpit (`e2e/mailbox.ts`), and everything it touches it makes itself, under fresh names.
 * So it is walked on staging as well (`scripts/staging-journeys.sh`, tag `@staging`). */

const stamp = Date.now().toString(36).slice(-5).toUpperCase();
const CLUB = { name: `Journey-Segelclub ${stamp}`, short: `JSC${stamp}`, city: "Kiel" };
const ADMIN_NAME = `Jana Journey ${stamp}`;
const MEMBER = { first: "Mika", last: `Mitglied ${stamp}` };

async function signedIn(browser: Browser, baseURL: string, email: string): Promise<Page> {
  const page = await (await browser.newContext({ baseURL })).newPage();
  // As signInByMail does — the token from the mailed code, put where the app reads it —
  // and the league office accepts the confidentiality undertaking when asked (A-18).
  const token = await tokenByMail(page.request, email);
  await acceptConfidentialityIfAsked(page.request, token);
  await page.addInitScript(([key, value]) => window.localStorage.setItem(key, value), ["sbl.token", token]);
  return page;
}

describeJourney("J-11: a new club is onboarded", () => {
    test("from nothing to the club's first member, added by its own admin", async ({ browser, baseURL, page }) => {
      test.setTimeout(180_000);
      const office = await signedIn(browser, baseURL!, LEAGUE_OFFICE);
      const email = freshAddress("journey-admin");

      const clubId = await step("J-11.1", "the league office creates the club", async () => {
        await office.goto("/office/clubs");
        await office.getByTestId("admin-clubs-new-button").click();
        await office.getByTestId("admin-clubs-name-input").fill(CLUB.name);
        await office.getByTestId("admin-clubs-short-name-input").fill(CLUB.short);
        await office.getByTestId("admin-clubs-city-input").fill(CLUB.city);
        const created = office.waitForResponse((r) => r.request().method() === "POST" && new URL(r.url()).pathname.endsWith("/clubs"));
        await office.getByTestId("admin-clubs-create-button").click();
        const response = await created;
        expect(response.status(), await response.text()).toBe(201);
        await expect(office.getByTestId("admin-clubs-create-message-success")).toContainText(CLUB.name);
        return ((await response.json()) as { id: number }).id;
      });

      // The person, in a browser of her own: no account yet.
      const before = await mailMark(page.request, email);
      await step("J-11.2", "the person registers with name and email", async () => {
        await page.goto("/account");
        await page.getByTestId("account-signin-tab-register").click();
        await page.getByTestId("account-signin-first-name-input").fill("Jana");
        await page.getByTestId("account-signin-last-name-input").fill(ADMIN_NAME.replace(/^Jana /, ""));
        await page.getByTestId("account-signin-birth-date-input").fill("1988-06-14");
        await page.getByTestId("account-signin-email-input").fill(email);
        await page.getByTestId("account-signin-send-code-button").click();
        await expect(page.getByTestId("account-signin-code-form")).toBeVisible();
      });

      await step("J-11.3", "the person redeems the code from the email", async () => {
        await page.getByTestId("account-signin-code-input").fill(await codeFor(page.request, email, before));
        await page.getByTestId("account-signin-verify-button").click();
        await expect(page.getByTestId("account-signin-card")).toHaveCount(0);
        await page.goto("/me");
        await expect(page.getByTestId("me-overview")).toBeVisible();
        await page.getByTestId("workspace-switcher").click();
        await expect(page.getByTestId("workspace-switcher-panel")).toBeVisible();
        await expect(page.getByTestId(`workspace-switcher-club-${clubId}`)).toHaveCount(0);
      });

      await step("J-11.4", "Access: the league office makes the person the club's admin", async () => {
        await office.goto("/office");
        await openSection(office, "office", "accounts");
        await office.getByTestId("admin-accounts-search-input").fill(email);
        const row = office.locator('[data-testid^="admin-accounts-tuple-add-"]');
        await expect(row).toHaveCount(1);
        const userId = (await row.getAttribute("data-testid"))!.replace("admin-accounts-tuple-add-", "");
        await row.click();
        await office.getByTestId(`admin-accounts-tuple-type-${userId}`).selectOption("club");
        await office.getByTestId(`admin-accounts-tuple-relation-${userId}`).selectOption("admin");
        await office.getByTestId(`admin-accounts-tuple-object-${userId}-search`).fill(CLUB.name);
        await office.getByTestId(`admin-accounts-tuple-object-${userId}`).selectOption(String(clubId));
        await office.getByTestId(`admin-accounts-tuple-submit-${userId}`).click();
        await expect(office.getByTestId(`admin-accounts-tuples-${userId}`)).toContainText(CLUB.name);
      });

      await step("J-11.5", "the club admin opens my space — the club is there, no new sign-in", async () => {
        await page.goto("/me");
        await page.getByTestId("workspace-switcher").click();
        await page.getByTestId(`workspace-switcher-club-${clubId}`).click();
        await expect(page).toHaveURL(new RegExp(`/me/club/${clubId}`));
      });

      await step("J-11.6", "the club admin accepts the data processing agreement", async () => {
        await openSection(page, "club", "people");
        await expect(page.getByTestId("club-dpa-text")).toBeVisible();
        await page.getByTestId("club-dpa-authorized").check();
        await page.getByTestId("club-dpa-accept").click();
        await expect(page.getByTestId("club-dpa-accepted")).toBeVisible();
      });

      await step("J-11.7", "the club admin adds the club's first member, a new person", async () => {
        await page.getByTestId(`my-club-access-${clubId}-open`).click();
        await page.getByTestId(`my-club-access-${clubId}-mode-new`).check();
        await page.getByTestId("my-club-people-new-first-name").fill(MEMBER.first);
        await page.getByTestId("my-club-people-new-last-name").fill(MEMBER.last);
        await page.getByTestId("my-club-people-new-email").fill(freshAddress("journey-member"));
        await page.getByTestId("my-club-people-new-create").click();
        await expect(page.getByTestId("my-club-people")).toContainText(`${MEMBER.first} ${MEMBER.last}`);
      });
      await office.context().close();
    });
  },
  { staging: true },
);
