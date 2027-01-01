# `git worktree add -b` fails in the sandbox on `.git/config.lock` — the branch exists anyway; use `--no-track`

**Symptom** — `git worktree add -b feature ../wt origin/main` → `error: could not lock
config file .git/config`. A retry says the branch already exists.

**Cause** — Creating a branch from a remote branch writes its upstream
(`branch.<name>.remote/merge`) into `.git/config`, which the Bash sandbox does not let the
session write. The branch ref is created before the config write fails, so the command
half-succeeds.

**Rule** — Create branches without upstream: `git worktree add --no-track -b <name> <path>
origin/main`, or `git switch --no-track -c <name> origin/main`; push with
`git push -u origin <name>` only where that is allowed. After a failure, check
`git branch --list <name>` before retrying.

**Evidence** — session logs 2026-12-13 and 2026-12-22 (worktree creation for agents).

**Seen** — 2026-12-13, again 2026-12-22.
