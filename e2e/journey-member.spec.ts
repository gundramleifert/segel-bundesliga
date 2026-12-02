import type { Browser, Page } from "@playwright/test";

import { describeJourney, expect, step, test } from "./fixtures";
import { openSection, openSwitcher } from "./layout";
import { codeFor, freshAddress } from "./mailbox";
import { bearer, managedClub, signIn } from "./session";

/** Journey J-3 (`docs/journeys/member.md`): a sailor joins their club — the person
 * registers in the browser with name, email and date of birth, redeems the code read from
 * Mailpit (`e2e/mailbox.ts`), ASVW's admin (`board@`) adds them by email, they find the
 * club and its roster, ASVW's team manager (`teams@`) corrects the date of birth, and the
 * member corrects their own record. Each actor in a browser of their own; the person is
 * new each run (a fresh address and name), since the stack's database is reused.
 *
 * The branches (too early, invited, password, leaves) replace or follow the main path;
 * `api/tests/stories/test_journey_member.py` and `test_invitation.py` walk them. */

const stamp = Date.now().toString(36).slice(-5).toUpperCase();
const PERSON = { first: "Svea", last: `Segler-${stamp}` }; // one word: registration splits the name at its last space
const CORRECTED_LAST = `Seglerin-${stamp}`;
const BORN = "1995-04-12";
const BORN_CORRECTED = "1995-04-21";
const BORN_OWN = "1995-05-01";
const BOARD = "board@asvw.example.com";
const TEAMS = "teams@asvw.example.com";

async function signedIn(browser: Browser, baseURL: string, email: string): Promise<Page> {
  const page = await (await browser.newContext({ baseURL })).newPage();
  await signIn(page, email);
  return page;
}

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
    const clubId = await managedClub(request, TEAMS);
    const email = freshAddress("journey-sailor");
    const board = await signedIn(browser, baseURL!, BOARD);
    const teams = await signedIn(browser, baseURL!, TEAMS);

    // The person, in the test's own browser: no account yet.
    const since = new Date(Date.now() - 1000);
    await step("J-3.2", "the person registers with name, email and date of birth", async () => {
      await page.goto("/account");
      await page.getByTestId("account-signin-tab-register").click();
      await page.getByTestId("account-signin-name-input").fill(`${PERSON.first} ${PERSON.last}`);
      await page.getByTestId("account-signin-birth-date-input").fill(BORN);
      await page.getByTestId("account-signin-email-input").fill(email);
      await page.getByTestId("account-signin-send-code-button").click();
      await expect(page.getByTestId("account-signin-code-form")).toBeVisible();
    });

    await step("J-3.3", "the person redeems the code from the email", async () => {
      await page.getByTestId("account-signin-code-input").fill(await codeFor(page.request, email, since));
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

    await step("J-3.8", "the team manager corrects the date of birth on the person record", async () => {
      const { row } = await findInRoster(teams, clubId, PERSON.last);
      await expect(row).toContainText(BORN);
      // MISSING IN THE UI: the roster sets a date of birth only where none is on file
      // (ClubPeople.tsx `BirthDate`) — one given at registration shows as plain text, and no
      // screen lets the team manager change it. Until there is one, the correction goes
      // through the route that screen would call, as the team manager.
      await expect(row.locator('[data-testid^="my-club-sailor-birth-date-"]')).toHaveCount(0);
      const changed = await teams.request.patch(`/api/admin/people/${personId}`, {
        headers: await bearer(request, TEAMS),
        data: { birth_date: BORN_CORRECTED },
      });
      expect(changed.status(), await changed.text()).toBe(200);
      const again = await findInRoster(teams, clubId, PERSON.last);
      await expect(again.row).toContainText(BORN_CORRECTED);
    });

    await step("J-3.9", "the member corrects their own name and date of birth", async () => {
      await page.goto("/me/profile/account");
      const birth = page.getByTestId("account-profile-birth-date-input");
      await expect(birth).toHaveValue(BORN_CORRECTED);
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
});
