# The machine, not the project: sandbox, WSL2 and tool quirks an agent meets here

**Symptom** — a command that works in a plain shell fails, goes quiet or reads as green in the
agent's shell: an empty file, a lost server, a wrong exit code, a rejected token, a wiped
scratchpad, broken images, a failed `git worktree add` or `gh pr edit`.

**Cause** — the agent's sandbox, WSL2 and a few tools, not this project's code. One note per
quirk below (collected into this one file by review 2026-11 § 8.4, each kept word for word);
the project's own traps are the other notes in this folder.

**Rule** — before debugging an oddity of the environment, find it below; a new environment
quirk gets a section here, not a note of its own.

**Evidence** — each section keeps its own.

## A sandbox-denied file shows up as a 0-byte `/dev/null`, so `ls` and `stat` describe something that is not there

**Symptom** — `cat api/.env.example` → `Permission denied`. `ls -l` reports
`crw-rw-rw- 1 nobody nogroup 1, 3`, and `stat` says **0 bytes**. The file is plainly present
in `git status` as untracked, and the user can read it perfectly well.

**Cause** — The Bash sandbox enforces its read-deny list by bind-mounting `/dev/null` over
the denied path (major/minor `1, 3` *is* `/dev/null`). So the metadata an agent sees
describes the bind mount, not the file: character device, zero bytes, owned by `nobody`. A
`cat` that prints nothing is the sandbox, not an empty file.

I lost three attempts to this: two `cat`s and a `stat`, each read as "the file is empty or
unreadable for some ordinary reason" rather than "I am looking at a different inode".

**Rule** — `0 bytes` plus `crw-rw-rw-` plus `nobody nogroup` means **denied**, not empty.
Do not infer content, and do not try to commit the path as a workaround: `git hash-object`
and `git add` fail with the same `Permission denied`, so the file cannot be staged from
inside the sandbox at all — which is the safe outcome, but only reachable by asking the
user to commit it themselves. A file the sandbox hides is a file this session cannot
handle; say so and hand it back.

**Evidence** — `ls -l api/.env.example` and `git hash-object api/.env.example` in this
repository, with `api/.env.example` on the session's deny list.

**Seen** — 2026-09-12.

## A server started in one sandboxed Bash call is unreachable from the next one

**Symptom** — `uvicorn` and `vite` started in background calls, both logged "ready", and
`curl http://127.0.0.1:8000` from a *later* call returned nothing (exit 7). Playwright then
failed with `connect ECONNREFUSED 127.0.0.1:5173` while both servers were demonstrably
running.

**Cause** — Each sandboxed Bash call gets its own network namespace. `localhost` works
*within* one call; a listener opened in another call lives in a namespace this one cannot
reach. The servers were fine — the caller was in a different network.

**Rule** — For anything that must be reachable across calls (dev servers for e2e), start it
with `dangerouslyDisableSandbox: true`, and run the client (Playwright, curl) the same way.
Two details that cost extra time: `$TMPDIR` is **unset** when the sandbox is disabled, so
use an absolute scratchpad path for log files or the redirect fails with
`/api.log: Permission denied`; and `git push` prints
`unable to get credential storage lock … Read-only file system` while still succeeding —
verify with `git ls-remote origin main` rather than believing the error.

**And it reports itself as a pass.** `playwright test | tail -40` exits with *tail's*
status, so a suite that failed every test on `ECONNREFUSED` came back exit 0, and the tail
of a failed run looks like a list of test names — no ✓, no summary, nothing that says
"failed" in the last 40 lines. Two rules follow: never pipe a gate's output into `tail`
(redirect to a file and grep it), and read the `Running N tests` / `N passed` lines rather
than the end of the output. The alternative to disabling the sandbox is to start the stack
and run the suite **inside one call** — `dev-stack.sh --keep &`, wait for its `ready.` line,
then `playwright test` — which keeps both in the same namespace.
Stop the stack afterwards by the PID you started it with (`dev-stack.sh … & SP=$!` …
`kill -TERM $SP`; its EXIT trap takes the servers down — **not** `kill -INT`, which a
background job of a non-interactive shell ignores), **never** with `pkill -f` and a pattern
that also occurs in your own command line — that kills the calling shell first, the call
comes back as exit 143, and the suite's result looks lost although it is in the log file.

**And a stack you stopped may still be running.** Until 2026-10-12 the trap killed the
subshells around `uv run` and `vite preview`, not the servers, so they lived on holding
ports 8000+/5173+. The next run's servers failed to bind, its readiness check was answered
by the old ones, and the suite ran against databases this run had just replaced under
them: 37 unrelated failures, `database disk image is malformed` in the API log — which
pointed at the WAL copy note, not at the leftovers. What misled: "ready." was printed.
`dev-stack.sh` now `exec`s the servers and refuses to start while a port answers.

**Evidence** — `scripts/dev-stack.sh` exists so this does not have to be re-derived;
`Errno 98 … address already in use` in `$LOGS/api-*.log` is the leftover's signature.

**Seen** — 2026-09-11, again 2026-09-13 (the exit-0 report), 2026-09-18 (the self-kill by `pkill -f`), 2026-10-08 (a background `dev-stack.sh`, then Playwright from the next call), 2026-10-12 (orphaned servers answering the next run).

## pkill -f kills the shell that runs it when its pattern is also in that shell's command line

**Symptom** — a command that stops a hand-started stack (`pkill -f "uvicorn … --port 8100"`)
and then restarts it ends with exit code 144 and no output: nothing after the `pkill` ran,
the server is gone and was never started again.

**Cause** — `pkill -f` matches against every process's *full* command line, and the tool
runs the whole command as `bash -c '<everything you typed>'` — so that bash's own command
line contains the pattern too, and `pkill` sends it SIGTERM along with the server
(128 + 15 = 143/144). It looked like the restart had failed; it had never run.

**Rule** — never `pkill -f` from the same command line that goes on afterwards. Find the
PID first (`ps -eo pid,args | grep -E "port 81[0]0"` — the `[0]` keeps grep from matching
itself) and `kill <pid>`, or keep the stop in a call of its own.

**Evidence** — `pkill -f "port 8100 --host"; …; nohup uv run uvicorn … --port 8100 --host …`
in one call: exit 144, the API down afterwards (`ps` showed no uvicorn on 8100); the same
stop as `kill <pid>` followed by the start worked.

**Seen** — 2026-11-08

## A test run piped into tail reports tail's exit code — a failing suite reads as green

**Symptom** — `uv run pytest -q | tail -15`, run in the background, finishes with
"exited with code 0", yet the suite has a failure, which shows up on the next run.

**Cause** — a pipeline's status is its last command's: `tail` succeeds whatever pytest
returns. What misled: the harness reports the exit code as if it were the test run's,
and the condensed output hid the one `FAILED` line.

**Rule** — never read a pass from a piped run: write the output to a file and echo
pytest's own status (`pytest … > log 2>&1; echo "exit=$?"`), or `set -o pipefail`; and
read the `passed`/`failed` summary line, not the exit code alone.

**Evidence** — 2026-11-02: a full run piped into `tail` reported exit 0 while
`tests/stories/test_imports.py::TestSapImport::test_an_imported_season_is_a_draft_until_published`
failed (a sent event's series lookup in `app/imports/sap.py` also caught imported events).

**Seen** — 2026-11-02

## A token issued a moment ago is rejected as "Invalid access token", because WSL2 steps the wall clock backwards

**Symptom** — In a long test run, the first request after a fresh login answered 401
`Invalid access token.` — in a *different* story test each time, never in a short run, and
never reproducible alone. The token had been issued by the same process a millisecond
earlier with the same secret.

**Cause** — The wall clock on WSL2 is stepped by time sync, backwards included: measured
here, a 656 ms step back within 15 s. `create_access_token` writes `iat` as the current
second; PyJWT refuses a token whose `iat` lies after the verifier's clock
(`ImmatureSignatureError`, a subclass of `InvalidTokenError`, so it surfaces under the generic
"Invalid access token" message). A step back across a second boundary between issue and
first use is enough. What misled: the message says "invalid", the flake moved between
unrelated tests, and bisecting by test file pointed at whichever file happened to make the
run long enough.

**The same clock bit a second time, the same day.** The emulation job stamped every batch
of fixes with `datetime.now()`; at speed ×1000 two ticks are milliseconds apart, a step back
reordered them, and the track *sorted by time* jumped back and forth between two stretches of
the same boat's path — the detector then lost the finish crossing of one boat per race,
while the identical code on simulated (monotonic) time found every one. Anything that stamps
a sequence of events with the wall clock and later sorts by it has this problem here.

**Rule** — Verify tokens with a `leeway` (`app/auth.py`: 30 s); stamp emitted sequences from
a monotonic base (`app/tracking/emulate_job.py`: `loop.time()` offset from one wall-clock
reading). More generally: when a
"never happens" auth failure appears only in long runs and only on the request right after
issuing something time-stamped, suspect the clock before the code — and check it with a
wall-vs-monotonic loop, which takes fifteen seconds:

    python3 -c "import time; w,m=time.time(),time.monotonic(); worst=0
    for _ in range(150): time.sleep(.1); worst=min(worst,(time.time()-w)-(time.monotonic()-m))
    print(worst)"

**Evidence** — The loop above printed `-0.656` on 2026-09-15. Story runs
`tests/stories/test_race_control.py::TestSignals` + `tests/stories/test_event_closing.py`
failed once with the 401 and passed the next time unchanged; with `leeway=30` the full suite
is green.

**Seen** — 2026-09-15

## A WSL2 restart wipes `/tmp/claude-1000` — scratchpads, logs and background work included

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

## Playwright in the sandbox shows every cross-origin image as broken, even with the proxy's credentials; route them through route.fetch

**Symptom** — A page that hotlinks pictures from another host (Wikimedia, deutsche-segelbundesliga.de) renders them as broken images in a Playwright screenshot: `img.complete && naturalWidth === 0`, the alt text in the box. `curl` fetches the same URL with 200, and `page.goto(<the image URL>)` in the same browser shows it fine.

**Cause** — The sandbox's egress proxy wants authentication. Chromium sends the credentials passed to `chromium.launch({ proxy: { username, password } })` when a *navigation* gets a 407, but not for a *subresource* (an `<img>` inside a page): that CONNECT comes back `407 Proxy Authentication Required`, then `net::ERR_TUNNEL_CONNECTION_FAILED`. Nothing is wrong with the page, the host, or a CSP. What misled me: the same symptom had been real once — hotlinked Wikimedia images also failed in the user's own browser — so "hotlinking is blocked" looked like the cause twice, while the second time it was only the test harness.

**Rule** — Before you blame a host for refusing hotlinks, log `requestfailed` and the response status of the image request *inside the page*. A 407 means the sandbox, not the site. To see the page as a user would, route the host through Playwright's own request stack, which does authenticate:

```js
await context.route("https://deutsche-segelbundesliga.de/**",
  async (route) => route.fulfill({ response: await route.fetch() }));
```

and declare the host in the Bash call's `allowed_domains`. Whether a real browser can hotlink the host is a separate question that only a real browser (or the user) answers.

**Evidence** — On `/prototype/dsbl/standings`: without the route, `407 DSC07807-1536x1024.jpg` and `FAIL … net::ERR_TUNNEL_CONNECTION_FAILED`; with the route, 0 broken images on all seven checked pages. `curl -sI` of the same image shows no `Cross-Origin-Resource-Policy`, CSP or referer check.

**Seen** — 2026-10-11, building the option-E prototype (issue #14); earlier the same day with the Wikimedia photos of the wireframes (issue #13).

## `git worktree add -b` fails in the sandbox on `.git/config.lock` — the branch exists anyway; use `--no-track`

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

## `gh pr edit` fails on the Projects (classic) deprecation — update a PR through `gh api`

**Symptom** — `gh pr edit 81 --body-file …` exits non-zero with a GraphQL error about
Projects (classic) being deprecated; the body is not changed.

**Cause** — `gh pr edit` queries the PR's classic project cards, a field GitHub removed;
the failure has nothing to do with the edit asked for.

**Rule** — Edit a PR with REST: `gh api -X PATCH repos/<owner>/<repo>/pulls/<n> -F
body=@file` (also `title=`). To bring a PR up to date with main:
`gh api -X PUT repos/<owner>/<repo>/pulls/<n>/update-branch`.

**Evidence** — session 2026-12-22 (PR #81), 2026-12-31 (#104 update-branch).

**Seen** — 2026-12-22.
