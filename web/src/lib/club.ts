import type { MyClub as MyClubOut, MyEvent } from "../api/types";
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

/** A squad the club keeps: a series registration's, or a stand-alone event's — which sits
 *  on the club's first team there (V-1, VA-13). */
export type ClubSquad = { teamId: number; title: string; series: { id: number; name: string } | null; event: MyEvent | null };

/** Story Z-10: *Squads* is the one place for every squad of the club — each series
 *  registration's, and a stand-alone event's, once per event. */
export function clubSquads(entry: MyClubOut): ClubSquad[] {
  const standalone = (entry.events ?? []).filter(
    (event, i, all) => !event.series && all.findIndex((e) => e.squad_team_id === event.squad_team_id) === i,
  );
  return [
    ...(entry.teams ?? []).map((team) => ({ teamId: team.team_id, title: team.series.name, series: team.series, event: null })),
    ...standalone.map((event) => ({ teamId: event.squad_team_id, title: event.title, series: null, event })),
  ];
}
