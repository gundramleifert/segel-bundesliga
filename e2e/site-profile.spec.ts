import { describeStory, expect, test } from "./fixtures";
import { expectNoSidewaysScroll } from "./layout";

/** One code, two sites (docs/club-site-architecture.md): what a page names about the site —
 *  its name, logo, legal pages — comes from its settings row (`GET /api/site`). The same
 *  checks on both profiles; each group runs only against its own stacks
 *  (`scripts/dev-stack.sh [--profile club]`, `SBL_E2E_PROFILE`). */

describeStory("A-16/R-4: the association's site is its settings row and its pages", () => {
  test("its name, its logo and its legal pages at their own paths", async ({ page }) => {
    await page.goto("/1-liga");
    await expect(page.getByTestId("site-logo").getByRole("img")).toHaveAttribute("alt", "Deutsche Segel-Liga");
    await expect(page).toHaveTitle("Deutsche Segel-Liga");
    // The old address leads to the page the settings name.
    await page.goto("/legal-notice");
    await expect(page).toHaveURL(/\/impressum$/);
    await expect(page.getByTestId("site-page-body")).toContainText("Rotterdamer Straße 30");
    await page.goto("/privacy");
    await expect(page).toHaveURL(/\/datenschutz$/);
  });

  test("an address no route and no page knows leads home", async ({ page }) => {
    await page.goto("/no-such-page-here");
    await expect(page).toHaveURL(/\/$/);
  });
});

describeStory(
  "A-16/R-4: a club's site is its settings row and its pages — the same code",
  () => {
    test("its name in the frame, its pages at their paths, its legal pages in the footer", async ({ page }, testInfo) => {
      await page.goto("/about-us");
      await expect(page.getByTestId("site-page-body")).toContainText("A club that exists to practise on.");
      // No logo in its settings: the frame names the site.
      await expect(page.getByTestId("site-logo")).toHaveText("PSC");
      await expect(page).toHaveTitle("PSC");
      await expectNoSidewaysScroll(page, testInfo);
      await page.getByTestId("site-footer-legal-notice").click();
      await expect(page).toHaveURL(/\/impressum$/);
      await expect(page.getByTestId("site-page-body")).toContainText("Practice Sailing Club");
      await page.goto("/legal-notice");
      await expect(page).toHaveURL(/\/impressum$/);
    });

    test("a draft or an unknown path is no page", async ({ page }) => {
      await page.goto("/no-such-page-here");
      await expect(page).toHaveURL(/\/$/);
    });
  },
  { profile: "club" },
);
