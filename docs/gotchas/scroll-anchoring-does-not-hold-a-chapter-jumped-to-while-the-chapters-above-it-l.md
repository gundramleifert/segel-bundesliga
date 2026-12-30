# Scroll anchoring does not hold a chapter jumped to while the chapters above it load — one shift is made up for, the next is not

**Symptom** — B-14's "a tap on a dot scrolls there" on the phone project: News ends 12 px
below the top of the chapter box (`Expected: 0, Received: 12`), red on CI on both
attempts, green locally on every repeat.

**Cause** — the tap came before the chapters above News had their data: the live act's
progress (+36 px) and the first five (skeleton 192 px, then 204 px) grew after the jump.
Chrome's scroll anchoring moved the box along for the first growth and not for the
second. "The browser's scroll anchoring keeps the target in place" was the line that
misled; it is a heuristic, not a promise. Locally the test was green only because the
1. Liga had no live act — on CI another spec had left one (`Results Matchday 7`).

**Rule** — a jump to a place in a page that is still loading has to hold the target itself
until the content settles (`Chapters.tsx::holdAtTop`), and a test of the jump has to
walk a page whose content above the target does arrive late — not one where it happens
to be there already.

**Evidence** — logging the chapters' heights 0, 300 and 1500 ms after the tap on
`/practice` (act 2 live): `results:504 → 540`, `standings:670 → 682`, `scrollTop`
`1173 → 1209` (+36 only), News at 12 px. The test on `/practice`: 15 of 15 red without
`holdAtTop`, 15 of 15 green with it.

**Seen** — 2026-12-22
