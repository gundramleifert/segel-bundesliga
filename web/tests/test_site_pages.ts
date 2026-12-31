import { describe, expect, test } from "vitest";

import type { SitePageAdmin } from "../src/api/types";
import { pageTree, photoOf } from "../src/lib/sitePages";

/** Story R-4: the office lists the site's pages as a tree in the server's order. */
const page = (id: number, slug: string, parent_id: number | null = null): SitePageAdmin => ({
  id,
  slug,
  title: slug,
  parent_id,
  position: id,
  body: "",
  published: true,
  updated_at: "2026-12-13T00:00:00Z",
});

describe("pageTree", () => {
  test("each child under its parent, in the order the server answered", () => {
    const tree = pageTree([page(1, "about-us"), page(2, "youth"), page(3, "statutes", 1), page(4, "board", 1)]);
    expect(tree.map((n) => [n.page.slug, n.depth])).toEqual([
      ["about-us", 0],
      ["statutes", 1],
      ["board", 1],
      ["youth", 0],
    ]);
    // A page's siblings are the pages under the same parent — what ↑ and ↓ move among.
    expect(tree[1].siblings.map((p) => p.slug)).toEqual(["statutes", "board"]);
  });

  test("a page whose parent is not in the list stands at the top — nothing is hidden", () => {
    expect(pageTree([page(5, "orphan", 99)]).map((n) => n.depth)).toEqual([0]);
  });
});

test("a page without a picture borrows none", () => {
  expect(photoOf(null)).toBeUndefined();
  expect(photoOf({ url: "/api/media/a.webp", srcset: "", alt: "Harbour", width: 10, height: 10 })?.src).toBe("/api/media/a.webp");
});
