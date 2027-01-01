# Race Committee

Part of the [user stories](README.md); the format, the status marks and the
identifier rule are explained there.

The race committee runs the races of one matchday from the water and enters their
results. Everything derived from a result — points, standings, the freeze of an
event — follows from the raw entry, so correcting is as ordinary as entering.

## Before the season: the jury

The league's protest committees and umpires are not the clubs' to find: the association
keeps a **pool of judges** and a **jury organizer** who staffs every event from it
(decided 2026-11-03). The organizer asks the pool which events each can do, the judges
answer, and whom the organizer approves is the event's jury — the `jury` tuple the site
already knows (Z-2), with everything that comes with it: the event in their space (Z-10),
the notice board (VA-11) and an expense claim on it, settled by the host club's
treasurer (F-2, F-3).

### JU-1 ● The jury organizer keeps the pool of judges
As the **jury organizer** I want to **say who is a judge**, so that **I know whom I can
ask for an event, and only they are asked**.

Acceptance criteria:
- **Jury organizer** is a relation on the site, `jury_organizer` (Z-2): given by the
  site's `admin` like every site relation, and the admin is one too. It opens the
  **jury office** (#91, decided 2026-12-22) — a context of the workspace of its own
  (Z-10), beside the league office, at `/me/jury`: *Overview* (what waits — judges
  available and waiting for a decision, requests not answered, events with nobody
  approved — each opening that event's page), *Events* (every event to staff, each a
  row opening the event's page with its jury — JU-3…JU-6), *Pool* (JU-1, JU-2) and
  *Season* (the table of JU-3). An event is a page inside *Events*
  (`/me/jury/events/<id>`), not a context of its own — as a club's squad is a page
  inside its *Squads* (decided 2026-12-23); its former addresses are not kept. Only the jury organizer and the site's admin have it — no chief
  umpire, nothing per event; a jury organizer has nothing of the league office and lands
  in the jury office. *Office › Jury* (`/office/jury`) is gone, its address too.
- **Being a judge is a tuple too** — `user:judge:site`, written by the jury organizer
  (`POST /api/jury/judges`, any account the organizer finds, `GET /api/jury/candidates`)
  and deleted by them (`DELETE /api/jury/judges/{user_id}`). Being a judge grants nothing
  on any event; it only means the jury organizer may ask and write to that person.
- Removing a judge from the pool withdraws their open requests (those not approved). An
  event they were approved for keeps them as its jury: taking someone off an event is
  its own step (JU-5).
- The judge has no league office: *Me › Jury* is theirs (JU-2, JU-4).
- Anyone else is refused (403) — a series' or an event's `jury` is no jury organizer.

Endpoints: `GET/POST /api/jury/judges`, `DELETE /api/jury/judges/{user_id}`,
`GET /api/jury/candidates`

Tests: `api/tests/stories/test_jury.py::TestThePool`,
`web/tests/test_workspace.ts`, `web/tests/test_features.ts`,
`e2e/workspace-people.spec.ts::Z-10: what real people see — the plan's §5, per seeded account`,
`e2e/jury.spec.ts::JU-1/JU-2/JU-3/JU-4/JU-5/JU-6: the jury organizer staffs an event from the pool of judges`

### JU-2 ● A judge says which licences they hold
As a **judge** I want to **say which licences I hold**, so that **the jury organizer
asks me for what I can do**.

Acceptance criteria:
- Three licences, after the DSV's licence rules for race officials: **umpire**,
  **national judge** and **regional judge** (`JudgeLicence`). Any number, none included.
- **The judge's own word** (decided 2026-11-03): nobody checks a licence and nobody but
  the judge sets it — trust, as on the water. *Me › Jury* shows the three to tick
  (`PUT /api/me/jury/licences`).
- Only a judge has the section and may save; anyone else is refused (`not-a-judge`).
- The jury organizer sees each judge's licences in the pool and filters by one (JU-3).

Endpoints: `GET /api/me/jury`, `PUT /api/me/jury/licences`

Tests: `api/tests/stories/test_jury.py::TestLicences`,
`e2e/jury.spec.ts::JU-1/JU-2/JU-3/JU-4/JU-5/JU-6: the jury organizer staffs an event from the pool of judges`

### JU-3 ● The jury organizer asks judges for events, many at once
As the **jury organizer** I want to **ask judges whether they can do an event — several
events and several judges in one go —** and **find the judges I still need to ask**, so
that **every event is staffed without a mail per person and event**.

Acceptance criteria:
- **The pool is the site's one table** (A-13): name, address, licences — searched,
  sorted and paged on the server. Each **event I pick** becomes a column of its own
  showing each judge's state there — *invited*, *available*, *declined*, *approved* or
  nothing — and **its header filters by it, including or excluding**: *approved*, *not
  approved*, *available*, *invited*, *declined*, *asked*, *not asked*
  (`event=<id>:<state>`, `!` excluding; several events combine). So "available for
  Kiel, not yet approved anywhere else that weekend" or "not asked for Hamburg" is one
  filter each. The events offered are those not over (`GET /api/jury/events`), drafts
  included — a season is staffed before it is published — each with its **staffing**:
  how many judges are *invited*, *available*, *declined* and *approved* there (#91).
- **Each event is a row of the jury office's *Events*** with that staffing, opening
  **the event's own page** (`/me/jury/events/<id>`, decided 2026-12-23): flat — its name
  and staffing, then *Jury*, then *Write to the jury* (JU-6) as sections of the page, a
  back link to *Events*, no card inside a card. *Jury* is **picked as a club's squad
  is** (`TransferList`, V-1): on the left *Available*, the pool's judges not asked for
  this event yet (`event=<id>:!asked`), searched on the server, each with their
  licences; on the right *Selected*, **everyone asked**, each with their state —
  *approved*, *available* (said yes, waits for my decision), *asked* (no answer yet),
  *declined*. **Moving a judge right is asking them**: the same request and mail as
  below, with the optional note above the panes, so the judge shows as *asked* until
  they answer (JU-4), and is the event's jury only once I approve (JU-5). Moving a judge
  back (the ×) takes an approved one off (JU-5) and **withdraws** anyone else's request.
- **Withdrawing a request** (owner, 2026-12-23: a request must be withdrawable): one
  not approved — *asked*, *available* or *declined* —
  (`DELETE /api/jury/events/{event_id}/requests/{user_id}`) is deleted: the judge's *Me ›
  Jury* no longer lists it, its to-do (`jury_invited`) goes, and they are among the pool's
  *not asked* again. **No mail** to the judge (decided 2026-12-23: automatic mails as few
  as possible). An approved judge is taken off instead (`jury-request-approved`, 409); a
  request that does not exist answers 404 (`jury-request-not-found`); only the jury office
  withdraws.
- **Asking is one step for many** (`POST /api/jury/invitations`), in the *Season*: the events picked ×
  the judges ticked, with an optional note. A pair already asked is left as it is; an
  event already over is refused (`jury-event-closed`), and so is anyone not in the pool
  (`not-a-judge`). **Each judge gets one mail** naming every event newly asked, the note,
  and the link to *Me › Jury*.
- **Writing to judges** without asking for anything (`POST /api/jury/messages`): a
  subject and a text to the judges ticked, one mail each — the pool is whom the organizer
  may write to, nobody else.
- **One connection for one step** (PR #95): the mails of one request — asking twenty
  judges, writing to an event's jury — go over one SMTP connection in one thread
  (`app.mail.send_all`), not one connection each (10–20 s inside the request). One
  address refused does not stop the others; each outcome is logged.

Endpoints: `GET /api/jury/judges`, `GET /api/jury/events`, `POST /api/jury/invitations`,
`POST /api/jury/messages`, `DELETE /api/jury/events/{event_id}/requests/{user_id}`

Tests: `api/tests/stories/test_jury.py::TestAsking`,
`api/tests/stories/test_jury.py::TestWithdrawing`,
`api/tests/stories/test_jury.py::TestOneConnectionPerAction`,
`e2e/jury.spec.ts::JU-1/JU-2/JU-3/JU-4/JU-5/JU-6: the jury organizer staffs an event from the pool of judges`

### JU-4 ● A judge answers: I can, or I cannot
As a **judge** I want to **answer each request — I can do this event, or I cannot —**
so that **the jury organizer knows whom to approve**.

Acceptance criteria:
- *Me › Jury* lists my requests, the next event first, each with its dates and state.
  An unanswered one is a to-do on *Me* (`jury_invited`, Z-8).
- Answering *available* is my application for the event; *declined* says I cannot. I may
  change my answer until I am approved (`PUT /api/me/jury/requests/{event_id}`); after
  that it is the jury organizer's to take me off (`jury-already-approved`).
- Only my own request, and only one that exists: an event nobody asked me for answers
  404.

Endpoints: `GET /api/me/jury`, `PUT /api/me/jury/requests/{event_id}`

Tests: `api/tests/stories/test_jury.py::TestAnswering`,
`e2e/jury.spec.ts::JU-1/JU-2/JU-3/JU-4/JU-5/JU-6: the jury organizer staffs an event from the pool of judges`

### JU-5 ● The jury organizer approves or assigns — and the judge is the event's jury
As the **jury organizer** I want to **approve a judge who is available, or put a judge
on an event myself**, so that **the event has its jury, and the judge can work and claim
costs on it**.

Acceptance criteria:
- **Approving is assigning** (`PUT /api/jury/events/{event_id}/judges/{user_id}`): from
  any state, or with no request at all — a judge I agreed with on the phone needs no
  invitation first. Only a judge from the pool. *Approve* stands beside every judge on
  the right of an event's page not approved yet (JU-3), *Take off* beside every approved
  one, and both in each event column of the *Season*.
- **The approved judge is the event's jury at once**: the `jury` tuple on the event,
  written directly (Z-2) — so the event appears in their space, they publish on its
  notice board, and they may file an expense claim on it, which **its host club's
  treasurer** decides and pays (F-2, F-3). Someone who already held it keeps the one row.
  The judge gets a mail saying so.
- **Taking a judge off** (`DELETE …/judges/{user_id}`) deletes that tuple and leaves the
  judge's answer as it was. On screen it asks first, in a dialog naming the judge and
  the event, with the consequence (the event's jury rights go; no mail) — and so does
  withdrawing a request (JU-3), from the × as from *Take off* (the owner, 2026-12-23). A claim already filed stays the treasurer's to decide.
- An event over is refused (`jury-event-closed`).

Endpoints: `PUT /api/jury/events/{event_id}/judges/{user_id}`,
`DELETE /api/jury/events/{event_id}/judges/{user_id}`

Tests: `api/tests/stories/test_jury.py::TestApproving`,
`e2e/jury.spec.ts::JU-1/JU-2/JU-3/JU-4/JU-5/JU-6: the jury organizer staffs an event from the pool of judges`

### JU-6 ● The jury organizer writes to an event's judges in one step, by their state
As the **jury organizer** I want to **write to the judges of one event at once — its jury,
or those who can, who were asked and have not answered, who declined, or everyone asked —**
a reminder, a change, the arrival plan, so that **I need not filter the pool, tick
everyone and write** (#65).

Acceptance criteria:
- **I pick the event and one or more of the states its column in the pool shows (JU-3)**:
  *approved*, *available*, *invited* (asked, no answer yet), *declined*, and *asked*
  (everyone asked, whatever the answer). *Approved* is preselected. The recipients are
  the judges in any of the states picked, **found by the server when I send**
  (`POST /api/jury/events/{event_id}/messages`, `states`, a closed set): a subject and a
  text, one mail each, also to a judge in several of the states picked.
- **The same sets as the column's filter**: a judge I took out of the pool but left on
  the event's jury is *approved* and written to — they are still its jury; their other
  requests went with them (JU-1), so they are in no other state. Nobody else: a `jury`
  given on the event some other way (Z-2) is not mine to write to.
- **Before I send I see whom it reaches** (`GET /api/jury/events/{event_id}/recipients`,
  the same `states`: how many, and their names in name order, one query) — one line,
  "To 3 judges: Jule Richter, Malte Hansen, Svea Lorenz": up to four all named, from five
  on the first three and "+ N more", unfolding in place and folding again (the owner,
  2026-12-23: one must know whom one writes to, without it taking much room); nothing
  while no state is ticked, "reaches nobody" at zero. After sending, how many were
  written to, none included.
- **Below the event's jury, on the event's page** in the jury office's *Events* (#91).
- An event over may still be written to (a thank-you, the claims) — no longer a row of
  *Events*, its page (`/me/jury/events/<id>`) still holds the writing; an event that does not
  exist answers 404.
- **Only when I send** — nothing is mailed automatically (decided 2026-12-22: automatic
  mails as few as possible).
- Anyone but the jury organizer (and the site's admin) is refused (403), as for every
  route of the jury's office; the pool stays theirs alone.

Endpoints: `POST /api/jury/events/{event_id}/messages`,
`GET /api/jury/events/{event_id}/recipients`

Tests: `api/tests/stories/test_jury.py::TestWritingToAJury`,
`e2e/jury.spec.ts::JU-1/JU-2/JU-3/JU-4/JU-5/JU-6: the jury organizer staffs an event from the pool of judges`

## On the water

### WL-1 ○ Run races
**On ice since 2026-12-01** — SAP Sailing does the on-the-water part; nothing more is built here, its tests are skipped (`docs/decisions.md` § On ice).

As **race committee** I want to **have a simple app with which I run the races**,
so that I **work quickly and accurately on the water**.

The screen itself — which race is next, who is on which boat, start, recall, finish, the
progress through the day — is Story **WL-3**. What stays here is the part WL-3 deliberately
leaves open:

Acceptance criteria:
- It works **without network**: every tap is stored locally and reconciled when the
  connection returns, with the same "later entry wins, the overridden state is logged"
  rule as WL-2. WL-3's `localStorage` mirror of the finish order is *not* this: it survives a
  reload, not a morning without coverage.
- Usable with wet hands on a rocking boat: large areas, no fiddling (WL-3 states the sizes).

Tests: none yet

### WL-3 ◐ Start, recall and finish races from one screen
**On ice since 2026-12-01** — SAP Sailing does the on-the-water part; nothing more is built here, its tests are skipped (`docs/decisions.md` § On ice).

As **race committee** I want **one full-screen page that shows the current race and lets me
start it, recall it, abandon it or record its finish with a few large taps**,
so that **on the water I handle one race at a time and never hunt through three tables**.

Today `RaceStatus.RUNNING` and `Race.started_at` exist and are **never set**: a race goes
from `scheduled` straight to `finished` when a result is saved, and nothing in the system
knows a race is *underway*. B-5's "which race is running" and everything in L-1…L-3 read
`started_at`/`finished_at`, so this story comes first. Plan: `docs/PLAN_LIVE_IMPLEMENTATION.md`
§7 (decision 14).

Acceptance criteria:
- **A page, not a Matchday tab:** `/events/:id/race-control`, gated to the race committee
  *of that event* (see below), linked from the manage screen, the event's *Race day ›
  Race control* section in My space (Z-10, #32) and the results tab. The results tab stays
  the *correction* screen — a protest heard weeks later belongs there, not here.
- **One race on screen, the current one:** the race on the water, else the first race that
  is neither `finished` nor `abandoned` — decided by the server, which owns the transitions
  (`services/race_state.py::current_sequence`), and sent as `current_sequence` with the
  races (`GET /api/admin/events/{id}/races`); the results tab marks the same race. `null`
  once every race is done. Header names
  the race and its flight, a progress bar shows races done over the event's total. Arrows
  reach the previous race (to correct) and the next (to preview), nothing further.
- **Everything is sized by the event** — `Event.boat_count` chips, `ceil(team_count /
  boat_count)` races per flight, `flight_count` flights. A guest club's four-boat event works
  exactly like a league day; no "six" and no "48" in the code.
- **Scheduled:** the event's boats in their colours, each with the team the pairing list puts
  on it. Buttons **Start** (the gun went now), **Start sequence** — **in 10 s**, or **at
  the next full minute** at least 10 s away (tapped at 14:04:52 → 14:06:00), so the signals
  fall on the clock — and **AP** (see *Signals*).
- **The sequence is a state machine** (`web/src/lib/startSequence.ts`): idle → armed
  (its one piece of state is when the first signal is) → the start. Starting again while
  armed is the **restart**, **Abort** goes back to idle. Which flag is up, the next signal
  and the gun are derived from the clock. The armed sequence and its preparatory flag are mirrored per race
  on the device, because the card remounts on every change of the race and a phone
  reloads; a sequence whose start has passed is dropped, never fired late.
- **The screen says what to do next**, biggest: "P UP + one short sound" and the countdown
  to it; below, which flags are up and the start time.
- **The start sequence is the league's 3-2-1-0**, not RRS 26's 5-4-1-0: at 3 minutes the
  **club flag** goes up (one sound), at 2 the **preparatory flag** (one sound), at 1 the
  preparatory flag comes down (one long sound), at 0 the club flag comes down (one sound)
  and that is the start, which the screen records by itself. The screen shows which flag
  is up and counts down to the next signal.
- **AP is part of the same machine.** With no sequence running, AP goes up at the tap
  (two sounds). During a sequence it goes up 10 s after the tap, at the latest 3 s before
  the start, and not at all in the last 8 s (5 s to get the flag ready, plus 3); the
  sequence runs on until AP is up. While AP is up, the two sequence buttons are the way
  down — **AP down in 10 s** or **at the next full minute** — and AP comes down then,
  counted in like any signal (one sound), with the club flag a minute later. The screen
  hauls AP down and records the start by itself when the clock reaches them.
- **A general recall works the same way.** It puts the race back to `scheduled` with the
  **First Substitute** up (two long sounds). The screen shows it, and the sequence buttons
  become **1st Substitute down in 10 s** / **at the next full minute**: it comes down then,
  counted in, one sound, and the club flag goes up a minute later. The First Substitute is
  not a race signal on the server — the recall itself is the transition — so it lives in
  the sequence state, mirrored with it.
- **The phone sounds the signals** — before each, a ping at ten seconds to go (at the tap
  itself when the signal is ten seconds away or less, as after "in 10 s") and low beeps at
  three, two and one; then the signal's own tone, an octave higher, short or long
  as the rules count it (AP up and a recall are two, a second apart). Booked on the audio
  clock, not the page's timers, so the countdown on the screen turns with the beep. A cue
  for whoever works the real horn, not a replacement for it. Any tap on the screen
  switches the sound on (a browser plays nothing without one); a sequence restored after a
  reload shows "tap to turn the sound on" until then. A speaker button mutes it, the choice
  stays on the device, and "Test sound" plays a shortened count-in to check the volume.
- **Running:** elapsed clock; one chip per boat as a finish pad — tap in finish order, tap
  again to undo; codes (OCS, DNF, DSQ, RDG …) one tap below. Buttons **X** (individual
  recall), **General recall** (First Substitute, back to `scheduled`), **Abandon → resail**
  (N, the same reset), **Abandon → no resail** (`abandoned`, scores nothing), **Shorten**
  (S), **Finish** — enabled once every boat has a position or a code.
- **Signals are what the committee actually does on the water, so the screen speaks in
  flags.** Two kinds, deliberately kept apart:
  - **Transitions** are signals that change the race's status and are the endpoints above:
    First Substitute is the recall, N is the abandonment (with or without resail), the gun
    is the start. Nothing new.
  - **Displayed signals** stay hoisted for a while and mean something to the boats and to
    the spectators (B-5's running-race view shows them): **AP** (postponed — cancels a
    running start sequence, the race stays `scheduled`; hauling it down means the warning
    signal follows one minute later, which the screen counts), **X** (individual recall,
    with the boats over the line), **S** (shortened course, the finish is at the next mark).
    The one currently displayed is stored on the race (`Race.signal`, nullable) and cleared
    when hauled down — a flag on the mast is state, its hoist is an audit row like every
    other action here. `POST …/races/{race_id}/signal` with `{signal: "AP" | "X" | "S" |
    null}`; AP is allowed only while `scheduled`, X and S only while `running`.
  - **The preparatory flag decides the penalty.** The start sequence asks for it once —
    **P** (default), **I**, **Z**, **U**, **black** — and stores it (`Race.preparatory`).
    Tapping a boat under **X** gives it the code that flag prescribes: `OCS` under P and I
    (the boat may return and start correctly, and the committee then clears the code with
    one tap), `ZFP` under Z, `UFD` under U, `BFD` under black — codes that stay. `UFD` and
    `BFD` are not in `ResultCode` today and are added here, scored like `OCS` (RRS A5.2:
    starters + 1, discardable unless the sailing instructions say otherwise). An OCS mark
    is nothing but a result code recorded early, so the finish pad already knows how to
    show, change and clear it; no second per-boat state is invented.
  - **AP over A**, **N over A** (no more racing today) and **AP over H**, **N over H** (back
    to the harbour) are not race signals but the day's: they map to VA-10's finish or to
    plain postponement, and the screen offers them where the event's own transitions are.
- **Finished:** the result, read-only, then the next race slides in; **Correct** leads to
  that row in the results tab.
- **Races run strictly one at a time.** Starting a race while another is `running` is
  refused with `race-already-running`; recalling or abandoning a race that is not running
  with `race-not-running`; anything while the event is not `live` with `event-not-live`.
  The event's own gate is reused: a `planned` event shows one button, **Start matchday**
  (the existing `POST …/start`, VA-8 readiness applies); `final` or `cancelled` shows the
  state and a link to VA-10's reopen. The page invents no state of its own.
- **One service owns the transitions.** `app/services/race_state.py` implements start,
  recall, abandon (both kinds) and finish — and the result PUT goes through it too. Until
  now `put_race_result` set `finished` with no check at all, and neither the standings
  service nor the scoring reads `Race.status`: a race is scored the moment its entries carry
  codes, whatever its status says. Left as is, this state machine would be advisory — race
  18 finished from the results tab while race 17 runs, an abandoned race still scoring. So:
  the PUT refuses to finish a race while another one is running, and refuses an `abandoned`
  race; **recall and abandon clear the race's entries** (code, position, redress) before
  recomputing, which is what makes "scores nothing" true; a `finished` race stays editable
  forever, which is the protest case.
- **A recalled first race leaves the event frozen.** The configuration freeze (VA-8) counts
  races no longer `scheduled` and recorded codes — both of which a general recall of race 1
  undoes, un-freezing the event with the fleet on the water. Every transition writes an
  `AuditLog` row anyway; the freeze predicate counts those too, so a race that has started
  *once* keeps the event frozen.
- **Start** sets `started_at` and stamps the race with the event's active course if one is
  laid (L-2); **Finish** sets `finished_at`; recall clears `started_at`. Every transition is
  idempotent (a second tap in a rocking boat is not an error) and publishes on the live
  stream (B-5).
- **Wet hands:** chips at least 64 px, no dropdowns on the main path. The finish order is
  mirrored to `localStorage` per race so a reload or a dropped connection does not lose the
  taps — not WL-1's offline sync, but it removes the likeliest way to lose a race.
- **The committee's tools appear on the events I run, and only there.** The race-control
  page, the results tab and the live view's course controls are offered by what the server
  answers for *this* event — `GET /api/events/{id}/access` (`record_results`, `control`,
  `manage`), computed with the permission model — never by a summary role. A race officer
  appointed for one event used to see the controls on every event (and get a 403 on
  saving), while one appointed through the event's series or host club never saw them.
  A guest gets all `false`; the answer is a separate request so the public event detail
  stays the same for everyone and can be cached as such.
- The tap-to-finish chips leave `RaceResultRow` for a shared `FinishOrderPad` component, so
  the results tab and this page cannot drift apart.

Endpoints: `POST /api/admin/events/{event_id}/races/{race_id}/start`, `…/recall`,
`…/abandon?resail=`, `…/signal`; finish is the existing `PUT …/result`.

What's done: the state machine (`app/services/race_state.py`) with the guarded PUT, the
cleared entries, the audit-row freeze, `started_at`/`finished_at`, `Race.signal` and
`Race.preparatory`, `UFD`/`BFD`; the page `/events/:id/race-control` with the start
sequence, the signals, the two-tap abandon, the finish pad kept on the device until
"Finish", and the codes below it; `FinishOrderPad`/`useFinishOrder` shared with the results
tab. Still open: `Race.course_id` (there is no `Course` table until L-2), the detected
finish order as a suggestion (L-2), and the day's signals AP/N over A or H, which map to
VA-10 and are reached from the manage screen for now.
**The screen is removed** (2027-01, on ice): the page `/events/:id/race-control`, its start
sequence and finish pad, and their browser tests are gone from the frontend; the results
tab keeps `useFinishOrder` and `FinishChip` (`components/FinishChip.tsx`).

Tests: `api/tests/stories/test_race_control.py`,
`api/tests/stories/test_event_access.py`,
`api/tests/unit/test_scoring.py::test_non_finishers_score_starters_plus_one`

## Results

### WL-2 ◐ Enter and edit results easily
As **race committee** I want to **enter and correct results easily**,
so that **a mis-entry is not a disaster**.

Acceptance criteria:
- Finish line is recorded by tapping in order, not by typing position numbers.
- Penalty codes (DNF, DSQ, OCS, ZFP, RDG …) are readily accessible.
- Every entry can be undone and changed later.
- **A boat with no result yet is a normal state, not an error.** A race begins with six of
  them and is entered one boat at a time, so "no result recorded" has to be something the
  screen can *send*, not merely something it starts out with. `code: null` for a boat
  clears that boat's result — code, position and redress alike — and undoing a tap uses
  exactly that. Without it, the screen had to report a boat whose position had not been
  typed yet as `FINISHED` with no position, which the endpoint correctly refused: a red
  "Enter a finish position for boat 4" appeared under the race on the way to every
  hand-entered result and cleared itself a keystroke later. The refusal itself stays — it
  still catches a *code* that needs a position arriving without one.
- A correction overrides import from foreign systems, never the other way.
- With simultaneous changes on two devices, the later entry wins; the overridden status is
  not lost but logged and displayed.

Open: full offline capture is Story WL-1 (offline sync) territory and stays open here. The
overridden state on a stale-`version` submission is written to `AuditLog`
(`app/services/standings.py`) but not yet surfaced anywhere in the UI — displaying that history
remains open.
What's done: `PUT /api/admin/events/{event_id}/races/{race_id}/result` records
`code`/`finish_position`/`redress_points` per boat (`admin`, `race_officer`), rejects an
invalid ranking (two boats claiming the same place), and recomputes points/standings
immediately, so a protest decision is a one-row correction, never a data migration. With a
stale `version`, the later submission still wins (a rocking boat is no place for a hard
conflict error), but the state it replaces is written to `AuditLog` first, not silently
dropped. Two submissions at the same moment are written one after the other (the event's
row is held while one is written, REVIEW_2026-11 2.7): the second sees the first, logs what
it replaced, and the race's version counts both. The results-entry tab (`RaceResultRow` in `web/src/pages/league/act/Results.tsx`) now makes the
finish line the primary, fast path: tapping a boat's colored chip in finish order assigns it
`FINISHED` + the next unused position (a normal 6-boat race is 6 taps), the chip shows the
assigned rank as a badge, tapping again undoes just that boat, and a "reset race" action clears
all taps at once. The existing per-boat code `<select>` and manual position/redress `<input>`s
stay available underneath for the exceptions (DNF, DSQ, OCS, RDG, …) and always reflect the same
component state as the tap flow, so the two can never drift apart. Every result code now carries
a tooltip spelling out its exact point consequence (from `api/app/scoring/low_point.py`), and
picking `RDG` prefills the redress points with a suggested RRS A10 average of the team's other
scored races in the event — clearly labelled as a suggestion, never enforced. Duplicate finish
positions from the manual inputs (tap-assignment cannot produce one by construction) are flagged
in the UI and block Save immediately, ahead of the existing
`/errors/race-result-duplicate-position` server-side check.

Tests: `api/tests/stories/test_result_entry.py::TestEnteringResults`,
`api/tests/unit/test_results.py`

### WL-4 ◐ Penalty points for a team on a matchday
As **race committee** I want to **give a team penalty points for the matchday as a
whole**, so that **a penalty that belongs to no single race — a late crew list, a missed
briefing, damage to a boat — still counts**.

SAP Sailing calls these **carried points**: points a team starts the matchday with, before
its first race. The DSBL used them in 2023 (3 points each for four teams in Berlin).

Acceptance criteria:
- **Once per matchday, on the team's entry in the event** — not per race, and not in the
  series: a team's penalty in Berlin is no penalty in Kiel.
- **Added once, never discarded:** the team's total and net for the matchday each grow by
  exactly that amount, whatever discards apply to its races. It is raw data like a
  finish position — the points stay derived (`compute_event`), and the series table
  follows from the matchday's.
- A reason can be noted with it. Setting it again replaces it; removing it is setting it
  to nothing. Every change is written to `AuditLog`.
- Who may: whoever may enter results for the event (`race_officer` on it, its series, its
  host club or the site). A closed (`final`) event still takes it, like a protest
  decision — closing freezes nothing.
- The matchday table shows the penalty next to the team, so a total that is not the sum
  of its races explains itself.
- The SAP import (Story A-14) brings it in from `carriedPoints`; a penalty set here wins
  over the import.

Endpoint: `PUT /api/admin/events/{event_id}/teams/{team_id}/penalty`. Entered in
`web/src/pages/league/act/Results.tsx`, the results tab (*Penalty points for the matchday*, below the
races); the standings show "incl. 3 penalty" with the reason as its tooltip.

Open: no browser test covers the entry form yet.

Tests: `api/tests/stories/test_result_entry.py::TestMatchdayPenalty`,
`api/tests/unit/test_scoring.py::test_a_matchday_penalty_counts_once_and_is_never_discarded`

### WL-5 ● The race committee scores in SAP Sailing, the site follows
As **race committee** of an event scored on SAP Sailing (VA-14) I want to **enter results,
penalties and protest decisions in SAP Sailing alone**, so that **there is one source of
results on the day, and the site, its tables and its live pages follow by themselves**.

Acceptance criteria:
- **While the event is live, the site asks SAP every 10–30 s** for the leaderboard and
  takes what changed: finish position, code (DNF, OCS, …), redress, and the team's
  carried points (WL-4) — **raw data only**. The points are derived here as for every
  event (`compute_event`), and SAP's net points are compared with ours; a difference is
  shown to whoever runs the event — its race officers and organizers, and the league
  office — on its *Scoring* and race day's *Results*, team by team, until the two agree
  again; never silently taken, and it blocks nothing, closing the day included
  (corrected 2026-12-03: "reported to" named no place; journey J-10's open question).
- **Every open page follows** through the live stream (B-5), published after the commit.
- **SAP is the source for this event**: entering or changing a result here is refused
  (`event-scored-on-sap`), the result screens say where results are entered and link to
  the leaderboard. A protest decision weeks later is made in SAP too, and the site takes
  it on its next ask — for a `final` event a race officer asks for it once.
- **SAP unreachable:** the site keeps the last results it took and says since when
  ("results as of 14:32") — never an empty table, never stale data passed off as current.
- One asker per event on the server, never one per visitor against SAP.
- The event's status still changes only through its transitions (VA-8, VA-10) — closing
  the day is a declaration here, whatever SAP shows.

What is built: `POST /api/events/{id}/sap/results` (the event's race officers and
organizers) takes the results now; while the event is live the server does it every
`SBL_SAP_POLL_SECONDS` (`app/services/sap_scoring.py`), and every open page follows. A
sent event's results land on the teams, boats and races of our draw through the links the
send stored, and on an event scored on SAP a result changed there replaces ours. Result
entry, the matchday penalty, the race start, recall, abandon, race signals and the start
sequence answer
`event-scored-on-sap` (409, with the leaderboard); results are entered in SAP's Race
Manager app, and the site's race-control screen and result entry are not offered there
(VA-14). *Set up › Scoring* fetches the results on request, links SAP's leaderboard, says
when the results were last taken and lists where SAP's net points are not ours
(`EventOut.sap_differences`, kept by every fetch). While SAP fails or is three rounds
behind, the act's results say "may be behind: last updated at 14:32" (`sap_stale`).

Tests: `api/tests/stories/test_sap_send.py::TestBothDirections`,
`api/tests/stories/test_sap_send.py::TestTheLivePoll`,
`api/tests/stories/test_sap_fake.py::TestTheFakeAgreesWithSap::test_a_difference_in_points_stays_on_the_event_until_it_is_gone`,
`api/tests/stories/test_journey_sap_scored.py::TestAMatchdayScoredOnSap`,
`api/tests/stories/test_scoring_backend.py::TestTheEventChoosesItsScoring`,
`e2e/sap-scoring.spec.ts`,
`e2e/journey-sap-scored.spec.ts::J-10: a matchday scored live on SAP Sailing`
