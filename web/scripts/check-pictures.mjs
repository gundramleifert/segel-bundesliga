// Every picture the site ships is WebP (Story B-23): a PNG screenshot of the handbook was
// 300 KB where its WebP is a fraction of it, and a JPEG portrait is a third larger than
// the same WebP. This refuses a PNG, JPEG or GIF anywhere under public/ or src/ — except
// the icons a browser asks for by format — and any picture over the budget.
import { readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";

const web = new URL("../", import.meta.url).pathname;
const ROOTS = ["public", "src"];

/** Asked for by name and format, by the browser or the phone's home screen. */
const BROWSER_ICONS = {
  "public/favicon.ico": "the browser's tab icon",
  "public/icon-192.png": "the tab icon at 192 px, `<link rel=icon type=image/png>`",
  "public/apple-touch-icon.png": "an iPhone's home screen, which reads PNG only",
};

const STORED_FORMATS = /\.(png|jpe?g|gif|bmp|tiff?)$/i;
/** A full-page handbook screenshot is the largest picture the site ships. */
const BUDGET_BYTES = 250 * 1024;

function* files(dir) {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) {
      if (name !== "node_modules") yield* files(path);
    } else yield path;
  }
}

const problems = [];
for (const root of ROOTS) {
  for (const path of files(join(web, root))) {
    const name = relative(web, path);
    if (name in BROWSER_ICONS) continue;
    if (STORED_FORMATS.test(name)) problems.push(`${name}: not WebP`);
    else if (/\.(webp|avif)$/i.test(name) && statSync(path).size > BUDGET_BYTES) {
      problems.push(`${name}: ${Math.round(statSync(path).size / 1024)} KB, over ${BUDGET_BYTES / 1024} KB`);
    }
  }
}

if (problems.length) {
  console.error(`${problems.length} picture(s) the site should not ship (Story B-23, convert to WebP):`);
  for (const line of problems) console.error(`  ${line}`);
  process.exit(1);
}
console.log("pictures: every one WebP and within budget");
