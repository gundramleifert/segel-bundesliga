# One code, several sites — the architecture

Written 2026-12-13 with the foundation (Stories A-16, R-4; A-17 and B-24 are the next
agents' and their stories are written). The plan is [`PLAN_CLUB_SITE.md`](PLAN_CLUB_SITE.md);
this file is what the next agents are briefed from — **read it before building on it**.

**The rule (the owner, 2026-12-13): the difference between deutsche-segelliga.de (the
association, DSL), asvw.de (ASVW) and rostocker-regatta-verein.de (RRV) is only
configuration and database rows — never code.** No `if site == …`, no club name, domain,
logo path, colour or text of one site in the code or the i18n catalogs.

---

## 1. Boundaries: configuration, database, code

| Where | What | Examples |
|---|---|---|
| **Configuration** (`SBL_*`, `app/config.py`) | only what must be known before the database is reached, per installation — **with no site's value as a default** | `SBL_DATABASE_URL`, `SBL_SITE_URL`, storage, SMTP; `SBL_MAIL_FROM` (empty: `website@` the host of `SBL_SITE_URL`), `SBL_MAIL_FROM_NAME`, `SBL_MAIL_CONTACT` (empty: the row's) |
| **Database — the settings row** (`site_settings`, id 1) | what the site *is* | name, short name, logo address, accent colour, contact and press address, postal address, **which page is the legal notice and which the privacy policy**, the club whose site it is, **`about`** — what its home page says about it (founded, history, record, service, board) |
| **Database — the rest** | what the site *has* | leagues (with their **`about`**: intro and facts), series, events, clubs, posts, the library, **site pages** (incl. the legal ones), old addresses (`ExternalId`) |
| **Files the installation ships** | assets only | `web/public/` (icons, the DSL logo `brand/…`, board portraits) — open: per installation, see § 6 |
| **Code** | how any site works | no site's name, address or text |

**Nothing is switched on or off per site; it is derived from the data:**

- leagues in the top row ⇔ the database has leagues;
- `/` is the **club's home** (B-24) ⇔ `site_settings.club_id` is set; else the
  association's home (today's);
- the top row's pages ⇔ the published top-level site pages (minus the legal ones).

There is no `SBL_SITE_PROFILE` and no `SBL_SITE_CLUB` (the plan's first idea, corrected): a
profile is a database.

**The check:** `api/tests/architecture/test_rules.py::test_the_code_names_no_site` scans
`web/index.html`, `web/src/**` and `api/app/**` (not `api/app/seed_data/`, not `seed*.py`,
not `web/src/api/generated/`, not tests) for `segel-?liga`, `asvw`, `rrv`, `warnemünde`,
`rostock`, `rotterdamer`, `düsseldorfer yacht`. `KNOWN_SITE_NAMES` is a **ratchet**: each
remaining file with its exact count and its reason (PLAN C-1). A new name fails; a count
that went down fails until its line is lowered or removed. **Never add a line to get green —
move the text into the settings row, a page or the seed.** Failing-first: 44 files on
2026-12-13 before anything moved; 30 after the first round (the legal texts, the frame,
the footer, the title, comments); **1 after the second** (the mails, `config.py`'s mail
defaults, the home texts and board, the leagues' texts, the press contact, the DPA, the
test club's examples). What is left, on purpose: `api/app/imports/sap.py`, which parses the
names SAP Sailing gives the association's regattas — an outside system's format, not a
text this site shows; a club's installation never runs it.

## 2. Module layout

| Concern | Backend | Frontend |
|---|---|---|
| The settings row, the pages | `app/models/site.py` (`SiteSettings`, `SitePage`) | — |
| Their queries and rules | `app/services/site.py` (settings, pages, paths, legal guard, old addresses, WordPress keys) | — |
| The API | `app/routers/site.py`, schemas `app/schemas/site.py` | generated: `useGetSite`, `useListPages`, `useGetPage`, `useOldAddress`, `useAdminListPages`, `useCreatePage`, `useUpdatePage`, `useDeletePage`, `useUpdateSite`; types renamed in `web/src/api/types.ts` (`Site`, `SitePage`, `SitePageSummary`, `SitePageAdmin`, `SitePageLink`, …) |
| Reading the profile | — | `web/src/lib/useSite.ts`: `useSite()` (cached for the visit), `useSiteDocument()` (tab title, accent; once in `SiteShell`) |
| Who reads it | — | `components/site/Frame.tsx` (logo, its alt, the crumb), `components/site/Footer.tsx` (name, legal links), `pages/league/Home.tsx` (heading), `pages/LegalNotice.tsx` (`/legal-notice`, `/privacy` → the settings' pages) |
| A path no route knows | — | `pages/site/PathFallback.tsx`: `PathFallback` (page → old address → home) and `SitePageView` (plain depth page; B-24 builds the real one on it) |
| Reserved first segments | `app/reserved_paths.py` → `app/reserved_paths.txt` (generated) | `web/src/App.tsx` is its source |
| The association's values | `app/seed_data/site/association.json`, `app/seed_site.py`; migration `0009_site_profile` (frozen copy) | — |
| A club's practice site | `app/practice_site.py` | — |
| **WordPress import** (A-17) | `app/imports/wordpress.py` (client, mapping, import), a `wordpress` subcommand in `app/imports/__main__.py`; `scripts/record-wordpress.py` records its fixtures | — |
| **Club home, depth page, news list** (B-24, built) | — | `web/src/pages/site/ClubHome.tsx` (`SiteHome` at `/`: the club's home while `club` is set, else `AssociationHome`), `pages/site/SitePage.tsx` (`SitePageView`: picture, text, parent link, children, the editor's pen), `pages/league/Depth.tsx` (`SiteNewsPage` at `/news`); the top row (`TopBar`) adds the site's `pages` and drops *Association* while a club is named; the footer names a club site's address and contact |
| **Page editor, settings screen** (R-4, A-16, built) | `Section.PAGES`, `Section.SITE` in `app/services/contexts.py` (the sidebar's keys) | the office's sections `pages` (site `admin`, `editor`) and `site` (site `admin`) in `lib/workspace.ts`; `pages/office/Pages.tsx` (tree, ↑/↓ renumber the siblings 1, 2, … through `PATCH position`), `pages/office/PageEdit.tsx` (`/office/pages/new`, `/office/pages/:id`), `pages/office/SiteSettings.tsx` (the whole row through `PUT /api/admin/site`; clubs searched on the server); `lib/sitePages.ts` (`pageTree`, `photoOf`) |

| **Gathered news from other sites' feeds** (R-5, B-25, built) | `app/models/feeds.py` (`Feed`, `FeedItem`), `app/services/feeds.py` (parse, store, fetch, the hourly `poll` started in `app/main.py`), `app/routers/feeds.py`, `app/schemas/feeds.py`, `filters.FeedItemFilter`; every outside request through `app/services/outside.py` (also `media.fetch`) | `Section.FEEDS` → the office's `feeds` (site `admin`, `editor`): `pages/office/Feeds.tsx`; `components/site/Gathered.tsx` (`GatheredNews` under a marked page in `SitePageView`, `GatheredHeadlines` in its home chapter); `content::useGathered`; types `FeedAdmin`, `FeedSource`, `GatheredItem` |

Rules that already hold and are checked: no router gains a query (`site.py` router has
none), Problems with codes worded in `errors.json` en+de, who-may rows, open routes with
reasons, `rich_text.clean_html` on every write.

## 3. Data model

### `site_settings` — one row, `id = 1` (check constraint `one_row`)

| Column | Type | Meaning |
|---|---|---|
| `name` | str 200 | full name — the home page's heading, the footer |
| `short_name` | str 80 | top row (when no logo), logo's alt, crumb, browser tab |
| `logo_url` | str 500? | a file the installation ships (`/brand/…`) or a library address (`/api/media/<name>.webp`); empty: the frame shows `short_name` |
| `accent` | `#rrggbb`? | laid over `--accent`/`--focus` (`useSiteDocument`); empty keeps the stylesheet's |
| `contact_email`, `press_email` | str 254? | |
| `address` | str 500? | postal address, lines by `\n` |
| `legal_notice_page_id`, `privacy_page_id` | FK `site_page`? | which pages are the legal notice and privacy policy |
| `club_id` | FK `club`? | the club whose site it is ⇒ the club home |
| `about` | JSON? | what the home page says about the site (`SiteAbout`): `founded`, `history`, `record`, `service` — each `{en, de}` — and `board: [{name, role: {en, de}, photo: {src, srcset}?}]`; empty: those chapters are left out. Migration `0010_site_about`; no screen yet, not part of `SiteUpdate` |

**`league.about`** (JSON?, migration `0010_site_about`): what a league is and what is at stake —
`{intro: {en, de}, facts: [{en, de}]}` (`LeagueAbout`), on `LeagueOut` everywhere a league is
answered. Both `about`s are in the site's two languages because they stand where interface
copy would and the association's site showed both; whether content keeps two languages is
the owner's open decision (§ 6.4).

A fresh installation has **no row**: `GET /api/site` answers empty strings and nulls.
Migration `0009_site_profile` writes the association's row **only where the database has
leagues** (the running site), with its legal notice and privacy policy as two published
pages, word for word (the German text — the binding one; the English translations that
were in the catalog are gone with it, open point § 6). The seed (`seed()` →
`seed_site`) writes the same into a development database. Prod data is final: the
migration touches nothing else.

### `site_page`

| Column | Type | Meaning |
|---|---|---|
| `slug` | str 120, unique | **its path is `/<slug>`, flat** — a child's too (`/satzung`, not `/verein/satzung`), so moving a page never changes its address |
| `title` | str 200 | |
| `preview` | str 600? | the chapter's text on the club home, the line under a child |
| `body` | text | HTML, cleaned on every write (`rich_text.clean_html`; one heading level, `h2`) |
| `media_id` | FK `media_item`? | its picture, from the library |
| `position` | int | order among siblings (then title, id) |
| `parent_id` | FK `site_page`? | none ⇒ a top page: a chapter and a top-row entry |
| `published` | bool | a draft is invisible: public routes answer 404 |
| `shows_feeds` | bool | lists the news gathered from feeds under its text, and a top page's home chapter its three newest (R-5, B-25; migration `0011_feeds`) — on `PageSummary`, `PageCreate`, `PageUpdate` |

### `feed`, `feed_item` — the news of other sites (R-5, B-25; migration `0011_feeds`)

| Table | Columns |
|---|---|
| `feed` | `url` (str 2000, unique, http/https), `label` (str 80 — the source a reader sees), `club_id` FK `club`? (SET NULL), `position`, `fetched_at`? (the last fetch, good or bad), `error`? (a code: `invalid`, `not-public`, `unreachable`, `too-large`, `not-a-feed` — worded by the office), `error_detail`? (what the other side said) |
| `feed_item` | `feed_id` FK (CASCADE), `key` (sha256 of the GUID, else the link; unique per feed), `title`, `link` (http/https only), `summary`? (plain text ≤ 300), `published_at` (UTC; undated or future: when first seen) |

**A cache that links out**: at most `feeds.ITEMS_PER_FEED` (20) per feed, the newest; never
edited here, never a post. A failing fetch keeps the items and records the error. The
server polls every `SBL_FEED_POLL_MINUTES` (60; 0 off — tests, e2e stacks); a feed is due
when not fetched within 90 % of that. Which page lists them is a page's mark, not a route:
the site chooses the page and its path (the RRV's imported *Vereinsleben*), so nothing is
reserved in `app/reserved_paths.txt`.

**Paths never clash with the app.** A slug is refused (`409 site-page-path-reserved`) when
it is a first segment the app uses — `app/reserved_paths.txt`, **generated** by
`uv run python -m app.reserved_paths` from `web/src/App.tsx`'s `path=` attributes, the
entries of `web/public/`, Vite's `assets/` and the API's route roots (`api`, `health`, the
docs) — or a league's slug. `test_reserved_paths_are_the_routes` fails when the file and
the routes disagree (seen failing with `help` removed). **A new frontend route ⇒ rerun the
generator.** Another page's path: `409 site-page-path-taken`.

**A changed path leaves the old one leading here** (an old address, below).

**The legal pages.** The settings point at them by id; the page is an ordinary page at its
own path (`/impressum`, `/datenschutz`) and served by the same lookup as every page. A page
the settings point at cannot be unpublished or deleted (`409 site-page-is-legal`), and the
settings cannot point at a draft (`409 site-legal-page-draft`): a site is never without them
(the owner, 2026-12-13). The old English routes `/legal-notice` and `/privacy` stay as
frontend redirects to the settings' pages, so old links and the mail footers keep working.
The legal pages are left out of `GET /api/site/pages` and the top row; the footer links to
them.

### Outside keys and old addresses — `ExternalId`, no table of their own

| `source` | `entity_type` | `external_key` | Written by |
|---|---|---|---|
| `wordpress` | `post` / `site_page` / `media_item` | `site.wordpress_key(host, kind, id)` → `"rostocker-…de:post:812"` (host lower-cased, `www.` dropped); a picture `…:media:<attachment id>`, or `…:file:<sha256 of its address, 24 hex>` when the site names no attachment for it | the WordPress import (`app/imports/wordpress.py`) — a re-run finds the row, never by title, and fetches no picture again |
| `old-path` | `post` / `site_page` | `site.normalize_path(path)` → `/2026/06/01/cup` (no host, query, fragment or trailing slash; case kept; **percent-encoding read**, so `/%c3%bcber` and `/%C3%BCber` are `/über`) | `site.keep_old_address(session, row, path)` — the import for every permalink, `save_page` for a changed path |

A picture that arrives under two addresses with the same bytes is one library entry
(`media.store`'s digest) with the first address's key. Two posts of an old site with one
permalink (it happens): the first by WordPress id keeps the old address, the import reports
the other.

`ExternalId`'s unique constraints mean **one key of a source per row**: a post or page has
one WordPress id and one old address (the import keeps the permalink; a later rename moves
it — `keep_old_address` re-points). `site.old_address(session, path)` answers the row's
**current** address — `/news/<slug>` for a post, `/<slug>` for a page — only while it is
published; a renamed page is still found.

## 4. API contracts

All under `app/routers/site.py`. Public routes use no sign-in, show published data only and
answer 404 for a draft (listed in `test_access.py` with their reasons). Signed-in routes
have who-may rows in `test_authorization.py`.

| Route | Who | Body / answer |
|---|---|---|
| `GET /api/site` | anyone | `SiteOut`: `name`, `short_name`, `logo_url?`, `accent?`, `contact_email?`, `press_email?`, `address?`, `legal_notice: PageLink?`, `privacy: PageLink?`, `club: {id, slug, name, short_name}?`, `pages: PageLink[]` (published top pages, in order, no legal ones), `about: SiteAbout?` |
| `GET /api/site/pages` | anyone | `PageSummary[]`: every published page but the legal ones, in order — `id, slug, title, preview?, parent_id?, position, picture?` (`picture: {url, srcset, alt, width, height, credit?}`); the club home's chapters are those with `parent_id: null` |
| `GET /api/site/pages/{slug}` | anyone | `PageOut` = `PageSummary` + `body` (library pictures with sizes and credit, `media.for_readers`), `parent: PageLink?`, `children: PageSummary[]` (published); 404 `site-page-not-found` for a draft or unknown slug |
| `GET /api/site/old-address?path=` | anyone | `{to}` — the current address of what the old one became; 404 `old-address-not-found` |
| `PUT /api/admin/site` | the site's `admin` | `SiteUpdate`: the whole row — `name`, `short_name` (required), `logo_url?`, `accent?` (`^#[0-9a-fA-F]{6}$`), `contact_email?`, `press_email?`, `address?`, `legal_notice_page_id?`, `privacy_page_id?`, `club_id?` → `SiteOut`; 404 `club-not-found`/`site-page-not-found`, 409 `site-legal-page-draft` |
| `GET /api/admin/site/pages` | the site's `editor` (and `admin`) | `PageAdmin[]` — drafts too: `PageSummary` + `body` (as stored), `media_id?`, `published`, `updated_at` |
| `POST /api/admin/site/pages` | the site's `editor` | `PageCreate`: `title` (required), `slug?` (from the title if absent), `preview?`, `body`, `media_id?`, `position`, `parent_id?`, `published` → 201 `PageAdmin` |
| `PATCH /api/admin/site/pages/{id}` | the site's `editor` | `PageUpdate`: only what is sent; a new `slug` leaves the old path as an old address → `PageAdmin`; 409 `site-page-path-reserved`/`-taken`, `site-page-is-legal` (unpublishing), 422 `site-page-parent-loop` |
| `DELETE /api/admin/site/pages/{id}` | the site's `editor` | 204; its children move up to its parent; 409 `site-page-is-legal` |

| `GET /api/site/feeds` | anyone | `FeedSource[]`: `id, label, club: SiteClub?`, in order — the list's choice of source |
| `GET /api/site/feed-items?feed_id=&limit=&offset=` | anyone | `Page[FeedItemOut]`: `id, title, link, summary?, published_at, source: {id, label}`, newest first (`FeedItemFilter`) |
| `GET /api/admin/site/feeds` | the site's `editor` | `FeedAdmin[]` = `FeedSource` + `url, club_id?, position, fetched_at?, error?, error_detail?, item_count` |
| `POST /api/admin/site/feeds` | the site's `editor` | `FeedCreate`: `url, label` (required), `club_id?`, `position` → 201 `FeedAdmin` (not fetched); 422 `feed-url-invalid`, 409 `feed-url-taken`, 404 `club-not-found` |
| `PATCH /api/admin/site/feeds/{id}` | the site's `editor` | `FeedUpdate`: only what is sent; another `url` drops the old items → `FeedAdmin`; 404 `feed-not-found` |
| `DELETE /api/admin/site/feeds/{id}` | the site's `editor` | 204, its items with it |
| `POST /api/admin/site/feeds/{id}/fetch` | the site's `editor` | fetches now → `FeedAdmin`, 200 also when the feed failed (its `error` says why) |

A series' or an event's editor writes **no** site page (`SITE_EDITORS` in the who-may rows).
`PageLink` is `{slug, title, path}` with `path = "/" + slug`.

**Frontend routing.** A league's path is one free segment, so `/impressum` reaches the
`:league` routes first: `LeagueGate` answers an unknown league with `PathFallback`, and the
catch-all `*` route is `PathFallback` too. `PathFallback`: a single segment → `GET
/api/site/pages/{slug}` → `SitePageView`; else, or on 404, `GET /api/site/old-address` →
`<Navigate replace>`; else home. A draft is a 404 like any unknown path.

## 5. Tests — and how each layer proves the rule

| Layer | Where | What it holds |
|---|---|---|
| Architecture | `api/tests/architecture/test_rules.py` | `test_the_code_names_no_site` (the rule, ratchet); `test_reserved_paths_are_the_routes`; no router gains a query; every Problem code worded |
| | `test_access.py`, `test_authorization.py` | the four open routes with reasons; the five signed-in routes' who-may rows (a draft page is part of the world) |
| Story | `api/tests/stories/test_site.py` | A-16: the association's row and legal pages; only the admin changes it; the legal pages are never a draft (seen failing with the guard off); the migration writes the row only where leagues exist. R-4: draft → published → top row, children, cleaning; reserved and taken paths; a changed path leads on; no parent loop. A-17: a permalink leads to the post |
| Unit | `api/tests/unit/test_migrations.py` | the models and `0008` agree |
| E2E, association profile | `e2e/site-profile.spec.ts` (first group), `e2e/visitor.spec.ts` | logo alt and tab title from the row; `/legal-notice` → `/impressum`; footer links; nothing else changed (the existing visitor/home specs) |
| E2E, club profile | `e2e/site-profile.spec.ts` (group with `{ profile: "club" }`) | the same frame and footer reading a club's row; its pages at their paths; no sideways scroll |
<<<<<<< HEAD
| WordPress (A-17) | `api/tests/fixtures/wordpress/<host>/` recorded answers of `/wp-json/wp/v2/{posts,pages,media}` (and the root `/wp-json/`) — a sample of the RRV's and the ASVW's sites, paged three at a time (`scripts/record-wordpress.py`) — served by an `httpx.MockTransport`; `media._transport` for the pictures. `tests/unit/test_wordpress_mapping.py` (the text: shortcodes, galleries, thumbnails, links), `tests/stories/test_wordpress_import.py` (counts, member lists, a second run, a changed post, old permalinks, clashes, the dry run, `--profile`) | never a live call (CLAUDE.md: outside APIs only through recordings) |
=======
| Feeds (R-5, B-25) | `api/tests/unit/test_feed_parsing.py`, `api/tests/stories/test_feeds.py`, `e2e/gathered.spec.ts` (both profiles) | recordings of the RRV's and its member clubs' feeds in `api/tests/fixtures/feeds/`, served by an `httpx.MockTransport` (`feeds._transport`, `feeds._public`); the e2e stacks' practice feeds are stored, never fetched, and the feed an editor adds there is refused by the guard before any request |
| WordPress (next) | `api/tests/fixtures/wordpress/<host>/` recorded answers of `/wp-json/wp/v2/{posts,pages,media}` (and the root `/wp-json/`), served by an `httpx.MockTransport`; `media._transport` for the pictures | never a live call (CLAUDE.md: outside APIs only through recordings) |
>>>>>>> worktree-agent-abcf517736e5a6e8c

**Running both profiles.**

```bash
scripts/dev-stack.sh --workers 4                    # association: api 8000+, web 5173+, sbl_e2e_<i>
node_modules/.bin/playwright test                   # every spec not tagged @club

scripts/dev-stack.sh --workers 4 --profile club     # club: api 8100+, web 5273+, sbl_e2e_club_<i>
SBL_E2E_PROFILE=club node_modules/.bin/playwright test   # only the @club groups
```

Both stacks run side by side (own ports, own databases, own SAP fake port). The club
profile's database is migrations + `app/practice_site.py`: the *Practice Sailing Club*
(`psc`) as the site's club, `/impressum` and `/datenschutz`, top pages `/about-us` (child
`/statutes`) and `/youth`, one news post, and the accounts `admin@sbl.example.com` (site
admin) and `redaktion@sbl.example.com` (site editor) — the same addresses as the
association's cast. A spec for the club profile is
`describeStory("ID: …", body, { profile: "club" })` (tag `@club`);
`playwright.config.ts` runs only `@club` with `SBL_E2E_PROFILE=club` and never without it.
**A feature that differs by profile proves both**: a group per profile, same assertions where
they apply.

**A new site-dependent text?** Put it in the settings row (new column + migration + `SiteOut`
+ `SiteUpdate`), a page, or seed data — and watch `test_the_code_names_no_site` stay green.

## 6. Open points

1. ~~**Mails**~~ — done: `app/mail.py::Sender` from the row (`site_sender`), templates get
   `sender_name`, `sender_address`, `site_name`; a German sentence names the site in quotes
   or after a noun (*auf die Website „…“*), so no declension is needed — a genitive column
   was the alternative and is not worth it. Before the next production deploy: the
   sending address is `SBL_MAIL_FROM`, else `website@` the host of `SBL_SITE_URL` — on the
   association's server either gives `website@deutsche-segelliga.de` as before, but check
   that one of them is set as expected.
2. ~~**The association's home texts and board**~~ — done: `site_settings.about`,
   `league.about` (migration `0010_site_about`, word for word). No screen to edit them yet.
3. ~~**The DPA**~~ — done: the party sentence names the processor from the row's name
   (`{processor}`), the rest says *the processor*. Chosen over a page because the DPA is
   versioned with its catalog text (`DPA_VERSION`) and in two languages, while a page has
   one; the meaning did not change for the association, so the version stays. On a club's
   installation the club is its own processor's customer — whether a club site needs the
   DPA at all is open.
4. **English legal texts:** the pages are German; the English translations that were in the
   catalog went with the move. A page has one language — a second page per language and a
   language per page is a later decision.
5. **The «…» marks** for values to follow were highlighted by the old legal component; in a
   page they are plain text.
6. **A legal page from a file** (the owner's second option): not built — a DB page is
   enough so far.
7. **Per-installation assets** (`web/public/`: favicon, apple-touch icon, the DSL logo,
   board portraits) ship with every build; a club installation still serves the DSL's
   icons. The favicon from the settings (a column `icon_url` and `useSiteDocument` setting
   the `<link rel=icon>`) would close it — left open: it needs `SiteUpdate` to grow while
   the settings screen is being built against it.
10. **The leagues' table marks** (`content/index.ts` `TABLE_MARKS`, `MEMBER_LEAGUES`) are
    the association's rules keyed by league slug — they name no site and do nothing on a
    club's installation, but are data in code; `Series.scoring` is their place.
8. **Real 301s** for old addresses: today the SPA follows them (`<Navigate replace>`); a
   search engine sees a 200 first. A Caddy rule asking the API would make them real.
9. **`/impressum` and `/datenschutz`** are pages of the association's database; a club
   installation gets its own from its import or its admin.
