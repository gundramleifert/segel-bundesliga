import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";

import ts from "typescript";
import { describe, expect, test } from "vitest";

/** Every control a person can press, follow or type into carries a `data-testid`.
 *
 * The e2e specs and the handbook's guides find controls by test id, never by text (CLAUDE.md
 * § Tests): text is translated and reworded, an id stays. So a control without one is a
 * control no spec can reach without a workaround — and the workaround is how a spec starts
 * depending on wording. Checked here on the source, element by element, rather than
 * remembered: buttons, links, form fields and menu items, as written in JSX. A component of
 * our own (`ConfirmButton`, `MoreLink`) is not listed — the element it renders inside is,
 * and it carries the id the component is given.
 *
 * The id must be written on the element itself: a spread (`{...props}`) does not count,
 * since nothing tells whether it carries one. */

const CONTROLS = new Set([
  "a",
  "button",
  "input",
  "select",
  "textarea",
  "Button", // HeroUI
  "Link", // react-router
  "NavLink",
  "Dropdown.Item",
  "Modal.CloseTrigger",
]);

const SRC = fileURLToPath(new URL("../src/", import.meta.url));

function sources(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return name === "generated" ? [] : sources(path);
    return path.endsWith(".tsx") ? [path] : [];
  });
}

/** `file:line <tag>` of every control in `source` without a test id. */
export function missingTestIds(file: string, source: string): string[] {
  const tree = ts.createSourceFile(file, source, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  const out: string[] = [];
  const visit = (node: ts.Node) => {
    if (ts.isJsxOpeningElement(node) || ts.isJsxSelfClosingElement(node)) {
      const tag = node.tagName.getText(tree);
      const named = node.attributes.properties.some(
        (p) => ts.isJsxAttribute(p) && p.name.getText(tree) === "data-testid",
      );
      if (CONTROLS.has(tag) && !named) {
        out.push(`${file}:${tree.getLineAndCharacterOfPosition(node.getStart(tree)).line + 1} <${tag}>`);
      }
    }
    ts.forEachChild(node, visit);
  };
  visit(tree);
  return out;
}

describe("every control carries a data-testid", () => {
  test("in the whole frontend", () => {
    const missing = sources(SRC).flatMap((path) =>
      missingTestIds(relative(SRC, path), readFileSync(path, "utf-8")),
    );
    expect(missing).toEqual([]);
  });

  test("the check sees a button, a link and a field without one, and passes those with one", () => {
    const source = `export const X = () => (
      <div>
        <Button onPress={go}>Go</Button>
        <Link to="/">Home</Link>
        <input value={v} />
        <Button data-testid="ok">Fine</Button>
        <Link {...rest} />
        <ConfirmButton testId="own" />
      </div>
    );`;
    expect(missingTestIds("x.tsx", source)).toEqual([
      "x.tsx:3 <Button>",
      "x.tsx:4 <Link>",
      "x.tsx:5 <input>",
      "x.tsx:7 <Link>",
    ]);
  });
});
