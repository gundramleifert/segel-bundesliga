import { Button } from "@heroui/react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, Navigate, useLocation, useParams, useSearchParams } from "react-router-dom";

import { useCountEventRecipients, useListJuryEvents, useMessageEventJury } from "../../../api/generated/sbl";
import { JuryFilterState, type JuryEventOut } from "../../../api/generated/model";
import { WHOLE_LIST, errorText, useAccount } from "../../../api/useApi";
import { AddDialog } from "../../../components/AddDialog";
import { Empty, ErrorMessage, Loading, PageHeader } from "../../../components/Blocks";
import { Field, Message, Section } from "../../../components/Form";
import { Select } from "../../../components/Select";
import { INPUT_CLASS } from "../../../lib/admin";
import { eventDates } from "../../../lib/format";
import { useListParams } from "../../../lib/listParams";
import { sectionPath, sectionsFor } from "../../../lib/workspace";
import { useMySpace } from "../../me/shared";
import { WorkspaceFrame, type WorkspaceSection } from "../../me/Workspace";
import { atKey, juryEventPath } from "../../../lib/jury";
import { EventJury } from "./EventJury";
import { Candidates, JudgeTable } from "./JudgeTable";

/** Stories JU-1…JU-6, issue #91: **the jury office** — the jury organizer's context of the
 *  workspace, beside the league office: `/me/jury` its *Overview* (what waits),
 *  `/me/jury/events` the events to staff — each a row opening in place with its jury and
 *  writing to it, as a club's teams open with their squads — `/me/jury/pool` the judges,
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
  return { account, waiting, site, has: sectionsFor("jury", site).length > 0 };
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

/** `/me/jury/:section?` — the jury office itself. */
export function JuryOfficePage() {
  const { t } = useTranslation("space");
  const { section } = useParams();
  const office = useJuryOffice();
  if (office.waiting) return <Loading testId="jury-loading" />;
  if (!office.account) return <Navigate to="/account" replace />;
  if (!office.has) return <NotFound />;

  const sections: WorkspaceSection[] = [
    { key: "overview", render: () => <Overview /> },
    { key: "events", render: () => <Events /> },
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

/** `/me/jury/event/:id/:section?` — an event's own pages before it opened in place (#91):
 *  its row in *Events*, open. */
export function JuryEventRedirect() {
  const { id } = useParams();
  return <Navigate to={Number.isInteger(Number(id)) ? juryEventPath(Number(id)) : sectionPath({ kind: "jury" }, "events")} replace />;
}

/** *Office › Jury* before #91: its table is the jury office's *Season*, its picked
 *  events and filters kept. */
export function JuryRedirect() {
  const { search } = useLocation();
  return <Navigate to={`${sectionPath({ kind: "jury" }, "season")}${search}`} replace />;
}

const staffingOf = (e: JuryEventOut) => ({ invited: 0, available: 0, declined: 0, approved: 0, ...e.staffing });

/** *Overview*: what waits for the organizer — judges who can, waiting for a decision;
 *  requests not answered; events nobody is approved for — each opening the event's row in
 *  *Events*. Computed from the counts on each event, nothing stored. */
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
 *  each with its staffing. A click opens the row in place (`?event=` keeps it open across
 *  a reload, a second click closes it), as a club's teams open with their squads: the
 *  event's jury by state, *＋ Judge* to ask one from the pool, and writing to them.
 *
 *  An event over is no longer listed, but may still be written to (JU-6): opened by its
 *  address, it stands alone below the list with its messages only. */
function Events() {
  const { t } = useTranslation("space");
  const { events, loading, error } = useJuryEvents();
  const [params, setParams] = useSearchParams();
  const open = Number(params.get("event")) || null;
  const toggle = (id: number) =>
    setParams((previous) => {
      const next = new URLSearchParams(previous);
      if (open === id) next.delete("event");
      else next.set("event", String(id));
      return next;
    });
  const over = open !== null && !loading && !events.some((e) => e.id === open) ? open : null;
  return (
    <section className="grid grid-cols-[minmax(0,1fr)] gap-3" data-testid="jury-events">
      <p className="text-sm text-muted">{t("jury.eventsHint")}</p>
      {error && <ErrorMessage text={errorText(error)} testId="jury-events-error" />}
      {loading ? (
        <Loading testId="jury-events-loading" />
      ) : events.length ? (
        <ul className="grid grid-cols-[minmax(0,1fr)] gap-3" data-testid="jury-events-list">
          {events.map((e) => {
            const isOpen = open === e.id;
            return (
              <li key={e.id} className="rounded-lg border border-separator bg-surface p-4" data-testid={`jury-event-${e.id}`}>
                <div className="flex flex-wrap items-center gap-3">
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-medium">
                      {e.title}
                      {e.series && <span className="ml-2 text-sm font-normal text-muted">{e.series}</span>}
                    </p>
                    <p className="text-sm text-muted">
                      {eventDates(e)}
                      {e.published ? "" : ` (${t("jury.draft")})`}
                    </p>
                    <p className="text-sm text-muted" data-testid={`jury-event-${e.id}-staffing`}>
                      {t("jury.staffingLine", staffingOf(e))}
                    </p>
                  </div>
                  <Button size="sm" variant={isOpen ? "outline" : "primary"} onPress={() => toggle(e.id)} data-testid={`jury-event-${e.id}-toggle`}>
                    {isOpen ? t("jury.closeEvent") : t("jury.openEvent")}
                  </Button>
                </div>
                {isOpen && (
                  <div className="mt-4 grid grid-cols-[minmax(0,1fr)] gap-4">
                    <EventJury event={e} />
                    <Messages eventId={e.id} />
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      ) : (
        <Empty testId="jury-events-empty">{t("jury.eventsEmpty")}</Empty>
      )}
      {over !== null && (
        <div className="grid grid-cols-[minmax(0,1fr)] gap-4 rounded-lg border border-separator bg-surface p-4" data-testid={`jury-event-${over}`}>
          <p className="text-sm text-muted" data-testid="jury-event-over">
            {t("jury.eventNotListed")}
          </p>
          <Messages eventId={over} />
        </div>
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

/** Writing to an event's judges (JU-6), below its jury: by their state there — approved
 *  by default; the server counts them before and finds them when sent. */
function Messages({ eventId }: { eventId: number }) {
  const { t } = useTranslation("space");
  const [states, setStates] = useState<JuryFilterState[]>([JuryFilterState.approved]);
  const [subject, setSubject] = useState("");
  const [text, setText] = useState("");
  const count = useCountEventRecipients(eventId, { states }, { query: { enabled: states.length > 0 } });
  const toggle = (state: JuryFilterState) =>
    setStates((now) => (now.includes(state) ? now.filter((s) => s !== state) : [...now, state]));
  const message = useMessageEventJury({
    mutation: {
      onSuccess: () => {
        setSubject("");
        setText("");
      },
    },
  });
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-4 rounded-lg border border-separator bg-surface-secondary p-4" data-testid="jury-messages-section">
      <div>
        <h3 className="font-medium">{t("jury.messagesTitle")}</h3>
        <p className="text-sm text-muted">{t("jury.messagesHint")}</p>
      </div>
      <fieldset className="flex flex-wrap gap-x-4 gap-y-2 text-sm" data-testid="jury-messages-states">
        <legend className="mb-1 font-medium">{t("jury.eventJuryStates")}</legend>
        {Object.values(JuryFilterState).map((state) => (
          <label key={state} className="inline-flex items-center gap-2">
            <input type="checkbox" checked={states.includes(state)} onChange={() => toggle(state)} data-testid={`jury-messages-state-${state}`} />
            {t(`jury.filters.${state}`)}
          </label>
        ))}
      </fieldset>
      <p className="text-sm text-muted" data-testid="jury-messages-count">
        {states.length === 0 ? t("jury.eventJuryNoState") : count.data ? t("jury.eventJuryReaches", { ...count.data }) : "…"}
      </p>
      <Field label={t("jury.subject")}>
        <input className={INPUT_CLASS} value={subject} onChange={(e) => setSubject(e.target.value)} data-testid="jury-messages-subject" />
      </Field>
      <Field label={t("jury.text")}>
        <textarea className={INPUT_CLASS} rows={4} value={text} onChange={(e) => setText(e.target.value)} data-testid="jury-messages-text" />
      </Field>
      <div>
        <Button
          size="sm"
          variant="secondary"
          isDisabled={!states.length || !subject.trim() || !text.trim() || message.isPending}
          onPress={() => message.mutate({ eventId, data: { states, subject, text } })}
          data-testid="jury-messages-send"
        >
          {t("jury.eventJurySend")}
        </Button>
      </div>
      <Message
        success={message.data ? t("jury.eventJurySent", { ...message.data }) : null}
        error={message.error ? errorText(message.error) : null}
        testId="jury-messages"
      />
    </div>
  );
}
