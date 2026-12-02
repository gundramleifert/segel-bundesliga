import { readFileSync } from "node:fs";

import type { APIRequestContext, Browser, Page } from "@playwright/test";

import { describeJourney, expect, step, test } from "./fixtures";
import { openSection, openSwitcher } from "./layout";
import { bearer, signIn } from "./session";

/** Journey J-7 (`docs/journeys/money.md`): from a claim to the bank — the main path, paid
 * through a SEPA file. The host club's admin names the treasurer and the day's helper;
 * the treasurer saves the club's account; the helper saves theirs, files a hotel claim on
 * the event with its invoice and submits it; the treasurer finds it, approves it, makes a
 * payment run, downloads the SEPA file and marks the run booked — and the helper's claim
 * reads paid. Three people, three browsers; the branches (rejected, own claim, GiroCode,
 * returned) are walked by `api/tests/stories/test_journey_money.py`.
 *
 * The starting point is made through the API under fresh names, so a rerun on the same
 * stack starts from nothing: a club of its own with its admin (who has accepted the data
 * processing agreement, Story V-17), an event the club hosts — standalone and unpublished,
 * so no public list other specs read changes — and two accounts that hold nothing yet,
 * the treasurer-to-be and the helper. J-7.17 (the file to the bank) happens offline.
 */

const ADMIN = "admin@sbl.example.com";
const CLUB_IBAN = "DE02120300000000202051";
const HELPER_IBAN = "DE89370400440532013000";
const PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==",
  "base64",
);

type Setting = { clubId: number; clubName: string; eventId: number; chair: string; treasurer: string; helper: string };

async function inBrowser(browser: Browser, baseURL: string, email: string): Promise<Page> {
  const page = await (await browser.newContext({ baseURL, acceptDownloads: true })).newPage();
  await signIn(page, email);
  return page;
}

describeJourney("J-7: from a claim to the bank", () => {
  test("a helper's hotel claim, decided by the treasurer, paid through one SEPA file", async ({ browser, baseURL, request }, testInfo) => {
    test.setTimeout(240_000);
    const stamp = `${testInfo.project.name}-${Date.now().toString(36)}${Math.floor(Math.random() * 1296).toString(36)}`;
    const the = await setUp(request, stamp);
    const chair = await inBrowser(browser, baseURL!, the.chair);
    const treasurer = await inBrowser(browser, baseURL!, the.treasurer);
    const helper = await inBrowser(browser, baseURL!, the.helper);
    const access = `my-club-access-${the.clubId}`;

    await step("J-7.1", "the club admin names the club's treasurer — a member, and its treasurer", async () => {
      await chair.goto(`/me/club/${the.clubId}`);
      await openSection(chair, "club", "people");
      await chair.getByTestId(`${access}-open`).click();
      // Someone with an account already, by email — not a new person.
      await chair.getByTestId(`${access}-mode-email`).check();
      await chair.getByTestId(`${access}-email`).fill(the.treasurer);
      // A club names its treasurer among its members: *Member* stays ticked.
      await expect(chair.getByTestId(`${access}-relation-member`)).toBeChecked();
      await chair.getByTestId(`${access}-relation-treasurer`).check();
      await chair.getByTestId(`${access}-add`).click();
      await expect(chair.getByTestId(`${access}-form`)).toHaveCount(0);
      await chair.getByTestId("my-club-people-search-input").fill(the.treasurer);
      await expect(chair.locator('[data-testid^="my-club-member-relation-"][data-testid$="-treasurer"]')).toHaveCount(1);
    });

    await step("J-7.2", "the treasurer saves the account the club pays from", async () => {
      await treasurer.goto("/me");
      await openSwitcher(treasurer);
      await expect(treasurer.getByTestId(`workspace-switcher-club-${the.clubId}-relations-treasurer`)).toBeVisible();
      await treasurer.getByTestId(`workspace-switcher-club-${the.clubId}`).click();
      await openSection(treasurer, "club", "bank-account");
      const account = `reimbursements-club-${the.clubId}-account`;
      await treasurer.getByTestId(`${account}-holder`).fill(the.clubName);
      await treasurer.getByTestId(`${account}-iban`).fill(CLUB_IBAN);
      const saved = treasurer.waitForResponse(
        (r) => r.request().method() === "PUT" && new URL(r.url()).pathname.endsWith(`/clubs/${the.clubId}/bank-account`),
      );
      await treasurer.getByTestId(`${account}-save`).click();
      expect((await saved).status()).toBe(200);
      // Saved and said so, and the form shows the stored account — the BIC read from the
      // IBAN. (Until 2026-12-02 the refetch re-mounted the form and the message was lost.)
      await expect(treasurer.getByTestId(`${account}-message-success`)).toBeVisible();
      await expect(treasurer.getByTestId(`${account}-bic`)).not.toHaveValue("");
      await expect(treasurer.getByTestId(`${account}-iban`)).toHaveValue(CLUB_IBAN);
    });

    await step("J-7.3", "the club admin names the helper on the event the club hosts", async () => {
      // The host club's admin is the event's admin: the club's *Hosting* leads there.
      await chair.goto(`/me/club/${the.clubId}`);
      await openSection(chair, "club", "hosting");
      await chair.getByTestId(`my-club-hosted-${the.eventId}-link`).click();
      await openSection(chair, "event", "people");
      const eventAccess = `me-event-access-${the.eventId}`;
      await chair.getByTestId(`${eventAccess}-open`).click();
      await chair.getByTestId(`${eventAccess}-email`).fill(the.helper);
      await chair.getByTestId(`${eventAccess}-relation-helper`).check();
      await chair.getByTestId(`${eventAccess}-add`).click();
      await expect(chair.getByTestId(`${eventAccess}-form`)).toHaveCount(0);
      await expect(chair.getByTestId(`${eventAccess}-list`)).toContainText(the.helper);
    });

    await step("J-7.4", "the helper saves their bank account", async () => {
      await helper.goto("/me/profile/bank");
      await helper.getByTestId("my-space-bank-holder").fill(`Rita Rib ${stamp}`);
      await helper.getByTestId("my-space-bank-iban").fill(HELPER_IBAN);
      await expect(helper.getByTestId("my-space-bank-delete")).toHaveCount(0);
      const saved = helper.waitForResponse(
        (r) => r.request().method() === "PUT" && new URL(r.url()).pathname.endsWith("/me/bank-account"),
      );
      await helper.getByTestId("my-space-bank-save").click();
      expect((await saved).status()).toBe(200);
      // Saved and said so, and the form shows the stored account — one that can be deleted.
      await expect(helper.getByTestId("my-space-bank-message-success")).toBeVisible();
      await expect(helper.getByTestId("my-space-bank-delete")).toBeVisible();
      await expect(helper.getByTestId("my-space-bank-bic")).not.toHaveValue("");
    });

    const title = `Act weekend ${stamp}`;
    const { claimId, itemId } = await step("J-7.5", "the helper starts a claim on the event — a hotel, two nights", async () => {
      await helper.goto("/me");
      await openSwitcher(helper);
      await expect(helper.getByTestId(`workspace-switcher-event-${the.eventId}-relations-helper`)).toBeVisible();
      await helper.getByTestId(`workspace-switcher-event-${the.eventId}`).click();
      await openSection(helper, "event", "my-claims");
      await helper.getByTestId("my-space-claim-title").fill(title);
      await helper.getByTestId("my-space-claim-create").click();
      const card = helper.getByTestId("my-space-claims-list").locator(":scope > li", { hasText: title });
      await expect(card).toHaveCount(1);
      const claimId = (await card.getAttribute("data-testid"))!.replace("my-space-claim-", "");
      const id = `my-space-claim-${claimId}`;
      await helper.getByTestId(`${id}-add-kind`).selectOption("accommodation");
      await helper.getByTestId(`${id}-add-date`).fill("2026-05-30");
      await helper.getByTestId(`${id}-add-until`).fill("2026-06-01");
      await helper.getByTestId(`${id}-add-description`).fill("Hotel, two nights");
      await helper.getByTestId(`${id}-add-amount`).fill("180,00");
      await helper.getByTestId(`${id}-add-submit`).click();
      const hotel = card.getByTestId(new RegExp(`^${id}-item-\\d+$`));
      await expect(hotel).toHaveCount(1);
      const itemId = (await hotel.getAttribute("data-testid"))!.replace(`${id}-item-`, "");
      await expect(helper.getByTestId(`${id}-item-amount-${itemId}`)).toContainText("180");
      // A hotel needs its invoice (the site's default policy): submitting now is refused.
      await helper.getByTestId(`${id}-submit`).click();
      await expect(helper.getByTestId(`${id}-message-error`)).toBeVisible();
      await expect(helper.getByTestId(`my-space-claim-status-${claimId}`)).toHaveAttribute("data-status", "draft");
      return { claimId, itemId };
    });
    const mine = `my-space-claim-${claimId}`;

    await step("J-7.6", "the helper attaches the hotel invoice to the item", async () => {
      await helper.getByTestId(`${mine}-item-receipt-${itemId}`).click();
      await helper.getByTestId(`${mine}-item-${itemId}-upload-file`).setInputFiles({
        name: "hotel.png",
        mimeType: "image/png",
        buffer: PNG,
      });
      await expect(helper.getByTestId(`${mine}-item-receipts-${itemId}`)).toContainText("hotel.png");
    });

    await step("J-7.7", "the helper submits the claim — the host club pays", async () => {
      await helper.getByTestId(`${mine}-submit`).click();
      await expect(helper.getByTestId(`my-space-claim-status-${claimId}`)).toHaveAttribute("data-status", "submitted");
      await expect(helper.getByTestId(`${mine}-detail`)).toContainText(the.clubName);
    });

    const pending = `reimbursements-claim-${claimId}`;
    await step("J-7.8", "the treasurer opens the claims waiting for them — the claim, to decide, with its receipt", async () => {
      await treasurer.goto("/me");
      await expect(treasurer.getByTestId(`me-todo-club-${the.clubId}-claims`)).toBeVisible();
      await treasurer.goto(`/me/club/${the.clubId}`);
      await openSection(treasurer, "club", "decide-claims");
      await expect(treasurer.getByTestId(pending)).toHaveAttribute("data-action", "decide");
      // The helper's account, copied onto the claim at submission.
      await expect(treasurer.getByTestId(`${pending}-payee`)).toContainText(HELPER_IBAN);
      const receipt = treasurer.locator(`[data-testid^="${pending}-receipt-open-"]`);
      await expect(receipt).toHaveText("hotel.png");
      const opened = treasurer.waitForResponse(
        (r) => r.request().method() === "GET" && /\/api\/claims\/\d+\/documents\/\d+$/.test(new URL(r.url()).pathname),
      );
      await receipt.click();
      expect((await opened).status()).toBe(200);
    });

    await step("J-7.12", "the treasurer approves the claim", async () => {
      await treasurer.getByTestId(`${pending}-approve`).click();
      await expect(treasurer.getByTestId(`${pending}-decide`)).toHaveCount(0);
      await expect(treasurer.getByTestId(pending)).toHaveAttribute("data-action", "pay");
      await expect(treasurer.getByTestId(`${pending}-status`)).toHaveAttribute("data-status", "approved");
    });

    const sepa = `reimbursements-club-${the.clubId}-sepa`;
    const runId = await step("J-7.15", "the treasurer makes a payment run of the approved claims", async () => {
      await openSection(treasurer, "club", "payment-runs");
      await expect(treasurer.getByTestId(`${sepa}-claim-${claimId}`)).toBeChecked();
      await expect(treasurer.getByTestId(`${sepa}-sum`)).toContainText("180");
      const made = treasurer.waitForResponse(
        (r) => r.request().method() === "POST" && new URL(r.url()).pathname.endsWith(`/clubs/${the.clubId}/payment-runs`),
      );
      // Making the run downloads its file at once; J-7.16 takes it again from the open run.
      const firstDownload = treasurer.waitForEvent("download");
      await treasurer.getByTestId(`${sepa}-create`).click();
      const response = await made;
      expect(response.status(), await response.text()).toBe(201);
      await firstDownload;
      const run = (await response.json()) as { id: number };
      await expect(treasurer.getByTestId(`reimbursements-run-${run.id}`)).toBeVisible();
      // Off the list to pay: the claim is in payment.
      await expect(treasurer.getByTestId(sepa)).toHaveCount(0);
      return run.id;
    });

    const openRun = `reimbursements-run-${runId}`;
    await step("J-7.16", "the treasurer downloads the SEPA file", async () => {
      const [download] = await Promise.all([
        treasurer.waitForEvent("download"),
        treasurer.getByTestId(`${openRun}-sepa`).click(),
      ]);
      expect(download.suggestedFilename()).toMatch(/^sepa-.*\.xml$/);
      const xml = readFileSync(await download.path(), "utf8");
      expect(xml).toContain("pain.001.001.09");
      // The club's account as debtor, the helper's as creditor, the claim in the line.
      expect(xml).toMatch(new RegExp(`<DbtrAcct>\\s*<Id>\\s*<IBAN>${CLUB_IBAN}</IBAN>`));
      expect(xml).toMatch(new RegExp(`<CdtrAcct>\\s*<Id>\\s*<IBAN>${HELPER_IBAN}</IBAN>`));
      expect(xml).toContain(`C-${claimId}`);
      expect(xml).toContain("<CtrlSum>180.00</CtrlSum>");
    });

    // J-7.17 is offline: the treasurer uploads the file to the club's online banking.

    await step("J-7.18", "the treasurer marks the run booked — the claim is paid", async () => {
      await treasurer.getByTestId(`${openRun}-settle`).click();
      await expect(treasurer.getByTestId(openRun)).toHaveCount(0);
      await expect(treasurer.getByTestId(`reimbursements-club-${the.clubId}-runs-empty`)).toBeVisible();
      await helper.reload();
      await expect(helper.getByTestId(`my-space-claim-status-${claimId}`)).toHaveAttribute("data-payment-state", "paid");
    });

    for (const p of [chair, treasurer, helper]) await p.context().close();
  });
});

/** The journey's starting point — not a step: a club with its admin, an event it hosts,
 *  and the treasurer-to-be and the helper with accounts that hold nothing. */
async function setUp(request: APIRequestContext, stamp: string): Promise<Setting> {
  const headers = await bearer(request, ADMIN);
  const tag = stamp.replace(/[^a-z0-9]/gi, "").slice(-6).toUpperCase();
  const clubName = `Segelclub Kasse ${tag}`;
  const club = await request.post("/api/admin/clubs", {
    headers,
    data: { name: clubName, short_name: `SK${tag}`, city: "Kiel" },
  });
  expect(club.status(), await club.text()).toBe(201);
  const clubId = ((await club.json()) as { id: number }).id;

  const slug = stamp.toLowerCase().replace(/[^a-z0-9-]/g, "-");
  const [chair, treasurer, helper] = ["chair", "purse", "rib"].map((who) => `j7-${who}-${slug}@example.com`) as [string, string, string];
  for (const [email, first] of [[chair, "Clara"], [treasurer, "Paula"], [helper, "Rita"]] as const) {
    const account = await request.post("/api/auth/users", {
      headers,
      data: { email, first_name: first, last_name: `Journey ${tag}` },
    });
    expect(account.status(), await account.text()).toBe(201);
  }
  const granted = await request.post("/api/auth/tuples", {
    headers,
    data: { user: chair, relation: "admin", object: `club:${clubId}` },
  });
  expect(granted.ok(), await granted.text()).toBeTruthy();

  // The club's admin has accepted the data processing agreement (V-17, journey J-2).
  const chairHeaders = await bearer(request, chair);
  const dpa = (await (await request.get(`/api/clubs/${clubId}/dpa`, { headers: chairHeaders })).json()) as { version: string };
  const accepted = await request.post(`/api/clubs/${clubId}/dpa`, {
    headers: chairHeaders,
    data: { version: dpa.version, authorized: true },
  });
  expect(accepted.ok(), await accepted.text()).toBeTruthy();

  const event = await request.post("/api/admin/events", {
    headers,
    data: { title: `J-7 regatta ${tag}`, starts_on: "2026-05-30", ends_on: "2026-06-01", host_club_id: clubId },
  });
  expect(event.ok(), await event.text()).toBeTruthy();
  const eventId = ((await event.json()) as { id: number }).id;
  return { clubId, clubName, eventId, chair, treasurer, helper };
}
