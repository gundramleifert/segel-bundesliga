# A write-through row keyed on the server's version loses quick edits

**Symptom** — result entry: tapping six boats one after another, each tap waiting only for
its own save, stored places 1, 2, –, 3, –, 4. No race had a 5 or 6. Nothing in the console,
and every PUT answered 200.

**Cause** — the race's row was `key={`${race.id}-${race.version}`}` so that it would show
the server's state after a save. But every save triggers a refetch, and the refetch for the
*first* tap came back while the second tap's save was still in flight. The row re-mounted
from a race read before the second tap, and the third tap was counted against that state
and overwrote it. What misled: the comment "after a save, the row re-mounts with the fresh
server state". It is only fresh if no other save of the same row is still under way.

**Rule** — a form or row that writes through on every change must not re-mount from the
server while one of its own saves is pending, and never from data older than its last
save's answer. In `Results.tsx`, `SteadyRaceRow` counts the pending saves and keeps the
version the last PUT returned. Keying on a stored value has the same flaw on a smaller
scale: the bank account forms (`Money.tsx` `ClubAccountForm`, `Papers.tsx` `BankForm`,
keyed on the IBAN) throw away their "saved" message as the refetch re-mounts them.

**Evidence** — `e2e/journey-lifecycle.spec.ts` (J-1.10) and
`e2e/journey-hosted-event.spec.ts` (J-8.13) tap 96 finishes, each waiting only for its own
save. Before the fix they needed to wait for the refetch as well; now they pass without it.

**Seen** — 2026-12-02
