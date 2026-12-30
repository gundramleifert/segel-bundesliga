// A list is narrowed, sorted and paged by the server, never in the browser (CLAUDE.md,
// decided 2026-12-23, docs/decisions.md § Lists). A screen that asks for "the whole list"
// — `WHOLE_LIST`, or any `limit` above a page — and then filters, sorts or picks from it
// stops silently at the hundredth row: the office's club list, the account form's
// pickers and the picture library's regatta select all did (#90).
//
// This refuses both outside the lists bounded by their own subject, each named below with
// why. The list is a ratchet like the backend's (`api/tests/architecture/test_rules.py`):
// a new use fails — page it, or search it on the server (`SearchSelect`, `Pager`,
// `useListParams`) — and a listed one that is gone fails too, so the list only shrinks.
//
//     node scripts/check-lists.mjs [src-dir]
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";

const web = new URL("../", import.meta.url).pathname;
const src = process.argv[2] ?? join(web, "src");

/** The rows of a page — `api/useApi.ts::PAGE_SIZE`, the backend's `DEFAULT_LIMIT`. */
const PAGE_SIZE = 25;

/** Files that may still ask for the whole list, and why. */
const BOUNDED = {
  "pages/office/jury/EventJury.tsx": "the judges asked for one event — bounded by the event",
  "pages/office/jury/JuryOffice.tsx":
    "every event not over, with its staffing, for the jury office's to-dos — known (PR #95): needs a server-side 'needs attention' filter",
};

function* files(dir) {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) {
      if (name !== "generated" && name !== "node_modules") yield* files(path);
    } else if (/\.tsx?$/.test(name)) yield path;
  }
}

const found = new Map();
for (const path of files(src)) {
  const name = relative(src, path);
  if (name === "api/useApi.ts") continue; // where the constant is declared
  readFileSync(path, "utf8")
    .split("\n")
    .forEach((line, index) => {
      const big = /\blimit:\s*(\d+)/.exec(line);
      if (/\bWHOLE_LIST\b/.test(line) && !/^\s*import\b/.test(line)) {
        found.set(name, [...(found.get(name) ?? []), `${index + 1}: WHOLE_LIST`]);
      } else if (big && Number(big[1]) > PAGE_SIZE) {
        found.set(name, [...(found.get(name) ?? []), `${index + 1}: limit ${big[1]}`]);
      }
    });
}

const problems = [];
for (const [name, lines] of found) {
  if (!(name in BOUNDED)) {
    problems.push(`${name}: asks for the whole list (${lines.join(", ")}) — page it or search on the server`);
  }
}
for (const name of Object.keys(BOUNDED)) {
  if (!found.has(name)) problems.push(`${name}: no longer asks for the whole list — delete it from BOUNDED`);
}

if (problems.length) {
  console.error("A list is narrowed on the server, never in the browser:\n  " + problems.join("\n  "));
  process.exit(1);
}
console.log(`lists: every list is the server's (${Object.keys(BOUNDED).length} bounded by their subject)`);
