# Other clubs on this code

Status: **a plan for discussion** (2026-12-22); the model is decided: **hosted and
self-run, both** (§1). Nothing here is built yet beyond what
`PLAN_CLUB_SITE.md` and `club-site-architecture.md` (PR #55) describe. Written after the
owner asked how other clubs could use the repository, not only the ASVW and the RRV.

**It builds on the rule of PR #55: the difference between sites is configuration and
database rows, never code** (`test_rules.py::test_the_code_names_no_site`). That rule is
what makes a second, third, tenth club cheap. This plan is about everything around the
code that still assumes one operator: the licence, the content, the hosts, the first
start, the updates, the support.

---

## 1. Three ways a club could use it

| | **A. Hosted by the association** | **B. Run by the club itself** | **C. One installation, many clubs** |
|---|---|---|---|
| What | one installation per club on the association's server, run by the association | the club takes the published images and runs them on its own server | clubs as tenants in one database |
| Who operates | the association | the club | the association |
| Data protection | the club is controller, the association its processor (the DPA, V-17, as today) | the club alone; no DPA with the association | as A |
| Effort for the club | a domain and its content | a server, Docker, updates, backups | none |
| Effort here | §3.1–3.6 and §4 | §3.1–3.6 and §5 | a tenant column on every table — **rejected** in `PLAN_CLUB_SITE.md` §2.1 |

**Decided by the owner (2026-12-22): A and B, both.** A is what the ASVW and the RRV get;
a club that wants to run the site itself is to be able to (B). The work A needs (no
hard-wired host, images built once, a first-start command, a settings screen) is the work B
needs; B adds the licence, the instructions and the published images — so §3 is built so
that a stranger can follow it, not only the association. C stays rejected: it would undo
the rule that makes A and B cheap.

## 2. What a club gets

Today, without new code once PR #55 is merged:

- **Its site**: pages in two levels, news, the gathered news of other sites (feeds), its
  legal pages, its old WordPress addresses redirected, an import from WordPress.
- **Its regattas**: an event of its own — entries, pairing lists from the catalog, result
  entry, live results, the notice board, crews and waivers, the check-in list.
- **Its people**: members with accounts, roles, squads, waivers; expense claims and SEPA
  payment runs (`payments`), umpires (`jury`) — switched per installation (`SBL_FEATURES`).

What it does not get: the association's leagues — they show only where the database has
leagues, so a club's installation has none unless it runs a series itself.

## 3. What is missing — for both A and B

### 3.1 A licence — the first decision
The repository is public and has **no licence**: legally nobody else may use, copy or run
it. Options:

- **EUPL-1.2** — the EU's own licence, an official German text, copyleft also for a hosted
  service, compatible with GPL/AGPL. A club that changes the code and offers it to others
  must publish its changes.
- **AGPL-3.0** — the same idea, more widely known, English only.
- **MIT / Apache-2.0** — anyone may do anything, including closed forks.

**Decided by the owner (2026-12-22): EUPL-1.2** — a German association, German clubs, and
improvements flow back (PR #77: `LICENSE`, the README's exclusions, `CONTRIBUTING.md` with a
DCO sign-off). Still open: the photographs in the repository and its history (§3.2). The licence covers the **code only**: the association's texts, pictures, crests and
results are content, not code, and are not in it (§3.2). Who decides: the association's
board, since the association owns the site; contributions so far are the owner's.

### 3.2 The association's content out of the code
A fresh installation must start **empty**, not as the Deutsche Segel-Liga:

- `web/public/` ships the association's logo, favicon, board portraits → the favicon and
  logo from the settings row (`club-site-architecture.md` §6.7), portraits as library
  pictures.
- `web/src/content/index.ts` (`TABLE_MARKS`, `MEMBER_LEAGUES`) and `content/photos.ts` are
  the association's rules and pictures in code → `Series.scoring` and the database
  (§6.10 there).
- The site seed (`PLAN_SEEDING.md`: real results 2022–2026, news, pictures) is the
  association's — it moves behind an explicit `--seed association` and is never what a
  fresh installation gets.
- **The photographs in the repository** (`api/app/seed_data/pictures/`, 29 pictures of the
  league's photographer, used with credit) are not the association's to license, and the
  public history keeps them even if removed. To do: freely licensed test pictures (taken
  for the purpose, or CC0) in their place, the association's pictures fetched into its
  own installation only, and the history cleaned — a decision of its own.
- A check like `test_the_code_names_no_site` for files: nothing under `web/public/` and no
  seed runs by default that names the association.

### 3.3 No host in the tooling
`scripts/deploy.py` names `sbl@178.104.43.254`, `deutsche-segelliga.de` and
`staging.deutsche-segelliga.de`; `deploy.sh` and the Caddyfile name the domains. Instead:
one small file per installation (`deploy/sites/<name>.toml`: host, directory, domain,
staging domain or none, features) and `scripts/deploy.py --site <name> staging|prod`. The
association's site is one such file. Secrets stay sops-encrypted, one file per installation,
for the keys of whoever runs it.

### 3.4 Images built once, pulled everywhere
Today every installation would build on the server (minutes, and the server's memory:
a build is the peak, running an installation takes about 260 MB). Build the images in CI on
a release tag and push them to GHCR (`ghcr.io/<owner>/segelliga-api`, `…-web`); every
installation pulls the same images — the association's, the clubs' on our server, and a
self-hosting club's. (Proposal 4 of the release-speed review, 2026-12-22.)

### 3.5 The first start
- `uv run python -m app.setup --admin <email> --name "<site name>"`: the settings row, the
  first site admin (who signs in by mailed code), the two legal pages as drafts with «…»
  placeholders. Idempotent; refuses on a database that has a row.
- A **settings screen** for the site's admin (A-16: name, short name, logo, accent, contact,
  the club, the legal pages) — today the row is only written by migration or SQL.

### 3.6 Updates without surprises
- Releases with notes (`vX.Y.Z`, a changelog from the merged PRs' titles), migrations only
  forward and safe to run on every installation (they already are: the chain, frozen
  baseline, `test_migrations.py`).
- One release reaches every hosted installation in one run (`deploy.py --all prod` after
  each installation's staging or a shared staging).

## 4. Hosted by the association (A) — the operation

- **Onboarding a club**: the club accepts the DPA (in its club space, as today) and names a
  domain; the association adds `deploy/sites/<club>.toml` and its secrets, starts the stack,
  runs `app.setup`, imports the WordPress site if there is one, and the club points its DNS
  at the server. Caddy gets the certificate.
- **Capacity**: the present server (4 GB, 2 cores) runs the association's production and
  staging; with images pulled instead of built, each further installation costs about
  260 MB — five to eight clubs per such server. More clubs: a second server, same files.
- **Backups**: per installation, as production's today (`~/backup/<date>`), plus an
  off-site copy (open for production too).
- **Who pays**: free for member clubs, a fee, or a membership benefit — the board's
  decision; it sets how many clubs the association wants to carry.
- **Support**: the club's admin writes Feedback (S-9) on its own site — it reaches the
  site's `feedback_receiver`, which on a hosted installation should be the association.

## 5. Run by the club itself (B) — what it needs from us

- The licence (§3.1), the images on GHCR (§3.4), and **one page of instructions**:
  a server with Docker, `deploy/compose/` with the club's `.env`, `app.setup`, DNS. In
  German and English (the operator's page is not the app's UI, so the English-only rule
  for docs should get an exception here, or a translated copy).
- A `CONTRIBUTING.md`: issues welcome, changes as pull requests, the rules (stories first,
  checks green, no site in code); what is out of scope (club-specific code — it belongs in
  configuration or the database, or it is a feature for every club).
- No support promise: issues are read, not answered within a time.

## 6. Order and size

| Phase | What | Size |
|---|---|---|
| P0 | Merge PR #55 | in progress |
| P1 | Licence (§3.1) — EUPL-1.2 decided; `LICENSE`, README, `CONTRIBUTING.md` (PR #77) | done once #77 is merged |
| P2 | Content out of the code (§3.2), hosts out of the tooling (§3.3) | a few days |
| P3 | Images on GHCR, pulled by every installation (§3.4) | one to two days |
| P4 | `app.setup` and the settings screen (§3.5) | two to three days |
| P5 | ASVW and RRV as the first two hosted installations (§4) | a day each, plus their content |
| P6 | Instructions and `CONTRIBUTING.md` for self-hosting (§5); one stranger's install walked from them on a fresh server, as its test | one to two days |

## 7. Questions for the owner and the board

1. ~~Which licence?~~ **EUPL-1.2** (the owner, 2026-12-22). Who holds the rights — the
   author or the association — and the board's consent to publish under it are still to
   be recorded.
2. ~~Model A only, or A and B?~~ **Both** (the owner, 2026-12-22).
3. Which clubs besides the ASVW and the RRV, and are they member clubs?
4. Hosting free, for a fee, or as a membership benefit — and how many clubs at most?
5. Is the DPA needed on a club's own installation when the association hosts it — yes, as
   processor (A); and when the club hosts itself — no (B). Does the association's lawyer
   agree, together with the release of the DPA text that is still open?
6. Does a club's installation share anything with the association's — accounts, clubs,
   results — or stay fully separate? (This plan: separate; a sailor has one account per
   installation.)
