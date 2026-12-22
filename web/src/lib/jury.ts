import { JuryState } from "../api/generated/model";
import { useInvalidate } from "../api/useApi";
import type { BadgeTone } from "../components/Blocks";

/** The tone of a judge's state at an event, on both jury screens (Stories JU-3, JU-4). */
export const JURY_TONE: Record<JuryState, BadgeTone> = {
  [JuryState.invited]: "warning",
  [JuryState.available]: "brand",
  [JuryState.declined]: "muted",
  [JuryState.approved]: "success",
};

/** The URL key of one event column's filter — `at_<id>`, combined into the list's one
 *  `event=<id>:<state>,…` parameter for the request. */
export const atKey = (eventId: number) => `at_${eventId}`;

/** Refetch everything the jury office shows after a change — the pool, and the events'
 *  staffing on the overview. */
export function useJuryRefresh() {
  const invalidate = useInvalidate();
  return () => invalidate("/api/jury");
}
