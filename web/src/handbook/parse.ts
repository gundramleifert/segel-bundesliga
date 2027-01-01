/** Reading a handbook file (Story B-18): its name, its frontmatter, its headings.
 *
 * Pure, without Vite or the DOM, because it runs twice: in the browser for the help's
 * markdown (`bodies.ts`), and at build time in `vite.handbook.ts`, which hands the store
 * (`index.ts`) every page without its markdown. Frontmatter is parsed by hand: it is
 * deliberately restricted (flat `key: value`, `[a, b]` lists, `true`/`false`, `null`, a
 * quoted title), which is the same subset `check-docs.py` reads, so a page one cannot read
 * the other cannot either. No YAML dependency for six kinds of line.
 */
/** Who the help is for. Not the public: the handbook is for **signed-in** accounts only —
 *  the public site must explain itself, so there is no `visitor` audience. */
export const AUDIENCES = [
  "sailor",
  "club",
  "event-organizer",
  "race-committee",
  "treasurer",
  "administration",
] as const;
export type Audience = (typeof AUDIENCES)[number];

export const PAGE_TYPES = ["start", "guide", "journey", "doc", "faq"] as const;
export type PageType = (typeof PAGE_TYPES)[number];

export const HELP_LOCALES = ["en", "de"] as const;
export type HelpLocale = (typeof HELP_LOCALES)[number];

export interface Heading {
  level: 2 | 3 | 4;
  /** The heading as written, without its `{#anchor}`. */
  text: string;
  /** The explicit anchor, or `null` (the first `##` is the page title and has none). */
  anchor: string | null;
}

/** A page as its file parses: the store's entry and its markdown. */
export interface ParsedPage {
  id: string;
  locale: HelpLocale;
  type: PageType;
  order: number;
  audience: Audience[];
  stories: string[];
  journey: string | null;
  route: string | null;
  tags: string[];
  title: string;
  /** The markdown below the frontmatter. */
  body: string;
  headings: Heading[];
}

/** A page as the store keeps it: everything but its markdown, which only the help's own
 *  chunk loads (`bodies.ts`). */
export type HelpPage = Omit<ParsedPage, "body">;

type MetaValue = string | number | boolean | null | string[];

const FRONTMATTER = /^---\r?\n([\s\S]*?)\r?\n---\r?\n?([\s\S]*)$/;
const META_LINE = /^([a-z_]+):\s*(.*)$/;
const FILE_NAME = /^\.\/([a-z0-9-]+)\.([a-z]{2})\.md$/;
const HEADING = /^(#{2,4})\s+(.*?)\s*$/;
const ANCHOR = /\s*\{#([a-z0-9-]+)\}\s*$/;
const FENCE = /^\s*(```|~~~)/;

function unquote(raw: string): string {
  return raw.length >= 2 && raw[0] === raw[raw.length - 1] && (raw[0] === '"' || raw[0] === "'")
    ? raw.slice(1, -1)
    : raw;
}

/** One frontmatter value: `[a, b]`, `null`, `true`/`false`, a number, or a (quoted) string. */
export function parseMetaValue(text: string): MetaValue {
  const raw = text.trim();
  if (raw.startsWith("[") && raw.endsWith("]")) {
    return raw
      .slice(1, -1)
      .split(",")
      .map((part) => unquote(part.trim()))
      .filter(Boolean);
  }
  if (raw === "" || raw === "null" || raw === "~") return null;
  if (raw === "true" || raw === "false") return raw === "true";
  if (/^-?\d+$/.test(raw)) return Number(raw);
  return unquote(raw);
}

/** `## Text {#anchor}` → its text and anchor; headings inside code fences are not headings. */
export function parseHeadings(body: string): Heading[] {
  const out: Heading[] = [];
  let fenced = false;
  for (const line of body.split(/\r?\n/)) {
    if (FENCE.test(line)) {
      fenced = !fenced;
      continue;
    }
    if (fenced) continue;
    const match = HEADING.exec(line);
    if (!match) continue;
    const anchor = ANCHOR.exec(match[2]);
    out.push({
      level: match[1].length as Heading["level"],
      text: match[2].replace(ANCHOR, ""),
      anchor: anchor ? anchor[1] : null,
    });
  }
  return out;
}

const asList = (value: MetaValue | undefined): string[] =>
  Array.isArray(value) ? value : typeof value === "string" ? [value] : [];
const asText = (value: MetaValue | undefined): string | null =>
  value === null || value === undefined || typeof value === "boolean" ? null : String(value);

/** One store file → a page, or `null` when it is not one (a bad name, no frontmatter, an
 *  unknown type). A broken page is left out rather than breaking `/help` — the checks in
 *  `check-docs.py` are where it is reported. */
export function parsePage(path: string, source: string): ParsedPage | null {
  const name = FILE_NAME.exec(path);
  const parts = FRONTMATTER.exec(source);
  if (!name || !parts) return null;
  const locale = name[2] as HelpLocale;
  if (!HELP_LOCALES.includes(locale)) return null;

  const meta: Record<string, MetaValue> = {};
  for (const line of parts[1].split(/\r?\n/)) {
    const field = META_LINE.exec(line.trim());
    if (field) meta[field[1]] = parseMetaValue(field[2]);
  }
  const type = asText(meta.type) as PageType | null;
  if (!type || !PAGE_TYPES.includes(type)) return null;

  const body = parts[2];
  return {
    id: name[1],
    locale,
    type,
    order: typeof meta.order === "number" ? meta.order : 0,
    audience: asList(meta.audience).filter((a): a is Audience => (AUDIENCES as readonly string[]).includes(a)),
    stories: asList(meta.stories),
    journey: asText(meta.journey),
    route: asText(meta.route),
    tags: asList(meta.tags),
    title: asText(meta.title) ?? name[1],
    body,
    headings: parseHeadings(body),
  };
}
