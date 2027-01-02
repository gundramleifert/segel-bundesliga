import { readFileSync } from "node:fs";

import type { Page, TestInfo } from "@playwright/test";

import { describeStory, expect, test } from "./fixtures";

import { expectNoSidewaysScroll, listedSections, openSection, openSwitcher, openUserMenu } from "./layout";
import { bearer, managedClub, signIn } from "./session";
import { newClub } from "./staging-people";

/** Story VA-9: running an event, in a real browser.
 *
 * `api/tests/stories/test_complete_lifecycle.py` already proves the sequence through the
 * HTTP API. What it cannot prove is that the sequence is *reachable* — that the buttons
 * exist, that they are enabled at the right moment and disabled at the wrong one, and that
 * what the readiness panel says matches what the server would refuse with. That gap is
 * exactly what this file covers, and it is the gap the manage panel was built to close:
 * before it, everything after "create" was reachable only with a REST client.
 *
 * Signing in is `e2e/session.ts`'s `signIn` — straight to `/api/dev/login`, no role switcher.
 */

const ADMIN = "admin@sbl.example.com";

/** The seeded series with the league's own 18 clubs registered to it.
 *
 *  Selected **by name**, never by index: the admin series list is ordered by year
 *  descending, so any series a previous run created for a later year sorts above this one —
 *  and picking it by position quietly tested an empty series instead. */
const LEAGUE_SERIES = "1. Segel-Bundesliga 2026";

/** A title nothing else in the database can collide with. */
function uniqueTitle(prefix: string): string {
  return `${prefix} ${Date.now()}-${Math.floor(Math.random() * 1000)}`;
}

type OfficeSection = "clubs" | "series" | "events" | "people" | "accounts";

/** The element that proves a section of the league office has finished loading, per
 *  section (Story A-11).
 *
 *  One per section because only the open one is mounted: waiting for the clubs list while
 *  the events section is open waits forever, and waiting for nothing at all is the race
 *  described on `openOffice`. Deliberately a list or a populated <select> rather than a
 *  heading — a heading renders before its query answers, so it proves nothing. */
const SECTION_READY: Record<OfficeSection, string> = {
  clubs: "admin-clubs-list",
  series: "admin-series-list",
  // The section is the list and the wizard is its own page behind the "＋" top-right, so
  // the button is the section's own ready signal; `createEvent` waits for the wizard's catalog select.
  events: "admin-events-new-button",
  people: "admin-people-table",
  accounts: "admin-accounts-table",
};

/** Opens one section of the league office and waits until its data has actually arrived.
 *
 *  Not ceremony: filling a form the instant `/office` responds submits while the page's own
 *  queries are still in flight, and the list then renders the pre-submit response — a state
 *  no person reaches, because nobody types faster than the first paint. Waiting for the
 *  lists makes the test do what a user does. (Once the list has loaded, a create *is*
 *  reflected immediately — verified separately.)
 *
 *  The section goes in the URL rather than being clicked: `/office/<section>` is part of
 *  the contract (Story A-11), so navigating straight to it exercises the deep link every
 *  time this helper is used, and a test about creating an event does not spend its first
 *  assertion on the sidebar. The sidebar itself is covered by its own test. */
async function openOffice(
  page: Page,
  testInfo: TestInfo,
  section: OfficeSection = "events",
): Promise<void> {
  await page.goto(`/office/${section}`);
  await expect(page.getByTestId(`workspace-content-office-${section}`)).toBeVisible();
  await expect(page.getByTestId(SECTION_READY[section])).toBeVisible();
  if (section === "events") {
    await expect(page.getByTestId("admin-manage-events-list")).toBeVisible();
  }
  // Story A-10: the admin screens were unusable on a phone because too wide, and the
  // symptom was clicks landing on the wrong element rather than anything visibly broken.
  await expectNoSidewaysScroll(page, testInfo);
}

/** The row of the manage list belonging to a freshly created event, opened.
 *
 * The event id isn't known to the test, so the row is searched by its title and the id is
 * read back off the row's own testid — every control in the panel is keyed by it.
 */
async function openPanel(page: Page, title: string): Promise<string> {
  // Searched for, not scrolled to: the list is paged, and on a stack the suite has run
  // on before, a new event need not be on the first page (Story A-13).
  await page.getByTestId("admin-manage-events-search-input").fill(title);
  const row = page
    .getByTestId("admin-manage-events-list")
    .getByRole("listitem")
    .filter({ hasText: title });
  await expect(row).toHaveCount(1);
  const testId = await row.getAttribute("data-testid");
  const eventId = testId!.replace("admin-manage-event-row-", "");
  await page.getByTestId(`admin-manage-event-toggle-${eventId}`).click();
  return eventId;
}

/** Step 1 of the wizard: fills the general data, creates, and waits for step 2.
 *
 *  The event exists after this — the create request *is* step 1's submit (Story VA-6) —
 *  so every test that only needs an event to exist stops here and skips the rest. */
async function createEvent(
  page: Page,
  title: string,
  options: { series?: string; startsOn?: string } = {},
): Promise<void> {
  // The wizard is its own page, reached from the "＋" top-right of the list — unless the
  // test is already on it, which is the case right after "Create another event".
  if (!(await page.getByTestId("admin-events-title-input").isVisible())) {
    await page.getByTestId("admin-events-new-button").click();
    await expect(page).toHaveURL(/\/office\/events\/new$/);
  }
  // The catalog select is the "form is ready" signal: the create button cannot be used
  // as one, because it is also disabled while the title is empty.
  await expect(page.getByTestId("admin-events-catalog-select")).toBeVisible();
  await page.getByTestId("admin-events-title-input").fill(title);
  if (options.startsOn) await page.getByTestId("admin-events-starts-input").fill(options.startsOn);
  if (options.series) {
    await page.getByTestId("admin-events-series-select").selectOption({ label: options.series });
  }
  const create = page.getByTestId("admin-events-create-button");
  await expect(create).toBeEnabled();
  await create.click();
  await expect(page.getByTestId("admin-events-create-message-success")).toBeVisible();
  await expect(page.getByTestId("admin-events-steps-2")).toHaveAttribute("data-state", "current");
}

/** Leaves the wizard from step 2 without entering clubs or drawing: the closing screen. */
async function skipToTheEnd(page: Page): Promise<void> {
  await page.getByTestId("admin-events-clubs-skip-button").click();
  await expect(page.getByTestId("admin-events-ready")).toBeVisible();
}

/** From the wizard's closing screen back to the office's events, where the manage list is. */
async function backToTheList(page: Page): Promise<void> {
  await page.getByTestId("admin-events-back-button").click();
  await expect(page).toHaveURL(/\/office\/events$/);
  await expect(page.getByTestId("admin-manage-events-list")).toBeVisible();
}

describeStory("VA-6: creating an event in three steps", () => {
  test("the steps are walked in order, and each later one can be left for the panel", async ({ page }, testInfo) => {
    await signIn(page, ADMIN);
    const title = uniqueTitle("E2E Stepwise Cup");

    await openOffice(page, testInfo);
    // The tab is the list; creating is a page of its own, reached from the "＋" top-right,
    // so no form is on the tab itself.
    await expect(page.getByTestId("admin-events-title-input")).toHaveCount(0);
    await page.getByTestId("admin-events-new-button").click();
    await expect(page).toHaveURL(/\/office\/events\/new$/);
    // Before anything is typed: step 1 is current and the others are ahead.
    await expect(page.getByTestId("admin-events-steps-1")).toHaveAttribute("data-state", "current");
    // The wizard's boat table is the widest thing in the admin area; the page must still
    // fit a phone (Story A-10).
    await expectNoSidewaysScroll(page, testInfo);

    // Teams and boats are one choice, the flights another: the stored list is the
    // longest day, and a shorter one sails its first flights (Story VA-7). The league's
    // 18 on 6 offers 16, and picking 10 makes 30 races. Picked explicitly: with no series
    // chosen yet the form starts on the catalog's first size, not on a league's.
    await page.getByTestId("admin-events-catalog-select").selectOption("18-6");
    const flightsSelect = page.getByTestId("admin-events-flights-select");
    await expect(flightsSelect.locator("option")).toHaveCount(16);
    await flightsSelect.selectOption("10");
    await expect(page.getByTestId("admin-events-format-text")).toContainText("30 races in 10 flights");
    await flightsSelect.selectOption("16");
    await expect(page.getByTestId("admin-events-steps-3")).toHaveAttribute("data-state", "upcoming");

    await createEvent(page, title, { series: LEAGUE_SERIES, startsOn: "2027-08-21" });
    await expect(page.getByTestId("admin-events-steps-1")).toHaveAttribute("data-state", "done");

    // Step 2 → 3 saves the entries; 3 → 2 is a plain step back, nothing is lost.
    await page.getByTestId("admin-events-clubs-next-button").click();
    await expect(page.getByTestId("admin-events-steps-3")).toHaveAttribute("data-state", "current");
    await page.getByTestId("admin-events-draw-back-button").click();
    await expect(page.getByTestId("admin-events-steps-2")).toHaveAttribute("data-state", "current");
    await page.getByTestId("admin-events-clubs-next-button").click();
    await expect(page.getByTestId("admin-events-steps-3")).toHaveAttribute("data-state", "current");

    // The draw can be left for later. The closing screen then says exactly that — and
    // that is the only thing it says is missing, because the rest is complete.
    await page.getByTestId("admin-events-draw-skip-button").click();
    const ready = page.getByTestId("admin-events-ready");
    await expect(ready).toHaveAttribute("data-ready", "false");
    await expect(page.getByTestId("admin-events-ready-missing-pairing")).toBeVisible();
    await expect(page.getByTestId("admin-events-ready-reasons").getByRole("listitem")).toHaveCount(1);

    // Public after the general step, with the field and the draw still to come: the
    // calendar entry precedes the pairing list (Story VA-8), and publishing locks nothing.
    await page.getByTestId("admin-events-publish-button").click();
    await expect(page.getByTestId("admin-events-publication")).toHaveText("Public");
    await expect(page.getByTestId("admin-events-pairing-pdf-link")).toHaveCount(0);

    // Back to the list returns to the tab — and the event is in the list, where the draw
    // is still offered.
    await backToTheList(page);
    const eventId = await openPanel(page, title);
    await expect(page.getByTestId(`admin-readiness-ready-${eventId}`)).toBeVisible();
    await expect(page.getByTestId(`admin-manage-event-draw-${eventId}`)).toBeEnabled();
  });

  test("leaving the first step with something typed asks first", async ({ page }) => {
    // REVIEW_2027-01 F.16: every editor's form guards its unsaved work (`EditForm`).
    await signIn(page, ADMIN);
    await page.goto("/office/events/new");
    await page.getByTestId("admin-events-title-input").fill("Harbour regatta");
    const asked: string[] = [];
    page.once("dialog", (dialog) => {
      asked.push(dialog.type());
      void dialog.dismiss();
    });
    await page.getByTestId("layout-breadcrumb-0").click();
    expect(asked).toEqual(["confirm"]);
    await expect(page).toHaveURL(/\/office\/events\/new$/);
    await expect(page.getByTestId("admin-events-title-input")).toHaveValue("Harbour regatta");

    page.once("dialog", (dialog) => void dialog.accept());
    await page.getByTestId("layout-breadcrumb-0").click();
    await expect(page).not.toHaveURL(/\/office\/events\/new$/);
  });
});

describeStory("VA-8: from a draft to a running event", () => {
  test("an event with only a title is savable, and the panel says what is missing", async ({ page }, testInfo) => {
    await signIn(page, ADMIN);
    const title = uniqueTitle("E2E Draft Cup");

    await openOffice(page, testInfo);
    // Deliberately nothing else: no date, no series, no host. This is the normal early
    // state of an event, and the create button has to be enabled for it.
    await createEvent(page, title);

    // Step 3 is refused visibly while the setup is incomplete — the same reasons the
    // server answers with — rather than fired blind and reported as an error.
    await page.getByTestId("admin-events-clubs-skip-button").click();
    await expect(page.getByTestId("admin-events-ready")).toHaveAttribute("data-ready", "false");
    await expect(page.getByTestId("admin-events-ready-reason-event-dates-missing")).toBeVisible();

    await backToTheList(page);
    const eventId = await openPanel(page, title);

    // The draft is on the admin list but not in the public calendar.
    await expect(page.getByTestId(`admin-manage-event-publication-${eventId}`)).toHaveText(
      "Draft",
    );

    // Readiness is a list of reasons, not a flag: the organizer has to be told what is
    // missing, and these are the same codes the draw and the start refuse with.
    const reasons = page.getByTestId(`admin-readiness-reasons-${eventId}`);
    await expect(reasons).toBeVisible();
    await expect(page.getByTestId("admin-readiness-reason-event-dates-missing")).toBeVisible();
    await expect(
      page.getByTestId("admin-readiness-reason-pairing-team-count-mismatch"),
    ).toBeVisible();

    // And the draw is refused while they stand — the button is disabled, so the refusal
    // never has to be discovered by pressing it.
    await expect(page.getByTestId(`admin-manage-event-draw-${eventId}`)).toBeDisabled();
    await expect(page.getByTestId(`admin-manage-event-start-${eventId}`)).toBeDisabled();
  });

  test("the date can follow later, and publishing does not require it", async ({ page }, testInfo) => {
    await signIn(page, ADMIN);
    const title = uniqueTitle("E2E Dateless Cup");

    await openOffice(page, testInfo);
    await createEvent(page, title);
    await skipToTheEnd(page);
    await backToTheList(page);

    const eventId = await openPanel(page, title);

    // Publishing an incomplete event is allowed on purpose: the calendar entry is often
    // what makes people ask about the missing pieces (Story VA-8).
    await page.getByTestId(`admin-manage-event-publish-${eventId}`).click();
    await expect(page.getByTestId(`admin-manage-event-publication-${eventId}`)).toHaveText(
      "Public",
    );

    // The date arrives once the host confirms the weekend.
    await page.getByTestId(`admin-manage-event-starts-${eventId}`).fill("2027-05-14");
    await page.getByTestId(`admin-manage-event-ends-${eventId}`).fill("2027-05-16");
    await page.getByTestId(`admin-manage-event-save-dates-${eventId}`).click();
    await expect(
      page.getByTestId(`admin-manage-event-dates-message-${eventId}-success`),
    ).toBeVisible();

    // ...and the reason for it is gone from the panel.
    await expect(
      page.getByTestId("admin-readiness-reason-event-dates-missing"),
    ).toHaveCount(0);

    // A published event stays fully editable — publishing locks nothing.
    await expect(page.getByTestId(`admin-manage-event-starts-${eventId}`)).toBeEditable();
  });

  test("a standalone event takes any club, a series event only the series' own", async ({ page }, testInfo) => {
    await signIn(page, ADMIN);
    const standalone = uniqueTitle("E2E Open Regatta");

    await openOffice(page, testInfo);
    await createEvent(page, standalone);
    // No series, so every club in the database is a candidate and none is entered yet.
    // That is the case that makes this site a service to clubs outside the association's
    // own series. The seed has 18 clubs; this spec may have added more on earlier runs, so
    // the claim is "at least the league's 18", not an exact count.
    const openList = page.getByTestId("admin-events-clubs-available-list");
    await expect(openList.getByRole("listitem").first()).toBeVisible();
    expect(await openList.getByRole("listitem").count()).toBeGreaterThanOrEqual(18);
    await expect(page.getByTestId("admin-events-clubs-mismatch")).toBeVisible();

    // Now one inside a series. Its registrations were adopted at creation, so the clubs are
    // already on the selected side rather than waiting to be picked.
    await skipToTheEnd(page);
    await page.getByTestId("admin-events-another-button").click();
    await expect(page.getByTestId("admin-events-steps-1")).toHaveAttribute("data-state", "current");
    const inSeries = uniqueTitle("E2E Series Act");
    await createEvent(page, inSeries, { series: LEAGUE_SERIES });

    // The precise claim, and the reason this test exists: the candidate pool for a series
    // event is the series' **own 18 registered clubs** and nothing else — never every club
    // in the database, which is the rule `app/services/participation.py` enforces on the
    // way in. All 18 were adopted at creation, so they are all on the selected side and
    // the available side is empty. `toHaveCount` auto-waits; a bare `count()` would read
    // the list mid-load.
    await expect(
      page.getByTestId("admin-events-clubs-selected-list").getByRole("listitem"),
    ).toHaveCount(18);
    // ...and nothing is left to pick. Asserted via the empty-state row, not a count of 0:
    // `ClubSelector` renders one "none available" <li> when the side is empty, so the
    // listitem count is 1 even when there is no club in it.
    await expect(page.getByTestId("admin-events-clubs-available-empty")).toBeVisible();
    await expect(page.getByTestId("admin-events-clubs-mismatch")).toHaveCount(0);
  });

  test("a complete event can be drawn, published and started", async ({ page }, testInfo) => {
    await signIn(page, ADMIN);
    const title = uniqueTitle("E2E Ready Act");

    await openOffice(page, testInfo);
    // This series has the league's own 18 clubs, so the default 18/6/16 setup and its
    // registrations agree with each other from the start.
    await createEvent(page, title, { series: LEAGUE_SERIES, startsOn: "2027-06-12" });

    // Step 2 confirms the 18 adopted clubs; step 3 draws — enabled, because the setup is
    // complete, and the draw endpoint itself answers in well under a second.
    await page.getByTestId("admin-events-clubs-next-button").click();
    const draw = page.getByTestId("admin-events-draw-button");
    await expect(draw).toBeEnabled();
    await draw.click();
    await expect(page.getByTestId("admin-events-ready")).toHaveAttribute("data-ready", "true");

    // Publishing makes the list public — and only then can it be printed, because the
    // PDF is a public page and a draft answers 404 there (Story VA-8). The link appears
    // only where the server can print; a stack without Java fails here, loudly, rather
    // than passing by skipping the download (Story B-3).
    await page.getByTestId("admin-events-publish-button").click();
    await expect(page.getByTestId("admin-events-publication")).toHaveText("Public");
    const pdfLink = page.getByTestId("admin-events-pairing-pdf-link");
    await expect(pdfLink).toBeVisible();
    const [download] = await Promise.all([page.waitForEvent("download"), pdfLink.click()]);
    expect(download.suggestedFilename()).toMatch(/pairing-list\.pdf$/);
    expect(await download.failure()).toBeNull();
    const bytes = readFileSync(await download.path());
    expect(bytes.subarray(0, 4).toString()).toBe("%PDF");

    await backToTheList(page);
    const eventId = await openPanel(page, title);
    await expect(page.getByTestId(`admin-readiness-ready-${eventId}`)).toBeVisible();

    // Nothing has been sailed, so a redraw is still allowed — the point of being able to
    // draw twice while the fleet is at the dock.
    await page.getByTestId(`admin-manage-event-seed-${eventId}`).fill("4711");
    await page.getByTestId(`admin-manage-event-draw-${eventId}`).click();
    await expect(page.getByTestId(`admin-manage-event-draw-message-${eventId}-success`)).toBeVisible();

    // Published from the wizard already; the panel shows the same fact.
    await expect(page.getByTestId(`admin-manage-event-publication-${eventId}`)).toHaveText(
      "Public",
    );

    // Starting is an explicit decision by someone on site, never a date passing.
    const start = page.getByTestId(`admin-manage-event-start-${eventId}`);
    await expect(start).toBeEnabled();
    await start.click();
    await expect(page.getByTestId(`admin-manage-event-lifecycle-message-${eventId}-success`)).toBeVisible();
    // Lowercase, as `common:status.live` defines it — the badge shows the label, not a
    // capitalised version of the enum.
    await expect(page.getByTestId(`admin-manage-event-status-${eventId}`)).toHaveText("live");

    // The pairing list is reachable from here, which is where the race committee goes next.
    await page.getByTestId(`admin-manage-event-results-link-${eventId}`).click();
    // Its own page, or its act's when the series is in a league (Stories B-15, B-16).
    await expect(page).toHaveURL(new RegExp(`/events/${eventId}$|/[a-z-]+/\\d{4}/act-\\d+`));
    await expect(page.getByTestId("site-act-bar")).toBeVisible();
  });
});

describeStory("VA-10: closing an event, and taking it back", () => {
  test("a running event is declared over, then resumed", async ({ page }, testInfo) => {
    await signIn(page, ADMIN);
    const title = uniqueTitle("E2E Closing Act");

    await openOffice(page, testInfo);
    await createEvent(page, title, { series: LEAGUE_SERIES, startsOn: "2027-07-03" });
    await page.getByTestId("admin-events-clubs-next-button").click();
    await page.getByTestId("admin-events-draw-button").click();
    await expect(page.getByTestId("admin-events-ready")).toHaveAttribute("data-ready", "true");
    await backToTheList(page);

    const eventId = await openPanel(page, title);

    // Nothing has started, so there is nothing to declare over — and the panel says which
    // of the two is still open to the organizer rather than offering a dead button.
    await expect(page.getByTestId(`admin-manage-event-finish-${eventId}`)).toBeDisabled();
    await expect(page.getByTestId(`admin-manage-event-cancel-${eventId}`)).toBeEnabled();
    await expect(page.getByTestId(`admin-manage-event-reopen-${eventId}`)).toHaveCount(0);

    await page.getByTestId(`admin-manage-event-start-${eventId}`).click();
    await expect(page.getByTestId(`admin-manage-event-status-${eventId}`)).toHaveText("live");

    // Racing is over. Deliberately with no results entered at all: finishing must not
    // require a complete race list, or the button would be unusable on the days the wind
    // dies (Story VA-10).
    const finish = page.getByTestId(`admin-manage-event-finish-${eventId}`);
    await expect(finish).toBeEnabled();
    await finish.click();
    await expect(page.getByTestId(`admin-manage-event-status-${eventId}`)).toHaveText("final");

    // A closed event offers exactly one transition, and it is the one that undoes this.
    await expect(page.getByTestId(`admin-manage-event-finish-${eventId}`)).toHaveCount(0);
    await expect(page.getByTestId(`admin-manage-event-cancel-${eventId}`)).toHaveCount(0);

    // Closing freezes nothing: the dates are still editable while the event is `final`,
    // because a protest heard weeks later still has to land on it.
    await expect(page.getByTestId(`admin-manage-event-starts-${eventId}`)).toBeEditable();

    await page.getByTestId(`admin-manage-event-reopen-${eventId}`).click();
    await expect(page.getByTestId(`admin-manage-event-status-${eventId}`)).toHaveText("live");
  });

  test("a day called off before the start goes back to planned", async ({ page }, testInfo) => {
    await signIn(page, ADMIN);
    const title = uniqueTitle("E2E Called Off");

    await openOffice(page, testInfo);
    await createEvent(page, title);
    await skipToTheEnd(page);
    await backToTheList(page);

    const eventId = await openPanel(page, title);

    // Cancelling works from `planned` — a forecast is often bad enough to call a weekend
    // off days before anyone leaves the dock — and needs none of the readiness the draw
    // and the start insist on.
    await page.getByTestId(`admin-manage-event-cancel-${eventId}`).click();
    await expect(page.getByTestId(`admin-manage-event-status-${eventId}`)).toHaveText("cancelled");

    // ...and a cancellation that turns out to be premature costs nothing: a reinstated
    // event returns to `planned`, because it is prepared again rather than resumed.
    await page.getByTestId(`admin-manage-event-reopen-${eventId}`).click();
    await expect(page.getByTestId(`admin-manage-event-status-${eventId}`)).toHaveText("planned");
  });
});

describeStory("A-11/Z-10: the league office, a section per area", () => {
  test("the section is in the URL, survives a reload, and mounts only its own area", async ({
    page,
  }, testInfo) => {
    await signIn(page, ADMIN);
    await openOffice(page, testInfo, "clubs");

    // The point of the split: the other areas are not on the page at all. This is also
    // what makes it cheap — an unmounted panel issues none of its queries.
    await expect(page.getByTestId("admin-manage-events-list")).toHaveCount(0);
    await expect(page.getByTestId("admin-people-table")).toHaveCount(0);

    // Opening a section is a navigation, so the URL follows...
    await openSection(page, "office", "events");
    await expect(page).toHaveURL(/\/office\/events$/);
    await expect(page.getByTestId("admin-manage-events-list")).toBeVisible();
    await expect(page.getByTestId("admin-clubs-list")).toHaveCount(0);

    // ...which means Back steps between sections rather than leaving the screen.
    await page.goBack();
    await expect(page.getByTestId("admin-clubs-list")).toBeVisible();

    // A reload comes back to the same section.
    await page.goForward();
    await page.reload();
    await expect(page.getByTestId("admin-manage-events-list")).toBeVisible();

    // The site's admin has every section the office has built, in the order of the work.
    expect(await listedSections(page, "office")).toEqual([
      "overview",
      "clubs",
      "series",
      "events",
      "people",
      "accounts",
      "news",
      "media",
      "feedback",
    ]);
    // The jury tools have an office of their own (#91), not a section here.

    // An unknown section opens the office's overview instead of erroring.
    await page.goto("/office/nonsense");
    await expect(page).toHaveURL(/\/office$/);
    await expect(page.getByTestId("workspace-content-office-overview")).toBeVisible();
    await expectNoSidewaysScroll(page, testInfo);
  });

  test("the old /admin addresses redirect to the office, query and all", async ({ page }) => {
    await signIn(page, ADMIN);
    await page.goto("/admin?tab=clubs");
    await expect(page).toHaveURL(/\/office\/clubs$/);
    await expect(page.getByTestId("admin-clubs-list")).toBeVisible();

    await page.goto("/admin?tab=sailors&sort=-last_name");
    await expect(page).toHaveURL(/\/office\/people\?sort=-last_name$/);
    await expect(page.getByTestId("admin-people-table")).toBeVisible();

    await page.goto("/admin?tab=nonsense");
    await expect(page).toHaveURL(/\/office$/);

    await page.goto("/admin/clubs/new");
    await expect(page).toHaveURL(/\/office\/clubs\/new$/);
    await expect(page.getByTestId("admin-clubs-name-input")).toBeVisible();

    await page.goto("/admin");
    await expect(page).toHaveURL(/\/office$/);
    await openUserMenu(page);
    await expect(page.getByTestId("layout-user-menu-office")).toBeVisible();
  });

  test("the site editor's office holds News and Media, and nothing else", async ({ page }) => {
    await signIn(page, "redaktion@sbl.example.com");
    await page.goto("/office");
    expect(await listedSections(page, "office")).toEqual(["overview", "news", "media"]);
    // A section that is not theirs does not exist: its address opens the overview.
    await page.goto("/office/clubs");
    await expect(page).toHaveURL(/\/office$/);
    await expect(page.getByTestId("admin-clubs-list")).toHaveCount(0);
    await page.goto("/office/clubs/new");
    await expect(page.getByTestId("admin-access-error")).toBeVisible();
  });

  test("a series' manager has no office — their series is organized in its own context", async ({ page }) => {
    // The seed's series manager: the 2. Liga 2026 and the 1. Liga's 2027 draft. Until #32
    // they had /admin's Series and Events tabs; that work is in the series' context now.
    await signIn(page, "serie@sbl.example.com");
    await page.goto("/office/series");
    await expect(page.getByTestId("office-not-found")).toBeVisible();
    await openUserMenu(page);
    await expect(page.getByTestId("layout-user-menu-mySpace")).toBeVisible();
    await expect(page.getByTestId("layout-user-menu-office")).toHaveCount(0);
  });
});

describeStory("A-13: every long list pages, sorts and searches — in the URL", () => {
  test("a page, a sort and a search can be linked and survive a reload", async ({
    page,
  }, testInfo) => {
    await signIn(page, ADMIN);
    await openOffice(page, testInfo, "people");

    const table = page.getByTestId("admin-people-table");
    // The name cell, not the whole row: the row also carries the email and the number of
    // registrations, and reading a name out of all three is how this test first searched
    // the sailor list for the word "registration".
    const firstName = () => table.locator("tbody tr").first().locator("td").first();

    // The seed registers a couple of hundred sailors, so there is a second page at all.
    await expect(page.getByTestId("admin-people-pager")).toBeVisible();
    const firstOnPageOne = await firstName().textContent();

    // Paging is a URL change, so the page someone is on can be sent to someone else.
    await page.getByTestId("admin-people-pager-next").click();
    await expect(page).toHaveURL(/[?&]page=2/);
    await expect(firstName()).not.toHaveText(firstOnPageOne ?? "");

    // ...and it survives a reload, which is the whole reason it is in the URL and not in
    // component state.
    const onPageTwo = await firstName().textContent();
    await page.reload();
    await expect(page).toHaveURL(/[?&]page=2/);
    await expect(firstName()).toHaveText(onPageTwo ?? "");

    // Sorting is the server's, announced to a screen reader, and lands in the URL too.
    await page.getByTestId("admin-people-sort-last_name").click();
    await expect(page).toHaveURL(/[?&]sort=last_name/);
    // A new sort goes back to the first page: page two of the old order means nothing.
    await expect(page).not.toHaveURL(/[?&]page=2/);
    await expect(
      table.locator("th").filter({ hasText: /./ }).first(),
    ).toHaveAttribute("aria-sort", "ascending");

    // Clicking the same column again turns it around rather than clearing it.
    await page.getByTestId("admin-people-sort-last_name").click();
    await expect(page).toHaveURL(/[?&]sort=-last_name/);

    // Searching is the server's as well — the result may be a single row out of hundreds,
    // which a client-side filter over one page could never find.
    const someone = (await firstName().textContent())?.trim().split(/\s+/).pop() ?? "";
    // The search covers name and email, so the word is somewhere in the row — "ASVW"
    // names a treasurer and is in every ASVW address.
    const firstRow = () => table.locator("tbody tr").first();
    await page.getByTestId("admin-people-search-input").fill(someone);
    await expect(page).toHaveURL(new RegExp(`[?&]q=${encodeURIComponent(someone)}`));
    await expect(firstRow()).toContainText(someone, { ignoreCase: true });

    // A deep link carries all three at once — the state this story exists for.
    await page.goto(`/office/people?sort=-last_name&q=${encodeURIComponent(someone)}`);
    await expect(page.getByTestId("admin-people-search-input")).toHaveValue(someone);
    await expect(firstRow()).toContainText(someone, { ignoreCase: true });

    await expectNoSidewaysScroll(page, testInfo);
  });
});

describeStory("A-6: the club picker searches every club, not the first hundred", () => {
  test("a club past the hundredth is found by typing and picked", async ({ page, request }) => {
    // #87: the picker loaded one page of clubs (the server's cap, 100) and filtered it in
    // the browser, so a club after the hundredth could not be picked. 101 clubs whose
    // names sort after every other: the last one is past the hundredth however many the
    // stack already holds.
    const admin = await bearer(request, ADMIN);
    const stamp = `${Date.now()}`.slice(-7);
    let last = 0;
    for (let n = 1; n <= 101; n++) {
      last = (await newClub(request, admin, `Zz Picker ${String(n).padStart(3, "0")} ${stamp}`, `ZP${n}x${stamp}`)).id;
    }

    await signIn(page, ADMIN);
    await page.goto("/office/series/new");
    const picker = "admin-series-clubs-select";
    await page.getByTestId(`${picker}-filter-input`).fill(`Zz Picker 101 ${stamp}`);
    await page.getByTestId(`${picker}-available-${last}`).click();
    await expect(page.getByTestId(`${picker}-selected-${last}`)).toBeVisible();

    // The chosen club keeps its row when the search moves on to something else.
    await page.getByTestId(`${picker}-filter-input`).fill("nothing matches this");
    await expect(page.getByTestId(`${picker}-available-empty`)).toBeVisible();
    await expect(page.getByTestId(`${picker}-selected-${last}`)).toContainText(`Zz Picker 101 ${stamp}`);
  });
});

describeStory("Z-2: access is a relation tuple, written and deleted one at a time", () => {
  test("a race officer for one event is granted from the Accounts tab and revoked again", async ({
    page,
  }, testInfo) => {
    await signIn(page, ADMIN);
    // The seeded guest holds nothing, so what this test writes is the only line there.
    const listed = await page.request.get("/api/auth/users?q=gast%40sbl.example.com", {
      headers: await bearer(page.request, ADMIN),
    });
    const guest = (await listed.json()).items[0] as { id: number; tuples: unknown[] };
    expect(guest.tuples).toHaveLength(0);

    await openOffice(page, testInfo, "accounts");
    await page.getByTestId("admin-accounts-search-input").fill("gast@sbl.example.com");
    const tuples = page.getByTestId(`admin-accounts-tuples-${guest.id}`);
    await expect(tuples).toBeVisible();

    // Object type, then relation, then the object — and the relations offered are the
    // ones the model defines for that type, so "race_officer" is there for an event.
    await page.getByTestId(`admin-accounts-tuple-add-${guest.id}`).click();
    await page.getByTestId(`admin-accounts-tuple-type-${guest.id}`).selectOption("event");
    await page.getByTestId(`admin-accounts-tuple-relation-${guest.id}`).selectOption("race_officer");
    const object = page.getByTestId(`admin-accounts-tuple-object-${guest.id}`);
    await expect(object.locator("option")).not.toHaveCount(1);
    await object.selectOption({ index: 1 });
    await page.getByTestId(`admin-accounts-tuple-submit-${guest.id}`).click();

    const line = tuples.locator('[data-testid^="admin-accounts-tuple-"]:not([data-testid*="-add-"]):not([data-testid*="-form-"])');
    await expect(line).toHaveCount(1);
    await expect(tuples.getByTestId(`admin-accounts-tuple-add-${guest.id}`)).toBeVisible();

    // Deleting is per tuple — the line goes, and nothing else about the account changes.
    await tuples.locator('[data-testid^="admin-accounts-revoke-"]').click();
    await expect(line).toHaveCount(0);
    const after = await page.request.get(`/api/auth/users/${guest.id}`, {
      headers: await bearer(page.request, ADMIN),
    });
    expect(((await after.json()) as { tuples: unknown[] }).tuples).toHaveLength(0);
  });
});

describeStory("V-12/V-4/VA-6: a team manager manages their own squad", () => {
  /** A seeded account holding `team_manager`, found rather than hardcoded.
   *
   *  The seed builds its names from a generated list, so `roden.nanisberg1@asvw.example.com`
   *  is stable only until someone touches `app/seed_users.py`. `/api/dev/users` is the same
   *  list the role switcher reads, and asking it keeps this spec pinned to the *role*
   *  rather than to one person's name. */
  async function aTeamManager(page: Page): Promise<string> {
    const response = await page.request.get("/api/dev/users");
    expect(response.ok(), "is SBL_DEV_LOGIN=true?").toBeTruthy();
    const accounts = (await response.json()) as { email: string; roles: string[] }[];
    // A team manager who is not also the club's admin — an admin holds `team_manager` too,
    // but may do what this story says a team
    // manager may not (Story V-4: no *New person*).
    // The test club's (ASVW, whose squad the practice season built) — other specs make team
    // managers of fresh clubs on the same stack (Journey J-2), and those have no squad here.
    const manager = accounts.find(
      (account) =>
        account.email.endsWith("@asvw.example.com") &&
        account.roles.includes("team_manager") &&
        !account.roles.includes("club_admin"),
    );
    expect(manager, "the seed gives the test club a team manager").toBeTruthy();
    return manager!.email;
  }

  test("reaches the squad without ever touching an admin route", async ({ page, season2 }, testInfo) => {
    const email = await aTeamManager(page);
    // The club they manage — not the first card: other specs make test people members of
    // further clubs, and on those the squad is read-only.
    const clubId = await managedClub(page.request, email);
    // The practice season's squad of ten again, as it was built: an earlier run on this
    // stack added one to it. The squad is the club's registration for the series.
    const teamId = season2.registrations[String(clubId)];
    const reset = await page.request.put(`/api/admin/teams/${teamId}/members`, {
      headers: await bearer(page.request, ADMIN),
      data: {
        members: season2.squads[String(clubId)].map((id, i) => ({
          person_id: id,
          role: i === 0 ? "helm" : "crew",
        })),
      },
    });
    expect(reset.ok(), await reset.text()).toBeTruthy();
    await signIn(page, email);

    // The defect this story fixes: the permission existed and there was no door. So the
    // claim is about the nav, not about typing a URL.
    await page.goto("/");
    await openUserMenu(page);
    // "My space" is the way in (Story Z-8), the switcher the way on (Story Z-10).
    const link = page.getByTestId("layout-user-menu-mySpace");
    await expect(link).toBeVisible();
    await link.click();
    await expect(page).toHaveURL(/\/me$/);
    await openSwitcher(page);
    await page.getByTestId(`workspace-switcher-club-${clubId}`).click();
    await expect(page).toHaveURL(new RegExp(`/me/club/${clubId}`));

    // The breadcrumb is where a page states its name now (Story A-12), so that is what
    // says the right screen arrived; the squads are a section of the club (Story Z-10).
    await expect(page.getByTestId("layout-breadcrumb")).toBeVisible();
    await openSection(page, "club", "squads");
    // The club's entry with a squad: the practice season's — the real 2026 registrations
    // have none.
    await expect(page.getByTestId(`my-club-team-size-${teamId}`)).toHaveText(/^[1-9]/);
    // The squad is a page of its own inside *Squads*.
    await page.getByTestId(`my-club-team-open-${teamId}`).click();
    await expect(page).toHaveURL(new RegExp(`/me/club/${clubId}/squads/${teamId}$`));
    await expect(page.getByTestId("admin-squad-management")).toBeVisible();
    await expect(page.getByTestId("admin-squad-panes-selected-list")).toBeVisible();

    // Ten is guidance the screen shows, never a rule (Story V-1) — so the hint is there
    // and the panel is usable regardless of what it says.
    await expect(page.getByTestId("admin-squad-size-hint")).toBeVisible();

    // The left pane is a search over the register, and every row says where the person
    // already sails. Not decoration: a person may be registered in several clubs at once,
    // eighteen people in this data share a surname, and the row is the only thing that
    // tells them apart (Story V-1).
    // The practice squad sits at the series' maximum, so nobody on the left is addable —
    // the limit is set per series and enforced (Story V-1). Raise it the way the league
    // office would, then add one.
    const selected = page.getByTestId("admin-squad-panes-selected-list").getByRole("listitem");
    const squad = (await (
      await page.request.get(
        `/api/admin/teams/${teamId}/members`,
        { headers: await bearer(page.request, ADMIN) },
      )
    ).json()) as { series_id: number; squad_max: number; members: unknown[] };
    // Room for exactly one more, so a repeated run never walks the limit up.
    const raised = await page.request.patch(`/api/admin/series/${squad.series_id}`, {
      headers: await bearer(page.request, ADMIN),
      data: { squad_max: squad.members.length + 1 },
    });
    expect(raised.ok(), await raised.text()).toBeTruthy();
    await page.reload();
    await expect(selected.first()).toBeVisible();
    // Each squad member's second line names the matchdays they are lined up for, as the
    // left side names where someone sails.
    await expect(page.locator('[data-testid^="admin-squad-panes-selected-detail-"]').first()).not.toBeEmpty();
    const before = await selected.count();
    // A squad takes only the club's own people (Story V-4): those of other clubs are on the
    // left, greyed with that reason, never a button.
    // Another club's code, a 2. Liga club like ASVW: the practice season's sailors are
    // `Alice2 DTYC P2`, so this finds only them.
    await page.getByTestId("admin-squad-panes-filter-input").fill("DTYC");
    await expect(
      page.locator('[data-testid^="admin-squad-panes-available-taken-"]').first(),
    ).toBeVisible();
    // A new person is a member of the club, and who is in the club is its admin's to
    // decide, never the team manager's (Story V-4, decided 2026-10-28): no *New person*
    // here. The club's admin — the league office stands in — adds one, and the team
    // manager finds them on the left and moves them into the draft.
    await expect(page.getByTestId("admin-squad-new-person")).toHaveCount(0);
    const tag = Date.now().toString(36);
    const created = await page.request.post("/api/admin/people", {
      headers: await bearer(page.request, ADMIN),
      data: { first_name: "Nele", last_name: `Neu${tag}`, email: `nele.${tag}@example.com`, club_id: clubId },
    });
    expect(created.ok(), await created.text()).toBeTruthy();
    const nele = ((await created.json()) as { id: number }).id;
    await page.getByTestId("admin-squad-panes-filter-input").fill(`Neu${tag}`);
    await page.getByTestId(`admin-squad-panes-available-${nele}`).click();
    await expect(selected).toHaveCount(before + 1);
    // Moved, not yet written — Save is what writes the list, as for the clubs of an event.
    await expect(page.getByTestId("admin-squad-unsaved")).toBeVisible();
    await page.getByTestId("admin-squad-save").click();
    await expect(page.getByTestId("admin-squad-message-success")).toBeVisible();

    // Story A-10: this screen is used on a phone at least as often as the admin one.
    await expectNoSidewaysScroll(page, testInfo);
  });

  test("creates an event their club hosts in My space, without an office", async ({ page }) => {
    // Story VA-6 (decided 2026-10-24): a club's leadership — its admin, not the team
    // manager (review 4.1) — creates an event their club hosts outside a series. Since #32
    // (Story A-11) that is /me/event/new — they have no league office, and the office's
    // address passes them on.
    await signIn(page, "board@asvw.example.com");
    await page.goto("/office/events/new");
    await expect(page).toHaveURL(/\/me\/event\/new$/);
    await expect(page.getByTestId("admin-events-title-input")).toBeVisible();
    await expect(page.getByTestId("admin-events-catalog-select")).toBeVisible();
    await page.goto("/office");
    await expect(page.getByTestId("office-not-found")).toBeVisible();
    await openUserMenu(page);
    await expect(page.getByTestId("layout-user-menu-office")).toHaveCount(0);
  });
});

describeStory("A-1/V-3: clubs and their crests", () => {
  test("a created club appears in the admin list and is not public yet", async ({ page }, testInfo) => {
    await signIn(page, ADMIN);
    const name = uniqueTitle("E2E Sailing Club");

    await openOffice(page, testInfo, "clubs");
    // Creating is its own page, reached from the "＋" top-right of the list.
    await page.getByTestId("admin-clubs-new-button").click();
    await expect(page).toHaveURL(/\/office\/clubs\/new$/);
    await page.getByTestId("admin-clubs-name-input").fill(name);
    // Unique, because the club's URL is built from its abbreviation: a fixed one collides
    // with the club a previous run created and the create fails with a 409.
    await page.getByTestId("admin-clubs-short-name-input").fill(`E${Date.now() % 100000}`);
    await page.getByTestId("admin-clubs-city-input").fill("Kiel");
    await page.getByTestId("admin-clubs-create-button").click();

    await expect(page.getByTestId("admin-clubs-create-message-success")).toBeVisible();
    // Back on the tab, the new club is in the list.
    await page.getByTestId("admin-clubs-back-button").click();
    await expect(page).toHaveURL(/\/office\/clubs$/);
    // A page of every club, in name order: the new one is found by the server's search.
    await page.getByTestId("admin-clubs-search-input").fill(name);
    const row = page
      .getByTestId("admin-clubs-list")
      .getByRole("listitem")
      .filter({ hasText: name });
    await expect(row).toHaveCount(1);
    // The upload button is there whether or not a crest exists — a club without one has
    // no placeholder invented for it (Story V-3).
    await expect(row.getByRole("button").first()).toBeVisible();

    // A club appears publicly only when enrolled in a current series, so the one just
    // created must not be in the public list. Asserting a *count* here would drift as soon
    // as this spec has ever run before; asserting this club's absence is the real claim.
    await page.goto("/clubs");
    await expect(page.getByTestId("clubs-list")).toBeVisible();
    await expect(page.getByTestId("clubs-list").getByText(name, { exact: true })).toHaveCount(0);
  });
});

describeStory("VA-8: a series is published the same way", () => {
  test("a new series starts as a draft and the row publishes it", async ({ page }, testInfo) => {
    await signIn(page, ADMIN);
    const name = uniqueTitle("E2E Trophy");

    await openOffice(page, testInfo, "series");
    // Creating is its own page, reached from the "＋" top-right — the same shape as every
    // admin list.
    await page.getByTestId("admin-series-new-button").click();
    await expect(page).toHaveURL(/\/office\/series\/new$/);
    await page.getByTestId("admin-series-name-input").fill(name);
    await page.getByTestId("admin-series-year-input").fill("2027");
    await page.getByTestId("admin-series-create-button").click();
    await expect(page.getByTestId("admin-series-create-message-success")).toBeVisible();
    await page.getByTestId("admin-series-back-button").click();
    await expect(page).toHaveURL(/\/office\/series$/);
    await page.getByTestId("admin-series-search-input").fill(name);

    const row = page
      .getByTestId("admin-series-list")
      .getByRole("listitem")
      .filter({ hasText: name });
    await expect(row).toHaveCount(1);
    const seriesId = (await row.getAttribute("data-testid"))!.replace("admin-series-row-", "");

    await expect(page.getByTestId(`admin-series-publication-${seriesId}`)).toHaveText("Draft");
    await page.getByTestId(`admin-series-publish-button-${seriesId}`).click();
    await expect(page.getByTestId(`admin-series-publication-${seriesId}`)).toHaveText("Public");
  });
});
