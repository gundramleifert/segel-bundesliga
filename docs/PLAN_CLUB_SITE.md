# A club's own site from the same code

Status: **C-1 and the foundation of C-3/C-4 built** (2026-12-13): the settings row, `GET
/api/site`, site pages and their API, legal pages as pages, old addresses, the check, a club
profile for the dev stack and the e2e suite. Written 2026-12-13 after the owner asked how the
Rostocker Regatta-Verein's site, rostocker-regatta-verein.de, could run on this code.
Stories come first (`CLAUDE.md`, "Docs in this order"): A-16, A-17, R-4, B-24.

**→ The architecture — boundaries, module layout, API contracts, tests — is
[`club-site-architecture.md`](club-site-architecture.md). Build from there.**

**The owner's rule (2026-12-13): the difference between DSL, ASVW and RRV is only
configuration and database rows — never code** (`test_rules.py::test_the_code_names_no_site`).

**Two clubs so far: the Rostocker Regatta-Verein (RRV) and the Akademischer Segelverein
Warnemünde (ASVW, asvw.de)** — both WordPress sites the owner wants moved, each its own
installation of this code. **What they need is pages and posts, nothing more** (the owner,
2026-12-13).

**The idea in one line: one code base, a second installation that knows one club.** Not a
copy of the code, not a second app in the same database: the same images, deployed a second
time with its own database, domain and configuration — and a profile that says "this site
is club X".

---

## 1. What the club's site holds today

WordPress (Astra theme, Jetpack), read 2026-12-13:

- **News** with categories (Allgemein, Berichte, Jugendsport, Regatten) — a few dozen to
  about a hundred posts, each with a picture, an excerpt and a date; regatta notices and
  results are such posts.
- **Pages**: Über uns (history, member clubs with logos, the board), Satzung, Jugendsport,
  Pressestimmen, Impressum, Datenschutz.
- **Vereinsleben**: news gathered from the member clubs' own sites (mycr.de, mycr.info,
  rsc92.de), each with its source and date, linking out.
- **Sponsors** as a row of logos on every page.
- Everything is readable through the WordPress REST API (`/wp-json/wp/v2/…`) and an RSS
  feed (`/feed/`).

The ASVW's site (asvw.de, WordPress 7.1, read 2026-12-13) is the same shape: about 20
posts since 2025 (categories Allgemein, Berichte, Segelbundesliga, Sail360, Midsummer
Cup), pages in two levels (*Verein* › Vorstand, Satzung, Beitragsordnung, Mitglied
werden, Liegeplatzvergabe; *Regatten* › Mittwochsregatta, Warnemünder Woche; Jugend;
Segelbundesliga › Das Team; Kontakt; Partner), and form and gallery plugins. Its
*Intern: Mitgliederliste* pages are **not** imported: membership is not public here
(CLAUDE.md), and the club's people live in its club space already. The ASVW is a club in
the association's database too; its installation is separate all the same.

## 2. Decisions this plan rests on

1. **An installation, not a tenant.** A second Compose stack (`deploy/compose/`) on the
   same server, its own database and storage, its own domain. Nothing in the code asks
   "which site am I" per request; the profile is read at start. A tenant column on every
   table is what this avoids.
2. **The profile is data, not configuration** (corrected 2026-12-13: there is no
   `SBL_SITE_PROFILE` and no `SBL_SITE_CLUB`). The site's settings row names the site, its
   logo, accent, contact, its legal pages and the club whose site it is (`club_id`); the
   association's installation is its row with today's values (migration `0008`).
3. **Derived, not switched.** Leagues show while the database has leagues; `/` is the club's
   home while the settings name a club. The legal notice and the privacy policy are site
   pages (`/impressum`, `/datenschutz`), named by the settings (the owner, 2026-12-13).
4. **Every old post becomes a news post.** The WordPress posts are imported as `Post`
   (kind news) with their dates and pictures (into the media library); each
   keeps its WordPress id as an `ExternalId`, so an import can run again without doubles.
   Old addresses (`/2026/06/01/midsummer-cup-2026/`) redirect to the new ones — an
   `ExternalId` (`old-path`) on the post or page, `GET /api/site/old-address` (built).
5. **Aggregated news link out, they are not copied.** A feed item is a title, a date, a
   short excerpt as the feed gives it, the source and the link — the text stays on the
   club's site (its rights are theirs). Items are a cache, refreshed on a schedule, never
   edited here.
6. **The club's site looks like the association's** (the owner, 2026-12-22): the glass
   cards and chapter pages of `docs/site-structure.md`, with the club's logo and accent
   from the settings row — no separate design per club. A designer's mock-up for the RRV
   (a static page outside the repository) was set aside for it.

## 3. What is to be built

### 3.1 The site profile (phase C-1)
- The association's hard-wired identity moves out of the code: `Frame.tsx`, `Footer.tsx`,
  `league/Home.tsx`, `LegalNotice.tsx`, `content/index.ts`, `content/photos.ts`, and the
  `legal`/`space` texts that name the association. A check (as `check-colours.mjs`) that
  no component names the association after that.
- `GET /api/site` (open, reason: every visitor's first request) answers the profile, the
  club, the name, the navigation; the frontend's frame reads it. **Built** — see the
  architecture file. The mails, the home texts and board, the leagues' texts and the DPA
  followed (2026-12-13): `KNOWN_SITE_NAMES` holds only the SAP import's name parser.
- The `club` home page is a **chapter page**, as a league's is (`docs/site-structure.md`,
  option E): one picture standing still, the dots on the right, each chapter a preview
  ending in a link to its own page. Its chapters are the club's own pages (§3.3) and its
  news (three headlines, then *more news* → `/news`). The navigation row is the logo and
  the club's pages — no leagues, no *Verein*.

### 3.2 News categories (phase C-2, optional)
- Decided 2026-12-13 by the owner: the club's site is its own pages plus news — the
  categories are not needed for it; every imported post is simply news. Kept here in case
  the association wants them.
- A post has categories (a small table, named by editorial, ordered); a category has its
  page (`/news/category/regatten`) and the news list filters by it — on the server
  (`app/filters.py`).
- Useful on the association's site too (Spieltag reports, Junioren, Verband).

### 3.3 The club's own pages = the chapters (phase C-3)
- An editor writes a page (title, slug, a short preview, rich text as a post's, a
  picture) and orders the pages; a page may have a parent (the ASVW's *Verein* ›
  *Satzung*): a top page is a chapter, its children are listed on its depth page. Each page is a **chapter** of the home page (its preview)
  and a **depth page** of its own (`/<slug>`, flat — a child's too). **Model and API built**;
  the editor's screen, the club home and the depth page are next. Über uns, Regatten, Jugendsport, Satzung,
  Pressestimmen are such pages.
- The association's chapter pages stay built as they are; this is the club profile's way
  to have chapters without code.

### 3.4 Import from WordPress (phase C-4)
- `uv run python -m app.imports wordpress <base-url>`: every post as news, with its
  featured and inline pictures, through `/wp-json/wp/v2/` (posts, media); pages as the
  club's pages (§3.3); rich text through `rich_text.clean`, pictures through `media.fetch`/`media.store`.
- Recorded fixtures for the tests (CLAUDE.md: outside APIs only through recordings).
- Run once per installation, with the club's consent (§5); prod data is final, so the
  import is idempotent and creates nothing twice.

### 3.5 Feed aggregation (phase C-5) — built 2026-12-13
- Wanted now for the RRV's *Vereinsleben* (the owner, 2026-12-13; at first "later": the two
  clubs need only pages and posts). Stories R-5 (editorial keeps the feeds) and B-25 (a
  visitor reads them); the contracts in `docs/club-site-architecture.md` § 3, § 4.
- An editor adds a feed (URL, label, optionally the club it belongs to, its place); the
  site polls it (RSS/Atom through `feedparser`) every hour — `app/services/feeds.py::poll`,
  started in `app/main.py` beside SAP's results poll, `SBL_FEED_POLL_MINUTES` (0: off) —
  and keeps its newest 20 headlines: title, date, the feed's short summary as plain text,
  the link out. Deduplicated by GUID, else link; a failing feed keeps its headlines and
  shows its last error in the office (*Feeds*).
- **Which page lists them is a page's own mark** (`site_page.shows_feeds`), not a fixed
  route: the RRV's imported *Vereinsleben* page keeps its path and text and lists them
  under it; a top page that does carries the three newest in its home chapter. The source
  is chosen on the server (`filters.FeedItemFilter`).
- Useful on the association's site too: the member clubs' news, gathered — it shows nothing
  until its editorial adds a feed.
- Fetching outside URLs: one guard for every outside request — `app/services/outside.py`
  (public hosts only, checked on each redirect, size and time limits, a User-Agent naming
  the site), used by `media.fetch` and the feeds.
- **The RRV's sources** (found 2026-12-13, recorded in `api/tests/fixtures/feeds/`): its
  aggregator (WP RSS Aggregator) named `asvw`, `rsc`, `YCW`, `mycr`. `https://mycr.de/feed/`
  (WordPress RSS 2.0, also `/feed/atom/`), `https://www.rsc92.de/rss/` (Ghost RSS 2.0;
  `/feed/` redirects there; `rsc92.de` without `www` has a certificate for another name),
  `https://asvw.de/feed/` (WordPress), the RRV's own `https://rostocker-regatta-verein.de/feed/`.
  `mycr.info` no longer resolves (its old items still show on the RRV's page); the YCW's
  feed was not found — open.

## 4. Order and size

C-1 first (nothing else shows without it), then C-3 (the chapters), then C-4 (posts as
news, pages as chapters), then C-5; C-2 only if the association wants categories. Roughly
one to two weeks in all, half of it C-1.

## 5. Open questions

Answered 2026-12-13 by the owner, the RRV's second chairman: the sites run on our server,
as our operation, and he points the domains at them. **All texts and pictures of both
sites may be taken over, and are to be imported.**

1. Do the clubs run their regattas with the event tools (entries, results, pairing
   lists), or are the sites pages and news only at first? (The owner: pages and posts.)
2. Forms (the ASVW's WPForms/Forminator, e.g. *Mitglied werden*): a page with an address
   to write to, or something more later?
3. Sponsors and partners: a page of their own (as the ASVW's *Partner*) — the simplest.
