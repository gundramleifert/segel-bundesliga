import { describe, expect, test } from "vitest";

import de from "../src/i18n/locales/de/legal.json";
import en from "../src/i18n/locales/en/legal.json";
import type { Feature } from "../src/lib/features";
import { shownSections, type LegalSection } from "../src/lib/legal";

/** Stories S-11, B-26: the privacy policy's and the DPA's paragraphs on access tokens and
 *  the MCP endpoint show only while `mcp` is on — a legal text claims only what the site
 *  does. */
const texts = { en, de } as const;
const all = (on: (f: Feature) => boolean, doc: "privacy" | "dpa", locale: "en" | "de") =>
  JSON.stringify(shownSections(texts[locale][doc].sections as LegalSection[], on));

describe("S-11: the legal texts follow the mcp switch", () => {
  for (const locale of ["en", "de"] as const) {
    for (const doc of ["privacy", "dpa"] as const) {
      test(`${locale} ${doc}: no MCP with the feature off, MCP with it on`, () => {
        expect(all((f) => f !== "mcp", doc, locale)).not.toMatch(/MCP|\/api\/mcp/);
        expect(all(() => true, doc, locale)).toMatch(/MCP/);
      });
    }
  }

  test("everything else stays: only the gated lines go", () => {
    const off = shownSections(en.privacy.sections as LegalSection[], (f) => f !== "mcp");
    const on = shownSections(en.privacy.sections as LegalSection[], () => true);
    expect(on.length - off.length).toBe(1);
    expect(off.every((s) => s.paragraphs.every((p) => typeof p === "string"))).toBe(true);
  });
});
