import type { APIRequestContext, Page } from "@playwright/test";

import { describeStory, expect, test } from "./fixtures";
import { expectNoSidewaysScroll } from "./layout";
import { bearer, devUsers, managedClub, signIn } from "./session";

/** Stories B-11, V-11 and V-3: the public club page in tabs, kept in place by its admin.
 *
 * `api/tests/stories/test_club_page.py::TestClubPageTabs` proves the placings and the
 * events beside the series; `test_club_page_edit.py` who may write the page. What a
 * browser adds: the tab lives in the address and survives a reload, the roster is there
 * for a member and absent for a guest, the pen appears for the club's admin only, and the
 * page fits a phone on every tab. */

test.describe.configure({ mode: "serial" });

const ADMIN = "admin@sbl.example.com";
const TEAM_MANAGER = "teams@asvw.example.com";

/** A 1×1 transparent PNG. */
const PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==";

async function asvwAdmin(request: APIRequestContext): Promise<string> {
  const admin = (await devUsers(request)).find(
    (u) => u.roles.includes("club_admin") && u.email.endsWith("@asvw.example.com"),
  );
  expect(admin, "the seed gives ASVW an admin").toBeTruthy();
  return admin!.email;
}

describeStory("B-11: as a visitor I find a club's page in tabs", () => {
  test("Info, Team and Competition — the tab in the address, the place computed", async (
    { page, request, season2 },
    testInfo,
  ) => {
    const clubId = await managedClub(request, TEAM_MANAGER);
    const team = season2.registrations[String(clubId)];

    await page.goto(`/clubs/${clubId}`);
    await expect(page.getByTestId("club-header")).toBeVisible();
    // No parameter is Info: the About card and the facts, the series it sails in.
    await expect(page.getByTestId("club-info-tab")).toHaveAttribute("aria-selected", "true");
    await expect(page.getByTestId("club-about")).toBeVisible();
    await expect(page.getByTestId(`club-glance-series-${season2.series}`)).toBeVisible();
    await expectNoSidewaysScroll(page, testInfo);

    // Team: the practice squad, public — and no roster for a guest, not even a hint.
    await page.getByTestId("club-team-tab").click();
    await expect(page).toHaveURL(/[?&]tab=team/);
    await expect(page.getByTestId(`club-squad-card-${team}`)).toBeVisible();
    await expect(page.getByTestId(`club-squad-row-${season2.squads[String(clubId)][0]}`)).toBeVisible();
    await expect(page.getByTestId("club-members-section")).toHaveCount(0);
    await expectNoSidewaysScroll(page, testInfo);

    // Competition: the series with the club's place, the final act with its place too.
    await page.getByTestId("club-competition-tab").click();
    await expect(page).toHaveURL(/[?&]tab=competition/);
    await expect(page.getByTestId(`club-team-card-${team}`)).toBeVisible();
    await expect(page.getByTestId(`club-team-rank-${team}`)).toBeVisible();
    await expect(page.getByTestId(`club-event-place-${season2.final}-0`)).toBeVisible();
    // The planned act has no place yet.
    await expect(page.getByTestId(`club-event-row-${season2.planned}`)).toBeVisible();
    await expect(page.getByTestId(`club-event-place-${season2.planned}-0`)).toHaveCount(0);
    await expectNoSidewaysScroll(page, testInfo);

    // A tab survives a reload: it is the address.
    await page.reload();
    await expect(page.getByTestId("club-competition-tab")).toHaveAttribute("aria-selected", "true");
    await expect(page.getByTestId(`club-team-card-${team}`)).toBeVisible();
  });

  test("a member of the club sees its roster on the Team tab", async ({ page, request }) => {
    const clubId = await managedClub(request, TEAM_MANAGER);
    await signIn(page, TEAM_MANAGER);
    await page.goto(`/clubs/${clubId}?tab=team`);
    await expect(page.getByTestId("club-members-section")).toBeVisible();
  });
});

describeStory("V-11: as a club admin I keep our club page where it is shown", () => {
  test("the admin edits the description in place; the team manager sees no pen", async ({ page, request }) => {
    const chair = await asvwAdmin(request);
    const clubId = await managedClub(request, TEAM_MANAGER);
    const before = (await (await request.get(`/api/clubs/${clubId}`)).json()) as {
      city: string | null;
      website: string | null;
      description: string | null;
    };
    const text = `Sailing since 1910.\n\nTraining on Tuesdays (${Date.now()}).`;

    try {
      await signIn(page, chair);
      await page.goto(`/clubs/${clubId}`);
      await expect(page.getByTestId("club-about")).toBeVisible();
      // The pen is on the card; on a desktop it shows under the pointer.
      await page.getByTestId("club-about").hover();
      await page.getByTestId("club-about-edit").click();
      await page.getByTestId("club-about-description-input").fill(text);
      await page.getByTestId("club-about-website-input").fill("javascript:alert(1)");
      await page.getByTestId("club-about-save").click();
      // Refused: a link a visitor clicks is a web address.
      await expect(page.getByTestId("club-about-error")).toBeVisible();
      await page.getByTestId("club-about-website-input").fill("https://asvw.example.com");
      await page.getByTestId("club-about-save").click();
      await expect(page.getByTestId("club-about-form")).toHaveCount(0);
      // Two paragraphs, as written.
      await expect(page.getByTestId("club-description").locator("p")).toHaveCount(2);
      await expect(page.getByTestId("club-description")).toContainText("Training on Tuesdays");
      await expect(page.getByTestId("club-website-link")).toHaveAttribute("href", "https://asvw.example.com");
      // The crest is edited from the crest, in the header.
      await expect(page.getByTestId(`club-crest-edit-${clubId}`)).toBeVisible();

      // The team manager organizes the sailing, not the page: no pen anywhere.
      await signIn(page, TEAM_MANAGER);
      await page.goto(`/clubs/${clubId}`);
      await expect(page.getByTestId("club-description")).toContainText("Training on Tuesdays");
      await expect(page.getByTestId("club-about-edit")).toHaveCount(0);
      await expect(page.getByTestId(`club-crest-edit-${clubId}`)).toHaveCount(0);
      // …but the way into their own space for the squads.
      await page.getByTestId("club-team-tab").click();
      await expect(page.getByTestId("club-organize-squads")).toBeVisible();
    } finally {
      // Leave the club as it was: other specs read it.
      await request.patch(`/api/admin/clubs/${clubId}/page`, {
        headers: await bearer(request, ADMIN),
        data: { city: before.city ?? "", website: before.website ?? "", description: before.description ?? "" },
      });
    }
  });

  test("a guest sees the page with no trace of editing", async ({ page, request }) => {
    const clubId = await managedClub(request, TEAM_MANAGER);
    await page.goto(`/clubs/${clubId}`);
    await expect(page.getByTestId("club-about")).toBeVisible();
    await expect(page.getByTestId("club-about-edit")).toHaveCount(0);
    await expect(page.getByTestId(`club-crest-edit-${clubId}`)).toHaveCount(0);
    await expect(page.getByTestId("club-organize-squads")).toHaveCount(0);
  });
});

/** A wide JPEG drawn by the browser — a header picture's shape, without a file in the repo. */
async function widePicture(page: Page): Promise<Buffer> {
  const base64 = await page.evaluate(() => {
    const canvas = document.createElement("canvas");
    canvas.width = 1200;
    canvas.height = 400;
    const context = canvas.getContext("2d")!;
    context.fillStyle = "#1d5aa0";
    context.fillRect(0, 0, 1200, 400);
    context.fillStyle = "#e6e6f0";
    context.fillRect(0, 300, 1200, 100);
    return canvas.toDataURL("image/jpeg", 0.8).split(",")[1];
  });
  return Buffer.from(base64, "base64");
}

describeStory("V-11: as a club admin I give our club page a header picture", () => {
  // Leave the club as it was: other specs read it.
  test.afterAll(async ({ request }) => {
    const clubId = await managedClub(request, TEAM_MANAGER);
    await request.delete(`/api/admin/clubs/${clubId}/header`, { headers: await bearer(request, ADMIN) });
  });

  test("the admin uploads it on the page; the team manager sees it and no control", async ({ page, request }) => {
    const chair = await asvwAdmin(request);
    const clubId = await managedClub(request, TEAM_MANAGER);
    await signIn(page, chair);
    await page.goto(`/clubs/${clubId}`);
    // No picture yet: the empty strip is the way to add one.
    await expect(page.getByTestId("club-header-add")).toBeVisible();
    await page.getByTestId("club-header-input").setInputFiles({
      name: "harbour.jpg",
      mimeType: "image/jpeg",
      buffer: await widePicture(page),
    });
    const picture = page.getByTestId("club-header-picture");
    await expect(picture).toBeVisible();
    // WebP in the sizes the screen needs, its own size reserved before it loads.
    await expect(picture).toHaveAttribute("srcset", /\.webp 480w, .*\.webp 1200w$/);
    await expect(picture).toHaveAttribute("width", "1200");
    await expect(picture).toHaveAttribute("height", "400");
    await expect.poll(() => picture.evaluate((img: HTMLImageElement) => img.naturalWidth)).toBeGreaterThan(0);
    await page.getByTestId("club-header-strip").hover();
    await expect(page.getByTestId("club-header-edit")).toBeVisible();
    await expect(page.getByTestId("club-header-remove")).toBeVisible();

    // The team manager organizes the sailing, not the page: the picture, no control.
    await signIn(page, TEAM_MANAGER);
    await page.goto(`/clubs/${clubId}`);
    await expect(page.getByTestId("club-header-picture")).toBeVisible();
    await expect(page.getByTestId("club-header-edit")).toHaveCount(0);
    await expect(page.getByTestId("club-header-remove")).toHaveCount(0);
    await expect(page.getByTestId("club-header-input")).toHaveCount(0);
  });

  test("a guest on a phone sees it as wide as the screen; the admin removes it", async ({ page, request }, testInfo) => {
    const clubId = await managedClub(request, TEAM_MANAGER);
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(`/clubs/${clubId}`);
    await expect(page.getByTestId("club-header-picture")).toBeVisible();
    await expect(page.getByTestId("club-header-edit")).toHaveCount(0);
    await expect(page.getByTestId("club-header-add")).toHaveCount(0);
    const box = await page.getByTestId("club-header-picture").boundingBox();
    expect(box!.width).toBeGreaterThan(300);
    await expectNoSidewaysScroll(page, testInfo);

    await page.setViewportSize({ width: 1280, height: 800 });
    await signIn(page, await asvwAdmin(request));
    await page.goto(`/clubs/${clubId}`);
    await page.getByTestId("club-header-strip").hover();
    await page.getByTestId("club-header-remove").click();
    await expect(page.getByTestId("club-header-picture")).toHaveCount(0);
    await expect(page.getByTestId("club-header-add")).toBeVisible();
  });
});

describeStory("V-3: the crest is changed from the crest on the public club page", () => {
  test("the site's admin uploads a crest in the header and removes it again", async ({ page, request }) => {
    // A club of its own, so no other spec's crest is touched.
    const short = `CP${Date.now() % 100000}`;
    const created = await request.post("/api/admin/clubs", {
      headers: await bearer(request, ADMIN),
      data: { name: `Crest Page Club ${short}`, short_name: short },
    });
    expect(created.ok(), await created.text()).toBeTruthy();
    const clubId = ((await created.json()) as { id: number }).id;

    await signIn(page, ADMIN);
    await page.goto(`/clubs/${clubId}`);
    await expect(page.getByTestId(`club-crest-edit-${clubId}`)).toBeVisible();
    await page.getByTestId(`club-crest-input-${clubId}`).setInputFiles({
      name: "crest.png",
      mimeType: "image/png",
      buffer: Buffer.from(PNG, "base64"),
    });
    await expect(page.getByTestId(`club-crest-${clubId}`)).toBeVisible();
    // B-23: asked for as WebP in the size it is drawn, and twice that for a sharp screen.
    await expect(page.getByTestId(`club-crest-${clubId}`)).toHaveAttribute("srcset", /&w=128 1x, .*&w=256 2x$/);
    await page.getByTestId(`club-crest-remove-${clubId}`).click();
    await expect(page.getByTestId(`club-crest-${clubId}`)).toHaveCount(0);
  });
});
