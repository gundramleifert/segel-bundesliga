#!/usr/bin/env bash
# Brings up everything the Playwright suite needs, against throwaway databases.
#
# The e2e specs deliberately do not start servers (see playwright.config.ts), so this is
# the step before `pnpm exec playwright test`. It exists because getting it right by hand
# takes several commands and a few environment variables that are easy to forget — and
# because `e2e/lifecycle.spec.ts` *writes* (clubs, series, events), so pointing it at
# the development database would quietly fill it with "E2E Draft Cup 1789…". Its databases
# are `sbl_e2e_<i>` on compose.dev.yml's Postgres (`SBL_E2E_SERVER_URL` names another).
#
#   scripts/dev-stack.sh                # one stack, built bundle — what the suite wants
#   scripts/dev-stack.sh --workers 4    # four isolated stacks, for a parallel run
#   scripts/dev-stack.sh --dev          # Vite dev server instead, for editing by hand
#   scripts/dev-stack.sh --keep         # leave the databases as they are
#   E2E_API_PORT=8100 E2E_WEB_PORT=5273 scripts/dev-stack.sh   # beside a stack on the usual
#                                       # ports; the specs read E2E_WEB_PORT too (e2e/fixtures.ts)
#
# **Why a built bundle by default.** The suite is dominated by page loads, and an unbundled
# dev server answers one with hundreds of module requests. Building takes about two
# seconds and cuts the suite's wall-clock roughly in half. `--dev` is for when you want
# hot reload, not for running the tests.
#
# **Why several stacks.** Every spec talks to one database and `lifecycle.spec.ts` writes
# to it, so a parallel run against a single stack has tests reading lists another test is
# changing. One stack per Playwright worker removes the shared data rather than trying to
# order the writes; `e2e/fixtures.ts` points each worker at its own.
#
# Ctrl-C stops everything. Logs go to the paths printed on startup.
set -euo pipefail

cd "$(dirname "$0")/.."
ROOT="$PWD"
LOGS="${TMPDIR:-/tmp}/sbl-dev-stack"
mkdir -p "$LOGS"

WORKERS=1
RESEED=1
API_BASE="${E2E_API_PORT:-8000}"
WEB_BASE="${E2E_WEB_PORT:-5173}"
MODE=built
while [[ $# -gt 0 ]]; do
  case "$1" in
    --workers) WORKERS="$2"; shift 2 ;;
    --keep) RESEED=0; shift ;;
    --dev) MODE=dev; shift ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
done

# `e2e/lifecycle.spec.ts` signs in through /api/dev/login, which only exists with this on.
# It issues tokens without verification — never set it anywhere reachable.
# A port still held by an earlier run's server means that server would answer this run's
# readiness check and its tests — refuse rather than test the wrong stack.
for ((i = 0; i < WORKERS; i++)); do
  for port in $((API_BASE + i)) $((WEB_BASE + i)); do
    if curl -s -o /dev/null --max-time 1 "http://127.0.0.1:$port/"; then
      echo "port $port is already in use — an earlier stack still running? stop it first" >&2
      exit 1
    fi
  done
done

export SBL_DEV_LOGIN=true
# A signing secret, so the stack is self-contained: signing in needs one, and relying on
# `api/.env` means the suite fails with "No signing secret is configured" on any checkout
# that has not got one yet. This value is deliberately not a secret and is only ever used
# against the throwaway databases below — next to SBL_DEV_LOGIN, which hands out tokens
# without verification at all, it is not the weak link. Set SBL_JWT_SECRET to override.
export SBL_JWT_SECRET="${SBL_JWT_SECRET:-dev-stack-throwaway-not-a-secret}"
export UV_CACHE_DIR="${UV_CACHE_DIR:-${TMPDIR:-/tmp}/uv-cache}"
# Every browser test signs in from this one machine: the sign-in limits (Stories Z-1, Z-4)
# are off here, as in the pytest suite.
export SBL_SIGN_IN_PER_ADDRESS_15MIN=0 SBL_SIGN_IN_PER_ADDRESS_DAY=0
export SBL_SIGN_IN_PER_CLIENT_15MIN=0 SBL_SIGN_IN_PER_CLIENT_DAY=0
# Mail goes to compose.dev.yml's Mailpit, as staging's goes to its own: the browser journeys
# (`e2e/mailbox.ts`) register and sign in the real way, reading the code from Mailpit's API,
# and run unchanged against staging (scripts/staging-journeys.sh).
# Fixed, not taken from the shell: a test run never mails anyone.
export SBL_SMTP_HOST=localhost SBL_SMTP_PORT="${DEV_SMTP_PORT:-1025}"
export SBL_SMTP_STARTTLS=false SBL_SMTP_SSL=false SBL_SMTP_USER=""
# Started here if it is not running (with the database): nobody should have to remember it.
mailpit_up() { (exec 3<>"/dev/tcp/127.0.0.1/$SBL_SMTP_PORT") 2>/dev/null; }
if ! mailpit_up; then
  # Postgres only when none answers yet: CI runs its own as a service on 5432, and a second
  # one could not bind the port (the e2e job was red on this alone, 2026-12-03 – 12-22).
  services=(mail)
  (exec 3<>/dev/tcp/127.0.0.1/5432) 2>/dev/null || services=(db mail)
  echo "starting ${services[*]} from compose.dev.yml …"
  docker compose -f "$ROOT/compose.dev.yml" up -d "${services[@]}" > /dev/null
  for _ in $(seq 30); do mailpit_up && break; sleep 1; done
  mailpit_up || { echo "no Mailpit on :$SBL_SMTP_PORT — docker compose -f compose.dev.yml up -d db mail" >&2; exit 1; }
fi
# SAP Sailing: the fake of it (`api/sap_fake/`, docs/decisions.md § A fake SAP Sailing),
# one for every stack, as staging runs it — journey J-10 sends acts there and "sails" them
# through its `/fake/*` endpoints. Each stack's acts are under names of their own, so the
# stacks never meet in it. With SAP_URL set, the real local SAP instead (deploy/sap-local/,
# as `tilt up` configures it), which e2e/sap-scoring.spec.ts needs.
SAP_FAKE_PORT="${SAP_FAKE_PORT:-8890}"   # never 8888: that is the local real SAP
if [[ -n "${SAP_URL:-}" ]]; then
  export SBL_SAP_BASE_URL="$SAP_URL/sailingserver/api"
  export SBL_SAP_USER="${SAP_USER:-admin}" SBL_SAP_PASSWORD="${SAP_PASSWORD:-admin}"
  SBL_SAP_BOATS="$(python3 -c 'import json,sys; print(json.dumps({c: b["id"] for c, b in json.load(open(sys.argv[1])).items()}))' "$ROOT/deploy/sap-local/boats.json")"
  export SBL_SAP_BOATS
else
  if curl -s -o /dev/null --max-time 1 "http://127.0.0.1:$SAP_FAKE_PORT/gwt/status"; then
    echo "port $SAP_FAKE_PORT is already in use — an earlier stack's SAP fake still running? stop it first" >&2
    exit 1
  fi
  export SBL_SAP_BASE_URL="http://127.0.0.1:$SAP_FAKE_PORT/sailingserver/api"
  export SBL_SAP_USER=e2e SBL_SAP_PASSWORD=e2e   # any: the fake asks for no password
  export SBL_SAP_BOATS='{"BLACK":"fake-black","GREEN":"fake-green","DARKBLUE":"fake-darkblue","RED":"fake-red","GRAY":"fake-gray","ORANGE":"fake-orange"}'
fi
# Quicker than staging's 20 s, so a walk waits less for SAP's results.
export SBL_SAP_POLL_SECONDS="${SBL_SAP_POLL_SECONDS:-5}"

# The stack's calendar is the seed's, as the pytest suite's is (api/tests/conftest.py::TODAY):
# the real seasons up to 2026, the 1. and 2. Liga 2027 as drafts, the practice season in
# 2026 (`app/practice.py::YEAR`). "This year" is read from the clock — by the API
# (`app/services/series.py::current_year`) and by the browser (`new Date()`, e.g. the
# series a club may apply for) — so on 2027-01-01 the browser suite went red with the wall
# clock. The seed and the API run with the clock set to this moment, still ticking
# (time-machine); the browser's clock is set to the same one by `e2e/fixtures.ts`
# (`E2E_TODAY`). `tests/unit/test_suite_clock.py` holds the three together.
export E2E_TODAY="${E2E_TODAY:-2026-12-15T12:00:00Z}"
# `uv run python -c "$CLOCKED" "$E2E_TODAY" <module> <args…>`: `python -m <module> <args…>`
# with the clock at $E2E_TODAY — a string, not a function, so `exec` still applies below.
CLOCKED='
import runpy, sys
from datetime import datetime
import time_machine
time_machine.travel(datetime.fromisoformat(sys.argv[1]), tick=True).start()
module = sys.argv[2]
sys.argv = [module, *sys.argv[3:]]
runpy.run_module(module, run_name="__main__", alter_sys=True)
'

SERVER="${SBL_E2E_SERVER_URL:-postgresql+asyncpg://sbl:sbl@localhost:5432/sbl}"
url_of() { echo "${SERVER%/*}/sbl_e2e_$1"; }

# Drops and creates databases on $SERVER: `fresh <name>` empty, `copy <name> <template>`
# as a copy of a seeded one — CREATE DATABASE … TEMPLATE, milliseconds instead of a seed.
db_admin() {
  (cd "$ROOT/api" && uv run python - "$SERVER" "$@" <<'PY'
import asyncio, sys
import asyncpg
from sqlalchemy.engine import make_url

server, verb, name, *rest = sys.argv[1:]
async def main():
    dsn = make_url(server).set(drivername="postgresql").render_as_string(hide_password=False)
    connection = await asyncpg.connect(dsn)
    try:
        await connection.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        template = f' TEMPLATE "{rest[0]}"' if verb == "copy" else ""
        await connection.execute(f'CREATE DATABASE "{name}"{template}')
    finally:
        await connection.close()
asyncio.run(main())
PY
  )
}

if [[ "$RESEED" == 1 ]]; then
  echo "seeding sbl_e2e_0 (fresh) …"
  db_admin fresh sbl_e2e_0 > "$LOGS/seed.log" 2>&1 \
    || { echo "no Postgres at $SERVER? (docker compose -f compose.dev.yml up -d db) — see $LOGS/seed.log"; exit 1; }
  (cd "$ROOT/api" && SBL_DATABASE_URL="$(url_of 0)" \
     uv run python -c "$CLOCKED" "$E2E_TODAY" app.seed_test_setup > "$LOGS/seed.log" 2>&1) \
    || { echo "seeding failed — see $LOGS/seed.log"; exit 1; }
  # Seeded once and copied, rather than seeded N times: the seed takes about ten seconds
  # and produces the same rows every time. A template must have no open connection, and
  # the seed's are closed by now.
  for ((i = 1; i < WORKERS; i++)); do
    db_admin copy "sbl_e2e_$i" sbl_e2e_0 >> "$LOGS/seed.log" 2>&1 \
      || { echo "copying the seed failed — see $LOGS/seed.log"; exit 1; }
  done
fi

if [[ "$MODE" == built ]]; then
  echo "building web …"
  # `node_modules/.bin/…`, not `pnpm …`: pnpm checks the lockfile against the installed
  # tree before running any script, and that check writes to the pnpm store — which fails
  # outright wherever the store is not writable (docs/gotchas/pnpm-runs-a-store-writing-
  # lockfile-check-before-every-script-so-pnpm-script-fail.md).
  (cd "$ROOT/web" && ./node_modules/.bin/vite build > "$LOGS/build.log" 2>&1) \
    || { echo "build failed — see $LOGS/build.log"; exit 1; }
fi

pids=()
if [[ -z "${SAP_URL:-}" ]]; then
  (cd "$ROOT/api" && exec uv run uvicorn sap_fake:app --port "$SAP_FAKE_PORT" --host 127.0.0.1 \
     > "$LOGS/sap-fake.log" 2>&1) &
  pids+=($!)
  echo "SAP Sailing (fake) → :$SAP_FAKE_PORT — $LOGS/sap-fake.log"
fi
for ((i = 0; i < WORKERS; i++)); do
  api_port=$((API_BASE + i))
  web_port=$((WEB_BASE + i))
  db="sbl_e2e_$i"

  # `exec`, so the PID kept below is the server's own and the EXIT trap reaches it. Without
  # it the trap killed the subshell and left `uv` and its uvicorn running, holding the
  # port; the next run's servers then failed to bind, the readiness check below was
  # answered by the *old* ones, and the suite ran against a database this run had just
  # replaced underneath them (docs/gotchas).
  # `--no-date-header`: uvicorn writes its `Date` from the travelled clock, weeks behind the
  # browser's real network clock, and a browser reads an answer's age from that header — so
  # every cached public answer (`app/http_cache.py`) arrived already stale and the stack
  # never kept one, where staging keeps it 30 s. Without a `Date` the browser counts from
  # the moment it received the answer, as on staging (docs/gotchas).
  (cd "$ROOT/api" && SBL_DATABASE_URL="$(url_of "$i")" \
     exec uv run python -c "$CLOCKED" "$E2E_TODAY" uvicorn app.main:app --port "$api_port" --host 127.0.0.1 --no-date-header \
     > "$LOGS/api-$i.log" 2>&1) &
  pids+=($!)

  if [[ "$MODE" == built ]]; then
    (cd "$ROOT/web" && SBL_API_PORT="$api_port" \
       exec ./node_modules/.bin/vite preview --port "$web_port" --host 127.0.0.1 \
       > "$LOGS/web-$i.log" 2>&1) &
  else
    (cd "$ROOT/web" && SBL_API_PORT="$api_port" \
       exec ./node_modules/.bin/vite --port "$web_port" --host 127.0.0.1 \
       > "$LOGS/web-$i.log" 2>&1) &
  fi
  pids+=($!)
  echo "stack $i → api :$api_port ($db), web :$web_port — $LOGS/api-$i.log, $LOGS/web-$i.log"
done

trap 'kill "${pids[@]}" 2>/dev/null || true' EXIT INT TERM

# Wait for all of them to actually answer. A server that is "starting" is not a server,
# and a suite launched against one fails in ways that look like application bugs.
ready=0
for _ in $(seq 1 60); do
  ready=1
  for ((i = 0; i < WORKERS; i++)); do
    a=$(curl -s -o /dev/null -w "%{http_code}" "http://127.0.0.1:$((API_BASE + i))/api/series" || true)
    v=$(curl -s -o /dev/null -w "%{http_code}" "http://127.0.0.1:$((WEB_BASE + i))/" || true)
    [[ "$a" == "200" && "$v" == "200" ]] || { ready=0; break; }
  done
  if [[ "$ready" == 1 && -z "${SAP_URL:-}" ]]; then
    curl -s -o /dev/null --max-time 1 "http://127.0.0.1:$SAP_FAKE_PORT/gwt/status" || ready=0
  fi
  [[ "$ready" == 1 ]] && break
  sleep 1
done

if [[ "$ready" != 1 ]]; then
  echo "not ready — stack $i answered api:$a web:$v (see the logs above)"
  exit 1
fi

echo
echo "ready. now run:  node_modules/.bin/playwright test"
echo "Ctrl-C stops everything."
wait
