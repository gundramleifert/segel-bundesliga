# Treasurer

Part of the [user stories](README.md); the format, the status marks and the
identifier rule are explained there.

Race officers, jury, umpires and helpers travel to an event, and **the club hosting it pays
their costs** (decision of 2026-10-04). A club also pays back what its own members spend
for it — a trip to a meeting, a new set of sail numbers. So a claim is filed against an
**event** or a **club**, and the one who settles it is that event's or club's
**treasurer** (decision of 2026-10-07; until 2026-10-26 a club's manager settled too, and
until 2027-01-01 an event's own manager — REVIEW_2026-11 1.2). A club's manager is its team manager, who runs squads and
crews, not the club's purse; a small club without a treasurer names one — its admin, who
holds every relation on the club, still settles meanwhile. The plan these stories follow is `docs/PLAN_DATA_MODEL.md`.

## Who holds the money

### F-1 ● The event's treasurer is a tuple, and the host club's treasurer is it for every event the club hosts
As the **treasurer of a club** I want to **see and decide the expense claims of every event
my club hosts, and no other money**, so that **the club pays what it owes and nobody else
reads its books**.

`treasurer` is a relation of the authorization model (Story Z-2), on two object types:

```
type club
  relations
    define treasurer: [user] or admin

type event
  relations
    define treasurer: [user] or admin or treasurer from host_club
```

Acceptance criteria:
- A club's admin names the club's treasurer like any other relation on the club: one
  tuple, written and deleted one at a time. The club's admin is its treasurer too.
- **The host club's treasurer is the treasurer of every event the club hosts** — the
  host club pays for a series' event too, though its admin organizes only its own events.
- A treasurer can be named for **one event only** (`user:treasurer:event:<id>`): they are
  treasurer there and nowhere else, and in particular **not** of the host club.
- **Another club's treasurer is nothing on this event.** Hosting decides, not holding the
  relation somewhere.
- An event without a host club has a treasurer only through its own tuples and its
  admins.
- `treasurer` exists on neither a series nor the site: neither pays. Writing one there
  is refused (`tuple-relation-invalid`). A series' or the site's admin reaches it through
  "admin is everything within" — open question Q1 of the plan.
- Holding `treasurer` anywhere shows up as the summary role `treasurer` (Story Z-2,
  "Summary roles").

Tests: `api/tests/stories/test_treasurer.py::TestTreasurerRelation`

## Expense claims

### F-2 ● File an expense claim for an event or for my club
As a **race officer, jury member, umpire or helper** I want to **claim my travel,
accommodation and meal costs for an event I worked at**, and as a **club member** what I
spent for my club, so that **the event's host club, or my club, pays them back**.

Acceptance criteria:
- A claim belongs to exactly one event **or** exactly one club — never both, never
  neither; the database refuses either.
- **On an event:** the payer is its host club, recorded at submission. An event without
  a host club takes no claim (`event-has-no-host-club`). Only someone holding
  `race_officer`, `jury`, `manager` or `helper` **directly** on the event, or
  `race_officer`, `jury` or `manager` directly on its series, may file (the club's policy
  names the eligible relations). A relation inherited from the site does not entitle
  anyone to travel costs.
- **On a club:** the payer is the club. Any **member** of the club may file
  (`user:member:club`); the club's treasurer decides whether it was justified.
- Anyone else is refused (`claim-not-eligible`). The account page offers the events and
  clubs one may claim on (`GET /api/me/claim-targets`), and nothing else.
- **Why not, said in words** (2026-10-21): someone who works at an event but cannot claim
  on it is told so, naming what they are and where — *"You are on the jury at Act 3
  Friedrichshafen, but it has no host club yet — the host club pays the claims. Ask its
  organizer to set one."*, or, when the host club's rules do not pay that work, *"…but
  its host club does not pay for that"*. Never "you need a role": a jury member who reads
  that while holding one stops trusting the page. The server says which events and why
  (`unavailable` beside `targets`), the page words it.
- Items: car (km × the paying club's rate, frozen at submission), public transport,
  accommodation, per-diem, meals, other. Amounts in whole cents, entered and shown in the
  reader's language ("12,50 €" / "€12.50"; a comma or a point is read either way).
- **Each item has a date, or a range of dates** (decided 2026-10-24): a hotel is three
  nights, a per-diem a weekend — `incurred_on` and, for a range, `incurred_until`.
- `draft` → `submitted`. Submitting needs at least one item and a saved bank account
  (Story S-6, `bank-account-missing`); the account holder and IBAN are **copied onto the
  claim** then, so a payout goes where the claimant said at the time.
- **The claimant edits a claim until it is approved** (decided 2026-10-24): a draft, a
  submitted one and a rejected one — its title, its items (added, changed, removed) and
  its receipts. Changing a submitted or a rejected claim makes it a **draft** again, to
  be submitted again: the manager or treasurer never decides a claim that is changing
  under them. **Only an approved claim is frozen** (and a withdrawn one). The claimant can
  withdraw until it is approved. Until 2026-10-24 a submitted claim was frozen, and only a
  *returned* one editable.
- **Who is to act is told** (decided 2026-10-24): a submitted claim waits on the manager's
  or treasurer's card in "My space" (`claims`, Story F-6); a rejected one on the
  claimant's, with the decider's message (`claim_rejected`), until they change it or
  withdraw it. Resubmitted, it waits on the decider again.
- **A claim submitted once is withdrawn, never deleted** — even after a change made it a
  draft again: a decider has seen it and its audit trail stays with it. Only a draft never
  submitted is deleted (`claim-was-submitted` otherwise), and both ask once more before
  they act. Such a reopened draft stays out of the club's yearly books until it is
  submitted again, and an account deleted with one open withdraws it.

Tests: `api/tests/stories/test_expenses.py::TestClaimTotals`,
`api/tests/stories/test_expenses.py::TestTheDatabaseKeepsTheBooksStraight`,
`api/tests/stories/test_reimbursements.py::TestFilingAClaim`,
`e2e/my-space.spec.ts::F-2: the people who work an event claim their costs on it`,
`e2e/my-space.spec.ts::F-2/F-3/F-5: a claim goes round — filed, rejected with a message, corrected, approved`

### F-3 ● The manager or the treasurer approves or rejects a claim
As the **manager or treasurer of the event or club a claim is filed against** I want to
**check each claim and decide it**, so that **only justified costs are paid**.

Acceptance criteria:
- **Who decides:** the model's `treasurer`, asked once (`authz.check`) — on an event, its
  treasurer (Story F-1, the host club's included, and its admins); on a club, its
  treasurer (and its admin, who is one by the model). **No manager decides**: an event's
  own `manager` sets it up and is named its `treasurer` too where it holds the money
  (until 2027-01-01 a direct `manager` tuple decided as well, a second rule beside the
  model, REVIEW_2026-11 1.2). A club's `manager` — the team manager — decides
  neither the club's claims nor those of the events it hosts (decided 2026-10-26; the
  team manager of ASVW saw *Decide claims*, *Payment runs* and *Bank account*). A series' manager and
  the site's race committee are managers of events by the model's rewrite (until
  2026-10-24 the site's editor was too), but **not** of their money.
- **Approve, or reject with a message** (decided 2026-10-24). The decider changes no
  amount: a wrong price is rejected, saying why, and the claimant corrects it and
  submits again. Until 2026-10-24 the decider could lower single items and *return* a
  claim beside rejecting it; a rejected claim is now what a returned one was — the
  claimant's to change. Only a `submitted` claim is decided.
- Approving re-checks the receipts the paying club requires (`expense-document-missing`)
  — the claim may have changed since it was first submitted.
- **Nobody decides their own claim**, whatever relations they hold
  (`claim-own-decision`).
- Every transition is in the audit log with who and when.

Tests: `api/tests/stories/test_reimbursements.py::TestDecidingAClaim`,
`e2e/my-space.spec.ts::F-2/F-3/F-5: a claim goes round — filed, rejected with a message, corrected, approved`

### F-4 ● The manager or treasurer pays and exports
As the **manager or treasurer** I want to **mark approved claims as paid and export them**,
so that **the club's bookkeeping gets one list with payee, IBAN, amount and reference**.

Acceptance criteria:
- A payment is its own record (`issued` → `settled`, or `failed`), not a status of the
  claim: a transfer that bounces after approval must not reopen the approval
  (`docs/PLAN_DATA_MODEL.md` §2.5).
- One payment settles any number of claims of one payee for one paying club. **A claim is
  paid whole, never in parts** (decided 2026-11-11: partial payments were never used).
- **A claim has at most one live payment, and the database says so** (review 1.1): a
  partial unique index on `payment_claim(claim_id) WHERE active` refuses a second one
  whichever screen, run or double click asks (`claim-already-paid`).
- **Decided money is frozen** (review 1.4): the approved total is stored at approval, a
  payment's amount at its issue, a run's SEPA file when it is made.
- Whether a claim is paid (`unpaid`, `in_payment`, `paid`) is computed from its live
  payment, never stored. A failed payment is kept as it is and stops counting; a new
  payment is made.
- Whoever issues a payment is recorded, and is never the payee.
- **"Mark as paid"** is the short way for the transfer the decider has just made in their
  own online banking: one settled payment over the approved total, to the IBAN copied
  onto it, with the date and an optional reference — or, after a GiroCode (F-8), that
  code's transfer confirmed.
- **"Not paid" takes a payment made outside a run back** (review 1.3): a "Mark as paid"
  pressed by mistake, a GiroCode nobody transferred. The payment is kept as `failed` with
  the reason, audited, and the claim is open again. A run's payment comes back through
  the run (`payment-in-run`, Story F-7).

Done: all of it. Open: taking back a hand payment from anywhere but the pending list —
a claim already marked paid leaves that list.

Tests: `api/tests/stories/test_expenses.py::TestPaymentState`,
`api/tests/stories/test_expenses.py::TestTheDatabaseKeepsTheBooksStraight::test_a_claim_has_one_live_payment_at_most`,
`api/tests/stories/test_reimbursements.py::TestPayingAClaim`,
`api/tests/stories/test_payment_runs.py::TestSettlingARun`,
`api/tests/stories/test_payment_runs.py::TestPaidOnce`,
`api/tests/stories/test_payment_runs.py::TestFrozenMoney`

### F-5 ● Upload documents to a claim, readable only by the claimant and whoever decides it
As a **claimant** I want to **attach receipts, invoices and tickets to my claim**, so that
**the manager or treasurer can check what I paid**.

Acceptance criteria:
- Any number of documents per claim, each optionally tied to one item — **each item has
  its own upload** (decided 2026-10-24), and a receipt that covers several items (a
  hotel invoice) goes on the claim.
- Uploaded and deleted while the claimant may edit the claim (Story F-2): until it is
  approved. A change to a submitted claim makes it a draft again.
- The club's policy names the kinds that need a document; submitting without one is
  refused (`expense-document-missing`) and names the items.
- PDF, JPEG or PNG by content, at most 10 MB, stored under a random name. Read through one
  endpoint that admits the claimant and whoever may decide the claim (Story F-3), and
  logs every look by someone else.

Tests: `api/tests/stories/test_expenses.py::TestTheDatabaseKeepsTheBooksStraight::test_a_document_is_at_most_ten_megabytes`,
`api/tests/stories/test_reimbursements.py::TestClaimDocuments`

### F-6 ● Pending reimbursements in one list
As the **manager or treasurer of an event or a club** I want to **see every claim waiting
for me in one place**, so that **nothing is forgotten between matchdays**.

Acceptance criteria:
- One list (`GET /api/claims/pending`, the page "Reimbursements") of the claims the
  person may decide (Story F-3) that are `submitted` (to decide) or `approved` and not yet
  paid (to pay) — across every event and club they hold the money of.
- Never the person's own claims, which they cannot decide, and never a draft: a draft is
  the claimant's own until submitted.
- Each row names the claimant, the event or club, the amounts and what is to be done.

Tests: `api/tests/stories/test_reimbursements.py::TestPendingList`

## Paying through the bank

### F-7 ● Export the approved claims as one SEPA file for the club's bank
As the **treasurer of a club** I want to **turn every approved claim the club
owes into one transfer file and upload it to the club's online banking**, so that **a
season's reimbursements cost one TAN instead of one typed-in transfer per person**.

The site never talks to the bank: the file goes *to* the bank through the treasurer's
own online banking, where the bank asks for its TAN as for any batch. No bank login is
stored here (decision of 2026-10-07; a live connection is `docs/findings.md` material for
later).

Acceptance criteria:
- **The club's account.** The club's treasurer (and its admin) save the
  account the club pays from — holder, IBAN (checked as in S-6), BIC optional
  (`/api/clubs/{id}/bank-account`). Nobody else reads it, not even the club's members.
- **A payment run** (`POST /api/clubs/{id}/payment-runs`) takes approved claims the club
  pays — by default every one with something left open — and the execution date
  (default today). Per payee and IBAN it makes **one** payment over all their claims, so
  a person with three claims gets one transfer naming all three. The payments are
  `issued` (`method = sepa_file`), so the claims read `in_payment` and leave the "to pay"
  list.
- Refused: no saved club account (`club-bank-account-missing`); a claim not approved, of
  another payer, or with nothing left open (`claim-not-payable`); one's own claim among
  them (`claim-own-decision`) — four eyes hold for the file too; nothing to pay
  (`payment-run-empty`).
- **The file** (`GET /api/payment-runs/{id}/sepa`) is pain.001.001.09, the format German
  banks take since the SEPA 2025 changes, validated against its XSD before it leaves.
  Debtor is the club's account as it was when the run was made; each transfer names the
  claims in its remittance line and carries the payment's id as end-to-end reference.
  Downloading again gives the same message id, so **a bank refuses the same run uploaded
  twice**.
- **After the bank booked it:** "Booked" (`POST /api/payment-runs/{id}/settle`) settles
  every still-issued payment of the run, and the claims become `paid`. A transfer the
  bank returned is marked `failed` with its reason (`POST /api/payments/{id}/fail`) — the
  claim is open again and goes into the next run (Story F-4).
- The open runs of every club the person pays for are listed
  (`GET /api/payment-runs`) on the Reimbursements page.
- **The same run as a spreadsheet** (`GET /api/payment-runs/{id}/xlsx`): one row per
  claim — payee, IBAN, BIC, amount, remittance line, claim, event or club, execution date,
  payment state — for the club's bookkeeping, or a bank that takes no XML.
- **The year's books as a spreadsheet** (`GET /api/clubs/{id}/claims.xlsx?year=`): every
  claim the club paid or owes that year (by submission), one row per item, with claimant,
  event or club, kind, claimed and approved amount, decision and payment state — what the
  club's cash audit (*Kassenprüfung*) asks for. Drafts are the claimant's own and are not
  in it.

**Screens** (Story Z-10, #32 — one money tab before): the club's *Payment runs* section
(`/me/club/:id/payment-runs`) holds the SEPA file over the approved claims, the open runs
and the year's books, and a run still `issued` is its `payment_run_open` to-do; *Bank
account* (`…/bank-account`) holds the club's account, and a run refused for a missing one
leads there; *Decide claims* (`…/decide-claims`) the claims to decide and, once approved,
each to pay by hand (F-4, F-8).

Tests: `api/tests/stories/test_payment_runs.py`

### F-8 ● Pay one claim by scanning a GiroCode
As the **manager or treasurer** I want to **pay a single claim by scanning a code with my
banking app**, so that **I never type someone's IBAN by hand**.

A GiroCode is the EPC QR code (European Payments Council, EPC069-12): a few lines of
text — recipient, IBAN, amount, remittance line — that every German banking app reads
through its photo transfer, fills into a transfer form, and pays only after the user's
own TAN. Nothing is paid by the code itself; it is the one-claim counterpart of the SEPA
file (Story F-7).

Acceptance criteria:
- `GET /api/claims/{id}/girocode` returns the code as SVG, drawn by `segno`.
- **The bank data come from the claim's bank details** — holder and IBAN copied from the
  claimant's bank account at submission (Stories S-6, F-2), never the profile as it is
  today; the BIC from the IBAN's bank code where it is known. **The rest from the
  claim:** the amount still open (approved, less what an issued or settled payment
  covers) and the same remittance line a SEPA run would write (`C-<id> <title>`).
- Only for whoever may pay the claim (Story F-3), never the claimant
  (`claim-own-decision`), and only while something is open (`claim-not-payable`) — a
  code for a claim already in a SEPA run would pay it twice.
- **Showing the code issues the transfer** (decided 2026-11-11, review 1.1): the claim is
  `in_payment` and leaves the next SEPA run, so a code scanned and paid while nobody
  pressed "Mark as paid" is never paid a second time by the file. Asked again, the same
  code comes back. "Mark as paid" (Story F-4) confirms it; "Not paid" takes it back.

Tests: `api/tests/stories/test_payment_runs.py::TestGiroCode`,
`api/tests/stories/test_payment_runs.py::TestPaidOnce`
