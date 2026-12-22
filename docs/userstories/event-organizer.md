# Event Organizer

Part of the [user stories](README.md); the format, the status marks and the
identifier rule are explained there.

The organizer owns one event from its first draft to its closing: configuration,
participants and their waivers, the draw, the day itself and the declaration that racing
is over. The stories stand in that order; the last one walks the whole way in one test.

Who the organizer *is*: whoever holds `manager` on the event — directly, through its
series, or, for an event outside a series, as **admin** of the host club — plus the league office (Story Z-2). Not the
host club's `manager`: that is its team manager, who decides who sails; hosting an event
does not make them its organizer (review 4.1, decided 2026-11-12) — the club's admin names
them the event's `manager` when they should be. The
organizer also names the event's race officers, jury and helpers.

## Setting the event up

### VA-6 ● Create event with its configuration
As an **event organizer** I want to **create an event with name, date, and configuration**,
so that **everything else follows from it**.

Acceptance criteria:
- Only the **name** is required (Story VA-8) — the date too can wait until it is agreed
  with the host. Everything else has sensible defaults.
- **The size starts from what is known**, never from a league's numbers in the screen: for
  an act of a series, the catalog size for as many teams as the series has registered
  clubs (they are adopted as its entries); otherwise the catalog's first size. The
  organizer's choice wins from then on.
- **The clubs step offers exactly the clubs that may enter**, asked from the server
  (`GET /api/admin/events/{id}/candidate-clubs`): an act of a series its series' accepted
  registrations, a stand-alone event every club — the rule `PUT …/clubs` enforces
  (`app/services/participation.py`). The screen used to fetch every series and every club
  to recompute it.
- The configuration consists of **number of teams, number of boats, and number of flights**. From
  it the number of races per flight is calculated — no constants in code. Teams and boats
  are picked as one of the catalog's combinations, the flights then from 1 up to that
  combination's stored length ([VA-7](#va-7--take-finished-pairing-list-from-catalog)).
- **Boats** can be specified with **color and name**; on the water they are referred to by name,
  not number. Without specification, `boat_count` boats are created in league colors; with
  specification, their count determines `boat_count`.
- Boats belong to the **event**, not the draw: a new pairing list changes the assignment,
  not the boats at the dock.
- Each boat row defaults to a color from the league colors, in order (`WHITE` beyond that, or
  once a custom field is left empty — "no color" is not a choice), and a name of
  **"Boat 1".."Boat N"** by position — a clearer starting point than an empty required field,
  freely renamed afterwards. **Three controls, always shown together**: a plain named select, a
  native color picker, and a free-text field — the color itself is only actually visible in the
  picker. Choosing a named color in the select copies it into the picker/text; editing either
  the picker or the text switches the select to "Custom", so a hand-picked color is never left
  sitting silently under a named option it no longer matches.
- **Who creates, and what** (`events.py::_can_create`, decided 2026-10-24): administration
  and the site's race committee any event; a **series' organizer** the acts of their
  series, naming any club as host — placing the acts and their hosts is how a season is
  planned; a **club's organizer** an event their club hosts **outside a series** — never
  for a foreign host, and never an act of a series that is not theirs, or any club could
  extend a league's calendar and hand its costs to another club. Moving an event between
  series later takes the same right on both series, and is refused while clubs are
  entered (they were registered for the series it leaves); the matchday follows — none
  outside a series, the next free one when none is asked for, never one already taken
  (409, not a database error). Until 2026-10-24 editorial could create too; it organizes
  nothing since (Story R-1).
- **The form offers what this person may pick, asked from the server**
  (`GET /api/admin/events/create-options`): their series, the hosts they may name, and
  whether an event outside a series is theirs to create at all — the "＋" on the events
  tab is shown only then. The form used to read the admin's lists of every series and
  club and the pairing catalog behind `admin`, so for every organizer but the site's
  admin the Create button stayed disabled for good, and the server's permission had no
  screen.
- **How the pairing list prints** is part of the setup too, and the panel offers it next to
  the draw: font size, landscape, per-team pages (`print_settings`). Empty means the sheet
  is printed the way its configuration implies — see [B-3](visitor.md#b-3--view-pairing-list), which
  owns the reasoning.
- **Creating is three steps on one screen, in the order the work happens:** 1. general
  data — name, dates, series, host, size and boats; 2. the clubs that enter; 3. the
  pairing list. One form asking for all of it at once was too fat to read, and it hid the
  fact that the clubs and the draw are decisions of their own. **The event exists after
  step 1** and can be published right there — the calendar entry often precedes the field
  — so steps 2 and 3 can each be skipped and finished later in the manage panel, which
  offers the same clubs and the same draw. The last screen says whether the event is
  ready 🚀 or what is still missing, offers publication, and — once published with a
  list — opens the pairing list and its PDF. The wizard never blocks on what a later step
  needs: a title alone still saves.
  **The wizard is a page of its own**, `/office/events/new` (an organizer without the
  league office: `/me/event/new`, Story A-11), reached from the "＋" top-right of the
  events list — the section is the list, and creating anything (a club, a series, a
  sailor, an event) is the same shape: the plus in the same corner, a page per entry, and
  "Back to the list" when it is done.

Endpoints: `POST /api/admin/events`, `GET /api/admin/events/create-options`, `GET /api/admin/events/{id}/candidate-clubs`

Tests: `api/tests/stories/test_create_event.py::TestCreateEvent`,
`api/tests/stories/test_create_event.py::TestWhoPlacesAnEvent`,
`api/tests/stories/test_create_event.py::TestWhoMayEnter`,
`e2e/lifecycle.spec.ts::VA-6: creating an event in three steps`,
`e2e/lifecycle.spec.ts::V-12/V-4/VA-6: a team manager manages their own squad`

### A-2 ● Create matchday
As an **event organizer** I want to **create a matchday with name, date, and host**,
so that **the date is set before details are finalized**.

Acceptance criteria:
- Access is available to **administration and the site's race committee**, and
  to the event's **organizers**: the admin of the host club (an event outside a series, for their own club as host —
  until 2026-11-12 its manager, the team manager, review 4.1) and the manager of the
  series it belongs to (Stories VA-6, Z-2). Until 2026-10-17 this
  story still said "administration, editorial, and race committee" only, long after the
  organizers had been let in (`events.py::_can_create`; found by Journey J-4). Until
  2026-10-24 editorial was among them; since then the site's `editor` writes news and
  keeps pictures and creates no event.
- Name, date, league, and season are sufficient. The **host** is selected from created clubs
  (A-1).
- Without an end date, the matchday is single-day; an end before the start is rejected.
- The **venue remains open** and can be added later — it often is not yet determined when
  creating. The interface names the host instead of leaving a gap.
- An **own logo** is possible; without one, the host's crest applies.
- The matchday number increments if not specified; a taken number is rejected.
- A club's manager may not create a matchday **another** club hosts.

Endpoints: `POST /api/admin/events`, `PATCH /api/admin/events/{slug}`

Tests: `api/tests/stories/test_master_data.py::TestCreatingAMatchday`,
`api/tests/stories/test_master_data.py::TestCreatingAMatchday::test_the_race_committee_may_too_but_not_editorial`

Open: The interface for this is still missing — only via API so far.

### VA-8 ● Save a draft, publish it, start it
As an **event organizer** I want to **save an event that isn't finished yet, publish it when
it is worth showing, and start it when it is valid**, so that I **can work in the order the
season actually happens — and so that nothing moves under a race that is already sailing**.

Acceptance criteria:
- **Saving never depends on validity.** Title alone is enough; no date, no host, no boats, the
  wrong number of clubs — all savable. That is the normal early state, not an error.
- **Publication is a separate flag, not a status.** `Event.published` and `Series.published`
  decide *who can see it*; `Event.status` (`planned` → `live` → `final`, or `cancelled`)
  says where it stands sportingly. The two are orthogonal: a published event can be
  `planned`, and a started one can stay unpublished.
- **Publishing locks nothing.** A published event stays fully editable, and it does not have
  to be complete — the calendar entry is often what makes people ask about the missing
  pieces. Unpublishing takes it back to a draft; results and pairing list are untouched.
- **A draft does not exist publicly.** Every public endpoint (series list and standings
  table, event list and detail, pairing list, club and sailor pages, the club list and the
  event-logo fallback) shows published data only, and answers **404** rather than 403 — a
  draft's existence is itself not public. A published event of an *unpublished* series stays
  hidden, or one matchday would give the draft series away. `/api/admin/…` shows everything.
- **Validity is computed, never stored**, and it answers with a **list of reasons**, not a
  flag: the organizer has to be told what is missing. Each reason is a stable code plus the
  numbers involved (`registered`/`configured`, `teams`/`boats`/`flights`/`available`, …),
  translated by the client — never an English sentence from the server. The rules:
  registered teams ≠ `team_count`, boats set up ≠ `boat_count`, no catalog entry for
  `team_count`/`boat_count`/`flight_count`, and no date.
- **Validity gates the draw and the start**, and reports the same reasons in the same shape.
  A single cause keeps its own code and status, so `pairing-team-count-mismatch` (409) and
  `pairing-catalog-missing` (404) read exactly as before; several causes arrive together as
  `event-not-ready` (409) carrying `reasons`. The catalog reason is exempt where it makes no
  sense: the optimizer job, an imported draw, and the start of an event whose list already
  exists.
- **Starting is a decision, not a date passing.** `POST …/start` requires readiness and a
  pairing list (`event-without-pairing-list`) and moves the event to `live`. A matchday
  postponed by fog must not start itself. Calling it twice is not an error.
- **After the first race, the configuration freezes.** The trigger is precise and does not
  depend on `status`: any race of the event that has left `scheduled` (running, finished,
  abandoned) **or** any result recorded. Frozen are the dimensions (`team_count`,
  `boat_count`, `flight_count`), the series and matchday, the entered clubs, the boats and
  the pairing list — `event-configuration-frozen` (409), carrying `races_started` and
  `results_recorded`. A redraw *before* the first start still works, which is the point of
  drawing twice while the fleet is at the dock.
- **Results are never frozen.** Entering, correcting and re-correcting results is the whole
  purpose of the race-committee screens, and a protest decision must stay possible months
  later (see [WL-2](race-committee.md#wl-2--enter-and-edit-results-easily) and "Points are derived, not
  entered" in `docs/concepts.md`). Title, dates, venue, host, logo, status and publication
  also stay editable while racing: a typo has to be fixable on a race day too.

- **Everything set at creation can be changed afterwards** (decided 2026-10-25), in the
  event's *Set up › General*: title, dates, series and matchday, host, venue, the size
  (teams, boats, flights — a size the catalog has, as at creation), the teams per club,
  and in *Set up › Boats* each boat's colour and name. Until the first race all of it;
  after it, as above, only title, dates, venue and host. **A changed size discards a
  pairing list drawn for the old one** — it no longer fits, and nothing has been sailed
  on it yet; the form says so before saving. Boats are kept by their number: renaming or
  recolouring one keeps the draw.
- **Drafts are listed where they are finished.** `GET /api/admin/events` lists every event,
  drafts included, ordered dateless-first then newest-first. The public `GET /api/events`
  shows published events only — the right list for a calendar and exactly the wrong one for
  the screen that publishes, where it would hide the single event being worked on.

Endpoints: `GET /api/admin/events`, `GET /api/admin/events/{id}/readiness`,
`POST /api/admin/events/{id}/publish`, `POST /api/admin/events/{id}/unpublish`,
`POST /api/admin/events/{id}/start`, `POST /api/admin/series/{id}/publish`,
`POST /api/admin/series/{id}/unpublish`; `published` also on `POST /api/admin/events`,
`PATCH /api/admin/events/{id}`, `POST /api/admin/series`, `PATCH /api/admin/series/{id}`.
Computed in `api/app/services/event_readiness.py`. The admin screen is
`web/src/pages/admin/events/` — a three-step creation whose first step gates almost
nothing (VA-6), and a manage panel per event carrying the readiness reasons, the date, the
entered clubs, the draw, publication and the start. The same blocks are the **event's own
sections** in My space (Story Z-10, #32): *Set up › General, Clubs, Pairing list,
Publication*, *Race day › Race control*; the event's *Overview* lists the readiness reasons
to its organizers while a planned event is not ready — where the `event_not_ready` to-do
leads. The event's row in the administration's list links there; the panel stays until the
league office's screen takes the list over. The context reads the event, drafts included,
from `GET /api/admin/events/{id}` (its organizers and race committee); the race committee
reads the readiness too, since it may declare the start.

Tests: `api/tests/stories/test_event_lifecycle.py::TestSavingAnIncompleteEvent`,
`::TestPublication`, `::TestStarting`, `::TestFreezeAfterTheFirstRace`,
`api/tests/stories/test_complete_lifecycle.py::TestTheAdminEventList`,
`e2e/lifecycle.spec.ts::VA-8: from a draft to a running event`

### VA-14 ● The event is scored on SAP Sailing
As the **organizer of an event** I want to **say that this event's results come from SAP
Sailing Analytics**, so that **the race committee works in the scoring system the league
agreed on, and the site still shows every result without anyone typing it twice**.

SAP hosts SAP Sailing Analytics for the league and it is the live scoring for the 2027
season (agreed 2026-11-01). Our own result entry (WL-2, WL-3) stays for every event that
is not scored there — a club's own regatta, a cup.

Acceptance criteria:
- **One setting on the event: where its results come from** — this site (the default) or
  SAP Sailing, then with the SAP **leaderboard** it is (host and name), stored as an
  `ExternalId`, like every bridge to an outside system — never matched by name.
- **Sending the event to SAP sets it** (VA-15): the leaderboard the send creates is the
  one named, nothing to type.
- **Only a send names the leaderboard** (corrected 2026-12-03). The story once let an
  organizer point the event at a leaderboard SAP had set up itself, its competitors
  matched to our teams by club code. But results come back only onto the teams and boats
  the send linked — `apply_results` matches nothing by name and creates nothing (journey
  step J-10.2 retired) — so a leaderboard named by hand would bring no result at all. An
  act SAP set up itself is sent from here instead, which makes our teams and draw SAP's.
- **Who may:** whoever may edit the event (VA-6). Switching back to this site keeps the
  results already taken from SAP; from then on they are entered here.
- The configuration still belongs to the event (teams, boats, flights) and freezes with
  the first race as before (VA-8), and so does the move **onto** SAP: once racing has
  started here, SAP's next poll would overwrite the committee's results
  (`event-configuration-frozen`, review 2.4). Back to this site stays open throughout.

- **The choice is on the event's screen** — *Set up › Scoring*: this site or SAP
  Sailing, offered only when this installation can reach SAP (`EventAccess.sap`, its
  credentials set); with SAP chosen, the same section sends the event (VA-15), fetches its
  results (WL-5) and links SAP's leaderboard.
- **On an event scored on SAP, the site's own race control steps aside** (decided
  2026-11-03): the race committee works in SAP's Race Manager app, so the site offers
  neither its race-control screen nor its result entry there (`EventAccess.record_results`
  is false), and refuses its race start, signals and start sequence (`event-scored-on-sap`) — a
  recall here would clear results SAP holds. Starting and closing the day stay here
  (VA-8, VA-10): they say when the site asks SAP.

What is built: `results_source` (`site` | `sap`) on the event, set with the event's other
settings (`PATCH /api/admin/events/{id}`) and by a successful send (VA-15); the event
shows it with its `sap_leaderboard`; *Set up › Scoring* on the event's screen; the race
control stepping aside.

Tests: `api/tests/stories/test_journey_sap_scored.py::TestAMatchdayScoredOnSap`,
`api/tests/stories/test_scoring_backend.py::TestTheEventChoosesItsScoring`,
`e2e/sap-scoring.spec.ts`,
`e2e/journey-sap-scored.spec.ts::J-10: a matchday scored live on SAP Sailing`

### VA-15 ● Send the event and its pairing list to SAP Sailing
As the **organizer of an event** scored on SAP Sailing I want to **send the event, its
teams, its boats and its pairing list to SAP with one button**, so that **SAP's
leaderboard is set up from what we decided — nobody types the clubs or the draw a second
time, and the race committee scores the races the pairing list says**.

The rule (decided 2026-11-01): **configuration flows to SAP, results flow back** (WL-5).
The two directions carry disjoint data; the season table stays ours. SAP takes our pairing
list (confirmed with SAP), so the draw is made here (A-4) and only sent.

Acceptance criteria:
- **Who may:** whoever may edit the event (VA-6). The button is **"Send to SAP Sailing"**
  on the event's settings.
- **What is sent:** the event (name, dates, venue, boat class J/70, its flights), its
  teams with the **club code as SAP's short name**, the boats with their colours, and
  **our pairing list race by race** — which team sails which boat in which race. A flight
  is one race column on SAP, its three races are that column's fleets — in SAP's colours
  for them, blue, yellow, green, so the viewer and the leaderboard show which race of the
  flight a result is from.
- **Built on SAP's REST API:** `POST /api/v1/events/createEvent`,
  `/api/v1/regattas/updateOrCreateSeries`, `/api/v1/regattas/{name}/competitors/createandadd…`,
  `/api/v1/boats`, `POST /api/v1/mark/addCompetitorToRace` (leaderboard, race column,
  fleet, competitor → boat).
- **It creates the SAP leaderboard and stores its name on the event as an `ExternalId`**
  — that sets VA-14's setting, and it is the link WL-5 reads results through.
- **Sending again is safe, and replaces SAP's draw**: after a new draw or a team
  withdrawing the organizer sends again, and SAP's teams and race-by-race assignment are
  ours again — never a second leaderboard, never a duplicate competitor.
- **Refused once the event is frozen by its first race** (VA-8): SAP's draw must be the
  one that is sailed, and from then on results flow only back.
- **What fails is named** — SAP unreachable, refused permission on SAP's server, a call
  SAP rejected, with the step it failed at — and the site keeps nothing half-sent as
  "sent"; the next send starts over.
- **An act of a series goes into the season's leaderboard group on SAP**, as SAP keeps
  the league: one group per series, named as the series (`2. Segel-Bundesliga 2027`),
  with an overall leaderboard, holding every act's leaderboard, and each act's event
  refers to it. The first send of the season creates the group, every send adds its
  leaderboard (adding one already there changes nothing). An event in no series gets a
  group of its own. Built on `POST /api/v1/leaderboardgroups` and
  `POST /api/v1/leaderboardgroups/{name}/leaderboards` (SAP PR #6325, merged 2026-11-04).
- **The six boats are SAP's already**: a league's boats sail every event, so they are
  made once per server (SAP's admin console; locally `deploy/sap-local/boats.sh`, through
  `POST /api/v1/boats`) and the send takes our colour → SAP's boat id. A team and a boat
  sent are linked (`ExternalId`; a boat by leaderboard and
  SAP id together, as SAP's boats sail every act), which is how WL-5 puts each result on
  the team and boat of our draw — a club's second team is no club code (`KYC 2`).
- **Shown on SAP's site only once it is published here** (corrected 2026-12-03: "while"
  promised more than a send can keep). A draft is sent hidden; the send after publishing
  — or withdrawing — brings SAP along, with the event's dates
  (`PUT /api/v1/events/{id}/update`). Publishing here calls nobody: the organizer sends
  again, as after a new draw.
- Tried against SAP Sailing on one machine first: `deploy/sap-local/` — the whole draw of
  `demo-2-2026-act-3` (18 teams, 48 races, 288 team-on-boat pairs) arrived as sent
  (2026-11-01).

What is built: `POST /api/events/{id}/sap/send` (whoever may edit the event), on
`app/imports/sap_send.py` — also a command, `python -m app.imports sap-send <event>
--boats boats.json`. The server's SAP account and boats are settings (`SBL_SAP_USER`,
`SBL_SAP_PASSWORD` — a secret —, `SBL_SAP_BOATS`). The button is *Set up › Scoring* on the event's screen (VA-14). Staging and the
e2e stacks send to the fake of SAP (`api/sap_fake/`, docs/decisions.md § A fake SAP
Sailing).

Open: SAP's real account for us — production's `SBL_SAP_*`, a deployment step once SAP
gives it (docs/deploy-server.md § Staging's SAP Sailing), not the site's.

Tests: `api/tests/stories/test_sap_send.py::TestSendTheEventToSap`,
`api/tests/stories/test_sap_send.py::TestBothDirections`,
`api/tests/stories/test_sap_fake.py::TestTheFakeAgreesWithSap::test_a_send_after_publishing_shows_the_event_at_sap`,
`api/tests/stories/test_journey_sap_scored.py::TestAMatchdayScoredOnSap`,
`e2e/sap-scoring.spec.ts`,
`e2e/journey-sap-scored.spec.ts::J-10: a matchday scored live on SAP Sailing`

## Participants and their waivers

### VA-13 ● A club enters more than one team
As an **event organizer** I want to **let a club enter several teams in one event**, so
that **an event like a Junioren-Liga act, where a club sails `KiYC 1` and `KiYC 2`, is
entered as it is sailed**.

Decided 2026-10-23: one team per club stays the normal case; more is an option **of the
event**, never of a league or in code.

Acceptance criteria:
- **Teams per club** (`Event.teams_per_club`, default 1) is part of the event's
  configuration and is frozen with it when the first race starts (VA-8). Any number from
  1 up to the event's number of teams. It is **the organizer's parameter**, changeable
  until then by whoever organizes the event, set where it is used: in the clubs block of
  the wizard's second step and of the manage panel, above the clubs. Lowered below the
  teams a club has entered, it is refused (`teams-per-club-below-entered`) — the extra
  team is taken away first, which the clubs block does in one save.
- **The clubs step lets a club be entered that many times.** Each entry is a team of its
  own: its own row in the pairing list, its own results, its own lineup, its own place in
  the standings. `PUT …/clubs` takes a club's id once per team; more than the event allows
  is refused (`too-many-teams-per-club`). Taking a team away takes the highest number
  first.
- **A team is named by its club and, from the second on, its number** — `KYC (SH)`,
  `KYC (SH) 2`, `KYC (SH) 3` (`Team.number`) — on every page that names a team: pairing
  list, results, standings, lineup, the club's own screens.
- **Every team of a club is lined up from the club's one squad** (decided 2026-10-23): in
  an act of a series the club stays registered once, and its second and third team draw
  their crews from the same squad as its first. A sailor still sails for one team per act.
- **In the series table each team scores on its own** — `KYC (SH) 2` is its own row,
  built from the acts that team sailed; an act it missed counts participants + 1, as for
  everyone. The row is keyed by the team's entry in its earliest scored act — frozen
  once raced — so taking the team out of an act still planned never moves or orphans it.
- A club's own **application** to enter an event asks for one team — further teams are
  the organizer's to add.
- The SAP import sets the option from what it finds (A-14).
- A club's own screen lists each of its teams in an event as a row of its own, lined up
  on its own. The public club page shows one crew per team, under the team's name.

Tests: `api/tests/stories/test_teams_per_club.py::TestTeamsPerClub`,
`api/tests/stories/test_imports.py::TestJuniorenImport::test_a_club_s_second_team_is_a_team_of_its_own`,
`api/tests/stories/test_imports.py::TestJuniorenImport::test_a_second_team_s_series_row_stays_when_a_future_entry_goes`

### VA-1 ○ Import registrations and sailors from manage2sail
As an **event organizer** I want to **import registrations — clubs, teams and their
sailors — from manage2sail**, so that I **don't have to type them in**.

Acceptance criteria:
- **manage2sail is optional.** Nothing on this site requires it: clubs, sailors, squads
  and lineups are created here directly (V-*, S-*), and an event with no M2S counterpart is
  the normal case for a club's own regatta. The import is a per-event action the organizer
  triggers, never a dependency.
- Import via M2S access **and** alternatively via file upload (the CSV/XML export M2S
  offers), so a missing token does not block.
- Assignment to existing clubs, teams **and sailors** via `ExternalId` (source
  `MANAGE2SAIL`), never by name comparison. A sailor unknown here is created without a
  login and linked; a known one is updated; name spelling differences never create a
  duplicate.
- **Sync, not just import:** the run is repeatable — a second run with unchanged data
  changes nothing — and a later run picks up crew changes M2S recorded since. Data the
  club entered here (waivers, profile settings, club membership) is never overwritten
  by a sync; only what M2S is the source of (registration, crew list) moves.
- After the run, it is clear what was created, changed, skipped, and what could not be
  assigned.

Open question: Scope and access of the M2S export — to be asked at the league office
(see `docs/findings.md`, section 4).

Tests: none yet

### VA-2 ◐ Self check-in with liability waiver
As an **event organizer** I want **teams to check themselves in at the event and confirm
the liability waiver**, so that I **have little work on event day**.

Acceptance criteria:
- **Built (2026-11-13): checking a team in, gated by the waiver** (owner's decision on
  review 5.7: "make the waiver gate check-in"). `POST
  /api/admin/events/{event_id}/teams/{team_id}/check-in` checks one entered team in — by
  the team's club (its manager or admin, so a team checks itself in), the event's
  organizers or its race committee, the people who may set its lineup. It is
  **refused while anyone in the named crew is not cleared** (`crew-waiver-missing`,
  409, naming them) and while no crew is named (`crew-missing`). `DELETE` on the same
  path takes it back. **A changed lineup undoes the check-in**: checked in means *this*
  crew was cleared. The check-in list shows every entered team, checked in or not,
  and how many of its crew are not cleared.
- *Not built yet:* the link/QR opening a set number of days before the event, and
  confirming the waiver inside the check-in flow — it is confirmed beforehand (S-1, S-3).
- **Check-in happens in advance, not on event day.** The link/QR opens a set number of days
  before the event (reuse the deadline pattern from V-2) and closes at event start. On event
  day the organizer only reads the status list — nothing legal is signed on the dock.
- A team checks in by itself (QR code or link), without any involvement from the organizer.
- During check-in, the crew is confirmed or corrected.
- The liability waiver is displayed in full text and must be actively confirmed.
- The confirmation is **documented proof**: who (authenticated account, not a typed-in name),
  when, which version of the text. The text version is tracked — a text changed later must
  not retroactively alter an old confirmation.
- The organizer sees at a glance which teams have checked in and which are missing.

Overlaps with story S-1: If the liability waiver is already available for the season, only
attendance needs to be confirmed at check-in. Check-in thus becomes much shorter.

Note: This is the legally most sensitive part of the project. Legal landscape and the two
constraints that actually bind (insurer's required form, guardian consent for minors) are
written up in `docs/findings.md` section 6. Before building, the league and its insurer must
confirm whether an authenticated online confirmation is accepted for adults; if not, everyone
takes the scan-upload path from S-1.

Tests: `api/tests/stories/test_check_in.py`

### VA-5 ● Confirm liability waivers
As a **race organizer** I want to **only check off submitted liability waivers**,
so that I **don't have to collect anything on event day**.

Acceptance criteria:
- List of all people in the participating squads with their status: cleared, missing,
  outdated version, or (for a minor) waiting on the guardian's signature. **Built** —
  `GET /api/admin/events/{event_id}/waivers` (see [S-3](sailor.md#s-3--confirm-a-waiver-version-for-a-series-or-event)),
  shown on the event's admin panel with a link to a minor's uploaded scan (S-1) — and
  as the event's *Race day › Check-in* section in My space (Z-10, #32).
- **Who is not cleared can still be lined up — but the team cannot check in** (decided
  2026-11-13, review 5.7, VA-2): the lineup stays open for planning, and the gate is
  check-in, where the crew is final.
- **Who is not cleared can still be lined up — but the waiver has to be filled.**
  Decided 2026-10-17, replacing "who is not cleared cannot be registered for a matchday":
  a crew is named weeks ahead and changed on the pontoon, and a lock would make the club
  chase paper before it may even plan. So the lineup stays open (V-2), and the missing
  waiver is *said* to everyone who can fix it — the sailor and their linked guardian in my
  space (S-1, S-8), the club's organizer as `crew_waiver_missing` on the club for every
  upcoming matchday whose crew has someone not cleared (Z-8), and the organizer on this
  check-in list.
- Every confirmation is logged: who, when. **Built** — the confirmation row records it.

Access: the event's organizers (its `manager`, its series' manager, outside a
series the host club's admin) and race committee, plus the site's `admin` (until 2026-10-24 also `editor`, who
neither confirms waivers nor sees their scans since). No fifth role was added — the
on-site organizer is a `race_officer` or the event's `manager`; the host's team manager
is neither since review 4.1 (2026-11-12).

Tests: `api/tests/stories/test_waiver.py::TestMinors` (check-in list),
`api/tests/stories/test_guardians.py::TestTheCrewWaiverIsSaid` (lined up, and said),
`e2e/waiver.spec.ts` (the organizer's panel)

## The draw

### VA-7 ● Take finished pairing list from catalog
As an **event organizer** I want to **have the draw immediately**, so that I **don't wait
ten minutes for an optimization run**.

Acceptance criteria:
- A pairing list depends only on **teams, boats, and flights**. For the usual configurations,
  it lies **pre-calculated** in the catalog.
- **Exactly one file per teams-and-boats combination** is stored — the `out.yml` of the
  Java tool, computed for the **longest day** that combination is sailed on (18 teams on 6
  boats: 16 flights). It carries all information; the configuration is read from its
  content, not from the filename. An official draw can be deposited unchanged.
- **A shorter day takes the first flights of the stored list.** The organizer picks the
  teams-and-boats combination and then any number of flights from 1 up to the stored
  length; the draw cuts the list after that flight. Every flight of a stored list has every
  team exactly once, so a prefix is a valid draw. What it is *not* is re-optimized: the
  boat distribution was balanced over the whole list, and a prefix is as balanced as its
  first flights happen to be. Asking for more flights than the file holds is refused with
  the sizes that exist.
- A **seed value** shuffles the starting positions. That takes milliseconds.
- **Shuffling does not change quality**: boat distribution, encounters, and boat changes depend
  on the structure of the list, not on which name is at which starting position.
- The same seed produces the **same** draw — recoverable in case of dispute.
- **Every organizer of the event draws** (decided 2026-12-03): the league office, the
  event's or its series' `manager`, the site's race officer and, outside a series, the host club's admin —
  the same people who set its clubs — and re-draws until the first race.
- If no entry fits the configuration, the response says which ones are available. **The site
  never computes a list** (decided 2026-11-07, which dropped Story VA-3 and its compute job):
  a missing size is added to the catalog once, offline, with the command below.
- **The draw is the third step of creating an event** ([VA-6](#va-6--create-event-with-its-configuration)):
  the seed is prefilled (`1240`, reproducible) and one press draws. It used to fire
  automatically right after creation, which for a new event without clubs always failed and
  reported that failure as the first thing the organizer saw; now the step is refused
  visibly, names the readiness reasons, and can be skipped — the manage panel offers the
  same draw later. The event exists either way.

Endpoints: `GET /api/admin/pairing/catalog`,
`POST /api/admin/events/{id}/pairing/from-catalog`

Extend catalog: `uv run python -m app.pairing.catalog --teams 18 --boats 6 --flights 16`

Tests: `api/tests/unit/test_pairing_catalog.py`,
`api/tests/stories/test_create_event.py::TestPairingFromCatalog`

## The matchday and after it

### VA-4 ○ Participants write posts on the homepage
As an **event organizer** I want to **enable participants to easily publish posts on the
homepage**, so that **the page lives without me writing everything myself**.

Acceptance criteria:
- A participant writes a post with text and images, without needing to know editorial tools.
- The post appears under the name of the club or person, not anonymously.
- Images are resized on upload; mobile format works.
- A draft can be saved and continued later.

**Decided (29.08.2026): Club account with editorial approval.**

- **One account per club**, not per sailor — 18 accounts instead of hundreds, and far fewer
  personal data under GDPR.
- A post arrives as a **draft** and is approved by editorial. An official league page is liable
  for what appears on it; unmoderated publishing would be a risk without benefit.
- **Image rights:** Photos of people need their consent, foreign photos need a license. Both
  must be confirmed on upload.
- There needs to be a way to quickly take down an approved post.

Tests: none yet

### VA-16 ● The event's chat groups, and its officials' phone list
As the **organizer of an event** I want to **put the links of the event's chat groups —
umpires, organization, sailors — on the event, and see the phone numbers of the people who
work it**, so that **I can set the groups up, and everyone finds theirs without asking
around**.

Acceptance criteria:
- An event carries **three optional links**, one per group (`ChatGroup`: `umpires`,
  `organization`, `sailors`). The groups stay where they are — WhatsApp, Signal —; the
  site keeps only the link: an `https://` address of at most 500 characters, anything
  else is refused (`chat-link-invalid`). An empty one removes the link. A link is no
  configuration: it changes before, during and after the racing.
- Written by the event's **organizers** — `manager` on the event by the model (its own,
  its series', the league's race committee, its admins) — with
  `PUT /api/admin/events/{id}/chat-groups`. Not by the event's race officers or its jury.
- **Each link is shown only to its group**, answered per person with the event's access
  (`GET /api/events/{id}/access`, `chat_groups`):
  - *umpires*: `jury` on the event, by the model (its own jury, its series', its admins);
  - *organization*: `race_officer` or `helper` on the event, by the model;
  - *sailors*: whoever sails there — named in a crew of the event (`EventCrew`), or in
    the squad of a team entered in the event itself (an event outside a series); the
    event context's `sailor` (Story Z-8);
  - all three: the event's organizers, who keep them.

  Nobody else: not a guest, not a visitor of the public page, not the team manager of an
  entered club. A link not set is not listed.
- The links stand on the event's overview in my space (`/me/event/<id>`), one per group,
  each opening its group.
- **The officials' phone list**: in *Set up › People* the organizers see everyone holding
  `jury`, `race_officer` or `helper` **directly on the event**, with what they are there
  and the phone number they gave themselves (Story S-10) — or that they gave none
  (`GET /api/admin/events/{id}/officials`). Not those holding a relation through the
  series or the site: they are not this event's people. Nobody but the organizers sees the
  list — not the race committee, not the jury.
- Not a chat on the site (issue #72).

Frontend: `web/src/pages/me/event/EventChatGroups.tsx`

Tests: `api/tests/stories/test_event_chat_groups.py::TestChatGroups`,
`api/tests/stories/test_event_chat_groups.py::TestOfficialsPhoneList`,
`e2e/chat-groups.spec.ts::VA-16: the event's chat groups and its officials' phone list`

### VA-10 ● Close an event, or call it off

As an **event organizer** I want to **declare that racing is over, or that it never
happened**, so that **the calendar, the series table and everyone reading them stop treating
a finished day as if it were still running**.

`EventStatus` has carried `final` and `cancelled` from the beginning, and
`app/services/standings.py` already scores `live` and `final` alike — but nothing ever set
either. The only transition that existed was `start` (`planned` → `live`), so every event
that had ever begun stayed "live" forever, including seasons that ended months ago.

Acceptance criteria:
- **Finishing** (`POST …/finish`) moves a **live** event to `final`. It is a declaration by
  the people on site, never a consequence of a date passing or of all races being sailed —
  a matchday that loses its last three flights to dying wind is still over when the race
  committee says it is.
- **Finishing does not require complete results**, and deliberately so: requiring all 48
  races would disable the button exactly on the days it is needed. A day where *nothing*
  was sailed is a cancellation, not a finish.
- **Finishing freezes nothing.** The configuration was already frozen by the first race
  (VA-8), and results stay editable forever — a protest heard weeks later is the entire
  point of the race-committee screens, and it must still land on a `final` event.
- **Cancelling** (`POST …/cancel`) is available while the event is `planned` or `live`: a
  day can be called off before anyone leaves the dock, or abandoned halfway through. A
  `final` event is refused (`event-final`, decided 2026-11-13, review 3.3) — it was sailed
  and scored; reopen it first if it really must be called off. It
  **deletes nothing** — pairing list and any results recorded stay exactly as they are, so
  a cancellation that turns out to be premature costs no data.
- **A cancelled event scores nothing, and costs nobody anything.** It drops out of
  `scored_events`, so the "who misses an event gets participants + 1" rule does **not**
  fire for it — being at a regatta that was called off must never be worse than staying
  home.
- **Both are reversible** (`POST …/reopen`), because both are human judgements made in a
  hurry: `final` → `live`, `cancelled` → `planned` — or `live` when racing had started
  before it was called off (review 3.2: as `planned` a sailed act took in new clubs and
  its results dropped out of the table). Nothing else about the event changes.
- Every transition is **idempotent** — finishing a `final` event answers 200, the same way
  starting a `live` one already does. A second tap on a button in a rocking boat is not an
  error.
- Refusals are typed and say which state the event is actually in: finishing something that
  never started is `event-not-started`, and reopening something that was never closed is
  `event-not-closed`.
- **Publication stays orthogonal.** Finishing does not publish, cancelling does not
  withdraw — `published` remains the only thing that decides who can see the event
  (VA-8).
- Permissions are the same as for starting: `admin`, `race_officer` and the event's
  organizers (until 2026-10-24 also the site's `editor`, then manager of every event).
- **The transitions are the only way to change the status.** `PATCH …/{id}` no longer
  carries `status` (a `status` sent there is ignored): an organizer used to be able to
  PATCH an event to `live` without a pairing list, or to `final` from `planned`, skipping
  every rule above and VA-8's readiness check. The rules live in one service,
  `app/services/event_state.py`, like the races' in `race_state.py`.

In the interface, the three transitions live in their own block at the bottom of the manage
panel — after publication and the start, because that is the order an organizer does them
in. The block shows **only the transitions that apply right now**: an open event offers
Finish and Call off, a closed one offers a single Reopen and nothing else. That is
deliberate — a permanently visible, permanently disabled "Reopen" on every planned event
would be four-fifths noise on a screen that has to work at 412 px (Story A-10).
In My space the same block sits under the event's *Race day › Race control* section, beside
the start and the door to the full-screen race control (Z-10, #32).

Neither closing asks for confirmation. Both are one tap to undo and neither deletes
anything, so a confirmation dialog would buy nothing and cost a tap on a boat.

Tests: `api/tests/stories/test_event_closing.py`,
`e2e/lifecycle.spec.ts::VA-10: closing an event, and taking it back`

## The whole way

### VA-9 ● Run one event from end to end

Moved: this is now **Journey [J-1](../journeys/lifecycle.md)**
— the same test, its steps named and checked in order. The ID stays, because tests and
history carry it.

Tests: `api/tests/stories/test_complete_lifecycle.py::TestTheCompleteLifecycle`

## After the racing

### VA-12 ● Name the event's helpers
As the **organizer of an event** I want to **name the helpers of the day — the RIB
drivers, the people on the pontoon, the boat handlers — next to its race officers and
jury**, so that **I know who works the event, and they can claim their costs**.

Acceptance criteria:
- `helper` is a relation on an event (Story Z-2), written by the event's admin on its
  access list like the jury: one tuple, `user:helper:event:<id>`.
- It grants **no** power on the event — no setup, no results, no announcements. What it
  does: the helper may file an expense claim on the event (Story F-2), and the event's
  organizers may see the helper's documents (Story S-5) — a RIB driver's boat licence.
- Not on a series or the site: helpers are named per day. Writing one there is refused
  (`tuple-relation-invalid`).
- Holding it shows up as the summary role `helper`.

Tests: `api/tests/stories/test_reimbursements.py::TestHelperRelation`

### VA-11 ● Announcements from the event
As the **organizer, race committee or jury of an event** I want to **publish an
announcement on the website** — first warning signal at 10:30, last race of the day
announced, protest hearing at 17:00, a decision — so that **sailors and spectators read
it where they already look**.

Acceptance criteria:
- An announcement belongs to one event; it has a title, an optional text, a time and the
  person who published it (`EventAnnouncement`). It appears on the event's notice board,
  newest first, and the newest one on the live view.
- Each one is **numbered per event** — No. 1, 2, 3 … in the order published, whoever
  publishes it — and always shows its number, its issuer and the publisher's name: a
  matchday has two or three ("last race 17", "start tomorrow 10:00", "dinner at 20:00"),
  and a sailor names the one they mean by its number.
- Publishing is open to the event's `manager`, `race_officer` and `jury` (Story Z-2) —
  each held on the event, its series, its host club or the site through the model's
  rewrite rules — and to nobody else. A helper is not one of them (VA-12).
- Each announcement names its **issuer** — race committee, jury or organizer — and the
  person must hold that issuer's relation (`race_officer`, `jury`, `manager`): the jury
  cannot speak as the race committee. Someone holding several chooses; the access answer
  (`GET /api/events/{id}/access`, `announce_as`) says whom a person may speak for, and
  the form appears on the notice board only then. The jury's are marked as the jury's: a
  hearing notice reads differently from the committee's "last race".
- Plain text, not HTML: typed on a phone on the water, it needs no cleaner.
- A wrong one is **retracted** — deleted — by whoever may speak for its issuer, and the
  right one published.
- Live update through the existing Server-Sent Events stream (Story B-5): a published or
  retracted announcement invalidates the event's public queries, it never carries a
  second copy.
- The notice board's documents are the event's own (A-14), as links; the example
  notices and documents the board showed before are gone.

Tests: `api/tests/stories/test_announcements.py::TestAnnouncements`,
`e2e/announcements.spec.ts`
