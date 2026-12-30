import { keepPreviousData } from "@tanstack/react-query";
import { Button } from "@heroui/react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";

import {
  getListOpenEventsQueryKey,
  getListOwnApplicationsQueryKey,
  useClubWaivers,
  useListAllEvents,
  useListOpenEvents,
  useListOwnApplications,
  useListSeries,
  useSubmitApplication,
  useWithdrawApplication,
} from "../../api/generated/sbl";
import type { MyClub as MyClubOut, MyEvent } from "../../api/types";
import { PAGE_SIZE, errorText, useAsync, useInvalidate } from "../../api/useApi";
import { Pager } from "../../components/Pager";
import { AddButton } from "../../components/AddButton";
import { Async } from "../../components/Async";
import { Section } from "../../components/Form";
import { Select } from "../../components/Select";
import { EventLinks } from "./EventLinks";
import { WaiverName, WaiverStatus } from "../../components/WaiverStatus";
import { Badge, Empty, ErrorMessage, StatusBadge } from "../../components/Blocks";
import { OverAgeBadge } from "../../components/OverAgeBadge";
import { LineupPanel } from "../../components/LineupPanel";
import { SquadPanel } from "../../components/SquadPanel";
import { BackLink, RowLink } from "../../components/RowLink";
import { eventDates } from "../../lib/format";
import { clubEventPath, clubSquads, clubTeamPath, eventRowOf, type ClubSquad } from "../../lib/club";
import { sectionPath } from "../../lib/workspace";

/** Story V-12's two lists, now sections of a club's page in my space (Story S-7):
 * the club's matchdays with their crews, and its series registrations with their squads.
 * Each row opens **a page of its own** inside its section (decided 2026-12-23 — rows
 * opening in place put a card inside a card): `/me/club/<club>/crews/<row>` and
 * `/me/club/<club>/squads/<team>`. Both are editable for the club's organizer and
 * read-only for a member.
 */

/** The club's matchdays — Story V-2's door (Story V-12): one row per event entry, next
 * matchday first, each opening its page (`ClubEventPage`). */
export function ClubEvents({ entry }: { entry: MyClubOut }) {
  const { t } = useTranslation("club");
  const events = entry.events ?? [];
  return (
    <section data-testid={`my-club-events-${entry.club.id}`} className="grid grid-cols-[minmax(0,1fr)] gap-3">
      <p className="text-sm text-muted">{t("mine.eventsHint")}</p>
      {events.length ? (
        <ul className="grid grid-cols-[minmax(0,1fr)] gap-3" data-testid="my-club-events-list">
          {events.map((event) => {
            const row = eventRowOf(event);
            return (
              <li key={event.team_id} data-testid={`my-club-event-${row}`}>
                <RowLink to={clubEventPath(entry.club.id, row)} testId={`my-club-event-open-${row}`}>
                  <EventHeading event={event} row={row} />
                </RowLink>
              </li>
            );
          })}
        </ul>
      ) : (
        <Empty testId={`my-club-no-events-${entry.club.id}`}>{t("mine.eventsEmpty")}</Empty>
      )}
    </section>
  );
}

/** What an event entry is: its name (and team, from the second on), series, dates,
 *  status — the row's text and the head of its page. */
function EventHeading({ event, row, page = false }: { event: MyEvent; row: string; page?: boolean }) {
  const { t } = useTranslation("club");
  return (
    <>
      <span className="min-w-0 flex-1">
        <span className={page ? "block text-xl font-semibold" : "block truncate font-medium"}>
          {event.title}
          {(event.number ?? 1) > 1 && <span className="ml-2 text-sm font-semibold">{event.team_name}</span>}
          {event.series && <span className="ml-2 text-sm font-normal text-muted">{event.series.name}</span>}
        </span>
        <span className="block text-sm text-muted">{eventDates(event)}</span>
      </span>
      <StatusBadge status={event.status} testId={`my-club-event-status-${row}`} />
      {!event.published && (
        <span
          data-testid={`my-club-event-draft-${row}`}
          className="rounded-full bg-surface-tertiary px-2.5 py-0.5 text-xs text-muted ring-1 ring-inset ring-border"
        >
          {t("mine.draftBadge")}
        </span>
      )}
    </>
  );
}

/** One event entry's page (`/me/club/<club>/crews/<row>`): the crew for it —
 * `LineupPanel`, drawn from the squad the entry belongs to: the series registration, or
 * for an event in no series the entry itself, whose squad is then right here too, or a
 * club running its own cup here could enter it and never register anyone. */
export function ClubEventPage({ entry, event }: { entry: MyClubOut; event: MyEvent }) {
  const { t } = useTranslation("club");
  const { t: ts } = useTranslation("space");
  const row = eventRowOf(event);
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6" data-testid={`my-club-event-page-${row}`}>
      <BackLink
        to={sectionPath({ kind: "club", id: entry.club.id }, "crews")}
        label={ts("workspace.sectionLabels.club.crews")}
        testId="my-club-event-back"
      />
      <header className="flex flex-wrap items-center gap-3">
        <EventHeading event={event} row={row} page />
      </header>
      {event.published && (
        <Link to={`/events/${event.event_id}`} className="w-fit text-sm underline underline-offset-2" data-testid={`my-club-event-link-${row}`}>
          {t("mine.openEvent")}
        </Link>
      )}
      {/* An event in no series has its squad on the club's first team there (V-1, VA-13). */}
      {!event.series && (
        <SquadPanel
          teamId={event.squad_team_id}
          title={t("mine.standaloneSquad")}
          readOnly={!entry.may_manage}
          mayAddPeople={entry.may_admin}
        />
      )}
      <LineupPanel
        eventId={event.event_id}
        teamId={event.team_id}
        squadTeamId={event.squad_team_id}
        crewSize={event.crew_size}
        readOnly={!entry.may_manage}
        testIdPrefix={`my-club-lineup-${row}`}
      />
    </div>
  );
}

/** One club's series registrations, each with its squad — a list, like the matchdays.
 *
 * A row per registration, each opening its squad's page (`ClubTeamPage`). Tabs were the
 * first shape and did not scale: a club that sails ten series gets ten tab labels in a
 * strip, and a strip says nothing about any of them, where a row can state the year and
 * how many are registered before anyone opens it. A squad belongs to a series
 * registration, never to a club as such (Story V-1).
 */
export function ClubTeams({ entry }: { entry: MyClubOut }) {
  const { t } = useTranslation("club");
  const { t: ts } = useTranslation("space");
  const teams = entry.teams ?? [];
  const standalone = clubSquads(entry).filter((s) => s.event);

  if (!teams.length && !standalone.length) {
    return <Empty testId={`my-club-no-teams-${entry.club.id}`}>{t("mine.noTeamsText")}</Empty>;
  }

  return (
    <section data-testid={`my-club-teams-${entry.club.id}`} className="grid grid-cols-[minmax(0,1fr)] gap-3">
      <p className="text-sm text-muted">{t("mine.seriesHint")}</p>
      <ul className="grid grid-cols-[minmax(0,1fr)] gap-3" data-testid="my-club-teams-list">
        {teams.map((team) => (
          <li key={team.team_id} data-testid={`my-club-team-${team.team_id}`}>
            <RowLink to={clubTeamPath(entry.club.id, team.team_id)} testId={`my-club-team-open-${team.team_id}`}>
              <span className="min-w-0 flex-1">
                <span className="block truncate font-medium">{team.series.name}</span>
                <span className="block text-sm text-muted" data-testid={`my-club-team-size-${team.team_id}`}>
                  {t("mine.squadSize", { count: team.squad_size, min: team.squad_min, max: team.squad_max })}
                </span>
              </span>
            </RowLink>
          </li>
        ))}
        {standalone.map(({ teamId, event }) => (
          <li key={`event-${teamId}`} data-testid={`my-club-team-${teamId}`}>
            <RowLink to={clubTeamPath(entry.club.id, teamId)} testId={`my-club-team-open-${teamId}`}>
              <span className="min-w-0 flex-1">
                <span className="block truncate font-medium">{event?.title}</span>
                <span className="block text-sm text-muted">
                  {ts("clubSections.standaloneEvent")} · {event && eventDates(event)}
                </span>
              </span>
            </RowLink>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** One squad's page (`/me/club/<club>/squads/<team>`): what it is for, and `SquadPanel` —
 *  editable for the club's organizer; a member sees the squad and cannot change it, the
 *  controls absent rather than disabled (a disabled button is a promise the server would
 *  not keep anyway). */
export function ClubTeamPage({ entry, squad }: { entry: MyClubOut; squad: ClubSquad }) {
  const { t: ts } = useTranslation("space");
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6" data-testid={`my-club-team-page-${squad.teamId}`}>
      <BackLink
        to={sectionPath({ kind: "club", id: entry.club.id }, "squads")}
        label={ts("workspace.sectionLabels.club.squads")}
        testId="my-club-team-back"
      />
      <header className="flex flex-col gap-1">
        <h2 className="text-xl font-semibold">
          {squad.series ? (
            <Link data-testid={`my-club-team-series-${squad.teamId}`} to={`/series/${squad.series.id}`} className="underline-offset-2 hover:underline">
              {squad.series.name}
            </Link>
          ) : (
            squad.title
          )}
        </h2>
        {squad.event && (
          <p className="text-sm text-muted">
            {ts("clubSections.standaloneEvent")} · {eventDates(squad.event)}
          </p>
        )}
      </header>
      <SquadPanel teamId={squad.teamId} title={squad.title} readOnly={!entry.may_manage} mayAddPeople={entry.may_admin} />
    </div>
  );
}

/** Stories V-5, V-6, A-9: the club applies for a series or for one event, and sees what
 * became of it (#39) — for the club's organizers, under its squads, where an accepted
 * application then appears as a registration (an event entry under *Events & crews*).
 *
 * Offered are the published series of this year and the next the club is in no way part
 * of yet, and the events the server says the club can apply to (`GET …/open-events`:
 * published, planned, not in them yet, in no series or an act of one of its series).
 * Waiting and rejected applications stand with their status (and the reason a rejection
 * gave); both can be withdrawn — a rejected one to apply again.
 */
export function ClubApplications({ entry }: { entry: MyClubOut }) {
  const { t } = useTranslation("space");
  const invalidate = useInvalidate();
  const club = entry.club.id;
  const year = new Date().getFullYear();
  const thisYear = useListSeries({ year });
  const nextYear = useListSeries({ year: year + 1 });
  const openEvents = useListOpenEvents(club);
  const applications = useListOwnApplications();
  const [seriesId, setSeriesId] = useState("");
  const [eventId, setEventId] = useState("");
  const done = () => {
    setSeriesId("");
    setEventId("");
    invalidate(getListOwnApplicationsQueryKey(), getListOpenEventsQueryKey(club), "/api/clubs/mine", "/api/me/contexts");
  };
  const apply = useSubmitApplication({ mutation: { onSuccess: done } });
  const withdraw = useWithdrawApplication({ mutation: { onSuccess: done } });

  const ours = (applications.data ?? []).filter((a) => a.club.id === club);
  const taken = new Set([
    ...ours.flatMap((a) => (a.series && !a.event ? [a.series.id] : [])),
    ...(entry.teams ?? []).map((team) => team.series.id),
  ]);
  const open = [...(thisYear.data ?? []), ...(nextYear.data ?? [])].filter((s) => !taken.has(s.id));
  const events = openEvents.data ?? [];
  const pending = ours.filter((a) => a.status !== "accepted");
  const error = apply.error ?? withdraw.error;

  return (
    <Section title={t("clubSections.applicationsTitle")} testId={`my-club-applications-${club}`}>
      <p className="text-sm text-muted">{t("clubSections.applicationsHint")}</p>
      {pending.length > 0 && (
        <ul className="grid grid-cols-[minmax(0,1fr)] gap-2">
          {pending.map((a) => (
            <li key={a.team_id} className="flex flex-wrap items-center gap-2" data-testid={`my-club-application-${a.team_id}`}>
              <span className="min-w-0 flex-1 truncate">{a.event?.title ?? a.series?.name}</span>
              <Badge tone={a.status === "rejected" ? "danger" : "warning"} testId={`my-club-application-${a.team_id}-status`}>
                {t(`clubSections.applicationStatus.${a.status}`)}
              </Badge>
              {a.decision_note && (
                <span className="w-full text-sm text-muted" data-testid={`my-club-application-${a.team_id}-note`}>
                  {a.decision_note}
                </span>
              )}
              <Button
                size="sm"
                variant="ghost"
                onPress={() => withdraw.mutate({ teamId: a.team_id })}
                data-testid={`my-club-application-${a.team_id}-withdraw`}
              >
                {t("clubSections.withdraw")}
              </Button>
            </li>
          ))}
        </ul>
      )}
      {open.length > 0 ? (
        <div className="flex flex-wrap items-center gap-2">
          <Select
            size="inline"
            value={seriesId}
            onChange={(e) => setSeriesId(e.target.value)}
            aria-label={t("clubSections.applyFor")}
            testId={`my-club-apply-series-${club}`}
          >
            <option value="">{t("clubSections.applyFor")}</option>
            {open.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </Select>
          <Button
            size="sm"
            isDisabled={!seriesId || apply.isPending}
            onPress={() => apply.mutate({ data: { club_id: club, series_id: Number(seriesId) } })}
            data-testid={`my-club-apply-${club}`}
          >
            {t("clubSections.apply")}
          </Button>
        </div>
      ) : (
        <p className="text-sm text-muted" data-testid={`my-club-apply-none-${club}`}>
          {t("clubSections.applyNone")}
        </p>
      )}
      {events.length > 0 ? (
        <div className="flex flex-wrap items-center gap-2">
          <Select
            size="inline"
            value={eventId}
            onChange={(e) => setEventId(e.target.value)}
            aria-label={t("clubSections.applyForEvent")}
            testId={`my-club-apply-event-${club}`}
          >
            <option value="">{t("clubSections.applyForEvent")}</option>
            {events.map((e) => (
              <option key={e.id} value={e.id}>
                {`${e.title} · ${eventDates(e)}`}
              </option>
            ))}
          </Select>
          <Button
            size="sm"
            isDisabled={!eventId || apply.isPending}
            onPress={() => apply.mutate({ data: { club_id: club, event_id: Number(eventId) } })}
            data-testid={`my-club-apply-event-${club}-button`}
          >
            {t("clubSections.apply")}
          </Button>
        </div>
      ) : (
        <p className="text-sm text-muted" data-testid={`my-club-apply-event-none-${club}`}>
          {t("clubSections.applyEventNone")}
        </p>
      )}
      {error && <ErrorMessage text={errorText(error)} testId={`my-club-applications-${club}-error`} />}
    </Section>
  );
}

/** Story Z-10: the club's own events — hosted outside a series (Story Z-2) — each opening its own context — where it is
 * organized (a hosted event is not edited here) — and *+ New event*, the event wizard,
 * where a club's organizer creates one outside a series (VA-6).
 *
 * The server narrows the organizers' event list to this host (`host_club_id`, Story A-13).
 */
export function ClubHosting({ club }: { club: { id: number; name: string; short_name?: string | null } }) {
  const { t } = useTranslation("space");
  // A page of them, newest first — a club hosts a few every year.
  const [page, setPage] = useState(1);
  const events = useAsync(
    useListAllEvents(
      { host_club_id: club.id, limit: PAGE_SIZE, offset: (page - 1) * PAGE_SIZE },
      { query: { placeholderData: keepPreviousData } },
    ),
  );
  return (
    <Section
      testId={`my-club-hosting-${club.id}`}
      action={<AddButton label={t("clubSections.newEvent")} to="/me/event/new" testId="my-club-hosting-new-event" />}
    >
      <p className="text-sm text-muted">{t("clubSections.hostingHint")}</p>
      <Async
        state={events}
        testId="my-club-hosting"
        empty={t("clubSections.noHosted")}
        isEmpty={(page) => !page.items.length}
      >
        {(found) => <EventLinks events={found.items} testId="my-club-hosted" />}
      </Async>
      <Pager page={events.data} current={page} onPage={setPage} testId="my-club-hosting" />
    </Section>
  );
}

/** Story V-14: whose waivers are in — one block per competition the club is in, the
 * missing first, with the status the sailor's own page and the check-in list show. */
export function ClubWaivers({ clubId }: { clubId: number }) {
  const { t } = useTranslation("space");
  const list = useAsync(useClubWaivers(clubId));
  return (
    <Async
      state={list}
      testId="my-club-waivers"
      empty={t("clubWaivers.none")}
      isEmpty={(data) => !data.competitions.length}
    >
      {(data) => (
        <ul className="grid grid-cols-[minmax(0,1fr)] gap-3" data-testid="my-club-waivers-list">
          {data.competitions.map((block) => (
            <li
              key={`${block.scope}-${block.scope_id}`}
              data-testid={`my-club-waivers-${block.scope}-${block.scope_id}`}
              className="rounded-lg border border-separator bg-surface p-4"
            >
              <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                <Link data-testid={`my-club-waivers-${block.scope}-${block.scope_id}-link`}
                  to={block.scope === "series" ? `/series/${block.scope_id}` : `/events/${block.scope_id}`}
                  className="font-medium underline-offset-2 hover:underline"
                >
                  {block.name}
                </Link>
                <span
                  className={`text-sm ${block.outstanding ? "font-medium text-warning-soft-foreground" : "text-success-soft-foreground"}`}
                  data-testid={`my-club-waivers-${block.scope}-${block.scope_id}-summary`}
                >
                  {t("clubWaivers.summary", { cleared: block.cleared, total: block.people.length })}
                </span>
              </div>
              {block.people.length ? (
                <ul className="mt-3 flex flex-col divide-y divide-separator text-sm">
                  {block.people.map((row) => (
                    <li
                      key={row.person_id}
                      className="flex flex-wrap items-baseline justify-between gap-x-3 py-1.5"
                      data-testid={`my-club-waiver-row-${block.scope}-${block.scope_id}-${row.person_id}`}
                      data-status={row.status}
                    >
                      <span>
                        <WaiverName person={row} />{" "}
                        <OverAgeBadge
                          show={row.over_age}
                          testId={`my-club-waiver-over-age-${block.scope}-${block.scope_id}-${row.person_id}`}
                        />
                      </span>
                      <WaiverStatus status={row.status} />
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-2 text-sm text-muted">{t("clubWaivers.nobody")}</p>
              )}
            </li>
          ))}
        </ul>
      )}
    </Async>
  );
}
