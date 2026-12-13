# A club's own site from the same code

Status: **plan, nothing built** (written 2026-12-13 after the owner asked how the Rostocker
Regatta-Verein's site, rostocker-regatta-verein.de, could run on this code). Stories come
first (`CLAUDE.md`, "Docs in this order"): this file is what they are written *from*.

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
2. **The profile is configuration, the club is data.** `SBL_SITE_PROFILE=club` and
   `SBL_SITE_CLUB=<club code>` (matched as every outside key is, `ExternalId`); name, crest,
   colours, contact and legal notice come from that club's row and a small site settings
   row, never from code. The association's site is the profile `association` — today's
   behaviour, unchanged.
3. **Features, not forks.** What a profile shows is the existing feature switch
   (`SBL_FEATURES`) plus the profile: in `club`, no leagues, standings or league office
   chapters; the club's page is the home page, its events are the regattas.
4. **Every old post becomes a news post.** The WordPress posts are imported as `Post`
   (kind news) with their dates and pictures (into the media library); each
   keeps its WordPress id as an `ExternalId`, so an import can run again without doubles.
   Old addresses (`/2026/06/01/midsummer-cup-2026/`) redirect to the new ones.
5. **Aggregated news link out, they are not copied.** A feed item is a title, a date, a
   short excerpt as the feed gives it, the source and the link — the text stays on the
   club's site (its rights are theirs). Items are a cache, refreshed on a schedule, never
   edited here.

## 3. What is to be built

### 3.1 The site profile (phase C-1)
- The association's hard-wired identity moves out of the code: `Frame.tsx`, `Footer.tsx`,
  `league/Home.tsx`, `LegalNotice.tsx`, `content/index.ts`, `content/photos.ts`, and the
  `legal`/`space` texts that name the association. A check (as `check-colours.mjs`) that
  no component names the association after that.
- `GET /api/site` (open, reason: every visitor's first request) answers the profile, the
  club, the name, the navigation; the frontend's frame reads it.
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
  and a **depth page** of its own (`/<slug>`). Über uns, Regatten, Jugendsport, Satzung,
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

### 3.5 Feed aggregation (phase C-5, later)
- Not needed for the two clubs (the owner: pages and posts only). Kept for the RRV's
  *Vereinsleben* and the association's member-club news, if wanted later.
- An editor adds a feed (URL, label, optionally the club it belongs to); the site polls it
  (RSS/Atom, a library such as `feedparser`) every hour and keeps its newest items.
- A page "Vereinsleben" (and a block on the home page) lists them, newest first, with
  source and date, each linking out.
- Useful on the association's site too: the member clubs' news, gathered.
- Fetching outside URLs: the same guard as `media.fetch` (public hosts only, size and
  time limits).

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
