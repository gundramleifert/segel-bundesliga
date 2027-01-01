import { href } from "./site";

/** What a path segment has to be before it is asked for — REVIEW_2027-01 F.10, Story
 *  B-27. A segment that is not one is *not found* at once, never sent to the API as `NaN`. */

/** An id: digits only, a safe integer. */
export function wholeNumber(segment: string | undefined): number | null {
  if (!segment || !/^\d{1,15}$/.test(segment)) return null;
  const n = Number(segment);
  return Number.isSafeInteger(n) ? n : null;
}

/** A year: four digits. */
export function yearOf(segment: string | undefined): number | null {
  return segment && /^\d{4}$/.test(segment) ? Number(segment) : null;
}

/** `/:league/:year` → that year's season, when the league has the year; `null`: not found. */
export function yearTarget(league: string, segment: string | undefined, years: readonly number[]): string | null {
  const year = yearOf(segment);
  return year !== null && years.includes(year) ? href.season(league, year) : null;
}
