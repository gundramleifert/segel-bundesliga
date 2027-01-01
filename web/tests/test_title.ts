import { describe, expect, test } from "vitest";

import { documentTitle } from "../src/lib/title";

/** Story B-13, REVIEW_2027-01 L.2: each page names itself in the browser's tab. */
describe("documentTitle", () => {
  test("a page's name, then the site's", () => {
    expect(documentTitle("Standings", "Deutsche Segel-Liga")).toBe("Standings – Deutsche Segel-Liga");
  });

  test("no name, the site's alone", () => {
    expect(documentTitle(null, "Deutsche Segel-Liga")).toBe("Deutsche Segel-Liga");
    expect(documentTitle("  ", "Deutsche Segel-Liga")).toBe("Deutsche Segel-Liga");
  });

  test("the site's name is not said twice", () => {
    expect(documentTitle("Deutsche Segel-Liga", "Deutsche Segel-Liga")).toBe("Deutsche Segel-Liga");
  });
});
