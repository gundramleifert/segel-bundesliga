// Parses every locale message as ICU MessageFormat, the way `i18next-icu` does at runtime.
// A message that fails to parse is otherwise rendered raw — braces and all — with no error,
// and a left-over i18next `{{name}}` is such a message. Also checks that every language has
// the source's keys and the same placeholders, so a translation cannot drop a `{count}`.
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";
import IntlMessageFormat from "intl-messageformat";

// Element types of the ICU AST (`@formatjs/icu-messageformat-parser`'s TYPE enum, which
// intl-messageformat does not re-export).
const ARGUMENT = new Set([1, 2, 3, 4]); // argument, number, date, time
const BRANCHING = new Set([5, 6]); // select, plural

const root = new URL("../src/i18n/locales/", import.meta.url).pathname;
const source = "en";
// Hidden entries are not languages — a tool may leave a dot-folder here (.claude/).
const languages = readdirSync(root).filter((name) => !name.startsWith("."));
const errors = [];

function flatten(obj, prefix = "", out = new Map()) {
  for (const [key, value] of Object.entries(obj)) {
    const path = prefix ? `${prefix}.${key}` : key;
    if (typeof value === "string") out.set(path, value);
    else flatten(value, path, out);
  }
  return out;
}

function placeholders(elements, out = new Set()) {
  for (const el of elements) {
    if (ARGUMENT.has(el.type) || BRANCHING.has(el.type)) out.add(el.value);
    if (BRANCHING.has(el.type)) {
      for (const option of Object.values(el.options)) placeholders(option.value, out);
    }
  }
  return out;
}

const messages = {};
for (const lang of languages) {
  messages[lang] = new Map();
  for (const file of readdirSync(join(root, lang))) {
    const ns = file.replace(/\.json$/, "");
    const flat = flatten(JSON.parse(readFileSync(join(root, lang, file), "utf8")));
    for (const [key, text] of flat) {
      const id = `${ns}:${key}`;
      try {
        const ast = new IntlMessageFormat(text, lang, undefined, { ignoreTag: true }).getAst();
        messages[lang].set(id, placeholders(ast));
      } catch (err) {
        errors.push(`${lang} ${id}: ${err.message} in ${JSON.stringify(text)}`);
      }
    }
  }
}

const sorted = (set) => [...set].sort().join(", ");
for (const lang of languages.filter((l) => l !== source)) {
  for (const [id, vars] of messages[source]) {
    const theirs = messages[lang].get(id);
    if (!theirs) errors.push(`${lang} ${id}: missing (present in ${source})`);
    else if (sorted(vars) !== sorted(theirs))
      errors.push(`${lang} ${id}: placeholders {${sorted(theirs)}} differ from ${source}'s {${sorted(vars)}}`);
  }
  for (const id of messages[lang].keys())
    if (!messages[source].has(id)) errors.push(`${lang} ${id}: not in ${source}`);
}

// Every literal key the source asks for exists in English. A missing key renders as the raw
// key (`signIn.firstNameLabel`) with no error. Each `t("…")` call is read against the nearest
// `const { t } = useTranslation("ns")` above it in its file (aliases such as `t: tc` too);
// an explicit `ns:key` or `{ ns: "…" }` names its own namespace; comments are skipped. Only literal keys are checked.
const src = new URL("../src/", import.meta.url).pathname;
const english = messages[source];
const prefixes = new Set();
for (const id of english.keys()) {
  const parts = id.split(".");
  for (let i = 1; i < parts.length; i++) prefixes.add(parts.slice(0, i).join("."));
}
function* sources(dir) {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) {
      if (name !== "generated" && !name.startsWith(".")) yield* sources(path);
    } else if (/\.tsx?$/.test(name)) yield path;
  }
}
const binding = /const \{([^}]*)\} = useTranslation\(\s*(?:"([a-z]+)")?/g;
for (const file of sources(src)) {
  const text = readFileSync(file, "utf8");
  const bindings = []; // [offset, name, ns]
  for (const m of text.matchAll(binding)) {
    for (const part of m[1].split(",")) {
      const [key, alias] = part.split(":").map((x) => x.trim());
      if (key === "t") bindings.push([m.index, alias || "t", m[2] || "common"]);
    }
  }
  for (const name of new Set(bindings.map((b) => b[1]))) {
    const call = new RegExp(`(?<![\\w.])${name}\\(\\s*"([^"]+)"(?:\\s*,\\s*\\{[^}]*?\\bns:\\s*"([a-z]+)")?`, "g");
    for (const m of text.matchAll(call)) {
      const line = text.slice(text.lastIndexOf("\n", m.index) + 1, m.index).trim();
      if (line.startsWith("*") || line.startsWith("//")) continue; // a comment
      const before = bindings.filter((b) => b[1] === name && b[0] < m.index).at(-1);
      if (!before) continue;
      const id = m[1].includes(":") ? m[1] : `${m[2] || before[2]}:${m[1]}`;
      if (!english.has(id) && !prefixes.has(id))
        errors.push(`${file.slice(src.length)}: t("${m[1]}") — ${id} is not in ${source}`);
    }
  }
}

if (errors.length) {
  console.error(errors.join("\n"));
  process.exit(1);
}
const total = Object.values(messages).reduce((n, m) => n + m.size, 0);
console.log(`${total} messages in ${languages.length} languages parse as ICU`);
