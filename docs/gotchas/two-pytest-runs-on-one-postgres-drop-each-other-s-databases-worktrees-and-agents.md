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

**Rule** — Fixed 2027-01-01 (`ebfdddc`): the databases are now `sbl_test_<checkout>_<worker>`,
the checkout a hash of the repository path, and `SBL_TEST_RUN` names a run explicitly. Two
worktrees may test at once; two runs in the *same* checkout still share databases. Failures
that vanish when the file runs alone are this before they are anything else.

**Evidence** — `api/tests/conftest.py` `_fresh_database` and
`os.environ["SBL_DATABASE_URL"] = … f"sbl_test_{_WORKER}"`; `grep -rn SBL_TEST_RUN` finds
nothing.

**Seen** — 2026-12-22 (pictures branch, parallel agents).
