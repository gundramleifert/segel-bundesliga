import { useTranslation } from "react-i18next";
import { Link, Navigate, useLocation, useParams } from "react-router-dom";

import { useListJuryEvents } from "../../../api/generated/sbl";
import { type JuryEventOut } from "../../../api/generated/model";
import { WHOLE_LIST, errorText, useAccount } from "../../../api/useApi";
import { AddDialog } from "../../../components/AddDialog";
import { Empty, ErrorMessage, Loading, PageHeader } from "../../../components/Blocks";
import { Field, Section } from "../../../components/Form";
import { RowLink } from "../../../components/RowLink";
import { Select } from "../../../components/Select";
import { eventDates } from "../../../lib/format";
import { useListParams } from "../../../lib/listParams";
import { hasJuryOffice, sectionPath } from "../../../lib/workspace";
import { useMySpace } from "../../me/shared";
import { WorkspaceFrame, type WorkspaceSection } from "../../me/Workspace";
import { atKey, juryEventPath, staffingOf } from "../../../lib/jury";
import { JuryEventPage } from "./EventJury";
import { Candidates, JudgeTable } from "./JudgeTable";

/** Stories JU-1…JU-6, issue #91: **the jury office** — the jury organizer's context of the
 *  workspace, beside the league office: `/me/jury` its *Overview* (what waits),
 *  `/me/jury/events` the events to staff — each opening a page of its own,
 *  `/me/jury/events/<id>`, with its jury and writing to it — `/me/jury/pool` the judges,
 *  `/me/jury/season` the pool with events picked as columns.
 *
 *  Who has it is `lib/workspace.ts`'s declaration on the site relations (`office` of
 *  `GET /api/me/contexts`): the jury organizer and the site's admin. Anyone else reads
 *  that it is not found. */
function useJuryOffice() {
  const { account, loading } = useAccount();
  const { space } = useMySpace();
  const site = space.data?.office?.relations ?? [];
  const waiting = loading || Boolean(account && !space.data && !space.error);
  return { account, waiting, site, has: hasJuryOffice(site) };
}

function NotFound() {
  const { t } = useTranslation("space");
  return (
    <>
      <PageHeader title={t("workspace.kinds.jury")} />
      <ErrorMessage text={t("context.notFound")} testId="jury-not-found" />
    </>
  );
}

/** Every event not over, the next first, each with its staffing — the overview's to-dos,
 *  the rows of *Events* and the season's picker (JU-3). */
function useJuryEvents() {
  const events = useListJuryEvents({ limit: WHOLE_LIST });
  return { events: events.data?.items ?? [], loading: events.isPending, error: events.error };
}

/** `/me/jury/:section?` — the jury office itself; `/me/jury/events/:item` one event's
 *  page in it. */
export function JuryOfficePage() {
  const { t } = useTranslation("space");
  const { section, item } = useParams();
  const office = useJuryOffice();
  const listed = useListJuryEvents({ limit: WHOLE_LIST }, { query: { enabled: office.has } });
  if (office.waiting) return <Loading testId="jury-loading" />;
  if (!office.account) return <Navigate to="/account" replace />;
  if (!office.has) return <NotFound />;

  // One event's page inside *Events* (`/me/jury/events/<id>`); anything else under a
  // section is no page — its section.
  const eventId = section === "events" && item && /^\d+$/.test(item) ? Number(item) : null;
  if (item && eventId === null) return <Navigate to={sectionPath({ kind: "jury" }, section)} replace />;
  if (eventId !== null && listed.isPending) return <Loading testId="jury-loading" />;
  const event = eventId === null ? null : (listed.data?.items.find((e) => e.id === eventId) ?? null);

  const sections: WorkspaceSection[] = [
    { key: "overview", render: () => <Overview /> },
    eventId === null
      ? { key: "events", render: () => <Events /> }
      : {
          key: "events",
          item: event?.title ?? t("jury.eventOver"),
          render: () => <JuryEventPage eventId={eventId} event={event} />,
        },
    { key: "pool", render: () => <Pool /> },
    { key: "season", render: () => <Season /> },
  ];
  return (
    <WorkspaceFrame
      current={{ kind: "jury" }}
      name={t("workspace.kinds.jury")}
      relations={office.site}
      needs={[]}
      sections={sections}
      active={section}
    />
  );
}

/** *Office › Jury* before #91: its table is the jury office's *Season*, its picked
 *  events and filters kept. */
export function JuryRedirect() {
  const { search } = useLocation();
  return <Navigate to={`${sectionPath({ kind: "jury" }, "season")}${search}`} replace />;
}

/** *Overview*: what waits for the organizer — judges who can, waiting for a decision;
 *  requests not answered; events nobody is approved for — each opening the event's page. Computed from the counts on each event, nothing stored. */
function Overview() {
  const { t } = useTranslation("space");
  const { events, error } = useJuryEvents();
  const todos = events.flatMap((e) => {
    const s = staffingOf(e);
    const to = juryEventPath(e.id);
    return [
      ...(s.available ? [{ key: `available-${e.id}`, to, text: t("jury.todoAvailable", { event: e.title, count: s.available }) }] : []),
      ...(s.invited ? [{ key: `invited-${e.id}`, to, text: t("jury.todoUnanswered", { event: e.title, count: s.invited }) }] : []),
      ...(!s.approved ? [{ key: `nobody-${e.id}`, to, text: t("jury.todoNobody", { event: e.title }) }] : []),
    ];
  });
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6" data-testid="jury-overview">
      {error && <ErrorMessage text={errorText(error)} testId="jury-overview-error" />}
      <Section title={t("jury.todoTitle")} testId="jury-todo">
        {todos.length ? (
          <ul className="flex flex-col gap-1.5">
            {todos.map((todo) => (
              <li key={todo.key} className="flex items-baseline gap-2 text-sm">
                <span aria-hidden className="text-faint">
                  ●
                </span>
                <Link to={todo.to} data-testid={`jury-todo-${todo.key}`} className="text-foreground underline-offset-2 hover:underline">
                  {todo.text}
                </Link>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted" data-testid="jury-todo-nothing">
            {t("jury.todoNothing")}
          </p>
        )}
      </Section>
    </div>
  );
}

/** *Events* (JU-3…JU-6): every event not over, drafts included, the next first — one row
 *  each with its staffing, opening the event's own page (`/me/jury/events/<id>`,
 *  `JuryEventPage`): its jury picked as a club's squad is, and writing to it. */
function Events() {
  const { t } = useTranslation("space");
  const { events, loading, error } = useJuryEvents();
  return (
    <section className="grid grid-cols-[minmax(0,1fr)] gap-3" data-testid="jury-events">
      <p className="text-sm text-muted">{t("jury.eventsHint")}</p>
      {error && <ErrorMessage text={errorText(error)} testId="jury-events-error" />}
      {loading ? (
        <Loading testId="jury-events-loading" />
      ) : events.length ? (
        <ul className="grid grid-cols-[minmax(0,1fr)] gap-3" data-testid="jury-events-list">
          {events.map((e) => (
            <li key={e.id} data-testid={`jury-event-row-${e.id}`}>
              <RowLink to={juryEventPath(e.id)} testId={`jury-event-${e.id}-open`}>
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium">
                    {e.title}
                    {e.series && <span className="ml-2 text-sm font-normal text-muted">{e.series}</span>}
                  </span>
                  <span className="block text-sm text-muted">
                    {eventDates(e)}
                    {e.published ? "" : ` (${t("jury.draft")})`}
                  </span>
                  <span className="block text-sm text-muted" data-testid={`jury-event-${e.id}-staffing`}>
                    {t("jury.staffingLine", staffingOf(e))}
                  </span>
                </span>
              </RowLink>
            </li>
          ))}
        </ul>
      ) : (
        <Empty testId="jury-events-empty">{t("jury.eventsEmpty")}</Empty>
      )}
    </section>
  );
}

/** *Pool* (JU-1, JU-2): the judges, their licences, adding and removing. */
function Pool() {
  const { t } = useTranslation("space");
  return (
    <Section
      title={t("workspace.sectionLabels.jury.pool")}
      testId="jury-pool-section"
      action={
        <AddDialog label={t("jury.addJudge")} title={t("jury.addJudge")} testId="jury-add">
          {() => <Candidates />}
        </AddDialog>
      }
    >
      <p className="text-sm text-muted">{t("jury.poolHint")}</p>
      <JudgeTable testId="jury-pool" events={[]} removing />
    </Section>
  );
}

/** *Season* (JU-3, JU-5): the pool with the events picked as columns, each filtered by its
 *  state; judges ticked are asked for every event shown, or written to. */
function Season() {
  const { t } = useTranslation("space");
  const list = useListParams();
  const { events } = useJuryEvents();
  const picked = list
    .filter("events")
    .split(",")
    .filter(Boolean)
    .map(Number);
  const shown = picked.map((id) => events.find((e) => e.id === id)).filter((e): e is JuryEventOut => e !== undefined);
  const setPicked = (ids: number[], dropped?: number) => {
    if (dropped !== undefined) list.setFilter(atKey(dropped), "");
    list.setFilter("events", ids.join(","));
  };
  const rest = events.filter((e) => !picked.includes(e.id));
  return (
    <Section title={t("workspace.sectionLabels.jury.season")} testId="jury-season-section">
      <p className="text-sm text-muted">{t("jury.seasonHint")}</p>
      <Field label={t("jury.pickEvent")} testId="jury-events-picker">
        <Select value="" onChange={(e) => e.target.value && setPicked([...picked, Number(e.target.value)])} testId="jury-pick">
          <option value="">{t("jury.pickEventNone")}</option>
          {rest.map((e) => (
            <option key={e.id} value={e.id}>
              {[e.series, e.title, eventDates(e)].filter(Boolean).join(" · ")}
              {e.published ? "" : ` (${t("jury.draft")})`}
            </option>
          ))}
        </Select>
      </Field>
      <JudgeTable testId="jury-season" events={shown} ticking onDrop={(id) => setPicked(picked.filter((p) => p !== id), id)} />
    </Section>
  );
}
