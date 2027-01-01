// What a guest's first page load downloads, and a budget for it (REVIEW_2027-01 F.5).
//
// Run after `pnpm build`. The entry is the script `dist/index.html` loads; with code
// splitting its static imports are chunks of their own, fetched before the page can run —
// so the number that matters is the entry *and* every chunk it imports statically
// (`import … from "./x.js"`), not the entry alone. Chunks reached only through
// `import("./x.js")` are the lazy routes and the language files; they are left out.
//
// Fails when that first load grows past BUDGET_GZIP_KB — a page that imports an office
// module into a public one, or an eager glob over the handbook, shows up here first.
// `--list` prints the chunks of the first load, largest first.
import { readFileSync } from "node:fs";
import { gzipSync } from "node:zlib";
import { join } from "node:path";

// 269 kB on 2027-01-01, after F.5–F.7 (577 kB before): react-dom, react-aria, the router,
// react-query, i18next and the generated API client are most of it. Lower it when it drops.
const BUDGET_GZIP_KB = 280;

const dist = new URL("../dist/", import.meta.url).pathname;
const html = readFileSync(join(dist, "index.html"), "utf8");
const entry = /<script[^>]+type="module"[^>]+src="\/([^"]+\.js)"/.exec(html)?.[1];
if (!entry) {
  console.error("check-bundle: no module script in dist/index.html — run `pnpm build` first");
  process.exit(1);
}

const STATIC_IMPORT = /(?:^|[;}\s])(?:import|export)\s*(?:[\w$*{}\s,]+from\s*)?["'](\.\/[^"']+\.js)["']/g;
const seen = new Map();
function visit(file) {
  if (seen.has(file)) return;
  const code = readFileSync(join(dist, file));
  seen.set(file, { raw: code.length, gzip: gzipSync(code).length });
  for (const match of code.toString("utf8").matchAll(STATIC_IMPORT)) {
    visit(join(file, "..", match[1]));
  }
}
visit(entry);

const kb = (bytes) => (bytes / 1000).toFixed(1);
const raw = [...seen.values()].reduce((sum, c) => sum + c.raw, 0);
const gzip = [...seen.values()].reduce((sum, c) => sum + c.gzip, 0);
if (process.argv.includes("--list")) {
  for (const [file, c] of [...seen].sort((a, b) => b[1].gzip - a[1].gzip)) {
    console.log(`${kb(c.raw).padStart(8)} kB  ${kb(c.gzip).padStart(7)} kB gzip  ${file}`);
  }
}
console.log(`first load: ${seen.size} chunks, ${kb(raw)} kB, ${kb(gzip)} kB gzip (budget ${BUDGET_GZIP_KB} kB gzip)`);
if (gzip / 1000 > BUDGET_GZIP_KB) {
  console.error(`check-bundle: the first load is ${kb(gzip)} kB gzip, over the budget of ${BUDGET_GZIP_KB} kB`);
  process.exit(1);
}
