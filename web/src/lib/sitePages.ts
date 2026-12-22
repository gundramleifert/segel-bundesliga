import type { SitePageAdmin, SitePagePicture } from "../api/types";
import type { Photo } from "../content";

// The site's own pages (Story R-4), as the office lists them and the site draws them.

/** Where a change to the site's pages shows: editorial's list, the public pages, and the
 *  site itself — its top row is the published top pages (Story A-16). */
export const SITE_PAGE_PATHS = ["/api/admin/site/pages", "/api/site"];

/** A page with its children under it, as the list draws it. */
export type PageNode = { page: SitePageAdmin; depth: number; siblings: SitePageAdmin[] };

/** The pages as a tree in their order — each child under its parent, at its depth. The
 *  server answers them in their order (position, then title); this only nests them. A page
 *  whose parent is not in the list stands at the top, so nothing is ever hidden. */
export function pageTree(pages: SitePageAdmin[]): PageNode[] {
  const ids = new Set(pages.map((p) => p.id));
  const parentOf = (p: SitePageAdmin) => (p.parent_id != null && ids.has(p.parent_id) ? p.parent_id : null);
  const out: PageNode[] = [];
  const walk = (parent: number | null, depth: number) => {
    const siblings = pages.filter((p) => parentOf(p) === parent);
    for (const page of siblings) {
      out.push({ page, depth, siblings });
      walk(page.id, depth + 1);
    }
  };
  walk(null, 0);
  return out;
}

/** A page's library picture as the site's pictures are drawn (`Photo`); none, nothing. */
export function photoOf(picture: SitePagePicture | null | undefined): Photo | undefined {
  if (!picture) return undefined;
  return { src: picture.url, srcset: picture.srcset, alt: picture.alt, credit: picture.credit ?? "", license: "", page: "" };
}
