# Two pytest runs on one Postgres drop each other's databases — worktrees and agents share `sbl_test_<worker>`

**Symptom** — `scripts/check.sh` in one worktree: dozens of unrelated failures (56 on one
run), `database "sbl_test_main" already exists`, connections closed mid-test. Run alone,
the same files pass 99/99. CI on the same commit is green.

**Cause** — `api/tests/conftest.py` opens every run with `DROP DATABASE … WITH (FORCE)`,
and every worktree and every subagent talks to the same compose.dev.yml Postgres on 5432.
The databases are named `sbl_test_<run>_<worker>`, the run a hash of the checkout's path
unless `SBL_TEST_RUN` names it — so two worktrees may test at once, but two runs in the
*same* checkout share databases, and the second drops the first's under it. What misled:
the failures read as flakes.

**Rule** — One pytest run per checkout at a time, or give the second its own
`SBL_TEST_RUN`. Failures that vanish when the file runs alone are this before they are
anything else.

**Evidence** — `api/tests/conftest.py` `_RUN`, `_fresh_database` and
`os.environ["SBL_DATABASE_URL"] = … f"sbl_test_{_RUN}_{_WORKER}"`.

**Seen** — 2026-12-22 (pictures branch, parallel agents).
