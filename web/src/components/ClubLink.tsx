import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { teamLabel } from "../lib/format";
import { href } from "../lib/site";
import { Tip } from "./Tip";

/** A club's name where it is shown to read, opening the club's page — "everywhere you see
 *  'ASVW' or another club, it should be a link" (the league office, 2026-12-22).
 *
 *      <ClubLink club={team.club} team={team} testId={`…-club-link-${team.id}`} />
 *
 *  Shows the abbreviation (or `teamLabel(team)` given a team, "ASVW 2") unless children
 *  say otherwise; the full name is the tooltip. Never inside a button, a select or another
 *  link — a link in a link is invalid HTML; there the name stays plain text. */
export function ClubLink({
  club,
  team,
  children,
  testId,
  className = "font-medium text-foreground underline-offset-2 hover:underline",
  tip,
}: {
  club: { id: number; name: string; short_name: string };
  /** Shown as `teamLabel(team)` — the abbreviation plus the team's number. */
  team?: { number?: number };
  children?: ReactNode;
  testId?: string;
  className?: string;
  /** The tooltip; the club's full name by default, `null` for none (when the full name
   *  is already the text). */
  tip?: ReactNode;
}) {
  const label = children ?? (team ? teamLabel({ ...team, club }) : club.short_name);
  return (
    <Tip text={tip === undefined ? club.name : tip}>
      <Link to={href.club(club.id)} data-testid={testId} className={className}>
        {label}
      </Link>
    </Tip>
  );
}
