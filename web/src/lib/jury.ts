import { JuryState, type JuryEventOut } from "../api/generated/model";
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

/** Where one event of the jury office is: a page of its own inside *Events* (#91,
 *  decided 2026-12-23 — no longer a row opening in place, card in card). */
export const juryEventPath = (eventId: number) => `${sectionPath({ kind: "jury" }, "events")}/${eventId}`;

/** The URL key of one event column's filter — `at_<id>`, combined into the list's one
 *  `event=<id>:<state>,…` parameter for the request. */
export const atKey = (eventId: number) => `at_${eventId}`;

/** Refetch everything the jury office shows after a change — the pool, an event's jury,
 *  and the events' staffing. */
export function useJuryRefresh() {
  const invalidate = useInvalidate();
  return () => invalidate("/api/jury");
}

/** An event's staffing, every state counted — zero where nobody is in it (#91). */
export const staffingOf = (e: JuryEventOut) => ({ invited: 0, available: 0, declined: 0, approved: 0, ...e.staffing });
