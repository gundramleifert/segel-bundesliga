/** The handbook store (Story B-18): the `<id>.<locale>.md` files beside this module,
 * parsed once at load.
 *
 * The pages are written by the `handbook` skill (`.claude/skills/handbook/`), and
 * `scripts/check-docs.py` holds them to the stories, the journeys, the routes and each
 * other. This module only reads them — it is the one place outside `App.tsx` that knows
 * where the help lives, so every link into it goes through `helpPath`, `anchorPath` and
 * `helpFor` rather than spelling `/help/…` out.
 *
 * The store holds every page **without its markdown**: the `?meta` import is answered at
 * build time by `vite.handbook.ts` (frontmatter and headings, parsed by `parse.ts`), so
 * the user menu's "help for this page" and `HelpLink` cost a few kilobytes on every page.
 * The markdown — some 270 kB — is `bodies.ts`, imported only by the help's page, which is
 * loaded with its route (REVIEW_2027-01 F.6). Both globs are literal and eager: a lazy glob
 * fetches each page over HTTP in development, and works in one mode only.
 */
import { matchPath } from "react-router-dom";

import { HELP_LOCALES, PAGE_TYPES, type Audience, type Heading, type HelpLocale, type HelpPage, type PageType } from "./parse";

export * from "./parse";

const metas = import.meta.glob("./*.md", { query: "?meta", import: "default", eager: true }) as Record<
  string,
  HelpPage | null
>;

const STORE: HelpPage[] = Object.values(metas).filter((page): page is HelpPage => page !== null);

/** Page id → locale → page. */
const BY_ID = new Map<string, Partial<Record<HelpLocale, HelpPage>>>();
for (const page of STORE) {
  BY_ID.set(page.id, { ...BY_ID.get(page.id), [page.locale]: page });
}

/** Anchor → the id of the page that owns it. Anchors are the same in both locales and
 *  unique in the store (`check-docs.py`), so either locale's headings will do; a page's
 *  own id is its anchor too. */
const ANCHORS = new Map<string, string>();
for (const page of STORE) {
  ANCHORS.set(page.id, page.id);
  for (const heading of page.headings) if (heading.anchor) ANCHORS.set(heading.anchor, page.id);
}

/** `de-DE`, `de`, `en`, undefined → a locale the store is written in. */
export function helpLocale(language: string | undefined): HelpLocale {
  const short = (language ?? "en").slice(0, 2);
  return (HELP_LOCALES as readonly string[]).includes(short) ? (short as HelpLocale) : "en";
}

/** The page in this language, else its English source. */
export function getPage(id: string, language?: string): HelpPage | undefined {
  const byLocale = BY_ID.get(id);
  return byLocale?.[helpLocale(language)] ?? byLocale?.en ?? byLocale?.de;
}

/** Every page, one per id, in the reader's language where it exists — by type, then order. */
export function allPages(language?: string): HelpPage[] {
  return [...BY_ID.keys()]
    .map((id) => getPage(id, language)!)
    .sort((a, b) => PAGE_TYPES.indexOf(a.type) - PAGE_TYPES.indexOf(b.type) || a.order - b.order);
}

export function pagesOfType(type: PageType, language?: string): HelpPage[] {
  return allPages(language).filter((page) => page.type === type);
}

/** The id of the page an anchor belongs to. */
export function pageOfAnchor(anchor: string): string | undefined {
  return ANCHORS.get(anchor);
}

export const HELP_ROOT = "/help";

export function helpPath(pageId?: string, anchor?: string): string {
  if (!pageId) return HELP_ROOT;
  return `${HELP_ROOT}/${pageId}${anchor && anchor !== pageId ? `#${anchor}` : ""}`;
}

/** `/help/<page>#anchor` for an anchor anywhere in the store, or `undefined` if no page
 *  has it — a link to it would land nowhere. */
export function anchorPath(anchor: string): string | undefined {
  const pageId = pageOfAnchor(anchor);
  return pageId ? helpPath(pageId, anchor) : undefined;
}

export function startPageId(audience: Audience): string {
  return `start-${audience}`;
}

/** Pages written for a different audience that document one of the same stories —
 *  "the other side of this". Guides and journeys only: a start page has no stories, and
 *  a reference page shares a story with half the store. */
export function relatedPages(page: HelpPage, language?: string): HelpPage[] {
  if (!page.stories.length) return [];
  const mine = new Set(page.audience);
  return allPages(language).filter(
    (other) =>
      other.id !== page.id &&
      (other.type === "guide" || other.type === "journey") &&
      other.audience.some((a) => !mine.has(a)) &&
      other.stories.some((story) => page.stories.includes(story)),
  );
}

/** The screens "help for this page" may answer for: the signed-in part of the site.
 *
 * The handbook is internal (only signed-in accounts read it), and a public page must
 * explain itself — so a public screen never gets a handbook page, even when a page's
 * `route` would match it. `/events/:id` is the case in point: the race committee corrects
 * results there, but it is first the public matchday page every fan reads. */
const INTERNAL_SCREENS = ["/me/*", "/office/*", "/account", "/help/*", "/events/:id/race-control"];

/** The help page that explains the screen at `pathname`, or `undefined`.
 *
 * Only for an internal screen (`INTERNAL_SCREENS`). Matched with react-router's own
 * `matchPath` against each page's `route` — the pattern as written in `App.tsx` — and
 * the most specific match wins: more static segments first, so `/me/club/3` is answered
 * by a page routed `/me/club/:id` before one routed `/me/*`.
 */
export function helpFor(pathname: string, language?: string): HelpPage | undefined {
  if (!INTERNAL_SCREENS.some((path) => matchPath({ path, end: true }, pathname))) return undefined;
  let best: { page: HelpPage; statics: number } | undefined;
  for (const page of allPages(language)) {
    if (!page.route || !matchPath({ path: page.route, end: true }, pathname)) continue;
    const statics = page.route.split("/").filter((s) => s && !s.startsWith(":") && s !== "*").length;
    if (!best || statics > best.statics) best = { page, statics };
  }
  return best?.page;
}

export interface SearchHit {
  page: HelpPage;
  /** Headings whose text matched, with their anchors — to link straight to the section. */
  headings: Heading[];
}

/** Every term must occur in the page's title, headings or tags; case and accents folded.
 *  Searches the reader's language **and** the other one, so a German word finds the
 *  English page (the `tags` carry the German domain word in both locales). */
export function searchPages(query: string, language?: string): SearchHit[] {
  const terms = fold(query).split(/\s+/).filter(Boolean);
  if (!terms.length) return [];
  const hits: SearchHit[] = [];
  for (const page of allPages(language)) {
    const versions = Object.values(BY_ID.get(page.id) ?? {});
    const haystack = versions
      .flatMap((v) => [v.title, ...v.tags, ...v.headings.map((h) => h.text)])
      .map(fold)
      .join("\n");
    if (!terms.every((term) => haystack.includes(term))) continue;
    const headings = page.headings.filter(
      (h) => h.anchor && terms.some((term) => fold(h.text).includes(term)),
    );
    hits.push({ page, headings });
  }
  return hits;
}

function fold(text: string): string {
  return text.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();
}
