import { useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import { Link, Navigate, useParams, useSearchParams } from "react-router-dom";

import { useGetEvent, useListLeagues } from "../../api/generated/sbl";
import { EventStatus, type EventSummary, type League } from "../../api/types";
import { useAsync, useEventAccess } from "../../api/useApi";
import { useLive } from "../../api/useLive";
import { Async } from "../../components/Async";
import { Crest } from "../../components/Crest";
import { Tip } from "../../components/Tip";
import { SapAttribution } from "../../components/SapAttribution";
import { ErrorMessage, LiveBadge, Loading, StatusBadge } from "../../components/Blocks";
import { Card, Panel, PillSwitch, TextCard, tone } from "../../components/site/Cards";
import { JsonLd } from "../../components/JsonLd";
import { BARS, DepthPage, PageLoading, SubBar } from "../../components/site/Frame";
import { NotFound } from "../../components/site/NotFound";
import { eventDates, locationText } from "../../lib/format";
import { sportsEvent } from "../../lib/jsonLd";
import { wholeNumber, yearTarget } from "../../lib/routes";
import { actSlug, currentAct, eventLiveTargets, hasResults, href, lastSailed, stateOf, type Act } from "../../lib/site";
import { Crew } from "./act/Crew";
import { NoticeBoard } from "./act/NoticeBoard";
import { PairingList } from "./act/PairingList";
import { ResultsEntry } from "./act/Results";
import { DailyStandings } from "./act/Standings";
import { MediaContent } from "./Depth";
import { Dotted, HostedBy, LeagueGate, StateBadge, actDates, divisionName, useActTitle } from "./shared";

// The matchday page (Story B-15): one act, its tabs in the URL, a division switch inside
// the tab when the act sails several. An event in no league has the same page at
// `/events/:id`.

const TABS = ["notice-board", "results", "pairing", "crews", "live", "media", "entry"] as const;
type Tab = (typeof TABS)[number];

/** `/:league/:year/:act/:tab?` */
export function ActPage() {
  const { act: slug, tab } = useParams();
  return (
    <LeagueGate>
      {({ league, acts, year }) => {
        const act = acts.find((a) => a.slug === slug);
        // An act the year does not have — `/1-liga/2026/clubs` — is not found (Story B-27).
        if (!act || !year) return <NotFound />;
        return (
          <MatchdayView
            league={league}
            act={act}
            tab={tab}
            tabHref={(t) => href.act(league.slug, year, act.slug, t)}
          />
        );
      }}
    </LeagueGate>
  );
}

/** What a matchday page shows, wherever it hangs. */
function MatchdayView({
  league,
  act,
  tab: tabParam,
  tabHref,
  unpublished = false,
}: {
  league: League | null;
  act: Act;
  tab: string | undefined;
  tabHref: (tab: Tab) => string;
  /** Not published: shown only to whom the API shows it, and marked (F.11). */
  unpublished?: boolean;
}) {
  const { t } = useTranslation("site");
  const actTitle = useActTitle();
  const [params, setParams] = useSearchParams();
  // A tab click scrolls the page so the matchday row sits right under the top bar and the
  // tab starts below it. A page opened by its URL keeps its picture in view.
  const anchor = useRef<HTMLDivElement>(null);
  const clicked = useRef(false);
  useEffect(() => {
    if (!clicked.current || !anchor.current) return;
    clicked.current = false;
    window.scrollTo({ top: anchor.current.getBoundingClientRect().top + window.scrollY - BARS.offset });
  }, [tabParam]);

  const event = act.events.find((e) => String(e.id) === params.get("division")) ?? act.events[0];
  // The entry tab is the race committee's of *this* division's event (Story WL-3) — the
  // server's answer, not a role held somewhere.
  const canEnterResults = useEventAccess(event.id).record_results;
  const tabs = TABS.filter((tb) => tb !== "entry" || canEnterResults);
  const fallback: Tab = hasResults(act) ? "results" : "notice-board";
  const tab: Tab = (tabs as readonly string[]).includes(tabParam ?? "") ? (tabParam as Tab) : fallback;
  const kicker = [league?.short_name, actDates(act), act.first.venue?.water ?? act.first.venue?.name].filter(Boolean).join(" · ");

  // The matchday's tabs are its sub-menu: where you are on the left (the league, its
  // season, this act), the tabs beside it — the league's pages are a step up.
  const subnav = (
    <SubBar
      label={t("act.tabs")}
      testId="site-act-bar"
      crumbs={[
        ...(league
          ? [
              { label: league.short_name, to: href.league(league.slug) },
              { label: t("pages.season"), to: href.season(league.slug) },
            ]
          : []),
        { label: actTitle(act) },
      ]}
      items={tabs.map((tb) => ({
        key: tb,
        to: { pathname: tabHref(tb), search: params.toString() },
        label: t(`tabs.${tb}`),
        current: tb === tab,
        testId: `site-act-tab-${tb}`,
        state: { keepScroll: true },
        onClick: () => {
          clicked.current = true;
        },
      }))}
    />
  );

  return (
    <DepthPage
      league={league}
      title={actTitle(act)}
      kicker={kicker}
      subnav={subnav}
    >
      <JsonLd data={sportsEvent(event, actTitle(act), window.location.origin + tabHref(fallback).replace(/\/[^/]+$/, ""))} testId="site-act-json-ld" />
      {/* Where a tab click scrolls to: the tab's top, just under the rows. */}
      <div ref={anchor} aria-hidden />
      {/* At least a screen tall, so a short tab can still be scrolled up to the rows;
          `panel-scroll`: a results table wider than a phone scrolls here, not the page
          (Story A-10). */}
      <div className="panel-scroll min-h-[calc(100dvh-7.5rem)]" data-testid={`site-act-${tab}`} data-flow>
        <TextCard className="mb-6 flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
          <span data-testid="site-act-meta">
            <Dotted parts={[locationText(act.first), act.first.host_club && <HostedBy key="host" club={act.first.host_club} />]} />
          </span>
          <StateBadge state={act.state} />
          {unpublished && (
            <span className="shrink-0 rounded-full bg-warning-soft px-2.5 py-0.5 text-xs font-semibold text-warning-soft-foreground" data-testid="site-act-unpublished">
              {t("act.unpublished")}
            </span>
          )}
          <HostCrests act={act} />
        </TextCard>
        {act.events.length > 1 && tab !== "media" && (
          <PillSwitch
            label={t("act.division")}
            className="mb-6"
            testId="site-division-switch"
            value={String(event.id)}
            options={act.events.map((e) => ({ value: String(e.id), label: divisionName(e), testId: `site-division-${e.id}` }))}
            onChange={(id) => {
              const next = new URLSearchParams(params);
              next.set("division", id);
              setParams(next, { replace: true });
            }}
          />
        )}

        {tab === "notice-board" && <LiveNoticeBoard key={event.id} event={event} league={league} />}
        {/* The tables on a panel, which turns their light colours into the glass's. */}
        {tab === "results" && <Panel><Results key={event.id} event={event} league={league} /></Panel>}
        {tab === "pairing" && <Panel><PairingList key={event.id} eventId={event.id} /></Panel>}
        {tab === "crews" && <Panel><Crew key={event.id} eventId={event.id} /></Panel>}
        {tab === "live" && <LiveTab event={event} />}
        {tab === "media" && <MediaContent league={league?.slug ?? ""} limit={3} />}
        {tab === "entry" && <Panel><Entry key={event.id} event={event} league={league} /></Panel>}
      </div>
    </DepthPage>
  );
}

/** The notice board, refetched when a notice goes up or comes down (Story VA-11). */
function LiveNoticeBoard({ event, league }: { event: EventSummary; league: League | null }) {
  useEventLive(event, league);
  return <NoticeBoard event={event} />;
}

/** The division's ranking of the act, live while racing (Story B-5). */
function Results({ event, league }: { event: EventSummary; league: League | null }) {
  const { t } = useTranslation("matchday");
  const detail = useAsync(useGetEvent(event.id));
  const live = useEventLive(event, league);
  return (
    <Async state={detail} testId="matchday" loadingText={t("loading")}>
      {(data) => (
        <>
          <p className="mb-4 flex flex-wrap items-center gap-3 text-sm text-muted">
            <span data-testid="matchday-races-count">{t("racesCount", { scored: data.races_scored, total: data.races_total })}</span>
            {/* The status from the event's own query, which the stream refreshes — the
                act's list from the league's year is a snapshot of when the page opened. */}
            {data.event.status === EventStatus.live && <LiveBadge state={live} testId="matchday-live-badge" />}
          </p>
          <DailyStandings standings={data.standings} event={data.event} />
        </>
      )}
    </Async>
  );
}

/** The race committee's correction screen (Story WL-2). */
function Entry({ event, league }: { event: EventSummary; league: League | null }) {
  const detail = useAsync(useGetEvent(event.id));
  useEventLive(event, league);
  return (
    <Async state={detail} testId="matchday">
      {(data) => <ResultsEntry eventId={event.id} standings={data.standings} />}
    </Async>
  );
}

/** Hear about results and transitions while the page is open — published events only, a
 *  draft has no stream. What is refetched: `eventLiveTargets`. */
function useEventLive(event: EventSummary, league: League | null) {
  return useLive(event.published ? `event:${event.id}` : null, eventLiveTargets(event, league));
}

/** The event's live view — the one it names, else SAP Sailing's (Story B-20; the site's own
 *  map was taken out on 2026-11-06, and `/events/:id/live` comes here). */
function LiveTab({ event }: { event: EventSummary }) {
  const { t } = useTranslation("site");
  const title = event.status === EventStatus.live ? t("live.now") : event.status === EventStatus.final ? t("live.replay") : t("live.from", { dates: eventDates(event) });
  const button = "mt-5 inline-block rounded-full bg-foreground px-5 py-2.5 text-sm font-semibold text-background";
  // shortcut: a link, since SAP's servers allow no frame but their own (frame-ancestors);
  // embed the viewer once SAP lists our domain.
  const sap = event.sap_viewer_url ?? event.sap_leaderboard_url;
  return (
    <Card className="p-8 text-center" testId="site-live">
      <p className={`text-lg font-semibold ${tone.text}`}>{title}</p>
      <p className="mt-3"><StatusBadge status={event.status} /></p>
      {event.live_url ? (
        <a href={event.live_url} target="_blank" rel="noopener noreferrer" data-testid="matchday-live-external-link" className={button}>
          {t("live.external")}
        </a>
      ) : sap ? (
        <>
          <p className={`mt-3 ${tone.muted}`}>{t("live.text")}</p>
          <a href={sap} target="_blank" rel="noopener noreferrer" data-testid="matchday-live-sap-link" className={button}>
            {t("live.open")}
          </a>
          <SapAttribution href={sap} className="mt-6 block" />
        </>
      ) : (
        <p className={`mt-3 ${tone.muted}`} data-testid="matchday-live-none">{t("live.none")}</p>
      )}
    </Card>
  );
}

// ---------------------------------------------------------------- an event's own page

/** The old tab names (`?view=`) of the former matchday page, by their new ones. */
const OLD_VIEWS: Record<string, Tab> = { standings: "results", pairing: "pairing", crew: "crews", results: "entry" };

/** `/events/:id/:tab?` — an event in a league goes to its act's page (Story B-16); one in
 *  no league, a club's own regatta, keeps this address and the same page (Story B-15). */
export function EventPage() {
  const { id: idSegment, tab } = useParams();
  const id = wholeNumber(idSegment);
  const [params] = useSearchParams();
  const leagues = useListLeagues();
  const query = useGetEvent(id ?? 0, { query: { enabled: id !== null } });
  const detail = useAsync(query);
  // `/events/abc` is not asked for, and an event the API does not show is not found (B-27).
  if (id === null || query.error?.status === 404) return <NotFound />;
  if (detail.loading) return <PageLoading><Loading testId="matchday-loading" /></PageLoading>;
  if (detail.error) return <PageLoading><ErrorMessage text={detail.error} testId="matchday-error" /></PageLoading>;
  if (!detail.data) return null;

  const event = detail.data.event;
  const wanted = tab ?? OLD_VIEWS[params.get("view") ?? ""];
  const leagueId = event.series?.league_id;
  // Waits for the leagues only while they are on their way: if that request fails, the
  // event's own page is the honest answer, not a spinner that never ends.
  if (leagueId != null && leagues.isPending) return <PageLoading><Loading testId="matchday-loading" /></PageLoading>;
  const league = leagues.data?.find((l) => l.id === leagueId) ?? null;
  // The act page is built from the published season: an event shown here unpublished —
  // to its organizers, as the API decides — stays on this page, marked (F.11).
  const unpublished = event.published === false || event.series?.published === false;
  if (league && event.series?.year && !unpublished) {
    const to = href.act(league.slug, event.series.year, actSlug(event), wanted);
    return <Navigate to={`${to}?division=${event.id}`} replace />;
  }
  const act: Act = { slug: `event-${event.id}`, matchday: event.matchday ?? null, events: [event], first: event, state: stateOf([event]) };
  return (
    <MatchdayView
      league={unpublished ? league : null}
      act={act}
      tab={wanted}
      tabHref={(tb) => href.event(event.id, tb)}
      unpublished={unpublished}
    />
  );
}

// ---------------------------------------------------------------- short paths

/** `/:league/:year` — that year's season, if the league has it; else not found (B-27). */
export function YearRedirect() {
  const { year } = useParams();
  return (
    <LeagueGate>
      {({ league, season }) => {
        const to = yearTarget(league.slug, year, season.years);
        return to ? <Navigate to={to} replace /> : <NotFound />;
      }}
    </LeagueGate>
  );
}

/** `/:league/live` — the running act's live tab, else the next one's (Story B-16). */
export function LiveRedirect() {
  return (
    <LeagueGate>
      {({ league, acts, year }) => {
        const act = currentAct(acts);
        return <Navigate to={act && year ? href.act(league.slug, year, act.slug, "live") : href.season(league.slug)} replace />;
      }}
    </LeagueGate>
  );
}

/** `/:league/results` — the last act with results, else the standings. */
export function ResultsRedirect() {
  return (
    <LeagueGate>
      {({ league, acts, year }) => {
        const last = lastSailed(acts) ?? acts.find((a) => a.state === "live");
        return <Navigate to={last && year ? href.act(league.slug, year, last.slug, "results") : href.standings(league.slug)} replace />;
      }}
    </LeagueGate>
  );
}

/** The crests of the clubs hosting the act — one per club, its divisions may share a host —
 *  each opening its club's page (feedback #8 of the league office, 2026-12-22). */
function HostCrests({ act }: { act: Act }) {
  const hosts = [
    ...new Map(act.events.flatMap((e) => (e.host_club ? [[e.host_club.id, e.host_club] as const] : []))).values(),
  ];
  if (!hosts.length) return null;
  return (
    <span className="ml-auto flex flex-wrap gap-2" data-testid="site-act-hosts">
      {hosts.map((club) => (
        <Tip key={club.id} text={club.name}>
          <Link to={href.club(club.id)} aria-label={club.name} data-testid={`site-act-host-${club.id}`}>
            <Crest src={club.logo_url} short={club.short_name} size="md" />
          </Link>
        </Tip>
      ))}
    </span>
  );
}
