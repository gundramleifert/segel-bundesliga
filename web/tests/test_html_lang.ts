import { afterAll, describe, expect, test, vi } from "vitest";

/** Story B-20, REVIEW_2027-01 L.5: the page says which language it is in. */
describe("<html lang>", () => {
  const doc = { documentElement: { lang: "" }, title: "" };
  vi.stubGlobal("document", doc);
  afterAll(() => vi.unstubAllGlobals());

  test("is the interface's language from the first render, and follows a switch", async () => {
    const { default: i18n, i18nReady } = await import("../src/i18n");
    await i18nReady; // as `main.tsx` does before the first render
    expect(doc.documentElement.lang).toBe(i18n.resolvedLanguage);
    await i18n.changeLanguage("de");
    expect(doc.documentElement.lang).toBe("de");
    await i18n.changeLanguage("en");
    expect(doc.documentElement.lang).toBe("en");
  });
});
