# A league URL with only a year (`/1-liga/2027`) has no page and lands on the home page

**Symptom** — A link handed to the user, `https://…/1-liga/2027`, "jumps back to the
start page". No 404, no error.

**Cause** — The league routes are `:league/:year/standings`, `:league/:year/season`,
`:league/:year/:act[/:tab]` (`web/src/App.tsx`); a bare `:league/:year` matches none of
them and falls through to the catch-all redirect home. I built the URL from the pattern
in my head instead of from the route table, and did not open it.

**Rule** — A year's page is `/<league>/<year>/season` (or `/standings`). Before giving the
user a URL, open it (curl the SPA is not enough — load it in the browser or check the route
table); a redirect home is what an unknown path looks like here.

**Evidence** — `web/src/App.tsx` league routes; `docs/site-structure.md` URL table.

**Seen** — 2026-12-31.
