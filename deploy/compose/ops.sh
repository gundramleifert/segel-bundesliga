#!/usr/bin/env bash
# The server's own chores: backups to Borg and the alerts — docs/deploy-server.md § Backups,
# § Watching it (REVIEW_2027-01 O.1–O.4). Run by the systemd timers in systemd/, as `sbl`.
#
#   ops.sh backup            nightly: production's database and uploads into the Borg
#                            repository, prune it, drop old deploy backups in ~/backup
#   ops.sh check             weekly: borg check, and the newest archive's dump read back
#   ops.sh disk              hourly: mail when the disk is over DISK_ALERT_PERCENT, or when
#                            no backup has succeeded for over a day
#   ops.sh init              once: create the Borg repository (encrypted, repokey)
#   ops.sh list              the archives
#   ops.sh extract DIR [ARCHIVE]   an archive (the newest by default) into DIR/nightly —
#                            the first step of a restore
#
# Settings, in production's deploy/compose/.env (none of them secret):
#   BORG_REPO           e.g. ssh://u123456@u123456.your-storagebox.de:23/./sbl
#   BORG_RSH            e.g. ssh -i /home/sbl/.ssh/borg_ed25519 -o BatchMode=yes (no ~: not expanded)
#   ALERT_EMAIL         who is mailed (through the api's SMTP settings); empty: nobody
#   DISK_ALERT_PERCENT  85 unless set
# The passphrase: BORG_PASSPHRASE in deploy/compose/prod.sops.env.
set -euo pipefail

PROD_DIR="${PROD_DIR:-$HOME/sbl}"
BACKUPS="${BACKUPS:-$HOME/backup}"
KEEP_DEPLOY_BACKUPS="${KEEP_DEPLOY_BACKUPS:-3}" # ~/backup/<date-time>/ of deploy.sh prod
STALE_HOURS="${STALE_HOURS:-26}"

self="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"
compose_dir="$PROD_DIR/deploy/compose"
env_file="$compose_dir/.env"
secrets="$compose_dir/prod.sops.env"
stamp="$BACKUPS/last-success" # when the last backup reached Borg
archives="sbl-*"

die() { printf 'ops.sh: %s\n' "$*" >&2; exit 1; }

# A setting of production's .env, its quotes taken off — read, never sourced: a JSON list
# with spaces in it is not shell.
setting() {
  [[ -f $env_file ]] || return 0
  sed -n "s/^$1=//p" "$env_file" | tail -n1 | sed -e 's/^"\(.*\)"$/\1/' -e "s/^'\(.*\)'$/\1/"
}

stack() { SECRETS="$secrets" "$compose_dir/compose.sh" "$@"; }

# Mails problem $1 (disk, backup, stale) with stdin as its detail, through the api image's
# SMTP settings (app/mail.py, `--alert`); `run`, not `exec`, so it works with the api down.
alert() {
  local to detail
  to=$(setting ALERT_EMAIL)
  detail=$(cat)
  printf 'ops.sh: ALERT %s\n%s\n' "$1" "$detail" >&2
  [[ -n $to ]] || { echo "ops.sh: no ALERT_EMAIL in $env_file, nobody is told" >&2; return 0; }
  printf '%s\n' "$detail" | stack run --rm --no-deps -T api python -m app.mail --alert "$to" --problem "$1" \
    || echo "ops.sh: the alert could not be mailed" >&2
}

# True once a day per kind, so the hourly disk check mails once, not 24 times.
first_today() {
  local file="$BACKUPS/.alerted-$1"
  [[ $(cat "$file" 2>/dev/null) == "$(date +%F)" ]] && return 1
  mkdir -p "$BACKUPS"; date +%F > "$file"
}

borg_env() {
  command -v borg >/dev/null || die "borg is not installed: apt install borgbackup"
  BORG_REPO=$(setting BORG_REPO)
  [[ -n $BORG_REPO ]] || die "no BORG_REPO in $env_file — docs/deploy-server.md § Backups"
  export BORG_REPO
  local rsh; rsh=$(setting BORG_RSH)
  if [[ -n $rsh ]]; then export BORG_RSH=$rsh; fi
  # Borg asks this command for the passphrase, so it is never in the environment or a file.
  export BORG_PASSCOMMAND="$self passphrase"
}

passphrase() {
  local value
  value=$(sops decrypt "$secrets" | sed -n 's/^BORG_PASSPHRASE=//p')
  [[ -n $value ]] || die "no BORG_PASSPHRASE in $secrets"
  printf '%s\n' "$value"
}

newest() { borg list --short --last 1 --glob-archives "$archives"; }

do_backup() {
  borg_env
  local dir="$BACKUPS/nightly"
  rm -rf "$dir"
  # The same copy deploy.sh takes before a release: pg_dump and every upload.
  PROD_DIR=$PROD_DIR "$compose_dir/deploy.sh" backup "$dir"
  # The settings too (not secret, but needed to rebuild the machine).
  cp "$env_file" "$dir/prod.env"
  cd "$BACKUPS"
  # 1 is a warning (a file changed while read), not a failure.
  borg create --stats --compression zstd,6 "::sbl-{now:%Y-%m-%dT%H%M}" nightly || [[ $? -eq 1 ]]
  borg prune --list --glob-archives "$archives" --keep-daily 7 --keep-weekly 4 --keep-monthly 12
  borg compact
  # Deploy backups stay on the machine for a quick way back; only the newest few (O.3).
  local old=()
  mapfile -t old < <(find "$BACKUPS" -mindepth 1 -maxdepth 1 -type d -name '20*' | sort | head -n -"$KEEP_DEPLOY_BACKUPS")
  if ((${#old[@]})); then rm -rf -- "${old[@]}"; echo "removed ${#old[@]} old deploy backups"; fi
  date -Is > "$stamp"
}

do_check() {
  borg_env
  borg check
  local last; last=$(newest)
  [[ -n $last ]] || die "the repository holds no archive"
  # The newest dump read back by pg_restore: it is whole and Postgres understands it.
  borg extract --stdout "::$last" nightly/db.dump | stack exec -T db pg_restore --list > /dev/null
  echo "$last: its database dump reads back"
}

do_disk() {
  local limit; limit=$(setting DISK_ALERT_PERCENT); limit=${limit:-85}
  local full
  full=$(df -P / "$HOME" /var/lib/docker 2>/dev/null | awk -v limit="$limit" 'NR>1 { p=$5; sub("%","",p); if (p+0 >= limit) print }' | sort -u)
  if [[ -n $full ]] && first_today disk; then
    { echo "Over ${limit} %:"; echo "$full"; echo; df -h / "$HOME" /var/lib/docker 2>/dev/null; } | alert disk
  fi
  # A heartbeat for the nightly backup: nothing reached Borg for over a day. Only once a
  # repository is set up — before that there is nothing to miss.
  if [[ -n $(setting BORG_REPO) ]] && [[ -z $(find "$stamp" -mmin -$((STALE_HOURS * 60)) 2>/dev/null) ]] && first_today stale; then
    echo "Last backup: $(cat "$stamp" 2>/dev/null || echo never) — journalctl -u sbl-backup" | alert stale
  fi
}

# A chore whose failure is mailed: run as a child, so `set -e` holds inside it (it does not
# in a function called from an `if`), its output kept for the mail.
guarded() { # $1 the chore
  mkdir -p "$BACKUPS"
  local log="$BACKUPS/$1.log"
  if ! "$self" "_$1" > "$log" 2>&1; then
    cat "$log"
    { echo "ops.sh $1 failed on $(hostname):"; echo; tail -n 40 "$log"; } | alert backup
    exit 1
  fi
  cat "$log"
}

case "${1:-}" in
  backup | check) guarded "$1" ;;
  _backup) do_backup ;;
  _check) do_check ;;
  disk) do_disk ;;
  passphrase) passphrase ;;
  init)
    borg_env
    borg init --encryption=repokey-blake2
    echo "Now keep the key outside this machine as well: borg key export --paper :: (docs/deploy-server.md § Backups)"
    ;;
  list) borg_env; borg list --glob-archives "$archives" ;;
  extract)
    [[ -n ${2:-} ]] || die "usage: ops.sh extract DIR [ARCHIVE]"
    borg_env
    archive=${3:-$(newest)}
    mkdir -p "$2" && cd "$2"
    borg extract --list "::$archive"
    echo "extracted $archive into $2/nightly — next: docs/deploy-server.md § Backups, Restoring"
    ;;
  *) die "usage: ops.sh backup | check | disk | init | list | extract DIR [ARCHIVE]" ;;
esac
