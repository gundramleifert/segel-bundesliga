# `gh pr edit` fails on the Projects (classic) deprecation — update a PR through `gh api`

**Symptom** — `gh pr edit 81 --body-file …` exits non-zero with a GraphQL error about
Projects (classic) being deprecated; the body is not changed.

**Cause** — `gh pr edit` queries the PR's classic project cards, a field GitHub removed;
the failure has nothing to do with the edit asked for.

**Rule** — Edit a PR with REST: `gh api -X PATCH repos/<owner>/<repo>/pulls/<n> -F
body=@file` (also `title=`). To bring a PR up to date with main:
`gh api -X PUT repos/<owner>/<repo>/pulls/<n>/update-branch`.

**Evidence** — session 2026-12-22 (PR #81), 2026-12-31 (#104 update-branch).

**Seen** — 2026-12-22.
