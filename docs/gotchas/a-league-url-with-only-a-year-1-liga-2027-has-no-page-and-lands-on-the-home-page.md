# A league URL with only a year (`/1-liga/2027`) has no page and lands on the home page

**Symptom** — A link handed to the user, `https://…/1-liga/2027`, "jumps back to the
start page". No 404, no error.

**Cause** — The league routes are `:league/:year/standings`, `:league/:year/season`,
`:league/:year/:act[/:tab]` (`web/src/App.tsx`); a bare `:league/:year` matches none of
them and falls through to the catch-all redirect home. I built the URL from the pattern
in my head instead of from the route table, and did not open it.

**Rule** — A year's page is `/<league>/<year>/season` (or `/standings`). Before giving the
user a URL, open it (curl the SPA is not enough — load it in the browser or check the route
table). Since 2027-01-01 (REVIEW_2027-01 F.10, Story B-27) `/<league>/<year>` goes to the
season when the league has the year, and an unknown path shows *Not found* instead of the
home page — the SPA still answers 200, so only the page tells.

**Evidence** — `web/src/App.tsx` league routes; `docs/site-structure.md` URL table.

**Seen** — 2026-12-31.
