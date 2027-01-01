# Site structure — pages, URLs, what expands

Option E of issue #14, *"chapters on top, depth behind"* (decided 2026-10-11), built in
Stories B-13–B-16 (`web/src/pages/league/`, `web/src/components/site/`): the leagues are
data (`League`, `GET /api/leagues`, `GET /api/leagues/{slug}`); news, press, pictures and
documents come from the API, the videos and the association's own texts are static
content behind hooks (`web/src/content/`).

## What the site is

One application for the association's competitions and for the association itself. The
1. and 2. Liga are two leagues, each a top-level entry; old `/dsbl/…` addresses go to the
1. Liga's same page.

| Competition | Path | Made of |
|---|---|---|
| **1. Liga** — 1. Segel-Bundesliga | `/1-liga` | one series a year: 18 clubs, 6 matchdays |
| **2. Liga** — 2. Segel-Bundesliga | `/2-liga` | one series a year: 18 clubs, 5 matchdays, sailed at the 1. Liga's venues and weekends |
| **Junioren** — Deutsche Junioren Segel-Liga | `/junioren-liga` | one series a year, AK16–AK23 |
| **DSL-Pokal** | `/dsl-pokal` | one event a year, autumn |
| the association, Deutsche Segel-Liga e.V. | `/` | its own pages |

The association's members are the 36 clubs of the 1. and 2. Liga. The last four of the
1. Liga go down and the first four of the 2. Liga go up. Places 13–18 of the 2. Liga have
to requalify at the DSL-Pokal.

## The one navigation row

Every page has the same row at the top, and only one: the **logo** and **Verein**
(*Association*, both the association's home) · **1. Liga · 2. Liga · Junioren · DSL-Pokal**
· the **account** at the right (*Sign in*, or *My space*). Topics such as
results, media and press are not in the row. Each one is a chapter of the league's page
and has a full page behind that chapter.

On a chapter page the row lies over the picture. On a depth page it is solid and sticky,
with the same entries and the current league marked. The league's own pages — *Standings ·
Season · Notice board · Clubs · News · Media · Press · About* — are a row of links under
the depth page's picture (layout A), the sheet's pills (B) or the left column (C).

**At most two rows of navigation, ever.** The second exists only on a matchday page: it
names the matchday (*"Act 5 · Berlin, 18–20 Sep"*) and lists what it has (*notice board,
results, pairing list, crews, live, media*). It sticks under the first, so which matchday
you are on and what else it has stay in view while you scroll. There is no breadcrumb:
the top row already says where you are.

## The league's page: chapters

`/1-liga` is one page of chapters over one picture that stands still, with a column of
dots on the right to jump between them. A thumb can slide along the dots, which shows
every chapter's name, and the page follows. Each chapter is a **preview** that ends in a
link to its **own page**. That link is what option E adds to option A.

```mermaid
flowchart TD
  top["Top bar: logo · Verein · 1. Liga · 2. Liga · Junioren · DSL-Pokal · account"]
  top --> lg["/1-liga — the chapter page"]
  lg --> ch1["Standings"] & ch2["Results (while live)"] & ch3["News"] & ch4["Media"] & ch5["About"] & ch6["Archive"]
  ch1 -->|"full standings"| p2["/1-liga/standings"]
  ch2 -->|"results of the act"| p1["/1-liga/2026/act-6/results"]
  ch3 -->|"all news"| p5["/1-liga/news"]
  ch4 -->|"pictures"| p6["/1-liga/media"]
  ch5 -->|"how it works · clubs · press"| p8["/1-liga/about"]
  ch5 --> p4["/1-liga/clubs"] & p7["/1-liga/press"]
  ch6 -->|"a year"| p9["/1-liga/2025/standings"]
  p2 --> p3["/1-liga/season"]
  p3 --> nb["/1-liga/notice-board — season documents"]
  p1 --> tabs["tabs: Notice board · Results · Pairing list · Crews · Live · Media"]
```

| Chapter | Preview | Its page |
|---|---|---|
| **Season 2026** (the current year; *Standings* when there is none) | the top five and the year's matchdays; the page's title. **Before the first race** (no series' `racing_started`): the clubs entered so far (crests, names, further teams under their club; *Entered so far: n of m*) and the matchdays with dates, venues and hosts — no table, no points (2026-12-29) | `/:league/standings` (before the first race: `/:league/season`) |
| **Results** | only while a matchday is live: the act, venue, host; links to live map and notice board | the act's results |
| **News** | three headlines | `/:league/news` |
| **Media** | what there is to watch | `/:league/media` |
| **About** | what the league is, its clubs, links to all clubs and the press centre | `/:league/about` |
| **Archive** | the earlier years; left out when there is none | `/:league/:year/standings` |

**A chapter's title is its name** (*Standings*, not *"Where everyone stands."*) — changed
2026-10-16; on the association's home only the first chapter carries the page's name.

The association's home `/` is a chapter page as well: *Now* (every league's current
matchday), *Leagues*, *News*, *For clubs* (the association's service: run your own event
here), *About* (history, board, member clubs → `/about`).

## The depth pages

| URL | Content | Expands in place |
|---|---|---|
| `/:league/standings` | the full table of each division, one under the other, a column per act; promotion, relegation and requalification marked; archive by year. Before the season's first race it is titled *Season 2026* and shows the clubs entered so far where the table will be, then the matchdays (dates, venue, host); no table | — |
| `/:league/season` | every matchday: dates, venue, host, divisions, state; calendar file | a matchday → its details and links into its tabs |
| `/:league/notice-board` | the **season's** documents: rules, notice of race, boats, entry | each group of documents |
| `/:league/clubs` | the clubs of each division | — |
| `/:league/news`, `/:league/news/:slug` | articles | — |
| `/:league/media` | photo galleries (and videos, when there are any — none since 2026-11-18) | — |
| `/:league/press`, `/:league/press/:slug` | press releases, press kit, print photos, accreditation, contact; a release's own address opens it unfolded (L.3) | a release → its text, its address in the bar |
| `/:league/about` | what the league is, what is at stake, the boat | — |
| `/about` | the association: history, board, member clubs | — |

## The matchday page

`/:league/:year/:act`, for example `/1-liga/2026/act-6`. The tab is the last path
segment (`…/act-6/results`), so every tab has its own URL. Without a tab the page opens
on *Results* once racing is done, and on *Notice board* before that.

| Tab | Content | Expands |
|---|---|---|
| **Notice board** | the matchday's announcements, newest first, marked by who issued them (race committee, jury, organizer); its documents (NoR, SIs, amendments) | an announcement → its text |
| **Results** | the ranking of the act; race by race | a flight → its three races, each in finishing order with the boats' colours |
| **Pairing list** | who sails which boat in which race | — |
| **Crews** | who sails for each club | a club → its crew |
| **Live** | the live map while racing, a replay afterwards | — |
| **Media** | the matchday's photos (and video, when there is one) | — |

The matchday is also where its own notice board, media and press release belong: option
C's idea, kept inside E.

## URLs and redirects

- **The league's path is stable across years.** `/1-liga` is the current season, by the
  existing rule for "the current year" (the newest one not in the future). A past year is
  `/1-liga/2025/…`.
- **Short paths are redirects, never copies:** `/:league/live` goes to the running act,
  else the next one (`…/live`); `/:league/results` goes to the last act sailed
  (`…/results`); `/:league/notice-board` holds the season's documents and links on to the
  current act's own notice board.
- **Other domains only choose the league.** A domain for the DSBL, the Junioren-Liga or
  the Pokal redirects permanently (301) to its path, and the association's domain serves
  `/`. This is how vodafone.de folds in old brands: kabeldeutschland.de lands on the
  matching topic, not on the home page. Old paths are redirected to the matching new page
  as well.
- **Today's URLs** (`/series/:id`, `/events/:id`) redirect permanently to the new ones;
  an unpublished event stays at `/events/:id` for whom the API shows it (F.11).
- **A year alone** (`/1-liga/2026`) goes to that year's season; a year the league does not
  have is *not found*.
- **An address the site does not know says so** (Story B-27): one *Not found* page,
  `noindex`, for an unknown path, league, act, year, id or post — never a silent jump home.
- **What runs no JavaScript** (Story B-28): Caddy fills an article's or a release's head
  tags in from `/api/share/head`; `/robots.txt` is a file, `/sitemap.xml` the API's.
- Route words are English (`results`, `notice-board`). The league's slug is data.

## Design

Clean: a picture under a dark shade, white type on frosted glass, one accent (the brand
blue), generous space, type doing the work. Pictures carry every page. A depth page opens on a big picture with its kicker
(*"DSBL · 15–17 Oct 2026 · Wannsee"*) and title (*"Final · Berlin"*) on it — decided
2026-10-11; a title below the picture would make the picture a thin strip. The picture stays
behind the whole page and the content lies on it in glass cards (decided 2026-10-18). A
slideshow shows no slide marks: on a chapter they read as a second set of dots beside the
chapter dots.

## Variants still open

A development switch (the **DEV** button, bottom left, wherever the dev tools are built in — the dev server and staging) toggles these.
Each is to be decided on the real device, not argued in the abstract:

| Variant | Options |
|---|---|
| Pictures | **photo** · **fade** (cross-fade, slow zoom) · **slide** (pushed in from the right) · **video** (a muted loop; only the chapter on screen plays — offered only while the site has a video) |
| Glass | card darkness, card blur, picture shade, text strength — sliders, with a reset |

**Decided 2026-11-18:** the site shows no videos. With none, no video section
is shown, the *video* picture setting is not offered, and a chapter with nothing to show
(no news; no videos and no pictures) is left out of the chapter page, its dot with it.

**Decided 2026-10-18:** the layout with a sub-menu (like my space: the rows on the
picture, a sticky sub-menu of pills with crumbs, one fixed picture, the content in glass
cards), chapters scrolling freely at their own height.

## Content sources

- **deutsche-segelliga.de** is the user's own site. Its texts (competitions, about, board,
  member clubs, news) may be taken over; of its pictures, only the **board's portraits**
  are kept (`web/public/media/`).
- **Every other picture comes from the media library** (decided 2026-10-23, Story R-2):
  the pages' backgrounds and slideshows are the league's library pictures
  (`useBackdrops`), and with none the page has a plain background — pictures may be
  deleted at any time without breaking a page. No picture is linked from another site.
- **No photograph in this repository** (decided 2026-12-22, EUPL): a fresh installation's
  seed draws test pictures (`app/seed_media.py`, credited "Testbild"). The association's
  own pictures — never DSBL GmbH's press pictures — are in production's
  library only, stored there once; staging copies them.
- **The league's other website is not pointed to** (decided 2026-10-23): no link, no
  credit line, no "rewritten from". Its news are rewritten in our own words; its videos
  are not shown.

## Open before the real build

From #14, still unanswered:

1. Which domains exist or are planned.
2. Whether the notice of race declares this site the official notice board. If it does,
   entries get timestamps, are never edited silently, and an amendment is a new entry.
3. How far back the archive goes.

Each piece becomes a story in `docs/userstories/` before it is built.
