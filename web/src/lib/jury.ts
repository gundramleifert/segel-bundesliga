import { JuryState } from "../api/generated/model";
import { useInvalidate } from "../api/useApi";
import type { BadgeTone } from "../components/Blocks";
import { sectionPath } from "./workspace";

/** The tone of a judge's state at an event, on both jury screens (Stories JU-3, JU-4). */
export const JURY_TONE: Record<JuryState, BadgeTone> = {
  [JuryState.invited]: "warning",
  [JuryState.available]: "brand",
  [JuryState.declined]: "muted",
  [JuryState.approved]: "success",
};

/** The order an event's jury is listed in, one group per state (Stories JU-3…JU-5): who
 *  is on it, who can and waits for a decision, who has not answered, who cannot. */
export const JURY_ORDER: readonly JuryState[] = [JuryState.approved, JuryState.available, JuryState.invited, JuryState.declined];

/** Where one event of the jury office is: its row in *Events*, open (#91) — as a club's
 *  team is a row of its *Squads* (`?team=`). */
export const juryEventPath = (eventId: number) => `${sectionPath({ kind: "jury" }, "events")}?event=${eventId}`;

/** The URL key of one event column's filter — `at_<id>`, combined into the list's one
 *  `event=<id>:<state>,…` parameter for the request. */
export const atKey = (eventId: number) => `at_${eventId}`;

/** Refetch everything the jury office shows after a change — the pool, an event's jury,
 *  and the events' staffing. */
export function useJuryRefresh() {
  const invalidate = useInvalidate();
  return () => invalidate("/api/jury");
}
