import { Button } from "@heroui/react";
import { keepPreviousData } from "@tanstack/react-query";
import { createColumnHelper } from "@tanstack/react-table";
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import {
  useAddJudge,
  useApproveJudge,
  useInviteJudges,
  useListJudges,
  useListJuryCandidates,
  useMessageJudges,
  useRemoveJudge,
  useTakeJudgeOff,
} from "../../../api/generated/sbl";
import { JudgeLicence, JuryState, type JudgeOut, type JuryEventOut } from "../../../api/generated/model";
import { errorText, useInvalidate } from "../../../api/useApi";
import { Badge, ErrorMessage } from "../../../components/Blocks";
import { ConfirmButton } from "../../../components/ConfirmButton";
import { DataTable } from "../../../components/DataTable";
import { Field, Message, Section } from "../../../components/Form";
import { INPUT_CLASS } from "../../../lib/admin";
import { JURY_TONE, atKey, useJuryRefresh } from "../../../lib/jury";
import { useListParams } from "../../../lib/listParams";
import { TABLE_FEATURES } from "../../../lib/table";
import { sectionPath } from "../../../lib/workspace";

/** The filter choices of an event's column (Story JU-3): a state, or `!` and a state. */
const EVENT_FILTERS = ["approved", "!approved", "available", "invited", "declined", "asked", "!asked"] as const;

const column = createColumnHelper<typeof TABLE_FEATURES, JudgeOut>();

/** Stories JU-1, JU-3, JU-5: the pool of judges as the site's one table (A-13), searched,
 *  sorted, paged and filtered on the server. The jury office's *Pool*, *Season* and an
 *  event's *Staffing* are this one table with different columns (#91):
 *
 *  - `events` — each a column with the judge's state there, a filter in its header, and
 *    approving or taking off in its cell (JU-5); with `onDrop` (*Season*) its header
 *    leads to the event's *Staffing* and a × takes the column away;
 *  - `ticking` — a tick per judge, and below the table what is done with the ticked:
 *    asked for the events shown (JU-3), or written to;
 *  - `removing` — *Remove from pool* per judge (JU-1).
 *
 *  `testId` names the table and its rows; a cell is `jury-<event>-<user>-…` in every
 *  place. */
export function JudgeTable({
  testId,
  events,
  ticking = false,
  removing = false,
  onDrop,
}: {
  testId: string;
  events: readonly JuryEventOut[];
  ticking?: boolean;
  removing?: boolean;
  onDrop?: (eventId: number) => void;
}) {
  const { t } = useTranslation("space");
  const list = useListParams();
  const refresh = useJuryRefresh();
  const ids = events.map((e) => e.id);
  const eventFilter = ids
    .filter((id) => list.filter(atKey(id)))
    .map((id) => `${id}:${list.filter(atKey(id))}`)
    .join(",");

  const pool = useListJudges(
    {
      ...list.request,
      q: list.q || undefined,
      sort: list.sort ?? undefined,
      licence: (list.filter("licence") as JudgeLicence) || undefined,
      events: ids.join(",") || undefined,
      event: eventFilter || undefined,
    },
    { query: { placeholderData: keepPreviousData } },
  );

  const [ticked, setTicked] = useState<Set<number>>(new Set());
  const tick = (id: number) =>
    setTicked((now) => {
      const next = new Set(now);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  const approve = useApproveJudge({ mutation: { onSuccess: refresh } });
  const takeOff = useTakeJudgeOff({ mutation: { onSuccess: refresh } });
  const remove = useRemoveJudge({ mutation: { onSuccess: refresh } });
  const busy = approve.isPending || takeOff.isPending || remove.isPending;
  const failed = approve.error ?? takeOff.error ?? remove.error;

  const rows = pool.data?.items ?? [];
  const columns = useMemo(
    () =>
      column.columns([
        ...(ticking
          ? [
              column.display({
                id: "tick",
                header: () => (
                  <input
                    type="checkbox"
                    aria-label={t("jury.tickAll")}
                    checked={rows.length > 0 && rows.every((r) => ticked.has(r.user_id))}
                    onChange={(e) => setTicked(e.target.checked ? new Set(rows.map((r) => r.user_id)) : new Set())}
                    data-testid="jury-tick-all"
                  />
                ),
                cell: ({ row }) => (
                  <input
                    type="checkbox"
                    aria-label={row.original.name}
                    checked={ticked.has(row.original.user_id)}
                    onChange={() => tick(row.original.user_id)}
                    data-testid={`jury-tick-${row.original.user_id}`}
                  />
                ),
              }),
            ]
          : []),
        column.accessor("name", {
          id: "display_name",
          header: t("jury.name"),
          enableSorting: true,
          cell: ({ row }) => (
            <span>
              <span className="font-medium">{row.original.name}</span>
              <span className="block text-xs text-muted">{row.original.email}</span>
            </span>
          ),
        }),
        column.accessor("licences", {
          header: t("jury.licencesTitle"),
          enableSorting: false,
          meta: {
            filters: [
              {
                param: "licence",
                label: t("jury.licencesTitle"),
                options: Object.values(JudgeLicence).map((l) => ({ value: l, label: t(`jury.licences.${l}`) })),
              },
            ],
          },
          cell: ({ row }) => (
            <span className="flex flex-wrap gap-1">
              {row.original.licences.map((l) => (
                <Badge key={l} tone="neutral">
                  {t(`jury.licences.${l}`)}
                </Badge>
              ))}
            </span>
          ),
        }),
        ...events.map((event) =>
          column.display({
            id: `event_${event.id}`,
            header: () =>
              onDrop ? (
                <span className="inline-flex items-center gap-1">
                  <Link
                    to={sectionPath({ kind: "jury-event", id: event.id })}
                    className="underline-offset-2 hover:underline"
                    data-testid={`jury-open-${event.id}`}
                  >
                    {event.title}
                  </Link>
                  <button
                    type="button"
                    className="text-muted hover:text-foreground"
                    aria-label={t("jury.dropEvent", { event: event.title })}
                    onClick={() => onDrop(event.id)}
                    data-testid={`jury-drop-${event.id}`}
                  >
                    ×
                  </button>
                </span>
              ) : (
                event.title
              ),
            meta: {
              filters: [
                {
                  param: atKey(event.id),
                  label: event.title,
                  options: EVENT_FILTERS.map((value) => ({ value, label: t(`jury.filters.${value}`) })),
                },
              ],
            },
            cell: ({ row }) => {
              const state = row.original.states[String(event.id)];
              const cellId = `jury-${event.id}-${row.original.user_id}`;
              const pair = { eventId: event.id, userId: row.original.user_id };
              return (
                <span className="inline-flex flex-wrap items-center gap-1">
                  {state ? (
                    <Badge tone={JURY_TONE[state]} testId={`${cellId}-state`}>
                      {t(`jury.states.${state}`)}
                    </Badge>
                  ) : (
                    <span className="text-faint" data-testid={`${cellId}-state`}>
                      —
                    </span>
                  )}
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
              );
            },
          }),
        ),
        ...(removing
          ? [
              column.display({
                id: "remove",
                header: "",
                cell: ({ row }) => (
                  <ConfirmButton
                    size="sm"
                    label={t("jury.remove")}
                    prompt={t("jury.removeConfirm")}
                    confirmLabel={t("jury.remove")}
                    cancelLabel={t("jury.cancel")}
                    busy={busy}
                    onConfirm={() => remove.mutate({ userId: row.original.user_id })}
                    testId={`jury-remove-${row.original.user_id}`}
                  />
                ),
              }),
            ]
          : []),
      ]),
    // The event columns and the ticks are part of what is drawn.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [t, ids.join(","), rows, ticked, busy, ticking, removing, Boolean(onDrop)],
  );

  return (
    <>
      {pool.error && <ErrorMessage text={errorText(pool.error)} testId={`${testId}-error`} />}
      <DataTable
        columns={columns}
        page={pool.data ?? null}
        params={list}
        testId={testId}
        empty={t("jury.poolEmpty")}
        search={t("jury.search")}
        rowTestId={(judge) => judge.user_id}
      />
      {failed && <ErrorMessage text={errorText(failed)} testId="jury-action-error" />}
      {ticking && ticked.size > 0 && <Ticked userIds={[...ticked]} events={events} onDone={refresh} />}
    </>
  );
}

/** What is done with the judges ticked: asked for the events shown (one mail each,
 *  naming every event newly asked), or written to (JU-3). */
function Ticked({ userIds, events, onDone }: { userIds: number[]; events: readonly JuryEventOut[]; onDone: () => void }) {
  const { t } = useTranslation("space");
  const [note, setNote] = useState("");
  const [subject, setSubject] = useState("");
  const [text, setText] = useState("");
  const invite = useInviteJudges({ mutation: { onSuccess: onDone } });
  const message = useMessageJudges({
    mutation: {
      onSuccess: () => {
        setSubject("");
        setText("");
      },
    },
  });
  return (
    <Section title={t("jury.tickedTitle", { count: userIds.length })} testId="jury-ticked">
      <Field label={t("jury.note")}>
        <textarea className={INPUT_CLASS} rows={2} value={note} onChange={(e) => setNote(e.target.value)} data-testid="jury-note" />
      </Field>
      <div>
        <Button
          size="sm"
          isDisabled={!events.length || invite.isPending}
          onPress={() => invite.mutate({ data: { event_ids: events.map((e) => e.id), user_ids: userIds, note: note || null } })}
          data-testid="jury-invite"
        >
          {events.length ? t("jury.invite", { count: events.length }) : t("jury.inviteNoEvent")}
        </Button>
      </div>
      <Message
        success={invite.data ? t("jury.invited", { ...invite.data }) : null}
        error={invite.error ? errorText(invite.error) : null}
        testId="jury-invite"
      />
      <Field label={t("jury.subject")}>
        <input className={INPUT_CLASS} value={subject} onChange={(e) => setSubject(e.target.value)} data-testid="jury-subject" />
      </Field>
      <Field label={t("jury.text")}>
        <textarea className={INPUT_CLASS} rows={4} value={text} onChange={(e) => setText(e.target.value)} data-testid="jury-text" />
      </Field>
      <div>
        <Button
          size="sm"
          variant="secondary"
          isDisabled={!subject.trim() || !text.trim() || message.isPending}
          onPress={() => message.mutate({ data: { user_ids: userIds, subject, text } })}
          data-testid="jury-message"
        >
          {t("jury.send")}
        </Button>
      </div>
      <Message
        success={message.data ? t("jury.sent", { ...message.data }) : null}
        error={message.error ? errorText(message.error) : null}
        testId="jury-message"
      />
    </Section>
  );
}

/** Finding an account to put in the pool (JU-1) — searched on the server. */
export function Candidates() {
  const { t } = useTranslation("space");
  const invalidate = useInvalidate();
  const refresh = useJuryRefresh();
  const [q, setQ] = useState("");
  const found = useListJuryCandidates({ q: q || undefined, limit: 8 }, { query: { enabled: q.length >= 2 } });
  const add = useAddJudge({
    mutation: {
      onSuccess: () => {
        refresh();
        invalidate("/api/jury/candidates");
      },
    },
  });
  return (
    <div className="flex flex-col gap-3">
      <Field label={t("jury.candidateSearch")}>
        <input className={INPUT_CLASS} value={q} onChange={(e) => setQ(e.target.value)} data-testid="jury-candidate-search" />
      </Field>
      {q.length >= 2 && (
        <ul className="flex flex-col gap-2 text-sm" data-testid="jury-candidates">
          {(found.data?.items ?? []).map((c) => (
            <li key={c.user_id} className="flex flex-wrap items-center gap-3" data-testid={`jury-candidate-${c.user_id}`}>
              <span className="min-w-0 flex-1">
                {c.name}
                <span className="block text-xs text-muted">{c.email}</span>
              </span>
              <Button
                size="sm"
                isDisabled={add.isPending}
                onPress={() => add.mutate({ data: { user_id: c.user_id } })}
                data-testid={`jury-candidate-add-${c.user_id}`}
              >
                {t("jury.add")}
              </Button>
            </li>
          ))}
          {found.data && !found.data.items.length && <li className="text-muted">{t("jury.noCandidates")}</li>}
        </ul>
      )}
      {add.error && <ErrorMessage text={errorText(add.error)} testId="jury-add-error" />}
    </div>
  );
}
