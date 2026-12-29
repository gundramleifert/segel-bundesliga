import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import type { EventSummary, League, LeagueSeason } from "../../api/types";
import { ClubLink } from "../../components/ClubLink";
import { Crest } from "../../components/Crest";
import { Card } from "../../components/site/Cards";
import { locationText, teamLabel } from "../../lib/format";
import { href, type Act } from "../../lib/site";
import { Dotted, HostedBy, StateBadge, actDates, useActTitle } from "./shared";

// Before the first race of a season only the season is shown (Story B-14, 2026-12-29):
// its matchdays with dates, venues and hosts, and the teams entered — no table, no points.
// The league's *Season* chapter and `/:league/standings` both show it.

/** The season's matchdays, in the league's word, each with its dates, venue and host.
 *  `titled`: the card names them itself — not where a block's title already does. */
export function SeasonActs({ league, acts, year, titled = true }: { league: League; acts: Act[]; year: number | null; titled?: boolean }) {
  const { t } = useTranslation("site");
  const actTitle = useActTitle();
  return (
    <Card className="px-4" testId="site-pre-season-acts">
      {titled && (
        <p className="border-b border-separator py-2.5 text-sm font-semibold uppercase tracking-widest text-muted">
          {t("season.matchdays", { term: league.event_term })}
        </p>
      )}
      <ol className="divide-y divide-separator">
        {acts.map((a) => (
          <li key={a.slug} data-testid={`site-pre-season-act-${a.slug}`} className="flex items-start gap-3 py-2.5">
            <span className="min-w-0 flex-1">
              {/* The title opens the act; the host's name is a link of its own below it. */}
              {year ? (
                <Link data-testid={`site-pre-season-act-${a.slug}-link`} to={href.act(league.slug, year, a.slug)} className="block font-semibold hover:underline">
                  {actTitle(a)}
                </Link>
              ) : (
                <span className="block font-semibold">{actTitle(a)}</span>
              )}
              <span className="block text-sm text-muted">
                <Dotted parts={[actDates(a), locationText(a.first)]} />
              </span>
              {a.first.host_club && (
                <span className="block text-sm text-muted">
                  <HostedBy club={a.first.host_club} />
                </span>
              )}
            </span>
            <StateBadge state={a.state} />
          </li>
        ))}
      </ol>
    </Card>
  );
}

/** The clubs entered so far in each division — registration may still be open — with
 *  their crests, in name order, each opening its page; a club's further teams named under
 *  it. "Entered so far: 7 of 12" when the acts say how many teams they take.
 *  `wide`: a page's full column, two columns of clubs; in a chapter's half, one. */
export function EnteredTeams({
  series,
  events,
  wide = false,
}: {
  series: LeagueSeason["series"];
  events: EventSummary[];
  wide?: boolean;
}) {
  const { t } = useTranslation("site");
  return (
    <div className="space-y-4">
      {series.map((s) => {
        // The clubs once each, in the server's name order.
        const clubs = [...new Map((s.clubs ?? []).map((c) => [c.id, c])).values()];
        const teams = s.teams ?? [];
        const count = teams.length || clubs.length;
        // The field an act takes, where the acts say: the largest of the series' acts.
        const total = Math.max(0, ...events.filter((e) => e.series?.id === s.id).map((e) => e.team_count ?? 0));
        return (
          <Card key={s.id} className="px-4" testId={`site-pre-season-teams-${s.slug}`}>
            <p className="border-b border-separator py-2.5 text-sm font-semibold uppercase tracking-widest text-muted">
              {series.length > 1 ? `${s.name} · ` : ""}
              <span data-testid={`site-pre-season-count-${s.slug}`}>
                {total ? t("preSeason.enteredOf", { count, total }) : t("preSeason.entered", { count })}
              </span>
            </p>
            {clubs.length ? (
              <ul className={`grid grid-cols-[minmax(0,1fr)] gap-x-6 py-2 ${wide ? "sm:grid-cols-2" : ""}`}>
                {clubs.map((c) => {
                  const own = teams.filter((team) => team.club_id === c.id);
                  return (
                    <li key={c.id} className="py-1.5" data-testid={`site-pre-season-club-${c.id}`}>
                      <ClubLink club={c} tip={null} testId={`site-pre-season-club-${c.id}-link`} className="flex items-center gap-3 hover:underline">
                        <Crest src={c.logo_url} short={c.short_name} size="md" />
                        <span className="min-w-0">
                          <span className="block truncate font-medium text-foreground">{c.name}</span>
                          <span className="block text-xs text-muted">{c.short_name}</span>
                        </span>
                      </ClubLink>
                      {/* More than one team: each named under its club. */}
                      {own.length > 1 && (
                        <ul className="mt-1 ml-13 text-sm text-muted" data-testid={`site-pre-season-club-${c.id}-teams`}>
                          {own.map((team) => (
                            <li key={team.number}>{teamLabel({ club: c, number: team.number })}</li>
                          ))}
                        </ul>
                      )}
                    </li>
                  );
                })}
              </ul>
            ) : (
              <p className="py-2.5 text-sm text-muted" data-empty>{t("preSeason.noClubs")}</p>
            )}
          </Card>
        );
      })}
    </div>
  );
}
