import type { MyEvent } from "../api/types";
import { sectionPath } from "./workspace";

/** A club's squads and event entries as pages of their own inside its sections (Stories
 *  V-1, V-2, Z-10; decided 2026-12-23 — rows opening in place put a card inside a card). */

/** Where one event entry of the club is: its page inside *Events & crews*. */
export const clubEventPath = (clubId: number, row: string) => `${sectionPath({ kind: "club", id: clubId }, "crews")}/${row}`;
/** Where one squad of the club is: its page inside *Squads*. */
export const clubTeamPath = (clubId: number, teamId: number) => `${sectionPath({ kind: "club", id: clubId }, "squads")}/${teamId}`;

/** One row per team: a club with a second team in an event (Story VA-13) lines each up
 *  on its own, so the row is the event and, from the second team on, its number. */
export const eventRowOf = (event: MyEvent) =>
  (event.number ?? 1) > 1 ? `${event.event_id}-${event.number}` : String(event.event_id);
