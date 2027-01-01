import type { APIRequestContext, APIResponse, Browser, Page } from "@playwright/test";

import { describeJourney, expect, siteNow, step, test } from "./fixtures";
import { officeSession } from "./staging-helpers";
import { asBearer, browserWith, newClub, newPerson } from "./staging-people";

/** Journey J-6 (`docs/journeys/press.md`): from a sailed race to the report and the press
 * release — the race committee enters a race's result, editorial makes an upload link for
 * the act, a photographer with no account sends the pictures from it, editorial writes,
 * previews and publishes the report and a press release, and a visitor finds all three on
 * the league's pages.
 *
 * Four people, four browsers: a race officer of the act and an editor of the site, both
 * new people signed in with the code the site mails (`e2e/mailbox.ts`) and granted by
 * the league office (`LEAGUE_OFFICE`); the photographer, who has no account and only the
 * link; and a visitor, signed in as nobody.
 *
 * The act is the walk's own, built through the API by the league office under a fresh
 * stamp: a series of its own in the DSL-Pokal league, published, ten new clubs registered, and
 * an act of it — published, drawn from the catalog and started, so its first race waits
 * for its result. So the report, the release and the photos land on `/dsl-pokal/…`.
 * Nothing of `/api/dev` and nothing seeded, so it is walked on staging as well
 * (`@staging`). At the end the series goes back to a draft and both posts are deleted,
 * so the league's pages read as before. */

const LEAGUE = "dsl-pokal";
// The catalog's smallest size: ten teams on five boats, sixteen flights.
const TEAMS = 10;
const BOATS = 5;
const FLIGHTS = 16;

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

/** The walk's act — not a step: a published series of its own in the league, ten new
 *  clubs, and an act of it published, drawn and started — and a race officer on the act
 *  and an editor of the site, both new. */
async function setUp(request: APIRequestContext, stamp: string) {
  const office = (await officeSession(request)).headers;
  const ok = async (response: APIResponse) => {
    expect(response.ok(), await response.text()).toBeTruthy();
    return response.json();
  };
  const tag = stamp.toUpperCase().slice(-6);
  const leagues = (await ok(await request.get("/api/leagues"))) as { id: number; slug: string }[];
  const league = leagues.find((l) => l.slug === LEAGUE)!;
  const clubs = [];
  for (let n = 0; n < TEAMS; n++) clubs.push(await newClub(request, office, `Press Club ${n} ${tag}`, `P${n}${tag}`));
  const today = siteNow().toISOString().slice(0, 10);
  const series = (await ok(
    await request.post("/api/admin/series", {
      headers: office,
      data: {
        name: `Press Cup ${stamp}`,
        year: Number(today.slice(0, 4)),
        league_id: league.id,
        published: true,
        clubs: clubs.map((c) => c.id),
      },
    }),
  )) as { id: number };
  const title = `Press act ${stamp}`;
  const act = (await ok(
    await request.post("/api/admin/events", {
      headers: office,
      data: {
        title,
        series: series.id,
        matchday: 1,
        starts_on: today,
        ends_on: today,
        team_count: TEAMS,
        boat_count: BOATS,
        flight_count: FLIGHTS,
        published: true,
      },
    }),
  )) as { id: number };
  await ok(await request.put(`/api/admin/events/${act.id}/clubs`, { headers: office, data: { clubs: clubs.map((c) => c.id) } }));
  await ok(await request.post(`/api/admin/events/${act.id}/pairing/from-catalog`, { headers: office, data: { seed: 1 } }));
  await ok(await request.post(`/api/admin/events/${act.id}/start`, { headers: office }));
  const officer = await newPerson(request, office, "press-officer", `Rita Race ${tag}`, {
    relation: "race_officer",
    object: `event:${act.id}`,
  });
  const editor = await newPerson(request, office, "press-editor", `Eda Editor ${tag}`, { relation: "editor", object: "site" });
  return { office, series: series.id, act: act.id, title, officer, editor };
}

describeJourney("J-6: from a sailed race to the report and the press release", () => {
  test("the photographer sends the pictures", async ({ browser, baseURL, page, request }) => {
    test.setTimeout(240_000);
    const stamp = `${Date.now().toString(36)}${Math.floor(Math.random() * 1296).toString(36)}`;
    const the = await setUp(request, stamp);
    const act = the.act;
    const LINK = { label: `Photos act ${stamp}`, credit: `Photographer ${stamp}` };
    const REPORT = { title: `A close Sunday ${stamp}`, teaser: "The second act, race by race." };
    const RELEASE = { title: `Results of act 2 ${stamp}`, body: "The standings after the second act." };
    const pictures = [`press-${stamp}-1`, `press-${stamp}-2`];

    const officer = await browserWith(browser, baseURL!, the.officer.token);
    const desk = await browserWith(browser, baseURL!, the.editor.token);
    const phone = await browserOf(browser, baseURL!);
    const visitor = page;
    const posts: number[] = [];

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
        const raceId = Number((await current.getAttribute("data-testid"))!.replace("matchday-results-role-", ""));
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
        // The regatta is searched on the server: the first page need not hold the act.
        await desk.getByTestId("admin-import-key-context-select-search").fill(the.title);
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
        await expect(phone.getByTestId("upload-for")).toContainText(the.title);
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
        await desk.getByTestId("admin-post-regatta-select-search").fill(the.title);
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
        posts.push(post.id);
        expect(post.published).toBe(false);
        await expect(desk).toHaveURL(/\/office\/news\/\d+$/);
        await expect(desk.getByTestId("admin-post-publish-button")).toBeVisible();
        await expect(desk.getByTestId("admin-post-view-link")).toHaveCount(0);
        // A draft: its address answers nothing, a visitor following it is told the page is
        // not there (Story B-27), and the league's news does not list it. A passer-by, not
        // the visitor of J-6.8: a guest's browser keeps the news list it was given for 30 s
        // and may show it a minute longer (`app/http_cache.py`, REVIEW_2027-01 L.7), so whoever
        // looks now would still be shown it without the report then (docs/gotchas).
        expect((await request.get(`/api/posts/${post.slug}`)).status()).toBe(404);
        const passerBy = await browserOf(browser, baseURL!);
        await passerBy.goto(`/${LEAGUE}/news/${post.slug}`);
        await expect(passerBy.getByTestId("site-not-found")).toBeVisible();
        await passerBy.goto(`/${LEAGUE}/news`);
        await expect(passerBy.getByTestId("site-news-loading")).toHaveCount(0);
        await expect(passerBy.getByTestId(`site-news-${post.slug}`)).toHaveCount(0);
        await passerBy.context().close();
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
        const release = (await saved.json()) as { id: number; slug: string };
        posts.push(release.id);
        await expect(desk).toHaveURL(/\/office\/news\/\d+$/);
        await desk.getByTestId("admin-post-publish-button").click();
        await expect(desk.getByTestId("admin-post-save-success")).toBeVisible();
        await expect(desk.getByTestId("admin-post-unpublish-button")).toBeVisible();
        return release;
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
      // The league's pages as they were: the walk's posts deleted, its series a draft
      // again (its act and pictures go with it). Its clubs and people stay, under names
      // nobody else uses.
      for (const id of posts) {
        const deleted = await request.delete(`/api/admin/posts/${id}`, { headers: asBearer(the.editor.token) });
        expect(deleted.status(), await deleted.text()).toBe(204);
      }
      const unpublished = await request.post(`/api/admin/series/${the.series}/unpublish`, { headers: the.office });
      expect(unpublished.ok(), await unpublished.text()).toBeTruthy();
      for (const p of [officer, desk, phone]) await p.context().close();
    }
  });
},
  { staging: true },
);
