# Two pytest runs on one Postgres drop each other's databases — worktrees and agents share `sbl_test_<worker>`

**Symptom** — `scripts/check.sh` in one worktree: dozens of unrelated failures (56 on one
run), `database "sbl_test_main" already exists`, connections closed mid-test. Run alone,
the same files pass 99/99. CI on the same commit is green.

**Cause** — `api/tests/conftest.py` names each database after the xdist worker only
(`sbl_test_{PYTEST_XDIST_WORKER}`: `sbl_test_gw0`, `sbl_test_main`, …) and opens every run
with `DROP DATABASE … WITH (FORCE)`. Every worktree and every subagent talks to the same
compose.dev.yml Postgres on 5432, so a second run starting drops the first run's databases
under it. I first read the failures as flakes, then "fixed" it with an `SBL_TEST_RUN=rel_`
prefix — **`SBL_TEST_RUN` does nothing**: no code in the repository reads it.

**Rule** — One `pytest`/`check.sh` per Postgres server at a time. Before starting one,
check no other session or agent is running the suite; when agents work in parallel, let
only one run the backend suite, or give each its own server via `SBL_TEST_DATABASE_URL`.
Failures that vanish when the file runs alone are this before they are anything else.
(A real fix: a per-run prefix in `_fresh_database`'s name — then this note can go.)

**Evidence** — `api/tests/conftest.py` `_fresh_database` and
`os.environ["SBL_DATABASE_URL"] = … f"sbl_test_{_WORKER}"`; `grep -rn SBL_TEST_RUN` finds
nothing.

**Seen** — 2026-12-22 (pictures branch, parallel agents).
