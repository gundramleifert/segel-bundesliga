import { Button } from "@heroui/react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, Navigate, useLocation, useParams } from "react-router-dom";

import { useCountEventRecipients, useListJuryEvents, useMessageEventJury } from "../../../api/generated/sbl";
import { JuryFilterState, type JuryEventOut } from "../../../api/generated/model";
import { WHOLE_LIST, errorText, useAccount } from "../../../api/useApi";
import { AddDialog } from "../../../components/AddDialog";
import { ErrorMessage, Loading, PageHeader } from "../../../components/Blocks";
import { Field, Message, Section } from "../../../components/Form";
import { Select } from "../../../components/Select";
import { INPUT_CLASS } from "../../../lib/admin";
import { eventDates } from "../../../lib/format";
import { useListParams } from "../../../lib/listParams";
import { sectionPath, sectionsFor } from "../../../lib/workspace";
import { useMySpace } from "../../me/shared";
import { WorkspaceFrame, type WorkspaceSection } from "../../me/Workspace";
import { atKey } from "../../../lib/jury";
import { Candidates, JudgeTable } from "./JudgeTable";

/** Stories JU-1…JU-6, issue #91: **the jury office** — the jury organizer's context of the
 *  workspace, beside the league office: `/me/jury` its *Overview* (what waits, the events
 *  to staff with their staffing), `/me/jury/pool` the judges, `/me/jury/season` the pool
 *  with events picked as columns; and each event its own place inside it,
 *  `/me/jury/event/<id>/staffing` and `…/messages`.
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

/** Every event not over, the next first, each with its staffing — the overview's list,
 *  the season's picker and each event's name (JU-3). */
function useJuryEvents(enabled = true) {
  const events = useListJuryEvents({ limit: WHOLE_LIST }, { query: { enabled } });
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

/** `/me/jury/event/:id/:section?` — one event in the jury office: its *Staffing* and its
 *  *Messages*. An event over is no longer listed (JU-3) but may still be written to
 *  (JU-6), so its address still opens; its name is then its number. */
export function JuryEventPage() {
  const { t } = useTranslation("space");
  const params = useParams();
  const id = Number(params.id);
  const office = useJuryOffice();
  const { events, loading } = useJuryEvents(office.has);
  if (office.waiting || (office.has && loading)) return <Loading testId="jury-loading" />;
  if (!office.account) return <Navigate to="/account" replace />;
  if (!office.has || !Number.isInteger(id)) return <NotFound />;
  const event = events.find((e) => e.id === id);

  const sections: WorkspaceSection[] = [
    { key: "staffing", render: () => <Staffing event={event} /> },
    { key: "messages", render: () => <Messages eventId={id} /> },
  ];
  return (
    <WorkspaceFrame
      current={{ kind: "jury-event", id }}
      name={event?.title ?? `#${id}`}
      parent={{ label: t("workspace.kinds.jury"), to: sectionPath({ kind: "jury" }) }}
      relations={office.site}
      needs={[]}
      sections={sections}
      active={params.section}
    />
  );
}

/** *Office › Jury* before #91: its table is the jury office's *Season*, its picked
 *  events and filters kept. */
export function JuryRedirect() {
  const { search } = useLocation();
  return <Navigate to={`${sectionPath({ kind: "jury" }, "season")}${search}`} replace />;
}

const staffingOf = (e: JuryEventOut) => ({ invited: 0, available: 0, declined: 0, approved: 0, ...e.staffing });

/** *Overview*: what waits for the organizer — judges who can, waiting for a decision;
 *  requests not answered; events nobody is approved for — each leading to the event's
 *  *Staffing* filtered to them; then every event to staff with its counts. Computed from
 *  the counts on each event, nothing stored. */
function Overview() {
  const { t } = useTranslation("space");
  const { events, error } = useJuryEvents();
  const staffing = (e: JuryEventOut) => sectionPath({ kind: "jury-event", id: e.id }, "staffing");
  const todos = events.flatMap((e) => {
    const s = staffingOf(e);
    const at = (state: string) => `${staffing(e)}?${atKey(e.id)}=${state}`;
    return [
      ...(s.available ? [{ key: `available-${e.id}`, to: at("available"), text: t("jury.todoAvailable", { event: e.title, count: s.available }) }] : []),
      ...(s.invited ? [{ key: `invited-${e.id}`, to: at("invited"), text: t("jury.todoUnanswered", { event: e.title, count: s.invited }) }] : []),
      ...(!s.approved ? [{ key: `nobody-${e.id}`, to: staffing(e), text: t("jury.todoNobody", { event: e.title }) }] : []),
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
      <Section title={t("jury.eventsTitle")} testId="jury-events">
        <p className="text-sm text-muted">{t("jury.eventsHint")}</p>
        {events.length ? (
          <ul className="flex flex-col divide-y divide-separator">
            {events.map((e) => (
              <li key={e.id} className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 py-2" data-testid={`jury-event-${e.id}`}>
                <span className="min-w-0">
                  <Link to={staffing(e)} className="font-medium underline-offset-2 hover:underline" data-testid={`jury-event-${e.id}-open`}>
                    {e.title}
                  </Link>
                  <span className="block text-xs text-muted">
                    {[e.series, eventDates(e)].filter(Boolean).join(" · ")}
                    {e.published ? "" : ` (${t("jury.draft")})`}
                  </span>
                </span>
                <span className="text-sm text-muted" data-testid={`jury-event-${e.id}-staffing`}>
                  {t("jury.staffingLine", staffingOf(e))}
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted">{t("jury.eventsEmpty")}</p>
        )}
      </Section>
    </div>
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

/** An event's *Staffing* (JU-3…JU-5): the pool with this event's column — filter by the
 *  state here, tick to ask, approve or take off in the cell. */
function Staffing({ event }: { event?: JuryEventOut }) {
  const { t } = useTranslation("space");
  if (!event) {
    return (
      <p className="text-sm text-muted" data-testid="jury-staffing-over">
        {t("jury.eventNotListed")}
      </p>
    );
  }
  return (
    <Section title={t("jury.eventLabel", { event: event.title })} testId="jury-staffing-section">
      <p className="text-sm text-muted">{t("jury.staffingHint")}</p>
      <p className="text-sm" data-testid="jury-staffing-counts">
        {t("jury.staffingLine", staffingOf(event))}
      </p>
      <JudgeTable testId="jury-staffing" events={[event]} ticking key={event.id} />
    </Section>
  );
}

/** An event's *Messages* (JU-6): to its judges by their state there — approved by
 *  default; the server counts them before and finds them when sent. */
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
    <Section title={t("workspace.sectionLabels.jury-event.messages")} testId="jury-messages-section">
      <p className="text-sm text-muted">{t("jury.messagesHint")}</p>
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
    </Section>
  );
}
