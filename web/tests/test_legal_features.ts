import { describe, expect, test } from "vitest";

import de from "../src/i18n/locales/de/legal.json";
import en from "../src/i18n/locales/en/legal.json";
import type { Feature } from "../src/lib/features";
import { shownSections, type LegalSection } from "../src/lib/legal";

/** Stories S-11, B-26: the DPA's paragraphs on access tokens and the MCP endpoint show only
 *  while `mcp` is on — a legal text claims only what the site does. The privacy policy is a
 *  page of the site's (Story A-16): its text is data, written as production shows it. */
const texts = { en, de } as const;
const all = (on: (f: Feature) => boolean, doc: "dpa", locale: "en" | "de") =>
  JSON.stringify(shownSections(texts[locale][doc].sections as LegalSection[], on));

describe("S-11: the legal texts follow the mcp switch", () => {
  for (const locale of ["en", "de"] as const) {
    for (const doc of ["dpa"] as const) {
      test(`${locale} ${doc}: no MCP with the feature off, MCP with it on`, () => {
        expect(all((f) => f !== "mcp", doc, locale)).not.toMatch(/MCP|\/api\/mcp/);
        expect(all(() => true, doc, locale)).toMatch(/MCP/);
      });
    }
  }
});
