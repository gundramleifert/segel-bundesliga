import type { Browser, Page } from "@playwright/test";

import { describeJourney, expect, step, test } from "./fixtures";
import { bearer, signIn } from "./session";

/** Journey J-6 (`docs/journeys/press.md`): from a sailed race to the report and the press
 * release — the race committee enters a race's result, editorial makes an upload link for
 * the act, a photographer with no account sends the pictures from it, editorial writes,
 * previews and publishes the report and a press release, and a visitor finds all three on
 * the league's pages.
 *
 * Four people, four browsers: the site's race officer (`wl@`) and the site's editor
 * (`redaktion@`), both by the dev login; the photographer, who has no account and only the
 * link; and a visitor, signed in as nobody. The act is the 2. Liga practice season's live
 * one (`season2.live`, `app/practice.py`): published, two-thirds sailed, so its current
 * race still waits for its result. Its league is `practice`, so the report, the release
 * and the photos land on `/practice/…`. The result is taken back at the end, so the next
 * run (and the other browser project) finds an open race again. Everything else the walk
 * makes carries its own stamp. */

const RACE_OFFICER = "wl@sbl.example.com";
const EDITOR = "redaktion@sbl.example.com";
const LEAGUE = "practice";

async function browserOf(browser: Browser, baseURL: string, signInAs?: (page: Page) => Promise<void>): Promise<Page> {
  const page = await (await browser.newContext({ baseURL, locale: "en-US" })).newPage();
  if (signInAs) await signInAs(page);
  return page;
}

/** Picks pictures no run has sent before — the library would answer those as known. */
async function choosePictures(page: Page, names: string[]): Promise<void> {
  await page.getByTestId("upload-input").evaluate(async (input: HTMLInputElement, files) => {
    const data = new DataTransfer();
    for (const name of files) {
      const canvas = Object.assign(document.createElement("canvas"), { width: 900, height: 600 });
      const context = canvas.getContext("2d")!;
      context.fillStyle = `hsl(${Math.random() * 360} 60% 45%)`;
      context.fillRect(0, 0, 900, 600);
      context.fillStyle = "white";
      context.fillText(`${name} ${Date.now()}`, 20, 300);
      const blob = await new Promise<Blob>((done) => canvas.toBlob((b) => done(b!), "image/jpeg"));
      data.items.add(new File([blob], `${name}.jpg`, { type: "image/jpeg" }));
    }
    input.files = data.files;
    input.dispatchEvent(new Event("change", { bubbles: true }));
  }, names);
}

const scored = async (page: Page) => Number(/^(\d+)/.exec(await page.getByTestId("matchday-races-count").innerText())![1]);

describeJourney("J-6: from a sailed race to the report and the press release", () => {
  test("the photographer sends the pictures", async ({ browser, baseURL, page, request, season2 }) => {
    test.setTimeout(180_000);
    const stamp = `${Date.now().toString(36)}${Math.floor(Math.random() * 1296).toString(36)}`;
    const act = season2.live;
    const LINK = { label: `Photos act 2 ${stamp}`, credit: `Photographer ${stamp}` };
    const REPORT = { title: `A close Sunday ${stamp}`, teaser: "The second act, race by race." };
    const RELEASE = { title: `Results of act 2 ${stamp}`, body: "The standings after the second act." };
    const pictures = [`press-${stamp}-1`, `press-${stamp}-2`];

    const officer = await browserOf(browser, baseURL!, (p) => signIn(p, RACE_OFFICER));
    const desk = await browserOf(browser, baseURL!, (p) => signIn(p, EDITOR));
    const phone = await browserOf(browser, baseURL!);
    const visitor = page;
    let raceId: number | null = null;

    try {
      await step("J-6.1", "the race officer enters a race's results — the act counts one more race", async () => {
        await officer.goto(`/events/${act}`);
        await officer.getByTestId("site-act-tab-results").click();
        const before = await scored(officer);
        await officer.getByTestId("site-act-tab-entry").click();
        await expect(officer.getByTestId("matchday-results-table")).toBeVisible();
        // The race the committee is on: the row marked current.
        const current = officer.locator('[data-testid^="matchday-results-role-"]').filter({ hasText: "Current" });
        await expect(current).toHaveCount(1);
        raceId = Number((await current.getAttribute("data-testid"))!.replace("matchday-results-role-", ""));
        // The finish line, tapped in order: each tap is saved at once.
        const chips = officer.locator(`[data-testid^="matchday-results-tap-${raceId}-"]`);
        const boats = await chips.count();
        expect(boats).toBeGreaterThan(1);
        for (let i = 0; i < boats; i++) {
          const saved = officer.waitForResponse(
            (r) => r.request().method() === "PUT" && new URL(r.url()).pathname.endsWith(`/races/${raceId}/result`),
          );
          await chips.nth(i).click();
          expect((await saved).status()).toBe(200);
          await expect(chips.nth(i)).toHaveAttribute("aria-pressed", "true");
        }
        await officer.getByTestId("site-act-tab-results").click();
        await expect.poll(() => scored(officer)).toBe(before + 1);
      });

      const link = await step("J-6.2", "the editor makes an upload link for the act — shown once", async () => {
        await desk.goto("/office/media");
        await desk.getByTestId("admin-import-key-label-input").fill(LINK.label);
        await desk.getByTestId("admin-import-key-credit-input").fill(LINK.credit);
        const context = desk.getByTestId("admin-import-key-context-select");
        await expect(context.locator(`option[value="e${act}"]`)).toBeAttached();
        await context.selectOption(`e${act}`);
        await desk.getByTestId("admin-import-key-create-button").click();
        await expect(desk.getByTestId("admin-import-key-made")).toBeVisible();
        const made = await desk.getByTestId("admin-import-key-link").inputValue();
        expect(made).toMatch(/\/upload#key=sbl_imp_/);
        // Shown once: done, the key is gone from the page; the list keeps its label.
        await desk.getByTestId("admin-import-key-done-button").click();
        await expect(desk.getByTestId("admin-import-key-made")).toHaveCount(0);
        await expect(desk.getByTestId("admin-import-keys-list")).toContainText(LINK.label);
        return made;
      });

      const ids = await step("J-6.3", "the photographer uploads the pictures from the link", async () => {
        const received: number[] = [];
        phone.on("response", async (r) => {
          if (r.request().method() === "POST" && new URL(r.url()).pathname === "/api/import/media" && r.status() === 201) {
            received.push(((await r.json()) as { id: number }).id);
          }
        });
        await phone.goto(link);
        // The link says what its pictures are for, and whose they are.
        await expect(phone.getByTestId("upload-for")).toContainText(LINK.label);
        await expect(phone.getByTestId("upload-for")).toContainText("Practice act 2");
        await expect(phone.getByTestId("upload-credit-input")).toHaveValue(LINK.credit);
        await choosePictures(phone, pictures);
        await expect(phone.getByTestId("upload-summary")).toHaveText("2 of 2 pictures received", { timeout: 15_000 });
        await expect.poll(() => received.length).toBe(2);
        return received;
      });

      const report = await step("J-6.4", "the editor writes the report about the act, a library picture on top", async () => {
        await desk.goto("/office/news");
        await desk.getByTestId("admin-posts-new-button").click();
        await desk.getByTestId("admin-post-title-input").fill(REPORT.title);
        await desk.getByTestId(`admin-post-league-${LEAGUE}`).click();
        await expect(desk.getByTestId(`admin-post-league-${LEAGUE}`).getByRole("checkbox")).toBeChecked();
        await desk.getByTestId("admin-post-teaser-input").fill(REPORT.teaser);
        await desk.getByTestId("admin-post-editor-content").click();
        await desk.keyboard.type("Light wind, and a leader who held on.");
        await desk.getByTestId("admin-post-regatta-select").selectOption(`e${act}`);
        // The cover: the photographer's first picture, from the library.
        await desk.getByTestId("admin-post-photo-library-button").click();
        const picker = desk.getByTestId("admin-post-photo-picker");
        await picker.getByTestId("admin-post-photo-picker-search").fill(pictures[0]);
        await expect(picker.getByTestId("admin-post-photo-picker-grid").getByRole("button")).toHaveCount(1);
        await picker.getByTestId("admin-post-photo-picker-grid").getByRole("button").click();
        await expect(desk.getByTestId("admin-post-photo-preview")).toHaveAttribute("src", /^\/api\/media\//);

        const answer = desk.waitForResponse((r) => r.request().method() === "POST" && new URL(r.url()).pathname === "/api/admin/posts");
        await desk.getByTestId("admin-post-save-button").click();
        const saved = await answer;
        expect(saved.status(), await saved.text()).toBe(201);
        const post = (await saved.json()) as { id: number; slug: string; published: boolean };
        expect(post.published).toBe(false);
        await expect(desk).toHaveURL(/\/office\/news\/\d+$/);
        await expect(desk.getByTestId("admin-post-publish-button")).toBeVisible();
        await expect(desk.getByTestId("admin-post-view-link")).toHaveCount(0);
        // A draft: its address answers nothing, and a visitor following it lands on the
        // league's news, where it is not listed.
        expect((await request.get(`/api/posts/${post.slug}`)).status()).toBe(404);
        await visitor.goto(`/${LEAGUE}/news/${post.slug}`);
        await expect(visitor).toHaveURL(new RegExp(`/${LEAGUE}/news$`));
        await expect(visitor.getByTestId("site-news-loading")).toHaveCount(0);
        await expect(visitor.getByTestId(`site-news-${post.slug}`)).toHaveCount(0);
        return post;
      });

      await step("J-6.5", "the editor previews it — as a reader will see it, the act's photos at its end", async () => {
        await desk.getByTestId("admin-post-preview-button").click();
        const article = desk.getByTestId("admin-post-preview-article");
        await expect(article).toContainText(REPORT.title);
        await expect(article.getByTestId("site-article-lead")).toHaveText(REPORT.teaser);
        const gallery = article.getByTestId("site-article-gallery");
        for (const id of ids) await expect(gallery.getByTestId(`site-media-photo-${id}`)).toBeVisible();
        await desk.getByTestId("admin-post-preview-back").first().click();
        // Nothing stored: still the draft it was.
        await expect(desk.getByTestId("admin-post-publish-button")).toBeVisible();
        expect((await request.get(`/api/posts/${report.slug}`)).status()).toBe(404);
      });

      await step("J-6.6", "the editor publishes the report", async () => {
        await desk.getByTestId("admin-post-publish-button").click();
        await expect(desk.getByTestId("admin-post-save-success")).toBeVisible();
        await expect(desk.getByTestId("admin-post-unpublish-button")).toBeVisible();
        await expect(desk.getByTestId("admin-post-view-link")).toBeVisible();
      });

      const release = await step("J-6.7", "the editor publishes the press release for the league", async () => {
        await desk.goto("/office/news");
        await desk.getByTestId("admin-posts-new-button").click();
        await desk.getByTestId("admin-post-kind-select").selectOption("press");
        await desk.getByTestId("admin-post-title-input").fill(RELEASE.title);
        await desk.getByTestId(`admin-post-league-${LEAGUE}`).click();
        await desk.getByTestId("admin-post-editor-content").click();
        await desk.keyboard.type(RELEASE.body);
        const answer = desk.waitForResponse((r) => r.request().method() === "POST" && new URL(r.url()).pathname === "/api/admin/posts");
        await desk.getByTestId("admin-post-save-button").click();
        const saved = await answer;
        expect(saved.status(), await saved.text()).toBe(201);
        await expect(desk).toHaveURL(/\/office\/news\/\d+$/);
        await desk.getByTestId("admin-post-publish-button").click();
        await expect(desk.getByTestId("admin-post-save-success")).toBeVisible();
        await expect(desk.getByTestId("admin-post-unpublish-button")).toBeVisible();
        return (await saved.json()) as { slug: string };
      });

      await step("J-6.8", "a visitor reads the report on the league's news — it ends with the act's photos", async () => {
        await visitor.goto(`/${LEAGUE}/news`);
        await visitor.getByTestId(`site-news-${report.slug}`).click();
        await expect(visitor).toHaveURL(new RegExp(`/${LEAGUE}/news/${report.slug}$`));
        await expect(visitor.getByTestId("site-article-lead")).toHaveText(REPORT.teaser);
        await expect(visitor.getByTestId("site-article-body")).toContainText("a leader who held on");
        const gallery = visitor.getByTestId("site-article-gallery");
        for (const id of ids) await expect(gallery.getByTestId(`site-media-photo-${id}`)).toBeVisible();
      });

      await step("J-6.9", "the visitor opens the release in the press centre", async () => {
        await visitor.goto(`/${LEAGUE}/press`);
        const row = visitor.getByTestId(`site-press-release-${release.slug}`);
        await expect(row).toContainText(RELEASE.title);
        const text = visitor.getByTestId(`site-press-text-${release.slug}`);
        // The newest is open from the start; any other opens on a tap.
        if (!(await text.count())) await row.click();
        await expect(text).toContainText(RELEASE.body);
      });

      await step("J-6.10", "the visitor looks at the act's photos on the media page, with their credit", async () => {
        await visitor.goto(`/${LEAGUE}/media`);
        for (const id of ids) {
          const tile = visitor.getByTestId(`site-media-photo-${id}`);
          await expect(tile).toBeVisible();
          await expect(tile).toContainText(LINK.credit);
        }
      });
    } finally {
      // Back to the season as it was: `code: null` clears a boat's result (Story WL-2).
      if (raceId !== null) {
        const headers = await bearer(request, RACE_OFFICER);
        const races = (await (await request.get(`/api/admin/events/${act}/races`, { headers })).json()) as {
          races: { id: number; entries: { boat_number: number }[] }[];
        };
        const race = races.races.find((r) => r.id === raceId)!;
        const cleared = await request.put(`/api/admin/events/${act}/races/${raceId}/result`, {
          headers,
          data: { results: race.entries.map((e) => ({ boat_number: e.boat_number, code: null })) },
        });
        expect(cleared.ok(), await cleared.text()).toBeTruthy();
      }
      for (const p of [officer, desk, phone]) await p.context().close();
    }
  });
});
