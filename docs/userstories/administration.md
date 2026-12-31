# Administration

Part of the [user stories](README.md); the format, the status marks and the
identifier rule are explained there.

Administration sets up what everyone else works on: clubs, the series of a year and
who sails in it, the accounts and their roles. The last group is the screens themselves,
which have to work on a phone because the administrator stands on a jetty as often as
at a desk.

## Master data

### A-1 ● Create clubs
As **administration** I want to **create and maintain clubs**,
so that **teams, accounts, and matchdays can reference them**.

Acceptance criteria:
- Name, abbreviation, and location are required; website and crest optional.
- The address (slug) is created from the abbreviation; umlauts are spelled out so `BYCÜ` and
  `BYC` don't collide. A taken address is rejected rather than silently overwritten.
- Abbreviations are **not** normalized: `BYC (BA)` and `BYC (BE)` are different clubs.
- **A changed abbreviation reaches every table**: the club's teams carry it as their name,
  so they are renamed with it, past seasons included (a second team keeps its number). The
  address stays, so links keep working. Found 2026-12-16 on `BYCB`.
- **A change is in the audit log** (found on production 2026-12-30): every `PATCH` of a
  club writes one `club_updated` row naming who changed it and, per changed field, the old
  and the new value; a `PATCH` that changes nothing writes none.
- **Only the site's `admin`** creates and maintains clubs and the other master data
  (decided 2026-10-24, `require_master_data`): the race committee, club accounts and
  editorial cannot. Until 2026-10-24 the site's `editor` could too; editorial writes news
  and keeps pictures (Stories R-1, R-2) and organizes nothing.

Endpoints: `POST /api/admin/clubs`, `PATCH /api/admin/clubs/{slug}`

Tests: `api/tests/stories/test_master_data.py::TestClubCreation` (the new abbreviation:
`::test_a_new_abbreviation_reaches_the_tables`; the audit row:
`::test_a_change_of_a_club_is_in_the_audit_log`),
`api/tests/stories/test_series_assignment.py::TestClubCreationAndAssignment::test_only_the_admin_creates_a_club`

### A-7 ● Club can exist without competition
As **administration** I want to **create a club that does not yet participate in any competition**,
so that **master data and participation remain separate**.

Already built that way (see [A-1](#a-1--create-clubs) and
[A-3](#a-3--assign-clubs-to-series)) and recorded here because it is easily forgotten:

- A club is created with its **name**, nothing else.
- It can maintain its page, have organizers and sailors, without belonging to a series.
- Publicly, it only appears with its first **accepted** participation.

Tests: `api/tests/stories/test_series_assignment.py::TestClubCreationAndAssignment`

### A-14 ● Import clubs, past seasons and event documents from SAP Sailing and Manage2Sail
As **administration** I want to **pull what SAP Sailing Analytics and Manage2Sail already
hold into this site with one command**, so that **past seasons, the clubs and the
notice-board documents are here without being typed in**.

The two systems hold different halves of a competition (`docs/manage2sail.md` §6): SAP
the league's matchdays — races, boats, the scored results; Manage2Sail the registrations
and the event's documents (notice of race, sailing instructions, notices to competitors).

Acceptance criteria:
- **A command, not a screen:** `uv run python -m app.imports sap …` and
  `… m2s …` in `api/`. Only public endpoints are read — no SAP secret, no M2S token — and
  nothing is ever written back to either system.
- **SAP** (`sap --year 2023`, `sap --years 2021-2023`, `sap --regatta "<name>"`,
  `sap --all`): every regatta named
  `1./2. Segel-Bundesliga YYYY - City (n)` becomes an **event** in the series
  `1./2. Segel-Bundesliga YYYY` of the league `dsbl`, with its clubs entered, its boats
  (sail number and the colour SAP has), 16 flights of races and every team's result.
  The matchday is the `(n)` in the name, or the order of the dates where the year's
  names carry none. Points are then **derived** here (`compute_event`), never copied.
- **The Junioren-Liga** is on another SAP host, `hnv.sapsailing.com` (`--base-url`,
  decided 2026-10-23 — `docs/findings.md` §3a): every regatta named
  `Deutsche Junioren Segel-Liga YYYY - Act n …` becomes act *n* of the series
  `Junioren-Segelliga YYYY` of the league `junioren-liga` — the seed's series of that
  year when there is one. A suffix like `(Finale)`, `Nord` or `Mitte` goes into the
  title. The names carry no city, so the act has no venue until someone sets it. The
  cup, `Deutscher Junioren- & Segel-Liga Pokal YYYY` (decided 2026-11-06), is the one act
  of `DSL-Pokal YYYY` in the league `dsl-pokal`; a club's senior and junior team
  (`NRV_Sen`, `NRV_Jo`) are its teams 1 and 2, in the table's order. The seed carries
  2026's, recorded in `api/app/seed_data/pokal-2026/`.
  - **A club can sail two teams in one act** (`KiYC 1`, `KiYC 2`): the number after the
    code is the team, the code before it the club. The second is a team of its own —
    `KYC (SH) 2`, in the act and in the series, scored on its own as SAP scores it.
  - **The Junioren host spells some codes differently**, and an explicit alias table maps
    those to ours (`BaYC` → `BYC`, `KiYC` → `KYC (SH)`, … in `app/imports/sap.py`) — a
    reviewed line per club, still never a name comparison.
  - A placeholder competitor (`No Show`) is no club: it is reported, not entered.
  - Without tracked starts an act takes the dates the regatta list gives (`startDate`,
    `endDate`) — the juniors' acts track none — and counts as over once its last day, or
    else SAP's last scoring update, lies a day back.
- **Manage2Sail** (`m2s --event <uuid>`): the event (title, dates), the clubs and teams
  of its entry list, and the **documents** on its notice board — title, kind (notice of
  race, sailing instructions, notice, other), date and the public download link. The
  file stays at Manage2Sail; the site links it. `--to <event id>` attaches it to an event
  that already exists here — the usual case, since the SAP import or an organizer created
  it.
- **One Manage2Sail event, two acts** (decided 2026-10-28): the league registers a weekend
  once at Manage2Sail, one class per league (`1.Segel-Bundesliga`, `2.Segel-Bundesliga`).
  `--regatta <class>` takes that class alone and keys the link by event *and* class, so
  both leagues' acts link to the same weekend. The **season's own event** — the notice of
  race of the whole year — goes to the **series' notice board** (`--to-series <slug>`,
  shown at `/:league/notice-board`); `--no-entries` takes documents only.
- **Notice boards come from Manage2Sail, never invented** (decided 2026-10-28): the seed
  replays the 1. and 2. Liga 2026's public answers, recorded by `scripts/record-m2s.py`
  into `app/seed_data/m2s-2026/` — **documents only**, since the teams came from TracTrac
  and Manage2Sail's entries cannot be tied to a club (a shared club code, a sail number the
  team typed); no person's name is recorded. Today that is the season's notice of race on
  each league; the acts' own boards are empty at Manage2Sail.
- **Matching is by `ExternalId`, never by name.** A club is keyed by its **club code**
  (SAP's `shortName`, M2S's `ClubCode` — `HSC`, `NRV`), case-insensitive, since both
  systems spell the names differently. A club this site already has with that code as its
  short name is linked on the first run rather than duplicated; an unknown one is created.
  Events, races and documents are keyed by the source's UUID.
- **Repeatable:** a second run with unchanged data changes nothing and says so.
- **The race committee wins** (Domain decisions): a result already recorded here that
  differs from the source is kept and reported as a conflict, never overwritten.
- SAP's `carriedPoints` — points a team carries into the matchday — become the team's
  **matchday penalty** (Story WL-4), under the same rule.
- **Imported competitions start as drafts**, unless `--publish`: a past season appearing
  on the public site is a decision, not a side effect.
- **The Junioren-Liga's acts** (decided 2026-10-23) come from their own SAP host:
  `app.imports sap --base-url https://hnv.sapsailing.com/sailingserver/api --years 2026
  --publish`. (Staging on Render ran this on every build; it was removed 2026-10-28.)
- Each run is an `ImportRun` row and prints what it created, updated, left unchanged,
  and what conflicted or failed.
- **The 1. and 2. Liga 2026 from TracTrac** (decided 2026-10-27, `docs/PLAN_SEEDING.md`):
  the league sailed 2026 on TracTrac, which has no open data. Its results come from what
  is published — each act's **event scoreboard**, exported from TracTrac's viewer as a
  PDF (per club its place in every flight, redress, the matchday penalty), and each act's
  **pairing list** on deutsche-segelbundesliga.de (per flight which club sailed which boat
  in which race). `scripts/record-dsbl-2026.py` records both into
  `api/app/seed_data/dsbl-2026/`, one file per act and division, and refuses to write
  unless every race holds places 1 to 6 once and every club's places, redress and
  penalty add up to TracTrac's total. `uv run python -m app.imports tractrac` imports
  those files:
  - every act becomes an event of `1./2. Segel-Bundesliga 2026` with its clubs, boats,
    all 16 flights of its pairing list and the results of the flights sailed; points are
    derived here and compared with TracTrac's — a difference is a warning;
  - a club is keyed by the **league's code** (`BOH-YC`, `KYC (BW)`); a code that differs
    from this site's is mapped by a reviewed table (`app/imports/tractrac.py`), never by
    name;
  - an act already here under the same matchday is taken over only while it has no
    result; one that has results is a conflict, reported and left alone;
  - the same rules as SAP's: repeatable, the race committee wins, drafts unless
    `--publish`, the matchday penalty as the team's (Story WL-4).
- Sailors are **not** imported: SAP carries none for the league (its "sailor" is the club),
  and Manage2Sail's public list has names but no id to match them by. That is VA-1's job,
  with the check-in report's World Sailing ids.

Open: **An act with two host clubs** (Starnberg (1): MRSV and DTYC) is imported without
a host — the model has one per event.
Also open: SAP's attribution notice under imported results (`docs/findings.md` §3). (The
imported documents are on the act's and the season's notice boards since 2026-10-28.)

Tests: `api/tests/stories/test_imports.py::TestSapImport`,
`api/tests/stories/test_imports.py::TestJuniorenImport`,
`api/tests/stories/test_imports.py::TestManage2SailImport`,
`api/tests/stories/test_import_m2s_league.py`,
`api/tests/stories/test_import_tractrac.py::TestTracTracImport`,
`api/tests/unit/test_import_parsing.py`

## The series and who sails in it

### A-6 ● Create series and select clubs
As **administration** I want to **create a series and select clubs in the process**, so that
**a new year is set in one step**.

Acceptance criteria:
- To create, **name and year** suffice; without its own abbreviation, the name applies.
- **Clubs can be selected immediately** — they become the teams. They then appear in this
  series on the public page.
- Participants can be changed later.
- A club under which races have already been **sailed in this series** cannot be removed:
  results depend on it.
- An unknown club is **named**, not silently skipped.
- Administration sees **all years**, not just the current — they plan ahead. Publicly only
  the current year remains visible.
- A **series' manager** (Story Z-2, journey J-4) edits their series in the same *Series*
  tab — its clubs, squad limits, description, publication — and sees only their own
  series there; creating a series stays the league office's, so the tab has no *New
  series* button for them. Until 2026-10-24 the tab showed them the editor's notice
  ("created by the business office only") although the API let them edit.
- **Since #32 a series is organized in its own context** (Story Z-10),
  `/me/series/:id/<section>`: *Clubs & registrations* (the clubs, and the applications to
  decide, A-9), *Dates & publication* (first and last day, publish, the public
  description), *Squad size & scoring* (the squad limits; the scoring rules have no
  editor yet), *Race committee & jury* (the series' tuples), *Events* (each opening the
  event's context, drafts included) and *Standings*. The series manager offers the clubs
  from the event wizard's host list (`GET /api/admin/events/create-options`), because the
  league office's club list is the site admin's alone.

This is the opposite direction to [A-3](#a-3--assign-clubs-to-series): there you attach a
club to multiple series, here a series to multiple clubs. Both write the same `Team` rows.

Endpoints: `POST /api/admin/series`, `PATCH /api/admin/series/{id}`,
`PUT /api/admin/series/{id}/clubs`, `GET /api/admin/series`

Tests: `api/tests/stories/test_create_series.py`, `e2e/lifecycle.spec.ts`,
`e2e/lifecycle.spec.ts::A-6: the club picker searches every club, not the first hundred`

Open: The interface for this is missing — only via API so far. Only `admin` creates a
series. Until 2026-10-24 editorial could also create clubs and this note left open whether
that should remain; decided then: clubs and every other piece of master data are the
site's `admin`'s alone ([A-1](#a-1--create-clubs)).

### A-3 ● Assign clubs to series
As **administration** I want to **assign a club to one or more series**,
so that **it appears in the right competitions**.

Only the site's `admin` assigns (master data, [A-1](#a-1--create-clubs)); until 2026-10-24
the site's `editor` could too.

There are multiple series side by side: 1st and 2nd German Sailing League, Juniors, Sailing
Champions League — each for a specific year. A club can compete in multiple at once.

Acceptance criteria:
- A newly created club does **not** appear on the public page as long as it is not assigned
  to a series.
- A club can be assigned to **one or multiple** series.
- **The year is in the series.** An assignment to "DSBL 2026" does not apply to "DSBL 2027" —
  there you must assign anew.
- An assignment under which races have already been sailed cannot be removed: results depend
  on it.
- Administration sees even **not yet assigned** clubs; otherwise, they could not be found.

Model: the assignment *is* `Team` — (club, series). No separate table is needed.

Endpoints: `PUT /api/admin/clubs/{id}/series`, `GET /api/admin/clubs`,
`GET /api/clubs?year=&series=`

Tests: `api/tests/stories/test_series_assignment.py`

### A-9 ● Accept or reject participation
As **administration** I want to **accept or reject applications**,
so that **only those who belong come to the field**.

Acceptance criteria:
- Administration sees all open applications per series.
- **So does the series' organizer, for their series** — the `manager` of the series (or of
  the event, for an application to one event), who decides them like administration does.
  They could already set the series' clubs directly (A-6), so deciding an application
  gives them nothing new; refusing it only sent them to the league office for a club
  they could have added themselves (found by Journey J-4, decided 2026-10-17). Listing
  without naming their series or event, or deciding someone else's, is refused (403).
- **Accepting** makes the club a participant — from then on everything applies as with a
  directly set assignment.
- **Rejecting** needs no reason but can have one: the club should learn why.
- Administration can **continue to assign directly**, without application. The path from above
  remains; the application is a convenience, not a requirement.
- An accepted participation under which races have already been sailed cannot be revoked — results
  depend on it.
- Every decision is logged: who, when, what.
- **Saving the field decides no application** (decided 2026-12-02): the organizer's list
  of entered clubs ticks only accepted ones, and saving it leaves a waiting or rejected
  application as it is, the reason included — accepting and rejecting happen in the
  applications list. Ticking a club that applied still accepts it (V-6, from above).

Screen (Story Z-10, #32): the series' *Clubs & registrations* section lists its open
applications above the clubs, each with *Accept* and *Reject* and an optional reason; the
series' `registrations_open` to-do leads there. An application to one event waits on that
event's *Clubs* the same way (found by Journey J-8, 2026-12-02): its open applications
above the field, *Accept* (the club is then in the field below) and *Reject* with an
optional reason the club reads in its own list; the event's `registrations_open` to-do
leads there. One list, both places (`ApplicationDecisions`).

Endpoints: `GET /api/admin/applications`, `POST /api/admin/applications/{team_id}/accept`,
`POST /api/admin/applications/{team_id}/reject`

Tests: `api/tests/stories/test_participation.py::TestDecidingOnApplications`,
`e2e/journey-hosted-event.spec.ts`

## Accounts and roles

### Z-2 ◐ Access is a relation tuple: user · relation · object
As an **administrator** I want to **say who is what to which thing** — manager of club
A and B, race officer of event C, admin of the site — so that **everyone can only do
what they are responsible for, and a club running its own regatta here never holds the
league's keys**.

Permissions are **relation tuples** in the Zanzibar/OpenFGA sense, at the size this site
needs and without the server: ``user:relation:object``. The model is written in
OpenFGA's DSL (`MODEL` in `app/models/auth.py`) and that string *is* the definition —
parsed at import, interpreted by `User.can(...)`. The tuples live in one table (`Grant`,
`access_grant`) whose object is one of four foreign keys, all NULL for the site: the
database cascades and joins, and a check needs no lookup.

The model — almost every relation is scoped by a club, a series or an event:
- `site`: `admin`, `editor`, `race_officer` — the league office, its editorial and its
  race committee. The site's admin is admin of everything; the site's editor writes the
  site's news and keeps its pictures (R-1, R-2) and organizes nothing.
- `club`: `admin` decides who is **in** the club — members (V-8, V-9), organizers (A-8),
  the club's crest (V-3), club assignment (Z-3), the club's tuples among its members;
  `manager` decides who **sails** — squads (V-1), lineups (V-2), registrations (V-5,
  V-6); `treasurer` pays the costs of every event the club hosts (Story F-1). A club
  has no race committee of its own: the events it hosts get theirs from the event, the
  series or the site, or from the club's admin, who is admin of those events.
- `series`: `admin` (everything within the series, its events included, and its people),
  `manager` (participants, events, publication — a cup series run by someone other than
  the league office), `race_officer`, `jury`, `editor` (writes the series' and its events'
  news and keeps their pictures, R-1, R-2 — organizes nothing; decided 2026-10-24).
- `event`: `admin` (everything within the event: setup, results, and who holds what on
  it), `manager` (the organizer of the event-organizer stories: setup, clubs, boats,
  schedules, publication — not the people), `race_officer` (results, race control,
  trackers), `jury` (the protest committee; announcements, VA-11), `editor` (that
  event's news and pictures, R-1, R-2 — organizes nothing), `treasurer` (checks
  and pays the event's expense claims, F-1), `helper` (works the day — no power on the
  event, but a claim on its costs and their documents seen by its organizers, VA-12).
- `sailor`: `guardian` — a parent the child's club linked (V-13), who accepts the child's
  liability waiver online while the child is a minor (S-8). Nothing implies it and it
  implies nothing; a sailor has no admin, so it is written by the child's club through
  its own endpoints, or by the site's admin.

The rewrite rules (`or … from …` in the DSL) say what implies what: an object's `admin`
is each of its other relations; a series' admin, manager, race officer or jury is that of
every event in the series; the host club's treasurer is that of every event it hosts, its
admin that of the events it hosts **outside a series** — a series' event is organized by
the series, whoever hosts it (decided 2026-12-16) — and its manager, the team manager, of
none (review 4.1, 2026-11-12); the site's race committee is manager of every event — the
league's committee keeps the setup rights it always had, while a race officer appointed
for one event only runs its races; the site's editor is editor of every series and event,
and a series' editor of its events'. Nothing else inherits. Until 2026-10-24 the site's
editor was also manager of every event (`or editor from site` on `event.manager`); that
line is gone — editorial writes about regattas, it does not run them.

Acceptance criteria:
- A tuple is written and deleted **one at a time**; deleting one leaves every other
  tuple of the person in place. (The earlier "set roles" endpoint rebuilt the rows from
  a list of names and silently dropped every per-club grant on any edit.)
- One person holds as many tuples as they have responsibilities — manager of two clubs
  and race officer of two events is four rows.
- The **schema decides what can be written**: `manager` on the site or `admin` on a
  club is refused (`tuple-relation-invalid`); an object that does not exist is a 404
  (`tuple-object-missing`); a malformed object string a 422 (`tuple-object-invalid`);
  a duplicate a 409 (`tuple-exists`).
- **Who may see and write tuples on an object: its `admin`** — through the model, so the
  site's admin everywhere, a series' admin on its events, the host club's admin on the
  events it hosts outside a series. An event's manager sets it up but does not name its people. A club's
  admin names its **treasurer** only among the club's active members
  (`tuple-not-a-member`, review 4.3): the treasurer reads every claimant's IBAN. Its
  organizers need not be members (A-8); the site's admin names anyone. Anyone else is refused (`tuple-forbidden`). Site
  tuples are the site admin's alone.
- A race officer of one event enters results there and is refused next door, cannot
  change that event's setup, and the admin event list shows only the events their
  tuples reach. The league office's gates (`require_site`) count site tuples only.
- Deleting one's own `admin` is refused (`tuple-self-lockout`); deleting a club's last
  `manager` follows A-8 (`last-organizer`).
- A deleted tuple takes effect immediately, not when the token expires.
- **Every refusal of a guard is a typed problem** (RFC 9457, `app/auth.py`), never a
  sentence the screen has to parse: no token is `not-signed-in`, an expired one
  `session-expired`, a forged one `token-invalid`, a blocked account `account-inactive`
  (all 401); a missing relation is `forbidden` (403) with the relations that would have
  passed as `required`; an unknown event or series in the path is `<thing>-not-found`
  (404) before any permission question. Every guarded route answers this way.
- Every write and delete is written to the audit log with relation and object.
- A blocked account cannot sign in.
- **Bootstrap:** an address listed in `SBL_ADMIN_EMAILS` becomes `admin` automatically on
  its first successful sign-in (any provider) — otherwise a fresh deployment has no one
  who can write the first tuple at all. Checked on every sign-in, not just account
  creation. See `docs/deploy-server.md`, "The first admin".

**Summary roles.** The navigation and the help page still speak of roles; those are
**derived** from the tuples (`User.roles`, `Role`): `admin`, `editor`, `race_officer`,
`jury`, `treasurer` and `helper` for the relation held anywhere, `club_admin` for `admin` of some club,
`team_manager`, `series_manager` and `event_manager` for `manager` **or** `admin` of some
club, series or event (an admin is a manager, says the model). Never a permission check —
that is `authz.check`.

**One facade** (`app/authz.py`, decided 2026-10-17): every permission question goes
through `check` (FGA's Check), `read` (is exactly this tuple written), `list_objects`
(FGA's ListObjects) and `ensure` (check or a typed 403), objects named as `ObjectRef`
(`club:3`); writes stay in `app/services/grants.py`. Its names are OpenFGA's so the
in-process interpreter could become an OpenFGA server with the callers unchanged. What
that switch would still need: the checks become async calls, an event's `series` and
`host_club` become tuples (today they are foreign keys the check reads off the row),
and `DELETE /api/auth/tuples/{id}` names the tuple instead of its row id. Before this,
hand-written shortcuts disagreed with the model: a club's admin could not create an
event their club hosts, and a series' or host club's manager could not open a waiver
scan of the event.

Club **membership** is a person's `ClubMembership`, not a tuple (#40, Story Z-5) — so the
Accounts section shows roles, not who is in which club.

Screens: the **Accounts** section of the league office (`/office/accounts`) lists each account's tuples — relation, then the
object — with a delete on each and a "＋" that asks object type, relation and object, in
that order, offering only what the model defines. Each object carries its own side,
"People": who holds what on this event, series or club, with add-by-email and remove —
on the event panel, the opened series row and the club screen's Members tab, for whoever
is that object's admin. Since #32 the league office is the site's alone (A-11): a
series', an event's or a club's organizer works in that object's own context, and the
site's editor has the office's News and Media alone.

Endpoints (FGA's vocabulary): `GET /api/auth/model`, `GET /api/auth/tuples?object=event:3`
(read), `POST /api/auth/tuples` (write: `{user, relation, object}`, user by email),
`DELETE /api/auth/tuples/{id}`; `UserOut.tuples` lists a person's, `UserOut.roles` the
summary roles.

Open: the Accounts tab does not yet filter by relation or object.

Tests: `api/tests/stories/test_login_and_roles.py::TestRoles`,
`api/tests/unit/test_authz.py`,
`api/tests/stories/test_login_and_roles.py::TestTuples`,
`api/tests/stories/test_login_and_roles.py::TestOrganizers`,
`api/tests/stories/test_login_and_roles.py::TestAdminWhitelist`,
`api/tests/stories/test_guard_problems.py::TestGuardProblems`,
`api/tests/stories/test_event_access.py::TestEditorialRunsNoEvent`,
`api/tests/stories/test_regatta_editorial.py::TestEditorialOfOneRegatta`,
`e2e/lifecycle.spec.ts` ("Z-2: access is a relation tuple, written and deleted one at a time")

### A-8 ● Set up club organizer
As **administration** I want to **give a club an organizer**,
so that **the club manages itself from then on**.

A club has two organizer relations (Story Z-2): its **admin** decides who is *in* the
club — members, organizers, crest, the club's tuples — and its **manager** decides who
*sails* for it — squads, lineups, registrations. An admin is a manager too, says the
model. A person can organize several clubs independently, each tuple written and deleted
on its own. The club screen and the Accounts tab go through the same
`app/services/grants.py`, so the last-organizer rule below holds whichever screen is used.
"Organizer" below means either relation; `club_admin` and `team_manager` are the summary
roles.

Acceptance criteria:
- Administration creates the account (name, email) and makes it the club's **admin** —
  the first account of a club can only come from administration: who has no one cannot
  name anyone. **On screen** (2026-12-01): the league office's *Access* section has
  *＋ New account* — first name, last name and email, and in the same dialog the role it
  starts with (for what, as what, which one), written as one tuple like every other.
  Only the site's `admin` (`POST /api/auth/users`); the address counts as verified, and
  the person signs in with a code by mail. Someone who registers themselves needs none of
  this — the role alone is granted to them (*＋ Grant access*).
- **The club's admin names more organizers for their own club.** *＋ Person* in the
  club's *People* section (Story Z-10, #45) writes `admin`, `manager` or `treasurer` on
  this club for any account, by email — an organizer need not be a member, and is listed
  there all the same. The **treasurer** is the exception: only a member of the club
  (`tuple-not-a-member`, review 4.3), because they read every claimant's IBAN. **A person may organize
  multiple clubs** — a second club no longer fails because they already organize a
  different one; it fails only if they already hold *this* relation on *this* one.
- Revoking for one club is allowed too — but **at least one organizer (admin or manager)
  must remain** for that specific club; the last one can't step down until someone else
  has taken over. Revoking one club never touches a person's organizer status at any other
  club, and the account stays either way.
- **And at least one admin must remain** (decided 2026-10-18): the admin is who decides
  who is *in* the club, so a club left with managers only could no longer add a member, a
  treasurer or another organizer — it would have to ask the league office for every
  change. Removing the club's last `admin` is refused with the same `last-organizer`
  code until someone else holds `admin` on it; a manager may still go while an admin
  remains, because the admin is a manager too.
- **The whole account going is no way past it** (2026-10-24): deleting one's own
  account, or the league office deactivating it, is refused with `last-organizer` while
  it holds a club's last `admin` or last organizer relation.
- Every grant and revoke is written to the audit log.

Endpoints: the tuple endpoints of Story Z-2 — `GET /api/auth/tuples?object=club:<id>`,
`POST /api/auth/tuples`, `DELETE /api/auth/tuples/{id}`. `ClubMemberOut.relations` says
what each member is to the club.

Screen: the Members tab on `/me/club/:id` (Stories V-12, S-7), People panel; administration uses the
Accounts tab or the same panel.
Tests: `e2e/access.spec.ts::A-8: the league office makes an account with its role`,
`api/tests/stories/test_login_and_roles.py`, `api/tests/stories/test_club_members.py::TestOrganizers`,
`api/tests/stories/test_login_and_roles.py::TestTuples`

### Z-6 ● Removing an account deactivates it
As **administration** I want **removing an account to leave the row in place**,
so that **audit entries, past decisions, and entered results still resolve by id**.

Acceptance criteria:
- `DELETE /api/auth/users/{id}` sets `is_active = False` — it never deletes the row.
- A deactivated account can't sign in, and a still-valid token stops working immediately
  (`is_active` is re-checked on every request).
- Administration can't remove its own account (self-lockout guard).
- Only administration can remove an account.

Endpoints: `DELETE /api/auth/users/{id}`

Tests: `api/tests/stories/test_login_and_roles.py::TestRemoveAccount`

### A-18 ● The site's admin is bound to confidentiality before the role takes effect
As **the association** I want **everyone who holds the site's `admin` to have accepted a
confidentiality undertaking before that role reaches any club's data**, so that **the
promise of the data processing agreement (Story
[V-17](club.md#v-17--accept-the-data-processing-agreement-first)) — everyone with access is
bound to confidentiality, Art. 28(3)(b) GDPR — is backed by the site itself** (issue #84).

The site's `admin` is admin of every club, series, event and person (`MODEL`): members,
waivers with minors' scans, claims with IBANs, SEPA files, personal documents. A club's own
admins and treasurers are the club's people — the club binds them, not the association.

Acceptance criteria:
- **The undertaking has a version** (`CONFIDENTIALITY_VERSION`, `app/models/auth.py`); its
  text reads in both languages (`legal.json`, `confidentiality.*`), German in force. A new
  version is accepted again.
- **The site's `admin` takes effect only once its holder accepted the version in force.**
  The gate sits where the model resolves a written tuple (`app/authz.py`), so everything
  that comes *from* the site's admin — on a club, a series, an event, a person — follows;
  which site relations are bound is one set (`CONFIDENTIAL`), so a later one joins by one
  line. Until accepted the account is what it would be without the tuple: it signs in, and
  its own data and every other relation it holds work as before.
- **A refusal that only the site's admin would have passed answers
  `confidentiality-required` (403)** wherever the route asks through `authz.ensure`; a route
  that words its own refusal (`dpa-forbidden`, a 404 for what one may not see, …) keeps it.
- **The account sees the to-do `confidentiality_missing`** on *Me*, leading to *Account*,
  where the text reads and is accepted (`POST /api/me/confidentiality` with the version
  read — an older one is `confidentiality-version-outdated`, 409; someone not holding the
  site's `admin` tuple, `confidentiality-forbidden`, 403). Stored: account, version, time —
  once per account and version, and logged. Once accepted, *Account* says which version
  was accepted when, and the text stays readable.
- **The league office is not shown** for the site's `admin` until accepted (`office` in
  `GET /api/me/contexts`, the summary role `admin`) — a screen that would refuse is not
  offered.
- **Bootstrap admins** (`SBL_ADMIN_EMAILS`) get the tuple on sign-in and accept like
  anyone. Seeded and test accounts holding the site's `admin` have accepted (the seed and
  `tests/accounts.py` write the acceptance — nothing in `app/authz.py` lets them pass).

Endpoints: `GET /api/me/confidentiality`, `POST /api/me/confidentiality`

Frontend: `web/src/pages/me/Confidentiality.tsx` (on *Account*)

Tests: `api/tests/stories/test_confidentiality.py`,
`api/tests/architecture/test_authorization.py` (the unbound admin, refused on every route
only the site's admin serves),
`e2e/access.spec.ts::A-18: the site's admin is bound to confidentiality before the role takes effect`

## The admin screens

### A-10 ● The admin screens have to work on a phone
As an **organizer standing on a jetty with a phone**, I want **the admin screens to be
operable at 412 px**, so that I **can fix a date or publish an event without finding a
laptop**.

Found by `e2e/lifecycle.spec.ts` under the `mobile` project (Pixel 7): **every** click on a
control inside an admin row was refused, each test timing out with Playwright's
"…intercepts pointer events" and naming a different interceptor every retry — sometimes the
row's own title block, sometimes an input from the create form far above, sometimes the
header's language switcher. The same controls worked at desktop width.

**The cause was not the rows.** `/admin` overflowed horizontally, and mobile Chromium
answers horizontal overflow by *zooming the whole page out to fit it*: `window.innerWidth`
reported **754 px inside a 412 px viewport**, the page rendered at ~55%, and pointer
coordinates no longer matched what was under them. A shifting cast of interceptors is what
that looks like from the test's side; unreadably small text is what it looks like to a
person.

The overflow itself came from the `grid gap-*` idiom used to stack the admin sections and
their form rows. A grid's `auto` column is sized by its items' **min-content** width, so
one wide box — the boat-setup table in `admin/events/GeneralDataStep.tsx` — widened its column, and because
grid items stretch to the column, *every* sibling section grew with it. The fix is to make
those columns able to be narrower than their content — which is now what `Stack` and
`CardGrid` are for (`components/Layouts.tsx`), so it cannot be forgotten by writing the
class string out again. The wide table then scrolls inside the nearest scroll container
rather than widening the page.

Two related defects were fixed with it, both in `web/src/index.css`: `scroll-padding-top`
so a scroll-into-view does not park its target beneath the `sticky top-0` header, and
`scroll-behavior: smooth` moved behind `prefers-reduced-motion: no-preference`.

Acceptance criteria:
- Every control in an admin row — manage/close, save, draw, publish, start, the crest pen —
  is clickable at 412 px width.
- **The page is never zoomed out**: `window.innerWidth` equals the viewport width, and
  `document.documentElement.scrollWidth` does not exceed it. That is the rule — the
  *document* must not be wider than the viewport. **Which** box scrolls instead is a
  separate choice, and it is now the content panel (`.panel-scroll` on `<main>`) rather
  than a box around each table: a page with two wide tables had two independent
  horizontal scrollbars, each ending in mid-air where its own box did, and neither moving
  the headings that belong with the columns.
- The row header wraps: the title and badges on one line, the actions below, each with its
  own hit area.
- **A matchday's facts are three lines, not one run.** Which competition, where and when,
  and how far along — three kinds of fact, and as a single dot-separated string they were a
  hundred and forty characters that wrapped mid-phrase. The status badge sits on the first
  of them rather than on a row of its own: "which matchday is this, and where does it
  stand" is one question. Within a group the separator is a comma ("Kiel, Kieler Förde"),
  between groups a dot — so the dot always means "a different kind of fact".
- **Tables are dense.** One rule sets cell padding for every data table (`.data-table` in
  `index.css`), because a results screen is read by scanning down it and generous padding
  means fewer rows in view and more scrolling to compare two of them. A cell that needs
  something else still overrides it with a utility. The standings tables are sized by their
  content rather than stretched to the panel: a table stretched to its container hands the
  leftover width to whichever column has no explicit one, which was the club column — and
  it holds an abbreviation.
- `ClubSelector`'s two panes stack on a narrow screen without their scrollable lists
  covering what follows them.
- Verified by **removing** the `testIgnore` from the `mobile` project and having
  `lifecycle.spec.ts` pass there — done; the `mobile` project now runs every spec.
- The zoom-out cannot come back silently: `expectNoSidewaysScroll` in `e2e/layout.ts`
  asserts both numbers on every admin visit, and `e2e/visitor.spec.ts` runs it over every
  public page.

Tests: `e2e/lifecycle.spec.ts` under the `mobile` project (every test in the file)

### A-11 ● The league office: the site's own work, by section
**Rewritten for [Z-10](sailor.md#z-10--the-workspace-where-i-am-what-i-can-do-here-what-waits-for-me)**
(issue #32, 2026-10-25). Until then this story was *the admin screen in tabs* —
`/admin?tab=…`, one page holding every object's administration. An object's
administration now lives in its own context in My space (the event's *Set up* and *Race
day*, the series' *Organize*, the club's *People*), and what is left is the league
office's own work: `/office`, a context of the workspace like a club or an event.

As **the league office** — the site's `admin`, its editorial, its race committee — I want
**the site's own work in one context, a section per area**, so that I **reach the one thing
I came for instead of scrolling past four other areas**, and **nobody else is offered a
screen that is not theirs**.

Acceptance criteria:
- **`/office/<section>`, drawn by the workspace's frame** (`WorkspaceFrame`): the switcher
  names *League office*, the sidebar its sections, the breadcrumb joins them. Its sections,
  in the order the work happens — **Clubs**, **Series**, **Events**, **Sailors**,
  **Accounts**, **News**, **Media** — and the *Overview* with the office's to-dos. The
  order is not alphabetical for a reason: a series needs clubs, an event needs a series.
  *Imports* is declared (`lib/workspace.ts`) and appears once it has a screen — the
  imports run from the command line today (A-14).
- **Only with a site relation** (`office` in `GET /api/me/contexts`, the model's answer —
  never a summary role: `race_officer` as a role means "somewhere", not "the site's").
  The site's `admin` has every section, a site `editor` *News* and *Media* alone — it
  writes, it does not organize (Stories R-1, R-2, decided 2026-10-24) — and the site's
  `race_officer` *Events*, those it runs. A section I do not have does not exist for me;
  its address opens the office's overview. Someone with no site relation who opens
  `/office` reads that it is not found.
- **A series', an event's or a club's organizer has no office.** Until 2026-10-25 they
  had `/admin`'s *Series* or *Events* tab; that work is now in their own context (Z-10).
- **Creating is a page of its own per area**, reached from the "＋" of its section and
  leading back to it: `/office/clubs/new`, `/office/series/new`, `/office/events/new`,
  `/office/people/new`, `/office/news/new` and a post's `/office/news/:id`. Each is the
  office's when its section is mine.
- **Creating an event is also an organizer's** (Stories VA-6, A-6): a series' manager adds
  its acts, a club's organizer a stand-alone event their club hosts. Theirs is
  **`/me/event/new`** — the same three steps, leading back to My space, because they have
  no office to return to. `/office/events/new` sends such an organizer there, so a link
  written for either reaches the page; what may be picked (which series, which host) is
  the server's answer (`GET /api/events/create-options`), as before.
- **Writing a post is also a series' or an event's editor's** (R-1): theirs are
  `/me/news/new` and `/me/news/:id`, the post page leading back to My space, and
  `/office/news/…` passes them on the same way. The list of their posts belongs to the
  *News & pictures* section of their series or event (Z-10).
- **The old addresses redirect**, keeping every other query parameter (`sort`, `q`,
  `page`): `/admin` → `/office`, `/admin?tab=<section>` → `/office/<section>` (an unknown
  tab → `/office`), `/admin/<area>/new` → `/office/<area>/new`, `/admin/news/:id` →
  `/office/news/:id`. They were real addresses — in bookmarks, mails and the handbook.
- **Only the open section is mounted**, as the tabs were: an area nobody opened issues
  none of its queries.
- **The office never widens the page** (A-10): on a phone the sidebar is the bar of two
  buttons, as everywhere in My space.

Tests: `e2e/lifecycle.spec.ts::A-11/Z-10: the league office, a section per area`,
`e2e/editorial.spec.ts`, `web/tests/test_workspace.ts`

### A-13 ● One list mechanism, and every long list is paged

As **someone working through several hundred sailors or accounts**, I want **to page,
sort and search every list the same way**, so that **finding one row does not mean
scrolling past all of them**.

Every list screen had grown its own arrangement: a `<ul>` of rows here, a table there,
a search box on two of them and not the others, and each one fetching the whole table.
`GET /api/people` answered with up to 500 people in one response and the screen showed
all of them; `GET /api/auth/users` had no limit at all. The two habits reinforce each
other — a list with no paging needs no page control, and a screen with no page control
has no reason to ask for less than everything.

**Everything the server can do stays on the server.** Filtering, ordering and counting
are one query against an index; a page that downloads every row in order to sort it in
the browser has not solved the problem it appears to have solved, it has moved it to the
slowest machine involved.

Acceptance criteria:
- **One envelope for every list that can grow**: `Page[T]` — `items`, `total`, `limit`,
  `offset`. Not a bare array with headers: the count belongs to the body, where the
  generated client types it and the screen can say "26–50 of 180" without a second call.
- `limit` defaults to 25 and is capped (100); `offset` starts at 0. An `offset` past the
  end returns an **empty page**, never a 404 — a list that shrank between two clicks is
  not an error.
- `total` counts what the filter matched, not what the page returned. It is the number the
  paging control is built from, so counting the unfiltered table would make every search
  claim more results than it can show.
- **Sorting is a parameter**, one column name with a `-` prefix for descending. An unknown
  column is refused (422) rather than ignored: a sort that silently does nothing looks
  exactly like a sort that did not fire.
- **Lists bounded by their own subject keep a plain array** — an event's participants, its
  boats, the pairing catalog, a club's members. The concept is one mechanism applied where
  a list grows with the database, not one shape imposed on every endpoint; an event with
  18 participants has no page two, and inventing one would only cost every caller an
  `.items`.
- **The frontend has exactly one table component**, built on TanStack Table (headless — it
  owns sorting and the row model, we own every element and class, so the `.data-table`
  surface, the density and Story A-10's width rules all still apply).
- **Page, sort and search live in the URL** (`?page=3&sort=-last_name&q=mann`). A row
  someone found is then a link they can send, and a reload does not throw the work away.
- **The table is the same on a phone.** It scrolls inside the panel rather than widening
  the page (Story A-10), and the paging control stays reachable without horizontal
  scrolling.
- A column that is sorted says so to a screen reader (`aria-sort`), and the header is a
  real button, so sorting is reachable without a mouse.

**Where this stands.** The backend is done: `app/pagination.py` and every list that grows
with the database — and since every one of them is also **searchable**, a screen no longer
has to filter what it downloaded. `q` narrows the *statement* before `paginate` counts it
(`pagination.apply_search`, one function rather than the same eight lines per router), so
`total` is the number of matches and page two of a search is a search. What each list
searches: the public club list and the admin one by name, abbreviation and city; the
public calendar and the admin event list by title, venue and host club — one query, two
outer joins, no lookup per row; the series list by name and short name; sailors by first
name, last name and email; accounts by display name and email. Searching is
case-insensitive and matches anywhere in the field, a blank or whitespace-only term is
**no** search rather than a search for nothing, and on the public lists `q` only ever
narrows: an unregistered club and a draft event stay unfindable however exactly they are
named.

The frontend spends it the same way everywhere. **Page, sort and search live in the URL**
(`?page=3&sort=-last_name&q=mann`, `lib/listParams.ts`): the three belong together because
they interact — a new term invalidates the page someone was on — and in the query string a
found row is a link that can be sent and a reload does not throw the work away. The hook
writes only its own keys, so `?tab=` and `?view=` survive, and it replaces rather than
pushes: paging should not fill the Back button with every step on the way.

Two shapes, and the difference is the part worth remembering:

- **A table of values** uses `components/DataTable` — the one table, on TanStack Table v9,
  headless: the library owns the sorting state model and the row model, every element and
  class is ours, so Story A-10's width rules and the `.data-table` surface still apply. The
  server sorts (`manualSorting`), a column is sortable exactly where its endpoint can sort
  it, each such header is a real button, and the sorted one carries `aria-sort`. Accounts
  and sailors are tables now; both were `<ul>`s with their own arrangement.
- **A list whose rows are editors** keeps being a list and takes only `useListParams` and
  `Pager`: the admin event list, where a row opens readiness, clubs, the draw, publication
  and closing, and the club list, where a row *is* the crest editor. Forcing those into a
  table of values would be the shape imposed where it does not fit — the mistake this story
  warns about for endpoints.

The club and event lists now search on the **server**, so a search finds what it should
rather than what happened to be downloaded. So does the **club picker** of the league
office's series (`SiteClubSelector`, #87): it asks
`GET /api/admin/clubs?q=` as one types, and a club past the hundredth is found like the
first. Since PR #95 (2026-12-23) **nothing that grows asks for the whole list**: the office's
clubs and series are paged and searched (their counts — every club, those visible this
year — are the server's `total`s, `visible` a filter), the other selectors are
`SearchSelect`s asking the server as one types (the account form's club, series or event,
the picture library's regatta, the squad's series), a series' and a club's events are
paged in the server's order, and one series is read by its `id` filter. `WHOLE_LIST`
remains only for lists bounded by their subject, each named in
`web/scripts/check-lists.mjs`, which refuses any other use and any `limit` above a page.

**Text sorts as a reader reads it** (#47): every text column a list sorts by carries the ICU
root collation (`reading(n)`, migration `0010_reading_collation`), so a plain `ORDER BY` —
this list's and every other query's — reads `anders`, `Bauer`, `Über`, `Ulm`, `Van Dyk`,
`Vanderbilt`. Left to the server's own collation, the order differed by machine: glibc's
ignores spaces, musl's (the Alpine image the site runs on) is byte order and put `Über`
after `zander`. Nothing is sorted by name in Python (`test_rules.py`).

**Paging is `fastapi-pagination`'s** (decided 2026-12-23): its limit-offset page is the
envelope above, subclassed as `Page` with our numbers, and `paginate` is its `apaginate`
over the `AsyncSession` — counted and cut in the database (`docs/decisions.md` § Lists).

**Filtering and sorting are one declaration per list** (decided 2026-10-25, on
[`fastapi-filter`](https://github.com/arthurio/fastapi-filter), MIT). Each paged list has
a `ListFilter` subclass in `api/app/filters.py`: its search (`q`), its sortable columns and
default order (`sort`), and its filters as typed fields named for what they narrow to
(`series_id`, `host_club_id`, `league_id`, `club_id`, `status`, `published`, `year`; the
library's operators such as `starts_on__gte` where a list needs them). FastAPI lists each
as a query parameter, so the generated client knows them by name and type and a wrong one
is a 422. The base class (`api/app/listing.py`) keeps the rules the library alone would
loosen: only a declared column sorts (`unknown-sort-column`, naming the sortable ones), a
blank search is no search, a filter with a meaning of its own is a `where_<field>` method
(a series' posts and pictures include its events'), and the default order is the
tie-break. `paginate` only counts and cuts. The frontend keeps a list's filters in the
address next to its search and page (`useListParams`'s `filter` / `setFilter`). A screen
never fetches a page of everything to filter it in the browser: past the page's end it
shows a wrong answer without a word.

Tests: `api/tests/stories/test_pagination.py::TestEveryFilterableListFiltersTheSameWay`,
`api/tests/stories/test_pagination.py` — the envelope in
`api/tests/stories/test_pagination.py::TestEveryPagedListSpeaksTheSameShape`, and the
search in `api/tests/stories/test_pagination.py::TestEverySearchableListSearchesTheSameWay`
(one parametrized case per searchable list: nothing matched is an empty page, `total`
counts the matches and not the page, case is ignored, whitespace is not a search) plus
`api/tests/stories/test_pagination.py::TestSearchingTheClubList` (a club past the
hundredth found by `q`, #87),
`api/tests/stories/test_pagination.py::TestSearchingAndSorting` (names in a reader's order
on any database server, #47),
`api/tests/stories/test_pagination.py::TestSearchingTheEventCalendar` and
`api/tests/stories/test_pagination.py::TestSearchingTheSeriesList` for the fields each one
reaches and for what a visitor must **not** find. The frontend is covered by
`e2e/lifecycle.spec.ts::A-13: every long list pages, sorts and searches — in the URL`,
which pages the sailor table, reloads on page two, sorts a column both ways, searches for
one person out of a couple of hundred and opens the whole state as a deep link. What is
still untested: the `Pager` arithmetic at its edges ("26–50 of 180", the disabled buttons)
has no test of its own.

### A-12 ● The account menu, and the page's name
As **someone who uses this site on a laptop and on a phone**, I want **the navigation where
I expect it**, so that **the screen is spent on what I came to read**.

**Superseded in part by Story B-13 (2026-10-11).** This story first put the navigation in a
column on the left on a wide screen, and behind a burger on a phone. The site structure of
issue #14 replaced both with **one row on top** — logo, the leagues, the account button —
on every device, because the leagues *are* the navigation now and three names fit a phone's
row. What is left of this story is the account menu and the page's name.

Acceptance criteria:
- **Neither the row nor the menu may widen the page** (Story A-10).
- **A guest gets no menu** (2026-10-18): top right sits the **language** — a dropdown
  (`Select`) drawn as an entry of the row, like the leagues beside it, not as a form
  field; each language named **in itself**, "English", "Deutsch", never translated:
  someone looking for their own language is looking for the word they would recognise —
  and **Sign in**. Those are the only two things about the reader a guest has, and a
  menu that opened to show two entries was a tap more than either needed. A dropdown, not
  an EN|DE pair, because a third language fits a dropdown and would not fit the pair.
- **Signed in, the account button opens a menu**, on every device, holding everything
  that is about the *reader* rather than the page: my space (with its badge), Profile,
  *League office* for those with a site relation (Z-10, A-11 — until 2026-10-25
  *Administration*, offered to every organizer), Help, the language and, last, **Sign out**
  (2026-12-01: the owner looked for it here — it was only on the profile page). Each of those is
  used rarely, and as separate items in the frame they competed with the navigation for
  room — Help was a main nav entry beside Series and Clubs, which is not what someone
  comes to the site for.
  - **The language is a flyout submenu** there. It opens beside the row — to the right,
    or to the left when there is no room there, decided from the row's own rectangle when
    it opens: the account menu is anchored to the top right of the window, so "to the
    right" is off-screen as often as not. The chosen language stays on the row itself, so
    the menu says what it is without being opened.
  - On a phone it sits **top right**, where a phone's account button belongs, and opens
    downward pinned to that edge.
  - Escape closes it, a click outside closes it, following a link in it closes it —
    the three rules `useDisclosure` gives every panel on this site.
- **The legal pages are in the footer, not in the menu** (2026-10-18). Both footers — the
  official pages' and the internal screens' — carry the legal notice and privacy on every
  page, which is what § 5 DDG asks; a second copy in the menu only repeated them.
- **The page states its name once, and that place is its `<h1>`.** On the pages outside
  the leagues (my space, administration, a club, a sailor) a breadcrumb under the row
  names the page. The breadcrumb's last
  crumb — where you are — is the heading element, small type and all. A page with no `h1`
  has no outline for anyone reading it with a screen reader, and moving the name into the
  breadcrumb must not cost that. `PageHeader` no longer
  renders an `<h1>` — it was the same words the breadcrumb above it had just said — nor a
  subtitle, most of which restated what the page then showed ("18 clubs" above a list of
  eighteen clubs). It keeps `title`, because that is what the breadcrumb reads, and a
  `right` slot for the one control that belongs to the page as a whole. Facts that live
  nowhere else — a matchday's venue and dates — stay on the page as their own line, which
  is what they always were.
- **Sections do not explain themselves.** `Section`'s `hint` is gone with them: a
  paragraph above every admin form describing what the form obviously does is read once
  and skipped forever after.
- *League office* appears only with a site relation — the `office` of
  `GET /api/me/contexts`, the same answer the office's own guard reads — because a link
  that ends in "not found" is worse than no link, and *My space* for anyone signed in
  (Story Z-8 — it replaced "My club" and "Reimbursements").

Tests: `e2e/visitor.spec.ts::A-12: the account menu and the page's name`

### A-15 ● Read the feedback, and receive it by mail
As **the league office** — whoever the site's admin has named to receive the feedback —
I want to **be mailed each message people send with *Feedback*** (Story
[S-9](sailor.md#s-9--send-feedback-from-any-page)) **and read them all, newest first, with
where they were**, so that **I can reproduce a defect and answer a question without asking
back**.

Acceptance criteria:
- **Receiving the feedback is a site relation, `feedback_receiver`** (decided 2026-11-24,
  *Feedback-Empfang*), a tuple in the model like every other (`feedback_receiver: [user]
  or admin` on the site), granted and revoked by the site's admin in the league office's
  *Access* section (Story Z-2).
- **Each new message is mailed to every holder of the tuple** — the mail mechanism's
  template `feedback` per language, German unless the reader's language is known: kind,
  message, the page as a link, who sent it (name and address), when, and the context
  taken along. **Only written tuples are mailed**: the site's admin reads the list through
  the model's rewrite, but is mailed only when holding the tuple itself. **No holder, no
  mail** — the message is stored all the same; a mail server that refuses is logged,
  never answered to the sender.
- **The league office has a *Feedback* section** (`/office/feedback`) for the receivers
  and the site's admin; anyone else is refused (`GET /api/admin/feedback` answers 403)
  and is not offered the section. A receiver holding nothing else sees the office with
  *Feedback* alone.
- One row per message, **newest first**, paged (Story A-13): kind, message, the page it
  was sent from **as a link** to that page, who sent it (name and address, from the
  account), when, and the context taken along — language, release, window size, browser.
- **Searched in the message, filtered by kind and by handled / open, on the server**
  (`FeedbackFilter` in `app/filters.py`), never in the browser.
- **A message can be marked handled, and open again** (`PATCH /api/admin/feedback/{id}`,
  receivers and admin) — a flag, not a workflow: the answer itself goes by mail, outside
  the site.

Frontend: `web/src/pages/office/Feedback.tsx`, `web/src/lib/workspace.ts`

Tests: `api/tests/stories/test_feedback.py::TestReadFeedback`,
`api/tests/stories/test_feedback.py::TestFeedbackReceivers`,
`web/tests/test_workspace.ts`,
`e2e/feedback.spec.ts::S-9/A-15: feedback from any page, read in the league office`

### A-16 ● What a site is: one code, its settings row
As **the site's admin** I want **the site's name, logo, contact, legal pages and the club
it belongs to kept in the site's settings and pages, not in the code**, so that **the
association's site, the ASVW's and the RRV's run the same code and differ only in their
settings and their data** (decided 2026-12-13 by the owner, `docs/club-site-architecture.md`).

Acceptance criteria:
- **One code, three sites.** No file of the application names the association, a club
  whose site this is, their towns or the association's address
  (`api/tests/architecture/test_rules.py::test_the_code_names_no_site`, a ratchet: the
  occurrences not yet moved are listed with their count, tied to the plan's C-1; a new one
  fails, and so does a count that went down and was not lowered).
- **The site's settings are one row** (`site_settings`): its name and short name, its
  logo (an address — a file the installation ships or a library picture), an accent
  colour (empty: the stylesheet's), its contact and press addresses, its postal address,
  **which of its pages is the legal notice and which the privacy policy**, and the club
  whose site it is, if it is one.
- **The legal notice and the privacy policy are pages of the site's** (Story
  [R-4](editorial.md#r-4--write-the-sites-own-pages)) at their own paths — `/impressum`,
  `/datenschutz` on the association's — never fields or code (the owner, 2026-12-13). The
  footer links to them; the old addresses `/legal-notice` and `/privacy` lead there. **A
  site is never without them**: the page the settings name cannot be unpublished or
  deleted, and a draft cannot be named.
- **`GET /api/site` answers it to everyone** — the first request of every visitor — with
  the top row's pages. The frame (logo, its name, the crumb), the footer, the home page's
  heading and the browser tab's title read it; `index.html` names no site.
- **What a site shows is derived from its data, not switched**: leagues in the top row
  while there are leagues; the club's home page (Story
  [B-24](visitor.md#b-24--a-clubs-site-its-pages-as-chapters-and-its-news)) when the
  settings name a club, else the association's.
- **The site's admin changes the settings** (`PUT /api/admin/site`); anyone else is
  refused. **Their screen is the league office's *Site* section** (`/office/site`): name,
  short name, logo (an address, or a picture from the library), accent, contact and press
  addresses, postal address, which published page is the legal notice and which the
  privacy policy, and the club whose site it is (none: the association's home). A
  refusal is worded (`site-legal-page-draft`); an editor has the *Pages* but not this.
- **The association's installation keeps today's look**: the migration that brings the
  row writes the association's values and its two legal pages, word for word, where the
  database already has leagues — touching nothing else; a fresh installation starts with no
  row until its admin, its seed or its import writes one.
- **Every mail names the site it comes from, from its row**: the footer's sender is the
  row's full name and its postal address, the contact the row's contact address, and the
  sentences that name the site (*Ihr Anmeldecode für …*, the invitation, the jury's and the
  feedback's reasons) its short name — in a German sentence as a name in quotes or after a
  noun, so no declension of a club's name is needed. The sender's display name is
  `SBL_MAIL_FROM_NAME`, else the row's short name; the sending address `SBL_MAIL_FROM`,
  else `website@` the host of `SBL_SITE_URL` — `config.py` names no site.
- **The association's home texts are its data**: the association's founding, history,
  record, its service for clubs and its board (names, roles, portraits) are the settings
  row's `about`; what a league is and what is at stake is the league's `about` — both in
  the site's two languages, as they were in the code. A migration writes today's texts
  word for word where they ran (the row exists, the leagues by their slugs) and rewrites
  nothing. The press centre's contact is the row's press address.
- **The data processing agreement names the processor from the row**: the party sentence
  names the site's operator by the row's name, the rest of the contract says *the
  processor* — the same contract for every installation, no catalog naming one.
- **A club's installation names itself**: its mails, footer, home page and DPA say its
  name, never the association's.

Frontend: `web/src/lib/useSite.ts`, `web/src/components/site/Frame.tsx`,
`web/src/components/site/Footer.tsx`, `web/src/pages/LegalNotice.tsx`,
`web/src/pages/office/SiteSettings.tsx`

Tests: `api/tests/stories/test_site.py::TestWhatTheSiteIs`,
`api/tests/stories/test_site.py::test_the_migration_writes_the_association_s_row_only_where_it_runs`,
`api/tests/architecture/test_rules.py::test_the_code_names_no_site`,
`e2e/site-profile.spec.ts::A-16/R-4: the association's site is its settings row and its pages`,
`e2e/site-profile.spec.ts::A-16/R-4: a club's site is its settings row and its pages — the same code`,
`e2e/club-site.spec.ts::A-16: the site's admin keeps what the site is`,
`e2e/club-site.spec.ts::A-16/R-4: the association's settings and pages in its office`,
`api/tests/stories/test_site_names.py::TestMailsNameTheSite`,
`api/tests/stories/test_site_names.py::TestTheHomeTextsAreData`,
`api/tests/stories/test_site_names.py::test_the_migration_adds_the_texts_where_they_ran`,
`api/tests/unit/test_mail.py::test_the_sender_is_the_site_s_row_unless_configured`,
`api/tests/unit/test_mail.py::test_the_sending_address_is_the_site_s_host_unless_configured`,
`e2e/site-names.spec.ts::A-16: the association's site names itself from its row, as the code did`,
`e2e/site-names.spec.ts::A-16: a club's site names itself, never the association`

Open: a screen for the `about` texts (written by the migration and the seed only, so far).

### A-17 ● Bring a club's WordPress site over
As **the site's admin** of a club's installation I want **its WordPress site's posts and
pages imported, pictures included**, so that **the club's history moves with it and its
old links keep working**.

Acceptance criteria:
- `uv run python -m app.imports wordpress <base-url>` reads the site's REST API
  (`/wp-json/wp/v2/` — posts, pages, media), every page of each (`X-WP-TotalPages`).
  **`--dry-run` writes nothing and fetches no picture**: it reports what a run would do —
  posts, pages and pictures new and known, what it skips, the paths it had to change.
- **Every post becomes a news post** (published, with its date — the site's own local date,
  not UTC's —, its title with WordPress's entities read, its excerpt as the lead, its
  author's name, its text cleaned like every text — `rich_text.clean_html`); its featured
  picture and every picture in its text are copied **into the library**
  (`media.fetch`/`media.store`), the text pointing at the library's copy and never at the
  old site.
- **The text is made the site's**: shortcodes are taken out (`[youtube …]` and `[embed]`
  become a link, `[caption]…[/caption]` keeps its words; a bracket in prose is prose),
  Gutenberg's comments, styles, scripts and forms go, an embedded video becomes a link; a
  gallery — FooGallery, the block gallery, Jetpack's tiled gallery — becomes its pictures,
  in order, each the **original**, never a `-300x200` thumbnail; relative and
  protocol-relative addresses are read against the page, Jetpack's `i0.wp.com` copies as
  the site's own file. A link to another page of the old site becomes a path, so the old
  addresses below lead it on; a link to a file on the old site that is no picture (a PDF)
  is kept and **reported**.
- **Every page becomes a page of the site** (Story [R-4](editorial.md#r-4--write-the-sites-own-pages)),
  with its parent, its order, its excerpt as its preview and its picture; its slug is its
  path. **A path the site uses itself, a league's or another page's is never a reason to
  stop**: the page takes the first free of `<slug>`, `<parent's slug>-<slug>`,
  `<slug>-<WordPress id>`, and the run reports it. The old site's front page comes over as
  a **draft** — the club's home takes its place.
- **A member list is never imported** — a page or post whose title or address says
  *Mitgliederliste*, one named with `--skip <slug>`, one protected by a password, and
  every page below one of them: membership is not public here. Each is reported.
- **Each keeps its WordPress id as an `ExternalId`** (`wordpress`,
  `site.wordpress_key(host, kind, id)`; a picture as `media`, one known only by its address
  as `file`), so a second run creates nothing twice and fetches no picture again — it
  updates what changed (a post's or page's title, text, date, lead, picture; a post's slug
  is kept as made, a page that was published or withdrawn here stays so).
- **Old addresses lead to the new ones**: each post's and page's WordPress path is kept as
  an old address (`ExternalId` `old-path`, `site.keep_old_address`), which the site follows
  on an address it does not know (`GET /api/site/old-address`:
  `/2026/06/01/midsummer-cup-2026/` → `/news/midsummer-cup-2026`); a percent-encoded path
  is the same address as its decoded one. Two posts of the old site with one permalink:
  the first (by WordPress id) keeps it, the run reports the other.
- `--profile CODE` also fills the site's settings from the WordPress site — its name from
  the API's root (never its tagline), its logo, or else its icon, into the library, the
  contact and postal address read from its Impressum, its `impressum` and `datenschutz`
  pages as the legal notice and privacy policy — and names the club with this code as the
  site's club (made if there is none). **Only settings still empty are written**, so a
  re-run never overwrites what the admin changed; a value the site does not state is left
  empty and reported.
- Every outside request goes through the guard of `media.fetch`: a public host only,
  checked on every redirect, with a time and size limit.
- Tested only against recordings of the RRV's and the ASVW's sites
  (`api/tests/fixtures/wordpress/`, `scripts/record-wordpress.py`).

Tests: `api/tests/stories/test_wordpress_import.py::TestImportAClubSite`,
`api/tests/stories/test_wordpress_import.py::TestImportAgain`,
`api/tests/stories/test_wordpress_import.py::TestProfile`,
`api/tests/unit/test_wordpress_mapping.py`,
`api/tests/stories/test_site.py::TestOldAddresses`
