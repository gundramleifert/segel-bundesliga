/** The handbook's markdown (Story B-18, REVIEW_2027-01 F.6) — imported only by the help's
 * page (`pages/Help.tsx`), so it travels in that lazy chunk and never with the site. The
 * store's pages (`index.ts`) carry everything else. */
import { parsePage, type HelpPage } from "./parse";

const files = import.meta.glob("./*.md", { query: "?raw", import: "default", eager: true }) as Record<
  string,
  string
>;

const BODIES = new Map<string, string>();
for (const [path, source] of Object.entries(files)) {
  const page = parsePage(path, source);
  if (page) BODIES.set(`${page.id}.${page.locale}`, page.body);
}

/** The markdown below a page's frontmatter. */
export function pageBody(page: HelpPage): string {
  return BODIES.get(`${page.id}.${page.locale}`) ?? "";
}
