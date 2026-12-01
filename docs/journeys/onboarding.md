# J-11 ● A new club is onboarded, from nothing to its first member

As the **association** I want **a club to go from not existing to taking in its own people in
one afternoon** — the league office sets it up and names its admin, who registered herself,
and from then on the club admin works alone — so that **onboarding a club needs no one at
the league office beyond two clicks, and no mail sent by hand**.

The walk the league office does with every new club, end to end, in the browser — and the
journey that is walked on staging too (`scripts/staging-journeys.sh`), where every code the
site mails is read from staging's own mailbox (docs/deploy-server.md § Staging's mailbox).
Journey J-2 goes on from here (crest, team manager, the series); J-3 shows the member's
side.

Who: league office, person, club admin
Starting point: a running installation; the club does not exist, and neither does an account
for the person who will run it.
Goal: the club exists, the person who registered herself is its admin, has accepted the
data processing agreement, and the club has its first member, added by her.

### Main path

```mermaid
sequenceDiagram
  actor A as League office
  actor N as Person
  actor CA as Club admin
  participant P as Site

  A->>P: [J-11.1] creates the club — name, abbreviation, city
  N->>P: [J-11.2] registers with name and email
  N->>P: [J-11.3] redeems the code from the email
  P-->>N: signed in — no club, no role
  A->>P: [J-11.4] Access: makes the person the club's admin
  CA->>P: [J-11.5] opens my space
  P-->>CA: the club, without signing in again
  CA->>P: [J-11.6] accepts the data processing agreement
  CA->>P: [J-11.7] adds the club's first member, a new person
```

| Step | Path | Story | Who | What is then true |
|---|---|---|---|---|
| J-11.1 | main | A-1 | league office | the club exists and is listed in the league office |
| J-11.2 | main | Z-4 | person | an account exists, its address only claimed; a code is mailed |
| J-11.3 | main | Z-4 | person | the address is verified; signed in, the account has no role and no club |
| J-11.4 | main | A-8 | league office | the person holds `admin` on the club; the Access tab shows the line |
| J-11.5 | main | Z-8 | club admin | my space offers the club, without signing in again |
| J-11.6 | main | V-17 | club admin | the club has accepted the DPA, by this admin |
| J-11.7 | main | V-4 | club admin | the new person is an active member of the club, in its list of people |

Retired steps: none

Tests: `e2e/onboarding.spec.ts::J-11: a new club is onboarded`
