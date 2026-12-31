# Deutsche Segel-Liga — Website

Official website of the **Deutsche Segel-Liga e.V.** plus the tools that support a matchday:
race result entry by the race committee, pairing lists, live view, and GPS tracking via
participant phones.

**The site is not one league.** The association runs several Series — 1. Liga, 2. Liga,
Junioren-Liga, DSL-Pokal — and the 1. Segel-Bundesliga is only *one* of them. Never brand the
site, its title, or its copy as "Segel-Bundesliga" / "Sailing Bundesliga", and never state one
series' configuration (18 teams, 6 boats, 48 races) as if it were a property of the site;
that name belongs only to an individual Series, e.g. as an example series name.

Beyond the association's own competitions, the site is a **service the association offers to
other clubs**, so that a club can organise its own events here. That is why an Event need not
belong to any Series, and why a club's leadership can create an event their own club hosts
(see Domain decisions and Permissions below).

## Where things are

| Path | Content |
|---|---|
| `api/` | FastAPI backend, SQLAlchemy 2.0 (async), Alembic |
| `web/` | React frontend (Vite 8 + TypeScript, HeroUI 3, Tailwind 4) |
| `e2e/` | Playwright tests against the running application |
| `docs/concepts.md` | **Terms and data model** — Series, Event, Squad, Scoring. Start here. |
| `docs/userstories/` | What the system should do, with tests included — one file per role, `README.md` is the index |
| `docs/journeys/` | **Journeys** — stories in the order they happen, across people: diagram, step table, walked by one test; `docs/traceability.md` § Journeys traces each step to story, tests, help and report |
| `docs/findings.md` | **Research findings** — API formats, League format, open questions |
| `docs/manage2sail.md` | **Manage2Sail** — the event token, the check-in report, the public entry/result endpoints, what cannot be written |
| `docs/gotchas/` | **Things that surprised someone** — read this before debugging anything odd |
| `docs/components.md` | **The frontend's building blocks** — read before writing a page |
| `docs/site-structure.md` | **The site structure** — leagues, chapter pages, depth pages, URLs and redirects (option E of #14), built in `web/src/pages/league/` |
| `scripts/` | `dev-stack.sh` (servers for e2e), `check.sh` (everything that must be green), `gen-api-client.sh` (the frontend's API client), `deploy.py` (staging, then production), `feedback.py` (the site's feedback, read from production — the `/feedback` skill) |
| `docs/deploy-server.md` | **Running the site on a server** — the Compose stack's runbook: machine, first install with sops, HTTPS, updates, backups; what still makes it pre-production |
| `compose.dev.yml` | **Backing services for development** — Postgres, SeaweedFS (S3), Mailpit; the API and web stay on the host, the header says which `SBL_*` to export |
| `deploy/compose/` | **The whole site in Docker Compose** — Postgres, API, the SPA behind Caddy, SeaweedFS; started with `compose.sh`, secrets sops-encrypted in `secrets.sops.env` (recipients: `.sops.yaml`); `README.md` there |
| `deploy/sap-local/` | **SAP Sailing Analytics on one machine** — the live scoring SAP hosts for us, run locally to build the integration against; the Google Cloud project with the Maps key; `README.md` there |
| `docs/PLAN_SEEDING.md` | **What a fresh installation starts with** — the real 2022–2026 results, news, press and pictures, no examples; the site seed and why nothing invented is in it, sources and their rights, phases S-0…S-6, open questions |
| `docs/PLAN_MEDIA.md` | **Pictures** — the media library and the automatic layout (galleries, shapes, crops), the plan Story R-2 is written from |
| `docs/PLAN_CLUB_SITE.md` | **A club's own site from the same code** — a second installation with a club profile, news categories, free pages, the WordPress import, feed aggregation; the plan |
| `docs/club-site-architecture.md` | **One code, several sites** — what is configuration, database, code; the settings row, site pages at `/<slug>`, legal pages, old addresses; the API contracts; both profiles' tests (`dev-stack.sh --profile club`) |
| `docs/PLAN_CLUB_INSTALLATIONS.md` | **Other clubs on this code** — hosted by the association or run by a club itself: licence, content out of the code, hosts out of the tooling, images on GHCR, first start, updates; the plan |
| `docs/PLAN_LIVE_IMPLEMENTATION.md` | **Live data, tracking, race control** — the agreed plan, make/buy vs SAP Sailing Analytics, phases |
| `api/app/imports/` | **Imports** from SAP Sailing (past DSBL matchdays, results) and Manage2Sail (entries, notice-board documents) — `uv run python -m app.imports --help`, Story A-14 |
| `api/app/tracking/` | **Boats on the water** — geometry, polar, course, passings, ranking, the emulator; `settings.py` holds every tuned constant (`SBL_TRACKING_*`) |
| `docs/decisions.md` | **Every domain decision in full** — the reasons and history behind the one-liners below |
| `docs/testing.md` | **Tests in full** — e2e stacks, journeys, evidence mode, Allure, traceability; the development details |
| `docs/workflow.md` | **From issue to merge in full**, and the language rules in full |
| `reference/` | Shallow clones of external repos for reference, not versioned |

Each reference repo has its own `CLAUDE.md` with details:
`reference/PairingList` (user's pairing generator), `reference/sailing-analytics`
(SAP Sailing Analytics API docs), `reference/segel-bundesliga` (previous attempt).

## Development

```bash
docker compose -f compose.dev.yml up -d   # Postgres, SeaweedFS, Mailpit (or: tilt up)
cd api
export UV_CACHE_DIR="$TMPDIR/uv-cache"   # ~/.cache is locked
uv sync
uv run python -m app.seed_test_setup     # schema + reference data + accounts; --reset starts over
uv run uvicorn app.main:app --reload
uv run pytest -n auto                    # sandbox off: the tests need the Postgres server
scripts/check.sh                         # everything that must be green, before every commit
```

- **Postgres only**, everywhere (decided 2026-11-11). Tests make their own databases
  (`api/tests/conftest.py`, set at module level).
- **Migrations chain** (since 2026-11-19, deutsche-segelliga.de runs): every model change is
  a new Alembic migration on top; the baseline `7133017ca682` is frozen
  (`tests/unit/test_migrations.py` fails on drift and on a changed baseline).
- **Deploying**: `scripts/deploy.py staging X.Y.Z` (tags `vX.Y.Z-rc.N`, builds on the
  server, runs it on a copy of production), then `scripts/deploy.py prod` (tags `vX.Y.Z` on
  the same commit, staging's images, nothing rebuilt); the server's `deploy.sh` refuses
  anything staging has not passed, and a release whose journeys did not walk green on
  staging (`deploy.py staging` walks them after deploying, `scripts/staging-journeys.sh`). `docs/deploy-server.md` § Our server. **Staging when
  the user asks for it** (or `/issue handover`); **production only on the user's explicit
  word**, each time — never as a follow-up of staging. Skipping `check.sh` (`--no-check`)
  is said in the report.
- **The frontend's API client is generated**: after any route or schema change run
  `scripts/gen-api-client.sh`, then `pnpm typecheck` in `web/` (`tsc --noEmit` checks
  nothing here). Nothing under `web/src/api/generated/` is edited; handler names become
  hook names; invalidate with generated keys or a path prefix; a closed set is an enum.
- **Test accounts**: `SBL_DEV_LOGIN=true` enables `/api/dev` and the role switcher —
  never in production or on Compose staging. The seeded cast (ASVW's `board@`, `teams@`,
  `treasurer@`; `serie@`, `orga@`, `regatta@`, …) and the practice season tests build
  (`season` fixtures, `app/practice.py`) are in `docs/decisions.md` § Testing different
  roles. The seed holds nothing invented. Test addresses use `example.com`.
- More: `docs/testing.md` (both suites, e2e stacks, journeys, Allure).

## Domain decisions

One line each; the reasons are in `docs/decisions.md`. **Where a line names a check, the
check is the rule** — change the code, not the list.

**One code, several sites**
- **The difference between the association's site and a club's (DSL, ASVW, RRV) is only
  configuration and database rows, never code** — the settings row (`GET /api/site`), site
  pages, data (`test_rules.py::test_the_code_names_no_site`, a ratchet;
  `docs/club-site-architecture.md`). What a site shows is derived from its data, not switched.
- A site page lives at `/<slug>`, never a path the app uses (`app/reserved_paths.txt`,
  generated from the routes; `test_reserved_paths_are_the_routes`); the legal notice and
  privacy policy are such pages, named in the settings, never unpublished or deleted
  (`tests/stories/test_site.py`). Old addresses are `ExternalId` rows (`old-path`).

**Competition**
- The site is several Series (1./2. Liga, Junioren, Pokal), and a service to other clubs:
  never brand it "Segel-Bundesliga"; an Event need not belong to a Series.
- Series instead of League + Season; a League links a series' years (`/1-liga/2026/act-3`).
- A league names its events (`League.event_term`): 1./2. Liga *Spieltag*, Junioren *Act*,
  Pokal the event's name; a text that knows no league says *Veranstaltung*
  (`scripts/check-docs.py`, Story B-22). URLs and code keep `act`/`matchday`.
- `Team` is the enrollment — `event_id` empty: the Series; set: the Event. A club enters
  up to `teams_per_club` teams per event, registered once per series.
- The Event defines the configuration (`team_count`, `boat_count`, `flight_count`); no
  magic constants. Scoring rules belong to the Series (`Series.scoring`).
- **Points are computed, never stored** (`compute_event`/`compute_series`;
  `test_rules.py::test_no_point_or_standing_is_stored`). Ties: places sailed, then the
  last race; a tie nothing breaks is shared; series ties by the better places, then the latest act (RRS A8).
  Missing an event costs participants + 1.
- Four states of an event, not one machine (`event_readiness.py`): saving never requires
  validity, publication is orthogonal to status, validity is computed, **the first race
  freezes the configuration** — never results. "Has racing started?" has one answer,
  `event_readiness.racing_started`; status changes only through `event_state.py`
  (`test_rules.py`); changing who sails before the start clears the draw
  (`tests/stories/test_the_field.py`).
- Closing is a declaration (`finish`; `cancel` from `planned`/`live`, never a `final` event;
  `reopen`); nothing freezes (`tests/stories/test_event_closing.py`).
- Races one at a time, transitions in `race_state.py`; recall/abandon clear entries.
- Pairing lists come from the Java tool's catalog (`app/pairing/schedules/`), never
  computed here; boats and their colours belong to the Event; the PDF is drawn in Python
  with `Event.print_settings`.
- Live updates are SSE version tokens, **published after the commit** (`app/live.py`),
  relayed to every API process over Postgres NOTIFY; the periodic loops run in the one
  holding an advisory lock (`app/background.py`). A public answer many ask for at once is
  cached seconds, keyed by the data's version (`app/cache.py`).
- Tracking: the tracker belongs to the boat; one course family; legs, passings and rank
  are derived, never stored (`default_pipeline()`).
- **On ice since 2026-12-01: the on-the-water part** — race control (WL-1, WL-3) and
  tracking (L-1…L-4); SAP Sailing does it. Code kept, tests skipped (`api/tests/on_ice.py`);
  build nothing new there. Result entry, penalties, live results and imports stay.

**Outside systems**
- External systems are matched via `ExternalId`, never by name; the first bridge is the
  club code (at M2S code + name).
- SAP Sailing: configuration flows to SAP (VA-15, refused once frozen), results flow back
  only through `app/imports/sap_results.py::apply_results`, which creates nothing; the
  leaderboard name is fixed at the first send; SAP is credited wherever its results show
  (`SapAttribution`); its tests run against the local SAP (`deploy/sap-local/`). Staging and the browser walks use a fake
  (`api/sap_fake/`), believed only as far as `tests/stories/test_sap_fake.py` finds it
  agreeing with the local SAP. The race
  committee wins over imports; an event scored on SAP refuses result entry.

**People and permissions**
- **Permissions are relation tuples; `MODEL` in `app/models/auth.py` is the truth**, asked
  only through `app/authz.py` and written only through `app/services/grants.py` (ruff
  TID251). Never gate on a summary role (`User.roles`). An event's tools follow
  `GET /api/events/{id}/access`.
- **Who may call what is tested**: every open route has its reason
  (`tests/architecture/test_access.py`); **every signed-in route has a who-may row**, and
  everyone outside it is refused (`tests/architecture/test_authorization.py`) — a new
  route writes down who it serves. **A sidebar section is shown only to whom its routes
  serve** (each section's routes beside its `for` in `web/src/lib/workspace.json`,
  `test_a_section_shown_is_a_section_served`, #37).
- **A series' event is organized by the series, whoever hosts it**; a host club's admin
  organizes only its own events, outside a series, its `manager` (the team manager) none
  (review 4.1; `own_club` in `MODEL`). A club's treasurer is one of its members (review 4.3).
- A member and a sailor are one `Person`, with an account always, and **one address — the
  account's** (`tests/stories/test_one_address.py`). An active `ClubMembership` is
  "member" and "sails for"; only the membership writes the `member` tuple. Who is in a
  club is its admin's, who sails its manager's. A club keeps one admin.
- A club works with its people only after accepting the DPA, asked of the acting club
  (`dpa.ensure_for_person`).
- The site's `admin` takes effect only once its holder accepted the confidentiality
  undertaking (`authz.in_effect`, `CONFIDENTIAL`; `tests/stories/test_confidentiality.py`,
  the unbound admin in `test_authorization.py`).
- Participation is public, membership is not; a profile page can be switched off, a name
  in a result never.
- The waiver is one statement per competition; age picks the path; status is computed.
- "Mine" has one answer (`GET /api/me/contexts`); my space is sections declared per
  relation (`web/src/lib/workspace.ts`).
- **A list is narrowed, sorted and paged in the database**, never in the browser —
  `fastapi-filter` (`app/filters.py`) + `fastapi-pagination` (`app/pagination.py`); a
  sorted text column is `reading(n)`, the ICU collation (`test_rules.py`,
  `web/scripts/check-lists.mjs`).

**Money and files**
- A claim is on an event or a club; deciders are checked on the tuple, never the claimant.
- **Decided money is frozen and a claim is paid once** (partial unique index; approved
  total, payment amount and SEPA file stored). Money goes to the bank as a SEPA file.
  Formats come from libraries (`sepaxml`, `schwifty`, `openpyxl`, `segno`).
- Every stored file goes through `app/storage.py`; served only through the endpoint that
  checks who asks. An upload's type is its content (`uploads.sniffed`). Pictures are
  library entries (`app/services/media.py`); originals never served.
- Every picture shown is WebP in the size it is shown: crests and photos sized on read
  (`app/services/sized.py`), nothing stored rewritten (`test_a_picture_is_served_in_its_size`,
  `web/scripts/check-pictures.mjs`).
- Rich text is cleaned to an allowlist on every write (`app/services/rich_text.py`).
- Secrets are sops-encrypted for SSH keys (`scripts/check-sops.py`).

**AI assistants (MCP)**: `/api/mcp` (`app/mcp.py`) — every tool is a real route called
in-process as the token's person; tools = operations minus `EXCLUDED`, a named list shown
plus `find_operations`/`describe_operation`/`call_operation`; a token is never a REST
session; one endpoint per area, the areas only in `workspace.json` `areas`, every endpoint
from one `mcp.build`; a writing tool on an id of `CHECKED_PARAMS` takes the object's name
too, checked tolerantly before the route runs (`mcp-object-mismatch`); OAuth 2.1 sign-in from AI apps (`app/services/oauth.py`, the MCP SDK's
routes) yields the same token row; feature `mcp` (`tests/stories/test_mcp.py`,
`test_mcp_oauth.py`, `docs/decisions.md` § MCP).

**Guests**: public endpoints use `optional_user`; an invalid token is a guest, not an error.
Public endpoints show published data only and answer 404 for a draft.

## Permissions by area

| Area | Roles |
|---|---|
| Create clubs and enroll in Series | `admin` |
| Create Series | `admin` |
| Set a Series' participants, dates, publication | `admin`; the series' `manager` |
| Create and maintain Events | `admin`, site `race_officer`; the `manager` of the event or its series; the host club's `admin` for an event outside a series — never its `manager`, the team manager (review 4.1) |
| Accounts | `admin` |
| Draw the pairing list | every organizer of the event (as *Create and maintain Events*) |
| See, write and delete tuples on an object | its `admin` — site admin everywhere, a series' admin on its events, the host club's on its events outside a series; a club's admin on the club, its treasurer only among its members |
| Enter results, run races, trackers | `race_officer` of the event — held on it, its series or the site |
| Add a person to a club, invite, accept a request, crest, the club page (V-11) | `admin`; the club's `admin` (own club only); a person already in another club is invited and accepts, or asks and the club's admin accepts (V-15); one whose account cannot sign in yet only the site's `admin` adds |
| Register participants for Series/Event, squads, lineups | the club's `manager` or `admin` (own club), site `admin` |
| Create people (sailors) — a member of the club at once | `admin`; the club's `admin` for their own club — never its `manager` |
| Change people (sailors) | `admin`; a club's `manager` (or `admin`) for its active members, or people in no club; an address once set: `admin` only; **the date of birth: the person only** (V-4) |
| Put a person in a squad | the `manager` of a club they are an active member of (`manager from club`); site `admin` (anyone, who then is a member) |
| Accept an invitation, ask to join, leave | the person (their own account) |
| Link a parent to a person as guardian | the manager or admin of a club the person is a member of; site `admin` |
| Confirm a waiver for a person | the person; `admin`; the manager of a club they are a member of; their linked `guardian` while they are a minor |
| Write news and press releases, keep pictures | `editor` of the site (all); of a series or an event (that regatta's) |
| Write the site's own pages (R-4) | `editor` of the site — not a series' or an event's |
| Change what the site is — its settings row (A-16) | the site's `admin` |
| **Create** Event | additionally the `manager` of the series (its acts, naming any host) or the `admin` of the host club (outside a series only) |
| File an expense claim | `race_officer`/`jury`/`manager`/`helper` held directly on the event (or the first three on its series); `member` of the club |
| Decide and pay a claim | the event's direct `manager`, `treasurer` of event or club (and their admins); never the claimant |
| See a person's documents | the person; `manager` of an event they work at directly or of a club they are a member of |
| Bank account | its owner only |
| Access tokens for an AI assistant (S-11) | their owner only, never through a token |
| Send feedback | anyone signed in, never a guest (S-9) |
| Read feedback, mark it handled; mailed each new one | the site's `feedback_receiver` (read, mark, mailed); `admin` (read, mark — mailed only holding the tuple itself) (A-15) |
| Club's bank account, payment runs, SEPA and Excel exports | the club's `treasurer` (and its admin) — not its `manager` |

Defined as dependencies in `api/app/auth.py`; roles are checked fresh from the database on
**every** request so revocation takes effect immediately.

## Tests

- `api/tests/unit/` — logic; `api/tests/stories/` — **one story per test, its ID in the
  docstring**; `api/tests/architecture/` — the rules as checks (below); `web/tests/` —
  Vitest; `e2e/` — Playwright against `scripts/dev-stack.sh --workers 4`, one stack per
  worker, `data-testid` over text, every group a `describeStory("ID: …")`.
- Journeys (`docs/journeys/`) walk several stories in order; step IDs `J-n.k` are never
  renumbered. `scripts/check-docs.py` holds stories, tests, journeys and gotchas together.
- External APIs only through recorded fixtures — except SAP, against the local SAP.
- Details: `docs/testing.md`.

## From issue to merge

**Every change is committed on a feature branch** (the user, 2026-12-13) — **the smallest
fixes may go straight to `main`** (a typo, one label; decided 2026-12-22). A branch reaches
`main` only on the user's word, as a pull request merged with a merge commit, **never
squashed**; only `main` is deployed. For an issue:
`/issue` (branch, PR with `Refs #N` — never `Closes`, merge only on the user's word, hand
over to the stakeholder; an issue is done when they accept it on staging). Details:
`docs/workflow.md`.

## Working here

- **Before you debug, read `docs/gotchas/INDEX.md`.** When you were confidently wrong or
  lost more than ~15 minutes, write a note (`scripts/check-docs.py --new "…"`), with the
  one line that misled you under **Cause** — before you report the work finished.
- **A rule is a check, not a sentence.** ruff (`TID251`) where an import says it;
  `api/tests/architecture/test_rules.py` for the rest — one writer per status, one creator
  per `Team`, no router importing a router, **no router gaining a query**, no stored point
  or standing, every `Problem` code worded in both languages, this file's permission table
  against `MODEL`; **every route open without sign-in listed with its reason**
  (`test_access.py`); **every signed-in route's who-may row, everyone else refused**
  (`test_authorization.py`). Each keeps its known violations in a list tied to
  `docs/REVIEW_2026-11.md`, and the list is a **ratchet**: a new violation fails, so does
  a fixed one still listed. **Never add to a list to get green; fix the code.** A known
  defect is a `xfail(strict=True)` test (`test_known_defects.py`). A new rule comes with
  its check, and a check is believed only after it was seen failing on purpose.
- **Do something twice, make it a function** — `scripts/check.sh`, `dev-stack.sh`,
  `e2e/layout.ts::expectNoSidewaysScroll`, `web/src/components/` (read
  `docs/components.md` before writing a page; a component never imports from `pages/`),
  `web/scripts/check-colours.mjs` (names, never shades), `scripts/check-docs.py`.
- **Docs in this order**: the story (`docs/userstories/`), then the test (watch it fail),
  then the code, then the status marker and `Tests:` line; a lasting rule gets one line
  here and its reasons in `docs/decisions.md`; a surprise goes in `docs/gotchas/`. If a
  story recorded the wrong cause, correct it.

## Language

**English everywhere** — code, docs, commits, API, UI source; German is a full i18n
translation (`web/src/i18n/locales/{en,de}/`, ICU MessageFormat, `pnpm check:i18n`).
The backend words nothing at a call site: errors are RFC 9457 Problems with a code
(`raise Problem(status, code, title)`, never `HTTPException`), worded by the frontend's
`errors` namespace; mails are Jinja2 templates per language (German by default); the few
sentences a route answers are TOML catalogs (`app/i18n.py`). Domain terms: Wettfahrt →
Race, Spieltag → Matchday (on screen the league's word, below), Wettfahrtleitung → Race committee, Serie → Series, Verein →
Club, Segler → Sailor, Mannschaft → Team, Kader → Squad, Aufstellung → Lineup, Liga →
League, Boot → Boat, Ausrichter → Host club, Revier → Venue. Details: `docs/workflow.md`.
