# A release gate reads `deploy.py`'s exit code, never its output — "staging passed" is printed before the journeys walk

**Symptom** — A wrapper grepped the staging deploy's log for `staging passed` and went on
to release; the staging journeys were in fact red (one step).

**Cause** — The server prints its build/migration verdict before the journeys run, so the
phrase appears in a log whose run later fails. Also tripped on the way: `python3
scripts/deploy.py` and `uv run python scripts/deploy.py` fail (`No module named typer`) —
it is a uv script with its own inline dependencies; and it refuses a detached worktree or
a stale checkout (`not on main`, `HEAD is not origin/main`).

**Rule** — Run it as itself (`scripts/deploy.py staging X.Y.Z`), from branch `main`
fast-forwarded to `origin/main`, and judge only its exit code. In the background it must
not wait for input (it no longer asks since 6379950).

**Evidence** — `scripts/deploy.py` shebang `uv run --script` and its checks; the v0.1.8
release of 2026-12-22, saved only because `deploy.py prod` re-walks the journeys.

**Seen** — 2026-12-22.
