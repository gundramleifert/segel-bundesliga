/** The finish line as taps: the state of one race's result, and the chip a boat is tapped on.
 *
 * The results tab in `pages/league/act/Results.tsx` (Story WL-2) records a race's result as
 * taps: the state lives in `useFinishOrder` — what a tap means, which position comes next,
 * what is sent — and writes through on every change (`onChange`): it corrects one boat at a
 * time, and a save button was a tap wasted. `FinishChip` is the boat, compact inside a
 * table cell. (The race-control screen on the water, Story WL-3, which shared both, is on
 * ice since 2026-12-01 and removed.)
 */
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { ResultCode, type AdminRace, type BoatOut, type RaceResultsInput, type StandingRow } from "../api/types";
import { boatColor } from "../lib/format";
import {
  type ResultRow,
  canBeTapped,
  duplicatePositions,
  nextFreePosition,
  redressSuggestion,
  resultComplete,
  toResultIn,
} from "../lib/results";

export interface FinishOrder {
  rows: Record<number, ResultRow>;
  /** Tap a boat: the next free finish position, or undo its own. */
  tap: (boatNumber: number) => void;
  setField: (boatNumber: number, patch: Partial<ResultRow>) => void;
  /** Boats whose finish position another boat also claims. Nothing is sent while non-empty. */
  duplicateBoats: Set<number>;
}

interface Options {
  /** Called with the new rows after every change that has no duplicate positions —
   *  the results tab saves from here. */
  onChange?: (body: RaceResultsInput) => void;
}

function initialRows(race: AdminRace, standings: StandingRow[]): Record<number, ResultRow> {
  return Object.fromEntries(
    race.entries.map((entry) => {
      const code = entry.code ?? ResultCode.FINISHED;
      const redress_points = entry.redress_points ?? null;
      // No backend field says whether a stored RDG value was the auto-average or a jury's
      // own figure — guess "auto" when it still matches today's average, "fixed" otherwise.
      let redress_mode: "auto" | "fixed" = "auto";
      if (code === ResultCode.RDG && redress_points != null) {
        const suggestion = redressSuggestion(entry.team.id, race.sequence, standings);
        redress_mode =
          suggestion != null && Math.abs(suggestion - redress_points) < 0.05 ? "auto" : "fixed";
      }
      return [
        entry.boat_number,
        {
          boat_number: entry.boat_number,
          code,
          finish_position: entry.finish_position ?? null,
          redress_points,
          redress_mode,
        },
      ];
    }),
  );
}

export function useFinishOrder(
  race: AdminRace,
  standings: StandingRow[],
  options: Options = {},
): FinishOrder {
  const [rows, setRows] = useState<Record<number, ResultRow>>(() => initialRows(race, standings));
  const byBoat = new Map(race.entries.map((entry) => [entry.boat_number, entry]));

  // In "auto" mode the stored `redress_points` can be stale (the average moves as other
  // races get scored) — resolve it fresh from `standings` when sending.
  function effectiveRedress(row: ResultRow): number | null {
    if (row.code !== ResultCode.RDG) return null;
    if (row.redress_mode === "fixed") return row.redress_points;
    const teamId = byBoat.get(row.boat_number)?.team.id;
    if (teamId == null) return row.redress_points;
    return redressSuggestion(teamId, race.sequence, standings) ?? row.redress_points;
  }

  const bodyFor = (next: Record<number, ResultRow>) => ({
    results: Object.values(next).map((row) => toResultIn(row, effectiveRedress(row))),
  });

  function apply(next: Record<number, ResultRow>) {
    setRows(next);
    if (duplicatePositions(next).size === 0) options.onChange?.(bodyFor(next));
  }

  return {
    rows,
    tap: (boatNumber) => {
      const row = rows[boatNumber];
      if (!row || !canBeTapped(row)) return;
      const next =
        row.finish_position != null
          ? { ...row, finish_position: null }
          : { ...row, finish_position: nextFreePosition(rows) };
      apply({ ...rows, [boatNumber]: next });
    },
    setField: (boatNumber, patch) =>
      apply({ ...rows, [boatNumber]: { ...rows[boatNumber], ...patch } }),
    duplicateBoats: duplicatePositions(rows),
  };
}

/** One boat as a tappable chip: its colour, the team on it, and what it has so far. */
export function FinishChip({
  boat,
  teamName,
  row,
  onTap,
  disabled = false,
  testId,
}: {
  boat: BoatOut;
  teamName: string;
  row: ResultRow;
  onTap: () => void;
  disabled?: boolean;
  testId?: string;
}) {
  const { t } = useTranslation("matchday");
  const color = boatColor(boat.color);
  const complete = resultComplete(row);
  const finished = row.code === ResultCode.FINISHED;
  const tappable = !disabled && canBeTapped(row);
  // What the chip says: a finish position, a code, or nothing yet.
  const mark = finished ? (row.finish_position != null ? String(row.finish_position) : null) : row.code;
  const label = disabled
    ? `${teamName}: ${mark ?? "–"}`
    : !canBeTapped(row)
      ? t("tapLockedLabel", { code: row.code })
      : complete
        ? t("tapUndoLabel", { position: row.finish_position })
        : t("tapInProgressLabel", { boat: color.name });

  return (
    <button
      type="button"
      onClick={() => tappable && onTap()}
      disabled={!tappable}
      aria-pressed={tappable ? complete : undefined}
      aria-label={label}
      data-testid={testId}
      className={`flex size-9 shrink-0 items-center justify-center rounded-md border border-transparent text-base text-white shadow-sm transition ${
        tappable ? "hover:brightness-110" : "cursor-default opacity-90"
      }`}
      style={{ backgroundColor: color.hex }}
    >
      <span aria-hidden className="[text-shadow:0_1px_2px_rgb(0_0_0_/_55%)]">
        {complete ? "🏁" : "⏳"}
      </span>
    </button>
  );
}
