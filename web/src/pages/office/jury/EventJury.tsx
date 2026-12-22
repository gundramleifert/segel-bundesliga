import { Button } from "@heroui/react";
import { keepPreviousData } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { useApproveJudge, useInviteJudges, useListJudges, useTakeJudgeOff } from "../../../api/generated/sbl";
import { JuryFilterState, JuryState, type JudgeOut, type JuryEventOut } from "../../../api/generated/model";
import { WHOLE_LIST, errorText } from "../../../api/useApi";
import { AddDialog } from "../../../components/AddDialog";
import { Badge, ErrorMessage, Loading, TwoLine } from "../../../components/Blocks";
import { Field } from "../../../components/Form";
import { INPUT_CLASS } from "../../../lib/admin";
import { useDebounced } from "../../../lib/useDebounced";
import { JURY_ORDER, JURY_TONE, useJuryRefresh } from "../../../lib/jury";

/** Stories JU-3…JU-5, #91: **one event's jury**, open in its row of the jury office's
 *  *Events* — what `SquadPanel` is to a club's team. Everyone asked for the event, grouped
 *  by their state there — *approved*, *available* (said yes, waits for a decision),
 *  *asked* (no answer yet), *declined* — each with what that state allows: *Approve*, or
 *  *Take off* once approved (JU-5).
 *
 *  *＋ Judge* adds from the pool those not asked for this event yet — and adding is
 *  **asking** (`POST /api/jury/invitations`, one mail with the note): the judge stands
 *  under *asked* until they answer (JU-4), and is the event's jury only once approved. A
 *  judge agreed with on the phone is asked and approved at once.
 *
 *  The list is the pool's (`GET /api/jury/judges`, narrowed to `asked` here) — the same
 *  sets the Season's column and the messages use. */
export function EventJury({ event }: { event: JuryEventOut }) {
  const { t } = useTranslation("space");
  const refresh = useJuryRefresh();
  const jury = useListJudges({ events: String(event.id), event: `${event.id}:${JuryFilterState.asked}`, limit: WHOLE_LIST });
  const approve = useApproveJudge({ mutation: { onSuccess: refresh } });
  const takeOff = useTakeJudgeOff({ mutation: { onSuccess: refresh } });
  const busy = approve.isPending || takeOff.isPending;
  const failed = approve.error ?? takeOff.error;

  const judges = jury.data?.items ?? [];
  const stateOf = (judge: JudgeOut) => judge.states[String(event.id)];
  const groups = JURY_ORDER.map((state) => ({ state, judges: judges.filter((j) => stateOf(j) === state) })).filter((g) => g.judges.length);

  return (
    <div
      className="grid grid-cols-[minmax(0,1fr)] gap-4 rounded-lg border border-separator bg-surface-secondary p-4"
      data-testid={`jury-event-${event.id}-jury`}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="font-medium">{t("jury.eventJuryTitle", { event: event.title })}</h3>
          <p className="text-sm text-muted">{t("jury.eventJuryHint")}</p>
        </div>
        <AddDialog label={t("jury.addJudge")} title={t("jury.askTitle", { event: event.title })} testId="jury-ask">
          {() => <AskJudge eventId={event.id} />}
        </AddDialog>
      </div>
      {jury.error && <ErrorMessage text={errorText(jury.error)} testId="jury-event-jury-error" />}
      {jury.isPending ? (
        <Loading testId="jury-event-jury-loading" />
      ) : groups.length ? (
        groups.map(({ state, judges: inState }) => (
          <div key={state} data-testid={`jury-group-${state}`}>
            <h4 className="mb-1 text-sm font-medium">{t(`jury.groups.${state}`, { count: inState.length })}</h4>
            <ul className="divide-y divide-separator text-sm">
              {inState.map((judge) => {
                const cellId = `jury-${event.id}-${judge.user_id}`;
                const pair = { eventId: event.id, userId: judge.user_id };
                return (
                  <li key={judge.user_id} className="flex flex-wrap items-center gap-3 py-1.5" data-testid={`jury-member-${judge.user_id}`}>
                    <TwoLine primary={judge.name} detail={judge.email} />
                    <span className="flex flex-wrap gap-1">
                      {judge.licences.map((l) => (
                        <Badge key={l} tone="neutral">
                          {t(`jury.licences.${l}`)}
                        </Badge>
                      ))}
                    </span>
                    <span className="ml-auto inline-flex flex-wrap items-center gap-2">
                      <Badge tone={JURY_TONE[state]} testId={`${cellId}-state`}>
                        {t(`jury.states.${state}`)}
                      </Badge>
                      {state === JuryState.approved ? (
                        <Button size="sm" variant="ghost" isDisabled={busy} onPress={() => takeOff.mutate(pair)} data-testid={`${cellId}-off`}>
                          {t("jury.takeOff")}
                        </Button>
                      ) : (
                        <Button size="sm" variant="secondary" isDisabled={busy} onPress={() => approve.mutate(pair)} data-testid={`${cellId}-approve`}>
                          {t("jury.approve")}
                        </Button>
                      )}
                    </span>
                  </li>
                );
              })}
            </ul>
          </div>
        ))
      ) : (
        <p className="text-sm text-muted" data-testid={`jury-event-${event.id}-nobody`}>
          {t("jury.eventJuryEmpty")}
        </p>
      )}
      {failed && <ErrorMessage text={errorText(failed)} testId="jury-action-error" />}
    </div>
  );
}

/** *＋ Judge* on an event: the pool's judges not asked for it yet, searched on the server;
 *  *Ask* sends the request with the note — the judge then stands under *asked*. */
function AskJudge({ eventId }: { eventId: number }) {
  const { t } = useTranslation("space");
  const refresh = useJuryRefresh();
  const [q, setQ] = useState("");
  const [note, setNote] = useState("");
  const search = useDebounced(q.trim()) || undefined;
  const found = useListJudges(
    { q: search, events: String(eventId), event: `${eventId}:!${JuryFilterState.asked}`, limit: 8 },
    { query: { placeholderData: keepPreviousData } },
  );
  const invite = useInviteJudges({ mutation: { onSuccess: refresh } });
  const rows = found.data?.items ?? [];
  return (
    <div className="flex flex-col gap-3">
      <Field label={t("jury.askSearch")}>
        <input className={INPUT_CLASS} value={q} onChange={(e) => setQ(e.target.value)} data-testid="jury-ask-search" />
      </Field>
      <Field label={t("jury.note")}>
        <textarea className={INPUT_CLASS} rows={2} value={note} onChange={(e) => setNote(e.target.value)} data-testid="jury-ask-note" />
      </Field>
      <ul className="flex flex-col gap-2 text-sm" data-testid="jury-ask-list">
        {rows.map((judge) => (
          <li key={judge.user_id} className="flex flex-wrap items-center gap-3" data-testid={`jury-ask-row-${judge.user_id}`}>
            <span className="min-w-0 flex-1">
              {judge.name}
              <span className="block text-xs text-muted">
                {[judge.email, ...judge.licences.map((l) => t(`jury.licences.${l}`))].join(" · ")}
              </span>
            </span>
            <Button
              size="sm"
              isDisabled={invite.isPending}
              onPress={() => invite.mutate({ data: { event_ids: [eventId], user_ids: [judge.user_id], note: note.trim() || null } })}
              data-testid={`jury-ask-${judge.user_id}`}
            >
              {t("jury.ask")}
            </Button>
          </li>
        ))}
        {found.data && !rows.length && <li className="text-muted">{t("jury.askNobody")}</li>}
      </ul>
      {invite.error && <ErrorMessage text={errorText(invite.error)} testId="jury-ask-error" />}
    </div>
  );
}
