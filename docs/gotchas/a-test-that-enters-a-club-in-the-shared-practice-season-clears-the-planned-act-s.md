# A test that enters a club in the shared practice season clears the planned act's draw

**Symptom** — `tests/stories/test_visitor.py::TestPairingList` fails now and then under
`pytest -n auto`, always passes alone: the planned act's pairing has `races == []` (or the
PDF answers 404 `pairing-list-missing`). Shipped as "a flake" for two releases; after other
tests were skipped it failed on every parallel run.

**Cause** — `test_latecomer_gets_substitute_scoring` entered a new club in the practice
series (`season`, session-scoped, shared by every test of a worker). Entering a series
adopts the club into its planned acts, and a changed field **clears the draw** (review 3.4)
— the test "left again" afterwards, but leaving does not draw anew. Whether TestPairingList
ran before or after it on the same worker decided the outcome. What misled: "it passes alone,
so it's timing" — it was order, not timing.

**Rule** — a test that changes the shared practice season puts back everything the change
cleared, not just what it added: after changing the field of a planned act, draw it again
with `app.practice.draw` (the same list as before). Better still, make its own act or series.
To find who changes shared state, log the writer with `PYTEST_CURRENT_TEST` and
`PYTEST_XDIST_WORKER` and run the suite once.

**Evidence** — `pytest -p no:randomly test_scoring_storage.py::TestSeriesStanding::test_latecomer_gets_substitute_scoring test_visitor.py::TestPairingList`:
3 failed without the redraw, 8 passed with it (2026-12-01).

**Seen** — 2026-12-01
