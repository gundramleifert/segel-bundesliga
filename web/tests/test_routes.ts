import { describe, expect, test } from "vitest";

import { wholeNumber, yearOf, yearTarget } from "../src/lib/routes";

/** Story B-27, REVIEW_2027-01 F.10: an address the site does not know says so. */
describe("path segments", () => {
  test("an id is digits only — `/events/abc` is not asked for", () => {
    expect(wholeNumber("42")).toBe(42);
    expect(wholeNumber("abc")).toBeNull();
    expect(wholeNumber("4e2")).toBeNull();
    expect(wholeNumber("-1")).toBeNull();
    expect(wholeNumber("")).toBeNull();
    expect(wholeNumber(undefined)).toBeNull();
    expect(wholeNumber("99999999999999999999")).toBeNull();
  });

  test("a year is four digits — `/1-liga/standings/2026` names none", () => {
    expect(yearOf("2026")).toBe(2026);
    expect(yearOf("standings")).toBeNull();
    expect(yearOf("26")).toBeNull();
  });
});

describe("/:league/:year", () => {
  test("a year the league has goes to its season", () => {
    expect(yearTarget("1-liga", "2026", [2025, 2026])).toBe("/1-liga/2026/season");
  });

  test("a year it does not have, or no year, is not found", () => {
    expect(yearTarget("1-liga", "2027", [2025, 2026])).toBeNull();
    expect(yearTarget("1-liga", "clubs", [2025, 2026])).toBeNull();
  });
});
