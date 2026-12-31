import type { Page } from "@playwright/test";

import { describeJourney, expect, step, test } from "./fixtures";
import { openSection, openSwitcher } from "./layout";
import { codeFor, freshAddress, mailMark } from "./mailbox";
import { officeSession } from "./staging-helpers";
import { browserWith, clubWithOfficials } from "./staging-people";

/** Journey J-3 (`docs/journeys/member.md`): a sailor joins their club — the person
 * registers in the browser with name, email and date of birth, redeems the code read from
 * Mailpit (`e2e/mailbox.ts`), the club's admin (the board) adds them by email, they find
 * the club and its roster, the club's team manager sees the date of birth, and the member
 * corrects their own record. Each actor in a browser of their own.
 *
 * Needs nothing of `/api/dev`, so it is walked on staging as well (`@staging`): the club
 * is one of its own, made by the league office (`LEAGUE_OFFICE`) with its admin and team
 * manager, both new people signed in by mail and granted their club relation, the
 * agreement accepted (`e2e/staging-people.ts`); everyone is new each run.
 *
 * The branches (too early, invited, password, leaves) replace or follow the main path;
 * `api/tests/stories/test_journey_member.py` and `test_invitation.py` walk them. */

const stamp = Date.now().toString(36).slice(-5).toUpperCase();
const PERSON = { first: "Svea", last: `Segler-${stamp}` }; // one word: registration splits the name at its last space
const CORRECTED_LAST = `Seglerin-${stamp}`;
const BORN = "1995-04-12";
const BORN_OWN = "1995-05-01";

/** The club's people, searched for `q` — one row, whose person id it answers. */
async function findInRoster(page: Page, clubId: number, q: string): Promise<{ row: ReturnType<Page["locator"]>; personId: number }> {
  await page.goto(`/me/club/${clubId}/people`);
  await expect(page.getByTestId("workspace-content-club-people")).toBeVisible();
  await page.getByTestId("my-club-people-search-input").fill(q);
  const row = page.locator('[data-testid^="my-club-people-row-"]');
  await expect(row).toHaveCount(1);
  const personId = Number((await row.getAttribute("data-testid"))!.replace("my-club-people-row-", ""));
  return { row, personId };
}

describeJourney("J-3: a sailor joins their club", () => {
  test("from no account to a member who corrects their own record", async ({ browser, baseURL, page, request }) => {
    test.setTimeout(180_000);
    const officials = await clubWithOfficials(request, (await officeSession(request)).headers, stamp);
    const clubId = officials.club.id;
    const email = freshAddress("journey-sailor");
    const board = await browserWith(browser, baseURL!, officials.board.token);
    const teams = await browserWith(browser, baseURL!, officials.teams.token);

    // The person, in the test's own browser: no account yet.
    const before = await mailMark(page.request, email);
    await step("J-3.2", "the person registers with name, email and date of birth", async () => {
      await page.goto("/account");
      await page.getByTestId("account-signin-tab-register").click();
      await page.getByTestId("account-signin-first-name-input").fill(PERSON.first);
      await page.getByTestId("account-signin-last-name-input").fill(PERSON.last);
      await page.getByTestId("account-signin-birth-date-input").fill(BORN);
      await page.getByTestId("account-signin-email-input").fill(email);
      await page.getByTestId("account-signin-send-code-button").click();
      await expect(page.getByTestId("account-signin-code-form")).toBeVisible();
    });

    await step("J-3.3", "the person redeems the code from the email", async () => {
      await page.getByTestId("account-signin-code-input").fill(await codeFor(page.request, email, before));
      await page.getByTestId("account-signin-verify-button").click();
      await expect(page.getByTestId("account-signin-card")).toHaveCount(0);
      // Signed in, with no club yet.
      await page.goto("/me");
      await expect(page.getByTestId("me-overview")).toBeVisible();
      await openSwitcher(page);
      await expect(page.getByTestId(`workspace-switcher-club-${clubId}`)).toHaveCount(0);
    });

    await step("J-3.5", "the club admin adds the person as a member, by email", async () => {
      const panel = `my-club-access-${clubId}`;
      await board.goto(`/me/club/${clubId}/people`);
      await expect(board.getByTestId("workspace-content-club-people")).toBeVisible();
      await board.getByTestId(`${panel}-open`).click();
      await board.getByTestId(`${panel}-mode-email`).check();
      await board.getByTestId(`${panel}-email`).fill(email);
      await expect(board.getByTestId(`${panel}-relation-member`)).toBeChecked();
      await board.getByTestId(`${panel}-add`).click();
      await expect(board.getByTestId(`${panel}-dialog`)).toHaveCount(0);
      // A member at once — they are in no other club, so nothing waits for acceptance.
      const { row } = await findInRoster(board, clubId, PERSON.last);
      await expect(row.locator('[data-testid^="my-club-member-relation-"][data-testid$="-member"]')).toBeVisible();
    });

    await step("J-3.6", "the member opens my space — the club is there, a member", async () => {
      await page.goto("/me");
      await openSwitcher(page);
      const entry = page.getByTestId(`workspace-switcher-club-${clubId}`);
      await expect(entry).toBeVisible();
      await expect(page.getByTestId(`workspace-switcher-club-${clubId}-relations-member`)).toBeVisible();
      await entry.click();
      await expect(page).toHaveURL(new RegExp(`/me/club/${clubId}`));
      // The person record carries the date given at registration.
      await page.goto("/me/profile/account");
      await expect(page.getByTestId("account-profile-birth-date-input")).toHaveValue(BORN);
    });

    const personId = await step("J-3.7", "the member opens the club's roster — names, no addresses", async () => {
      await page.goto(`/me/club/${clubId}`);
      await openSection(page, "club", "people");
      await page.getByTestId("my-club-people-search-input").fill(PERSON.last);
      const row = page.locator('[data-testid^="my-club-people-row-"]');
      await expect(row).toHaveCount(1);
      await expect(row).toContainText(`${PERSON.first} ${PERSON.last}`);
      await expect(page.getByTestId("my-club-people-table")).not.toContainText(email);
      const id = Number((await row.getAttribute("data-testid"))!.replace("my-club-people-row-", ""));
      // The club's admin is on it too, by name, without the address.
      await page.getByTestId("my-club-people-search-input").fill("");
      await expect(page.locator('[data-testid^="my-club-people-row-"]').nth(1)).toBeVisible();
      await expect(page.getByTestId("my-club-people-table")).not.toContainText("@");
      // A member, not an organizer: no *＋ Person*, no dates of birth to set.
      await expect(page.getByTestId(`my-club-access-${clubId}-open`)).toHaveCount(0);
      return id;
    });

    // J-3.8 is retired: the date of birth is the person's own to change (Story V-4,
    // 2026-12-01). The team manager sees it in the roster, read-only.
    {
      const { row } = await findInRoster(teams, clubId, PERSON.last);
      await expect(row).toContainText(BORN);
      await expect(row.locator('input[data-testid^="my-club-sailor-birth-date-"]')).toHaveCount(0);
    }

    await step("J-3.9", "the member corrects their own name and date of birth", async () => {
      await page.goto("/me/profile/account");
      const birth = page.getByTestId("account-profile-birth-date-input");
      await expect(birth).toHaveValue(BORN);
      await page.getByTestId("account-profile-last-name-input").fill(CORRECTED_LAST);
      await birth.fill(BORN_OWN);
      const saved = page.waitForResponse((r) => r.request().method() === "PATCH" && new URL(r.url()).pathname === "/api/people/me");
      await page.getByTestId("account-profile-save-button").click();
      expect((await saved).status()).toBe(200);
      await page.reload();
      await expect(page.getByTestId("account-profile-last-name-input")).toHaveValue(CORRECTED_LAST);
      await expect(page.getByTestId("account-profile-birth-date-input")).toHaveValue(BORN_OWN);
      // The club sees the corrected record.
      const { row } = await findInRoster(teams, clubId, CORRECTED_LAST);
      await expect(row).toContainText(`${PERSON.first} ${CORRECTED_LAST}`);
      await expect(row).toContainText(BORN_OWN);
    });

    await board.context().close();
    await teams.context().close();
  });
},
  { staging: true },
);
