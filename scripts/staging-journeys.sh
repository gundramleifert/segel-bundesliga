#!/usr/bin/env bash
# Walks the browser journeys tagged @staging against https://staging.deutsche-segelliga.de
# — the real site on a copy of production's data, signing in with the codes it mails.
#
#   scripts/staging-journeys.sh                  # every @staging journey
#   scripts/staging-journeys.sh --grep @J-11     # one of them (extra Playwright arguments)
#
# The mail is read from staging's own Mailpit, which listens on the server's loopback only
# (docs/deploy-server.md § Staging's mailbox): this opens an SSH tunnel to it for the run
# and closes it afterwards. The same tunnel reaches staging's fake SAP Sailing (§ Staging's
# SAP Sailing), where journey J-10 "sails" its act as SAP's race committee would — no
# password, as for the mailbox. The league office is the address staging's SBL_ADMIN_EMAILS
# names for the journeys. What a run creates — a club, people at example.com — stays on
# staging until the next deploy copies production again.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SERVER="${SBL_SERVER:-sbl@178.104.43.254}"
REMOTE_PORT="${STAGING_MAILPIT_PORT:-8026}"
LOCAL_PORT="${LOCAL_MAILPIT_PORT:-18026}"
REMOTE_SAP_PORT="${STAGING_SAP_FAKE_PORT:-8027}"
LOCAL_SAP_PORT="${LOCAL_SAP_FAKE_PORT:-18027}"
SOCKET="$(mktemp -u "${TMPDIR:-/tmp}/staging-mailpit.XXXXXX")"

ssh -f -N -M -S "$SOCKET" -o ExitOnForwardFailure=yes \
  -L "127.0.0.1:$LOCAL_PORT:127.0.0.1:$REMOTE_PORT" \
  -L "127.0.0.1:$LOCAL_SAP_PORT:127.0.0.1:$REMOTE_SAP_PORT" "$SERVER"
trap 'ssh -S "$SOCKET" -O exit "$SERVER" 2>/dev/null || true' EXIT

curl -sf -o /dev/null "http://127.0.0.1:$LOCAL_PORT/mail/api/v1/info" \
  || { echo "staging's Mailpit does not answer — docs/deploy-server.md § Staging's mailbox" >&2; exit 1; }

# The mailbox keeps every run's mails, and past a few hundred the journeys' lookups time
# out (2026-12-23: 554 mails, J-5 and J-8 red with their mail in the box). Each run starts
# with the test addresses' mails gone — only `@example.com`; a tester's real mail stays.
curl -sf -o /dev/null -X DELETE "http://127.0.0.1:$LOCAL_PORT/mail/api/v1/search?query=to:example.com" \
  || echo "could not clear the test mails in staging's Mailpit — walking on" >&2

# Without the fake (profile `sapfake` off) J-10 skips itself, saying so; the rest walk on.
curl -sf -o /dev/null "http://127.0.0.1:$LOCAL_SAP_PORT/gwt/status" \
  || echo "staging's SAP fake does not answer — J-10 will be skipped (docs/deploy-server.md § Staging's SAP Sailing)" >&2

cd "$ROOT"
E2E_BASE_URL="${E2E_BASE_URL:-https://staging.deutsche-segelliga.de}" \
MAILPIT_URL="http://127.0.0.1:$LOCAL_PORT/mail" \
SAP_FAKE_URL="http://127.0.0.1:$LOCAL_SAP_PORT" \
JOURNEY_ADMIN="${JOURNEY_ADMIN:-journeys@sbl.example.com}" \
  node_modules/.bin/playwright test --grep @staging --project chromium --workers "${STAGING_WORKERS:-1}" "$@"
