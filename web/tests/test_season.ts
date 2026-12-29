import { describe, expect, test } from "vitest";

import type { LeagueSeason } from "../src/api/types";
import { seasonStarted } from "../src/lib/site";

/** `lib/site.ts::seasonStarted` — before the first race only the season is shown (B-14). */
const season = (...started: boolean[]) =>
  ({ series: started.map((racing_started, id) => ({ id, racing_started })) }) as unknown as Pick<LeagueSeason, "series">;

describe("B-14: before the first race of a season, only the season", () => {
  test("no series has started racing: the season, not a table", () => {
    expect(seasonStarted(season(false))).toBe(false);
    expect(seasonStarted(season(false, false))).toBe(false);
  });

  test("one race in one division starts the season", () => {
    expect(seasonStarted(season(true))).toBe(true);
    expect(seasonStarted(season(false, true))).toBe(true);
  });

  test("a year with no series has not started either", () => {
    expect(seasonStarted(season())).toBe(false);
  });
});
