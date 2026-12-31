# The frontend's building blocks

Every screen here is assembled from the same small set of pieces. This file is the list —
read it before writing a page, and add to it rather than beside it.

The reason is not tidiness. Each entry below replaced something that had been written out
by hand three times or more, and in every case the copies had already drifted: two of them
used a different gap, one had lost its empty state, one had lost the rule that keeps the
page from zooming out on a phone. A pattern that has to be remembered is a pattern that
will eventually be remembered wrong.

## Where things live

Everything shared lives in `web/src/components/`. A component never imports from
`web/src/pages/` — that direction is what tells you something is in the wrong file.

| File | Holds |
|---|---|
| `Async.tsx` | `Async` — one request, rendered |
| `Blocks.tsx` | `Loading`, `ErrorMessage`, `Empty`, `PageHeader`, `Badge`, `StatusBadge`, `LiveBadge`, `TableFrame`, `MatchdayCard`, `TwoLine` (a name with a muted line under it) |
| `Layouts.tsx` | `Stack`, `CardGrid` |
| `LinkCard.tsx` | `LinkCard` |
| `Tip.tsx` | `Tip` — the tooltip, in place of `title` |
| `Form.tsx` | `Section`, `Field`, `Message` |
| `RowLink.tsx` | `RowLink` — a list's row that opens a page of its own inside the section (the whole card the link, `→`; the jury office — a club's squads and crews are tables, V-12); `BackLink` — that page's first line, back to the list |
| `TransferList.tsx` | `TransferList` — the two-pane "move it across" picker |
| `SearchSelect.tsx` | `SearchSelect` + `useSearchTerm` — a dropdown over a list that grows: a search box asking the server, the first page of matches, "N more" |
| `ClubSelector.tsx` | `ClubSelector` — `TransferList` for clubs out of a given list (an event's candidates), filtered as typed; `SiteClubSelector` — every club on the site, searched and paged on the server (#87) |
| `LineupPanel.tsx` | `LineupPanel` — a matchday's crew from the squad, with roles (Story V-2) |
| `Tabs.tsx` | `TabbedView` |
| `Steps.tsx` | `Steps` — where you are in a short, ordered sequence (Story VA-6) |
| `AddButton.tsx` | `AddButton` — the "＋" top-right of every admin list, leading to its `/office/<area>/new` page |
| `AddDialog.tsx` | `AddDialog` — the same "＋", opening a dialog, for an entry with no page of its own (a member, a person named to a role) |
| `GrantForm.tsx` | `GrantForm` — name one person (by their account's email) to one or more relations on an object, and with `addMember` to a club; inside an `AddDialog` |
| `FinishOrderPad.tsx` | `useFinishOrder`, `FinishChip`, `FinishOrderPad` — a race's result as taps (Stories WL-2, WL-3) |
| `SquadPanel.tsx` | registering a squad (Story V-1), used by `/admin` and the club's page in my space (`/me/club/:id`) |
| `Select.tsx` | `Select` — **the** dropdown: a native `<select>` that sets its own colours, sized `field` / `inline` / `row` / `touch`; `oxlint` refuses a bare `<select>` |
| `RoleSelect.tsx` | `RoleSelect` — helm / crew beside a name on the right pane of `SquadPanel` and `LineupPanel`; their shared draft is `useRosterDraft` (`lib/useRosterDraft.ts`) |
| `ClubLink.tsx` | `ClubLink` — a club's name where it is shown to read: the abbreviation (or `teamLabel(team)`, or children) linking to `/clubs/:id`, the full name as `Tip` (Story B-15). Never hand-write a link to `/clubs/:id`; never inside a button, a select or another link |
| `SailorName.tsx` | `SailorName` — a sailor's name in a squad or lineup: a link to their page, or plain text when they switched it off (Story S-4). Never hand-write a link to `/sailors/:id` |
| `PersonDocuments.tsx` | `PersonDocuments` — a person's licences on demand, for their organizers, on a person's row (Story S-5); hides itself on `documents-forbidden`. `ExpiredBadge` |
| `FileDropzone.tsx` | `FileDropzone` — a file field you drop a file onto or tap to choose; checks the type on drop, keeps a hidden `<input type="file">` carrying the `testId` for `setInputFiles` |
| `Crest.tsx` | `Crest` — a club's crest or an event's logo, `sm` / `md` / `lg`, the abbreviation standing in when there is none (Story V-3), asked for as WebP in the size it is drawn (`lib/pictures.ts::sizedPicture`, B-23). Never a bare `<img src={…logo_url}>` |
| `MediaPicker.tsx` | `MediaPicker` — the picture library where a picture is wanted (the editor, a post's own picture): pick, upload, fetch from a web address, drop; hands the library entry to `onPick` (Story R-2) |
| `MediaContextSelect.tsx` | `MediaContextSelect` — an event or a series (or none) for a picture, series with their events under them |
| `Lightbox.tsx` | `Lightbox` — pictures full screen, one at a time (Story R-3): previous/next by button, swipe or arrow keys, Escape closes; the page behind does not scroll and the focus stays inside. Controlled — the gallery holds the index (`null` is closed) |
| `ConfirmDialog.tsx` | `ConfirmDialog` — a step that changes what someone else holds asks first in a modal: the question naming who and what, the consequence, *Cancel* and the action; controlled, one per list (taking a judge off, withdrawing a request) |
| `ConfirmButton.tsx` | `ConfirmButton` — an action that cannot be taken back asks once more, in place: prompt, the real button, a way out |
| `CrestEditor.tsx` | `CrestEditor` — a club's crest, edited from the crest itself (Story V-3); the admin club list, the club's page in my space, and the public club page's header (`size="lg"`, Story V-11) |
| `EditPen.tsx` | `EditPen` — the pen in the corner of the card it edits, shown on hover or focus (always on a touch screen), rendered only for whoever may edit (Story V-11); `PenIcon`, the pen itself, which `CrestEditor` draws too. Never a separate *Edit* button beside the thing |
| `ApplicationDecisions.tsx` | `ApplicationDecisions` — the clubs' applications to one series or one event still to decide, each *Accept* or *Reject* with an optional reason (Stories A-9, V-5, V-6); the series' *Clubs & registrations* and the event's *Clubs* |
| `ClaimParts.tsx` | `ClaimStatusBadge`, `ClaimSummary`, `ClaimItems`, `ClaimReceipts` — one expense claim as both the claimant and the decider see it, in my space (`/me/…`) (Stories F-2 to F-6) |
| `HelpLink.tsx` | `HelpLink` — the "?" beside a heading that opens the help on that one thing, by handbook anchor (Story B-18) |
| `Layout.tsx`, `Breadcrumb.tsx` | the frame around every page (Story A-12) |

## The pieces

### `Async` — one request, rendered

```tsx
const clubs = useAsync(useListClubs());

<Async state={clubs} testId="clubs" loadingText={t("loading")} empty={t("empty")}>
  {(data) => <CardGrid>…</CardGrid>}
</Async>
```

Loading, error, empty, content. `children` is a *function*, so it runs only when there is
data and `data` inside it needs no null check. The testids follow from `testId`:
`clubs-loading`, `clubs-error`, `clubs-empty` — which was already the convention in twelve
hand-written copies, so nothing about the tests changed when they were replaced.

Omit `empty` when a page draws its own empty state inside a frame it wants to keep (a
search box above an empty result list, for instance).

### `Stack` — things down the page

```tsx
<Stack gap={6}>…</Stack>
```

`grid-cols-[minmax(0,1fr)]`, never a bare `grid`. This is Story A-10 in a component: a
grid's `auto` column is sized by its items' *min-content* width and its items stretch to
the column, so one wide table anywhere inside pushes the whole stack past the viewport —
and mobile Chromium answers that by zooming the entire page out. 412 px of viewport
rendered as 754, every tap landing next to what it aimed at, and nothing looking broken.

`Stack` means **always one column**. A responsive grid that starts at one column and
becomes two (`sm:grid-cols-2`) is a different thing and keeps its class string.

### `CardGrid` — a list of cards

```tsx
<CardGrid columns={3} testId="clubs-list">
  {clubs.map((club) => <li key={club.id}><LinkCard … /></li>)}
</CardGrid>
```

One column on a phone, two from `sm`, three from `lg` when asked. A `<ul>` by default,
because a list of cards is a list.

### `LinkCard` — a card that is a link

```tsx
<LinkCard to={`/clubs/${club.id}`} testId={`club-card-${club.id}`}
          title={club.name} description={club.city} lead={<Crest />} aside={<StatusBadge …/>}>
  optional body
</LinkCard>
```

`lead` is the crest or logo on the left, `aside` the badge on the right. The title
truncates rather than pushing the badge out of the card.

### `Section`, `Field`, `Message` — forms

`Section` is a titled card with a hint. `Field` is a label bound to its control by `htmlFor`
— deliberately not by wrapping it, because wrapping a `<input type="date">` makes every
click re-toggle the native picker. `Message` renders a save's success or failure.

Plain `<input>` elements rather than HeroUI inputs: these forms are a tool, and a plain
input behaves more predictably inside one than a component with its own state.

### `Tip` — a tooltip

```tsx
<Tip text={club.name}>
  <Link to={`/clubs/${club.id}`}>{club.short_name}</Link>
</Tip>
```

Replaces the browser's `title` attribute, which is free and ugly: a system rectangle in
the OS font, appearing after a delay nobody can change, and invisible on a touch screen.

It **clones** its child rather than wrapping it, because half of these sit on a `<th>` or
`<td>` that may not have a `<span>` between it and its row — so it adds handlers, not an
element. The bubble is rendered through a portal and positioned `fixed`, because a CSS
`::after` bubble is clipped by every ancestor that hides overflow, and the two places that
most need a tooltip here are a `truncate`d name and a cell inside the horizontally
scrolling panel. Empty `text` renders the child alone, so a caller may pass a value that is
sometimes absent.

The bubble opens above its trigger, or **below it when there is no room above** — measured
after mount in a layout effect, because the bubble's height depends on how its text wraps
and a fixed threshold is wrong for exactly the long strings that need a tooltip. It ran off
the top of the window on the breadcrumb before that.

In an iterator, the `key` belongs on the `Tip`, not on the child — it is the outer element
now.

### `HelpLink` — the "?" that opens the help on this

```tsx
<h2>{t("roles.title")} <HelpLink anchor="roles-matrix" /></h2>
```

A small "?" with a tooltip, linking to `/help/<page>#<anchor>`. It takes a handbook
**anchor**, never a path: which page owns an anchor is `web/src/handbook/index.ts`'s
business, and anchors are what the help promises to keep (the structure lock in
`scripts/check-docs.py`), while pages may be split or renamed around them. An anchor no
page has renders nothing, so a link is never a "?" that lands on an empty page. The
testid is `help-link-<anchor>`. For "help for the whole screen" use `helpFor(pathname)`
from the same module, as the account menu does — never write a `/help/…` path by hand.

### `Badge` — a small label in a tone

```tsx
<Badge tone="danger" testId={`doc-expired-${doc.id}`}>{t("documents.expired")}</Badge>
<Badge tone="success" pulse>{statusText("live")}</Badge>
```

The rounded pill every status, role and warning label is: `StatusBadge`, `LiveBadge`,
`ClaimStatusBadge`, `ExpiredBadge`, a member's relations, the "minor" mark. Tones are
named by meaning — `neutral`, `muted`, `success`, `warning`, `caution`, `danger`,
`brand` — so a status map reads as a decision ("cancelled is danger") rather than as a
palette, and six hand-written copies of the same class string no longer drift apart in
padding and shade. `pulse` adds the green "happening now" dot; any other attribute
(`role`, `data-state`) is passed through to the `<span>`.

### `LiveBadge` and `useLive` — the page hears about changes

```tsx
const live = useLive(event.published ? `event:${id}` : null, [
  getGetEventQueryKey(id),
  `/api/events/${id}/`,
]);
…
{event.status === "live" && <LiveBadge state={live} testId="matchday-live-badge" />}
```

`useLive` (`web/src/api/useLive.ts`, Story B-5) opens one Server-Sent-Events stream on an
event and, on every `change` frame, invalidates the targets it was given — the same
generated keys and path prefixes `useInvalidate` takes after a mutation, so the page
refetches through the client it always used and nothing arrives by a second path. It
reports `"live"`, `"reconnecting"` or `"off"`; in the last state it polls every twenty
seconds and retries the stream after a minute. Pass `null` as the topic for a draft: the
server answers a draft's stream with 404, and the hook would otherwise poll for nothing.

`LiveBadge` renders that state and nothing else. The rule it exists for: a lost connection
is a **badge, never an empty page** — TanStack keeps the last table on screen, the badge
says whether it is current. Show it only while something is actually live; a finished day
with a "Live" badge is a lie, and a planned one has nothing to stream yet. The hook itself
may stay mounted regardless, so the page hears the start.

### `useFinishOrder`, `FinishChip`, `FinishOrderPad` — a race's result as taps

```tsx
const order = useFinishOrder(race, standings, { onChange: (body) => save.mutate({ … data: body }) });
<FinishChip boat={boat} teamName={team} row={order.rows[boat.number]} onTap={() => order.tap(boat.number)} />
```

Two screens record results — the results tab (WL-2, the correction screen) and the
race-control page (WL-3, the one used on the water) — and they must not drift apart on
what a tap means, which position comes next, or what is sent. The state is one hook; the
chip is one component, compact in a table cell or large on the pad. The pure rules (codes,
"complete", the redress suggestion) are `lib/results.ts`.

The screens differ in *when* they write, and that is the one option: the results tab passes
`onChange` and writes through on every change; the race-control page passes a `mirrorKey`
instead, keeps taps in `localStorage` until "Finish", and so a mis-tap on the last boat does
not end the race by itself. With flag X up, `tap(boat, overEarlyCode)` marks the boat over
the line with the code the preparatory flag prescribes instead of giving it a place.

### `TabbedView` — tabs, with the selection in the URL

```tsx
<TabbedView tabs={tabs} param="view" testIdPrefix="matchday" label={t("viewLabel")} />
```

Each tab's `render` is a function, so only the selected panel mounts and an unopened tab
issues none of its queries. The selection lives in a query parameter, so a tab can be
linked, survives a reload, and the Back button steps between tabs. It owns the roving
tabindex, the arrow keys, and the horizontal scroll guard — the parts that get dropped
when a strip is copied.

**Who sees which section of the workspace is declared in `lib/workspace.json`** (Story
Z-10), not in the page — data, read by `lib/workspace.ts` and by the backend's check: every
context's groups and sections, each with the relations that show it (`for`, a relation or
a `holders` name such as `ORGANIZERS`) and the routes it stands for (`routes`, POLICY keys
of `api/tests/architecture/test_authorization.py`, which holds them against who is shown
the section). `WORKSPACE` is that declaration with each `for` expanded, and
`sidebar(kind, relations)` / `hasSection` answer the sidebar's and the guards' question;
`switcherEntries` builds the context switcher from `GET /api/me/contexts`, `sectionPath`
gives every section its address. The help's places (`handbook/places.ts`, Story B-18) read
the same declarations to decide whether a reader gets a link or plain words — so a new
section, or a changed `for`, is declared in that file first — with its routes — never only
in the screen.

### `WorkspaceFrame` — a page of My space

`pages/me/Workspace.tsx`. A context page hands it its sections — each a key from
`lib/workspace.ts`, a label, the to-do codes it clears and a `render` — and the section
in the URL (`/me/club/7/members`); the frame draws the context switcher, the sidebar
(only the sections the declaration gives *and* the page has built), the breadcrumb
(`ASVW › People › Members`, published with `setPageCrumbs`), and the section. From
1100 px the sidebar stands left; narrower, one bar of two buttons (*context ▾ ·
section ▾*), only one of the two in the DOM. A section I do not have redirects to the
context's overview. Specs open a section with `openSection(page, kind, key)` from
`e2e/layout.ts`, which works at both widths. The switcher's search (#34) labels a section
by `space:workspace.sectionLabels.<kind>.<key>`, not by the page's `label` — so a new
section needs its words there too, in both languages (`web/tests/test_workspace.ts`
fails without them).

**A row of a section's list opens a page of its own inside the section**, never in place
(decided 2026-12-23: the owner did not want a card inside a card) — a club's squad
`/me/club/7/squads/12`, an event entry's crew `/me/club/7/crews/40`, the jury office's
event `/me/jury/events/5`. The route is `…/:section/:item`; the page gives that section's
`WorkspaceSection` an `item` (its name), and the frame puts it in the breadcrumb after the
section, whose crumb then leads back. The page itself is flat: a `BackLink`, its heading,
then its blocks (`Section`, `SquadPanel`, `LineupPanel`) side by side, none inside another.

A club, series or event page builds on `ContextFrame` (`pages/me/ContextFrame.tsx`), which
finds the context, adds its *Overview* (to-dos, state, and whatever the page passes as
`overview` — an event's readiness reasons) and hands the rest to the frame. An object's
admin work comes in as sections made of the administration's own blocks, never a second
copy: the event's *Set up* and *Race day* (`pages/me/event/EventSections.tsx`) render the
exported blocks of `admin/events/EventPanel.tsx` (`EventDates`, `EventClubs`, `EventDraw`,
`EventPrint`, `EventLifecycle`, `EventClosing`, …), test ids and all.

### `Steps` — where you are in a short, ordered sequence

```tsx
<Steps testId="admin-events-steps" current={step} steps={[t("stepGeneral"), t("stepClubs"), t("stepPairing")]} />
```

The marker row above a wizard: done steps carry a check, the current one is filled, the
rest are outlined. `current` is 1-based, and a value past the last step means "all done".
Not `TabbedView`: tabs let the reader jump anywhere and keep the choice in the URL, and
neither is wanted where each step needs what the one before it produced — a half-created
event is not a place to link to. Each step is `${testId}-${n}` with
`data-state="done" | "current" | "upcoming"`, which is what a spec asserts on.

### `AddButton` — the "＋" top-right of a list

```tsx
<Section title={t("title")} action={
  <AddButton label={t("newButton")} to="/office/series/new" testId="admin-series-new-button" />
}>
  …the list…
</Section>
```

`Section`'s `action` slot sits beside the title. The section is the list; creating is a page
of its own — `/office/<area>/new`, built on `pages/AdminNewPage.tsx` (`NewEntryPage` for the
access rule, breadcrumb and card; `AfterCreate` for "Back to the list" and "Create
another"; `CancelButton`). A form embedded above the list put the thing being worked on
below the fold, asked for input before showing what was already there, and could not be
linked to or returned to with the back button. Same corner, same sign on every admin list,
so nobody has to find out where a screen hides its "new".

### `AddDialog` — the "＋" for an entry with no page of its own

```tsx
<AddDialog label={t("access.newButton")} title={t("access.newTitle")} testId="event-access-7">
  {(close) => <GrantForm object="event:7" testId="event-access-7" onWritten={refresh} onDone={close} />}
</AddDialog>
```

The same "＋" in the same corner as `AddButton`, opening a dialog (HeroUI `Modal`) instead
of a page — for what is only an entry in the list it is added to: a member, a person named
to one or more roles at once (`GrantForm`, which `AccessPanel` and a club's *People*
use; there `addMember` puts *Member* first — a membership, not a tuple). A thing with a
page of its own (an event, a series, a club) still gets `AddButton`. **Never a form
written out under the list**: on a club's *Members* that showed the same people in two
tables, and asked for input before anyone wanted to add anyone. Test ids: `${testId}-open`, the
dialog `${testId}-dialog`.

### `Pager` — one page of a long list

```tsx
const [offset, setOffset] = useState(0);
const query = useListEvents({ limit: PAGE_SIZE, offset },   // PAGE_SIZE from api/useApi
  { query: { placeholderData: keepPreviousData } });
...
<Pager page={query.data} onOffset={setOffset} testId="events" />
```

The other half of Story A-13's envelope: the backend answers a growing list as
`{ items, total, limit, offset }`, and this turns the last three numbers into "26–50 of
180" plus the two buttons. It renders **nothing** while everything fits on one page.

Two things it cannot do for you, both easy to forget:

* **`placeholderData: keepPreviousData`** on the hook. The offset belongs in the query key,
  so every step is a different query — without the placeholder, `data` empties and the
  table is replaced by a spinner between pages.
* **Reset the offset when a filter or search term changes.** Page 4 of the previous search
  says nothing about this one, and an offset past the end answers empty.

A list that grows — clubs, series, events, people — is **never** asked for whole and
narrowed, sorted or picked from in the browser: that stops silently at its hundredth row
(#90). It is paged (`Pager`) or searched on the server (`SearchSelect`). Only a list
bounded by its subject (the judges asked for one event) may ask for `WHOLE_LIST` rows,
each such use named with its reason in `web/scripts/check-lists.mjs`, which refuses any
other (`pnpm check:lists`, in `scripts/check.sh`).

### `SearchSelect` — a dropdown over a list that grows

```tsx
const search = useSearchTerm();                       // the box's text, debounced into q
const found = useListAllSeries({ q: search.q, limit: PAGE_SIZE },
  { query: { placeholderData: keepPreviousData } });
<SearchSelect search={search} options={(found.data?.items ?? []).map(...)}
              total={found.data?.total} value={id} onChange={setId}
              none="—" label={t("…")} testId="…" />
```

A search box over a `Select`: the server answers the first page for the term, in its
order; "12 more — type to narrow" under it when it found more than it sent. Options may
carry a `group` (an `<optgroup>`, drawn in the server's order — `MediaContextSelect`
puts each event under its series). The chosen option stays when a later search no longer
finds it; an existing value nobody picked here comes as `chosen` — read it by id
(`useListAllSeries({ id })`). The select keeps `testId`, so `selectOption` works as on any
`Select`; the box is `${testId}-search`.

### `DataTable` — the one table

```tsx
const list = useListParams();
const query = useListPeople(
  { ...list.request, q: list.q || undefined, sort: list.sort ?? undefined },
  { query: { placeholderData: keepPreviousData } },
);
const columns = useMemo(() => helper.columns([...]), [t]);

<DataTable columns={columns} page={query.data} params={list}
           testId="admin-people" empty={t("sailors.emptyText")}
           search={t("sailors.searchHint")}
           rowTestId={(person) => person.id} />
```

Story A-13's table, on TanStack Table v9 (headless: the library owns the sorting state and
the row model, every element and class below is ours). It draws the header row, the body
and the `Pager`, puts `aria-sort` on the sorted column and makes each sortable header a
real button.

- **The server sorts.** `manualSorting` tells the table so; without it the rows of *one
  page* would be re-sorted among themselves, which looks like sorting and is not.
- **Mark a column `enableSorting` only where the endpoint can sort it** — its `sortable`
  map in the router. A header that promises more answers 422.
- Columns are built with `createColumnHelper<typeof TABLE_FEATURES, Row>()` from
  `lib/table.ts`, and **memoised**: a new array each render rebuilds the table.
- There is no `rowPaginationFeature`: paging is the URL's and the server's.
- **Filters sit in the header of the column they narrow** (the shape of Backbone's table,
  not its browser-side filtering): a column declares `meta: { filters: [{ param, label,
  options }] }` (`ColumnFilter`, `lib/table.ts`) and its header gets a funnel button with a
  popover of choices, "All" first. Each filter is a query parameter of the list
  (`list.filter(param)` into the generated hook), so the server narrows and a filtered
  list is a link. Declare only what the endpoint's `ListFilter` takes. Test ids:
  `${testId}-filter-<column>`, its choices `…-<param>-<value>` (`-all`).
- **`search`** puts the one search box above the table (`${testId}-search-input`), bound
  to `q` — over whatever the endpoint's `search_columns` are.
- A page a filter empties keeps the header: the empty text is a row of the table
  (`${testId}-empty`), so the filter that emptied it stays in reach.

A screen whose rows are *editors* rather than values — the admin event list, where every
row opens readiness, clubs, the draw and publication — stays a list and takes only
`useListParams` + `Pager`.

### `useListParams` — page, sort and search in the URL

```tsx
const list = useListParams();     // ?page=3&sort=-last_name&q=mann
list.request                      // { limit, offset } — spread into the generated hook
list.setQuery(value)              // also resets to page 1
```

The three live together (`lib/listParams.ts`) because they interact: a new search term
invalidates the page someone was on. Keeping them in the query string is what makes a found
row a link you can send, and what stops a reload from throwing the work away. It writes only
its own keys, so `?view=pairing` and `?tab=events` survive, and it uses `replace` — paging
should not fill the Back button with every step on the way.

### `RichText` and `RichTextEditor` — formatted text, shown and written

`RichText` shows the HTML of a post (Story R-1) as it is — safe **only** because the
server cleaned it on write (`api/app/services/rich_text.py`); never pass it anything else.
`RichTextEditor` is the TipTap editor editorial writes it in, a toolbar of HeroUI buttons
with `Tip`s. Both style the text with `.rich-text` (`index.css`), so the editor shows what
the page will. The editor is the module's default export, loaded with `React.lazy`:
TipTap is a few hundred kilobytes no reader needs. A toolbar control added there needs its
element added to the server's allowlist, or it is dropped on save.

### `JsonLd` — schema.org structured data in a public page

`<JsonLd data={…} />` puts one schema.org thing into the page as
`<script type="application/ld+json">` (Story B-26), so a search engine or an AI assistant
reads the event, the organisation or the article without parsing the layout. The thing is
built by a pure function in `lib/jsonLd.ts` from what the page already loaded — no request
of its own: `sportsEvent` (an act or event page: name, dates, venue, the host club as
organizer, `eventStatus`), `sportsOrganization` (the home page: the site and its leagues),
`newsArticle` (a post). `<` is escaped so no text can end the script. The shapes are
`web/tests/test_json_ld.ts`; a new kind of page gets its builder there and a case there.

## Adding to this

Two rules, both from `CLAUDE.md`:

- **The second time you write something, notice. The third time, extract it** — and put
  the reasoning inside the extracted thing, where the next person will read it.
- **Put the new piece in `components/` and add a row above.** A shared component nobody
  knows about is a component that gets written again.

## Colours — names, never shades (2026-10-21)

A page names a colour by what it is for — `text-foreground`, `text-muted`, `text-faint`,
`bg-surface` (`-secondary`, `-tertiary`), `bg-default`, `border-border`,
`border-separator`, `bg-accent` / `text-accent-foreground`, `text-link`, `ring-focus`,
`bg-warning-soft` / `text-warning-soft-foreground` (and `success`, `danger`) — never by a
shade like `text-slate-500` or `bg-amber-50`. The names are HeroUI's own plus `faint`, so
HeroUI's components and our markup follow the same variables, and **a theme is only those
variables** (`index.css`, "colours"): light under `:root`, dark under
`[data-theme="dark"]`. Floating panels (menus, popovers) take `bg-overlay`: a surface is
see-through on the dark theme. A selected pill is `bg-foreground text-background`.

The document is dark (`index.html`); `Layout` sets the internal screens' theme from the
top row's **`ThemeSwitch`** (Story B-19: dark by default, remembered in this browser by
`useTheme` in `site/settings.ts`) — nothing in a page changes. What
lies on a picture keeps its fixed colours — the chapter pages' text over their photo, a
photo's placeholder, the lightbox, the map's marks, the boats' own colours.
`pnpm check:colours` (in `check.sh`) fails on a shade anywhere else, and lists the files
allowed one with the reason.

## The site frame (issue #14, Stories B-13–B-16)

The public site's pages draw their own frame from `web/src/components/site/`; everything
else — my space, administration, help, a club, a sailor, the legal pages — sits in
`Layout`, which looks like a page deeper without its picture (2026-10-21): the same dark
ground, the top row and the sub-menu row sticking together (the breadcrumb on the left,
its last crumb the page's `h1`; a page's `TabbedView inHeader` beside it as pills), the
same `GlassFooter`, in the theme the switch chose (above).

- **`TopBar`** — the one row: logo, the leagues (`GET /api/leagues`), the account menu, in
  the theme's colours; the page puts the shade under it and makes it stick.
  **`Bars`** is it with the sub-menu (`LeagueSubBar`, or a matchday's `SubBar`) in the
  rows' shade; **`BARS`** their height, for scrolling and `sticky`.
- **`ChapterScroller`** — a league's (or the association's) page: chapters at their own
  height over one fixed `photo`, the dots on the right, each chapter ending in its own
  page. Only the first chapter's title is an `h1`.
- **`DepthPage`** — the frame of a page behind a chapter: its picture fixed behind it, the
  rows, the kicker and title (the page's `h1`), the content in cards. `Block` and
  `Expand` are its section heading and its row that opens in place.
- **`PageLoading`** — what an official page shows while its data is on the way: the same
  dark frame, never a white page.
- **`Cards.tsx`** — the official pages' building blocks, taken from the chapter page
  (2026-10-18): **`Card`** (a box, a link with `to`), **`MediaCard`** (picture first, then
  kicker, title, text — news, videos, photos, people), **`Panel`** (room for what is
  read closely: a full table, an article, the matchday's tables), **`CardRow`** and
  **`Columns`** (the grid),
  **`PillSwitch`** (one of a few, as pills — a matchday's division, the language). All
  are frosted glass in the dark theme's colours, because every official page lies on its picture;
  **`tone`** gives the type, line and pill classes for anything else on the glass, and
  `GLASS`, `BAR_SHADE`, `SHADE_ACROSS`, `SHADE_DOWN` and `PAGE_TITLE` the look's other
  pieces — written here once.
  The glass is `--glass` — a dark tint over a picture, the theme's surface on `Layout`'s
  plain ground (`.glass-plain`), where dark glass would be the ground's own colour. How dark and blurred the glass is, how far the picture is darkened and how strong the
  secondary text is are CSS variables (`--site-card-alpha`, `--site-card-blur`,
  `--site-shade`, `--site-text` in `index.css`), tuned live with the DEV switch's sliders.
  **`TextCard`** puts a text of its own (an introduction, a note) on a card: over a
  picture no small text lies bare. Write a page's content once with these, never with `bg-white/10` or `text-slate-600`
  by hand: that is what made each page look different. On a page deeper, the
  sub-menu's pages and the matchday's tabs come from **`SubBar`** / **`LeagueSubBar`**.
- **One column, one grid** (2026-10-18). The width belongs to the frame, never to the
  content: a chapter, and a page deeper, has one column (`data-column`), and every block in
  it spans that column — content sets no `max-w-*` (text *inside* a card may keep a
  readable measure). Tiles and splits sit on one 12-column grid with one gap:
  **`CardRow`** (1, 2, 3, 4 or 6 equal tiles; fewer tiles than columns share the row, so
  it never ends in a gap) and **`Columns`** (`halves`, or `twoToOne` — which breaks where a
  row of three does). A block that only stacks others says so with `data-flow`, so they
  are measured too — the frames' business (`ChapterScroller`, `DepthPage`, `Block`, the
  footer), not a page's; one meant to be as wide as its content (a pill switch, the
  "more" link) is `inline-*` and left out. `e2e/visitor.spec.ts` › *one column, one grid* measures every
  official page and names the block that breaks the rule — a hand-written `grid-cols-*`
  or `max-w-*` in a chapter fails it.
- **`GlassFooter`** (`Footer.tsx`) — the official pages' footer, the last band on the
  picture in the same column and grid — and the internal screens' too.
- **`Picture`** — a page's one big picture as photo, fade, slide or muted video
  (`settings.ts`).
- **`useActTitle`**, **`useCurrentActs`** (`acts.ts`) — "Act 2 · Kiel"; each league's
  act now or next, kept for minutes, for the footer and the association's home.
- **`DevSwitch`** — the open variants, mounted by `SiteShell` wherever `DEV_TOOLS` is.
- Content without a backend comes from **`web/src/content/`**, through hooks that return
  an `AsyncState` like a generated query — render it with `Async`, and the page does not
  change when the endpoint arrives.

## `StandingsTable`

A series' standings as a table — rank, club, points, a column per act (a missed act in
italics, the rule in its tooltip). One table for a series' own page (`/series/:id`) and
each division on a league's standings page, where `marks` (the league's promotion,
relegation and requalification ranks) colour the row's edge and add a legend. `actHref`
says where an act's heading leads; `testId` prefixes every testid.

## `Select` — one dropdown, both themes

A native `<select>` paints its own field and option list but takes its **text colour from
the page**. On the dark theme the text is white while the browser still draws white — the
pairing list's "all clubs" picker was white on white. `Select` names
`bg-surface text-foreground` itself, and the open list follows the theme's `color-scheme`
and the option colours `index.css` sets for the dark theme. Every dropdown is this component; `.oxlintrc.json` forbids `<select>`
anywhere else.

- **`size` says where it stands:** `field` (a labelled form control, full width, in
  `Field`), `inline` (a toolbar, as wide as its options), `row` (beside a name in a list,
  `RoleSelect`), `touch` (a thumb target on the water, `RaceControl`).
- **`tone="bar"`** is an entry of the top row rather than a field: no box, the row's own
  text, its pill shape and hover, a chevron of its own — the guest's language (Story
  A-12). `dark` gives its open list the dark scheme when the row is on a picture.
- **`invalid`** draws the red border and sets `aria-invalid`.
- **`className` is for layout only** — `flex-1`, `w-32`. A colour or padding there wins or
  loses by its place in Tailwind's stylesheet, not by its place in the list (docs/gotchas).

## `SapAttribution` — SAP's credit, one phrase, three shapes

"Results powered by SAP Sailing Analytics" with SAP's logo, wherever a result from SAP
Sailing shows and in the footer (Story B-21 — SAP's condition for using a server it
hosts). The wording is one i18n key (`common:sapAttribution.poweredBy`) and never varies;
what varies is the shape, as **CVA variants** (`class-variance-authority`):

- **`shape`**: `long` (one line, logo beside the phrase — under a table, in the footer),
  `square` (logo above, the phrase in two lines — a card or a tile), `mark` (the logo
  alone, the phrase its accessible name and tooltip — where there is no room);
- **`size`**: `sm` (default) or `md`; **`surface`**: `plain` (default) or `card`, its own
  ground and border for a place over a photo;
- **`href`**: an act's own page at SAP (`sap_leaderboard_url`), else sapsailing.com;
  **`when`** false renders nothing, so a table with no result from SAP carries no credit.

The logo (`web/public/brand/sap-logo.webp`) is SAP's own file from its repository,
transparent around the mark, so it stands on both themes; SAP Brand Tools' file replaces
it once access is granted. `className` places it (margins), never styles it.
