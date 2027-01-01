import { describe, expect, test } from "vitest";

import { leagueAbout } from "../src/content";

/** REVIEW_2027-01 F.14: the Junioren-Liga's text names the season's year and the birth
 *  year it admits (AK23) — computed, never a fixed year that is wrong the next season. */
describe("the Junioren-Liga's about text", () => {
  test("is filled for the season it is shown for", () => {
    expect(leagueAbout("junioren-liga", 2028)?.intro.en).toContain("in 2028, everyone born in 2005 or later");
    expect(leagueAbout("junioren-liga", 2028)?.intro.de).toContain("2028 alle Jahrgänge 2005 und jünger");
  });

  test("leaves no placeholder in any league's text", () => {
    for (const league of ["1-liga", "2-liga", "junioren-liga", "dsl-pokal"]) {
      const intro = leagueAbout(league)?.intro;
      expect(`${intro?.en} ${intro?.de}`).not.toMatch(/[{}]/);
    }
  });
});
