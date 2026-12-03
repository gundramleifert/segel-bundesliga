#!/usr/bin/env bash
# Walks the browser journeys tagged @staging against https://staging.deutsche-segelliga.de
# — the real site on a copy of production's data, signing in with the codes it mails.
#
#   scripts/staging-journeys.sh                  # every @staging journey
#   scripts/staging-journeys.sh --grep @J-11     # one of them (extra Playwright arguments)
#
# The mail is read from staging's own Mailpit, which listens on the server's loopback only
# (docs/deploy-server.md § Staging's mailbox): this opens an SSH tunnel to it for the run
# and closes it afterwards. The league office is the address staging's SBL_ADMIN_EMAILS
# names for the journeys. What a run creates — a club, people at example.com — stays on
# staging until the next deploy copies production again.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SERVER="${SBL_SERVER:-sbl@178.104.43.254}"
REMOTE_PORT="${STAGING_MAILPIT_PORT:-8026}"
LOCAL_PORT="${LOCAL_MAILPIT_PORT:-18026}"
SOCKET="$(mktemp -u "${TMPDIR:-/tmp}/staging-mailpit.XXXXXX")"

ssh -f -N -M -S "$SOCKET" -o ExitOnForwardFailure=yes \
  -L "127.0.0.1:$LOCAL_PORT:127.0.0.1:$REMOTE_PORT" "$SERVER"
trap 'ssh -S "$SOCKET" -O exit "$SERVER" 2>/dev/null || true' EXIT

curl -sf -o /dev/null "http://127.0.0.1:$LOCAL_PORT/mail/api/v1/info" \
  || { echo "staging's Mailpit does not answer — docs/deploy-server.md § Staging's mailbox" >&2; exit 1; }

cd "$ROOT"
E2E_BASE_URL="${E2E_BASE_URL:-https://staging.deutsche-segelliga.de}" \
MAILPIT_URL="http://127.0.0.1:$LOCAL_PORT/mail" \
JOURNEY_ADMIN="${JOURNEY_ADMIN:-journeys@sbl.example.com}" \
  node_modules/.bin/playwright test --grep @staging --project chromium --workers "${STAGING_WORKERS:-1}" "$@"
