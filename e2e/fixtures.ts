import { readFileSync } from "node:fs";

import { type APIRequestContext, type Browser, type BrowserContext, type Page, test as base } from "@playwright/test";
import * as allure from "allure-js-commons";

/** The `test` every spec here imports — Playwright's, pointed at this worker's own stack.
 *
 * The suite used to run on one worker because every spec talks to one database and
 * `lifecycle.spec.ts` writes to it: run two at once and a test reads a list while another
 * is changing it. Ordering those writes is not possible and not the point — the fix is to
 * stop sharing the data. `scripts/dev-stack.sh --workers N` runs N stacks, each with its
 * own Postgres database (`sbl_e2e_<i>`), and this hands worker *i* the *i*-th of them.
 *
 * `baseURL` is an option fixture, which is why this works at all: a worker cannot change
 * `use.baseURL` in the config, but it can override the fixture that provides it, and every
 * spec navigates with relative paths.
 */
/** The practice season (`app/practice.py`): a published series of a division's real
 *  clubs in the league `practice`, a squad of ten per club, and a final, a live and a
 *  planned act with crews and results. The seed has nothing invented, so a test that
 *  needs a squad, a crew or a live act asks for this. Club ids are keys as strings. */
export type Season = {
  label: string;
  series: number;
  final: number;
  live: number;
  planned: number;
  squads: Record<string, number[]>;
  registrations: Record<string, number>;
};

async function practiceSeason(request: APIRequestContext, level: 1 | 2): Promise<Season> {
  // Built by the first call on this stack, read by every later one (`/api/dev`).
  const response = await request.post(`/api/dev/season?level=${level}`);
  if (!response.ok()) throw new Error(`practice season: ${response.status()} ${await response.text()}`);
  return (await response.json()) as Season;
}

/** A season before its first race (`app/practice.py::pre_season`): its own league, a
 *  published series with two planned acts (dates, venue, host) and six clubs entered, and
 *  not one race started (Story B-14). */
export type PreSeason = { league: string; label: string; series: number; acts: number[]; clubs: number[] };

/** The moment the stack's world is at: the seed's calendar, as the pytest suite's
 *  (`api/tests/conftest.py::TODAY`). `scripts/dev-stack.sh` starts the seed and the API with
 *  their clock set to it; every browser of the suite gets the same date here, still
 *  ticking and with real timers (`clock.setSystemTime`, not `install`). The browser reads
 *  "this year" too — the series a club may apply for (`ClubApplications`) — and on
 *  2027-01-01 the wall clock left the seed's year and the suite went red.
 *  A walk of another site (`E2E_BASE_URL`, staging) keeps the real clock: its data is real.
 *  `api/tests/unit/test_suite_clock.py` holds this, the stack's and the suite's together. */
export const E2E_TODAY = process.env.E2E_TODAY ?? "2026-12-15T12:00:00Z";

/** "Now" on the site under test, for a spec that sends dates or years to it: the stack's
 *  calendar ticking on from `E2E_TODAY`, or the real clock for a walk of another site. */
const calendarOffset = process.env.E2E_BASE_URL ? 0 : Date.parse(E2E_TODAY) - Date.now();
export function siteNow(): Date {
  return new Date(Date.now() + calendarOffset);
}

/** A guest page after a spec changed, through the API, a public list it has already read.
 *  A guest's browser keeps `/api/clubs`, `/api/posts`, `/api/media`, … for 30 s and may show
 *  them a minute longer (`api/app/http_cache.py`, REVIEW_2027-01 L.7) — nothing the real
 *  site gets wrong: whoever changes the list is signed in, and a signed-in request is never
 *  answered from that cache. Only a spec plays both, editor through `page.request` and guest
 *  through `page`. This makes the guest one who has not looked yet (a fresh browser does the
 *  same, as the journeys' visitors do). Reload alone keeps it: Chromium revalidates only
 *  the document on a reload, not what the page fetches. Both projects are Chromium. */
export async function forgetKeptAnswers(page: Page): Promise<void> {
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("Network.clearBrowserCache");
  await cdp.detach();
}

async function onTheStacksCalendar(context: BrowserContext): Promise<void> {
  if (!process.env.E2E_BASE_URL) await context.clock.setSystemTime(new Date(E2E_TODAY));
}

/** The journeys open browsers of their own (`browser.newContext`); those get the date too. */
const calendared = new WeakSet<Browser>();
function calendarEveryContext(browser: Browser): void {
  if (calendared.has(browser)) return;
  calendared.add(browser);
  const newContext = browser.newContext.bind(browser);
  browser.newContext = async (...args) => {
    const context = await newContext(...args);
    await onTheStacksCalendar(context);
    return context;
  };
}

export const test = base.extend<
  { allureNoStory: void; season: Season; season2: Season; preSeason: PreSeason },
  { stackBaseURL: string; calendar: void }
>({
  /** The 1. Liga's clubs' practice season. */
  season: async ({ request }, use) => {
    await use(await practiceSeason(request, 1));
  },
  /** The 2. Liga's — the test club ASVW's; its planned act is ASVW's to host. */
  season2: async ({ request }, use) => {
    await use(await practiceSeason(request, 2));
  },
  preSeason: async ({ request }, use) => {
    const response = await request.post("/api/dev/pre-season");
    if (!response.ok()) throw new Error(`pre-season: ${response.status()} ${await response.text()}`);
    await use((await response.json()) as PreSeason);
  },
  // A test in no story group ("Foundations") lands in Allure's "(no story)" group, the
  // same one the backend's story-less tests go to — rather than loose at the report's root.
  allureNoStory: [
    async ({}, use, testInfo) => {
      if (!testInfo.tags.some((tag) => /^@[A-Z]+-\d+$/.test(tag))) {
        await allure.story("(no story)");
      }
      await use();
    },
    { auto: true },
  ],
  // Worker-scoped: computed once per worker rather than per test.
  stackBaseURL: [
    async ({}, use, workerInfo) => {
      // `parallelIndex`, **not** `workerIndex`. `workerIndex` counts every worker the run
      // has ever started and keeps climbing as workers are replaced after a failure — it
      // reached 5187 here, addressing servers that were never started. `parallelIndex` is
      // the slot, 0 .. workers-1, which is what "the n-th stack" means.
      // `E2E_WEB_PORT` moves the first stack, for a run beside one already on 5173.
      // `E2E_BASE_URL` points every worker at one site instead — staging, for the journeys
      // tagged `@staging` (scripts/staging-journeys.sh).
      if (process.env.E2E_BASE_URL) return use(siteToWalk(process.env.E2E_BASE_URL));
      await use(`http://127.0.0.1:${Number(process.env.E2E_WEB_PORT ?? 5173) + workerInfo.parallelIndex}`);
    },
    { scope: "worker" },
  ],
  baseURL: async ({ stackBaseURL }, use) => {
    await use(stackBaseURL);
  },
  calendar: [
    async ({ browser }, use) => {
      calendarEveryContext(browser);
      await use();
    },
    { scope: "worker", auto: true },
  ],
  context: async ({ context }, use) => {
    await onTheStacksCalendar(context);
    await use(context);
  },
});

export { expect } from "@playwright/test";

/** Every story's title and place, every journey, and every journey step with its story —
 * generated by `scripts/check-docs.py --fix`. */
type Entry = { title: string; role: string; phase: string; file: string; anchor: string; story?: string };
const STORIES: Record<string, Entry> = JSON.parse(
  readFileSync(new URL("../docs/stories.json", import.meta.url), "utf-8"),
);
const REPOSITORY = "https://github.com/gundramleifert/segel-bundesliga/blob/main";

/** Labels each test of a group for Allure (evidence mode writes `allure-results/`): each
 * story, its role and its phase — the same labels the backend tests get from
 * `api/tests/conftest.py`. Without the Allure reporter these calls do nothing. */
function labelStories(ids: string[]): void {
  test.beforeEach(async () => {
    for (const id of ids) {
      const story = STORIES[id];
      if (!story) continue;
      await allure.epic(story.role);
      await allure.feature(story.phase);
      await allure.story(`${id} · ${story.title}`);
      await allure.tag(id);
      await allure.link(`${REPOSITORY}/${story.file}#${story.anchor}`, id);
    }
  });
}

/** The story IDs at the start of a describe title: "VA-8/VA-9: from a draft …". */
const STORY_TITLE = /^([A-Z]+-\d+(?:\/[A-Z]+-\d+)*): /;

/** `test.describe` for a group of tests that covers user stories — tagged with them.
 *
 * The title stays the one place a spec names its stories, as it always did; this turns
 * those IDs into Playwright tags (`@VA-8`, `@VA-9`). The HTML report then filters by story
 * (one click on a tag), `--grep @VA-8` runs one story's tests, and the evidence report
 * (`EVIDENCE=1`) shows each story's videos together. A title without IDs is refused
 * rather than quietly left untagged, and `scripts/check-docs.py` checks every ID is a
 * real story. A group that covers no story ("Foundations") uses plain `test.describe`.
 */
export function describeStory(title: string, body: () => void): void {
  const match = STORY_TITLE.exec(title);
  if (!match) {
    throw new Error(`describeStory: "${title}" must start with its story IDs, e.g. "VA-8/VA-9: …"`);
  }
  const ids = match[1].split("/");
  test.describe(title, { tag: ids.map((id) => `@${id}`) }, () => {
    labelStories(ids);
    body();
  });
}

/** `test.describe` for a **journey** (`docs/journeys/`): several stories in the order they
 * really happen, walked by one long test.
 *
 * Tagged `@J-1` like a story group, so the report and `--grep "@J-1\b"` find it. The title
 * may name the path it walks after a dash ("J-5: … — minor crew"), so one journey can have
 * several walks. Inside it, every stretch of the walk is a `step()`, and
 * `scripts/check-docs.py` checks those steps follow the journey's table.
 */
export function describeJourney(title: string, body: () => void, options: { staging?: boolean } = {}): void {
  const match = /^(J-\d+): /.exec(title);
  if (!match) {
    throw new Error(`describeJourney: "${title}" must start with its journey ID, e.g. "J-1: …"`);
  }
  // `staging`: the walk needs nothing of `/api/dev` — it signs in by mail (`e2e/mailbox.ts`)
  // and makes its own data — so `scripts/staging-journeys.sh` walks it on staging too.
  const tag = [`@${match[1]}`, ...(options.staging ? ["@staging"] : [])];
  test.describe(title, { tag }, () => {
    labelStories([match[1]]);
    body();
  });
}

/** One step of a journey: its step ID (`J-5.4`), and what happens in it.
 *
 * Playwright's `test.step` underneath, titled "J-5.4 · V-2: team manager names the crew" —
 * the story looked up in `docs/stories.json` — so the step is a chapter of the trace
 * (evidence mode, `EVIDENCE=1`) and a failure names the step it happened in. The story is
 * also recorded as an annotation and an Allure label, which puts the walk under that story
 * in both reports.
 */
export async function step<T>(stepId: string, what: string, body: () => Promise<T>): Promise<T> {
  if (!/^J-\d+\.\d+$/.test(stepId)) {
    throw new Error(`step: "${stepId}" is not a journey step, e.g. "J-5.4"`);
  }
  const story = STORIES[stepId]?.story;
  if (story) {
    test.info().annotations.push({ type: "story", description: story });
    const entry = STORIES[story];
    if (entry) {
      await allure.story(`${story} · ${entry.title}`);
      await allure.tag(story);
    }
  }
  return test.step(story ? `${stepId} · ${story}: ${what}` : `${stepId}: ${what}`, body);
}

/** The one outside site a walk may write to: staging. The journeys create clubs, series and
 * people, and publish into a real league for a moment (J-6) — on production that would be
 * the public site, so anything but a staging host is refused before a single request. */
export function siteToWalk(url: string): string {
  const host = new URL(url).hostname;
  if (!host.startsWith("staging.") && host !== "127.0.0.1" && host !== "localhost") {
    throw new Error(`E2E_BASE_URL=${url}: the walks write; only staging or a local stack may be walked`);
  }
  return url;
}
