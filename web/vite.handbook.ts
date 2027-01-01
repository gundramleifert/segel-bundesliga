import { readFileSync } from "node:fs";
import { basename } from "node:path";
import type { Plugin } from "vite";

import { parsePage } from "./src/handbook/parse.ts";

/** `./page.en.md?meta` → the page without its markdown (REVIEW_2027-01 F.6).
 *
 * The handbook store (`src/handbook/index.ts`) is on every page — the user menu's "help for
 * this page", `HelpLink` — but needs only each page's frontmatter and headings; the
 * markdown is loaded with `/help` (`src/handbook/bodies.ts`). Parsed by the same
 * `parse.ts` the browser uses, so the two cannot read a page differently. */
export function handbookMeta(): Plugin {
  return {
    name: "sbl-handbook-meta",
    enforce: "pre",
    load(id) {
      const [file, query] = id.split("?");
      if (query !== "meta" || !file.endsWith(".md")) return null;
      this.addWatchFile(file);
      const page = parsePage(`./${basename(file)}`, readFileSync(file, "utf8"));
      const meta = page ? { ...page, body: undefined } : null;
      return `export default ${JSON.stringify(meta)};`;
    },
  };
}
