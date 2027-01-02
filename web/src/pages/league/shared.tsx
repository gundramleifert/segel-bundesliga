import { Fragment, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { useParams } from "react-router-dom";

import { useGetLeagueSeason } from "../../api/generated/sbl";
import type { EventSummary, League, LeagueSeason } from "../../api/types";
import { useAsync } from "../../api/useApi";
import { ErrorMessage, Loading } from "../../components/Blocks";
import { ClubLink } from "../../components/ClubLink";
import { PageLoading } from "../../components/site/Frame";
import { NotFound } from "../../components/site/NotFound";
import { actsOf, type Act, type ActState } from "../../lib/site";
import { eventDates } from "../../lib/format";
import { yearOf } from "../../lib/routes";

export type LeagueYear = {
  league: League;
  season: LeagueSeason;
  acts: Act[];
  year: number | null;
  /** The year on screen is still the previous one; the one asked for is on its way. */
  stale: boolean;
};

/** The league the URL names, and the year it names or else its current one (Story B-14).
 *  Renders the page only once the data is there; an unknown league, or a year segment that
 *  is no year, is *not found* (Story B-27).
 *
 *  With `keepPrevious`, switching to another year of the same league keeps the year on
 *  screen until the next arrives (`stale`), instead of blanking the page (F.15). Only
 *  where the page reads nothing from the URL the old year could contradict — not on an
 *  act's page, which looks its act up in the year, or a redirect. */
export function LeagueGate({
  children,
  keepPrevious = false,
}: {
  children: (data: LeagueYear) => ReactNode;
  keepPrevious?: boolean;
}) {
  const { league = "", year } = useParams();
  const wanted = yearOf(year);
  const badYear = year !== undefined && wanted === null;
  const query = useGetLeagueSeason(league, wanted ? { year: wanted } : undefined, {
    query: {
      enabled: !badYear,
      // Another year of the same league only: another league's year is no placeholder.
      placeholderData: (previous, previousQuery) =>
        keepPrevious && previousQuery?.queryKey[0] === `/api/leagues/${league}` ? previous : undefined,
    },
  });
  const season = useAsync(query);
  if (badYear) return <NotFound />;
  if (season.loading) return <PageLoading><Loading testId="league-loading" /></PageLoading>;
  // A path that names no league: `/whatever` lands here, because a league's path is a
  // single free segment. Any other failure says so.
  if (query.error?.status === 404) return <NotFound />;
  if (season.error) return <PageLoading><ErrorMessage text={season.error} testId="league-error" /></PageLoading>;
  if (!season.data) return null;
  const data = season.data;
  return <>{children({ league: data.league, season: data, acts: actsOf(data), year: data.year ?? null, stale: query.isPlaceholderData })}</>;
}


export { useActName, useActTitle } from "../../components/site/acts";

/** The act's date line, short: "17–19 Apr". */
export const actDates = (act: Act) => eventDates(act.first);

/** Where an act stands, as a small badge on the glass. */
export function StateBadge({ state }: { state: ActState }) {
  const { t } = useTranslation("site");
  const tone = state === "live" ? "bg-danger text-danger-foreground" : state === "next" ? "bg-foreground text-background" : "bg-default text-muted";
  return (
    <span className={`shrink-0 rounded-full px-2.5 py-0.5 text-xs font-semibold ${tone}`} data-testid={`act-state-${state}`}>
      {t(`state.${state}`)}
    </span>
  );
}

/** The division an event sails in — its series' short name without the year. */
export const divisionName = (event: EventSummary) =>
  event.series ? event.series.short_name.replace(/\s*\d{4}$/, "") : event.title;

/** Says that what follows is example content, not the real thing — for the parts of a page
 *  that have no backend yet and would otherwise read as official (Story B-14). */
export function ExampleNote({ text }: { text?: string }) {
  const { t } = useTranslation("site");
  return (
    <p role="note" data-testid="site-example-note" className="mb-6 rounded-lg border border-warning/50 bg-warning-soft px-4 py-3 text-sm text-warning-soft-foreground">
      {text ?? t("example")}
    </p>
  );
}

/** "hosted by Kieler Yacht-Club", the club's name opening its page (feedback, 2026-12-22).
 *  The sentence is the translation's; the name is cut in where `{host}` stands. */
export function HostedBy({ club }: { club: { id: number; name: string; short_name: string } }) {
  const { t } = useTranslation("site");
  const mark = "\u0000";
  const [before, after = ""] = t("hostedBy", { host: mark }).split(mark);
  return (
    <>
      {before}
      <ClubLink club={club} tip={null} testId={`site-host-link-${club.id}`}>{club.name}</ClubLink>
      {after}
    </>
  );
}

/** Parts of a line joined with " · ", the empty ones left out — like `.filter(Boolean).join(" · ")`,
 *  for parts that are elements. */
export function Dotted({ parts }: { parts: ReactNode[] }) {
  const shown = parts.filter((p) => p !== null && p !== undefined && p !== false && p !== "");
  return <>{shown.map((p, i) => <Fragment key={i}>{i > 0 && " · "}{p}</Fragment>)}</>;
}
