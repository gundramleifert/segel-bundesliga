import { describe, expect, test } from "vitest";

import { CORE } from "../src/i18n";

/** REVIEW_2027-01 F.7: only `CORE` is loaded before the first render; every other
 * namespace arrives with the first `useTranslation` that names it. `i18n.t("ns:key")`
 * outside a component asks no hook — in shared code (`lib/`, `api/`, `components/`), which
 * may run on any page, it would show the key. Inside `pages/` it runs only on the pages
 * whose own `useTranslation` loaded the namespace. */
const SHARED = import.meta.glob(["../src/**/*.{ts,tsx}", "!../src/pages/**", "!../src/api/generated/**"], {
  query: "?raw",
  import: "default",
  eager: true,
}) as Record<string, string>;

describe("i18n namespaces", () => {
  test("shared code reaches only CORE namespaces with i18n.t", () => {
    const offenders = Object.entries(SHARED).flatMap(([file, source]) =>
      [...source.matchAll(/i18n\.t\(\s*["`]([a-z]+):/g)]
        .filter((match) => !(CORE as readonly string[]).includes(match[1]))
        .map((match) => `${file}: ${match[1]}`),
    );
    expect(Object.keys(SHARED).length).toBeGreaterThan(50);
    expect(offenders).toEqual([]);
  });
});
