# A guest browser keeps a public list 30 s, so a journey's visitor who looked before the change is shown the old list — and the e2e stack hid it behind its travelled clock

**Symptom** — On staging, J-2.10 waits for `club-card-<id>` until the test times out (the
page says "No clubs match your search"), and J-6.8 waits for `site-news-<slug>` until the
test times out, reported as `apiRequestContext.delete: Target page, context or browser has
been closed` from the `finally` clean-up. Locally, with `scripts/dev-stack.sh`, both green.

**Cause** — `app/http_cache.py` (REVIEW_2027-01 L.7) lets a guest's browser keep
`/api/clubs?q=…` and `/api/posts?…` for `max-age=30, stale-while-revalidate=60`. The
journey's visitor asked the same URL moments before (J-2.2/J-2.8 "not listed", J-6.4 "the
draft is not listed"), so the later step was answered from the browser's cache and nothing
refetches it. The stack hid it: its API runs on a travelled clock (time-machine at
`E2E_TODAY`), uvicorn writes `Date` from that clock, and the browser computes an answer's
age from `Date` against its real network clock — weeks old on arrival, so never kept. What
misled: "the stack's clock is 2026-12-15, staging's is 2027" pointed at `current_year`.

**Rule** — A journey step that expects a change on a public list must not reuse a guest
browser that read the same list before it, within 90 s: the "not yet" check uses a browser
of its own, or the "now" step a fresh one. A spec that must keep its page calls
`forgetKeptAnswers(page)` (`e2e/fixtures.ts`) after the change; `page.reload()` is not
enough — Chromium revalidates only the document, not what the page fetches (R-1, R-3, 2027-01-01). The stack now starts uvicorn with
`--no-date-header`, so it keeps public answers as staging does — a travelled clock must
never reach a header the browser interprets.

**Evidence** — `curl -sD- https://staging.deutsche-segelliga.de/api/clubs` (`cache-control:
public, max-age=30, stale-while-revalidate=60`); with `--no-date-header` the unchanged
`journey-club.spec.ts` and `journey-press.spec.ts` fail locally exactly as on staging
(same steps, same timeouts), and pass with the fresh browsers.

**Seen** — 2027-01-01
