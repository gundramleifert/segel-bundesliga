# Playwright: reading `localStorage` before the first `goto` throws SecurityError

**Symptom** — A journey that signs in by token passes locally when it runs after other
steps, and fails on staging with `SecurityError: Failed to read the 'localStorage'
property from 'Window': Access is denied for this document.`

**Cause** — A fresh page is `about:blank`, an opaque origin without storage. Any
`page.evaluate(() => localStorage…)` before the page is on the site throws. Locally an
earlier step had already navigated, which hid it.

**Rule** — `goto` the site first, then read or write `localStorage`; or hand a token over
with `context.addInitScript` / the API, as the journeys now do.

**Evidence** — commit 42dfaf9 (J-11's office accepts by token before the page loads).

**Seen** — 2026-12-22.
