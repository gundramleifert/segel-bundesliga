# Domain decisions — the full text

Moved out of `CLAUDE.md` on 2026-11-12 (review 8.1), word for word: `CLAUDE.md` keeps one line per decision and points here for the reasons. Where a decision has a check, the check is the rule; this is why it is so.

### Domain decisions

These points were deliberately decided this way; bypassing them costs a lot later:

- **Points are computed, never stored** (decided 2026-11-12, review 2.1). The raw data in
  `RaceEntry` (`code`, `finish_position`, `redress_points`) is all there is;
  `app/services/standings.py::compute_event`/`compute_series` score it on every read. A
  protest decision changes one row, and the next read says so — no recompute to forget.
  `tests/architecture/test_rules.py` refuses a stored copy. A tie nothing breaks is shared
  (1, 1, 3); the series breaks ties as RRS A8 does: the better places first (A8.1), then the acts from the latest back (A8.2) — the latest act alone, before 2026-12-22, put the 2. Liga 2026's foot in the wrong order (feedback of the league office).
- **Series instead of League + Season.** A `Series` is a set of events scored together —
  "1st Segel-Bundesliga 2026". `Series.year` is what finds the current year and a
  league's years; the name carries the year only for display.
  Terms: see `docs/concepts.md`.
- **`Team` is the enrollment** — to a Series, to an Event, or to both.
  `event_id` empty means **registration for the Series** (Squad and public visibility depend on
  this), `event_id` set means **participation in an Event** (Pairing list, results and lineup
  depend on this). Who participates in an Event must also be registered for that Series; the
  row carries both IDs then. Both cannot be null. This also means: a club can participate in
  multiple Series, and enrollment in "DSBL 2026" does not apply in 2027.
- **A club enters one team per event — or as many as the event's `teams_per_club`
  allows** (Story VA-13, decided 2026-10-23; the Junioren-Liga has `KiYC 1` and `KiYC 2`).
  `Team.number` tells a club's teams in one event apart and names them (`KYC (SH) 2`); the
  club stays registered **once** for the series, and every team it enters is lined up
  from that one squad — a sailor may sail for team 1 at one act and team 2 at the next,
  never for two teams in one act. In the series table each team is its own row.
- **The pairing list belongs to the Event, as do the teams in it.** Draw and scoring work on
  this Event's participants, not all Series registrations. When creating an Event, Series
  registrations are pre-selected by default.
- **A club appears publicly only when enrolled.** `GET /api/clubs` filters by year;
  a newly created club is visible only in `/api/admin/clubs`.
- **Participation is public, affiliation is not.** Whoever is registered for a Series or
  entered into an Event is named publicly — the pairing list, the results and the standings
  carry that name anyway, so hiding it on the club page would be theatre. Plain club
  **membership** (an active `ClubMembership`) is different: it is shown only to that club's own
  members and organizers and to the site's `admin` (`GET /api/clubs/{id}/members`, Story
  V-10). Never widen
  the roster to guests, and never gate a squad or a lineup behind a login.
  A person may additionally switch off their own **profile page** (`Person.profile_public`, `Person` after #40,
  Story S-4) — that hides the collection (photo, club and matchday history, the page
  itself), while the **name** stays on every competition record, as plain text instead of a
  link. So: a name in a result is never hidden, and a profile page is never forced.
- **A tie is broken by places sailed: more firsts, then more seconds, …, finally the last
  race** (decided 2026-10-27, `app/scoring/low_point.py::_tiebreak_key`). Only a finish
  is a place — a redress, a penalty or a did-not-finish counts towards the points, never
  as a place. That is how the league's scoring (TracTrac) ranks; comparing scores (RRS
  A8.1 read literally) would count a redress 3.0 as a third place and ranked one tie of
  2026 the other way.
- **Who misses an Event gets that Event's participant count + 1 points.** Not showing up must
  never be better than showing up and finishing last
  (`app/services/standings.py::compute_series`).
- **The current year is the newest one not in the future** — not simply the highest ID. Otherwise
  creating "DSBL 2027" would immediately switch the public page to a year where no one is registered
  yet (`app/services/series.py`).
- **A League is what links the years: `/1-liga` is the league, its series are its years**
  (issue #14, Story B-14, `docs/site-structure.md`). The 1. and 2. Liga are **two
  leagues** (decided 2026-10-16 — each is a top-level entry of the site, like
  deutsche-segelbundesliga.de's), though they sail the same weekends; `Series.level` still
  says which division a series is. An **act** is the events of a league's year sharing a
  matchday number — one page, `/:league/:year/act-:n`. `Series.league_id` is optional:
  a series or event in no league keeps its own page at `/series/:id` / `/events/:id`.
  The current year is asked **per league**. News, press, pictures and documents come from
  the API; only the videos and the association's own texts are static content behind
  hooks (`web/src/content/`). **Nothing invented is static content**: an example belongs
  to a test's practice season (`app/practice.py`), and a notice board shows what Manage2Sail published
  (Story A-14).
- **An Event can belong to a Series, but need not.** `series_id` and `matchday`
  are optional. The normal case is an Event within a Series; a cup or training weekend stands
  alone, appears in the calendar, and scores in no Series ranking. The **Event number belongs to
  the Event**, not the Series.
- **Host club and Venue are different.** `Event.host_club_id` is the club running the Event,
  `Event.venue_id` the sailing area — and the latter is **optional** because it is often not
  set when the Event is created. `Event.logo_url` defaults to the host's emblem.
- **The Event defines the configuration.** `Event.team_count`, `boat_count` and `flight_count`
  determine everything else: `races_per_flight = ceil(team_count / boat_count)`. No magic constants
  in code.
- **Scoring rules belong to the Series** (`Series.scoring` as JSON), not in code.
  Women's and youth leagues score differently, and rules change between years.
- **External systems are matched via `ExternalId`, never by name comparison.** Club
  and team names are spelled differently in SAP Sailing, manage2sail, and here
  (`BYC (BA)`, `BYCÜ`, `KYC (SH)`). The one bridge on a first import is the club
  **code** (`app/imports/`, Story A-14) — and at Manage2Sail a code is *not* unique
  (`KYC` is Kiel and Konstanz), so there a club's key is code plus M2S's club name, and a
  shared code is never matched.
- **Boats have colors** (BLACK, GREEN, DARKBLUE, RED, GRAY, ORANGE) **and belong to the Event**,
  not the draw: the organizer assigns color and name when creating the Event; a new pairing list
  only swaps the assignment.
- **One Flight = 3 races**, each with all 18 teams, each on a different one of 6 boats.
  16 flights = 48 races per matchday.
- **Pairing lists are generated by the Java tool — in its own repository, never here**
  (decided 2026-11-11: this project runs no Java). Its `pairing_list.yml` goes into the
  catalog with `app.pairing.catalog` (below). A generator written here would have to beat
  its boat changes between flights — 0 where a simple one makes ~27 (`docs/findings.md` § 2).
- **The site never computes a pairing list; it takes the catalog's** (decided 2026-11-07,
  Story VA-3 dropped with its compute job): an optimization run takes minutes and is done
  once, offline, per configuration.
- **The catalog** (`api/app/pairing/schedules/`): per configuration
  (teams/boats/flights) **one** stored `out.yml`, computed once. A seed value shuffles starting
  positions in milliseconds and leaves every quality metric unchanged — they depend on structure,
  not names. Extend with a list the Java tool computed:
  `uv run python -m app.pairing.catalog pairing_list.yml --teams 18 --boats 6 --flights 16`.
- **Four states of an event, deliberately not one state machine** (Story VA-8,
  `app/services/event_readiness.py`): **Saving never requires validity** — title alone is
  enough, and an event with no date, no boats and the wrong number of clubs is the normal
  early state. **Publication is orthogonal to status**: `published` on `Event` and `Series`
  decides who can see it, `status` where it stands sportingly, and publishing **locks
  nothing** — a published event stays fully editable and need not be complete; public
  endpoints show published data only and answer 404 for a draft. **Validity is computed,
  never stored**, and returns a list of machine-readable reasons (the UI must say *what* is
  missing); it gates the **draw** and the **start** (`POST …/start`, which also needs a
  pairing list). **The first race freezes the configuration** — dimensions, series/matchday,
  clubs, boats, pairing list — the trigger being any race no longer `scheduled` or any
  result recorded. It **never** freezes results: correcting a result, including a protest
  decision months later, is the point of the race-committee screens.
- **Closing an event is a declaration, never a consequence** (Story VA-10). `finish`
  (`live` → `final`) is the race committee saying racing is over; it deliberately does
  **not** require a complete race list, because a day that loses its last flights to dying
  wind is still over. `cancel` works from `planned` and `live` — never on a `final` event (decided 2026-11-13,
  review 3.3: reopen it first) — deletes nothing, and
  takes the event out of `SCORED_STATES` — so a called-off day costs nobody the
  "participants + 1" that missing an event would. Both undo via `reopen` (`final` → `live`,
  `cancelled` → `planned`, or `live` once racing had started). **"Has racing started?"
  has one answer, `event_readiness.racing_started`**, and any change to who sails before
  it clears the draw (`registrations.field_changing`) — `tests/stories/test_the_field.py`.
  Closing freezes nothing: a protest heard weeks later still has
  to land on a `final` event. The status changes **only** through these transitions
  (`app/services/event_state.py`) — `PATCH` does not carry it.
- **An event's tools are gated on what the model answers for that event**
  (`GET /api/events/{id}/access`, Story WL-3), never on `hasRole`: a summary role says
  someone is a race officer *somewhere*, not here.
- **The printed pairing list is drawn in Python, and its settings belong to the Event**
  (decided 2026-11-11, Story B-3): `api/app/pairing/pdf.py` (reportlab) keeps the layout the
  Java tool printed for years, so nothing outside the API process is needed and every
  installation can print. What varies per event is stored in `Event.print_settings`
  (JSON, like `Series.scoring`): the **organizer** sets font size, landscape and whether
  the per-team pages are included, because they know the venue and the printer. Empty is
  the normal case — the size then follows the number of rows. A boat's colour is printed
  as stored: a name the Java tool knew or the `#rrggbb` a picker produced. `?team=`
  renders one crew's own page.
- **In conflicts, the race committee wins over imports.** Otherwise polling overwrites a
  protest decision just entered. For an event **scored on SAP Sailing** (VA-14) there is
  no conflict to win: SAP is that event's one source of results, the race committee
  enters everything there, and the site refuses result entry (`event-scored-on-sap`,
  WL-5) — two places to type a result would be two results.
- **Permissions are relation tuples, `user:relation:object`, and the model is OpenFGA's
  DSL without the server** (Story Z-2, `MODEL` in `app/models/auth.py`, the facade
  `app/authz.py`, the writes `app/services/grants.py`). Object types `site`, `club`, `series`, `event`, `person`; **`MODEL` is the
  source of truth — where this paragraph or the table below disagrees, `MODEL` wins**; relations
  `admin` (site), `editor` (site, series, event — news, press and pictures, nothing
  else), `manager` (the organizer — club, series, event),
  `race_officer` (site, series, event), `jury` (series, event; the site's `jury_organizer`
  appoints `judge`s, Stories JU-*), `helper` (event — works
  the day, holds no power on it, Story VA-12), `treasurer` (club,
  event — the host club pays its events' costs, so its treasurer is every hosted event's,
  Story F-1), `guardian` (sailor — a parent the child's club linked, who accepts a
  minor's waiver online, Stories V-13, S-8), and `admin` on every object — everything
  within it, people included (a sailor's is only derived: the site's); on a club the `admin` decides who is *in* it
  and the `manager` who *sails*. `or … from …` lines say what implies what: an object's
  admin is each of its relations, a series' people are its events', the host club's
  treasurer is its events' and its admin that of its events **outside a series** (`own_club`), the site's race committee are managers of every event, and
  an editor of the site or a series is one of each event below it. A host club's
  `manager` (its team manager) is **not** its events' manager (review 4.1). **A series'
  event is organized by the series, whoever hosts it** (decided 2026-12-16, asked for by the
  league office): until then the host club's admin was admin of the matchday too and could
  change its setup, draw its pairing list and post on its notice board. Hosting makes the
  club pay, so its treasurer still decides the matchday's claims; someone of the host
  club who should help organize is named `manager` on the event. **Every permission question goes through `app/authz.py`**, named after
  OpenFGA's API so the interpreter behind it could become an OpenFGA server: `check`
  (`User.can` is its one-line sugar), `read` for the rare place where the tuple itself is
  the fact, `list_objects`, `ensure`, objects as `ObjectRef` (`club:3`). Nothing outside
  it and `grants.py` touches the `Grant` table or walks `user.grants`, and never ask a
  summary role (`User.roles`, navigation only) or a "holds directly" shortcut what the
  model answers. `require_site` guards the league office's screens, `require_on_event` a
  route about one event. An object's admin sees and writes its tuples
  (a club's admin names its treasurer among its members — `grants.grant`). Write and delete one tuple at a time — never
  rebuild a person's rows from a list of names, that is how every per-club grant was once
  silently dropped. A club's `member` is a written tuple like the others (#52, decided
  2026-10-28), but **only the membership writes it**: `participation.activate` writes
  it when a `ClubMembership` row turns active, `participation.end` deletes it with the
  row — never the tuple API (`MEMBERSHIP` in `app/models/auth.py`). Whether someone is
  invited or asked stays on the row, outside the model. Membership implies no role,
  but **a club's `admin` and `manager` are always its active members** (decided
  2026-12-31, "Weg 1"): named by the league office, `grants.grant` makes them one through
  `participation.activate`; named by the club's admin, the role goes to an active member
  only, and for anyone else it is an invitation (`ClubMembership.invited_role`) granted
  when they accept (decided 2027-01-01, REVIEW_2027-01 B.1 — until then "the role is the
  consent", which was the granter's consent, not the person's). `participation.end` takes
  both roles with the membership, refused for the club's last admin. Until then an organizer need not be a
  member, and an admin or team manager who sails was missing from the club's squad
  picker until searched for by name. Kept in the data, not the model: the model would
  have to make `admin` imply `member`, and every "member" question (squads, waivers,
  documents) would have changed with it. A person may be an active member of several
  clubs (V-15), so naming them in a second club loses nothing; a squad still takes them
  for one club per series. Migration `0014_organizers_are_members` brought the existing
  organizers in, each with an audit row by `system`.
  A club always keeps one `admin` (Story A-8): removing the last one is refused even
  while managers remain, or nobody could add a member any more.
  Four foreign keys and one small interpreter are the whole model: no authorization
  service.
- **A member and a sailor are one `Person`, and the model knows their clubs** (decided
  2026-10-25, #40, `docs/PLAN_PEOPLE.md`; Stories V-4, Z-5, V-15). A person exists once
  and **has an account, always, with an address of its own** (#52, decided 2026-10-28,
  confirmed 2026-11-12; children included: `Person.user_id` is required,
  `people.new_person` makes both). **The address is one column, the account's**
  (`Person.email` reads `User.email`, `tests/stories/test_one_address.py`), and
  an **active** `ClubMembership` is both "member" and "sails for";
  a person's `manager` is `manager from club` over those. That one answer decides who
  puts them in a squad, changes them, signs their waiver forms and links their parents.
  **Who is in a club is its `admin`'s, who sails its `manager`'s** (decided 2026-10-28):
  only the club's admin creates people for it (a new person is a member at once), adds,
  invites or removes them; the team manager completes and corrects the club's people and
  puts its **members** in squads — never someone in no club. A second club takes consent
  (invited/requested, accepted by the other side), and a person in another club whose
  account cannot sign in yet only the league office adds — no club can simply take
  anyone. An account made with a person is **unverified** and signs in once its address
  is proven, by a code or the club's invitation; it counts as a member all the same.
  Ending an account **deactivates** it and **erases the person** (`DELETE /api/auth/me`,
  decided 2026-11-24, review 5.5, GDPR Art. 17): sign-in, roles and memberships go, the
  address becomes `erased-<id>@invalid` (the real one is free again), birth date and
  federation id are cleared; the name stays, because results carry it, and so do the
  rows that squads, results and waivers point at. An `invited` or `requested` row
  grants nothing — only `active` rows are the edge and the `member`.
- **A person can be in several clubs, and an account has no club of its own.** Membership
  and organizing (`manager` or `admin` on it) are both per
  club and independent; there is no `User.club_id` (removed 2026-09-25, Story Z-3). Which
  club a screen shows is the URL's business (`/me/club/:id`), the account remembers
  nothing; several clubs are several cards in my space, not a choice in the navigation.
  The club's page there is where its people are managed (V-8, Z-5, A-8; one *People*
  section, #45), squads registered
  (V-1) **and crews named** for the club's matchdays (V-2), reached through
  `GET /api/clubs/mine`, never through an admin-only list.
- **A club works with its people only after accepting the data processing agreement**
  (Story V-17, decided 2026-11-07, `app/services/dpa.py`): the club is controller of its
  members' data, the association its processor (Art. 28 GDPR) — **always**, for squads and
  crews too, so nobody has to draw that line. The club's `admin` accepts each version once,
  confirming they may sign for the club; until then the club's side answers
  `dpa-required` — every new club-side write calls `dpa.ensure`. The league office (site
  `admin`) acts for the association and is never held up.
- **The site's `admin` takes effect only once its holder accepted the confidentiality
  undertaking** (Story A-18, issue #84, decided 2026-12-22): the DPA promises that everyone
  with access to the clubs' data is bound to confidentiality (Art. 28(3)(b) GDPR), and the
  site's admin reaches every club's people, waivers, claims and documents. The gate is one
  place, `authz.in_effect`, where a written tuple is resolved — so every right *from* the
  site's admin follows, and `CONFIDENTIAL` names the bound site relations (a later one joins
  by one line). A 403 of a request refused only for want of it answers
  `confidentiality-required`, whatever the route words its refusal as (a per-request mark
  read by the Problem handler). The undertaking is per account and version
  (`CONFIDENTIALITY_VERSION`), stored and logged; seeded and test admins have accepted
  (the seed, `tests/accounts.py`), never a bypass in `app/authz.py`. A club's admins and
  treasurers are the club's people: the club binds them.
- **A list is narrowed, sorted and paged in the database, never in the browser** (Story
  A-13, decided 2026-10-25, carried through 2026-12-23 — § Lists below): every paged
  list's search, sort and filters are one `ListFilter` class in `app/filters.py` (on
  `fastapi-filter`, rules in `app/listing.py`), taken with `ListDepends(...)` and applied
  as `filters.sort(filters.filter(stmt))` before `paginate` (on `fastapi-pagination`). A
  screen showing "this series' events" asks for them; a page of everything filtered
  client-side stops at the page's end without a word.
- **"Mine" has one answer, and my space is assembled from it** (Stories Z-8, S-7,
  `app/services/contexts.py`, `web/src/pages/me/`). `GET /api/me/contexts` lists every
  club, series and event a person is part of: a relation held **directly** on it, or
  **sailing** there (a squad → series, a crew → event — no tuple, reported as `sailor`).
  Site relations are not "mine" — that is the league office, `/office`. What needs the person there comes back
  as **codes with counts**, worded by the page. Each context page is built from sections
  that declare which relations show them, so a new role or panel is a line in that list,
  never a new screen per role — the screens per role (`/club`, `/reimbursements`) are what
  this replaced, and each knew only one role. A mutation that changes what needs someone
  invalidates `/api/me/contexts` along with its own data.
- **The squad's size belongs to the series, or to the event when it stands alone**
  (`squad_min`/`squad_max`, Story V-1) — never a constant in code or in the screen. The
  maximum is enforced when a squad is saved; the minimum is guidance the club screen
  shows, because a squad is built up over weeks and a club must be able to save two
  names in March.
- **The liability waiver is one statement per competition, and age picks the path**
  (Stories S-1, S-3, VA-5, `app/services/waivers.py`). A sailor signs once per **Series**
  they are registered in, which covers every event of it; an event that belongs to no
  series needs its own. The text is versioned and frozen — a new wording is a new version
  that everyone confirms again, never an edit. An **adult** confirms online from their
  own account; a **minor** on the reference date (series start, else 1 January of its
  year; event start) needs a guardian's wet-ink signature: the site prints the form
  (`GET /api/waiver/form`, reportlab) and takes the scan back
  (`POST …/waiver/scan`). The scan is the most sensitive file here: random name under
  `uploads/waivers/`, one serving endpoint that checks who asks, every look in
  `AuditLog`. A minor's **guardian** may instead accept online from their own account
  (`guardian_online`), once the child's club — its manager or admin, nobody else — linked
  that account to the child (`user:guardian:sailor`, decided 2026-10-17). A sailor who is
  not cleared **can still be lined up**: the waiver is said to the sailor, the guardian,
  the club's organizer (`crew_waiver_missing`) and the check-in list, never locked
  (Story VA-5). Without a date of birth nothing can be confirmed — the status says so
  instead of failing open. Status is **computed, never stored**, by the one function the
  account page and the organizer's check-in list both use.
- **Live updates are Server-Sent Events carrying a version token, published after the
  commit** (Story B-5, `api/app/live.py`). The browser invalidates the query keys it was
  given and refetches through the generated client — the stream never carries a second
  copy of a table, except boat positions. Publishing inside the transaction makes the
  subscriber refetch the *old* data and stay stale; that is the one trap. Since issue #100
  the API runs several processes and the hub relays each change to the others over
  Postgres NOTIFY (below, *A matchday's load*).
- **Races run one at a time, and one service owns their transitions**
  (`app/services/race_state.py`, Story WL-3). Recall and abandon **clear the race's
  entries** — that is what makes "unscored" true, because scoring reads `RaceEntry`, never
  `Race.status`. A race that has started once keeps the event frozen (the freeze counts
  `AuditLog` rows, not only the current status).
- **The tracker belongs to the boat, not the team, and the committee boat is a tracker
  too** (Stories L-1, L-4). Who sails which boat is what the pairing list says; the
  committee boat's phone *is* the boat end of the start and finish lines.
- **One course family: windward/leeward with a leeward gate** (Story L-2) — start line pin
  to port of the committee boat, port rounding at the windward mark, either gate mark,
  finish pin left or right. Nothing else is modelled until real data asks for it.
- **Legs, passings, distance to go and rank are derived, never stored** — the same rule as
  points. The algorithms sit behind Protocols (`api/app/tracking/`) and are chosen in one
  place, `default_pipeline()`, so a change can be decided on recorded data (a `compare.py` for that is planned).
- **A claim is on an event or on a club; the event's or the club's treasurer settles it**
  (Stories F-2, F-3, decision of 2026-10-07, `app/services/expenses.py`). On an event the
  host club pays and those holding a relation *directly* on it (or its series) file; on a
  club the club pays and its members file. Who decides is **one rule, the model's**:
  `authz.check(treasurer)` on the event (the host club's treasurer included) or the club.
  Until 2027-01-01 an event's own `manager` tuple decided too, read beside the model
  (REVIEW_2026-11 1.2) — two rules for one question; a manager who holds the money is
  named the event's `treasurer`. Never `can(manager)`, which would hand every event's
  purse to the site's editors. A club's
  `manager` is its team manager and holds none of the club's money (decided 2026-10-26):
  its claims, account and payment runs are the treasurer's and the admin's. Nobody
  decides their own claim. Holder and IBAN are **copied onto the claim at submission**
  from the person's saved bank account (Story S-6), which only its owner ever reads.
- **A person's documents are seen by their organizers, and every look is logged**
  (Story S-5, `app/services/personal.py`): the managers of events they work at directly
  and of clubs they are members of. Private uploads — waiver scans, receipts, personal
  documents — share one validator and store (`app/services/uploads.py`): checked by
  content, random names, one serving endpoint each.
- **Money goes to the bank as a file, never through a bank login** (Story F-7,
  `app/services/payments.py`). A payment run turns approved claims into one `issued`
  payment per payee and one SEPA file (pain.001.001.09, `sepaxml`, XSD-validated) the
  treasurer uploads to the club's online banking; "booked" settles the run, a return fails
  one payment and its claims open again. The run keeps its message id, so the bank
  refuses the same file twice. **Decided money is frozen, and a claim is paid once**
  (decided 2026-11-11, `app/models/finance.py`): the approved total is stored at
  approval, a payment's amount at its issue, the SEPA file when the run is made; a claim
  is paid whole, and a partial unique index allows one live payment per claim — showing
  its GiroCode issues one, "Not paid" takes a hand payment back. Formats come from libraries — `sepaxml`, `schwifty` (IBAN,
  BIC), `openpyxl` (the spreadsheets), `segno` (the GiroCode for one claim, Story F-8) —
  never written by hand.
- **News and press releases are posts editorial writes on the site** (Story R-1,
  `app/routers/posts.py`): the `editor` alone (and `admin`) — the site's for every post,
  a series' or an event's for posts and pictures about that regatta, whose league they
  then appear in (`app/services/editorial.py`, decided 2026-10-24). **Editorial writes;
  it organizes nothing**: no clubs, sailors, events or rosters — that is `admin` and the
  objects' own managers. A draft until published, like an event; one league's or the
  association's. The text is HTML from a
  TipTap editor, **cleaned to an allowlist on every write** (`app/services/rich_text.py`,
  `nh3`) — the public page shows the stored HTML as it is, so nothing may reach the table
  around that cleaner. An editor library must be MIT or Apache licensed (decided
  2026-10-19), which ruled out CKEditor 5 and TinyMCE.
- **Every stored file goes through `app/storage.py`, and where it lives is a setting**
  (`SBL_STORAGE=local` under `SBL_UPLOADS_DIR`, or `s3` with the `SBL_S3_*` settings,
  decided 2026-10-27). Callers speak in keys (`clubs/3.png`), never in paths: no `Path`,
  `open` or `FileResponse` on an upload outside that module. A file is served through
  the endpoint that checks who asks, on S3 as on disk — no presigned links. **A deployment
  keeps its files in S3, and the provider is interchangeable** (decided 2026-10-27):
  `deploy/compose/` has no uploads volume, SeaweedFS is only its default provider, and a
  key means the same file everywhere, so moving between disk and S3 or between providers
  is `python -m app.storage_copy` — nothing provider-specific beyond the `SBL_S3_*`
  settings. Local disk stays for development, the tests and staging.
- **A deployment's secrets are sops-encrypted in the repository, for SSH public keys**
  (decided 2026-10-27, `.sops.yaml`, `deploy/compose/secrets.sops.env`): no age keys to
  hand out — a recipient decrypts with their `~/.ssh/id_ed25519`, as in the team's other
  repositories. Only secrets go in the file; settings stay in `.env`. Decrypted values
  reach `docker compose` as environment (`compose.sh`, `sops exec-env`), never as a file.
  A new recipient means `sops updatekeys`; `scripts/check-sops.py` fails until it is done,
  and on any value committed in plaintext.
- **An upload's type is its content, never its name** (decided 2026-10-19,
  `app/services/uploads.py::sniffed`, libmagic): a browser declares a file's type from its
  extension, so neither the name nor `content_type` is read; the browser checks early by
  first bytes (`web/src/lib/sniff.ts`). Pictures must also decode in Pillow.
- **Every picture is a library entry, fed through one import API** (Story R-2,
  `app/services/media.py`, `docs/PLAN_MEDIA.md`): editorial's uploads and every outside
  source (our `/upload` page first, later Nextcloud or Flickr bridges) end in `MediaItem`;
  a source holds an **import key** (hashed, shown once, revocable) and uses only
  `/api/import/*`. A picture may belong to an event *or* a series; a web picture is
  copied, never hot-linked — a post's text and cover take only the library's or the
  site's own addresses. **The upload is kept as it came, privately, and never served**
  (it carries the camera's location); the site serves WebP at 480/960/1600/2400 px made
  from it, a cache rebuilt from the original when a size is missing (decided
  2026-10-20). A post's text stores only the address; alt text, size and credit come
  from the library when it is read (`media.for_readers`).
- **Every picture shown is WebP, in the size it is shown** (decided 2026-12-04 by the
  owner, Story B-23). A crest stays a PNG with its alpha, a photo a 512 px JPEG — what is
  *stored* does not change, so production's files are untouched — but a page asks for
  `?w=<px>` and gets a WebP made from the stored file on first request, kept under
  `sized/` with the file's stamp in its key and dropped on replace or remove
  (`app/services/sized.py`). A club page's header picture is a library entry
  (`Club.header_media_id`, V-11); the site's own files and the handbook's screenshots are
  WebP. The checks: `test_rules.py::test_a_picture_is_served_in_its_size` (no router
  answers a stored PNG or JPEG through `respond`) and `web/scripts/check-pictures.mjs` (no
  PNG, JPEG or GIF in `web/public` or `web/src` but the browser's icons, none over 250 KB).
  A crest hosted elsewhere (`Club.logo_url`, from SAP's import) is shown as it comes.
- **SAP Sailing Analytics: an offline oracle for tracking, the live scoring for 2027,
  hosted by SAP** (decided 2026-11-01). For **tracking and analytics** it stays an oracle,
  never our runtime: self-hosting it for six boats is the wrong size (8 GB, MongoDB,
  RabbitMQ, one maintainer); its recorded Mövenstein dataset and its detectors are used
  once, locally, to check ours (`docs/PLAN_LIVE_IMPLEMENTATION.md` §2). For **scoring**,
  SAP runs it for the league, and the 2027 season is scored there; our own scoring stays
  for every event not scored on SAP. **Configuration flows to SAP, results flow back** —
  the two directions carry disjoint data, so neither can overwrite the other.
  **DSL→SAP** (Story VA-15): "Send to SAP Sailing", before the first race and again after
  a new draw or a withdrawal, sends the event, its teams (club code as short name), boats
  with colours and **our pairing list** race by race through SAP's REST API — refused once
  the first race froze the event (VA-8), because SAP's draw must be the one sailed.
  **SAP→DSL** (Story WL-5): every 10–30 s while live, and on request for a final event
  after a protest, the site takes raw results only through
  `app/imports/sap_results.py::apply_results` — onto the teams and races of our draw,
  **creating nothing**; an unknown competitor is reported (decided 2026-11-12, review
  6.2). Points are still derived here (`compute_event`), SAP's net points only compared.
  The pages are told only when a result changed, and each event records when SAP last
  answered and its last error, shown as "may be behind" (6.3). The SAP **leaderboard
  name is chosen once, at the first send**, and kept as the event's `ExternalId` — never
  computed again from a venue or series renamed since (6.1). The season table stays ours;
  `app/imports/sap.py` is the historical importer only. Embedding SAP's race viewer (B-20) needs SAP
  to list our domains in its frame-ancestors setting. **SAP is credited wherever its results
  show** (Story B-21, SAP's condition for using a server it hosts, 2026-11-03): under every
  act and table with a result from SAP, and in the footer — one component,
  `SapAttribution`. Tried against a local SAP: `deploy/sap-local/`.


### A matchday's load: refetch little, compute once (2026-12-29, issue #100)

On staging, a journey entering results drove ~270 `GET /api/leagues/<slug>` a minute, each
0.3–0.6 s of Python, and the one API process stalled the site for everyone. The owner
decided all three remedies:

- **A live change refetches what it changed** — the event's queries and the one league
  year its act sits in (`web/src/lib/site.ts::eventLiveTargets`), never the prefix
  `/api/leagues/`, which every open act page turned into a refetch of every league the
  frame holds. `web/tests/test_live_targets.ts` applies the targets to a query client and
  checks no source names a bare league prefix.
- **A league's year is cached briefly in each process** (`app/cache.py::ShortCache`,
  `SBL_PUBLIC_CACHE_SECONDS`, 5 s; 0 off). Keyed by league, year and the **data's
  version** — this process's committed writes (a SQLAlchemy `after_commit` that saw a
  flush or DML) and the live hub's changes heard — so a change shows at once; the window
  bounds only what the version cannot see (another process's write that publishes nothing
  live, a crest replaced on storage). **Single-flight**: concurrent misses await one
  computation; if the request computing it goes away, a waiter takes over. The answer is
  the same for everyone (no user, no language, published only), cached as its JSON bytes.
  Points stay computed, never stored: the cache holds an answer for seconds, keyed by the
  data it was computed from. The cache is per process, which is fine: each keys on its own
  view of the version.
- **Several API processes** — `SBL_API_WORKERS` uvicorn workers in `deploy/compose/` (2:
  4 GB for production and staging side by side). Dev (`--reload`), `dev-stack.sh` and the
  tests stay one process and need nothing new. What one process held for itself:
  - **Live changes reach every process over Postgres `LISTEN/NOTIFY`** (`app/live.py::Relay`,
    channel `sbl_live`) — no new service. `Hub.publish` delivers locally at once and queues
    the change for the relay's one connection, which sends it with `pg_notify` and listens
    for the others'; a message names its process, so its echo is ignored. Still after the
    commit: what is relayed was published, and publishing follows `commit()`. A lost
    connection reconnects and tells every local stream to refetch once (it cannot know
    what it missed). Versions count per process; a browser that reconnects elsewhere
    refetches once, which `useLive` does on every reopen anyway. Payloads of 7900 bytes or
    more stay local (Postgres' limit; only boat positions could, on ice).
  - **The periodic loops run once** (`app/background.py`): every process tries the
    advisory lock `pg_try_advisory_lock`; the holder runs `sap_scoring.poll` and
    `retention.run`, the others retry every 15 s and take over when the holder's
    connection closes. Chosen over a dedicated runner container: no second service, no
    second image to deploy, and a failover for free. Until a holder notices its
    connection lost, another may run them too — seconds; both loops read afresh and write
    idempotently.
  - **The storage's knowledge of S3 keys** (`SBL_S3_CACHE_SECONDS`, 300 s) is per process:
    a process that writes or deletes a key relays `forget`, so a crest uploaded in one
    shows in the others at once.
  - **`app/jobs.py` stays per process** — only the dev routes and the tracking emulator
    (on ice) start jobs, never on Compose.

### A row opens a page, not a card inside its card (2026-12-23)

The jury office's events and a club's squads and event entries opened in place: the row's
card grew the panel, itself a card, below its heading (`?event=`, `?team=`). The owner,
looking at it on staging: rather a new page, and not card in card — and the jury picked
the way a club's squad is. So each row is a link to a page inside its section
(`/me/jury/events/<id>`, `/me/club/<id>/squads/<team>`, `/me/club/<id>/crews/<event>`),
named in the breadcrumb, with a back link; the old query addresses were dropped, not
redirected (the owner: old URLs need not keep working). The jury's picker is
`TransferList`: moving a judge right *asks* them; moving back takes an approved judge
off, and withdraws anyone else's request — the row deleted, **no mail** (the owner: a
request must be withdrawable; automatic mails as few as possible).

### Lists: the database narrows, sorts and pages them (2026-12-23)

The owner's word on PR #95: sorting and filtering go all the way down to the database,
paging thought along with them, on the FastAPI standard where there is one.

**The libraries.** Two packages are the FastAPI ecosystem's answer, and both are used:

- **`fastapi-filter`** (already since 2026-10-25) — typed filter fields as query
  parameters, Django-style operators, `order_by`, the dependency. Kept, with
  `app/listing.py`'s three rules on top (only a declared column sorts, refused with
  `unknown-sort-column`; a blank search is no search; filters with a meaning of their own).
- **`fastapi-pagination`** (adopted now, replacing the hand-written `Page`/`paginate`) —
  maintained (0.17, 2026), Pydantic 2, SQLAlchemy 2.0 async (`apaginate` over an
  `AsyncSession` and a `Select`), and its limit-offset page is exactly the envelope we had
  built: `{items, total, limit, offset}`. `app/pagination.py` subclasses it as `Page`
  (so the OpenAPI schemas and the generated client keep their `PageClubAdminOut` names —
  nothing in `web/` changed shape) with our numbers (25 by default, 100 at most), and
  wraps `apaginate` once: `unique=False` (our statements load collections by `selectin`)
  and a transformer that may answer a coroutine (the library tells a sync transformer
  from an async one by the function, so `lambda rows: _compose(session, rows)` would reach
  the page unawaited). The count runs over the same statement, ordering stripped, as ours
  did. Errors stay ours: a wrong `limit` is FastAPI's 422, a wrong sort our `Problem`.
  `optional_user` is untouched — paging knows nothing of who asks. Cursor paging the
  library also offers is not used: no list here is long or live enough to need it, and
  "page 3 of 7" is what the screens show.

**The order.** Until now only `ListFilter` sorted by the ICU root collation, written
into its `ORDER BY` (`lower(col) COLLATE "und-x-icu"`, #47); about twenty other queries
and a dozen Python `sorted(..., key=name)` still ordered by the server's collation or by
bytes (`Über` after `zander`). Now the collation is the column's: every text column a list
sorts by is `reading(n)` (`app/models/base.py`, migration `0010_reading_collation`), so a
plain `ORDER BY` is a reader's order on every server, and `text_order` is gone. Deterministic
ICU, not a nondeterministic (case-insensitive) collation: Postgres 17 cannot `LIKE` under
a nondeterministic one, and case only breaks ties at ICU's third level anyway. A crew is
ordered in SQL too (`listing.announce_order`: helm, then crew, then name — two roles since 2026-12-31, no reserve).

**The checks.** `test_rules.py::test_a_text_column_sorts_as_a_reader_reads` — every
string column in an `order_by` anywhere in `app/`, and in every `ListFilter`'s sort, is
collated for reading (code columns — a status, a role — listed by name);
`test_a_list_is_not_sorted_by_name_in_python` — no `sorted`/`.sort` keyed on a name;
`test_migrations.py::test_the_database_collates_what_the_models_collate` — Alembic's
comparison does not see collations, so a model given `reading(…)` without its migration
fails there. In the browser, `web/scripts/check-lists.mjs` (`pnpm check:lists`) refuses
`WHOLE_LIST` and any `limit` above a page, except the lists bounded by their subject it
names with their reason. The screens that broke it — the office's clubs and series, the
account form's pickers, the picture library's regatta select, the squad's series, a
series' and a club's events — are paged (`Pager`) or searched on the server
(`SearchSelect`); a single object is read by its `id` filter, not found in a whole list.

### Migrations chain from the live site on

Until 2026-11-19 the schema was one initial migration, regenerated on every model change,
and an update of an installation was a reset. Since deutsche-segelliga.de runs
(`docs/deploy-server.md` § Our server), its database is kept: the migration it was
installed with (`7133017ca682`) is the frozen baseline and every model change is a new
Alembic migration on top, which `db-setup` applies on every `up`. The first one,
`0002_post_drops_quote`, dropped a post's separate quote. Checked by
`tests/unit/test_migrations.py`: models and migrations agree, and the baseline's hash is
unchanged.

**Staging first, by tags** (decided 2026-11-19): staging runs beside production on the
same machine and gets a fresh copy of production's data on every deploy, so a migration
meets the real rows before production does. A release candidate `vX.Y.Z-rc.N` goes to
staging; the release `vX.Y.Z` is a second tag on the same commit, and
`deploy/compose/deploy.sh prod` (started by `scripts/deploy.py`) refuses any other commit,
or a staging that no longer runs it. Production takes staging's images rather than
building its own, so it runs exactly what was tried. Staging has no SMTP: its copy holds
real people's addresses.

### Each league names its events

Decided 2026-11-19, evening (Story B-22), replacing the morning's "an event of a series is
an *Act*, in German too": the league's sailors call their weekends differently, and the
site speaks their language. **The league holds the word** (`League.event_term`): the 1. and
2. Liga *Spieltag* (*Matchday*), the Junioren-Liga *Act* (in both languages), the DSL-Pokal
neither — there an event is its name, as for a series without a league or an event
without a series. On the league rather than the series, so a new year needs no setting.
Every `SeriesOut` carries it (`Series.league` loads with the series, `selectin`, never a
join: a joined eager load changed a `GROUP BY` query's SQL), and the frontend labels an
event through one function, `lib/format.ts::eventNumber`.

**A text that knows no event says *Veranstaltung* (*event*)** — errors, hints, the help —
so the Bundesliga's word never lands on a junior's page. `scripts/check-docs.py`
(`check_league_words`) allows *Spieltag*, *Act* and *Matchday* only in the three label
messages and the help's glossary row. Code and URLs keep `matchday`/`act`
(`/1-liga/2026/act-3`): an address is made once, and identifiers are English. Recorded
texts — press releases, Manage2Sail pages, SAP exports — keep their own words; the
Bundesliga's news say *Spieltag* again (migration `0004_league_event_term`), the
Junioren's *Act*.

### Feedback goes to a role, not to the admins

Decided 2026-11-24 (Stories S-9, A-15). Anyone signed in sends feedback from the account
menu; a guest cannot — an anonymous box would be a spam inlet. **Who is mailed is a site
relation, `feedback_receiver`** (*Feedback-Empfang*), granted in *Access* like every site
role, not "every site admin": the admins are whoever keeps the site running, the receivers
whoever answers people, and those need not be the same. The model says
`feedback_receiver: [user] or admin`, so the admin **reads** the list and marks it, but is
**mailed** only for a written tuple (`grants_on`, never `check`) — reading is a permission,
a mail is a subscription. No holder, no mail; the message is stored either way. The
browser is the request's `User-Agent`, read by the server; the page, language, release
and window are the page's. A message is plain text, capped at 5000 characters, and goes
with its sender's account (Z-7).

### The help shows what I may do, and only that

Decided 2026-11-24 (Story B-18), replacing "nothing is hidden from a signed-in person, the
audience only orders": the owner wants a person with a role to see what that role can do,
and nothing they cannot. The audiences come from my space's answer (`GET /api/me/contexts`
— relations on my objects, the league office's site relations), never the summary roles;
every account has the sailor's (every account is a person), a club's admin also the
treasurer's (it decides the club's money), the site's admin all. Lists, search and "see
also" leave other pages out; one opened by its address names its audience and shows no
content. The pages are still bundled into the public JavaScript — this is about what the
screen offers, not a secret (`web/src/lib/helpAudiences.ts`, `web/tests/test_help_audiences.ts`).

### A section shown is a section served

Decided 2026-12-22 (issue #37). The sidebar (`web/src/lib/workspace.ts`) and the routes
were each right on their own and still disagreed: a manager saw an event's *People*, a
series' *Race committee & jury*, an event's *Results* and *Trackers* and the door to the
race control screen, and got a 403 behind each. Where they disagree, CLAUDE.md's
permission table decides which side moves: *See, write and delete tuples on an object —
its admin* and *Enter results, run races, trackers — race_officer* say the backend was
right, so the sidebar narrowed — *People* and *Race committee & jury* for `admin`,
*Results* and *Trackers* for `admin`/`race_officer` (`RACE_COMMITTEE`). *Race control*
stays with every organizer, who start and close the day there; only its door to the
full-screen screen is the race committee's. The check: `test_authorization.py::
test_a_section_shown_is_a_section_served` asks every person of the authorization world for
their relations as the sidebar does, reads the declaration, and holds each section's
routes against their who-may rows; a section declared with `for` and no routes fails
`test_every_section_with_a_for_names_its_routes`. Since 2026-12-23 (PR #95) the
declaration is **data**, `web/src/lib/workspace.json`, with each section's routes next to
its `for` — `workspace.ts` imports it, the Python test loads it — so every kind is covered,
*Me*, the league office and the jury office included, instead of a regex over TypeScript
and a list of club/series/event routes kept beside it. Its section keys are still checked
against the API's `Section` at compile time; its relation and feature names by
`web/tests/test_workspace.ts`.

### On ice: the on-the-water part

Decided 2026-12-01 by the owner: the site builds nothing more of the part that happens on
the water — running races from a screen (Stories WL-1, WL-3: start, recall, finish, the
count-in) and tracking boats (L-1…L-4: the map, course, passings, live rank, the phone as
tracker, replay). SAP Sailing does that for the league, and the site connects to it
(VA-15 sends the configuration, WL-5 takes the results back). The code stays where it is
(`app/tracking/`, `race_state.py`, the race-control screen), so the work can be taken up
again; its tests are skipped, not deleted — `api/tests/on_ice.py` (`pytestmark = ON_ICE`
in each module) and `test.skip` in `e2e/race-control.spec.ts` — and come back by removing
that line. Not on ice: result entry (WL-2) and penalties (WL-4), which serve events scored
without SAP; live results for visitors (B-5), fed by SAP's results too; the imports (A-14).
`docs/PLAN_LIVE_IMPLEMENTATION.md` is the plan to resume from.

### An AI assistant works with a person's rights: the MCP endpoint (2026-12-23)

Decided 2026-12-23 by the owner (issue #97, its comments): an AI assistant can fill the
site completely, each call with **the rights of the person it acts for**, reading and
writing from the start (Story S-11); without a token it reads what the public pages show
(Story B-26).

- **FastMCP, generated, not hand-written** (`app/mcp.py`): FastMCP's OpenAPI provider
  (what `FastMCP.from_fastapi` builds, with our own httpx2 client so a route's exception
  answers 500 instead of reaching the assistant with its SQL) turns every operation into a
  tool named by its operation id, and **every tool calls the real route in-process**. So
  authz, the who-may rows and the Problems apply unchanged; the MCP layer adds no
  permission. Hand-written tools would always lag behind ~230 operations.
- **The caller's identity reaches the route as a forwarded session.** FastMCP strips
  `Authorization` from what it forwards (`get_http_headers`), and passing the token
  through would make it a REST credential. Instead an ASGI middleware before the endpoint
  looks the token up on every message and puts it into the request scope as FastMCP's
  `AccessToken`; an `httpx2.Auth` on the in-process client mints a JWT of a minute naming
  the token (`personal_tokens.forwarded_session`), which `current_user` checks again —
  revoked since, it is refused; `read` scope and a writing method, `token-read-only`; and
  it marks the account so `audit()` writes "<address> via MCP". The forwarded session never
  leaves the process.
- **A token is accepted on the MCP endpoint only**, never as a session on the REST API
  (the default the issue proposed): the browser's session stays the only REST credential,
  and what a token may do is decided in one place. Tokens are `sbl_pat_…`, stored as
  SHA-256 (high entropy: no slow hash needed), with a name, a scope (`read`,
  `read_write`) and an expiry of at most a year; revoking deletes the row. The token routes
  are not reachable through a token.
- **Few tools, all operations.** ~230 tool definitions would fill an assistant's context
  and blur its choice (the owner's concern). `tools/list` shows a named, reviewed list —
  `PUBLIC_TOOLS` and `MEMBER_TOOLS`, 27 — plus three generic tools. FastMCP has this
  pattern natively: its `BM25SearchTransform` keeps pinned tools listed and replaces the
  rest by a search tool and a call proxy, both renamed here `find_operations` and
  `call_operation`; `describe_operation` (one operation's full JSON schema) is ours,
  because the search's markdown spells out only one level of a body. Each tool carries a
  FastMCP `auth` check (`require_scopes("read")` for reading, `("write")` for writing,
  none for a public one), which FastMCP applies alike to the listing, the search catalog
  and every call — so an `r` token neither sees, finds nor calls a writing operation, and a
  guest sees the public tools and no generic one.
- **Excluded for good** (`EXCLUDED`, each with its reason, held to the story's list by
  `test_mcp.py`): the development routes; deleting the account; accepting the
  confidentiality undertaking or a club's DPA; **setting or removing the password** — a
  token that could set one would become the account and reach everything excluded;
  **the token routes**; the SEPA file (making and downloading a run), marking paid (a
  claim, a run) and the GiroCode (a GET that issues the transfer, F-8). Taking a payment
  back (`unpay_claim`, `fail_payment`) stays reachable for the treasurer.
- **Rate limit** in-process, FastMCP's token bucket per token or per client address
  (`SBL_MCP_RATE_PER_SECOND`, `SBL_MCP_BURST`; 10/s, burst 60): per API process,
  forgotten at a restart. A call through `call_operation` counts its inner messages too.
- **Stateless streamable HTTP, answered as JSON**, at `/api/mcp` as a route (a mount would
  redirect `/api/mcp` to `/api/mcp/`); its session manager runs in the app's lifespan.
- **Switched on per installation**: `mcp` in `SBL_FEATURES`, which the API container now
  reads too (`settings.feature_on`): off, the endpoint is not routed and *Me › Access
  tokens* is not offered.
- Uploads (a picture, a document) take the file as a string argument through FastMCP's
  multipart support — an assistant can hardly send binary; `fetch_media` (a picture from a
  web address) is the way for pictures. Composite tools for the big jobs (issue #97 stage
  3) are not built.
- **The legal texts and `/llms.txt` follow the switch** (the owner, 2026-12-23): a legal
  text claims only what the site does, so the privacy policy's section on access tokens
  and the DPA's two lines on them carry `"feature": "mcp"` in `legal.json` and are shown
  only while `mcp` is on (`lib/legal.ts::shownSections`, `web/tests/test_legal_features.ts`);
  `/llms.txt` names the endpoint likewise. **`DPA_VERSION` is not bumped** for those lines:
  with `mcp` off in production the clubs' DPA reads as before; it is bumped — every club
  accepts again — in the change that switches `mcp` on in production.

- **One endpoint per area** (the owner, 2026-12-29): `/api/mcp/<area>` for the league
  office, club, event, race, jury, editorial and my space, beside `/api/mcp`. The areas
  are written once, in `web/src/lib/workspace.json` (`areas`: the workspace sections an
  area takes the routes of, plus path prefixes for what no section stands for), read by
  `app/mcp_areas.py` and by the token page — no second list. Every endpoint is made by one
  `mcp.build` from its set of operations: an area lists every one of its operations as a
  tool and has no generic tools (the owner, 2026-12-30 — an area is small enough, and an
  assistant there should not have to search); the whole set lists the curated ones and the
  generic tools. The development routes are excluded by their path, `/api/dev`
  (`EXCLUDED_PATHS`), so a new one needs no line. One token check
  (`_Tokens`, which also refuses a token outside its areas: `token-area-refused`), one
  exclusion list, one rate limiter shared by all endpoints — per API process, so with
  `SBL_API_WORKERS=2` a client may get up to twice the rate. The sign-in routes and the
  service routes (`/`, `/health`, `/llms.txt`) joined the exclusions: no area is theirs.
  Stateless HTTP needs no affinity between the processes.

- **Signing in from an AI app: OAuth 2.1, the grant an access token** (the owner,
  2026-12-30), so that claude.ai, the Claude apps and other connector clients connect
  without a pasted token. The site is its own authorization server (issuer `/api/oauth`);
  the protocol — metadata (RFC 8414, RFC 9728), registration (RFC 7591), PKCE S256, the
  code's and refresh token's checks, revocation (RFC 7009) — is the MCP SDK's
  `mcp.server.auth` routes, our `app/services/oauth.py` only their storage and the consent
  step. Sign-in is the site's own (e-mail code or password), consent a page of the SPA
  (`/oauth/consent`); the authorization request travels to it signed (a ten-minute JWT
  with its own audience, never a session). **The grant is a `personal_token` row** — the
  same check (`personal_tokens.valid`), scope and areas, listed and revoked under *Me ›
  Access tokens*; OAuth adds its client, the endpoint asked for (RFC 8707), the refresh
  token's hash, the access token's hour, and the code (a hash on the row, cleared when
  exchanged — used once). Every refresh replaces both secrets; revoking, either way, deletes
  the row and with it the refresh token. Making and ending a token are audited.
  Registration: redirect addresses https or loopback, matched exactly; 20 an hour per client
  address, per process. **Area endpoints answer a guest 401** with the resource metadata —
  an OAuth client starts only on a 401 — while `/api/mcp` keeps the guests' public reading;
  so an AI app signs in to an area, not to the whole set. Caddy and the Vite proxy route
  `/.well-known/oauth-*` to the API.

- **A writing tool names its object** (the owner, 2026-12-30: "changing the wrong event by
  accident must not simply happen"). An assistant mixes up ids easily — 38 and 83, the act
  of last year — and the route cannot tell: the person may write both. So every writing
  operation whose path carries the id of an object people know by name (`event_id`,
  `club_id`, `series_id`, `person_id`, `user_id`, `post_id` — `CHECKED_PARAMS`, one table)
  takes a required name beside it, compared **tolerantly** (case, accents and umlaut
  spellings, spaces, punctuation, "e. V." do not count; the slug, a short name or a part
  of at least four characters with a letter match: `object_names.matches`) before the
  route runs, refused as 409 `mcp-object-mismatch` otherwise. Considered and dropped: a
  confirmation step per write (twice the calls, and an assistant confirms its own mistake)
  and strict equality (an assistant shortens and respells names; it would learn to copy
  whatever the error says, which the refusal therefore asks it not to do). The check is
  the MCP layer's alone, as a FastMCP middleware — so a call through `call_operation`
  passes it too — and the argument is added to each schema in `_component`, derived from
  the path, so a new route is covered without a line. The real name is told only where one
  of the person's own reading routes answers the object (a draft's title stays the
  organizers'). Ids inside an object (race, team, claim, announcement, picture) and ids in
  a body are not checked.

### Payments and the jury switched off, for now

Decided 2026-12-01 by the owner: expense claims, deciding and paying them, payment runs, the
bank account and the treasurer's role are hidden until the association wants them. A
switch, not a removal: `SBL_FEATURES` of the web container (comma-separated, read at start
through `/environment.js`, like `SBL_ENVIRONMENT`) lists what is on; empty in production,
so `payments` is off there — staging has `SBL_FEATURES=payments` since 2026-12-02, so the
money journey (J-7) is walked there too; unwritten in development and the e2e stacks, where
everything is on and tested (`web/src/lib/features.ts`, `web/tests/test_features.ts`). Only
the screens go — the money sections of my space, the treasurer among the roles to grant,
the treasurer's help; the API is unchanged. Switching it on: `SBL_FEATURES=payments` in the
installation's `.env`, then `compose.sh up -d web`.

The jury likewise (same day): the league's pool of judges, the requests and every event's
jury (JU-1…JU-6) — the jury office (#91) and my space's *Jury*, and `jury_organizer`, `judge` and
`jury` among the roles to grant. `SBL_FEATURES=payments,jury` switches both on.

### A fake SAP Sailing for staging and the browser walks

Decided 2026-12-02 by the owner ("bau den SAP-Fake in staging"). Scoring an act on SAP
(VA-14, VA-15, WL-5, journey J-10) could only be tried against the local SAP of
`deploy/sap-local/` — 8 GB of memory, 3.5 GB of images, on a developer's machine — so
staging could not show it and no browser walk could reach it. `api/sap_fake/` answers the
few endpoints the site uses (the send of `sap_send.py`, the leaderboard `SapClient` reads),
in memory, plus what SAP's race committee app does at the regatta: `POST /fake/races` and a
page at `/fake/` that "sails" an act's drawn races. Staging runs it as the compose service
`sap-fake` (profile `sapfake`, the api's image), its page behind the mailbox's password
(docs/deploy-server.md § Staging's SAP Sailing). The e2e stacks run it too
(`scripts/dev-stack.sh`, port 8890; with `SAP_URL` set, the local real SAP instead), and
the browser walk of J-10 sails its act through `/fake/sail` and `/fake/races` — on
staging through `scripts/staging-journeys.sh`'s SSH tunnel. It replaces nothing: the integration's
tests stay against the local SAP, and `tests/stories/test_sap_fake.py` runs the same send,
finish and fetch against both, so the fake is believed only as far as the real one agrees.
Manage2Sail gets no fake for now: the running site never calls it, only the import does,
tested on recorded answers.

### The date of birth is the person's own

Decided 2026-12-01 by the owner: "Geburtsdatum ist das Mitglied für verantwortlich. Kein
anderer darf es ändern." Registration asks for it (Z-4); a club may give it when it creates
a person (V-4); afterwards only the person changes it, on their profile (S-2) —
`PATCH /api/admin/people/{id}` refuses another date to the team manager, the club's admin
and the league office alike (`person-birth-date-own`), filling in a missing one included.
The roster shows it read-only. Journey step J-3.8 (the team manager corrected it) is
retired (`tests/stories/test_birth_date_own.py`).

### Logged in or guest

Most requests carry a user, but the public site also serves guests.
Endpoints open to everyone use `app/auth.py::optional_user` — which returns
`User | None`. An **invalid or expired** token is treated as "not logged in"
not an error: otherwise the public site would be unusable for someone with an old session instead
of just treating them as a guest. Protected areas still use `current_user` and respond with 401.


### Testing different roles

**Registration:** `POST /api/auth/register` creates an account and sends a confirmation code.
Until redeemed, the address is unverified (`User.email_verified`) — without proof the account
cannot request club membership. Such an account has neither role nor club. Controllable via
`SBL_ALLOW_REGISTRATION`; distinct from `allow_self_signup`, which only controls **silent**
account creation when logging in with an unknown address.

**Club membership is a `ClubMembership` row — person · club · status** (decided 2026-10-25,
##40, `docs/PLAN_PEOPLE.md`; Stories Z-5, V-15). The club's admin adds a person in no club at
once — the club knows who is in it (2026-09-24); a person **already in another club** joins
only with consent, invited by the club or asking themselves, the other side accepting. A
member leaves by ending their own membership. The club's half is
`/api/clubs/{id}/members`, the person's `/api/me/memberships` (*Me › My clubs*, *Ask to
join* on the club page); either side deletes a waiting row to decline or withdraw.

**Someone who cannot sign in yet is invited — account first, then the club** (Story
V-16, decided 2026-10-28, `app/services/invitations.py`). The club's admin sends a mail
whose link verifies the account made with the person (#52) and makes the pending
(`invited`) membership active; it works with registration closed and self-signup off,
being the club's explicit enrollment. One valid invitation per address at a time
(`invitation-pending`, naming no club), 14 days, single use, the token stored hashed; a
lapsed one is the admin's to-do `invitation_expired`.

`SBL_DEV_LOGIN=true` enables `/api/dev`: there you can list test accounts and issue access tokens
**without verification**. A role switcher then appears in the UI (bottom right). Deliberately a
separate setting, not tied to `debug` — in a reachable environment this would be a security hole,
and the server warns on startup while it is on. **Never on in production or on the Compose
staging**: `compose.yaml` fixes it off; it is for `tilt up` and `scripts/dev-stack.sh`.

`app.seed_users` creates a **small cast on one club, one series, one event** — 44 accounts. **The 2026 season is real** (decided 2026-10-27,
`docs/PLAN_SEEDING.md`): the 1. and 2. Liga's 11 acts as sailed — clubs, pairing lists,
results, dates — imported from TracTrac's recorded scoreboards
(`app/seed_data/dsbl-2026/`, `app.imports tractrac`), and **the Junioren-Liga's** four acts
(decided 2026-10-23) from SAP's recorded answer (`app/seed_junioren.py`,
`app/seed_data/junioren-2026/`); `app.imports sap` refreshes them from SAP. No
source names who sailed, so the real acts have no squads or crews. **The seed holds
nothing invented**. **A test that needs a squad, a
crew or a live act builds it — through a fixture** (decided 2026-11-08): the
*practice season* (`app/practice.py`), a published series of a division's 18 real clubs
in the league `practice`, ten new people per club as its squad, and three acts — final,
live (two thirds sailed), planned — with the catalog's draw, crews and raw results. pytest
asks for `season` / `season_2` (`tests/conftest.py`, built once per run); Playwright for
`season` / `season2` (`e2e/fixtures.ts`), which build it on the stack through
`POST /api/dev/season` — dev login only, so never on a real site or staging. A test that
changes the shared season puts it back. The people who sign in are concentrated:

- **club** ASVW, a 2. Liga club: `board@asvw.example.com` (its `admin`,
  Gundram Leifert), `teams@` (its `manager`, the team manager, Gunnar Voigt),
  `treasurer@`, and every ASVW sailor — all members of it. A sailor needs an
  account to sign a waiver; a sailor of any other club has none, and the specs pick their
  adults and juniors from ASVW's squad;
- **series** the 2. Liga 2026 (`dsbl-2-2026`), ASVW's: `serie@` (its `manager`, and
  of the 1. and 2. Liga's 2027 drafts); `presse@` (its `editor`, Paula Presse — writes about its
  matchdays, organizes nothing);
  `junioren@` (Jocki Hellmich, `manager` of the Junioren-Segelliga 2026 and its 2027
  draft);
- **event** Warnemünde 2027 (`dsbl-1-2027-warnemuende`), **hosted by ASVW** — so its claims
  are ASVW's to pay and ASVW's officials are the event's too: `orga@` (manager), `regatta@`
  (race officer), `jury@`, `helfer@` (helper). A test that needs them on a practice act
  grants it there itself;
- the **league office** `admin@`, `redaktion@` (editor — the journalist, Sven Jürgensen,
  who writes and keeps pictures and organizes nothing), `wl@` (race officer, Christoph Zanter), and
  `gast@sbl.example.com` with no relation.

**Next year, to practise on** (`app.seed`, decided 2026-10-22): the 1. and 2.
Segel-Bundesliga 2027 and the
Junioren-Segelliga 2027 are **drafts**, so the public site stays on 2026.
Six weekends, with hosts (league office, 2026-11-01): Friedrichshafen (WYC with KYC,
act 1, 16–18 April), Überlingen (BYCÜ with SMCÜ, 2), Berlin (BYCB, 3), Kiel/Strande (KYC,
4 — **the 1. Liga's alone**: the 2. Liga sails one act fewer, as every year since 2018,
so it counts Warnemünde as 4 and Hamburg as 5), Warnemünde (ASVW, 5), Hamburg (NRV, 6,
14–16 October) — dates from the association's "Termine 2027" (deutsche-segelliga.de,
2026-10-13). **The 1. Liga 2027's clubs follow
from the 2026 tables** (decided 2026-11-02, `seed.py::_first_division_next_year`): places
1–14 of the 1. Liga and 1–4 of the 2. Liga, entered in all six acts with the six boats,
each with its draw. The 2. Liga 2027 has no clubs yet: its 2026 places 13–18 requalify at the
DSL-Pokal. `scripts/sap-season.py` plays the 1. Liga's season on the local SAP. **ASVW hosts Warnemünde 2027**, so its
officials are that event's organizers — and `orga@`, `regatta@`, `jury@` and `helfer@` hold
their relation on it (decided 2026-11-06). Only what was announced is seeded; nothing invented.

The role switcher groups them the same way (league office · series · event · club ·
sailors · guest, the `group` of `/api/dev/users`), the sailors folded until searched.

Test addresses use `example.com`: `.test` and `.example` are reserved domains that email validation
rejects — including in real login flows.



### The one-liners as `CLAUDE.md` had them until 2027-01-02

`CLAUDE.md` now keeps a shorter line per decision; this is its longer wording, word
for word (the tracking line dropped: race control on the water and tracking were
removed in 2027-01, SAP Sailing does it).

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
  (review 4.1; `own_club` in `MODEL`). A club's treasurer is one of its members (review
  4.3); its admin and manager always are — the role makes the membership, ending it ends
  the role (A-8).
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
- A claim is on an event or a club; its decider is the model's `treasurer` (`authz.check`), never a manager, never the claimant.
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
