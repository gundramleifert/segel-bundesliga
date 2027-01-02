import type { Page } from "@playwright/test";

import { describeStory, expect, test } from "./fixtures";

import { chooseLanguage, expectNoSidewaysScroll, openUserMenu } from "./layout";
import { bearer, signIn } from "./session";

/** E2E cut along the user stories — see docs/userstories/.
 *
 * These are the public pages, read as a visitor with no account. They address elements by
 * `data-testid` rather than by visible text wherever a test is about structure rather than
 * wording: the site is bilingual and the copy is edited often, and a spec that breaks on a
 * reworded heading tests the translator, not the application.
 *
 * The seed (`app.seed`) is the fixture: four leagues (1. Liga, 2. Liga, Junioren, DSL-Pokal),
 * a 2026 series in each of the first three, and three acts of the 1. Liga — act 1 sailed to the end,
 * act 2 two-thirds sailed, act 3 drawn but not started. The Sailing Champions League
 * series belongs to no league, so it keeps its own page.
 */

// The real 2026 acts are all sailed; a planned and a live act are the practice league's —
// invented, built by the `season` fixture (`app/practice.py`), so a test on them asks for it.
const FINISHED_ACT = "/1-liga/2026/act-1"; // dsbl-1-2026-act-1, Starnberg, as sailed
const PLANNED_ACT = "/practice/2026/act-3"; // practice-1-2026-act-3, season.planned
const LIVE_ACT_RESULTS = "/practice/2026/act-2/results"; // practice-1-2026-act-2, season.live
const STANDINGS = "/1-liga/standings";

// The pictures behind a page are the library's (Story R-3): the test pictures every
// stack's seed draws (`api/app/seed_media.py`) — four of them the 1. Liga's. Never the board's portraits: they are no regatta's pictures.
const UNLEAGUED_SERIES = "/series/4"; // scl-2026, in no league

/** Every public page, with the testid that means "this page has its data".
 *
 *  A list rather than a test each: adding a page should be one line, and every page has to
 *  answer the same question — does it fit the viewport it is being read on. */
const PUBLIC_PAGES: [path: string, ready: string][] = [
  ["/", "site-home-now"],
  ["/1-liga/news/wannsee-nrv-und-asvw-gewinnen-den-fuenften-spieltag", "site-article"], // a real report, always published
  ["/news/prototyp-der-neuen-website", "site-article"], // the association's, under its frame
  ["/1-liga", "site-chapter-standings"],
  ["/2-liga", "site-chapter-standings"],
  [STANDINGS, "site-standings-dsbl-1-2026"],
  ["/1-liga/season", "site-season-act"],
  ["/1-liga/clubs", "site-clubs-dsbl-1-2026"],
  ["/1-liga/notice-board", "site-depth-page"],
  ["/1-liga/news", "site-depth-page"],
  ["/1-liga/media", "site-depth-page"],
  ["/1-liga/press", "site-depth-page"],
  ["/1-liga/about", "site-depth-page"],
  ["/about", "site-depth-page"],
  [FINISHED_ACT, "matchday-standings-table"],
  [`${PLANNED_ACT}/pairing`, "matchday-pairing-table"],
  [UNLEAGUED_SERIES, "standings-results-section"],
  ["/events", "events-list"],
  ["/clubs", "clubs-list"],
  ["/clubs/1", "club-header"],
  ["/people/1", "sailor-registrations-section"],
  // The handbook is internal (Story B-18): a guest gets the sign-in prompt.
  ["/help", "help-sign-in"],
  ["/legal-notice", "legal-notice-last-updated"],
  ["/privacy", "privacy-last-updated"],
];

describeStory("B-1/B-14: as a fan I see the series standings", () => {
  const firstLiga = (page: import("@playwright/test").Page) =>
    page.getByTestId("site-standings-dsbl-1-2026").getByTestId("site-standings-table").locator("tbody tr");

  test("the table lists all 18 clubs in ranks 1 to 18", async ({ page }) => {
    await page.goto(STANDINGS);
    const rows = firstLiga(page);
    await expect(rows).toHaveCount(18);
    await expect(rows.first().locator("td").first()).toHaveText("1");
    await expect(rows.last().locator("td").first()).toHaveText("18");
  });

  test("fewer points ranks higher", async ({ page }) => {
    await page.goto(STANDINGS);
    await expect(firstLiga(page)).toHaveCount(18);
    const points = await firstLiga(page).locator("td:nth-child(3)").allInnerTexts();
    const numbers = points.map((text) => Number(text.replace(",", ".")));
    expect(numbers).toEqual([...numbers].sort((a, b) => a - b));
  });

  test("a column per act, and each heading leads to its matchday", async ({ page }) => {
    await page.goto(STANDINGS);
    const table = page.getByTestId("site-standings-dsbl-1-2026").getByTestId("site-standings-table");
    // At least the three acts the seed sails — other stories add acts to this same series
    // (docs/gotchas: a count against a seed event is green alone and red in the suite).
    await expect(table.getByRole("columnheader").getByRole("link").nth(2)).toBeVisible();
    await table.getByRole("columnheader").getByRole("link").first().click();
    await expect(page).toHaveURL(/\/1-liga\/2026\/act-1\/results$/);
    await expect(page.getByTestId("matchday-standings-table")).toBeVisible();
  });

  test("a short club name carries its full name in a tooltip", async ({ page }) => {
    await page.goto(STANDINGS);
    const club = page.getByTestId("site-standings-dsbl-1-2026").getByTestId(/site-standings-club-link-/).first();
    await expect(club).toBeVisible();
    const short = (await club.textContent())!.trim();
    expect(short.length).toBeLessThan(12);
    await expect(page.getByTestId("tooltip")).toHaveCount(0);
    await club.hover();
    const tip = page.getByTestId("tooltip");
    await expect(tip).toBeVisible();
    expect((await tip.textContent())!.length).toBeGreaterThan(short.length);
  });

  test("the league's rules mark the table, and only where they apply", async ({ page }) => {
    await page.goto(STANDINGS);
    // The 1. Liga's last four requalify in the DSL-Pokal — nobody goes straight down (the
    // league office, 2026-12-22); it promotes nobody.
    const table = page.getByTestId("site-standings-dsbl-1-2026");
    await expect(firstLiga(page)).toHaveCount(18);
    await expect(table.locator('tr[data-mark="requalify"]')).toHaveCount(4);
    await expect(table.locator('tr[data-mark="relegation"]')).toHaveCount(0);
    await expect(table.locator('tr[data-mark="promotion"]')).toHaveCount(0);
    await expect(table.getByTestId("site-standings-legend")).toContainText("Requalification");
  });

  test("a table wider than a phone says it scrolls, and keeps rank and club in place", async ({ page }) => {
    // REVIEW_2027-01 L.12: the table scrolled without a hint and took the clubs with it.
    await page.setViewportSize({ width: 390, height: 800 });
    await page.goto(STANDINGS);
    await expect(firstLiga(page)).toHaveCount(18);
    const frame = page.getByTestId("site-standings-dsbl-1-2026").getByTestId("site-standings-table-frame");
    await expect(frame).toHaveAttribute("data-overflowing", "true");
    await expect(frame.getByTestId("site-standings-table-frame-scroll-hint")).toBeVisible();

    const club = firstLiga(page).first().locator("td").nth(1);
    const before = (await club.boundingBox())!;
    await frame.getByTestId("site-standings-table-frame-scroller").evaluate((el) => (el.scrollLeft = el.scrollWidth));
    await expect.poll(async () => Math.abs((await club.boundingBox())!.x - before.x)).toBeLessThan(3);
    await expect(club).toBeInViewport();
  });

  test("another year of the archive keeps the table on screen, dimmed, until it arrives", async ({ page }) => {
    // REVIEW_2027-01 F.15: the page went blank while the other year loaded. The seed has
    // one year of the 1. Liga, so the answer names a second one, and that year's request is
    // held until the table was seen to stay — then answered with this year's data.
    let release!: () => void;
    const held = new Promise<void>((resolve) => (release = resolve));
    await page.route(/\/api\/leagues\/1-liga$/, async (route) => {
      const response = await route.fetch();
      const season = (await response.json()) as { years: number[] };
      await route.fulfill({ response, json: { ...season, years: [...new Set([...season.years, 2025])] } });
    });
    await page.route(/\/api\/leagues\/1-liga\?year=2025$/, async (route) => {
      await held;
      await route.fulfill({ response: await route.fetch({ url: route.request().url().replace(/\?year=2025$/, "") }) });
    });
    await page.goto(STANDINGS);
    await expect(firstLiga(page)).toHaveCount(18);
    await page.getByTestId("site-standings-archive-2025").click();
    await expect(page).toHaveURL(/\/1-liga\/2025\/standings$/);
    await expect(page.getByTestId("site-depth-content")).toHaveAttribute("aria-busy", "true");
    await expect(firstLiga(page)).toHaveCount(18);
    release();
    await expect(page.getByTestId("site-depth-content")).toHaveAttribute("aria-busy", "false");
  });

  test("a series in no league keeps its own page", async ({ page }) => {
    // The Sailing Champions League of the seed is in no league, so there is no league
    // page to send it to (Story B-16).
    await page.goto(UNLEAGUED_SERIES);
    await expect(page.getByTestId("standings-results-section")).toBeVisible();
    await expect(page).toHaveURL(/\/series\/4$/);
  });
});

describeStory("B-2: as a fan I read up on how a matchday went", () => {
  test("the finished matchday opens on a complete set of results", async ({ page }) => {
    await page.goto(FINISHED_ACT);
    await expect(page.getByTestId("site-act-results")).toBeVisible();
    await expect(page.getByTestId("matchday-standings-table").locator("tbody tr")).toHaveCount(18);
  });

  test("extrapolated, the live matchday sorts by the projection and keeps the official place", async ({
    page,
    season,
  }) => {
    // The practice season's live act is 32 of 48 races sailed: flight 11 is under way, so some teams
    // carry an estimate and the projection can reorder them.
    await page.goto(LIVE_ACT_RESULTS);
    const rows = page.getByTestId("matchday-standings-table").locator("tbody tr");
    await expect(rows).toHaveCount(18);
    const teamIds = async () =>
      (await rows.evaluateAll((trs) => trs.map((tr) => tr.getAttribute("data-testid") ?? ""))).map(
        (testId) => testId.replace("matchday-standings-row-", ""),
      );
    const numberIn = async (testId: string) =>
      Number((await page.getByTestId(testId).innerText()).replace(/,/g, "").split(" ")[0]);

    // Exact: the official order.
    const officialRanks: number[] = [];
    for (const id of await teamIds()) officialRanks.push(await numberIn(`matchday-standings-rank-${id}`));
    expect(officialRanks).toEqual([...officialRanks].sort((a, b) => a - b));

    // Extrapolate: fewer projected points first, ties by the official place — which is
    // still the one shown.
    await page.getByTestId("matchday-standings-mode-extrapolate").click();
    await expect(page.getByTestId("matchday-standings-mode-extrapolate")).toHaveAttribute("aria-pressed", "true");
    const projected: { points: number; rank: number }[] = [];
    for (const id of await teamIds()) {
      projected.push({
        points: await numberIn(`matchday-standings-projected-${id}`),
        rank: await numberIn(`matchday-standings-rank-${id}`),
      });
    }
    // Only the shown points are compared: the cells round to one decimal, so two teams a few
    // hundredths apart read the same and the official place cannot be checked as tie-break.
    const points = projected.map((row) => row.points);
    expect(points).toEqual([...points].sort((a, b) => a - b));
    expect(projected.map((row) => row.rank).sort((a, b) => a - b)).toEqual(officialRanks);
  });

  test("a planned matchday has no results yet, but does have a draw", async ({ page, season }) => {
    await page.goto(PLANNED_ACT);
    // Before racing, the page opens on its notice board (Story B-15).
    await expect(page.getByTestId("site-act-notice-board")).toBeVisible();
    await page.getByTestId("site-act-tab-pairing").click();
    await expect(page).toHaveURL(/\/act-3\/pairing/);
    // 18 clubs on 6 boats is 3 races per flight, 16 flights — 48 races.
    await expect(page.getByTestId("matchday-pairing-table").locator("tbody tr")).toHaveCount(48);
  });
});

describeStory("B-3: as a sailor I see when I am on which boat", () => {
  test("the pairing list names the boats by their colour", async ({ page, season }) => {
    await page.goto(`${PLANNED_ACT}/pairing`);
    const header = page.getByTestId("matchday-pairing-table").locator("thead th");
    for (const colour of ["Black", "Green", "Dark blue", "Red", "Gray", "Orange"]) {
      await expect(header.filter({ hasText: colour })).toHaveCount(1);
    }
  });

  test("the three races of a flight read as one block", async ({ page, season }) => {
    await page.goto(`${PLANNED_ACT}/pairing`);
    await expect(page.getByTestId("matchday-pairing-row-1")).toBeVisible();

    // The flight is named where it starts and nowhere else — 48 rows each repeating their
    // flight number is what made the grouping invisible. Races 1-3 are flight 1, 4-6
    // flight 2.
    const flightCell = (sequence: number) =>
      page.getByTestId(`matchday-pairing-row-${sequence}`).locator("td:nth-child(2)");
    await expect(flightCell(1)).toHaveText("1");
    await expect(flightCell(2)).toHaveText("");
    await expect(flightCell(3)).toHaveText("");
    await expect(flightCell(4)).toHaveText("2");
  });

  test("each club in the draw leads to its own page", async ({ page, season }) => {
    await page.goto(`${PLANNED_ACT}/pairing`);
    const club = page.getByTestId("matchday-pairing-club-link-1-1");
    await expect(club).toBeVisible();
    await club.click();
    await expect(page.getByTestId("club-header")).toBeVisible();
  });
});

describeStory("B-4: as a visitor I find clubs and dates", () => {
  test("all 36 clubs of both divisions are listed, a page at a time", async ({ page, request }) => {
    // 36 clubs sail the 1. and 2. Liga in 2026 (app.seed), and the Junioren-Liga's real
    // field adds the clubs that sail only there — more than one page holds.
    const { total } = (await (await request.get("/api/clubs", { params: { limit: 1 } })).json()) as { total: number };
    expect(total).toBeGreaterThanOrEqual(36);
    await page.goto("/clubs");
    const cards = page.getByTestId("clubs-list").getByRole("listitem");
    // count() does not wait (docs/gotchas): the first card first.
    await expect(cards.first()).toBeVisible();
    expect(await cards.count()).toBeLessThan(total);
    await expect(page.getByTestId("clubs-pager-range")).toContainText(String(total));
  });

  test("from the calendar I get into a matchday", async ({ page }) => {
    await page.goto("/events");
    await page.getByTestId("events-list").getByRole("link").first().click();

    // Through the event's address to its act's page (Story B-16).
    await expect(page).toHaveURL(/\/1-liga\/2026\/act-\d+/);
    await expect(page.getByTestId("site-act-bar")).toBeVisible();
  });
});

test.describe("Foundations", () => {
  test("the language switcher really switches the language", async ({ page }) => {
    // English is the source language and the default; German is a full second language,
    // not a fallback (see CLAUDE.md, "Language").
    await page.goto(STANDINGS);
    await expect(page.getByTestId("site-page-season")).toHaveText("Season");
    await chooseLanguage(page, "de");
    await page.keyboard.press("Escape");
    await expect(page.getByTestId("site-page-season")).toHaveText("Saison");
  });

  test("the former single-league standings URLs still redirect", async ({ page }) => {
    // These were the real URLs of a deployed build, so they stay — and now lead on to the
    // league's standings (Story B-16).
    await page.goto("/standings/1");
    await expect(page).toHaveURL(/\/1-liga\/2026\/standings$/);
    await page.goto("/standings");
    await expect(page).toHaveURL(/\/$/);
  });

  test("the mandatory legal pages are reachable from every page", async ({ page }) => {
    // § 5 DDG requires them to be reachable from anywhere on a German public site. They
    // are in the footer of every page — the internal screens' and the official pages'
    // (Story A-12); the account menu no longer repeats them.
    await page.goto("/clubs");
    await page.getByTestId("site-footer-legal-notice").click();
    await expect(page).toHaveURL(/\/legal-notice$/);

    await page.goto("/1-liga/clubs");
    await page.getByTestId("site-footer-legal-notice").click();
    await expect(page).toHaveURL(/\/legal-notice$/);
  });

  test("the page never scrolls sideways — not even with a wide table", async ({ page, season }, testInfo) => {
    await page.goto(`${PLANNED_ACT}/pairing`);
    await expect(page.getByTestId("matchday-pairing-row-1")).toBeVisible();
    // Via the shared helper, which also checks that the browser has not zoomed the page
    // out (docs/gotchas/, Story A-10).
    await expectNoSidewaysScroll(page, testInfo);
    await page.goto(FINISHED_ACT);
    await expect(page.getByTestId("matchday-standings-table")).toBeVisible();
    await expectNoSidewaysScroll(page, testInfo);
  });

  test("every public page fits its viewport", async ({ page, season }, testInfo) => {
    // One list, so a new page is one line rather than a new test — and so this runs on
    // the phone viewport too, where fitting is the whole question.
    for (const [path, ready] of PUBLIC_PAGES) {
      await page.goto(path);
      await expect(page.getByTestId(ready).first()).toBeVisible();
      await expectNoSidewaysScroll(page, testInfo);
    }
  });
});

describeStory("B-13: one row of navigation names the leagues", () => {
  /** Follows an entry of the top row — on a phone it is in the menu (Story B-13). */
  async function follow(page: import("@playwright/test").Page, key: string) {
    if ((page.viewportSize()?.width ?? 0) < 768) {
      await page.getByTestId("site-menu").locator("summary").click();
      await page.getByTestId(`site-menu-${key}`).click();
    } else {
      await page.getByTestId(`site-${key}`).click();
    }
  }

  test("the row names the association and every league, and the home page one name", async ({ page, season, preSeason }) => {
    await page.goto("/");
    // One page, one name — counted only once the page has loaded (docs/gotchas/: a
    // strict-mode locator checked straight after `goto` passes before the duplicate shows).
    await expect(page.getByTestId("site-home-now")).toBeVisible();
    await expect(page.getByRole("heading", { level: 1 })).toHaveCount(1);

    // "Practice" and "Pre-season" only once a test built them (`season`, `preSeason`) —
    // never a real site.
    const names = ["Association", "1. Liga", "2. Liga", "Junioren", "DSL-Pokal", "Practice", "Pre-season"];
    if ((page.viewportSize()?.width ?? 0) < 768) {
      await expect(page.getByTestId("site-leagues")).toBeHidden();
      await expect(page.getByTestId("site-menu").locator("summary")).toContainText("Association");
      await page.getByTestId("site-menu").locator("summary").click();
      await expect(page.getByTestId("site-menu").getByRole("link")).toHaveText(names);
      await page.getByTestId("site-menu").locator("summary").click();
    } else {
      await expect(page.getByTestId("site-menu")).toBeHidden();
      await expect(page.getByTestId("site-leagues").getByRole("link")).toHaveText(names);
      await expect(page.getByTestId("site-association")).toHaveAttribute("aria-current", "page");
    }
    await follow(page, "league-2-liga");
    await expect(page).toHaveURL(/\/2-liga$/);
    await expect(page.getByTestId("site-league-2-liga")).toHaveAttribute("aria-current", "page");
    await follow(page, "association");
    await expect(page).toHaveURL(/\/$/);
  });

  test("on a depth page the row stays the same, and the league's pages are the sub-menu", async ({ page }) => {
    await page.goto(STANDINGS);
    await expect(page.getByTestId("site-top-bar")).toHaveCount(1);
    await expect(page.getByTestId("site-league-1-liga")).toHaveAttribute("aria-current", "page");
    await page.getByTestId("site-league-pages").getByTestId("site-page-season").click();
    await expect(page).toHaveURL(/\/1-liga\/season$/);
    await expect(page.getByTestId("site-season-act").first()).toBeVisible();
    await follow(page, "league-junioren-liga");
    await expect(page).toHaveURL(/\/junioren-liga$/);
  });

  test("a page asks for its own league's year, the footer for the others only when near", async ({ page }) => {
    // REVIEW_2027-01 L.9: every page used to fetch all four `/api/leagues/{slug}` for the
    // footer's next acts, whether anyone scrolled down to them or not.
    const asked = new Set<string>();
    page.on("request", (r) => {
      const slug = new URL(r.url()).pathname.match(/^\/api\/leagues\/([^/]+)$/)?.[1];
      if (slug) asked.add(slug);
    });
    await page.goto(STANDINGS);
    await expect(page.getByTestId("site-standings-table").first()).toBeVisible();
    await page.waitForLoadState("networkidle");
    // The footer waits until it was near the screen for a moment (`useInView`'s dwell).
    await page.waitForTimeout(1_500);
    expect([...asked]).toEqual(["1-liga"]);
    await page.getByTestId("site-footer").scrollIntoViewIfNeeded();
    await expect.poll(() => asked.has("2-liga")).toBe(true);
  });

  test("on a narrow phone the menu's name is whole or not shown, never cut to a letter", async ({ page }) => {
    // REVIEW_2027-01 L.11: beside a guest's language and sign-in, the pill kept one letter.
    for (const width of [360, 412]) {
      await page.setViewportSize({ width, height: 800 });
      await page.goto("/1-liga");
      const label = page.getByTestId("site-menu-label");
      await expect(label).toHaveText("1. Liga");
      const cut = await label.evaluate((el) => {
        const style = getComputedStyle(el);
        // `sr-only`: a screen reader hears the whole name, the eye sees the icon alone.
        if (style.position === "absolute" && el.clientWidth <= 1) return false;
        return el.scrollWidth > el.clientWidth;
      });
      expect(cut, `${width} px`).toBe(false);
    }
  });

  test("a new page opens at its top", async ({ page }) => {
    await page.goto(STANDINGS);
    await expect(page.getByTestId("site-standings-table").first()).toBeVisible();
    await page.getByTestId("site-footer").scrollIntoViewIfNeeded();
    expect(await page.evaluate(() => window.scrollY)).toBeGreaterThan(0);
    await page.getByTestId("site-footer").getByRole("link", { name: "Season" }).first().click();
    await expect(page).toHaveURL(/\/1-liga\/season$/);
    await expect.poll(() => page.evaluate(() => window.scrollY)).toBe(0);
  });

  test("every page has a skip link to its content", async ({ page }) => {
    for (const path of ["/", "/1-liga", STANDINGS, FINISHED_ACT, "/clubs"]) {
      await page.goto(path);
      await expect(page.getByTestId("layout-skip-link")).toHaveCount(1);
      await expect(page.locator("main#content")).toHaveCount(1);
    }
  });

  test("a matchday page has two rows of navigation, never more", async ({ page }) => {
    await page.goto(FINISHED_ACT);
    await expect(page.getByTestId("site-act-bar")).toBeVisible();
    await expect(page.getByRole("navigation", { name: "Breadcrumb" })).toHaveCount(0);
    await expect(page.getByTestId("site-top-bar")).toHaveCount(1);
  });

  test("the sub-menu names the league and its pages, and stays while the page scrolls", async ({ page }) => {
    await page.goto(STANDINGS);
    const sub = page.getByTestId("site-league-pages");
    await expect(sub.getByTestId("site-sub-crumbs")).toHaveText("1. Liga");
    await expect(sub.getByTestId("site-page-standings")).toHaveAttribute("aria-current", "page");
    await page.getByTestId("site-footer").scrollIntoViewIfNeeded();
    await expect.poll(async () => (await sub.boundingBox())!.y).toBeGreaterThan(50);
    expect((await sub.boundingBox())!.y).toBeLessThan(60);
  });

  test("the overview has no sub-menu, and its picture stands still behind the top row", async ({ page }) => {
    await page.goto("/1-liga");
    await expect(page.getByTestId("site-chapter-standings")).toBeVisible();
    // The chapters are the overview's contents; the sub-menu is on the pages they lead to.
    await expect(page.getByTestId("site-league-pages")).toHaveCount(0);
    const picture = page.getByTestId("site-chapters-picture");
    // It starts at the top of the screen, behind the row.
    expect((await picture.boundingBox())!.y).toBe(0);
    await page.locator('[data-dot="news"]').click();
    await expect(page.locator('[data-dot="news"]')).toHaveAttribute("aria-current", "true");
    expect((await picture.boundingBox())!.y).toBe(0);
  });

  test("on a matchday page the sub-menu is the matchday's: where it hangs, and its tabs", async ({ page }) => {
    await page.goto(FINISHED_ACT);
    const bar = page.getByTestId("site-act-bar");
    await expect(bar.getByTestId("site-sub-crumbs").getByRole("link")).toHaveCount(2);
    await expect(bar.getByTestId("site-act-tab-results")).toHaveAttribute("aria-current", "page");
    await expect(page.getByTestId("site-league-pages")).toHaveCount(0);
    await bar.getByTestId("site-sub-crumbs").getByRole("link").nth(1).click();
    await expect(page).toHaveURL(/\/1-liga\/season$/);
  });

  test("a page deeper has a picture of its own behind it", async ({ page }) => {
    await page.goto(STANDINGS);
    const picture = page.getByTestId("site-depth-picture");
    const standings = await picture.locator("img").first().getAttribute("src");
    await page.getByTestId("site-footer").scrollIntoViewIfNeeded();
    expect((await picture.boundingBox())!.y).toBe(0);
    await page.goto("/1-liga/season");
    await expect(page.getByTestId("site-depth-picture").locator("img").first()).not.toHaveAttribute("src", standings!);
  });

  test("one column, one grid: every block spans the column, the tiles of a row are equal", async ({ page }) => {
    // Sixteen pages, each to its last request.
    test.setTimeout(120_000);
    // The concept of `components/site/Cards.tsx` ("the grid"): the width belongs to the
    // frame, never to the content. Blocks set no width of their own, so one chapter's
    // cards can no longer end where the next one's go on.
    const pages = [
      "/", "/1-liga", "/2-liga", STANDINGS, "/1-liga/season", "/1-liga/notice-board", "/1-liga/clubs",
      "/1-liga/news", "/1-liga/news/asvw-takes-the-lead", "/1-liga/media", "/1-liga/press", "/1-liga/about",
      "/about", FINISHED_ACT, `${FINISHED_ACT}/notice-board`, `${FINISHED_ACT}/crews`,
    ];
    for (const path of pages) {
      await page.goto(path);
      await page.waitForLoadState("networkidle");
      const { problems, checked } = await page.evaluate(() => {
        const found: string[] = [];
        let blocks = 0;
        const name = (el: Element) =>
          (el as HTMLElement).dataset.testid ?? `<${el.tagName.toLowerCase()} class="${el.className}">`.slice(0, 90);
        for (const column of document.querySelectorAll<HTMLElement>("[data-column]")) {
          const box = column.getBoundingClientRect();
          if (!box.height) continue;
          const style = getComputedStyle(column);
          const left = box.left + parseFloat(style.paddingLeft);
          const right = box.right - parseFloat(style.paddingRight);
          // A block's children are checked too where it only stacks them (`data-flow`).
          const check = (parent: Element) => {
            for (const el of parent.children) {
              const b = el.getBoundingClientRect();
              // A block as wide as its content (a pill switch, the "more" link) is inline-*.
              if (!b.height || getComputedStyle(el).display.startsWith("inline")) continue;
              blocks++;
              if (Math.abs(b.left - left) > 1 || Math.abs(b.right - right) > 1) {
                found.push(`${name(el)} spans ${Math.round(b.left)}–${Math.round(b.right)}, its column ${Math.round(left)}–${Math.round(right)}`);
              }
              if (el.hasAttribute("data-flow")) check(el);
            }
          };
          check(column);
        }
        for (const row of document.querySelectorAll("[data-card-row]")) {
          const widths = new Set(
            [...row.children].map((c) => c.getBoundingClientRect()).filter((b) => b.height).map((b) => Math.round(b.width)),
          );
          if (widths.size > 1) found.push(`${name(row)}: tiles of ${[...widths].join(", ")} px`);
        }
        return { problems: found, checked: blocks };
      });
      // A page that marks no column would pass by checking nothing.
      expect(checked, `${path}: blocks measured`).toBeGreaterThan(0);
      expect(problems, path).toEqual([]);
    }
  });

  test("the glass blurs the picture behind it — on the chapters too", async ({ page }) => {
    // Pixels, not the computed style: a mask on the chapters' scroller once made every
    // card's blur see nothing while backdrop-filter still read blur(32px) (docs/gotchas).
    for (const [path, card] of [
      ["/1-liga", page.getByTestId("site-season-strip")],
      ["/1-liga/clubs", page.locator('[data-testid^="site-clubs-"] a').first()],
    ] as const) {
      await page.goto(path);
      await expect(card).toBeVisible();
      // Every picture loaded, or the two shots differ because the photo arrived between
      // them — which is how this test first passed with the bug in place.
      await page.waitForFunction(() =>
        [...document.querySelectorAll<HTMLImageElement>('[data-testid$="-picture"] img')].every((img) => img.complete),
      );
      const look = async (blur: string) => {
        await page.evaluate((v) => document.documentElement.style.setProperty("--site-card-blur", v), blur);
        await page.waitForTimeout(300);
        return card.screenshot({ animations: "disabled" });
      };
      const sharp = await look("0px");
      expect(Buffer.compare(sharp, await look("0px")), `${path}: the same look twice`).toBe(0);
      expect(Buffer.compare(sharp, await look("32px")), `${path}: blurred`).not.toBe(0);
    }
  });

});

/** The practice league's news and pictures are whatever other specs left: answer its
 *  lists with the 1. Liga's (which has both — the seeded pictures and the real reports), or
 *  with nothing. */
async function practiceLists(page: Page, filled: boolean): Promise<void> {
  await page.route(/\/api\/(posts|media)\?/, async (route) => {
    const url = new URL(route.request().url());
    if (url.searchParams.get("league") !== "practice") return route.continue();
    if (!filled) return route.fulfill({ json: { items: [], total: 0, limit: 12, offset: 0 } });
    url.searchParams.set("league", "1-liga");
    return route.fulfill({ response: await route.fetch({ url: url.toString() }) });
  });
}

describeStory("B-14: a league's page in chapters", () => {
  test("the chapters lead to their own pages, Results first and titled so while a matchday is live", async ({ page, season }) => {
    await practiceLists(page, true);
    await page.goto("/practice");
    // Act 2 is being sailed, so Results is there and opens the page; the seed has no
    // earlier year, so no Archive.
    const chapters = page.getByTestId("site-chapters").locator("section[data-chapter]");
    await expect(chapters).toHaveCount(5);
    expect(await chapters.evaluateAll((els) => els.map((el) => el.getAttribute("data-chapter")))).toEqual([
      "results",
      "standings",
      "news",
      "media",
      "about",
    ]);
    await expect(page.getByTestId("site-chapter-dots").getByRole("link")).toHaveCount(5);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("Results Matchday 2");
    await expect(page.getByTestId("site-chapter-archive")).toHaveCount(0);
    // The practice 1. Liga's first five, from its table.
    await expect(page.getByTestId(`site-top-five-${season.label}`).getByRole("listitem")).toHaveCount(5);

    await page.getByTestId("site-chapter-standings-more").click();
    await expect(page).toHaveURL(/\/practice\/standings$/);
  });

  test("an abbreviation in the first five opens the club's page", async ({ page, season }) => {
    // Feedback #5 of the league office (2026-12-22): as in the full table.
    await page.goto("/practice");
    const first = page.getByTestId(`site-top-five-${season.label}`).getByRole("link").first();
    await first.click();
    await expect(page).toHaveURL(/\/clubs\/\d+$/);
  });

  test("Results is the running act", async ({ page, season }) => {
    await page.goto("/practice");
    await page.getByTestId("site-chapter-results-more").click();
    await expect(page).toHaveURL(/\/practice\/2026\/act-2\/results$/);
    await expect(page.getByTestId("site-act-results")).toBeVisible();
  });

  test("Results is there only while a matchday is live; About names the clubs", async ({ page, season }) => {
    // The juniors have teams but no matchday in the seed: nothing is live there.
    await page.goto("/junioren-liga");
    await expect(page.getByTestId("site-chapter-standings")).toBeVisible();
    await expect(page.getByTestId("site-chapter-results")).toHaveCount(0);
    // With nothing live, the season opens the page — named with its year.
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(/^Season \d{4}$/);
    // The 2. Liga's 2026 is sailed and over: no Results, but a full table.
    await page.goto("/2-liga");
    await expect(page.getByTestId("site-chapter-results")).toHaveCount(0);
    await expect(page.getByTestId("site-top-five-dsbl-2-2026")).toHaveCount(1);
    await expect(page.getByTestId("site-top-five-dsbl-2-2026").locator("[data-empty]")).toHaveCount(0);
    // The practice league has an act under way.
    await page.goto("/practice");
    await expect(page.getByTestId("site-chapter-results")).toHaveCount(1);
    await page.goto("/1-liga");
    await expect(page.getByTestId("site-about-clubs").getByRole("listitem").first()).toBeVisible();
  });

  test("before the first race only the season: its acts and teams, no standings", async ({ page, preSeason }) => {
    // A published season, two planned acts, six clubs entered, not one race started.
    await page.goto(`/${preSeason.league}`);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(/^Season \d{4}$/);
    const chapter = page.getByTestId("site-chapter-standings");
    await expect(chapter.getByTestId("site-pre-season")).toBeVisible();
    // No table, no top five, no points.
    await expect(chapter.locator('[data-testid^="site-top-five-"]')).toHaveCount(0);
    await expect(chapter.getByTestId("site-standings-split")).toHaveCount(0);
    // The acts in the league's word, with dates and their hosts; the teams entered.
    const acts = chapter.getByTestId("site-pre-season-acts").getByRole("listitem");
    await expect(acts).toHaveCount(preSeason.acts.length);
    await expect(acts.first()).toContainText("Act 1");
    await expect(acts.first().locator('[data-testid^="site-host-link-"]')).toBeVisible();
    // Where the table will be: the clubs entered so far, with crests, in name order, each
    // opening its page — and a club's second team named under it.
    const teams = chapter.getByTestId(`site-pre-season-teams-${preSeason.label}`);
    await expect(teams.getByTestId(`site-pre-season-count-${preSeason.label}`)).toHaveText(
      `Entered so far: ${preSeason.clubs.length + 1} of 12`,
    );
    const clubs = teams.locator(":scope > ul > li");
    await expect(clubs).toHaveCount(preSeason.clubs.length);
    const names = await clubs.locator("a span.font-medium").allTextContents();
    expect(names).toEqual([...names].sort((a, b) => a.localeCompare(b, "de")));
    await expect(clubs.first().getByRole("link")).toHaveAttribute("href", /\/clubs\/\d+$/);
    await expect(teams.getByTestId(`site-pre-season-club-${preSeason.clubs[0]}-teams`).getByRole("listitem")).toHaveText([
      /^\S+$/,
      /^\S+ 2$/,
    ]);
    await page.getByTestId("site-chapter-standings-more").click();
    await expect(page).toHaveURL(new RegExp(`/${preSeason.league}/season$`));

    // The standings page says the same: the season, and no table until the first race.
    await page.goto(`/${preSeason.league}/standings`);
    await expect(page.getByTestId("site-pre-season")).toBeVisible();
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(/^Season \d{4}$/);
    await expect(page.getByTestId("site-pre-season-acts").getByRole("listitem")).toHaveCount(preSeason.acts.length);
    await expect(page.getByTestId("site-standings")).toHaveCount(0);
    await expect(page.locator('[data-testid^="site-table-"]')).toHaveCount(0);
  });

  test("the chapters scroll from the keyboard", async ({ page }) => {
    await page.goto("/1-liga");
    await expect(page.getByTestId("site-chapter-standings")).toBeVisible();
    await page.keyboard.press("PageDown");
    await expect.poll(() => page.getByTestId("site-chapters").evaluate((el) => el.scrollTop)).toBeGreaterThan(0);
  });

  test("the dots claim their own column and nothing more", async ({ page, season }) => {
    // The practice league: its act 2 is live, so the page has all five chapters.
    await page.goto("/practice");
    const dots = page.getByTestId("site-chapter-dots");
    await expect(dots.getByRole("link")).toHaveCount(5);
    // The names are laid over the chapter; the touch area is the dots. It was 145 px of a
    // 412 px phone, and every swipe that started there jumped chapters.
    expect((await dots.boundingBox())!.width).toBeLessThan(64);
  });

  test("a tap on a dot scrolls there, and leaves the address and the history alone", async ({ page, season }) => {
    // The practice league, whose act 2 is live: its Results chapter and the first five
    // above News get their data after the tap — the case that landed 12 px short on a
    // phone (2026-12-22, when another spec had left a 1. Liga act live).
    await practiceLists(page, true);
    await page.goto("/practice");
    await expect(page.getByTestId("site-chapter-results")).toBeVisible();
    const before = await page.evaluate(() => history.length);
    await page.locator('[data-dot="news"]').click();
    await expect(page.locator('[data-dot="news"]')).toHaveAttribute("aria-current", "true");
    // At the top of the scrolling box, which starts under the top row.
    await expect
      .poll(() =>
        page.getByTestId("site-chapter-news").evaluate((el) => {
          const box = el.closest('[data-testid="site-chapters"]')!;
          // `+ 0`: a rounded -0.4 is -0, which `toBe(0)` does not accept.
          return Math.round(el.getBoundingClientRect().top - box.getBoundingClientRect().top) + 0;
        }),
      )
      .toBe(0);
    expect(page.url()).not.toContain("#");
    expect(await page.evaluate(() => history.length)).toBe(before);
  });

  test("the marked dot is the chapter in the middle of the screen, however tall", async ({ page }) => {
    await page.goto("/1-liga");
    await expect(page.getByTestId("site-chapter-standings")).toBeVisible();
    // A chapter three screens tall: at 55% visible, the rule this replaced, it could never
    // be marked.
    const tall = page.getByTestId("site-chapter-standings");
    await tall.evaluate((el) => (el.style.minHeight = "300vh"));
    await page.getByTestId("site-chapters").evaluate((box) => {
      const el = document.getElementById("standings")!;
      box.scrollTop = el.offsetTop + window.innerHeight;
    });
    await expect(page.locator('[data-dot="standings"]')).toHaveAttribute("aria-current", "true");
  });

  test("a thumb sliding along the dots is followed by its height, even when it drifts", async ({ page, isMobile }) => {
    test.skip(!isMobile, "a touch gesture — the phone project's");
    await page.goto("/1-liga");
    await expect(page.getByTestId("site-chapter-standings")).toBeVisible();
    const box = (dot: string) => page.locator(`[data-dot="${dot}"]`).boundingBox();
    const start = (await box("standings"))!;
    const end = (await box("about"))!;
    const cdp = await page.context().newCDPSession(page);
    const x = start.x + start.width / 2;
    await cdp.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x, y: start.y + start.height / 2 }] });
    // Down the column — and off it to the left, the way a thumb drifts.
    for (let i = 1; i <= 10; i++) {
      const y = start.y + ((end.y - start.y) * i) / 10 + start.height / 2;
      await cdp.send("Input.dispatchTouchEvent", { type: "touchMove", touchPoints: [{ x: x - i * 15, y }] });
    }
    await expect(page.getByTestId("site-chapter-dots")).toHaveAttribute("data-scrubbing", "");
    await cdp.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
    await expect(page.getByTestId("site-chapter-dots")).not.toHaveAttribute("data-scrubbing", "");
    await expect(page.locator('[data-dot="about"]')).toHaveAttribute("aria-current", "true");
  });

  test("the chapters are filled: the season's matchdays, news with pictures, photos, facts", async ({ page, season }) => {
    await page.goto("/1-liga");
    // Every act of the year — at least the seed's three; the lifecycle spec adds its own.
    await expect.poll(() => page.getByTestId("site-season-strip").getByRole("listitem").count()).toBeGreaterThanOrEqual(3);
    await expect(page.getByTestId("site-news-tiles").getByRole("link").first()).toBeVisible();
    // The media chapter previews the pictures; the videos were taken off (2026-11-18).
    await expect(page.getByTestId("site-media-preview").getByRole("listitem").first()).toBeVisible();
    await expect(page.getByTestId("site-video-tiles")).toHaveCount(0);
    await expect(page.getByTestId("site-about-facts").getByRole("listitem").first()).toBeVisible();
    // The media page keeps its photos, with no Videos section over nothing.
    await page.goto("/1-liga/media");
    await expect(page.getByTestId("site-media-photos")).toBeVisible();
    await expect(page.getByTestId("site-videos")).toHaveCount(0);
    // Only while an act is live — the real 2026 is over; the practice act 2 is live.
    await page.goto("/practice");
    await expect(page.getByTestId("site-live-progress")).toHaveCount(1);
    await page.goto("/");
    await expect(page.getByTestId("site-home-services").getByRole("listitem")).toHaveCount(6);
  });

  test("the member clubs' figure opens their list, by abbreviation", async ({ page }) => {
    // Feedback #7 of the league office (2026-12-22).
    await page.goto("/");
    await page.getByTestId("site-home-figure-clubs").click();
    await expect(page).toHaveURL(/\/about$/);
    const members = page.locator('[data-testid^="site-home-member-"] b');
    await expect(members.first()).toBeVisible();
    const shorts = await members.allTextContents();
    expect(shorts.length).toBeGreaterThan(10);
    expect(shorts).toEqual([...shorts].sort((a, b) => a.localeCompare(b, "de")));
  });

  test("a news article has its own page: lead, byline, text, and more news", async ({ page }) => {
    // The invented examples are drafts on every site since the demo went (2026-11-06):
    // this test publishes the one it reads, as editorial would.
    const headers = await bearer(page.request, "redaktion@sbl.example.com");
    const found = await page.request.get("/api/admin/posts?q=ASVW takes the lead", { headers });
    const post = ((await found.json()) as { items: { id: number; slug: string }[] }).items.find(
      (item) => item.slug === "asvw-takes-the-lead",
    );
    expect(post, "the seeded example article").toBeTruthy();
    const published = await page.request.patch(`/api/admin/posts/${post!.id}`, { headers, data: { published: true } });
    expect(published.ok(), await published.text()).toBeTruthy();

    await page.goto("/1-liga/news");
    // Other specs write news of today, so a September article may be past the first page.
    const link = page.getByTestId("site-news-asvw-takes-the-lead");
    const more = page.getByTestId("site-news-more-button");
    await expect(link.or(more).first()).toBeVisible();
    for (let i = 0; i < 10 && !(await link.isVisible()) && (await more.isVisible()); i++) {
      await more.click({ timeout: 5_000 }).catch(() => undefined);
      await expect(more).toBeEnabled({ timeout: 5_000 }).catch(() => undefined);
    }
    await link.click();
    await expect(page).toHaveURL(/\/1-liga\/news\/asvw-takes-the-lead$/);
    await expect(page.getByTestId("site-article-lead")).toBeVisible();
    await expect(page.getByTestId("site-article-byline")).toBeVisible();
    // Invented news about real clubs says it is an example.
    await expect(page.getByTestId("site-example-note")).toBeVisible();
    // Three cards — each with its tags as a list of its own, so cards, not list items.
    await expect(page.getByTestId("site-article-related").locator('[data-testid^="site-news-"]')).toHaveCount(3);
  });

  test("the season's board is Manage2Sail's notice of race, a matchday's board is real", async ({ page, season }) => {
    // Nothing invented on a notice board (Story A-14): the season's documents are the
    // ones Manage2Sail publishes, linked there.
    await page.goto("/1-liga/notice-board");
    const documents = page.getByTestId("site-season-documents-dsbl-1-2026");
    await expect(documents.getByRole("link", { name: /Notice of Race 2026/ })).toHaveAttribute("href", /manage2sail\.com/);
    await expect(page.getByTestId("site-example-note")).toHaveCount(0);
    // A matchday's notices are the event's own since Story VA-11 — nothing invented there.
    await page.goto(PLANNED_ACT);
    await expect(page.getByTestId("site-act-announcements")).toBeVisible();
    await expect(page.getByTestId("site-act-notice-board").getByTestId("site-example-note")).toHaveCount(0);
  });

  test("a league with nothing published yet is a page, not an error", async ({ page }) => {
    await page.goto("/dsl-pokal");
    await expect(page.getByTestId("site-chapter-standings")).toBeVisible();
    await page.goto("/dsl-pokal/standings");
    await expect(page.getByTestId("site-depth-page")).toBeVisible();
  });

  test("a chapter with nothing to show is left out, its dot with it", async ({ page, season }) => {
    // No news, no pictures and — since 2026-11-18 — no videos: no News, no Media chapter.
    await practiceLists(page, false);
    await page.goto("/practice");
    const chapters = page.getByTestId("site-chapters").locator("section[data-chapter]");
    await expect(page.getByTestId(`site-top-five-${season.label}`)).toBeVisible();
    await expect.poll(() => chapters.evaluateAll((els) => els.map((el) => el.getAttribute("data-chapter")))).toEqual([
      "results",
      "standings",
      "about",
    ]);
    await expect(page.getByTestId("site-chapter-dots").getByRole("link")).toHaveCount(3);
    await expect(page.locator('[data-dot="media"]')).toHaveCount(0);
    await expect(page.locator('[data-dot="news"]')).toHaveCount(0);
  });

  test("a path that names no league says it is not found", async ({ page }) => {
    // Never a silent jump to the home page (Story B-27).
    await page.goto("/no-such-league");
    await expect(page.getByTestId("site-not-found")).toBeVisible();
    await expect(page).toHaveURL(/\/no-such-league$/);
  });
});

describeStory("B-15: the matchday page", () => {
  test("every tab has its own address", async ({ page }) => {
    await page.goto(FINISHED_ACT);
    for (const tab of ["notice-board", "results", "pairing", "crews", "live", "media"]) {
      await page.getByTestId(`site-act-tab-${tab}`).click();
      await expect(page).toHaveURL(new RegExp(`/act-1/${tab}`));
      await expect(page.getByTestId(`site-act-${tab}`)).toBeVisible();
    }
    // A guest does not get the race committee's tab.
    await expect(page.getByTestId("site-act-tab-entry")).toHaveCount(0);
  });

  test("a club in the act's results opens the club's page", async ({ page }) => {
    // Every club name shown to read is a link (feedback of the league office, 2026-12-22).
    await page.goto(`${FINISHED_ACT}/results`);
    const club = page.getByTestId(/^matchday-standings-club-link-/).first();
    await expect(club).toBeVisible();
    await club.click();
    await expect(page).toHaveURL(/\/clubs\/\d+$/);
  });

  test("the pairing list's club picker is legible on the glass, open or closed", async ({ page }) => {
    await page.goto("/1-liga/2026/act-2/pairing");
    const picker = page.getByTestId("matchday-pairing-pdf-club");
    await expect(picker).toBeVisible();
    // The field is glass with white text, and the list the browser opens is dark with white
    // text — before, both were white text on the browser's white.
    const look = await picker.evaluate((el) => {
      const option = getComputedStyle(el.querySelector("option")!);
      return { scheme: getComputedStyle(el).colorScheme, text: option.color, background: option.backgroundColor };
    });
    expect(look.scheme).toBe("dark");
    expect(look.text).toBe("rgb(255, 255, 255)");
    expect(look.background).not.toBe("rgb(255, 255, 255)");
    expect(look.background).not.toBe(look.text);
  });

  test("the live tab leads to SAP Sailing, or says there is no live tracking", async ({ page, season }) => {
    // The site's own map is gone (2026-11-06): an event not on SAP has no live view.
    await page.goto("/practice/2026/act-2/live");
    await expect(page.getByTestId("matchday-live-none")).toBeVisible();
    // The old address of the map leads to the act's live tab.
    await page.goto(`/events/${season.live}/live`);
    await expect(page).toHaveURL(/\/practice\/2026\/act-2\/live/);
  });
});

describeStory("B-16: old addresses lead to the new pages", () => {
  test("/series lists every published series, newest year first, each to its page", async ({ page }, testInfo) => {
    await page.goto("/series");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText("All series");
    const years = await page.locator('[data-testid^="series-list-year-"]').evaluateAll((sections) =>
      sections.map((s) => Number(s.getAttribute("data-testid")!.replace("series-list-year-", ""))),
    );
    expect(years.length).toBeGreaterThan(0);
    expect(years).toEqual([...years].sort((a, b) => b - a));
    await expect(page.getByTestId("series-list-year-2026")).toBeVisible();
    await expectNoSidewaysScroll(page, testInfo);
    // A series in a league leads on to its league's standings (above).
    await page.getByTestId("series-list-year-2026").locator('a[data-testid^="series-list-"]').first().click();
    await expect(page).not.toHaveURL(/\/series$/);
  });

  test("an event's and a series' old address lead to the league's pages", async ({ page, season }) => {
    await page.goto(`/events/${season.final}`);
    await expect(page).toHaveURL(new RegExp(`/practice/2026/act-1\\?division=${season.final}$`));
    await page.goto(`/events/${season.planned}?view=pairing`);
    await expect(page).toHaveURL(new RegExp(`/practice/2026/act-3/pairing\\?division=${season.planned}$`));
    await page.goto("/series/1");
    await expect(page).toHaveURL(/\/1-liga\/2026\/standings$/);
  });

  test("the DSBL's addresses lead to the same page of the 1. Liga", async ({ page }) => {
    await page.goto("/dsbl");
    await expect(page).toHaveURL(/\/1-liga$/);
    await page.goto("/dsbl/standings");
    await expect(page).toHaveURL(/\/1-liga\/standings$/);
    await page.goto("/dsbl/2026/act-3/pairing?division=3");
    await expect(page).toHaveURL(/\/1-liga\/2026\/act-3\/pairing\?division=3$/);
  });

  test("the short paths go to the running act and the last results", async ({ page, season }) => {
    await page.goto("/practice/live");
    await expect(page).toHaveURL(/\/practice\/2026\/act-2\/live$/);
    // The last results the 1. Liga has: its Finale, act 6.
    await page.goto("/1-liga/results");
    await expect(page).toHaveURL(/\/1-liga\/2026\/act-6\/results$/);
  });
});

describeStory("A-12: the account menu and the page's name", () => {
  test("outside the leagues a breadcrumb names the page", async ({ page }) => {
    // A sailor's page before #42 is a person's page now; the old address still leads there.
    await page.goto("/sailors/1");
    await expect(page).toHaveURL(/\/people\/1$/);
    await expect(page.getByTestId("sailor-registrations-section")).toBeVisible();
    // The page states its name once, and that place is the breadcrumb's last crumb.
    const name = page.getByTestId("layout-breadcrumb").getByRole("heading", { level: 1 });
    await expect(name).toHaveText(/\S/);
    await expect(page.getByRole("heading", { level: 1 })).toHaveCount(1);
  });

  test("a guest gets no menu: the language and Sign in, side by side", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByTestId("layout-profile-button")).toHaveCount(0);
    await expect(page.getByTestId("layout-user-menu")).toHaveCount(0);
    await expect(page.getByTestId("layout-sign-in")).toHaveAttribute("href", "/account");

    // A small menu of its own, each language named in itself, the current one checked;
    // choosing closes it.
    const language = page.getByTestId("layout-language");
    await expect(language).toContainText("en");
    await language.click();
    await expect(page.getByTestId("language-switcher").getByRole("menuitemradio")).toHaveCount(2);
    await expect(page.getByTestId("language-switcher-en")).toHaveAttribute("aria-checked", "true");
    await expect(page.getByTestId("language-switcher-de")).toContainText("Deutsch");
    await page.getByTestId("language-switcher-de").click();
    await expect(page.getByTestId("language-switcher")).toHaveCount(0);
    await expect(page.getByTestId("layout-sign-in")).toHaveText("Anmelden");
    await expect(language).toContainText("de");
  });

  test("signed in, the account button opens what is about the reader, not the legal pages", async ({ page }) => {
    await signIn(page, "admin@sbl.example.com");
    await page.goto("/");
    await expect(page.getByTestId("layout-user-menu")).toHaveCount(0);
    await expect(page.getByTestId("layout-profile-button")).toHaveAttribute("aria-expanded", "false");
    await expect(page.getByTestId("layout-language")).toHaveCount(0);

    await openUserMenu(page);
    for (const key of ["mySpace", "profile", "office", "help", "language", "sign-out"]) {
      await expect(page.getByTestId(`layout-user-menu-${key}`)).toBeVisible();
    }
    // The legal pages are the footer's (§ 5 DDG), not repeated here.
    for (const key of ["legalNotice", "privacy", "signIn"]) {
      await expect(page.getByTestId(`layout-user-menu-${key}`)).toHaveCount(0);
    }

    // The language is a submenu: closed until asked for, then one entry per language,
    // each named in its own language and the current one marked. `menuitemradio`, not
    // `listitem`: the panel is a `role="menu"`, which replaces its children's list roles.
    await expect(page.getByTestId("language-switcher")).toHaveCount(0);
    await page.getByTestId("layout-user-menu-language").click();
    await expect(page.getByTestId("language-switcher").getByRole("menuitemradio")).toHaveCount(2);
    await expect(page.getByTestId("language-switcher-de")).toHaveText("Deutsch");
    await expect(page.getByTestId("language-switcher-en")).toHaveAttribute("aria-checked", "true");
    await page.getByTestId("layout-user-menu-language").click();
    await expect(page.getByTestId("language-switcher")).toHaveCount(0);

    await page.keyboard.press("Escape");
    await expect(page.getByTestId("layout-user-menu")).toHaveCount(0);
  });

  test("Sign out is the menu's last entry, on any page — and leaves a guest", async ({ page }) => {
    await signIn(page, "admin@sbl.example.com");
    await page.goto("/clubs");
    await openUserMenu(page);
    await expect(page.getByTestId("layout-user-menu").locator("li").last()).toContainText("Sign out");
    await page.getByTestId("layout-user-menu-sign-out").click();
    // No reload here: `signIn` puts the token back on every page load.
    await expect(page).toHaveURL(/\/$/);
    await expect(page.getByTestId("layout-sign-in")).toBeVisible();
    await expect(page.getByTestId("layout-profile-button")).toHaveCount(0);
    expect(await page.evaluate(() => window.localStorage.getItem("sbl.token"))).toBeNull();
  });
});

describeStory("B-21: SAP Sailing is credited wherever its results show", () => {
  // The Junioren-Liga 2026 was imported from SAP Sailing, the 1. Liga 2026 from TracTrac.
  test("an act and a table from SAP credit it, one from elsewhere does not", async ({ page }) => {
    await page.goto("/junioren-liga/2026/act-1/results");
    await expect(page.getByTestId("matchday-sap-attribution")).toBeVisible();
    await expect(page.getByTestId("matchday-sap-attribution").getByRole("link")).toHaveAttribute(
      "href",
      /^https:\/\/hnv\.sapsailing\.com\/gwt\/Home\.html#\/regatta\/leaderboard\/:eventId=[0-9a-f-]+&regattaId=/,
    );

    await page.goto("/junioren-liga/2026/standings");
    await expect(page.getByTestId("site-standings-sap-attribution")).toBeVisible();

    await page.goto(`${FINISHED_ACT}/results`);
    await expect(page.getByTestId("matchday-races-count")).toBeVisible();
    await expect(page.getByTestId("matchday-sap-attribution")).toHaveCount(0);
  });

  test("the footer credits it on every page", async ({ page }) => {
    await page.goto("/1-liga");
    await expect(page.getByTestId("site-footer-sap-attribution")).toBeVisible();
  });
});

describeStory("B-19: switch between dark and light", () => {
  test("a guest switches to light and back, and the choice stays", async ({ page }) => {
    await page.goto("/legal-notice");
    const html = page.locator("html");
    // Dark is the default.
    await expect(html).toHaveAttribute("data-theme", "dark");
    await page.getByTestId("layout-theme").click();
    await expect(html).toHaveAttribute("data-theme", "light");
    // Remembered across a reload — set before the first paint, not after — and on the
    // next page.
    await page.reload();
    await expect(html).toHaveAttribute("data-theme", "light");
    await page.goto("/privacy");
    await expect(html).toHaveAttribute("data-theme", "light");
    await page.getByTestId("layout-theme").click();
    await expect(html).toHaveAttribute("data-theme", "dark");
  });

  test("the button sits beside the account button once signed in", async ({ page }) => {
    await signIn(page, "board@asvw.example.com");
    await page.goto("/me");
    await expect(page.getByTestId("layout-profile-button")).toBeVisible();
    await page.getByTestId("layout-theme").click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  });

  test("the official pages switch too, their pictures under a light veil", async ({ page }) => {
    await page.goto(STANDINGS);
    await page.getByTestId("layout-theme").click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
    // The page's type is dark on the light theme: the colour names, not white.
    const title = page.getByRole("heading", { level: 1 });
    await expect(title).toHaveCSS("color", "rgb(15, 23, 42)");
    await page.goto(FINISHED_ACT);
    await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  });
});
