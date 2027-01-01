# Running the site on a server

The site on one machine of our own, with Docker Compose: Postgres, the API, the SPA
behind Caddy, and SeaweedFS for the uploads. This page is the runbook: what the machine
needs, the first installation, updates, backups, alerts and what to watch. **What the owner
still has to do on the server is listed in § Open on the server.**
`deploy/compose/README.md` is the reference for the stack itself (services, settings,
secrets, storage).

## Read this first — the seed still holds test accounts

**The first start also seeds the test system.** `db-setup` runs `app.seed_test_setup --if-empty`
(`deploy/compose/api-init.sh`) on an empty database: the real seasons (results, news,
pictures) — and also the test accounts of `app/seed_users.py` (`@….example.com`). A seed without them is the next step of
`docs/PLAN_SEEDING.md` (S-0), and it ends there. **Updates keep the data** (since 2026-11-19): the
migrations chain on the baseline the server was installed with — § Migrations.

## Our server

One machine runs **production and staging** side by side, each a Compose stack of its own
(project name, containers, volumes, images, secrets), behind the host's Caddy.

| | Production | Staging |
|---|---|---|
| Site | **https://deutsche-segelliga.de** (`www.` redirects) | **https://staging.deutsche-segelliga.de** |
| Clone | `~/sbl` | `~/sbl-staging` |
| Secrets | `deploy/compose/prod.sops.env` | `deploy/compose/staging.sops.env` |
| `.env` | `WEB_PORT=127.0.0.1:8080`, `S3_PORT=127.0.0.1:8333` | `COMPOSE_PROJECT_NAME=segelliga-staging`, `WEB_PORT=127.0.0.1:8081`, `S3_PORT=127.0.0.1:8334`, `SBL_ENVIRONMENT=staging`, `SBL_SMTP_HOST=mailpit` (§ Staging's mailbox) |
| Data | its own, kept across every update | **a copy of production's**, taken anew on every deploy |

- **Machine:** `segelliga-1` at Hetzner, **`178.104.43.254`** (no alias in `~/.ssh/config`,
  use the IP). `ssh sbl@178.104.43.254` for everything here — user `sbl`, docker group,
  your own key; `root@` only for the host (Caddy, packages).
- **HTTPS:** Caddy on the host (systemd), `/etc/caddy/Caddyfile`: each domain →
  `reverse_proxy` to its stack's `WEB_PORT`. It stays on the host and not in a stack
  because two stacks share ports 80 and 443.
  **HTTP/3 is off** (`servers { protocols h1 h2 }` in its global block, 2026-12-30): over
  UDP, pages stalled for a visitor whose network passes UDP badly — nothing reached the
  API, and with QUIC disabled in the browser it was fast; the host's UDP buffers are also
  below what quic-go asks for. HTTP/2 serves everyone.
- **Staging is red.** `SBL_ENVIRONMENT=staging` in its `.env` paints every page's top bar
  red and names it there. The web container's Caddy hands the value to the SPA as
  `/environment.js` when it starts — not built in, since production runs staging's images.
- **Staging mails nobody.** Its database holds production's real people, so every mail it
  sends lands in its own Mailpit (§ Staging's mailbox), read at
  https://staging.deutsche-segelliga.de/mail/. No dev login either — `compose.yaml` fixes it
  off.
- **Headers and the visitor's address** (REVIEW_2027-01 L.1, B.4): the web container's
  Caddy (`deploy/compose/Caddyfile`) sends HSTS, `nosniff`, a referrer policy, framing
  refused, and a Content-Security-Policy as **Report-Only** — enforce it (rename the header)
  once a browser's console on the live site shows no reports. It trusts `X-Forwarded-For`
  from private addresses only (the host's Caddy over Docker's bridge) and hands the api the
  one resolved address; uvicorn believes it only from Docker's networks
  (`SBL_FORWARDED_ALLOW_IPS`, `api.Dockerfile`). Check after a release:
  `curl -sI https://deutsche-segelliga.de/ | grep -i -e strict -e content-security`.
  **Confirm the address on staging** (B.4): from your own machine
  `curl -s -o /dev/null 'https://staging.deutsche-segelliga.de/api/series?b4=check'`, then
  on the server `docker logs --since 2m segelliga-staging-api-1 2>&1 | grep b4=check` — the
  address in front of the request must be your machine's public address, not a `172.…` or
  `10.…` one. The limits that must hold across the API's processes (sign-in codes,
  registrations, OAuth client registrations, failed sign-ins) are counted in Postgres; only
  the MCP message rate (`SBL_MCP_RATE_PER_SECOND`, `SBL_MCP_BURST`) is per process, so a
  client may reach `SBL_API_WORKERS` times it.
- **No mail server, no start.** Outside development (`SBL_DEBUG=false`, the stack's
  default) the API refuses to start without `SBL_SMTP_HOST`, and never writes a code to
  its log (Story Z-1, `app/mail.py::require_mail_server`).

### Deploying — a release candidate on staging, then the release

Every change reaches production as a **release**: a tag `vX.Y.Z` on `main`, preceded by a
**release candidate** `vX.Y.Z-rc.N` on the same commit that staging has run. Both are
**annotated** tags (who, when, a message), so `git describe` names them; production only
ever takes a release, never an rc. The footer of every page shows what runs: *Version
0.1.0* in production, *Version 0.1.0-rc.7 · 1b2d26a* on staging — `deploy.sh` writes `SBL_VERSION` and `SBL_COMMIT` to the stack's `.env`
when it starts it, and the web container hands them out with `SBL_ENVIRONMENT`.
`scripts/deploy.py` (a uv script with a Typer CLI) does it from your machine; the server
side, `deploy/compose/deploy.sh`, **refuses** production for anything staging has not
passed on a copy of the real data — so a migration has always run once on that data
before it touches production.

```bash
scripts/deploy.py status            # what prod and staging run: tag, image, migration
scripts/deploy.py staging 1.2.0     # CI green (else check.sh), tag v1.2.0-rc.N on main, run it on staging
#   try it on https://staging.deutsche-segelliga.de; broken → fix on main, the same command again (rc.N+1)
scripts/deploy.py prod              # tag v1.2.0 on the commit staging passed, deploy it
scripts/deploy.py logs staging api  # the last lines of a service's log
```

`staging` wants `main` checked out and pushed (a tag names what origin has). **When
GitHub's CI passed on exactly that commit** — `check` and every `e2e (n/4)` shard, waited
for while they still run — it runs nothing again and says so (decided 2026-12-31: the same
list a second time cost 10–15 minutes a deploy); otherwise it runs
`scripts/check.sh --reuse` unless `--no-check` — which skips the run, and says so, when
check.sh already passed on exactly this tree (its stamp in `.git/`; since 2026-12-22 the tree,
not the commit, so GitHub's merge commit of an up-to-date branch is not checked twice) —, picks the next `rc.N`, and pushes the tag. On the
server it runs `deploy.sh` **as that tag has it** (`git show <tag>:…` into a temporary
file — never the copy in a clone it is about to check out). `deploy.sh staging` takes
production's database (`pg_dump`) and uploads, empties staging, restores them, builds the
rc **on the server** — the images carry their commit as the label
`org.opencontainers.image.revision` — starts it (`db-setup` migrates) and records in
`~/staging-passed` the rc, its commit and the Alembic revision it reached. Then it
**walks the journeys on staging** (`scripts/staging-journeys.sh`, three at a time,
`STAGING_WORKERS` sets fewer, with the specs of the staged commit — it refuses from a
checkout whose `e2e/` differs) and, green, records the rc in `~/staging-journeys-passed`
(since 2026-12-03; at staging rather than at prod since 2026-12-22, so they are walked once).

`prod` reads `~/staging-passed`, walks the journeys only if that rc's are not
recorded (an rc staged earlier, or a walk that was red or cut short); then it tags the release on that commit and
runs `deploy.sh prod`: it refuses unless the journeys passed for that rc, the release is
that commit and staging still runs it at that revision, from images built from it; then it backs production up into
`~/backup/<date-time>/` (database and uploads), checks the commit out, **re-tags staging's
images as production's** — nothing is built again, production runs the very images
staging ran — starts them and checks production reached the same revision.

Without the tool, the same by hand: `git tag v1.2.0-rc.1 && git push origin v1.2.0-rc.1`,
then on the server `bash <(git -C ~/sbl-staging show v1.2.0-rc.1:deploy/compose/deploy.sh)
staging v1.2.0-rc.1` after a `git -C ~/sbl-staging fetch --tags`; likewise `prod v1.2.0`.

**Versions:** `X` for a change people must learn anew, `Y` for a new feature or a
migration, `Z` for a fix. A staging run takes ~5 minutes (the build), a production run ~1.

**When it fails:** a failed migration leaves the old schema (Postgres runs it in one
transaction) — fix it on `main`, a new rc. Restore a backup (§ Backups) only if data was
damaged. **Never `down -v` on this machine** — it deletes a stack's database and uploads.

### Setting up staging (done once, 2026-11-19)

```bash
ssh sbl@178.104.43.254
git clone -q https://github.com/gundramleifert/segel-bundesliga.git ~/sbl-staging
cd ~/sbl-staging/deploy/compose && cp ~/sbl/deploy/compose/.env .env
# in .env: COMPOSE_PROJECT_NAME=segelliga-staging, WEB_PORT=127.0.0.1:8081,
# S3_PORT=127.0.0.1:8334, SBL_SITE_URL and SBL_CORS_ORIGINS to the staging domain,
# SBL_ENVIRONMENT=staging, and the mailbox below (§ Staging's mailbox)
```

The DNS record `staging.deutsche-segelliga.de A 178.104.43.254`, and as `root` a block in
`/etc/caddy/Caddyfile` — `staging.deutsche-segelliga.de { reverse_proxy 127.0.0.1:8081 }` —
then `systemctl reload caddy`.

### Staging's mailbox (since 2026-12-01)

Staging sends every mail to its own Mailpit (`compose.yaml`, service `mailpit`) instead of
logging the code: it runs on a copy of production, real addresses included, and must never
mail anyone — and the browser journeys (`e2e/onboarding.spec.ts`) need to read the codes and
links the site sends, the real way, without a back door in the code. In staging's `.env`:

```bash
COMPOSE_PROFILES=seaweedfs,mailpit
MAILPIT_PORT=127.0.0.1:8026        # the host's loopback only
SBL_SMTP_HOST=mailpit
SBL_SMTP_PORT=1025
SBL_SMTP_STARTTLS=false
SBL_SMTP_SSL=false
SBL_ADMIN_EMAILS=[…, "journeys@sbl.example.com"]   # the journeys' league office
MAILPIT_WEBROOT=/mail/             # its pages under /mail/ (below)
# The journeys sign in by code many times from one machine: the sign-in limits (Stories
# Z-1, Z-4) are off on staging, whose mail never leaves Mailpit.
SBL_SIGN_IN_PER_ADDRESS_15MIN=0
SBL_SIGN_IN_PER_ADDRESS_DAY=0
SBL_SIGN_IN_PER_CLIENT_15MIN=0
SBL_SIGN_IN_PER_CLIENT_DAY=0
```

**To read staging's mail: https://staging.deutsche-segelliga.de/mail/** (since
2026-12-01, under `/mail/` since 2026-12-02, so trying things out needs no tunnel) — behind a password, because the copy of
production holds real people's addresses: the host's `/etc/caddy/Caddyfile` routes
`/mail*` to `127.0.0.1:8026` inside `basicauth` (user `staging`, the bcrypt hash only
on the server; `caddy hash-password` to change it). Mailpit itself still listens on the
host's loopback only.
`scripts/staging-journeys.sh` still goes through an SSH tunnel to it (no password needed) and walks the journeys tagged `@staging`
against https://staging.deutsche-segelliga.de. What they create (a club, people with
`example.com` addresses) stays until the next staging deploy copies production again.
Production never has the profile, so its `SBL_SMTP_HOST` stays the real mail server.

### Staging's SAP Sailing (since 2026-12-02)

Staging scores acts on SAP against a fake of it (`api/sap_fake/`, compose service
`sap-fake`, docs/decisions.md § A fake SAP Sailing): an organizer chooses SAP, sends the act,
and on **https://staging.deutsche-segelliga.de/sap/** (the mailbox's password) "sails"
its races; the site takes the results at its next poll, every 20 seconds. The fake keeps
everything in memory — each deploy starts it empty, as it copies the database afresh. In
staging's `.env`:

```bash
COMPOSE_PROFILES=seaweedfs,mailpit,sapfake
SAP_FAKE_PORT=127.0.0.1:8027       # the host's loopback only
SBL_SAP_BASE_URL=http://sap-fake:8890/sailingserver/api
SBL_SAP_USER=staging               # any: the fake asks for no password
SBL_SAP_PASSWORD=staging
SBL_SAP_BOATS={"BLACK":"fake-black","GREEN":"fake-green","DARKBLUE":"fake-darkblue","RED":"fake-red","GRAY":"fake-gray","ORANGE":"fake-orange"}
```

and in the host's `/etc/caddy/Caddyfile`, inside the staging block, `handle_path /sap/*`
with the mailbox's `basicauth`, `rewrite / /fake/` (so `/sap/` opens the fake's page) and
`reverse_proxy 127.0.0.1:8027` (the fake runs with
`--root-path /sap`, so its page links stay under it). The credit under an act's results
points at `http://sap-fake:8890`, the address the api knows — on staging only.
`scripts/staging-journeys.sh` reaches the fake through its SSH tunnel too (the host's
`127.0.0.1:8027`, locally `:18027`, `SAP_FAKE_URL`), where the walk of journey J-10 sails
its act as SAP's race committee would — no password needed; without the profile the walk
skips itself, saying so.
Production never has the profile and keeps SAP unconfigured until SAP gives us its server. `deploy.sh prod`
refuses while production's `.env` names the mailbox or the fake (`staging_only`).

## Migrations

`db-setup` runs `alembic upgrade head` on every `up`. The chain starts at
`7133017ca682_initial_schema.py`, the schema the server was installed with — **frozen**:
never edited, never regenerated (`tests/unit/test_migrations.py` checks its hash). A model
change ships with a new migration in the same commit:

1. Change the model.
2. In `api/`, against a database at the current head (the dev database after
   `uv run python -m app.seed_test_setup`):
   `uv run alembic revision --autogenerate -m "what changes, in a sentence"`. Read what it
   wrote: autogenerate misses renames (it drops and adds — the data is lost) and server
   defaults; a new required column needs a default or a data step for the rows already
   there. Fill `downgrade()` too.
3. `uv run pytest tests/unit/test_migrations.py` — red if models and migrations differ.
4. It runs on a copy of production on staging before production (§ Deploying), always.

## What the machine needs

| | |
|---|---|
| CPU, RAM | 2 cores, **4 GB** RAM for production and staging side by side (one stack alone runs in 2 GB). Idle a stack uses ~300 MB, each of the `SBL_API_WORKERS` api processes ~150–250 MB; a picture upload is resized in memory, and staging's build (~5 minutes of uv and pnpm) runs on the same machine. |
| Disk | 10 GB to start: the images (~2 GB), Postgres, the uploads in SeaweedFS, the local copies in `~/backup` (the nightly one and the newest three deploy backups, § Backups). |
| Software | Docker Engine with the Compose plugin (v2.20 or newer — `required: false` in `depends_on`), git, [sops](https://github.com/getsops/sops) 3.7 or newer, [Borg](https://www.borgbackup.org/) 1.2 or newer (`apt install borgbackup`). |
| Network | Outbound HTTPS for the build (pnpm, PyPI, GitHub) and the first seed (35 pictures from SmugMug); outbound SMTP (port 587) for mail; outbound SSH to the Borg repository (port 23 for a Hetzner Storage Box). |

## First installation

**1. A key for the server.** sops decrypts with an SSH key and needs the private key as
a file. Give the server its own key, so it reads only the secrets meant for it:

```bash
# on the server, as the user that will run the stack
ssh-keygen -t ed25519 -f ~/.ssh/id_ed25519 -N "" -C "sbl-server"
cat ~/.ssh/id_ed25519.pub
```

**2. Its own secrets file** (on your machine, as a recipient). Each installation has its
own `*.sops.env` beside `secrets.sops.env`; give it a rule in `.sops.yaml` naming you
and the server, so neither your laptop's file nor the server's opens the other:

```yaml
# .sops.yaml
keys:
  - &gundram "ssh-ed25519 AAAA… Gundram Leifert"
  - &server  "ssh-ed25519 AAAA… sbl-server"
creation_rules:
  - path_regex: deploy/compose/prod\.sops\.env$
    age: [*gundram, *server]
  - path_regex: deploy/compose/[^/]*\.sops\.env$   # stays last: the first match wins
    age: [*gundram]
```

```bash
sops deploy/compose/prod.sops.env   # opens an empty file in $EDITOR, encrypts it on save
```

with real values — generate each with
`python3 -c "import secrets; print(secrets.token_urlsafe(48))"`:

```dotenv
POSTGRES_PASSWORD=…
SBL_JWT_SECRET=…
S3_ACCESS_KEY=…
S3_SECRET_KEY=…
SBL_SMTP_PASSWORD=
```

Commit `.sops.yaml` and `prod.sops.env`; `scripts/check-sops.py` (in `scripts/check.sh`)
fails if the file is not encrypted or not encrypted for the rule's keys.

**3. The code and the settings** on the server:

```bash
git clone https://github.com/gundramleifert/segel-bundesliga.git && cd segel-bundesliga
cp deploy/compose/.env.example deploy/compose/.env
```

In `deploy/compose/.env`, at least:

| Setting | Value on a server |
|---|---|
| `SBL_CORS_ORIGINS` | `["https://<your domain>"]` |
| `SBL_ADMIN_EMAILS` | `["you@…"]` — the first admin, made on their first sign-in (below, "The first admin") |
| `SBL_SMTP_HOST`, `_PORT`, `_USER`, `SBL_MAIL_FROM` | your mail server — required: without `SBL_SMTP_HOST` the API does not start |
| `SBL_ALLOW_REGISTRATION` | `false` until people may register themselves |
| `WEB_PORT` | the port the TLS proxy (below) talks to; default `127.0.0.1:8080`, the host's loopback |

**4. Start it:**

```bash
SECRETS=deploy/compose/prod.sops.env deploy/compose/compose.sh up --build -d --wait
```

The first build takes a few minutes (the API's Python packages, the SPA); `db-setup` then migrates
and seeds. `compose.sh ps` shows every service healthy and `db-setup` exited 0. Put
`export SECRETS=$PWD/deploy/compose/prod.sops.env` in the user's shell profile so no
later command forgets it — without it `compose.sh` uses `secrets.sops.env`, the
placeholders.

**5. HTTPS in front.** The stack answers plain HTTP on `WEB_PORT`; TLS is the job of a
proxy on the host — a Caddy, nginx or Traefik already there, or the hoster's load
balancer. With a Caddy on the host, the whole configuration is:

```caddyfile
liga.example.org {
	reverse_proxy 127.0.0.1:8080
}
```

The live results are Server-Sent Events: a proxy that buffers responses (nginx by
default) needs `proxy_buffering off` for `/api/live`. Caddy passes them through.

**6. Close the ports.** `compose.yaml` publishes `WEB_PORT` and `S3_PORT` on the host's
loopback unless `.env` says otherwise (`127.0.0.1:8080`, `127.0.0.1:8333`), so only the
proxy on the same host reaches them. A proxy on another machine needs `WEB_PORT=8080` — then
let only 22, 80 and 443 in through the firewall and the plain-HTTP port only from the proxy.

**7. Check it:** the site opens on the domain; sign in with the address in
`SBL_ADMIN_EMAILS` (the code arrives by mail); `compose.sh logs db-setup` holds a ready
admin token from the seed — signed with the real JWT secret, so treat that log as a
secret and clear it with `compose.sh rm -f db-setup` once you are in.

## Updates

```bash
git pull
deploy/compose/compose.sh up --build -d --wait
```

`db-setup` runs again on every `up`: it migrates (§ Migrations), and seeds only an empty
database. Take a backup first (§ Backups); our own server deploys only through `deploy.sh`
(§ Our server).

## Backups

Two things hold data — the database and the uploads — and both are copied while the stack
runs. Three kinds of copy (REVIEW_2027-01 O.1–O.3):

| | When | Where | Kept |
|---|---|---|---|
| **Nightly, to Borg** | 03:30, `sbl-backup.timer` → `deploy/compose/ops.sh backup` | an encrypted Borg repository **off the machine** (`BORG_REPO`) | 7 daily, 4 weekly, 12 monthly (`borg prune`) |
| The nightly's local copy | the same run | `~/backup/nightly/` | replaced each night |
| Before each release | `deploy.sh prod` | `~/backup/<date-time>/` | the newest three — the nightly run removes older ones |

`ops.sh backup` takes the copy `deploy.sh backup DIR` takes (one function for both):
`pg_dump -Fc` into `db.dump` and every upload under its key into `uploads/`
(`app.storage_copy export`), plus production's `.env` as `prod.env`; then `borg create`,
`borg prune`, `borg compact`, and writes the time to `~/backup/last-success`
(`deploy.sh status` and `scripts/deploy.py status` show it). Borg deduplicates, so the
uploads cost their size once, not every night. **Weekly** (Sunday 05:00,
`sbl-backup-check.timer`) `ops.sh check` runs `borg check` and reads the newest archive's
dump back through `pg_restore --list` — a dump that does not restore is found within a week,
not on the day it is needed. A failed backup or check is mailed (§ Watching it).

Settings in production's `deploy/compose/.env` (not secret):

```dotenv
BORG_REPO=ssh://u123456@u123456.your-storagebox.de:23/./sbl   # placeholder
BORG_RSH=ssh -i /home/sbl/.ssh/borg_ed25519 -o BatchMode=yes  # absolute: Borg expands no ~
ALERT_EMAIL=ops@example.com                                   # placeholder, § Watching it
DISK_ALERT_PERCENT=85
```

and the passphrase in `deploy/compose/prod.sops.env` as `BORG_PASSPHRASE=…` — Borg asks
`ops.sh passphrase` for it (`BORG_PASSCOMMAND`), so it is never written to disk decrypted.
The repository is `repokey-blake2`: the key lives in the repository, encrypted with the
passphrase. **Keep the passphrase and `borg key export` in the password manager too** —
without them the off-site copy is unreadable, and both are lost with the server otherwise.

**Nextcloud alongside.** The same Storage Box can hold a second Borg repository for the
Nextcloud backup (its own path, e.g. `./nextcloud`, its own passphrase); a Storage Box
sub-account per repository keeps one machine's key from reading the other's.

The secrets need no backup — they are in git, encrypted — and neither does the **server's
private key**: it is replaceable. A new server makes its own key; put its public half in
`.sops.yaml` in place of the old one and re-key from a laptop that is a recipient
(`sops updatekeys -y deploy/compose/prod.sops.env`), so the dead machine's key is out of
the game too. What does need a backup is **your own private key** (`~/.ssh/id_ed25519`,
in a password manager): without a person's recipient key nobody can re-key.

By hand, the same copy into any directory: `deploy/compose/deploy.sh backup ~/backup/<name>`.

**Restoring** — from Borg on a machine that runs the stack (the same server, or a new one
after § First installation), the API stopped, so nothing holds the tables open:

```bash
C=deploy/compose/compose.sh
deploy/compose/ops.sh list                              # the archives
deploy/compose/ops.sh extract ~/restore [sbl-…]         # the newest unless named → ~/restore/nightly
$C stop api
$C exec -T db sh -c 'pg_restore --clean --if-exists -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < ~/restore/nightly/db.dump
$C run --rm --no-deps -v ~/restore/nightly/uploads:/copy:ro api python -m app.storage_copy import /copy
$C up -d --wait
```

From a local copy, the same last four lines with `~/backup/nightly` or
`~/backup/<date-time>` in place of `~/restore/nightly`. Restore both from the same archive:
the database names the files, the files are what it names.

**Practising it** without touching production: the same commands against staging
(`SECRETS=deploy/compose/staging.sops.env`, from `~/sbl-staging`), then open
https://staging.deutsche-segelliga.de and find the latest news and a crest. The next
staging deploy puts production's copy back anyway. Note the date and how long it took
under § Open on the server.

## Watching it

- **Alerts by mail** (REVIEW_2027-01 O.4; decided 2027-01-01: disk and backup only, by
  mail). `sbl-disk.timer` runs `ops.sh disk` every hour: a mail to `ALERT_EMAIL` when `/`,
  `$HOME` or `/var/lib/docker` is at `DISK_ALERT_PERCENT` (85) or more, and when no backup
  has reached Borg for 26 hours (the nightly timer stopped, or kept failing) — each once a
  day. `ops.sh backup` and `check` mail their failure with the last 40 lines of their log
  (`~/backup/backup.log`, `check.log`). The mail goes through the api image's SMTP settings
  (`python -m app.mail --alert`, template `server_alert`), started with `compose run`, so it
  is sent with the api down too; without `ALERT_EMAIL` the alert is in the journal only.
  Not watched: the site being up (no outside uptime check), the certificate, SAP polls, mail
  failures — `journalctl -u sbl-backup -u sbl-disk` and the logs below.
- **Health:** `compose.sh ps` — every service has a healthcheck; `restart:
  unless-stopped` brings a crashed one back, and the stack comes back after a reboot as
  long as Docker starts at boot.
- **Logs:** `compose.sh logs -f api` (every request, every mail attempt — "did the code
  go out" is answered here, never by the API's 202), `compose.sh logs web` (Caddy).
  Both go to journald, because the api log holds every request's IP address and the
  privacy policy promises it is gone after **14 days**. Set that once on the host:

      sudo mkdir -p /etc/systemd/journald.conf.d
      printf '[Journal]\nMaxRetentionSec=14day\n' | sudo tee /etc/systemd/journald.conf.d/retention.conf
      sudo systemctl restart systemd-journald

  Every other container (db, db-setup, storage, mailpit, sap-fake) logs to Docker's
  `json-file`, capped at 3 × 10 MB each in `compose.yaml` (REVIEW_2027-01 O.7).
- **Resources:** `docker stats`. No service has a memory limit; production and staging
  share the 4 GB — **no staging deploy on a matchday** (its build competes with production).
- **Updates:** Dependabot proposes the week's updates every Monday, one pull request per
  ecosystem (`.github/dependabot.yml`; REVIEW_2027-01 O.8) — merged like any change, in
  production only through staging. The host's own packages: `unattended-upgrades` for
  security updates (to check on the server, § Open on the server).

## One machine, no failover

Known and accepted for now (REVIEW_2027-01 O.9, O.10):

- **Staging runs on the production host.** Its build (~5 minutes of uv and pnpm) and its
  copy of production (`pg_dump` and every upload) take CPU and memory production needs. The
  plan is images built in CI (`docs/PLAN_CLUB_INSTALLATIONS.md`); until then no staging on a
  matchday.
- **No failover.** If segelliga-1 is gone, the way back is a new Hetzner VM, § First
  installation, and § Backups' restore from Borg; the DNS records point at the new IP (keep
  their TTL low). **The time this takes has never been measured** — § Open on the server.

## Mail delivery

- Every mail carries `Date` and a `Message-ID` in the sender's domain (`app/mail.py`,
  REVIEW_2027-01 O.5).
- **No bulk mail yet** (REVIEW_2027-01 O.6, to be planned before any newsletter): no
  `List-Unsubscribe`/`List-Unsubscribe-Post` (RFC 8058, required by the large mailbox
  providers for bulk senders), no recorded opt-in or unsubscribe, no persistent queue or
  throttling (mail is sent inside the request; `app/jobs.py` lives per process), no bounce
  handling, and sign-in codes would share one Strato mailbox and its sending limits with a
  newsletter — a newsletter needs its own sender or service.

### The domain's DNS — set all of it again if the domain ever changes

Kept at Strato (Domainverwaltung → DNS). Checked 2027-01-01 with a test mail to GMX:
`spf=pass`, `dkim=pass` (both Strato keys), `dmarc=pass`. A new or moved domain needs every line:

| Record | Setting at Strato | Resulting value | Why |
|---|---|---|---|
| A / AAAA | the server's addresses | segelliga-1 | the site |
| MX | Strato's default | `5 smtpin.rzone.de.` | mail *to* the domain |
| SPF (TXT) | "STRATO SPF-Regel" → **Standard STRATO Mailserver** — not the "laut MX" options, the MX is Strato's *receiving* server | `v=spf1 redirect=_spf.strato.com` | the site sends through `smtp.strato.de` |
| DMARC (`_dmarc` TXT) | "STRATO DMARC" → **STRATO Standard DMARC-Regel** | `v=DMARC1;p=reject;` | a mail failing SPF and DKIM is refused |
| DKIM | Strato signs on its own (selectors `strato-dkim-0002`, `-0003`) | — | signature of the domain |
| `k2._domainkey`, `k3._domainkey` (CNAME) | Mailchimp's domain authentication | `dkim2.mcsv.net.`, `dkim3.mcsv.net.` | Mailchimp sends as news@… — keep while Mailchimp is used, remove after |

After a change: `python -m app.mail --send ADDRESS` from the api container and read the
`Authentication-Results` header at the receiver — all three must say `pass`. The site's
sender is the settings `mail_from` / `smtp_*` (§ First installation).

## Open on the server

What the repository cannot do by itself — the owner's list (REVIEW_2027-01, 2027-01-01):

1. ~~**Book a Borg target**~~ — done 2027-01-01: Storage Box BX11 `sbl-backup` in fsn1 (`u769761`), booked via the Hetzner API.
   **Book a Borg target** — e.g. a Hetzner Storage Box (Borg over SSH, port 23; a
   sub-account for this repository), in another location than segelliga-1.
2. ~~**A key for it**~~ — done 2027-01-01 (`/home/sbl/.ssh/borg_ed25519`, host key accepted).
   **A key for it:** as `sbl`, `ssh-keygen -t ed25519 -f ~/.ssh/borg_ed25519 -N "" -C sbl-borg`,
   the public half into the Storage Box (its `authorized_keys`), then connect once
   (`ssh -p 23 -i ~/.ssh/borg_ed25519 u…@u….your-storagebox.de`) to accept its host key.
3. ~~**Settings**~~ — done 2027-01-01 (`.env`; the passphrase made on the server, in `prod.sops.env` since `3dc7b89`).
   **Settings:** `BORG_REPO`, `BORG_RSH`, `ALERT_EMAIL` in `~/sbl/deploy/compose/.env`
   (§ Backups); a passphrase (`python3 -c "import secrets; print(secrets.token_urlsafe(48))"`)
   as `BORG_PASSPHRASE` in `deploy/compose/prod.sops.env` (`sops deploy/compose/prod.sops.env`
   on a recipient's machine, commit, release) — and into the password manager.
4. **As root:** — borgbackup 1.2.8 installed and the repository initialised 2027-01-01 (first archive `sbl-initial-…`); paper key exported 2027-01-01 (`borg key export --paper` with `BORG_REPO`, `BORG_RSH` and `BORG_PASSCOMMAND="deploy/compose/ops.sh passphrase"` set by hand — sourcing `.env` in a shell breaks `BORG_RSH` at its spaces).
    `apt install borgbackup`; then as `sbl`: `~/sbl/deploy/compose/ops.sh init`
   and `borg key export --paper` into the password manager.
5. **Timers, as root** (paths assume user `sbl` with its clone at `/home/sbl/sbl`):
   `cp /home/sbl/sbl/deploy/compose/systemd/sbl-* /etc/systemd/system/ && systemctl daemon-reload && systemctl enable --now sbl-backup.timer sbl-backup-check.timer sbl-disk.timer`.
   Try each once: `systemctl start sbl-backup` (then `journalctl -u sbl-backup`),
   `systemctl start sbl-backup-check`, and an alert: `DISK_ALERT_PERCENT=1` in `.env` for one
   `systemctl start sbl-disk` (the mail should arrive), then back to 85, and
   `rm ~/backup/.alerted-disk`. Note the date here: *set up on 2027-01-01* (first run and check by hand: green; the disk alert not yet tried with a real mail).
6. **Practise a restore** (§ Backups, Practising it) and note the date and duration here:
   *practised on —, took —*. Once a year, rebuild on a fresh VM from Borg and note the time
   to recovery: *never yet*.
7. ~~**SPF** record at Strato~~ — set 2027-01-01 (§ The domain's DNS).
8. **Check:** `unattended-upgrades` is on; `/etc/docker/daemon.json` has no log settings that
   contradict `compose.yaml`; production still holds the seed's test accounts?
   (`select count(*) from users where email like '%example.com'`, REVIEW_2027-01 D.3).

## Moving the uploads to another S3

Interchangeable by configuration — `deploy/compose/README.md`, "Uploads": `export` with
the old settings, change `SBL_S3_*` (and `COMPOSE_PROFILES` when SeaweedFS is no longer
needed), `import`, `up -d`.

## The first admin

With dev login off, nothing in the interface can grant the very first `admin` — every
role-granting endpoint needs an admin already. `SBL_ADMIN_EMAILS` solves that bootstrap:
an address listed there (case-insensitive, a JSON list) becomes `admin` the moment it
signs in through any method (`app.services.login._resolve_user`), checked on every
sign-in, so an address added later takes effect on that person's next login. From there,
that account grants roles to everyone else (Story Z-2).

**Mail must reach people for that.** Sign-in by one-time code needs `SBL_SMTP_*` (port 587 with STARTTLS; some hosts block 25 and 465); without `SBL_SMTP_HOST` the API does not start. The sender,
`SBL_MAIL_FROM`, must be verified with the mail provider, or codes are accepted and then
silently dropped.

Test the settings without sending anything — it connects, encrypts and signs in the way a
send does — and, once that works, send yourself one login mail:

```bash
deploy/compose/compose.sh exec api python -m app.mail
deploy/compose/compose.sh exec api python -m app.mail --send you@example.com
```
