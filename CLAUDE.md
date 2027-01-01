# Deutsche Segel-Liga — Website

Official website of the **Deutsche Segel-Liga e.V.** plus the tools of a matchday: result
entry by the race committee, pairing lists, live results.

**The site is not one league.** The association runs several Series — 1. Liga, 2. Liga,
Junioren-Liga, DSL-Pokal; the 1. Segel-Bundesliga is only *one* of them. Never brand the
site, its title or its copy "Segel-Bundesliga" / "Sailing Bundesliga", and never state one
series' configuration (18 teams, 6 boats, 48 races) as the site's. The site is also a
**service to other clubs**: an Event need not belong to a Series, and a club's leadership
can create an event their club hosts.

## Where things are

| Path | Content |
|---|---|
| `api/`, `web/`, `e2e/` | FastAPI + SQLAlchemy 2.0 async + Alembic; React (Vite, TS, HeroUI 3, Tailwind 4); Playwright |
| `docs/concepts.md` | **Terms and data model — start here** |
| `docs/userstories/`, `docs/journeys/` | What the system does, one file per role; stories in order across people |
| `docs/gotchas/` | **Read `INDEX.md` before debugging anything odd** |
| `docs/components.md` | The frontend's building blocks — read before writing a page |
| `docs/decisions.md`, `docs/testing.md`, `docs/workflow.md` | The full text behind this file: decisions, tests and development, workflow and language — and the full register of where things are (`workflow.md`) |
| `docs/deploy-server.md`, `deploy/` | Running the site on a server; Compose stack, local SAP |
| `docs/PLAN_*.md` | Plans still open (seeding, media, club sites, club installations) |
| `scripts/` | `check.sh` (all that must be green), `dev-stack.sh`, `gen-api-client.sh`, `deploy.py` |
| `reference/` | Shallow clones of external repos, each with its own `CLAUDE.md`; not versioned |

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

- **Postgres only.** **Migrations chain**: every model change is a new migration; the
  baseline `7133017ca682` is frozen (`tests/unit/test_migrations.py`).
- **Deploying**: `scripts/deploy.py staging X.Y.Z`, then `scripts/deploy.py prod` (same
  commit, staging's images). **Staging when the user asks; production only on the user's
  explicit word**, each time, never as a follow-up of staging. `--no-check` is said in the
  report. `docs/deploy-server.md` § Our server.
- **The API client is generated**: after a route or schema change `scripts/gen-api-client.sh`,
  then `pnpm typecheck` in `web/`; nothing under `web/src/api/generated/` is edited.
- `SBL_DEV_LOGIN=true` (role switcher) never in production or on staging; the seeded cast is
  in `docs/decisions.md` § Testing different roles. Test addresses use `example.com`.

## Domain decisions

One line each; reasons and full wording in `docs/decisions.md`. **Where a line names a
check, the check is the rule** — change the code, not the list.

**One site, several series**
- Series instead of League + Season; a League links a series' years (`/1-liga/2026/act-3`).
- A league names its events (`League.event_term`); no league: *Veranstaltung*
  (`check-docs.py`, B-22). URLs and code keep `act`/`matchday`.
- `Team` is the enrollment (`event_id` empty: the Series; set: the Event); up to
  `teams_per_club` per event. The Event holds the configuration; scoring belongs to the Series.
- **Points are computed, never stored** (`test_no_point_or_standing_is_stored`); ties per RRS A8.
- An event has four states, not one machine (`event_readiness.py`); **the first race freezes
  the configuration**, never results; status changes only through `event_state.py`, races
  through `race_state.py`; closing is a declaration (`test_event_closing.py`).
- Pairing lists come from the Java tool's catalog (`app/pairing/schedules/`), never computed.
- Live updates are SSE version tokens **published after the commit** (`app/live.py`).
- Race control on the water and tracking were removed (2027-01); SAP Sailing does it.

**Outside systems**
- External systems are matched via `ExternalId`, never by name.
- SAP Sailing: configuration goes out (refused once frozen), results come back only through
  `sap_results.apply_results`; tests against the local SAP, staging uses `api/sap_fake/`
  (`test_sap_fake.py`); an event scored on SAP refuses result entry.

**People and permissions**
- **Permissions are relation tuples; `MODEL` (`app/models/auth.py`) is the truth**, asked
  only through `app/authz.py`, written only through `app/services/grants.py` (ruff TID251).
  Never gate on `User.roles`.
- **Every open route has its reason** (`test_access.py`); **every signed-in route has a
  who-may row**, everyone else refused (`test_authorization.py`); a sidebar section shows
  only to whom its routes serve (`workspace.json`).
- A series' event is organized by the series; a host club's admin organizes only its own
  events outside a series, its `manager` none (review 4.1).
- A member and a sailor are one `Person` with an account and **one address**
  (`test_one_address.py`); only `ClubMembership` writes the `member` tuple.
- A club works with its people only after accepting the DPA; the site's `admin` takes effect
  only after the confidentiality undertaking (`authz.in_effect`).
- Participation is public, membership is not. "Mine" is `GET /api/me/contexts`.
- **A list is narrowed, sorted and paged in the database**, never in the browser
  (`app/filters.py`, `check-lists.mjs`).

**Money and files**
- A claim's decider is the model's `treasurer`, never the claimant; **decided money is
  frozen and a claim is paid once**; money leaves as a SEPA file; formats from libraries.
- Every stored file goes through `app/storage.py`, served only by an endpoint that checks who
  asks; an upload's type is its content; every picture shown is WebP in its shown size
  (`app/services/sized.py`).
- Rich text is cleaned on every write (`rich_text.py`); secrets are sops-encrypted
  (`check-sops.py`).

**AI assistants**: `/api/mcp` calls the real routes as the token's person (`docs/decisions.md` § MCP).
**Guests**: an invalid token is a guest; public endpoints show published data, 404 for a draft.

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
| Enter results, run races | `race_officer` of the event — held on it, its series or the site |
| Add a person to a club, invite, accept a request, crest, the club page (V-11) | `admin`; the club's `admin` (own club only); a person already in another club is invited and accepts, or asks and the club's admin accepts (V-15); one whose account cannot sign in yet only the site's `admin` adds |
| Register participants for Series/Event, squads, lineups | the club's `manager` or `admin` (own club), site `admin` |
| Create people (sailors) — a member of the club at once | `admin`; the club's `admin` for their own club — never its `manager` |
| Change people (sailors) | `admin`; a club's `manager` (or `admin`) for its active members, or people in no club; an address once set: `admin` only; **the date of birth: the person only** (V-4) |
| Put a person in a squad | the `manager` of a club they are an active member of (`manager from club`); site `admin` (anyone, who then is a member) |
| Accept an invitation, ask to join, leave | the person (their own account) |
| Link a parent to a person as guardian | the manager or admin of a club the person is a member of; site `admin` |
| Confirm a waiver for a person | the person; `admin`; the manager of a club they are a member of; their linked `guardian` while they are a minor |
| Write news and press releases, keep pictures | `editor` of the site (all); of a series or an event (that regatta's) |
| **Create** Event | additionally the `manager` of the series (its acts, naming any host) or the `admin` of the host club (outside a series only) |
| File an expense claim | `race_officer`/`jury`/`manager`/`helper` held directly on the event (or the first three on its series); `member` of the club |
| Decide and pay a claim | `treasurer` of the event or the club, by the model (and their admins; the host club's treasurer is its events'); never the claimant |
| See a person's documents | the person; `manager` of an event they work at directly or of a club they are a member of |
| Bank account | its owner only |
| Access tokens for an AI assistant (S-11) | their owner only, never through a token |
| Send feedback | anyone signed in, never a guest (S-9) |
| Read feedback, mark it handled; mailed each new one | the site's `feedback_receiver` (read, mark, mailed); `admin` (read, mark — mailed only holding the tuple itself) (A-15) |
| Club's bank account, payment runs, SEPA and Excel exports | the club's `treasurer` (and its admin) — not its `manager` |

Roles are checked fresh from the database on **every** request (`api/app/auth.py`).

## Tests

`api/tests/{unit,stories,architecture}` — a story test names its story ID in the docstring;
`web/tests/` Vitest; `e2e/` Playwright on `scripts/dev-stack.sh`, `data-testid` over text.
External APIs through recorded fixtures, SAP against the local SAP. `docs/testing.md`.

## Working here

- **Branch per change**, tiny fixes straight to `main`; merge (never squash) only on the
  user's word; an issue's PR says `Refs #N`, never `Closes` (`/issue`, `docs/workflow.md`).
- **A rule is a check, not a sentence** (ruff TID251, `tests/architecture/`). Known
  violations are a **ratchet** tied to the review: **never add to a list to get green; fix
  the code.** A new check is believed only after it was seen failing.
- **Docs in this order**: story, test (watch it fail), code, status marker. A lasting rule
  gets one line here, its reasons in `docs/decisions.md`. When you were confidently wrong or
  lost ~15 minutes: a gotcha (`scripts/check-docs.py --new "…"`) before reporting done.
- Do something twice, make it a function; read `docs/components.md` before writing a page.

## Language

**English everywhere** — code, docs, commits, API, UI source; German is an i18n translation
(`web/src/i18n/locales/`, `pnpm check:i18n`). The backend words nothing: errors are
`Problem(status, code, title)`, never `HTTPException`; mails are Jinja2 per language.
Terms: Wettfahrt → Race, Spieltag → Matchday, Wettfahrtleitung → Race committee, Verein →
Club, Mannschaft → Team, Kader → Squad, Aufstellung → Lineup, Ausrichter → Host club.
Details and the full glossary: `docs/workflow.md`.
