#!/usr/bin/env bash
# Everything that has to be green before a commit, in the order that fails fastest.
#
# The list you would otherwise have to remember — CI runs exactly this
# (.github/workflows/check.yml), and so should you before a commit: the pieces are easy to
# *half*-run. Two traps in particular:
#
#   * `tsc --noEmit` checks **nothing** in this Vite template (it uses project references).
#     The real check is `pnpm typecheck`, i.e. `tsc -b`.
#   * The Playwright specs and `playwright.config.ts` are not covered by the web project at
#     all. They have their own tsconfig at the repo root — which is the only thing that
#     catches a config option that has silently moved between Playwright versions
#     (docs/gotchas/playwright-moved-reducedmotion-into-contextoptions.md).
#
# The e2e suite is deliberately NOT run here: it needs servers (scripts/dev-stack.sh) and
# throwaway databases, so it is a separate step — CI's job `e2e`.
#
#   scripts/check.sh          # everything
#   scripts/check.sh --fast   # skip the backend test suite (~40 s)
#   scripts/check.sh --reuse  # nothing, if this exact tree already passed everything
#
# Two lanes run side by side — the Python steps and the web steps — each in its order;
# a step's output is printed as one block when it finishes, so lanes never interleave.
# A full green run leaves a stamp in .git/ naming the commit and the working tree it
# vouches for; `--reuse` (scripts/deploy.py) skips the run when nothing has changed since.
set -euo pipefail

cd "$(dirname "$0")/.."
export UV_CACHE_DIR="${UV_CACHE_DIR:-${TMPDIR:-/tmp}/uv-cache}"

fast=false reuse=false
for arg in "$@"; do
  case "$arg" in
    --fast) fast=true ;;
    --reuse) reuse=true ;;
    *) printf 'usage: scripts/check.sh [--fast | --reuse]\n' >&2; exit 2 ;;
  esac
done

# What a green run vouches for: the commit and every byte on top of it — staged, unstaged
# and untracked — so that any edit, however small, makes the stamp stale.
fingerprint() {
  # The tree, not the commit: GitHub's merge commit of a branch that was up to date with
  # main has the branch's tree, and must not run everything again at `deploy.py staging`.
  { git rev-parse 'HEAD^{tree}'
    git status --porcelain=v1 -z --untracked-files=all
    git diff HEAD --binary
    git ls-files -z -o --exclude-standard | xargs -0 -r sha256sum
  } | sha256sum | cut -d' ' -f1
}
stamp="$(git rev-parse --git-path sbl-check-passed)"
before="$(fingerprint)"
if $reuse; then
  if [[ -f "$stamp" ]] && read -r passed commit when < "$stamp" && [[ "$passed" == "$before" ]]; then
    printf '\033[32mreusing the earlier result\033[0m — check.sh passed on %s with this exact tree at %s\n' \
      "${commit:0:7}" "$when"
    exit 0
  fi
  printf 'no green run of this exact tree on record — running everything\n'
fi
# The latest run's verdict is the one on record: a red run of a tree that passed before
# leaves nothing to reuse.
rm -f "$stamp"

# Steps print their output to a file, then the whole block at once: with two lanes, a live
# stream would interleave mid-line. The lock keeps two blocks finishing together apart.
logs="$(mktemp -d)"
trap 'rm -rf "$logs"' EXIT
# pnpm, vitest and pytest drop their colours when writing to a file; keep them for a terminal.
[[ -t 1 ]] && export FORCE_COLOR=1 PY_COLORS=1
step() {
  local name="$1"; shift
  local log="$logs/${name// /-}.log" start=$SECONDS status=ok
  "$@" > "$log" 2>&1 < /dev/null || status=FAILED
  [[ "$status" == ok ]] || printf '%s\n' "$name" >> "$logs/failed"
  {
    flock 9
    printf '\n\033[1m▸ %s\033[0m\n' "$name"
    cat "$log"
    printf '  %s (%ds)\n' "$status" $((SECONDS - start))
  } 9> "$logs/lock"
}

# A freshly started dev container accepts connections a few seconds before it answers
# them ("the database system is starting up"); wait for it rather than fail the suite.
# The same server the suite's conftest.py uses.
wait_for_postgres() {
  (cd api && uv run python - <<'EOF'
import asyncio, os, time

import asyncpg
from sqlalchemy.engine import make_url

url = make_url(os.environ.get("SBL_TEST_DATABASE_URL", "postgresql+asyncpg://sbl:sbl@localhost:5432/sbl"))
dsn = url.set(drivername="postgresql").render_as_string(hide_password=False)


async def main() -> None:
    deadline = time.monotonic() + 30
    waiting = False
    while True:
        try:
            await (await asyncpg.connect(dsn, timeout=5)).close()
            return
        except (OSError, asyncpg.CannotConnectNowError) as error:
            if time.monotonic() > deadline:
                raise SystemExit(f"no Postgres at {url.host}:{url.port} after 30 s: {error}")
            if not waiting:
                print(f"waiting up to 30 s for Postgres at {url.host}:{url.port}: {error}")
                waiting = True
            await asyncio.sleep(1)


asyncio.run(main())
EOF
  )
}

run_pytest() { wait_for_postgres && (cd api && uv run pytest -q -n auto --maxprocesses=8); }

python_lane() {
  step "docs"            python3 scripts/check-docs.py
  # The agent sandbox shows a denied path as an empty file; staged, it would overwrite real
  # configuration elsewhere with nothing (.gitignore, "Claude Code's local state").
  step "claude files"    bash -c '! git ls-files -co --exclude-standard .claude | xargs -r -d "\\n" find 2>/dev/null -maxdepth 0 -type f -empty | grep .'
  # A secrets file committed decrypted, or not re-keyed after .sops.yaml changed. No key
  # needed; a uv script, so it brings its own pyyaml.
  step "sops"            scripts/check-sops.py
  step "ruff"            bash -c 'cd api && uv run ruff check .'
  # One process per core (pytest-xdist): each worker imports conftest.py and so gets a
  # database and an uploads directory of its own — on compose.dev.yml's Postgres, which must
  # be running (`docker compose -f compose.dev.yml up -d db`; SBL_TEST_DATABASE_URL for another).
  # At most 8 (run_pytest): every worker migrates and seeds its own database first (~25 s),
  # and beside the web lane 12 workers ran slower than 8 (170 s vs 147 s, 12 threads, 7 GB).
  $fast || step "pytest" run_pytest
}

# In their old order, one after another: `web typecheck` and `web build` both run `tsc -b`,
# which writes the same tsbuildinfo files (web/node_modules/.tmp/), so they must not overlap.
# The whole lane is shorter than pytest, so splitting it further would gain nothing.
web_lane() {
  step "web typecheck"   bash -c 'cd web && pnpm typecheck'
  step "web unit"        bash -c 'cd web && pnpm test'
  step "web i18n"        bash -c 'cd web && pnpm check:i18n'
  # A shade class (`text-slate-500`) has one value; a page naming one breaks in the other theme.
  step "web colours"     bash -c 'cd web && pnpm check:colours'
  # A PNG screenshot or JPEG portrait is several times the WebP it could be (Story B-23).
  step "web pictures"    bash -c 'cd web && pnpm check:pictures'
  # A list asked for whole and narrowed in the browser stops at its hundredth row (#90).
  step "web lists"       bash -c 'cd web && pnpm check:lists'
  step "web lint"        bash -c 'cd web && pnpm lint'
  step "web build"       bash -c 'cd web && pnpm build'
  # What a guest's first page load downloads: an office module imported into a public page
  # or an eager glob shows up here (REVIEW_2027-01 F.5).
  step "web bundle"      bash -c 'cd web && pnpm check:bundle'
  step "spec typecheck"  pnpm typecheck
  step "specs load"      pnpm e2e:list
}

started=$SECONDS
python_lane & python_pid=$!
web_lane & web_pid=$!
# A lane only fails if the script itself broke (a step's failure is recorded, not raised).
wait "$python_pid" || printf '%s\n' "python lane" >> "$logs/failed"
wait "$web_pid" || printf '%s\n' "web lane" >> "$logs/failed"
failed=()
[[ -f "$logs/failed" ]] && mapfile -t failed < "$logs/failed"

printf '\n'
if (( ${#failed[@]} )); then
  printf '\033[31m%d failed: %s\033[0m\n' "${#failed[@]}" "$(IFS=,; printf '%s' "${failed[*]}" | sed 's/,/, /g')"
  exit 1
fi
# Stamped only for a full run on a tree that did not change while it ran.
if ! $fast; then
  if [[ "$(fingerprint)" == "$before" ]]; then
    printf '%s %s %s\n' "$before" "$(git rev-parse HEAD)" "$(date -Iseconds)" > "$stamp"
  else
    printf 'the tree changed during the run — no stamp for scripts/deploy.py to reuse\n'
  fi
fi
printf '\033[32mall green\033[0m in %ds — e2e still needs: scripts/dev-stack.sh --workers 4, then playwright test\n' $((SECONDS - started))
