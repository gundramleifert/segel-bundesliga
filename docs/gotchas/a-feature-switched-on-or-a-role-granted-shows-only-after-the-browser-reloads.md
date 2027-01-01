# A feature switched on, or a role granted, shows only after the browser reloads

**Symptom** — `SBL_FEATURES` now lists `jury`, or a person was just granted a role — and
the open browser still shows no jury office, no new section. Pressing F5 fixes it.

**Cause** — Features come from `/environment.js`, read once when the page loads
(`web/src/lib/features.ts`), and the web container only writes it at start. The user menu's
contexts are cached five minutes without refetch on focus (`UserMenu.tsx`,
`useMyContexts` staleTime). I first suspected the grant or the flag was wrong.

**Rule** — After changing `SBL_FEATURES` restart the web container, then tell the user to
reload; after a grant, tell them to reload before looking. Check the server side
(`/environment.js`, `GET /api/me/contexts`) before doubting the change.

**Evidence** — `web/src/lib/features.ts`; `web/src/components/UserMenu.tsx` (staleTime
5 min, `refetchOnWindowFocus: false`); sessions 2026-12-22 (jury on staging, a new jury
organizer's view).

**Seen** — 2026-12-22.
