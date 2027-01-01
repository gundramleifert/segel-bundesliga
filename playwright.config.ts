import { defineConfig, devices } from "@playwright/test";

/** E2E tests run against the actually running application.
 *
 * Prerequisites: the backend on 8000 and Vite on 5173. Neither is started here on purpose,
 * so that a failing test is never misread as "the server wasn't there" —
 * `reuseExistingServer` would paper over exactly that.
 *
 * The locale is pinned to `en-US`. English is the source language, so pinning it keeps the
 * assertions comparing against strings that live in `en/*.json` rather than against a
 * translation; the language switcher gets its own test instead (`visitor.spec.ts`).
 *
 * **Evidence mode** (`EVIDENCE=1`, or `pnpm e2e:evidence`): every test records a video, a
 * final screenshot and a full trace, and the run writes an HTML report to
 * `e2e-evidence/report/` plus Allure results to `allure-results/` — what was shown, step
 * by step, for each story a test names. `scripts/allure-report.sh` adds the backend's
 * results and renders both into one report.
 * Off by default because it roughly doubles the run and writes hundreds of megabytes; a
 * normal run keeps only a trace of a retried failure.
 */
const evidence = !!process.env.EVIDENCE;

export default defineConfig({
  testDir: "./e2e",
  // Parallel, with **one stack per worker**. The shared data was the problem — every spec
  // talked to one database and `lifecycle.spec.ts` writes to it, so a second worker read
  // lists while the first changed them. `scripts/dev-stack.sh --workers 4` runs four
  // backends over four Postgres databases and four web servers, and `e2e/fixtures.ts`
  // points each worker at its own. One shared database would not be safe on any engine:
  // it is the data, not the engine.
  //
  // Start fewer stacks than this and the extra workers have no server to talk to, so the
  // number here and the one passed to `dev-stack.sh` belong together.
  fullyParallel: true,
  workers: 4,
  forbidOnly: !!process.env.CI,
  // CI retries a red test once and **fails the run when the retry passes** (REVIEW_2027-01
  // T.1): a flake stays red, so it is seen and fixed instead of turning green unnoticed —
  // while the retry still records the trace (`on-first-retry`) that shows what went wrong.
  // Not retries 0: then a flake would look exactly like a real failure, without a trace.
  retries: process.env.CI ? 1 : 0,
  failOnFlakyTests: !!process.env.CI,
  reporter: evidence
    ? [
        ["list"],
        ["html", { outputFolder: "e2e-evidence/report", open: "never" }],
        // The same results for Allure, beside the backend's (`scripts/allure-report.sh`):
        // stories come from the describe helpers in `e2e/fixtures.ts`, videos, screenshots
        // and traces are attached as they are recorded.
        ["allure-playwright", { resultsDir: "allure-results", detail: true }],
      ]
    : process.env.CI
      ? "github"
      : [["list"]],
  // Beside the report, not inside it: the HTML reporter empties its own folder first.
  outputDir: evidence ? "e2e-evidence/artifacts" : "test-results",
  use: {
    baseURL: "http://127.0.0.1:5173",
    locale: "en-US",
    // An automated run has no business animating. The site's own smooth scrolling is
    // already behind `prefers-reduced-motion` (see `web/src/index.css`), and this is the
    // browser stating that preference: without it, every scroll-into-view is an animation
    // and the element under the click point keeps changing while Playwright waits for the
    // target to be "stable" — which is how a working button looks like a broken one.
    // Under `contextOptions`: as of Playwright 1.62 that is where this lives, and a
    // top-level `reducedMotion` is accepted by the config loader but has no effect.
    contextOptions: { reducedMotion: "reduce" },
    trace: evidence ? "on" : "on-first-retry",
    video: evidence ? "on" : "off",
    screenshot: evidence ? "on" : "off",
  },
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"] } },
    // The site is read mostly on phones — that belongs in the tests. And the admin screens
    // are used on one too: `lifecycle.spec.ts` runs here as well, which is what keeps Story
    // A-10 closed. It was skipped here for exactly as long as the admin rows were unusable
    // at 412 px (every click refused with "…intercepts pointer events"); putting it back is
    // the fix's own regression test.
    { name: "mobile", use: { ...devices["Pixel 7"] } },
  ],
});
