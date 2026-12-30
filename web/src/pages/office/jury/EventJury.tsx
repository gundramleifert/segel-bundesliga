import { Button } from "@heroui/react";
import { keepPreviousData } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import {
  useApproveJudge,
  useCountEventRecipients,
  useInviteJudges,
  useListJudges,
  useMessageEventJury,
  useTakeJudgeOff,
  useWithdrawRequest,
} from "../../../api/generated/sbl";
import { JuryFilterState, JuryState, type JudgeOut, type JuryEventOut } from "../../../api/generated/model";
import { WHOLE_LIST, errorText } from "../../../api/useApi";
import { Badge, ErrorMessage, Loading } from "../../../components/Blocks";
import { ConfirmDialog } from "../../../components/ConfirmDialog";
import { Field, Message, Section } from "../../../components/Form";
import { BackLink } from "../../../components/RowLink";
import { TransferList } from "../../../components/TransferList";
import { INPUT_CLASS } from "../../../lib/admin";
import { eventDates } from "../../../lib/format";
import { JURY_ORDER, JURY_TONE, staffingOf, useJuryRefresh } from "../../../lib/jury";
import { useDebounced } from "../../../lib/useDebounced";
import { sectionPath } from "../../../lib/workspace";

/** How many of the pool's judges not asked yet the left pane shows; more are found by
 *  typing (the pane says how many). */
const PICKER_PAGE = 20;

/** Stories JU-3…JU-6, #91: **one event of the jury office**, a page of its own inside
 *  *Events* (`/me/jury/events/<id>`, decided 2026-12-23 — it opened in place before, a
 *  card inside a card). Flat: its name and staffing, then *Jury*, then *Write to the
 *  jury*, each a section of the page.
 *
 *  An event over is no longer one of *Events* (`event` absent): its page holds the
 *  writing alone (JU-6, a thank-you, the claims). */
export function JuryEventPage({ eventId, event }: { eventId: number; event: JuryEventOut | null }) {
  const { t } = useTranslation("space");
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6" data-testid={`jury-event-${eventId}`}>
      <BackLink to={sectionPath({ kind: "jury" }, "events")} label={t("jury.backToEvents")} testId="jury-event-back" />
      {event ? (
        <>
          <header className="flex flex-col gap-1">
            <h2 className="text-xl font-semibold" data-testid="jury-event-title">
              {event.title}
              {event.series && <span className="ml-2 text-base font-normal text-muted">{event.series}</span>}
            </h2>
            <p className="text-sm text-muted">
              {eventDates(event)}
              {event.published ? "" : ` (${t("jury.draft")})`}
            </p>
            <p className="text-sm text-muted" data-testid={`jury-event-${eventId}-staffing`}>
              {t("jury.staffingLine", staffingOf(event))}
            </p>
          </header>
          <EventJury eventId={eventId} title={event.title} />
        </>
      ) : (
        <p className="text-sm text-muted" data-testid="jury-event-over">
          {t("jury.eventNotListed")}
        </p>
      )}
      <Messages eventId={eventId} />
    </div>
  );
}

type Row = JudgeOut & { id: number };
const asRow = (judge: JudgeOut): Row => ({ ...judge, id: judge.user_id });

/** The event's jury as a club's squad is picked (`SquadPanel`, the same `TransferList`):
 *  on the left the pool's judges **not asked** for it yet, searched on the server, each
 *  with their licences; on the right **everyone asked**, each with their state —
 *  *approved*, *available* (said yes, waits for a decision), *asked* (no answer yet),
 *  *declined* — and what that state allows: *Approve*, or *Take off* once approved (JU-5).
 *
 *  **Moving a judge right is asking them** (`POST /api/jury/invitations`, one mail with
 *  the note above): they stand as *asked* until they answer (JU-4), and are the event's
 *  jury only once approved. Moving back **withdraws** the request (asked, available or
 *  declined — `DELETE …/requests/{user_id}`, no mail), or takes an approved judge off;
 *  both ask first in a dialog naming the judge and the event, from the × as from
 *  *Take off*. */
function EventJury({ eventId, title }: { eventId: number; title: string }) {
  const { t } = useTranslation("space");
  const refresh = useJuryRefresh();
  const [search, setSearch] = useState("");
  const [note, setNote] = useState("");
  const q = useDebounced(search.trim()) || undefined;

  const jury = useListJudges({ events: String(eventId), event: `${eventId}:${JuryFilterState.asked}`, limit: WHOLE_LIST });
  const found = useListJudges(
    { q, events: String(eventId), event: `${eventId}:!${JuryFilterState.asked}`, limit: PICKER_PAGE },
    { query: { placeholderData: keepPreviousData } },
  );
  const invite = useInviteJudges({ mutation: { onSuccess: refresh } });
  const approve = useApproveJudge({ mutation: { onSuccess: refresh } });
  const takeOff = useTakeJudgeOff({ mutation: { onSuccess: refresh } });
  const withdraw = useWithdrawRequest({ mutation: { onSuccess: refresh } });
  const busy = invite.isPending || approve.isPending || takeOff.isPending || withdraw.isPending;
  const failed = invite.error ?? approve.error ?? takeOff.error ?? withdraw.error;
  // Who is about to leave the right side — taken off, or their request withdrawn.
  const [leaving, setLeaving] = useState<JudgeOut | null>(null);
  const leavingApproved = leaving !== null && leaving.states[String(eventId)] === JuryState.approved;
  const confirmLeaving = () => {
    if (!leaving) return;
    const pair = { eventId, userId: leaving.user_id };
    const done = { onSettled: () => setLeaving(null) };
    if (leavingApproved) takeOff.mutate(pair, done);
    else withdraw.mutate(pair, done);
  };

  const stateOf = (judge: JudgeOut) => judge.states[String(eventId)];
  const rank = (judge: JudgeOut) => {
    const state = stateOf(judge);
    return state ? JURY_ORDER.indexOf(state) : JURY_ORDER.length;
  };
  const selected = (jury.data?.items ?? []).map(asRow).sort((a, b) => rank(a) - rank(b) || a.name.localeCompare(b.name));
  const asked = new Set(selected.map((j) => j.id));
  // The pool's answer may trail a request just sent by a moment: never both sides.
  const available = (found.data?.items ?? []).map(asRow).filter((j) => !asked.has(j.id));
  const more = Math.max(0, (found.data?.total ?? 0) - (found.data?.items.length ?? 0));
  const licences = (judge: JudgeOut) =>
    judge.licences.length ? judge.licences.map((l) => t(`jury.licences.${l}`)).join(" · ") : t("jury.noLicence");

  return (
    <Section title={t("jury.eventJuryTitle")} testId={`jury-event-${eventId}-jury`}>
      <p className="text-sm text-muted">{t("jury.eventJuryHint")}</p>
      <Field label={t("jury.note")}>
        <textarea className={INPUT_CLASS} rows={2} value={note} onChange={(e) => setNote(e.target.value)} data-testid="jury-ask-note" />
      </Field>
      {jury.error && <ErrorMessage text={errorText(jury.error)} testId="jury-event-jury-error" />}
      {jury.isPending ? (
        <Loading testId="jury-event-jury-loading" />
      ) : (
        <TransferList
          testId="jury-picker"
          available={available}
          selected={selected}
          label={(judge) => judge.name}
          detail={licences}
          selectedDetail={licences}
          filterValue={search}
          onFilterChange={setSearch}
          filterPlaceholder={t("jury.askSearch")}
          availableLoading={found.isPending}
          more={more}
          onSelect={(judge) =>
            invite.mutate({ data: { event_ids: [eventId], user_ids: [judge.user_id], note: note.trim() || null } })
          }
          onDeselect={setLeaving}
          selectedExtra={(judge) => {
            const state = stateOf(judge);
            const cellId = `jury-${eventId}-${judge.user_id}`;
            const pair = { eventId, userId: judge.user_id };
            return (
              <span className="inline-flex shrink-0 flex-wrap items-center justify-end gap-1">
                {state && (
                  <Badge tone={JURY_TONE[state]} testId={`${cellId}-state`}>
                    {t(`jury.states.${state}`)}
                  </Badge>
                )}
                {state === JuryState.approved ? (
                  <Button size="sm" variant="ghost" isDisabled={busy} onPress={() => setLeaving(judge)} data-testid={`${cellId}-off`}>
                    {t("jury.takeOff")}
                  </Button>
                ) : (
                  <Button size="sm" variant="secondary" isDisabled={busy} onPress={() => approve.mutate(pair)} data-testid={`${cellId}-approve`}>
                    {t("jury.approve")}
                  </Button>
                )}
              </span>
            );
          }}
        />
      )}
      {failed && <ErrorMessage text={errorText(failed)} testId="jury-action-error" />}
      <ConfirmDialog
        question={
          leaving === null
            ? null
            : t(leavingApproved ? "jury.takeOffQuestion" : "jury.withdrawQuestion", { judge: leaving.name, event: title })
        }
        consequence={t(leavingApproved ? "jury.takeOffConsequence" : "jury.withdrawConsequence")}
        confirmLabel={t(leavingApproved ? "jury.takeOff" : "jury.withdraw")}
        cancelLabel={t("jury.cancel")}
        onConfirm={confirmLeaving}
        onCancel={() => setLeaving(null)}
        busy={takeOff.isPending || withdraw.isPending}
        testId="jury-leave"
      />
    </Section>
  );
}

/** Up to this many recipients are all named; from one more on, the first `FOLDED` and
 *  "+ N more" — never "+ 1 more" (the owner, 2026-12-23). */
const ALL_NAMED = 4;
const FOLDED = 3;

/** Whom a message reaches (JU-6), in one line: "To 3 judges: A, B, C" — one must know
 *  whom one writes to. Beyond `ALL_NAMED`, the rest unfolds in place and folds again. */
function Recipients({ people }: { people: readonly { user_id: number; name: string }[] | null }) {
  const { t } = useTranslation("space");
  const [unfolded, setUnfolded] = useState(false);
  if (people === null) return <p className="text-sm text-muted" data-testid="jury-messages-count">…</p>;
  if (!people.length) {
    return (
      <p className="text-sm text-muted" data-testid="jury-messages-count">
        {t("jury.eventJuryNobody")}
      </p>
    );
  }
  const folds = people.length > ALL_NAMED;
  const shown = folds && !unfolded ? people.slice(0, FOLDED) : people;
  return (
    <p className="text-sm text-muted" data-testid="jury-messages-count">
      {t("jury.eventJuryReaches", { recipients: people.length })}{" "}
      <span className="text-foreground" data-testid="jury-messages-recipients">
        {shown.map((p) => p.name).join(", ")}
      </span>
      {folds && (
        <>
          {" "}
          <button
            type="button"
            className="underline underline-offset-2 hover:text-foreground"
            aria-expanded={unfolded}
            onClick={() => setUnfolded((now) => !now)}
            data-testid="jury-messages-more"
          >
            {unfolded ? t("jury.recipientsFewer") : t("jury.recipientsMore", { count: people.length - FOLDED })}
          </button>
        </>
      )}
    </p>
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
    <Section title={t("jury.messagesTitle")} testId="jury-messages-section">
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
      {states.length > 0 && <Recipients people={count.data?.people ?? null} />}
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
