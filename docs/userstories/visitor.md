# Visitor and Fans

Part of the [user stories](README.md); the format, the status marks and the
identifier rule are explained there.

Most readers never sign in. Standings, results, pairing lists, club and sailor pages are
public, and the site is read mostly on a phone at the harbour.

## Standings and results

### B-1 ● View league standings
As a **fan** I want to **see the current league standings**,
so that I **know where my team stands**.

Acceptance criteria:
- All 18 teams, places 1–18, fewer points rank higher.
- For each matchday, the position achieved there is visible.
- A not yet sailed matchday does not count.
- **The ranking comes first.** The matchdays used to sit above it as a grid of cards, with
  the series' free-text description above that and a paragraph explaining low-point
  scoring below — so the ranking, which is the one thing a league table is opened for,
  started below the fold. The description and the paragraph are gone for good.
- **Two named blocks: "Results", then "Events".** The matchday cards are back, but below
  the table. There they are the step a reader takes *after* the numbers rather than an
  obstacle in front of them, and the page states what each block is — the page's own name
  is the breadcrumb's (Story A-12), so these are `h2`s, not a second title.
- **Each act column heading also links to its matchday.** A reader looking at one column of
  positions wants that matchday, and the cards below answer a different question ("where
  and when"). The heading is narrow ("Act 2"), so the event's full name is its tooltip.
- **Since issue #14 a series in a league has its table on the league's standings page**
  (Story B-14), one division under the other — the same table as here, a column per act
  leading to that act's results (`components/StandingsTable.tsx`). A series in no league
  keeps this page at `/series/:id`. For a few hours after the rebuild the league page
  showed each division as a list whose rows opened to their places per act, as the
  prototype did; a list is not a league table, and the table came back.
- The scoring rule is not explained on the page. A "did not sail" cell says so in its own
  tooltip, which is where the question is actually asked; a permanent paragraph restating
  it was read once and skipped thereafter.
- **A table wider than the screen says so and keeps its first columns**: it scrolls in its
  own box, the edge with more behind it shaded, a line under it saying it scrolls; rank and
  club (a race's number and flight in the pairing list and results) stay in place while the
  rest scrolls under them (`TableFrame`, REVIEW_2027-01 L.12).

Tests: `api/tests/stories/test_visitor.py::TestSeriesTable`,
`e2e/visitor.spec.ts::B-1/B-14: as a fan I see the series standings`

### A-5 ● Series standings with substitute score
As a **fan** I want to **see a series table that is correct even with missing clubs**.

Normally, the same clubs compete in all acts. But a club can participate in Act 1 and not
in Act 2.

Acceptance criteria:
- The series table adds up the placings of the acts; fewer is better.
- **Who is missing an act gets participant count + 1.** Same logic as a not-sailed race: not
  participating must never be better than participating and placing last.
- The table shows which acts a team was missing — otherwise its points would be inexplicable.
- A not-yet-sailed act does not count.

Tests: `api/tests/stories/test_scoring_storage.py::TestSeriesStanding`

### A-4 ● Series includes its year
As a **user** I want to **see the year from the name**,
so that **"1st Sailing League" is not ambiguous**.

Acceptance criteria:
- A series is named "1st Sailing League 2026" — **one** name, not two. League and season are
  merged into one term.
- `Series.year` serves sorting and finding the current year, not naming.
- A **future year** does not switch the public page: "DSBL 2027" is created in 2026 so you
  can assign to it.

The **number of the act** belongs to the event, not the series: `Event.matchday`. An event
without a series has none.

Tests: `api/tests/stories/test_series_assignment.py::TestSeriesNaming`

### B-2 ● Review matchday results
As a **fan** I want to **review how a matchday turned out**,
so that I **can understand the course of events**.

Acceptance criteria:
- Complete daily standings across 18 teams; each team sailed once in 16 flights.
- The points are broken down by race, and the sum gives the overall standings.
- A running matchday shows an interim standing, a planned one shows no results yet.
- The **points per flight** come from the server (`EventStandingRow.points_by_flight`, keyed
  by flight number, summed from each race's own flight), and the event says how many races
  a flight has (`EventOut.races_per_flight`). The page used to rebuild flights from race
  sequence numbers and an assumed flight length — which breaks the day a flight is
  re-sailed or a race renumbered. Only the projection stays display math in the browser.
- While a matchday is **live**, a points mode "Extrapolate" ("Hochgerechnet") fills a flight
  already under way that a team has not sailed yet with its expected average and shows the
  projected total — and **sorts the rows by that total**, fewer points first like the
  official ranking, ties broken by the official rank. The place column keeps showing the
  **official** rank, so a place out of sequence is a team the projection moves; the mode
  "Exact" keeps the official order. (Decided 2026-10-24: a projection that may not reorder
  the table could not answer the one thing it is switched on for — "where would they stand?")

`EventStandingRow.points_by_race`/`discarded_races` (`api/app/schemas/public.py`) carried the
per-race breakdown from the start, but the daily standings (now `web/src/pages/league/act/Standings.tsx`) only
rendered rank/team/net/total until now — the second acceptance criterion was met by the API but
not actually visible anywhere. The page now adds one column per flight (16, not 48 individual
races — clearer to read, still sums to the same total) showing that team's points for the
flight, "–" where not yet sailed, scrollable horizontally like the other result tables. It also
adds a clearly-marked, italic "≈ projected" total once any race in the matchday has been scored,
so a team that hasn't sailed yet no longer looks like it's provisionally winning outright with
`net = 0` — purely a display computation, never stored and never the official `rank`; it
orders the rows only while the reader has chosen it.

Tests: `api/tests/stories/test_visitor.py::TestMatchdayResult`, `e2e/visitor.spec.ts` (its B-2
group: the extrapolated order on the live act).

### B-17 ○ Club crests and a partner mark on the results
As a **fan** I want to **see each club's crest next to its result and know where the data
comes from**, so that **the table is recognisable at a glance and the partners are credited**.

Acceptance criteria:
- **A club crest sits beside the club name in every results table** — the league/series
  `StandingsTable` (Stories B-1, B-14) and the matchday daily standings (`league/act/Standings.tsx`,
  Story B-2). Same emblem the club page already shows (B-7), at a small, fixed row height so
  no row grows and the table still fits a phone (Story A-10).
- **The crest is our own, not hot-linked.** It is `Club.logo_url` / the club crest already in
  our model. SAP and Manage2Sail both expose crest URLs (SAP on the league's S3 bucket,
  `docs/findings.md` §3a) — those are a **source to import a missing crest from once**, with
  reuse cleared, never a URL the public page fetches live.
- **A missing crest never breaks the layout** — a club with no emblem shows a neutral
  placeholder (e.g. its short code), never a broken image.
- **Accessibility:** the crest's alt text is the club name; it adds nothing a screen reader
  must read twice beside the name already in the row.
- **A "powered by SAP Sailing Analytics" mark appears on the results page**, linking to SAP.
  - **The data shown here is our own** computed standings (Domain decisions: points are
    derived here), so SAP's **attribution/branding clause does not yet compel it**
    (`docs/findings.md` §3 "Legal Requirements") — it is a **partner acknowledgment** now,
    and it is already in place for when a table *is* fed from SAP, where the clause *does*
    compel it. The page must not imply the numbers are SAP's while they are ours.
  - The mark is one shared, reusable piece (a component, not copy pasted per page), so the
    day a table becomes SAP-sourced the obligation is met in one place.
- **No new backend and no SAP call** for this story — it is the visuals on data we already
  serve. Pulling results *from* SAP is a separate, larger story (see `docs/findings.md` §3a).

Open question for the league office before build: written clearance to display the club
crests (they are the clubs' marks, held in the league's media bucket) and the exact SAP
attribution lockup/wording required.

Tests: _(none yet — story recorded first; a test and the code follow per CLAUDE.md "From
issue to merge")._

## The matchday

### B-3 ● View pairing list
As a **sailor** I want to **know before the matchday which boat I'm on**,
so that I **can prepare**.

Acceptance criteria:
- All 48 races, boats identified by their color.
- In each race, each boat is crewed exactly once.
- In each flight, each team sails exactly once.
- Accessible before the matchday begins.
- Every cell is centred under its heading. The grid is read by scanning a column for one's
  own abbreviation; left-aligned tokens in columns far wider than they are made that a
  ragged line to follow.
- A club is named by its abbreviation, carries its full name as a tooltip, and links to its
  page — the same treatment the standings tables give it. The abbreviation is what keeps the
  column narrow enough for six boats to fit side by side, and "which club is BYC (BE)?" was a
  question this table previously refused to answer.
- **The list is downloadable as a PDF** — the sheet that gets printed, pinned up at the
  clubhouse and handed to crews, who do not read a matchday off a phone at the dock. One page
  carries the whole grid; then one page per club, with that club's races marked — the sheet a
  crew actually uses.
- Rendered **in Python** (`app/pairing/pdf.py`, reportlab — decided 2026-11-11), in the
  layout the Java tool (`reference/PairingList`, `PdfCreator`) has printed for years: the
  title, the grid with a narrow Flight and Race column and one column per boat headed in its
  colour, a thin gap between flights, a crew's own seat dark. It was the Java tool's job
  before; a JVM, a Maven build and a jar in every image and every CI run, for one table, was
  more than the table is worth. The tool keeps its own sheet for a command-line run; the two
  may now drift apart, and the site's is this one.
- Our boats carry **any** color (Story VA-6 offers a color picker), and the color is used
  exactly as it is stored: a name the Java tool knew (`BLACK`, `DARKBLUE`, `GRAU`…) or the
  `#rrggbb` a picker produces. Anything else prints in white, because a sheet handed out on
  the morning of an event must not fail over a color name. The heading's text is black or
  white, whichever reads on that colour.
- The rendering is **cached by its own content**: the same list, boats, title and settings
  yield the same file. Nothing has to be invalidated when a draw is replaced — a different
  draw is a different key.
- **A crew can print its own sheet alone** (`?team=`): the same page the full file holds for
  that club — its races marked — and nothing else. Finding one's
  page among eighteen is what a crew would otherwise do at the dock, in the wind, on paper.
  A club picker sits next to the download; "all clubs" stays the default, because the notice
  board wants the whole thing. The file is named after the club, so eighteen downloads in one
  folder stay apart.
- **The teams printed are the ones that were drawn**, never the event's current entry list.
  The two can differ — a club entered after the draw has no seat in it — and naming a club
  the draw does not know would shift every index along it, putting whole flights on the wrong
  boat. This was a real 503 before it was a rule.
- **Print settings belong to the organizer** (`Event.print_settings`): font size, landscape,
  and whether the per-team pages are included. The organizer knows the venue, the printer and
  the paper; nobody else does. `factor_flight_race_width` and the per-team pages are unanimous
  across all 43 archived events, so they are not offered as choices. Set in the event's
  *Set up › Pairing list* section in My space, beside the draw (Z-10, #32).
- **An unset font size follows the number of rows** (`flights × races`): up to 42 rows 10pt,
  up to 56 8pt, up to 64 7pt, beyond that 6pt — the table the Java tool read off its 43
  archived events, every one a sheet that was printed and sailed by. A league matchday
  prints at 8pt, exactly as it always has.
- A stored setting is **read back defensively**: anything unexpected in the column falls back
  to the defaults. A sheet that will not print is worse than one printed at the wrong size.
- **Every installation can print** — nothing outside the API process is needed, so the page
  always offers the download and the club picker.

Endpoints: `GET /api/events/{id}/pairing` (JSON),
`GET /api/events/{id}/pairing.pdf[?team={team_id}]`.
The organizer sets the print settings through `POST`/`PATCH /api/admin/events/{id}`
(Story VA-6).

Tests: `api/tests/stories/test_visitor.py::TestPairingList`,
`api/tests/unit/test_pairing_pdf.py`,
`e2e/visitor.spec.ts::B-3: as a sailor I see when I am on which boat`

### B-12 ● See who sails for each team at a matchday
As a **visitor** I want to **see who sails for each team at one matchday**,
so that I **know which crew is on the water when I read a result**.

The lineup already exists — a team manager names it (Story V-2, `EventCrew`) and the club
page shows it from that one club's side (Story B-7). What was missing is the matchday's own
side of the same fact: standing at the notice board or watching from the shore, the question
is not "who does NRV field this season" but "who is sailing here today", across every team
at once. Answering it meant opening eighteen club pages.

Acceptance criteria:
- A third tab on the matchday page, beside the daily standings and the pairing list: one
  entry per team **entered in this event** (`Team.event_id` set, accepted), with the people
  lined up for it, helm first — the order a crew is announced, the same
  `MemberOut`/`_ROLE_ORDER` the club page and the squad already use.
- **A team with no lineup yet is listed with an empty crew, not omitted.** "Not named yet" is
  the answer to the question; a missing row reads as "this team is not sailing", which is
  false. The same reasoning as B-7's "if the lineup is not yet set, the page says so".
- **No login.** Participation is public — the pairing list, the results and the standings
  carry these names anyway, so putting the lineup behind a session would be theatre. The
  private thing is club *membership* (Story V-10), which this is not.
- Each name links to its sailor page; a sailor who has switched their
  profile off appears here as plain text under the same name, never hidden and never omitted.
- **No contact details**, exactly as in the squad: `MemberOut` carries id, name, role and whether the
  name may link (`profile_public`, Story S-4), nothing else.
- A draft matchday answers 404 here as it does everywhere public (Story VA-8).

Deliberately a **new public endpoint** rather than widening `EventDetail`: the standings are
what the matchday page opens with, and every visitor would then pay for a second table join
they mostly do not look at. It also keeps the tab honest — an unopened tab in `TabbedView`
issues no query at all.

Endpoints: `GET /api/events/{id}/crew`

Tests: `api/tests/stories/test_visitor.py::TestMatchdayCrew`. The tab itself
(`web/src/pages/league/act/Crew.tsx`) has no automated test yet — same state as B-2's flight
columns; Playwright coverage for this page is a separate, not-yet-started task.

### B-5 ◐ Follow live updates
As a **spectator** I want to **see current results on the page**,
so that I **can follow along while racing**.

Three views that must be current simultaneously:

1. **Running race** — which race is running (WL-3 is what sets `started_at`), who is on
   which boat, and once results arrive, the finish.
2. **Live daily standings** — the standings of the running matchday, updated with each
   recorded race.
3. **Live season standings** — the league table including the running matchday.

Acceptance criteria:
- After the race committee enters a result, starts or recalls a race (WL-3), or changes the
  event's state (VA-8, VA-10 — **all six** transitions, publish and unpublish included,
  because they change who may see the event), every open page showing that event or its
  series is current within seconds, without anyone reloading.
- The page never starts empty: the last known standing is there immediately, updates come
  after.
- If the connection drops, the page says so and continues showing the last standing, rather
  than silently presenting stale data as current. This is a **badge**, not an empty page —
  the table stays on screen while the connection is re-established.
- After repeated failed reconnects the page falls back to **polling** every ~20 s and says
  so; a proxy that buffers streams must degrade the experience, never break it.
- If there is no matchday now, `/live` leads to the next date instead of showing an empty
  view (`GET /api/live/now` answers with the running event, else the next one).
- A draft event has no live stream: the stream answers 404 by the same predicate the public
  router uses everywhere (`Event.published` **and** the series not a draft), never a
  restated copy of it.
- **The start sequence is on the live page too** (WL-3): while the committee runs one, the
  spectator sees which flags are up, what comes next and the countdown to it — and after a
  general recall, that the First Substitute is up. The committee's screen stores the
  sequence on the race (`Race.start_sequence`, `PUT …/races/{id}/sequence`) whenever it
  changes; the live page derives flags and countdown from it with the very code the
  committee's screen uses (`web/src/lib/startSequence.ts`). Times are the committee
  phone's clock: a spectator's phone that is off by a second shows the countdown off by a
  second. The start clears it.

How it works (decisions 1–4 in `docs/PLAN_LIVE_IMPLEMENTATION.md` §3; the earlier text here
said "WebSocket with SSE as fallback" and is corrected):

- **Server-Sent Events, not WebSocket.** Traffic is one-directional, `EventSource`
  reconnects by itself, rides the plain HTTP path through every proxy, and needs no bearer
  token — which it *cannot* send, and live spectator data is public anyway (B-6). The
  fallback is polling, not a second transport.
- **The stream carries a version token, not the payload.** `change {topic, version}` makes
  the browser invalidate the TanStack Query keys it was given and refetch through the
  generated client. Shipping standings down the stream would be a second serialization of
  the same table that can disagree with the first and bypasses every error, i18n and cache
  path the pages already have. Positions (L-1) are the one exception: six boats at 1 Hz is
  where a refetch per tick would be absurd, so they travel inline.
- **Publish after commit, never inside the transaction.** A subscriber that refetches while
  the writer's transaction is still open reads the *old* standings and stays stale until the
  next race. This is the one trap in the feature.
- **Fan-out in each process, relayed between them** (`api/app/live.py`): the API runs
  several uvicorn processes, and a change published in one reaches the streams held by
  the others over Postgres `LISTEN/NOTIFY` (issue #100). Bounded queues, a slow subscriber loses the oldest frames rather than
  stalling the writer; a heartbeat comment every ~15 s keeps proxies from closing an idle
  stream. Never one poller per visitor against the data source.
- **Live is an event.** The only topic is `event:{id}`: a series is never live, it has an
  event that is, and a result changes the series table *because* it changes that event.
  The series page therefore listens on its running event — or the next planned one, so it
  hears the start — and refetches its own table.
- **A change refetches what it changed, nothing more** (issue #100). An act page refetches
  its event and the one league year the act sits in (`web/src/lib/site.ts::eventLiveTargets`)
  — never every league: N spectators times every league per result stalled the API on a
  matchday. No source names a bare `/api/leagues/` prefix (`web/tests/test_live_targets.ts`).

What's done: the transport. `GET /api/live?topic=event:{id}` streams `change` frames
(`api/app/live.py`, `routers/public.py`); a result, the draw and all six event transitions
publish after their commit; `web/src/api/useLive.ts` opens the stream, invalidates the
page's queries on each frame, and falls back to polling; `LiveBadge` shows the state on the
matchday and the series page; `/live` redirects via `GET /api/live/now`. Still open: the
"running race" view itself (it needs WL-3's `started_at`), and the production check that
the static site's `/api/*` rewrite does not buffer the stream.

Tests: `api/tests/unit/test_live_hub.py`,
`api/tests/stories/test_live_updates.py`,
`web/tests/test_live_targets.ts`,
`api/tests/stories/test_league_pages.py::TestLeagueSeasonUnderLoad`,
`api/tests/stories/test_several_processes.py`,
`e2e/live.spec.ts::B-5: as a spectator I follow live updates`

### B-20 ● Watch the race in SAP Sailing's viewer on the act's page
As a **spectator** I want to **see the boats on the water and the live leaderboard of the
race being sailed, on the act's page**, so that **I follow a race as it happens, not only
its result**.

Acceptance criteria:
- For an event scored on SAP Sailing (VA-14), the act's page leads to SAP's view of the
  event — its leaderboard at SAP, where every race's viewer and, after the day, its replay
  open. A link, since SAP's servers let only their own pages frame them; embedded once SAP
  lists our domains (Open). Corrected 2026-12-03: the story asked for the viewer of the
  running race itself, whose address per race only SAP can tell us.
- Results, the draw and the tables stay the site's own pages (B-2, B-3, B-5): the viewer
  is added beside them, never instead.
- An event not on SAP shows no viewer, and no empty space where one would be.
- The map is SAP's, with their Google Maps key — the site holds no map key of its own
  for it.

What is built: the event carries `sap_viewer_url` — SAP's leaderboard of the event, every
team's races in the race colours — while SAP scores it (`app/services/sap_scoring.py`).
The act's live tab links it (2026-11-06) — or SAP's leaderboard page for an event whose
results came from SAP — in place of the site's own map, which is gone; an event on neither
says it has no live tracking.

Open: SAP lists our domains in its frame-ancestors setting before the viewer can be
embedded (www.sapsailing.com allows only tractrac.com today; locally
`deploy/sap-local/configure.sh`), and the viewer's address per race — questions for SAP.

Tests: `api/tests/stories/test_journey_sap_scored.py::TestAMatchdayScoredOnSap`,
`e2e/journey-sap-scored.spec.ts::J-10: a matchday scored live on SAP Sailing`

### B-21 ● SAP Sailing is credited wherever its results show
As **SAP**, who hosts SAP Sailing Analytics for the league, I want **every page showing
results that came from SAP Sailing to say so**, so that **the attribution our terms
require for anything served from sapsailing.com is never missing** (Axel, SAP,
2026-11-03: the SAP attribution is mandatory in every UI and every output while the site
uses an offering SAP hosts).

Acceptance criteria:
- An event whose results come from SAP Sailing — scored there (VA-14) or imported from
  it (A-14, the Junioren-Liga 2026) — carries `results_from_sap` (`EventOut`); the rule
  is one place, `app/services/sap_scoring.py::results_from_sap`.
- The act's results (B-2) and every series table with such an act in it (B-1, B-14) show
  "Results powered by SAP Sailing Analytics" with SAP's logo under the table — one
  component, `SapAttribution`, the same phrase everywhere; only its shape varies (`long`,
  `square`, `mark`; `docs/components.md`), and it reads on the light and the dark theme.
  Under an act it links **that act's leaderboard at SAP**, on the server it came from
  (`Event.sap_server`: `hnv.sapsailing.com` for the juniors' imported acts, our configured
  server for an act we sent) — the visitor lands on the results, not on a landing page; a
  table of several acts, and the footer, link sapsailing.com.
- The link is SAP's **event page**, its Leaderboard tab
  (`Home.html#/regatta/leaderboard/:eventId=…&regattaId=…`, the regatta's name in Base64),
  not the legacy `Leaderboard.html` (decided 2026-11-03). It needs SAP's event id
  (`Event.sap_event_id`): a send keeps the one `createEvent` answers; an import finds it in
  the server's event list — the event of the same name, else one whose leaderboard group
  holds the act. Without one, the legacy page is the fallback.
- The site's footer names SAP Sailing Analytics on every page.
- A table with no result from SAP shows no attribution.

SAP's own terms say what is required, in its REST API's documentation
(`webservices/api/v1/index.html`, "ATTRIBUTION / BRANDING"): whoever uses the API shows
**SAP branding in every end-user interface or document** based on its data, with
sapbrandtools.com as the guide. No link target is prescribed.

Open: the official files — SAP's logo and wording from SAP Brand Tools,
https://brand.sap.com (decided 2026-11-03). It is for SAP employees and approved agencies:
the account form asks for an **SAP contact** (Axel), and SAP may have to unlock us
(partners are otherwise sent to SAP PartnerEdge). Until then the logo is the one in SAP's
own repository (`sap_logo_150dp.png`), and Brand Tools' file replaces it in
`web/public/brand/sap-logo.webp` alone. An export or printout
carrying SAP's results (none yet) needs it too.

Tests: `api/tests/stories/test_sap_attribution.py::TestSapIsCredited`, `e2e/visitor.spec.ts`

### B-22 ● Each league calls its events by its own word
As a **fan** I want **each league to call its weekends what its sailors call them** — the
Bundesliga a *Spieltag*, the Junioren-Liga an *Act*, the Pokal by its name — so that **the
site speaks the league's language, not one word forced on all**.

Initial feedback, 2026-11-19, the same day the site had made every one of them an *Act*
(decision of that morning, reversed).

Acceptance criteria:
- **The league holds the word** (`League.event_term`): `matchday` for the 1. and 2. Liga —
  *Spieltag*, *Matchday* in English —, `act` for the Junioren-Liga — *Act* in both —, `name`
  for the DSL-Pokal. Every series says its league's word (`SeriesOut.event_term`); a series
  without a league, and an event without a series, say `name`.
- **Where an event with a number is labelled** — a league's acts, the footer, the season
  table's columns, an event's subtitle, my space's event lists — the label is *3. Spieltag*,
  *Act 3*, or with `name` the event's own title, never a number with no word.
- **Texts that know no event** — errors, hints, the help — say *Veranstaltung* (*event*),
  so no league's word lands on another's page. `scripts/check-docs.py` allows *Spieltag*
  and *Act* only in the three label messages.
- **The Bundesliga's news say *Spieltag* again** (migration `0004_league_event_term`, the
  seed's posts); the Junioren's keep *Act*. URLs stay as they are (`/1-liga/2026/act-3`):
  an address is made once, and identifiers are English.

Tests: `api/tests/stories/test_league_pages.py::TestEventTerm`

## The leagues

The site's structure is option E of issue #14, recorded in `docs/site-structure.md`:
**chapters on top, depth behind**. These stories are what was built from it.

### B-13 ◐ One row of navigation, the leagues in it
As a **visitor** I want **one row at the top that names the association's competitions**,
so that **I am one tap from the league I follow, whatever page I am on**.

Acceptance criteria:
- Every page has the same row, and only one: the **logo** and ***Association*** (*Verein*,
  both the association's home, `/`), **the leagues** in the order the league office set
  (`League.position`) — *1. Liga · 2. Liga · Junioren · DSL-Pokal* in the seed, the way
  deutsche-segelbundesliga.de names its competitions — and the **account button** at the
  right: *Sign in* for a guest, *My space* when signed in. Topics such as results or
  press are not in it — each is a chapter of the league's page. (Changed 2026-10-16: the
  1. and 2. Liga were one entry, *DSBL*, and the association had only the logo.)
- **The leagues are data** (`GET /api/leagues`), never a list in the code: the row names
  whatever leagues exist. A site with one league shows one.
- On every official page the row lies on the page's picture, **and it keeps naming the
  association and every league**, the current one marked — it no longer turns into a
  league switch. The league's own pages are the sub-menu under it (below); on a matchday
  page its tabs are (Story B-15).
- **At most two rows of navigation, ever.** The second exists only on a matchday page
  (Story B-15).
- **On a phone the entries are a menu**: one button names where you are (*☰ 1. Liga*) and
  opens the association and the leagues as a list; following a link closes it. Five
  entries beside the logo and the account button do not fit a phone's width. Where even the
  name does not fit (below 400 px), the button is the icon alone and the name is for screen
  readers — never cut to its first letter (L.11).
- **A new page opens at its top.** The router keeps the window's scroll position, so a
  footer link opened the next page at its footer, past its picture and title. Back and
  forward keep their place; a matchday's tabs scroll on purpose (Story B-15).
- **Every page has a skip link** to its content, the chapter and depth pages included —
  they draw their own frame, and the link used to live only in the frame they left.
- The fixed dev switches keep clear of the footer, where the legal links are.
- The account button keeps its menu (Story A-12): language, profile, help, legal pages —
  and *Administration* for whoever can use it.
- What is still open (`docs/site-structure.md`) is switched by the **DEV** button
  (not tested in the browser suite, whose build leaves the dev tools out — the setting it
  writes is), bottom left, wherever the role switcher is built in (`DEV_TOOLS`): the
  picture as photo, fade, slide or video, and the glass over it. The choice is remembered
  in this browser. *Video* is offered only while the site has a video; with none (since
  2026-11-18) it is not, and a remembered *video* shows the photo. (Until 2026-10-18 it also switched a classic layout, chapters snapping
  into place, and three depth frames A–C; the layout below was chosen and the rest went.)
- **The layout with a sub-menu** (2026-10-18): the public site is built like my space. The
  top row is solid everywhere, and under it a **sub-menu row sticks** — where you are on
  the left (*1. Liga*; on a matchday *1. Liga › Season › Act 2 · Kiel*), the pages beside
  it on the right: the league's pages (*Standings · Season · Notice
  board · Clubs · News · Media · Press · About*), the association's on its own pages, a
  matchday's tabs on a matchday page — as **pills**, like the top row's leagues. Still at
  most two rows: on a matchday page the matchday's tabs *are* the sub-menu, the league's
  pages a step up its crumbs. **The overview has no sub-menu** (changed 2026-10-18; it
  had one, with the chapter on screen marked in it): the chapters are the overview's
  contents and each leads to its page, which has the sub-menu. Both rows have **one
  background everywhere** — the picture through a dark, blurred shade.
- **The picture stands still and only the text scrolls**: a chapter page
  has one picture behind all its chapters (photo, fade, slide or video, as before), a depth
  page **has its own picture behind the whole page** too (changed 2026-10-18 — a white page
  after the chapters read as a break in style): the rows and the title lie on it in white,
  the content in cards that scroll over it, and each page has a different picture.
- **One design over every official page** (2026-10-18): the chapter page's cards are the
  pieces every page is built from — frosted glass on the picture for teasers, lists and
  facts, and also for what is read closely (a full table, an article, a matchday's
  results, pairing list and crews). The media page's videos and photos are the chapter's
  video cards; with no videos, there is no Videos section — not an empty one. **The DEV switch tunes the glass** live — card darkness and blur, how far
  the picture is darkened, the strength of secondary text — with a reset to the defaults.
  **No small text lies on a picture bare**: introductions, notes, the season's list, the
  running act, club names and links are cards or glass pills, and the glass really blurs
  what is behind it.
- **One column, one grid** (2026-10-18): one chapter's cards never end where the next
  one's go on. Every block spans its page's column, and tiles and columns share one
  12-column grid, so their edges line up from chapter to chapter (`docs/components.md`).
  **No exception** (2026-11-07; from 2026-10-19 an article or a table had a panel of its
  own width, which made pages look different widths): an article's panel and a table's
  panel span the column like every other block, and a table narrower than it is centred.
- **The footer is the last band on the picture** (2026-10-18): the rows' shade, the same column and grid — a card per league (its act now or next, standings,
  season, notice board, press), the association, and the legal notice and privacy on every
  page. **No account card** (removed 2026-10-18): signing in, my space and the language are
  the account menu's in the top row, on every page, so a second copy at the foot only
  repeated it. On a chapter page the
  dots step aside while the footer is on screen. The internal screens keep the light
  footer. Each league's act in it needs that league's year, so the footer asks for them only
  once it comes near the screen — a page loads the league it shows, not all four (L.9).
- **The league's name in the sub-menu is its overview** — there is no entry *Overview*
  beside it (it said the same twice).
- **A chapter is as tall as its content** and the page scrolls freely: chapters that
  each filled the screen and clicked into place left half a screen of empty picture
  between two (removed 2026-10-18).
- **No white page while one loads**: a page whose data is still on the way shows the same
  dark frame, its rows in their place — a white one flashed on every change of league.

Tests: `e2e/visitor.spec.ts::B-13: one row of navigation names the leagues`

### B-14 ● A league's page in chapters, each leading to its own page
As a **fan** I want **the league's page to show me what is happening now, and lead me
deeper from there**, so that **the first screen answers the common question and every
other one is a tap away**.

Acceptance criteria:
- `/:league` (`/1-liga`) is one page of chapters over one picture, with dots on
  the right to jump between them: **Standings, Results, News, Media, About, Archive**.
  Each is a preview that ends in a link to its own page. (Changed 2026-10-16, from *Now,
  Standings, Season, Clubs, News, Media, Press, About*.)
- **A chapter's title is its name** — *Standings*, *News* — the same word as its dot.
  The year's table and its matchdays are *Season 2026* (*Saison 2026*, changed 2026-11-02):
  the chapter is the current year, so its name says which.
  The slogans it replaced ("Where everyone stands.") did not say what the chapter is;
  the association's home follows the same rule. *Results* names its matchday too —
  *Results Act 2* — because it is about that one act, not the year.
- ***Results* is there only while a matchday is live, and then it opens the page**
  (2026-10-18) — the act, its venue and host, links to its live map, results and notice
  board. On a race day the question a fan arrives with is "how is it going", not the
  year's table; the first chapter's title is the page's heading, so the heading says
  so too. Between matchdays it is left out and the season's page holds the calendar.
- ***Standings*** is the top five of the year's table, leading to the full standings, and
  **opens the page whenever no matchday is live**. ***About*** carries the league's text, its clubs and the link
  to the press centre. ***Archive*** lists the earlier years, each leading to that year's
  standings; with no earlier year it is left out.
- **Before the first race of a season, only the season is shown** (the owner, 2026-12-29:
  *"wenn noch kein Rennen lief, soll nur die Saison gezeigt werden"*). While no race of
  the year's series has started — `event_readiness.racing_started`, the one answer, carried
  on each series of `GET /api/leagues/{slug}` as `racing_started`, computed, never stored —
  the *Season* chapter and `/:league/standings` show the season: its matchdays (in the
  league's word) with their dates, venues and host clubs, and — where the table will be —
  **the clubs entered so far** in each division (registration may still be open): each
  with its crest, its name opening its page, in name order; a club with more than one
  team names them under it (`teams` on each series). Headed *Entered so far: 7 of 12*
  (*Bisher gemeldet*) — the count of teams, and the field when the acts name one; an empty
  division reads *No club has entered yet*. It follows the entries as they come, with no
  caching beyond the page's own. No table, no top five, no points: a table of eighteen
  zeros says nothing a fan can use. With the
  first race the standings take the season's place, as before. The association's home's
  *Now* card shows no standings, so it stays as it is.
- **A club's abbreviation in the top five opens its club's page**, with the club's name on
  hover — as in the full table (feedback of the league office, 2026-12-22).
- **The league's page shows its current year**: the newest year of *its* series that is
  not in the future (Story A-4's rule, asked per league — the DSBL publishing next year's
  series must not empty the Junioren-Liga's page). `GET /api/leagues/{slug}` answers with
  the year, the years in the archive, the year's series and their events. Published only.
  **Each series carries its clubs** (its accepted registrations), and the season the clubs
  of all its series once — the *About* chapter, `/:league/clubs` and the association's
  member list read them there instead of fetching every series' full table for its names.
- **The 1. and the 2. Liga are two leagues** (`/1-liga`, `/2-liga`), each with one
  series a year. They sail the same weekends at the same venues, but each has its own
  page, its own standings and its own matchday pages; promotion and relegation are named
  on each table's edge. A league with several series in a year still shows each of them,
  and an **act** is still the events of the year's series sharing a matchday number.
- **The dots on the right are a control of their own size**, fixed on a phone (2026-10-12):
  - only the dots take touch — the chapter names appear over the chapter while a thumb
    slides, and take no room. Reserving their room had made the column an invisible strip
    a third of the screen wide, and a swipe that started there, where a right thumb
    scrolls, jumped chapters instead of scrolling the page;
  - a sliding thumb is followed by its **height**, so drifting off the column sideways no
    longer freezes the slide;
  - a tap scrolls to the chapter and leaves the address and the history alone (it used to
    add `#season` to both, so Back walked the chapters);
  - the marked dot is the chapter crossing the **middle of the screen**. "At least 55%
    visible" could never be true of a chapter taller than about 1.8 screens.
- **The chapter page scrolls from the keyboard.** It is its own scrolling box (so the
  picture behind stands still), and the document behind has nothing to scroll — so the box takes the
  focus when the page opens, and Space, Page Down and the arrows move it.
- The depth pages: `/:league/standings` (each division's full table, a column per act; promotion,
  relegation and requalification marked on the row's edge and named in a legend, where
  the league's rules say so — the 1. Liga's 15–18 and the 2. Liga's 13–18 *requalify* in
  the DSL-Pokal, nobody goes straight down (corrected 2026-12-22 by the league office: the
  1. Liga's last four were marked *relegation*, the DSL-Pokal's name in the league's first years); the archive by year at `/:league/:year/standings`, where another year keeps the one on
  screen, dimmed, until it arrives — the page never goes blank, F.15), `/:league/season`
  (every act, expanding to its venue, host and links into its tabs), `/:league/clubs`,
  `/:league/notice-board`, `/:league/news`, `/:league/media`, `/:league/press`,
  `/:league/about`, and `/about` for the association.
- **News and press releases are written by editorial on the site** (Story
  [R-1](editorial.md#r-1--write-news-and-press-releases), `GET /api/posts`); media,
  documents and the about texts are static content for now, behind hooks shaped like the
  API calls that will replace them (`web/src/content/`), so a page does not change when
  its data becomes dynamic.
- **Placeholder content that could read as official says it is an example**: the season's
  documents (invented jury decisions on a real matchday were the problem). A document
  carries no download mark until there is a file. A matchday's notice board is the
  event's own since VA-11 — its announcements and documents — and no longer an example.
- The association's home `/` is a chapter page too: *Now* (every league's current act),
  *Leagues*, *News*, *For clubs*, *About* — titled with those names, except the first,
  whose title is the page's heading: *Deutsche Segel-Liga e.V.* *Now* and *Leagues* are one
  chapter (2026-10-18 — both showed the same four competitions): a card per league with
  the act it is sailing or sails next, its state, its tagline and its introduction.
- **Old addresses of the DSBL** (`/dsbl`, `/dsbl/…`) go to the 1. Liga's same page
  (Story B-16).
- **The chapters are filled** (2026-10-18): *Standings* also lists the year's matchdays with their
  state, each leading to its page; *Results* how many races are sailed; *News* the newest
  three as cards with picture and teaser and three more headlines; *Media* the videos as
  stills and a row of the league's pictures; *About* the league's facts.
- **The videos were taken off, and an empty chapter is left out** (decided 2026-11-18):
  the site has no videos now (`VIDEOS` in `web/src/content/index.ts` is empty; one
  listed there brings the sections back). Where there are no videos, the video section is
  gone, not shown empty. A chapter with nothing to show — *News* with no articles,
  *Media* with neither videos nor pictures — is not on the page, and its dot is not
  either. The league's sub-menu keeps *Media*: its page says when there is nothing yet. On the association's home: figures, the service for
  clubs as six tiles, the history.
- **Every article has its own page** (`/:league/news/:slug`): the lead, the byline, the
  text, and the league's next three articles. An invented
  article says it is an example — it names real clubs.

Tests: `api/tests/stories/test_league_pages.py::TestLeagueSeason`,
`web/tests/test_season.ts`,
`e2e/visitor.spec.ts::B-14: a league's page in chapters`

### B-15 ● The matchday page, its tabs in the URL
As a **fan** I want **one page per act with everything it has**, so that **results,
pairing list and crews of both divisions are where I expect them**.

Acceptance criteria:
- `/:league/:year/act-:n`, for example `/dsbl/2026/act-2`; the tab is the last path segment
  (`…/act-2/results`), so every tab has its own URL. Without a tab the page opens on
  *Results* once racing has begun, and on *Notice board* before that.
- Tabs: **Notice board · Results · Pairing list · Crews · Live · Media**, and for the race
  committee **Enter results**. They sit in the second row, which names the act and sticks
  under the top bar.
- An act with several divisions offers a switch between them inside the tab; each
  division is its own event underneath.
- **The host clubs' crests** stand beside the act's place and state, one per club, each
  opening its club's page (feedback of the league office, 2026-12-22). What a host adds
  beyond that — news, pictures, notices — comes through the event's `editor` and the notice
  board, which the series' organization grants.
- **Club names on the public pages link to the club's page** — results, pairing list,
  crews, standings, the host in the act's line, the first five, the member clubs —
  abbreviation shown, full name as tooltip (`ClubLink`; feedback of the league office,
  2026-12-22).
- An event that belongs to no league — a club's own regatta — keeps its page at
  `/events/:id`, in the same frame and with the same tabs.
- **The page follows the stream** (Story B-5): when the race committee starts or finishes
  the event, the live badge and the act's state change without a reload — the league's
  year is refetched with the event.
- **Every dropdown is legible on the glass** (2026-10-18): the pairing list's "all clubs"
  picker was white on white — a native select takes its text colour from the page, which
  is white on the glass, while the browser still draws a white field and list. Every
  dropdown on the site is one component, `Select` (`docs/components.md`), which sets its
  own colours, and the glass gives its open list a dark scheme; `oxlint` refuses a bare
  `<select>`.

Tests: `e2e/visitor.spec.ts::B-15: the matchday page`

### B-16 ● Old addresses lead to the new pages
As **someone with a bookmark** I want **yesterday's address to still work**, so that **a
shared link does not end on the home page**.

Acceptance criteria:
- `/series/:id` of a series in a league goes to `/:league/:year/standings`, and
  `/events/:id` of an event in a league to its act page, keeping the tab — an event
  without a matchday to `…/event-<id>`, the address its league's season links to, so it
  has one page and not two. If the leagues cannot be loaded, the event's own page shows
  rather than a spinner that never ends. A series or
  event in no league stays at its own page.
- `/:league/live` goes to the running act's *Live* tab, else the next act's;
  `/:league/results` to the last act sailed.
- **`/dsbl` and everything under it go to the same page of the 1. Liga** (`/dsbl/standings`
  → `/1-liga/standings`, `/dsbl/2026/act-2/live` → `/1-liga/2026/act-2/live`): the DSBL
  was one league until 2026-10-16 (Story B-14), and its addresses were shared.
- Short paths are redirects, never copies.
- **`/series` lists every series** (2026-12-01, the owner — it led to the home page): every
  published series of every year, newest year first, each linking to its page (which, for
  a series in a league, is its league's standings). Drafts are not listed.
  `GET /api/series?all_years=true`.

Tests: `e2e/visitor.spec.ts::B-16: old addresses lead to the new pages`,
`api/tests/stories/test_create_series.py`

## Clubs and sailors

### B-4 ◐ Find clubs and dates
As a **visitor** I want to **find the participating clubs and dates**.

Open: club profile with squad and past results.

Tests: `api/tests/stories/test_visitor.py::TestClubs`

### B-7 ● View club page
As a **visitor** I want to **see a club's page**,
so that I **know who sails there**.

Acceptance criteria:
- Name, crest, location, and a **short description**; without a crest the club abbreviation
  takes its place.
- The **teams in the season** — a club can compete in multiple leagues, so a list. Each
  carries the league name with year.
- For each team, the **squad**: ten registered, helmsman first.
- For each team, the **matchdays of its league**, nested under the team — including those
  where the club sails. If the lineup is not yet set, the page says so.
- Events **without a series** cannot be nested under a team; they stand separately, assigned
  via the host club.
- **No contact details.** Names appear on every result list anyway; email and birth year have
  no place on a public page.
- The cards on `/vereine` lead to the club page.
- Without a league assignment, the page remains accessible and says so.

Tests: `api/tests/stories/test_club_page.py::TestClubPage`

### B-11 ● Club page in tabs
As a **visitor** I want the club page **split into Info, Team and Competition**,
so that I **find what I came for instead of scrolling past everything else**.

Story B-7 built this page as one column: crest and description, then the teams, then each
team's squad, then each team's matchdays. That is everything a club has, in one scroll, and
on a phone the competition data — the part that changes weekly — sits furthest from the top.

Acceptance criteria:
- Three tabs, in this order: **Info**, **Team**, **Competition**.
  - **Info** — crest, name, location, website, description. The club as an organisation.
  - **Team** — two lists that must not be conflated, because they are visible to
    different people (see the visibility rule below): the **squads** per series team —
    the ten registered sailors, helm first, each linking to their sailor page (Story
    B-8) — and, for a member, the club's **member roster** (Story V-10).
  - **Competition** — the **series** the club is enrolled in and the **events** it enters,
    including standalone events it hosts. This is the tab that answers "when do they sail
    next" and "how did they do", so it carries the club's placing per event where one
    exists.
- The tab lives in the **URL** (`/clubs/:id/team`, or a query parameter — the existing
  matchday tabs in `web/src/pages/league/act/` are the pattern to follow), so a tab can be
  linked and survives a reload. `/clubs/:id` opens Info.
- **Everyone sees all three tabs** without signing in — but the Team tab's two lists differ:
  **participation is public, affiliation is not.** Whoever a club registers for a series or
  enters into an event is publicly named, because they appear on every pairing list, result
  and standings row anyway; simply *belonging* to the club is shown only to the club's own
  active members (and the site's `admin`; until 2026-10-24 also `editor`), exactly as Story V-10 already enforces on
  `GET /api/clubs/{id}/members`.
  - So a guest sees the squads and, where the roster would be, nothing at all — not a
    locked box and not a sign-in prompt. The tab never advertises what it is withholding.
  - Consequence worth naming: a member who is in no squad is **not** publicly listed
    anywhere on this page, which is the point of the split.
  - Still no contact details and no birth dates for anyone, member or not, the same rule
    as B-7 — the roster adds display name and organizer status, nothing more.
- A tab with nothing in it says so plainly rather than rendering an empty table — a club
  with no series enrollment keeps a working page (B-7 already requires this).

Built 2026-12-03:
- The tab is the query parameter `tab` (`/clubs/7?tab=team`, `?tab=competition`), the
  shared `TabbedView` the matchday and admin tabs use; no parameter is Info.
- The header above the tabs — crest, name, abbreviation and city, the website — stays on
  every tab; Info adds the description and the facts, and *Sails in* naming the club's
  series this year.
- **The placing is computed on read, never stored**: each series team carries the club's
  place in its series table (`rank` of `of`, once an act was scored), and each live or
  final event its teams' places in the daily standings (`placings`) — the same
  `compute_series`/`compute_event` the standings pages use.
- The events beside the series are those that belong to no series and that the club
  **hosts or enters** (an accepted entry); a hosted one says so.

Endpoint: `GET /api/clubs/{club_id}` (`ClubTeamOut.rank`/`of`, `ClubEventOut.placings`)

Tests: `api/tests/stories/test_club_page.py::TestClubPageTabs`,
`e2e/club-page.spec.ts` ("B-11: as a visitor I find a club's page in tabs")

### B-8 ● View sailor page
As a **visitor** I want to **see who someone registers for and where they sail**.

Two levels that must not be confused:

- **Registration for a series** — a club's squad for that series (`TeamMembership`, ten
  people), which is a `Team` row with no `event_id`.
- **Lineup for a matchday** — who actually sails one event (`EventCrew`, four people).

Someone in the squad does not necessarily sail every matchday. The page shows both
separately.

There is no "season" on this page, and the wording must not invent one. The site has no
season field — a `Series` carries its own year in its name, and a sailor can be registered
for several series at once (1. Liga and DSL-Pokal, say). "Registrations for the season"
named a thing that does not exist and implied a single one; the heading is **Series
registrations**.

Acceptance criteria:
- Name, the club and series of each registration with role, the matchdays with role.
- Someone in the squad who is lined up nowhere is registered all the same — the page says so.
- No contact details, no birth year.
- Accessible without login — **unless the sailor has switched their profile off**
  (Story S-4), in which case this page is theirs and their club's, and the rest of the
  site shows their name without a link to it.

Tests: `api/tests/stories/test_club_page.py::TestSailorPage`

## The site

### B-6 ● Read as guest without login
As a **visitor without an account** I want to **see public pages**,
so that I **can follow results without signing in**.

Acceptance criteria:
- Tables, dates, matchdays, clubs, and pairing lists are accessible without login.
- An **expired or invalid** token does not make the public page unusable — the caller is then
  treated as a guest (`app/auth.py::optional_user`).
- Protected areas respond with 401 instead of partial data.

Tests: `api/tests/stories/test_series_assignment.py::TestGuestAccess`

### B-23 ● Every picture comes in the size it is shown
As a **visitor on a phone** I want **every picture to be no larger than the screen
shows it**, so that **a page loads quickly on a mobile connection**.

Decided 2026-12-04 (the owner): every picture on the site is WebP, and in the size that
fits.

Acceptance criteria:
- Library pictures (R-2) already are: WebP at a few widths, `srcset`.
- A **crest** (V-3) and a **sailor's photo** (S-2) are answered as WebP at a requested
  size (`?w=`, rounded up to 32, 64, 128, 256 or 512 px) — the crest with its
  transparency. They are made on first request from the stored file and kept beside it,
  so no stored file is rewritten; replacing or removing the picture drops them. The
  frontend asks for the size it draws, twice that for a sharp screen (`srcset` 1x/2x).
- A **club's header picture** (V-11) is a library picture.
- The site's own files — the logo, SAP's mark, the board's portraits, the handbook's
  screenshots — are WebP; the handbook's screenshots are taken as WebP.
- **The checks:** no display picture is answered as PNG or JPEG by a route other than
  through the sized pictures (`tests/architecture/test_rules.py::test_a_picture_is_served_in_its_size`),
  and no PNG, JPEG or GIF sits in `web/public` or `web/src` except the icons a browser
  asks for by format (`web/scripts/check-pictures.mjs`).

Tests: `api/tests/stories/test_sized_pictures.py::TestPicturesInTheirSize`

### B-26 ● An AI assistant reads the public site
As a **visitor with an AI assistant** I want to **connect it to the site without an
account**, so that **it can answer questions about series, standings, events, results and
news from the source instead of guessing** (issue #97, the owner 2026-12-23).

Acceptance criteria:
- The MCP endpoint (`/api/mcp`) answers **without a token** too: then it lists only a
  named set of **public reading tools** (`app/mcp.py::PUBLIC_TOOLS`) — leagues, series,
  standings, events with their results and pairing list, the notice board's documents and
  announcements, news — each one backed by a route that is open to everyone
  (`test_access.py`), called as a guest: published data only, a draft is a 404 exactly as
  on the public pages.
- Without a token there is **no** `find_operations`, `describe_operation` or
  `call_operation`; calling any other tool is refused.
- Results from SAP Sailing are credited as on the public pages (B-21): a tool answer that
  carries an event with `results_from_sap` ends with "Results powered by SAP Sailing
  Analytics".
- A rate limit per client address (the same as per token, in-process).
- The privacy policy says that the public MCP serves only what the public pages show.
- **`/llms.txt`** (the llmstxt.org format: `# name`, `> summary`, `##` sections of links)
  tells an assistant what the site is and where to look — **generated from data**, never
  written by hand: the site's name and address from the installation's configuration, its
  leagues with a published series and their public pages (`docs/site-structure.md`), the
  published series, the newest published news and press releases, the legal notice and the
  privacy policy, and a section for AI assistants naming the MCP endpoint (where the
  installation switched it on) and SAP Sailing's credit (where a published event carries
  SAP's results). Nothing unpublished appears in it (decided 2026-12-23).
- **Structured data**: the public pages carry schema.org JSON-LD drawn from what they
  already load — `SportsOrganization` for the site (its name and leagues) on the home
  page, `SportsEvent` for an act or event page (name, dates, venue, the host club as
  organizer, `eventStatus`), `NewsArticle` for a post (`web/src/components/JsonLd.tsx`).

Tests: `api/tests/stories/test_mcp.py::TestPublicMcp`,
`api/tests/stories/test_llms_txt.py::TestLlmsTxt`, `web/tests/test_json_ld.ts`

### B-27 ● An address the site does not know says so
As **someone following a link** I want **a wrong or outdated address to say that it leads
nowhere**, so that **I do not take the home page for the page I was sent** (REVIEW_2027-01
F.10, L.6).

Acceptance criteria:
- An unknown path, an unknown league (`/tippfehler`), an act a league's year does not have
  (`/1-liga/2026/clubs`), a year that is no year (`/1-liga/standings/2026`), an event id
  that is no number or no event (`/events/abc`), and an article or release that does not
  exist or was withdrawn show **Not found** — its own page in the site's frame, a link to
  the home page, marked `noindex` — never a silent jump to the home page.
- **`/:league/:year`** goes to that year's season (`/1-liga/2026` → `/1-liga/2026/season`)
  when the league has the year; a year it does not have is *not found*.
- An **unpublished event** of a league opens at `/events/:id` for whoever the API shows it
  to — its organizers — marked *not published*, instead of being sent to an act page the
  published season does not have (F.11). Who sees a draft is the API's answer, unchanged.

Tests: `web/tests/test_routes.ts`

### B-28 ● A shared page names itself
As **someone sharing a link** — by mail, in a messenger, on a social site — I want **the
preview to show the page's title, lead and picture**, so that **the link reads as what it
is** (REVIEW_2027-01 L.2, L.4, L.5).

Acceptance criteria:
- **Every page names itself in the browser's tab**: the page's name, then the site's
  (`Standings – Deutsche Segel-Liga`); without one, the site's name alone.
- **`<html lang>` is the interface's language** from the first render, and follows a
  switch; the static page says `de`.
- **An article or a press release carries its preview in the HTML itself**, for readers
  that run no JavaScript: `description`, `og:title`, `og:description`, `og:image` (the
  post's picture in a shared size), `og:url`, `og:type` and the title. The server fills
  them in, from the published post only; a draft or an unknown slug gets none.
- **`/robots.txt`** keeps crawlers out of the private areas (`/me`, `/office`, `/account`,
  `/api/`, …) and names the sitemap; **`/sitemap.xml`** lists the public pages from the
  published data — leagues and their pages, series standings, articles and releases —
  generated by the API like `/llms.txt`.

Endpoints: `GET /api/share/head`, `GET /sitemap.xml`

Tests: `api/tests/stories/test_share.py`, `web/tests/test_title.ts`,
`web/tests/test_html_lang.ts`

### Z-1 ● Sign in with Google, Microsoft or a one-time code
As a **user** I want to **use an identity provider of my choice** (Google, Microsoft,
or email), so that **the operator does not have to manage identities**.

Acceptance criteria:
- Google and Microsoft via verification of their ID token; email via a one-time code.
- The code is valid for ten minutes, can be used only once, and is locked after five failed
  attempts. Each attempt is counted in the database before the code is checked, so
  attempts sent at the same moment are each counted and none gets past the fifth.
- It is stored only as a hash in the database.
- All paths lead to the **same** account, linked via the verified email address — a
  password ([Z-9](#z-9--sign-in-with-a-password)) is one more path to it.
- The response does not reveal whether an account exists for an address.
- **A few codes per address and per client, then a wait** (REVIEW_2027-01 B.2): by default
  5 in a quarter of an hour and 20 a day per address, 30 and 200 per client
  (`SBL_SIGN_IN_PER_*`, 0 switches one off). Beyond them `429 sign-in-limited`, checked
  before anything is hashed or mailed, and for an address without an account alike.
  Counted in Postgres, so the limits hold across the API's processes; registrations
  ([Z-4](sailor.md#z-4--register-yourself)) count the same.
- **A code reaches the log only in development** (`SBL_DEBUG`, the default on a
  developer's machine): elsewhere the API does not start without `SBL_SMTP_HOST`, and a
  mail it cannot send writes no code to the log (REVIEW_2027-01 B.6).
- Accounts are created by creation, import, or **explicit registration** ([Z-4](sailor.md#z-4--register-yourself)) — not silently when signing in with an unknown address.
- **Signing in returns to the page that asked for it** (REVIEW_2027-01 F.12): a guest
  following a link from a mail to a page behind sign-in is sent to the sign-in page and,
  signed in, lands on that page — never somewhere off the site. Without one, signing in
  leads to *Me*.
- **Signing out forgets** (F.4): signing out, signing in as someone else or a session that
  expired leaves nothing the site fetched for the one before — on a shared computer the
  next person never sees the previous one's clubs, claims or people.
- **An expired session is said so**: the sign-in page names it, rather than only asking to
  sign in; any other failure reading the account is worded as what it was (F.13).

Tests: `api/tests/stories/test_login_and_roles.py::TestSigningIn`,
`e2e/account.spec.ts::Z-1: as a user I sign in with a provider or a one-time code`,
`api/tests/stories/test_sign_in_limits.py::TestFailuresAtOnce`,
`api/tests/stories/test_sign_in_limits.py::TestLimits`,
`api/tests/stories/test_sign_in_limits.py::TestNoMailServer`,
`web/tests/test_sign_in_return.ts`, `web/tests/test_session_cache.ts`

### Z-9 ● Sign in with a password
As a **sailor** I want to **sign in with a password I set myself**, so that **I am not
waiting for a code by email on a pontoon, and need no Google or Microsoft account**.

This reverses an earlier decision ("we store no passwords", 2026-10-05). The one-time
code stays: it is how an address is proven, and it is the reset — "forgot password" means
signing in with a code and setting a new one, so there is no reset-token table.

Acceptance criteria:
- **Only a verified address gets a password** (`User.email_verified`). Setting one never
  creates an account; accounts still come from creation, import or registration.
- **Length is the only rule:** 12 to 128 characters, no "one digit, one symbol". The text
  is Unicode-normalized (NFKC) first, so an umlaut typed on a Mac and on a phone is the
  same password.
- **Argon2id** (`argon2-cffi`). A hash made with older parameters is re-hashed on the
  next successful sign-in.
- **Every wrong combination answers the same:** unknown address, no password set, wrong
  password, a locked or suspended account — one 401 problem, `login-failed`, with the
  same body. An unknown address still verifies against a dummy hash, so timing does not
  tell either.
- **After 5 failures the account locks**, for 1, then 5, then 15 minutes. A wrong current
  password when changing it counts too. A successful sign-in by password or by code
  clears the count. Failures sent at the same moment are each counted (in the database,
  before the password is checked), and none gets past the lock.
- **Changing** a password requires the current one; **removing** it leaves the one-time
  code as the way in — which is why removing is never refused as "the last way in": the
  code is always one.
- The site's **admin can clear** someone's password; the person then signs
  in by code and sets a new one.
- Setting, changing, removing, clearing and locking each write an `AuditLog` row. The
  password is never logged or echoed, and the hash never appears in any response — it
  lives in its own table, `PasswordCredential`, which no account serializer reads.
- A password is an `Identity` (`provider = "password"`), so the account page lists it
  beside Google, Microsoft and email.
- `SBL_ALLOW_PASSWORD_LOGIN` (default on) closes the path; `GET /api/auth/providers`
  says whether it is open, and the sign-in card only offers the tab then.

Later, when there is a reason: an **OpenID Connect verifier driven by configuration**
(issuer + client id per entry, `PyJWKClient` already a dependency), so a DSV, a club's
Keycloak or Apple is one setting instead of code; **passkeys** (py_webauthn) as a
`PasskeyCredential` beside `PasswordCredential`; rejecting known-breached passwords
(HIBP range API, never live in tests); per-IP limits if deployment shows the need.
Manage2Sail sign-in: see `docs/findings.md` §4.

Tests: `api/tests/stories/test_password_login.py`,
`api/tests/stories/test_sign_in_limits.py::TestFailuresAtOnce`

### B-9 ◐ Find legal notice and privacy policy
As a **visitor** I want to **reach the legal notice and the privacy policy from every page**,
so that I **can see who runs this site and what happens to my data**.

Acceptance criteria:
- **The account menu links to both, on every page, without login** (Story A-12). They sat
  in a footer until that menu existed; a footer that carried two links and one line of
  copy was a strip of chrome on every page for the sake of something used twice a year,
  and the menu is on every page too. What § 5 DDG asks for is reachability, not a
  particular corner of the screen.
- Routes `/legal-notice` and `/privacy`. Deliberately **no** German aliases: every route
  on this site is English, and German is a language the site is translated into, never a
  second set of identifiers. The page titles and all their text do read German through the
  language switcher, which is what a German visitor actually needs.
- Both pages read fully in German and English through the language switcher (`legal`
  namespace); no key exists in one language only.
- The legal notice carries the § 5 DDG provider information and the person responsible
  for editorial content under § 18 Abs. 2 MStV. It names **no** EU online dispute
  resolution platform — that platform was shut down in July 2025.
- The privacy policy follows Art. 13 DSGVO and describes what this application actually
  stores: accounts, OIDC identities, password hashes (Z-9), sailor profiles with birth dates
  and photos including the minors rule, waivers, club membership. No cookie-consent
  section, because the app sets no cookies and runs no analytics.
- Values nobody has yet — register court, association register number — appear as visibly
  marked pending values, never invented. Points still undecided — the deletion concept for
  position data, processing agreements, a takedown route — appear as marked open questions,
  and the privacy page carries a draft banner until it has been reviewed.
- **Retention periods** (decided 2026-11-07), stated on the privacy page and kept: one-time
  codes 7 days after they expire, a counted request for a code or a registration (a keyed
  hash of the address and of the client, Stories Z-1, Z-4) after a day, and the audit log
  after 3 years, deleted by `app/services/retention.py` once a day; the request log 14 days, in journald on the host
  (`deploy/compose/compose.yaml`, `docs/deploy-server.md`); waivers and scans 3 years after
  the season (§ 195 BGB); claims and receipts 10 years (§ 147 AO).
- **Publishing names rests on legitimate interest** (Art. 6(1)(f), decided 2026-11-07),
  minors included, with an objection to vorstand@ under Art. 21; a minor's photo stays
  private.
- Because a club can run **its own** Event here, the privacy page states as its most
  prominent open question that it is undetermined whether the association is sole
  controller (Art. 4(7) DSGVO), processor for that club (Art. 28) or joint controller
  (Art. 26) — each answer requires different agreements, and the draft picks none.

Frontend: `web/src/pages/LegalNotice.tsx`, `web/src/pages/Privacy.tsx`,
`web/src/components/LegalText.tsx`

Tests: `api/tests/stories/test_retention.py::test_old_login_codes_and_audit_rows_are_deleted_recent_ones_kept`,
`api/tests/stories/test_retention.py::test_counted_sign_in_requests_go_after_a_day`

Open: The legal review by the association's board, and the placeholder values, are still
missing — see the open questions rendered on the pages themselves. No routine deletes
waivers and scans or receipts yet; the first of them falls due in 2029.

### B-19 ● Switch between dark and light
As **anyone using the site** I want to **switch between a dark and a light look**, so that
I **can read comfortably in a bright room, on a pontoon in the sun, or at night**.

Acceptance criteria:
- A button in the top row, beside the language (a guest's) or the account button (when
  signed in), switches the whole site between **dark** and **light**. Its label says what
  it switches to.
- **Dark is the default.** The choice is remembered in this browser, across reloads and
  pages, and applied before the page is drawn — no flash of the other colour. Nothing is
  stored on the account; a guest can choose too.
- The official pages switch as well (changed 2026-10-21; at first they stayed dark): in
  light their picture lies under a **white veil**, the cards are **white frosted glass**
  and the type is dark — the same look as the dark one, mirrored.
- Switching changes no page: every page names its colours (`docs/components.md`
  § Colours), and the theme is the values behind the names.

Frontend: `web/src/components/ThemeSwitch.tsx`, `useTheme` in
`web/src/components/site/settings.ts`, `SiteShell` (the document's `data-theme`), the
inline script in `web/index.html`, the per-theme glass and veil in `index.css`.

Tests: `e2e/visitor.spec.ts::B-19: switch between dark and light`
