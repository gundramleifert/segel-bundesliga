import { describe, expect, test } from "vitest";

// REVIEW_2027-01 F.17: a bordered card on the internal screens is `components/Panel.tsx`.
// Its class strings written out by hand elsewhere are how the radii and paddings drifted.

const SOURCES = import.meta.glob(["../src/**/*.{ts,tsx}", "!../src/api/generated/**"], {
  query: "?raw",
  import: "default",
  eager: true,
}) as Record<string, string>;

const HAND_BUILT = [
  "rounded-lg border border-separator bg-surface p-4",
  "divide-y divide-separator rounded-lg border border-separator bg-surface px-3 text-sm",
];

/** Building blocks that draw the same card on an element `Panel` is not: a link. */
const ALLOWED = ["../src/components/Panel.tsx", "../src/components/RowLink.tsx"];

describe("Panel", () => {
  test("no card is built by hand outside it", () => {
    const offenders = Object.entries(SOURCES)
      .filter(([path]) => !ALLOWED.includes(path))
      .filter(([, text]) => HAND_BUILT.some((cls) => text.includes(cls)))
      .map(([path]) => path);
    expect(offenders).toEqual([]);
  });
});
