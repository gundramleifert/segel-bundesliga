import { describeStory, expect, test } from "./fixtures";
import { expectNoSidewaysScroll } from "./layout";
import { signIn } from "./session";

/** The news of other sites, gathered from their feeds (Stories R-5, B-25). The club
 *  profile's data (`app/practice_site.py`) has two practice feeds — *Harbour Club* with two
 *  headlines, *Lake Club* with three — stored as a fetch would have stored them, and the
 *  top page `/club-life` marked to list them. A stack never fetches a feed
 *  (`SBL_FEED_POLL_MINUTES=0`) and no walk reads an outside site: the feed an editor adds
 *  here is on `localhost`, which the guard refuses before any request — the broken feed. */

const EDITOR = "redaktion@sbl.example.com";

describeStory(
  "B-25: news gathered from other sites",
  () => {
    test("the marked page lists the headlines newest first, a source narrows them", async ({ page }, testInfo) => {
      await page.goto("/club-life");
      await expect(page.getByRole("heading", { level: 1 })).toHaveText("Club life");
      await expect(page.getByTestId("site-page-body")).toContainText("gathered from their feeds");
      const items = page.getByTestId("gathered-item");
      await expect(items).toHaveCount(5);
      const dates = await page
        .getByTestId("gathered")
        .locator("time")
        .evaluateAll((times) => times.map((t) => t.getAttribute("datetime") ?? ""));
      expect(dates).toEqual([...dates].sort().reverse());
      // Each headline leads to the article on its own site, in a new tab.
      const link = items.first().getByTestId("gathered-item-link");
      await expect(link).toHaveAttribute("href", /^https:\/\/(harbour|lake)\.example\.(com|org)\//);
      await expect(link).toHaveAttribute("target", "_blank");
      await expect(items.first()).toContainText("Nothing of it is real.");
      await expectNoSidewaysScroll(page, testInfo);

      // A source, asked of the server: only the Lake Club's three.
      await page.getByTestId("gathered-sources").getByRole("button", { name: "Lake Club" }).click();
      await expect(items).toHaveCount(3);
      await expect(page.getByTestId("gathered-item-source")).toHaveText(["Lake Club", "Lake Club", "Lake Club"]);
      await page.getByTestId("gathered-source-all").click();
      await expect(items).toHaveCount(5);
    });

    test("on the club's home the page is a chapter with the newest headlines", async ({ page }, testInfo) => {
      await page.goto("/");
      const chapter = page.getByTestId("site-chapter-page-club-life");
      await expect(chapter).toContainText("What the neighbouring clubs write on their own sites.");
      await expect(page.getByTestId("site-chapter-page-club-life-gathered").getByTestId("gathered-item-link")).toHaveCount(3);
      await expectNoSidewaysScroll(page, testInfo);
      await page.getByTestId("site-chapter-page-club-life-more").click();
      await expect(page).toHaveURL(/\/club-life$/);
    });
  },
  { profile: "club" },
);

describeStory(
  "R-5: editorial keeps the feeds of other sites",
  () => {
    test("the office lists each feed with its status; a broken one shows its error", async ({ page }, testInfo) => {
      await signIn(page, EDITOR);
      await page.goto("/office/feeds");
      await expect(page.getByTestId("workspace-content-office-feeds")).toBeVisible();
      const lake = page.getByTestId("feeds-list").locator('[data-label="Lake Club"]');
      await expect(lake).toContainText("https://lake.example.org/feed/");
      await expect(lake.locator('[data-state="ok"]')).toContainText("3 headlines");
      await expectNoSidewaysScroll(page, testInfo);

      // A feed the guard refuses: on this machine, not on the public internet.
      const label = `Probe ${testInfo.project.name}`;
      await page.getByTestId("feeds-new-button").click();
      await page.getByTestId("feeds-new-url").fill(`http://localhost:9/${testInfo.project.name}/feed/`);
      await page.getByTestId("feeds-new-label").fill(label);
      await page.getByTestId("feeds-new-save-button").click();
      const probe = page.getByTestId("feeds-list").locator(`[data-label="${label}"]`);
      try {
        await expect(probe.locator('[data-state="error"]')).toContainText("Not on the public internet");
        await expect(probe).toContainText("0 headlines");
        await expectNoSidewaysScroll(page, testInfo);
        // The same address twice is refused, worded.
        await page.getByTestId("feeds-new-button").click();
        await page.getByTestId("feeds-new-url").fill(`http://localhost:9/${testInfo.project.name}/feed/`);
        await page.getByTestId("feeds-new-label").fill(`${label} again`);
        await page.getByTestId("feeds-new-save-button").click();
        await expect(page.getByTestId("feeds-new-save-error")).toContainText("gathers this feed already");
        await page.getByTestId("feeds-new-cancel").click();
      } finally {
        await probe.getByRole("button", { name: "Remove" }).click();
        await probe.getByRole("button", { name: "Remove the feed and its headlines" }).click();
        await expect(probe).toHaveCount(0);
      }
      // The public list never showed it.
      await page.goto("/club-life");
      await expect(page.getByTestId("gathered-item")).toHaveCount(5);
    });

    test("a page is marked to list the gathered news in its editor", async ({ page }) => {
      await signIn(page, EDITOR);
      await page.goto("/office/pages");
      await page.getByTestId("site-pages-link-club-life").click();
      await expect(page.getByTestId("site-page-shows-feeds-input")).toBeChecked();
    });
  },
  { profile: "club" },
);

describeStory("B-25: the association's site gathers nothing until it names feeds", () => {
  test("no feeds: no list anywhere, and the office says so", async ({ page }) => {
    expect(await (await page.request.get("/api/site/feeds")).json()).toEqual([]);
    await signIn(page, EDITOR);
    await page.goto("/office/feeds");
    await expect(page.getByTestId("feeds-empty")).toBeVisible();
  });
});
