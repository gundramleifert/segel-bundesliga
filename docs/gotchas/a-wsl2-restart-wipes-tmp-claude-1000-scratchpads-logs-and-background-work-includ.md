# A WSL2 restart wipes `/tmp/claude-1000` — scratchpads, logs and background work included

**Symptom** — After a crash and restart, scripts, screenshots, import data and logs
written to the session scratchpad are gone; background tasks and subagents are dead;
the session says "crashed".

**Cause** — `/tmp` in WSL2 is not persistent across `wsl --shutdown`/restart. The
restarts themselves came from memory: without a `.wslconfig` WSL2 got ~7 GB, and four
agents each running test stacks exhausted it.

**Rule** — Anything worth keeping goes into the repository (a branch, a WIP commit) or a
durable directory, not only the scratchpad. Run at most one heavy agent (e2e stack,
full check) at a time. After a crash: `git status` in every worktree, commit WIP, and
check whether an agent is still writing before starting a second one on the same branch.

**Evidence** — sessions 2026-12-14/16 (RRV trial data lost), 2026-12-22, 2026-12-29
(WIP commit 3cbabf0 while the original agent was still writing).

**Seen** — 2026-12-16.
