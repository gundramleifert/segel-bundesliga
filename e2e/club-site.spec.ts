import type { Page } from "@playwright/test";

import { describeStory, expect, test } from "./fixtures";
import { expectNoSidewaysScroll } from "./layout";
import { signIn } from "./session";

/** A club's site, from the same code (docs/club-site-architecture.md): its home page is its
 *  own pages as chapters plus its news (Story B-24), editorial writes those pages in the
 *  office (R-4), and the site's admin keeps the settings row (A-16). The club profile's
 *  data is `app/practice_site.py`: top pages `/about-us` (child `/statutes`) and `/youth`,
 *  one news post, the legal pages `/impressum` and `/datenschutz`. Both browser projects
 *  walk the same stack one after the other, so whatever a test writes carries its
 *  project's name. */

const EDITOR = "redaktion@sbl.example.com";
const ADMIN = "admin@sbl.example.com";

/** The top pages' rows of the editor's list, in their order, by slug. */
async function topRows(page: Page): Promise<string[]> {
  return page
    .getByTestId("site-pages-list")
    .locator('[data-depth="0"]')
    .evaluateAll((rows) => rows.map((row) => row.getAttribute("data-slug") ?? ""));
}

describeStory(
  "B-24: a club's site — its pages as chapters, and its news",
  () => {
    test("the home page is a chapter per top page and the news, the top row its pages", async ({ page }, testInfo) => {
      await page.goto("/");
      const about = page.getByTestId("site-chapter-page-about-us");
      await expect(about).toContainText("About us");
      await expect(about).toContainText("Who we are, since when, and where we sail.");
      await expect(page.getByTestId("site-chapter-page-youth")).toContainText("Training for young sailors");
      // The legal pages are the footer's, never a chapter.
      await expect(page.getByTestId("site-chapter-page-impressum")).toHaveCount(0);
      // The News chapter: the headlines, then the news list.
      const news = page.getByTestId("site-chapter-news");
      await expect(news).toContainText("The practice season opens");
      // The association's chapters are not here.
      await expect(page.getByTestId("site-chapter-now")).toHaveCount(0);
      // The top row: the logo and the top pages — no *Association*, no leagues.
      await expect(page.getByTestId("site-association")).toHaveCount(0);
      await expect(page.getByTestId("site-menu-association")).toHaveCount(0);
      // In the row on a wide screen, in the menu on a phone — both drawn, one shown.
      await expect(page.getByTestId("site-nav-about-us")).toHaveCount(1);
      await expect(page.getByTestId("site-menu-nav-about-us")).toHaveCount(1);
      await expect(page.getByTestId("site-nav-impressum")).toHaveCount(0);
      await expectNoSidewaysScroll(page, testInfo);

      await page.getByTestId("site-chapter-page-about-us-more").click();
      await expect(page).toHaveURL(/\/about-us$/);
      await expect(page.getByTestId("site-page-body")).toContainText("A club that exists to practise on.");
    });

    test("the news chapter leads to the news list, and an article opens", async ({ page }, testInfo) => {
      await page.goto("/");
      await page.getByTestId("site-chapter-news-more").click();
      await expect(page).toHaveURL(/\/news$/);
      await expect(page.getByTestId("site-news-practice-season-opens")).toBeVisible();
      await expectNoSidewaysScroll(page, testInfo);
      await page.getByTestId("site-news-practice-season-opens").click();
      await expect(page).toHaveURL(/\/news\/practice-season-opens$/);
      await expect(page.getByTestId("site-article-body")).toContainText("Boats in the water at ten.");
    });

    test("a page's depth page lists its children, each leading to its own page", async ({ page }, testInfo) => {
      await page.goto("/about-us");
      await expect(page.getByRole("heading", { level: 1 })).toHaveText("About us");
      const children = page.getByTestId("site-page-children");
      await expect(children).toContainText("Statutes");
      await expect(children).toContainText("The club's statutes.");
      await expectNoSidewaysScroll(page, testInfo);
      await page.getByTestId("site-page-child-statutes").click();
      await expect(page).toHaveURL(/\/statutes$/);
      await expect(page.getByTestId("site-page-body")).toContainText("The club is called Practice Sailing Club.");
      // A child names its parent, leading back.
      await page.getByTestId("site-page-parent").click();
      await expect(page).toHaveURL(/\/about-us$/);
      // A guest sees no pen.
      await expect(page.getByTestId("site-page-edit")).toHaveCount(0);
    });

    test("an address the site does not know leads to the club's home", async ({ page }) => {
      await page.goto("/no-such-page-here");
      await expect(page).toHaveURL(/\/$/);
      await expect(page.getByTestId("site-chapter-page-about-us")).toBeVisible();
    });
  },
  { profile: "club" },
);

describeStory(
  "R-4: editorial writes the site's own pages",
  () => {
    test("create a page, publish it, order it — it is a chapter and an entry of the top row", async ({ page }, testInfo) => {
      const stamp = `${testInfo.project.name}-${Date.now()}`;
      const title = `Regattas ${stamp}`;
      await signIn(page, EDITOR);
      await page.goto("/office/pages");
      await expect(page.getByTestId("workspace-content-office-pages")).toBeVisible();
      // The child under its parent; the legal pages marked as such.
      await expect(page.getByTestId("site-pages-row-statutes")).toHaveAttribute("data-depth", "1");
      await expect(page.getByTestId("site-pages-row-impressum")).toContainText("Legal notice");

      await page.getByTestId("site-pages-new-button").click();
      await expect(page).toHaveURL(/\/office\/pages\/new$/);
      await page.getByTestId("site-page-title-input").fill(title);
      await page.getByTestId("site-page-preview-input").fill("Every regatta we sail and host.");
      await page.getByTestId("site-page-editor-content").click();
      await page.keyboard.type("Wednesdays from six.");
      await page.getByTestId("site-page-save-button").click();
      // The first save makes the page its own address in the office — a draft.
      await expect(page).toHaveURL(/\/office\/pages\/\d+$/);
      // Its address was made from the title.
      const slug = `regattas-${stamp}`.toLowerCase();
      await expect(page.getByTestId("site-page-slug-input")).toHaveValue(slug);
      // A draft is no page.
      const response = await page.request.get(`/api/site/pages/${slug}`);
      expect(response.status()).toBe(404);

      await page.getByTestId("site-page-publish-button").click();
      await expect(page.getByTestId("site-page-save-success")).toBeVisible();

      // Ordered: a new top page comes last; moved up, it stands before the one above it.
      await page.goto("/office/pages");
      await expect(page.getByTestId(`site-pages-row-${slug}`)).toBeVisible();
      const before = await topRows(page);
      expect(before.at(-1)).toBe(slug);
      const above = before.at(-2)!;
      await page.getByTestId(`site-pages-up-${slug}`).click();
      await expect.poll(() => topRows(page)).toEqual([...before.slice(0, -2), slug, above]);
      // The order holds after a reload: it is the server's.
      await page.reload();
      await expect.poll(() => topRows(page)).toEqual([...before.slice(0, -2), slug, above]);

      // Published: a chapter of the home page, an entry in the top row.
      await page.goto("/");
      await expect(page.getByTestId(`site-chapter-page-${slug}`)).toContainText("Every regatta we sail and host.");
      await page.goto(`/${slug}`);
      await expect(page.getByTestId("site-page-body")).toContainText("Wednesdays from six.");

      // The editor sees a pen on the page itself, leading to its editor.
      await page.getByTestId("site-page-edit").click();
      await expect(page).toHaveURL(/\/office\/pages\/\d+$/);
      await expect(page.getByTestId("site-page-title-input")).toHaveValue(title);

      // Deleted, it is gone from the site.
      await page.getByTestId("site-page-delete").click();
      await page.getByTestId("site-page-delete-confirm").click();
      await expect(page).toHaveURL(/\/office\/pages$/);
      await expect(page.getByTestId(`site-pages-row-${slug}`)).toHaveCount(0);
    });

    test("a path the app uses itself is refused, worded", async ({ page }) => {
      await signIn(page, EDITOR);
      await page.goto("/office/pages/new");
      await page.getByTestId("site-page-title-input").fill("Our office");
      await page.getByTestId("site-page-slug-input").fill("office");
      await page.getByTestId("site-page-save-button").click();
      await expect(page.getByTestId("site-page-save-error")).toContainText("The site uses this address itself");
      await expect(page).toHaveURL(/\/office\/pages\/new$/);
    });

    test("the legal notice cannot be unpublished", async ({ page }) => {
      await signIn(page, EDITOR);
      await page.goto("/office/pages");
      await page.getByTestId("site-pages-link-impressum").click();
      await expect(page.getByTestId("site-page-title-input")).toHaveValue("Impressum");
      await page.getByTestId("site-page-unpublish-button").click();
      await expect(page.getByTestId("site-page-save-error")).toContainText("legal notice or privacy policy");
      // Still there for everyone.
      expect((await page.request.get("/api/site/pages/impressum")).status()).toBe(200);
    });
  },
  { profile: "club" },
);

describeStory(
  "A-16: the site's admin keeps what the site is",
  () => {
    test("the settings screen shows the row, and a change shows in the frame", async ({ page }, testInfo) => {
      await signIn(page, ADMIN);
      await page.goto("/office/site");
      await expect(page.getByTestId("workspace-content-office-site")).toBeVisible();
      await expect(page.getByTestId("site-settings-name-input")).toHaveValue("Practice Sailing Club e. V.");
      await expect(page.getByTestId("site-settings-short-name-input")).toHaveValue("PSC");
      await expect(page.getByTestId("site-settings-address-input")).toHaveValue(/Harbour Road 1/);
      // Which pages are the legal ones, and the club: chosen from what there is.
      await expect(page.getByTestId("site-settings-legal-notice-select").locator("option:checked")).toHaveText("Impressum");
      await expect(page.getByTestId("site-settings-privacy-select").locator("option:checked")).toHaveText("Datenschutzerklärung");
      await expect(page.getByTestId("site-settings-club-select").locator("option:checked")).toHaveText(/Practice Sailing Club/);
      await expectNoSidewaysScroll(page, testInfo);

      const changed = `PSC ${testInfo.project.name}`;
      try {
        await page.getByTestId("site-settings-short-name-input").fill(changed);
        await page.getByTestId("site-settings-contact-email-input").fill("office@example.com");
        await page.getByTestId("site-settings-save-button").click();
        await expect(page.getByTestId("site-settings-save-success")).toBeVisible();
        await page.goto("/");
        await expect(page.getByTestId("site-logo")).toHaveText(changed);
      } finally {
        // The other specs read the practice site's own name: put it back.
        await page.goto("/office/site");
        await page.getByTestId("site-settings-short-name-input").fill("PSC");
        await page.getByTestId("site-settings-contact-email-input").fill("board@example.com");
        await page.getByTestId("site-settings-save-button").click();
        await expect(page.getByTestId("site-settings-save-success")).toBeVisible();
      }
    });

    test("an editor has the pages but not the settings", async ({ page }) => {
      await signIn(page, EDITOR);
      await page.goto("/office/site");
      await expect(page.getByTestId("workspace-content-office-site")).toHaveCount(0);
      await page.goto("/office/pages");
      await expect(page.getByTestId("workspace-content-office-pages")).toBeVisible();
    });
  },
  { profile: "club" },
);

describeStory("A-16/R-4: the association's settings and pages in its office", () => {
  test("the admin sees the association's row; editorial its legal pages", async ({ page }) => {
    await signIn(page, ADMIN);
    await page.goto("/office/site");
    await expect(page.getByTestId("site-settings-name-input")).toHaveValue("Deutsche Segel-Liga e.V.");
    await expect(page.getByTestId("site-settings-legal-notice-select").locator("option:checked")).toHaveText("Impressum");
    // No club: the association's home stays.
    await expect(page.getByTestId("site-settings-club-select")).toHaveValue("");
    await page.goto("/office/pages");
    await expect(page.getByTestId("site-pages-row-impressum")).toContainText("Legal notice");
    await expect(page.getByTestId("site-pages-row-datenschutz")).toContainText("Privacy policy");
  });

  test("the home page is the association's, the top row its leagues", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByTestId("site-chapter-now")).toBeVisible();
    await expect(page.getByTestId("site-association").or(page.getByTestId("site-menu-association")).first()).toBeAttached();
  });
});
