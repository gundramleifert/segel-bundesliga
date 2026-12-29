import { QueryClient } from "@tanstack/react-query";
import { describe, expect, test } from "vitest";

import {
  getGetEventQueryKey,
  getGetLeagueSeasonQueryKey,
  getListLeaguesQueryKey,
  getGetSeriesTableQueryKey,
} from "../src/api/generated/sbl";
import type { EventSummary, League } from "../src/api/types";
import { invalidateTargets } from "../src/api/useApi";
import { eventLiveTargets } from "../src/lib/site";

// Issue #100: a live change of one event made every open act page refetch every league —
// the navigation's four current years and the act's own — so a matchday's results stalled
// the API. A change refetches the event and the one league year it sits in, nothing else.

const league = { id: 1, slug: "1-liga" } as League;
const event = { id: 12, series: { id: 3, year: 2026, league_id: 1 } } as EventSummary;

/** Every query an act page and its frame hold, with data, then the targets applied. */
function invalidatedBy(targets: ReturnType<typeof eventLiveTargets>): string[] {
  const client = new QueryClient();
  const keys: (readonly unknown[])[] = [
    getGetEventQueryKey(12),
    getGetEventQueryKey(1),
    ["/api/events/12/pairing"],
    ["/api/events/120/pairing"],
    getListLeaguesQueryKey(),
    // The act page's year, and the navigation's current years of every league (acts.ts).
    getGetLeagueSeasonQueryKey("1-liga", { year: 2026 }),
    getGetLeagueSeasonQueryKey("1-liga", { year: 2025 }),
    getGetLeagueSeasonQueryKey("1-liga"),
    getGetLeagueSeasonQueryKey("1-liga-junior"),
    getGetLeagueSeasonQueryKey("2-liga"),
    getGetLeagueSeasonQueryKey("2-liga", { year: 2026 }),
    getGetSeriesTableQueryKey(3),
  ];
  for (const key of keys) client.setQueryData(key, {});
  invalidateTargets(client, targets);
  return client
    .getQueryCache()
    .getAll()
    .filter((q) => q.state.isInvalidated)
    .map((q) => JSON.stringify(q.queryKey))
    .sort();
}

describe("B-5: a live change refetches only its own event and league year (#100)", () => {
  test("an act in a league: the event, its pages, and that league's year", () => {
    expect(invalidatedBy(eventLiveTargets(event, league))).toEqual(
      [
        getGetEventQueryKey(12),
        ["/api/events/12/pairing"],
        getGetLeagueSeasonQueryKey("1-liga", { year: 2026 }),
      ]
        .map((k) => JSON.stringify(k))
        .sort(),
    );
  });

  test("an event in no league refetches no league at all", () => {
    const standalone = { id: 12, series: null } as EventSummary;
    expect(invalidatedBy(eventLiveTargets(standalone, null))).toEqual(
      [getGetEventQueryKey(12), ["/api/events/12/pairing"]].map((k) => JSON.stringify(k)).sort(),
    );
  });

  test("no caller names a bare league prefix", () => {
    // A grep as a check: the bug was a string target covering every league.
    const sources = import.meta.glob<string>(["../src/**/*.{ts,tsx}", "!../src/api/generated/**"], {
      query: "?raw",
      import: "default",
      eager: true,
    });
    expect(Object.keys(sources).length).toBeGreaterThan(50);
    const offenders = Object.entries(sources)
      .filter(([, text]) => /["'`]\/api\/leagues\/?["'`]/.test(text))
      .map(([path]) => path);
    expect(offenders).toEqual([]);
  });
});
