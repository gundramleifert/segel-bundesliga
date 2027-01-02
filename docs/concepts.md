# Terms and Concepts

What words in this project mean. Anyone who changes something here changes the model —
which is why the reasoning is included each time.

---

## Series

**A set of events that are scored together.**
Examples: "1. German Sailing Bundesliga 2026", "Juniors 2026", "Sailing Champions League 2026".

The name includes the **year**. A series *is* a competition for one year — there is no
separate "season" anymore. The earlier separation into *league* and *season* was redundant:
it always meant a league for one year anyway, and clubs had to be assigned anew each year.
Two concepts became one.

- Model: `Series` (`api/app/models/competition.py`)
- Fields: `name` ("DSBL 2026"), `short_name`, `year`, `level`, `scoring`
- `year` serves for sorting and finding the current year, not for naming.

**The current year** is the youngest one that is *not in the future* — deliberately not
simply the highest. "DSBL 2027" is created in 2026 so clubs can be assigned; it must not
switch the public page to a year in which no one has registered yet
(`api/app/services/series.py`).

---

## Team — Also the Assignment

**A club's entry into a competition.** Model: `Team`.

There is no separate assignment table: a club entering *is* the team. It is attached to a
**series**, to an **event**, or to both:

| `series_id` | `event_id` | Meaning |
|---|---|---|
| set | empty | **Registration for the series.** Squad is attached to this; public visibility depends on it. |
| set | set | **Entry to a matchday.** Pairing list, results, and crew are attached to this. |
| empty | set | **Entry to a standalone event** without a series. |
| empty | empty | forbidden — a team without a competition does not exist. |

The principle behind this: **The pairing list is attached to the event, and so are the teams
in it.** Drawing and scoring happen among those who enter *this* event — not all who are
registered for the series.

Anyone who enters a matchday is thereby **also registered for the series**: the row carries
both identifiers, and without series registration the endpoint does not accept the entry.
The reverse does not apply — being registered for the series does not mean entering every
matchday.

This leads naturally to:

- A club can enter **multiple series** at the same time (first division, juniors, SCL).
- An assignment to "DSBL 2026" does **not** apply to "DSBL 2027" — the year is in the series.

**A club appears publicly only when assigned to at least one active series.** Creating it
requires only its name; it becomes visible through assignment. What counts is the **series
registration**, not entry to an individual matchday.

Which data hangs at which level:

| Data | Level |
|---|---|
| `RaceEntry` (pairing and result), `EventCrew` (crew), race scoring | **Entry** |
| `TeamMembership` (squad), series standings, public club list | **Series registration** |

The series standings table translates between the two via the club.

### Two Ways to Participate

`Team.status` distinguishes how an entry came about and where it stands:

| Status | Meaning |
|---|---|
| `requested` | The club has applied. Does not count anywhere. |
| `accepted` | Participant. Publicly visible, in scoring, eligible for crew selection. |
| `rejected` | Rejected, with reason. A new attempt is possible. |

Administration can **assign directly** (then immediately `accepted`) or **accept an
application**. Both end in the same row — there is no second source of truth. An entry
under which racing has already occurred cannot be revoked.

**Consent is unilateral — and intentionally so.** The administration runs the competition;
it assigns a club without asking. Only the opposite direction — the club applying — requires
consent. Club **membership** is simpler still: the club's admin adds a person, and only a
person already in another club must agree (see below).

**Only club leadership can register.** An ordinary member cannot register a club, nor can
the race committee.

---

## Event and Act

An **event** is a date with races. It belongs to a series — or to none. There is no second
kind of event; "without series" is not a separate concept, just an empty field.

| | Series set | Example |
|---|---|---|
| **Matchday of a series** | yes, with `matchday` | "Matchday 2, Kiel" of DSBL 2026 |
| **Standalone event** | no | Cup, training weekend, invitational regatta |

Without a series, it appears in the calendar but does **not** flow into series scoring.
`series_id` and `matchday` are therefore optional.

**A series only bundles events together** — it means nothing more. In particular, it can
have **more clubs and sailors than any single one of its events**: anyone who does not enter
a matchday still belongs to the series and receives a substitute score there.

Series and event each have a **time period** (`starts_on`, `ends_on`). A fixed deadline
structure is deliberately not in place yet.

**The matchday number belongs to the event**, not to the series (`Event.matchday`).

Other fields on the event because they can vary per event:
`team_count`, `boat_count`, `flight_count` (yielding `races_per_flight = ceil(team/boat)`)
and `crew_size` — the standard scope for crew selection, a guideline, not a limit.

**Host club and venue are different:** `host_club_id` is the club hosting the event,
`venue_id` is the venue. The latter is optional — often not set at creation time.

**Boats belong to the event, not to the draw.** `Boat` is attached to the event and carries
a number, **color**, and **name** — the same boats sit at the dock regardless of how many
times the list is redraw. A new pairing list exchanges the assignment, not the boats.

---

## Squad and Crew

Two levels that must not be confused:

| | Model | Scope | Story |
|---|---|---|---|
| **Squad** of a series | `TeamMembership` | X sailors (typically: 10) | V-1 |
| **Crew** of a matchday | `EventCrew` | those who sail there (typically: 4) | V-2 |

**Only those in the squad can be selected for crew.** This is checked by `api/app/routers/crew.py`,
not by the interface. The **number is flexible** — illness, late additions, and different
formats would not work otherwise.

### One Sailor, Multiple Clubs — But Once Per Competition

**A sailor can race for multiple clubs.** For one in the first division, for another in
the juniors — this happens and is not an exception.

**Within a series or an event, however, they appear only once.** Otherwise they would
race against themselves.

| Level | Rule | Enforced by |
|---|---|---|
| Club | any number | no restriction |
| Series | at most one squad | check when registering (Story V-1) |
| Event | at most one crew | `UniqueConstraint(event_id, sailor_id)` |

At the event level, the database enforces the rule itself. At the series level it cannot be
expressed as a foreign key — `TeamMembership` knows only the team; the series is one level
up. The endpoint must check when the squad is registered; a test maintains the invariant.

---

## Person, Account and Club Membership

A member and a sailor are one record (#40): a human exists once, has an account, and may
be in several clubs.

**`Person`** — a human, once in the instance: name, date of birth, federation id, the
profile switch (S-4). What squads, crews, waivers, results and guardians point at; there
is no separate "member" record. Public page `/people/:id`.

**The account link** — `Person.user_id`, **required** and unique (#52): every person has
an account and every account exactly one person, made together (`people.new_person`); an
account made by a club is unverified until a code or the club's invitation proves its
address. **The address is the account's, one column** (`User.email`; `Person.email` reads
it, in Python and SQL — review 5.1): no second copy to drift.

**`ClubMembership`** — person · club · status, the one answer to "who is in this club"
and "who sails for it":

| Status | Means | Leaves it |
|---|---|---|
| `active` | a member — the club's organizers manage them (`manager from club`) | they leave, or the club's admin removes them |
| `invited` | the club asked; the person has not answered | they accept (→ `active`) or decline (deleted) |
| `requested` | the person asked; the club has not answered | the club's admin accepts or declines |

Only `active` counts — for the roster, the squad, `check(user, member, club)` and the
person's `manager`. The `member` tuple is written **only by the membership**
(`participation.activate` / `end`): an active row and its tuple come and go together.

**Joining:**

| Who joins | How |
|---|---|
| a new person | the club's admin creates them — a member at once (V-4) |
| a person in no club | the club's admin adds them by address — a member at once (Z-5): the club knows who is in it |
| a person already in another club | **consent, either way round** (V-15): the club's admin invites (`invited`, accepted in *Me › My clubs*), or the person asks (`requested`, accepted by the club's admin) — a second club's organizers then see and change their birth date, guardians and documents |
| a person in another club whose account cannot sign in | the league office only — nobody could accept |

Declining an invitation or a request deletes the row; both are to-dos
(`membership_invited` on *Me*, `membership_requested` on the club's *People*).

**Roles stay tuples on accounts** (`admin`, `manager`, `treasurer` on a club, and every
series, event and site relation): a role is exercised by signing in. A member needs no
role; a club's `admin` and `manager` are always its active members (`docs/decisions.md`).

**Club › People** is one list of everyone with a membership, narrowed on the server
(`ClubPersonFilter`: search, role, account, minor, no date of birth, in a squad, status, invitation); a
plain member sees a read-only roster of the active members (V-10).

Not to be confused with `Team`: membership says who is **in** the club; `Team` says where
the **club competes**. A person can be in multiple clubs — the limit "once" applies only
per series and event.

## Pairing Catalog

A pairing list depends on only three numbers: **Teams, boats, flights**. Which club sits
at start position 7 is decided only by the assignment at publication.

Therefore it is **calculated once and stored** (`api/app/pairing/schedules/`), not newly
for each event — optimization takes minutes, lookup takes milliseconds. **Exactly one file
per configuration** is stored: the `out.yml` from the Java tool. It carries all the
information, and the configuration is read from its contents, not from the filename.

A **seed value** shuffles the start positions. This does not change quality: boat
distribution, matchups, and boat changes depend on the structure of the list, not on names.
The same seed yields the same draw — reproducible if disputed.

---

## Scoring

One direction, no paths back:

```
RaceEntry (raw data)  ->  app.scoring  ->  points, daily standings, series table (computed)
```

**The authoritative source is the raw data** on `RaceEntry`: `code` (FINISHED, DNF, DSQ,
RDG …), `finish_position`, `redress_points`. Points are **computed on every read and never
stored** (since 2026-11-12) — a stored copy is one a forgotten recompute leaves wrong. A
protest decision changes one row of raw data; it never becomes a data migration.

### Race Scoring

Low-point per World Sailing RRS Appendix A: finish position = points, lower is better.
Non-scoring codes count number of starters + 1, percentage penalties add a surcharge,
a tie is broken by places sailed — more firsts, then seconds, …, finally the last race (A8.2);
a redress or penalty is no place. Discards and percentage depend on `Series.scoring`, not hardcoded.

### Series Scoring — And the Missing Clubs

The series standings table **adds the placements from matchdays**; lower is better.

**Anyone who misses a matchday receives number of starters + 1 for that matchday.** If a
club competes in matchday 1 but not matchday 2, the substitute score counts for matchday 2.
The reason is the same as for a race not sailed: **not competing must never be better than
competing and finishing last.**

Calculated in `api/app/services/standings.py::compute_series`. Each row says how
many matchdays a team competed in and for how many it received substitute scores —
otherwise a score could not be explained. Ties: the better result in the latest act, then
the one before, in sailing order; a tie nothing breaks is shared.

---

## Identity and Rights

**Identity** comes from Google, Microsoft (checking the ID token against the provider's
keys), a one-time code by email, or a password (Story Z-9). Linked via verified email
address, so all paths lead to the same account; each is an `Identity` row. Passwords were
long ruled out and were added on 2026-10-05 because not every sailor has a Google or
Microsoft account and a code on every sign-in is slow on a pontoon. The hash (Argon2id)
lives in `PasswordCredential`, apart from `Identity`, so nothing that lists a person's
identities can carry it; the one-time code doubles as the reset.

**Permissions are relation tuples** (Story Z-2): ``user:relation:object`` — this person
is `manager` of club A, `race_officer` of event C, `admin` of the site. The model is
written in OpenFGA's DSL in `app/models/auth.py` and interpreted there; there is no
authorization server. `admin` of an object is everything within it, its people included;
`manager` is the organizer of a club, a series or an event (on a club: who sails, while
the admin decides who is in); `race_officer` the race committee; `jury` the protest
committee; `editor` the league office's editorial on the site. Containers rewrite
downwards — a series' people are its events', the host club's are its events'. Rechecked with every request so a deleted tuple
takes immediate effect; the check is `User.can(relation, on=object)`. The "roles" the
navigation shows are a derived summary of the tuples, never a permission.

**Guest or logged in:** The public page serves both. `optional_user` returns `User | None`;
an expired token does not make the page unusable, just makes the caller a guest.

**Public personal data is name and role — nothing else.** No email, no birth year on club or
sailor pages. Names appear on every results list anyway.

---

## Addressing

**Routes address via primary key** — short, familiar integers, not UUIDs. The `slug` remains
in responses and serves for display and search, not as an address.

---

## Errors — one machine-readable type, translated by the client

Error responses are [RFC 9457](https://www.rfc-editor.org/rfc/rfc9457) *Problem Details*
(`application/problem+json`). The **contract is the `type`** — a stable URI reference like
`/errors/guardian-confirmation-needed`. The client maps the last segment (the *code*) to
its own wording, in its own language. The backend never ships the localized sentence as
the contract.

```json
{
  "type": "/errors/waiver-already-confirmed",
  "title": "This sailor has already confirmed the current waiver version.",
  "status": 409,
  "detail": "…",                     // optional English elaboration, for logs and curl
  "instance": "/api/series/3/waiver",
  "required_version": 2               // extension members: extra facts for the client
}
```

**Backend** (`api/app/problems.py`): a router raises `Problem(status, code, title, **extra)`
— never a sentence from the backend's catalogs (`app/i18n.py`) for a typed error. `title` is a fixed English summary
of the *type* (a fallback, and useful in logs); extension members carry the specifics.
No router or guard raises a plain `HTTPException` — ruff's banned-api rule
(`TID251` in `api/pyproject.toml`) refuses the import outside `app/main.py`. A load by id
is `app/services/lookup.get_or_404` (`<model>-not-found`); the guards in `app/auth.py`
answer `not-signed-in`, `session-expired`, `token-invalid`, `account-inactive` (401) and
`forbidden` (403, with the relations that would have passed as `required`). What the
framework itself raises — an unknown route, a wrong method — and request-validation
failures are still `problem+json`, with a generic `type` (`/errors/http-404`,
`/errors/validation`). The OpenAPI document declares these responses on every operation
as `ProblemDetails` (`app.problems.declare_problems`). The waiver router
(`app/routers/waivers.py`) is the worked example.

**Frontend** (`web/src/api/problems.ts`): `describeProblem()` turns a problem into a
message via the `errors` i18n namespace — `errors:<code>`, with the extension members
passed as interpolation values (`"… version {required_version} …"`), falling back to
`title` then `errors:unknown`. `ApiError` carries `.code` and `.problem` so a component
can branch on the code or re-translate on a language switch.

Adding a language is then a frontend-only change: `en/errors.json` and `de/errors.json`
hold every code, and no backend string needs touching.
