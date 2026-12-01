import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useTranslation } from "react-i18next";

import {
  getGetAdminRacesQueryKey,
  getGetEventQueryKey,
  useAbandonRace,
  useGetAdminRaces,
  useGetEvent,
  usePutRaceResult,
  useRecallRace,
  useSetRaceSignal,
  useStoreStartSequence,
  useStartEvent,
  useStartRace,
} from "../api/generated/sbl";
import {
  EventStatus,
  PreparatoryFlag,
  RaceSignal,
  RaceStatus,
  ResultCode,
  type AdminRace,
  type BoatOut,
  type EventSummary,
  type StandingRow,
} from "../api/types";
import { useAsync, useEventAccess, useInvalidate } from "../api/useApi";
import { useLive } from "../api/useLive";
import { ErrorMessage, LiveBadge, Loading, PageHeader } from "../components/Blocks";
import { FinishOrderPad, useFinishOrder } from "../components/FinishOrderPad";
import { Stack } from "../components/Layouts";
import { errorText } from "../lib/admin";
import { sectionPath } from "../lib/workspace";
import { clock, countdown, useAlignedNow } from "../lib/useNow";
import { playSequence } from "../lib/sequenceSound";
import {
  horn,
  hornMuted,
  hornReady,
  hornSounds,
  setHornMuted,
  silenceHorn,
  unlockHorn,
} from "../lib/horn";
import {
  MINUTE,
  type Lowering,
  apUpTime,
  toServer,
  phaseAt,
  warningTime,
  useStartSequence,
} from "../lib/startSequence";
import { boatColor } from "../lib/format";
import {
  OVER_EARLY_CODE,
  PREPARATORY_FLAGS,
  parseResultCode,
  resultComplete,
} from "../lib/results";
import { Select } from "../components/Select";

/** WL-3: the race committee's screen on the water — one race at a time, big targets.
 *
 * A page, not a Matchday tab: on a rocking boat it has to be full-screen and must not share
 * a screen with three tables. The results tab stays the *correction* screen. Everything on
 * this page is sized by the event — its boats, its flights — never by a league's numbers.
 *
 * The state machine is the server's (`services/race_state.py`); this page only offers the
 * transitions that apply to the race's status right now and reports refusals verbatim.
 * Taps on the finish pad stay on this device until "Finish" (mirrored to `localStorage`,
 * so a reload does not lose them), which is what keeps a mis-tap on the last boat from
 * ending the race by itself.
 */
export function RaceControl() {
  const { t } = useTranslation("racecontrol");
  const { id = "" } = useParams();
  const eventId = Number(id);
  // This event's race committee — directly, or through its series, host club or the
  // site (Story WL-3) — and nobody else's.
  const { record_results: allowed, loading: accountLoading } = useEventAccess(eventId);

  const detail = useAsync(useGetEvent(eventId));
  const races = useAsync(useGetAdminRaces(eventId, { query: { enabled: allowed } }));
  // Another device — the results tab ashore, a second phone — may change the same race.
  useLive(detail.data?.event.published ? `event:${eventId}` : null, [
    getGetEventQueryKey(eventId),
    getGetAdminRacesQueryKey(eventId),
  ]);

  // The sequence's sound outlives a remounted card on purpose — but not the page.
  useEffect(() => () => playSequence(null), []);

  // Which race is on screen, relative to the current one: −1 to correct the previous,
  // +1 to preview the next, nothing further.
  const [offset, setOffset] = useState(0);
  const [banner, setBanner] = useState<number | null>(null);

  if (accountLoading) return <Loading text={t("loading")} testId="race-control-loading" />;
  if (!allowed) return <ErrorMessage text={t("forbidden")} testId="race-control-forbidden" />;
  if (detail.loading || races.loading) {
    return <Loading text={t("loading")} testId="race-control-loading" />;
  }
  const error = detail.error ?? races.error;
  if (error) return <ErrorMessage text={error} testId="race-control-error" />;
  if (!detail.data || !races.data) return null;

  const { event, standings } = detail.data;
  const list = races.data.races;
  const boats = races.data.boats;

  if (event.status !== EventStatus.live) {
    return (
      <>
        <PageHeader title={t("title")} testId="race-control-header" />
        <EventGate event={event} eventId={eventId} />
      </>
    );
  }
  if (!list.length) {
    return (
      <>
        <PageHeader title={t("title")} testId="race-control-header" />
        <p className="text-muted" data-testid="race-control-no-races">
          {t("noRaces")}
        </p>
      </>
    );
  }

  // The current race is the server's answer (`current_sequence`, Story WL-3) — the one
  // running, else the first still open; the results tab marks the same race. With every
  // race done it is null, and the last one stays on screen.
  const current = races.data.current_sequence;
  const currentIndex = list.findIndex((r) => r.sequence === current);
  const allDone = currentIndex === -1;
  const base = allDone ? list.length - 1 : currentIndex;
  const index = Math.min(list.length - 1, Math.max(0, base + offset));
  const race = list[index];
  const done = list.filter((r) => r.status === RaceStatus.finished || r.status === RaceStatus.abandoned).length;

  return (
    <>
      <PageHeader title={t("title")} testId="race-control-header" />

      <Stack gap={4}>
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
          <div>
            <h2 className="text-2xl font-bold text-foreground" data-testid="race-control-heading">
              {t("raceHeading", { sequence: race.sequence })}
            </h2>
            <p className="text-sm text-muted">
              {t("flightOf", { flight: race.flight, total: event.flight_count })}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <NavButton
              label={t("previous")}
              disabled={index === 0 || offset <= -1}
              onClick={() => setOffset((o) => o - 1)}
              testId="race-control-prev"
            >
              ‹
            </NavButton>
            {offset !== 0 && (
              <button
                type="button"
                onClick={() => setOffset(0)}
                className="text-sm underline underline-offset-2"
                data-testid="race-control-back"
              >
                {t("backToCurrent")}
              </button>
            )}
            <NavButton
              label={t("next")}
              disabled={index === list.length - 1 || offset >= 1}
              onClick={() => setOffset((o) => o + 1)}
              testId="race-control-next"
            >
              ›
            </NavButton>
          </div>
        </div>

        {/* WL-1: progress through the day is visible at any time. */}
        <div data-testid="race-control-progress" className="space-y-1">
          <div className="flex items-center justify-between text-sm text-muted">
            <span>{t("progress", { done, total: list.length })}</span>
            <LiveBadge state={"live"} testId="race-control-live" />
          </div>
          <div className="h-2 w-full overflow-hidden rounded-full bg-default">
            <div
              className="h-full bg-accent transition-all"
              style={{ width: `${(done / list.length) * 100}%` }}
            />
          </div>
        </div>

        {banner !== null && (
          <p
            role="status"
            data-testid="race-control-banner"
            className="rounded-lg border border-success/50 bg-success-soft px-4 py-2 text-sm text-success-soft-foreground"
          >
            {t("finishedBanner", { sequence: banner })}
          </p>
        )}
        {allDone && offset === 0 && (
          <p className="text-muted" data-testid="race-control-all-done">
            {t("allDone")}
          </p>
        )}

        {/* Keyed on status and version too: after a transition the card re-mounts with the
            server's state instead of keeping the previous race's taps. */}
        <RaceCard
          key={`${race.id}-${race.status}-${race.version}`}
          eventId={eventId}
          race={race}
          boats={boats}
          standings={standings}
          onFinished={(sequence) => {
            setBanner(sequence);
            setOffset(0);
            window.setTimeout(() => setBanner(null), 4000);
          }}
        />
      </Stack>
    </>
  );
}

function NavButton({
  label,
  disabled,
  onClick,
  testId,
  children,
}: {
  label: string;
  disabled: boolean;
  onClick: () => void;
  testId: string;
  children: string;
}) {
  return (
    <button
      type="button"
      aria-label={label}
      disabled={disabled}
      onClick={onClick}
      data-testid={testId}
      className="flex size-12 items-center justify-center rounded-lg border border-border text-2xl disabled:opacity-30"
    >
      {children}
    </button>
  );
}

/** The event's own gate, reused: a planned event offers the one button that starts it, a
 *  closed one says so and points at the manage screen's reopen. No state of its own. */
function EventGate({ event, eventId }: { event: EventSummary; eventId: number }) {
  const { t } = useTranslation("racecontrol");
  const invalidate = useInvalidate();
  const start = useStartEvent({
    mutation: { onSuccess: () => invalidate(getGetEventQueryKey(eventId)) },
  });
  if (event.status === EventStatus.planned) {
    return (
      <Stack gap={3}>
        <p className="text-foreground" data-testid="race-control-event-planned">
          {t("event.planned")}
        </p>
        <button
          type="button"
          className={BIG_PRIMARY}
          disabled={start.isPending}
          onClick={() => start.mutate({ eventId })}
          data-testid="race-control-event-start"
        >
          {t("event.startMatchday")}
        </button>
        <p className="text-sm text-muted">{t("event.startHint")}</p>
        {start.isError && <ErrorMessage text={errorText(start.error)} testId="race-control-event-error" />}
      </Stack>
    );
  }
  return (
    <Stack gap={3}>
      <p className="text-foreground" data-testid={`race-control-event-${event.status}`}>
        {event.status === EventStatus.final ? t("event.final") : t("event.cancelled")}
      </p>
      {/* The closed day is reopened, corrected and paid in the event's own context (Z-10). */}
      <Link data-testid="race-control-event-manage" to={sectionPath({ kind: "event", id: event.id })} className="underline underline-offset-2">
        {t("event.manageLink")}
      </Link>
    </Stack>
  );
}

const BIG = "min-h-16 rounded-xl px-4 text-lg font-semibold shadow-sm transition active:scale-95 disabled:opacity-40 disabled:active:scale-100";
const BIG_PRIMARY = `${BIG} bg-accent text-accent-foreground hover:bg-accent-hover`;
const BIG_SECONDARY = `${BIG} border-2 border-border bg-surface text-foreground hover:bg-surface-secondary`;
const BIG_WARN = `${BIG} border-2 border-warning/50 bg-warning-soft text-warning-soft-foreground hover:bg-warning-soft-hover`;
const BIG_DANGER = `${BIG} border-2 border-danger/40 bg-danger-soft text-danger hover:bg-danger-soft-hover`;

/** Codes the committee gives on the water. RDG, ZFP and SCP need a number the jury decides
 *  and belong in the results tab. */
const ON_WATER_CODES: readonly ResultCode[] = [
  ResultCode.OCS,
  ResultCode.UFD,
  ResultCode.BFD,
  ResultCode.DNF,
  ResultCode.DNS,
  ResultCode.DSQ,
  ResultCode.DNE,
  ResultCode.RET,
];

/** A wall-clock time as the committee reads it off a watch: 14:05. */
function hhmm(millis: number): string {
  return new Date(millis).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

/** The start time to the second — a "now" sequence does not start on a full minute. */
function hhmmss(millis: number): string {
  return new Date(millis).toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}


/** The sound toggle's symbol: a speaker with sound waves, or crossed out when muted. */
function SpeakerIcon({ muted, className }: { muted: boolean; className?: string }) {
  return (
    <svg
      aria-hidden
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
    >
      <path d="M11 5 6 9H2v6h4l5 4V5z" />
      {muted ? (
        <path d="m22 9-6 6M16 9l6 6" />
      ) : (
        <path d="M15.5 8.5a5 5 0 0 1 0 7M19 5a10 10 0 0 1 0 14" />
      )}
    </svg>
  );
}

/** A running sequence: which flags are up, the countdown to the next signal and to the
 *  start, and the abort. Everything shown is derived from the clock (`phaseAt`). */
function SequencePanel({
  phase,
  preparatory,
  now,
  onAbort,
}: {
  phase: ReturnType<typeof phaseAt>;
  preparatory: PreparatoryFlag;
  now: number;
  onAbort: () => void;
}) {
  const { t } = useTranslation("racecontrol");
  const flag = (key: "club" | "preparatory", label: string, up: boolean) => (
    <span
      data-testid={`race-control-flag-up-${key}`}
      data-up={String(up)}
      className={`rounded-lg border-2 px-3 py-1.5 text-sm font-semibold ${
        up ? "border-accent bg-accent text-accent-foreground" : "border-border text-faint"
      }`}
    >
      {label} {up ? "▲" : "▼"}
    </span>
  );
  const next = phase.next;
  return (
    <div className="rounded-xl border border-separator p-4 text-center" data-testid="race-control-sequence">
      {/* What to do next is the biggest thing on the screen, then how long until it. */}
      {next && phase.nextAt !== null && (
        <div data-testid="race-control-next-signal" data-action={next.action}>
          <p className="text-xl font-bold text-foreground">
            {t(`sequence.actions.${next.action}`, { flag: t(`flags.${preparatory}`) })}
          </p>
          <p className="text-sm text-muted">
            {t(`sequence.tones.${next.tone}`, { count: next.sounds })}
          </p>
          <p className="my-2 text-6xl font-bold tabular-nums" data-testid="race-control-countdown">
            {countdown(phase.nextAt - now)}
          </p>
        </div>
      )}
      <div className="flex flex-wrap items-center justify-center gap-2 text-sm">
        {flag("club", t("sequence.clubFlag"), phase.club)}
        {flag("preparatory", t(`flags.${preparatory}`), phase.preparatory)}
        <span className="text-muted tabular-nums" data-testid="race-control-start-time">
          {t("sequence.startAt", { time: hhmmss(phase.startAt) })}
        </span>
      </div>
      <p className="mt-1 text-sm text-muted">{t("sequence.hint")}</p>
      <button
        type="button"
        className={`${BIG_SECONDARY} mt-3`}
        onClick={onAbort}
        data-testid="race-control-cancel-sequence"
      >
        {t("buttons.cancelSequence")}
      </button>
    </div>
  );
}

function RaceCard({
  eventId,
  race,
  boats,
  standings,
  onFinished,
}: {
  eventId: number;
  race: AdminRace;
  boats: BoatOut[];
  standings: StandingRow[];
  onFinished: (sequence: number) => void;
}) {
  const { t } = useTranslation("racecontrol");
  const invalidate = useInvalidate();
  const refresh = () => invalidate(getGetEventQueryKey(eventId), getGetAdminRacesQueryKey(eventId));
  // The start sequence (lib/startSequence.ts): its state, mirrored per race on the device.
  const [sequence, dispatch] = useStartSequence(race.id, race.status === RaceStatus.scheduled);
  // Any tap on this screen unlocks the sound — not only the sequence buttons: a sequence
  // restored after a reload has had no tap yet, and would run silently.
  useEffect(() => {
    document.addEventListener("pointerdown", unlockHorn);
    return () => document.removeEventListener("pointerdown", unlockHorn);
  }, []);
  // One render a second, exactly when the countdown turns — the signal times are its
  // anchor (AP's time when AP is coming, else the club flag's).
  const now = useAlignedNow(
    sequence.kind === "armed" ? (sequence.apUpAt ?? sequence.warningAt) : null,
  );
  // The sound has its own player (lib/sequenceSound.ts): the card only says what is armed.
  useEffect(() => playSequence(sequence.kind === "armed" ? sequence : null), [sequence]);
  const [muted, setMuted] = useState(hornMuted);

  const start = useStartRace({ mutation: { onSuccess: refresh } });
  const recall = useRecallRace({ mutation: { onSuccess: refresh } });
  const abandon = useAbandonRace({ mutation: { onSuccess: refresh } });
  const signal = useSetRaceSignal({ mutation: { onSuccess: refresh } });
  // The sequence goes to the server whenever it changes, so spectators see it (B-5). Sent
  // once per change: the effect re-runs on every render, and the race shows the stored
  // value only after the refetch (docs/gotchas: a mutation fired from a ticking effect).
  const store = useStoreStartSequence();
  const wanted = JSON.stringify(toServer(sequence));
  const stored = JSON.stringify(race.start_sequence ?? null);
  const lastSent = useRef(stored);
  useEffect(() => {
    if (wanted === stored || wanted === lastSent.current) return;
    lastSent.current = wanted;
    store.mutate(
      { eventId, raceId: race.id, data: JSON.parse(wanted) },
      { onError: () => (lastSent.current = stored) },
    );
  }, [wanted, stored, store, eventId, race.id]);
  const order = useFinishOrder(race, standings, { mirrorKey: `sbl.finish-order.${race.id}` });
  const finish = usePutRaceResult({
    mutation: {
      onSuccess: () => {
        order.clearMirror();
        refresh();
        onFinished(race.sequence);
      },
    },
  });

  // The chosen flag lives in the sequence state, mirrored with it: plain state here would
  // fall back to P whenever the card remounts (docs/gotchas). Once armed it is fixed.
  const preparatory = sequence.preparatory;
  const setPreparatory = (flag: PreparatoryFlag) => dispatch({ type: "choose", preparatory: flag });
  // When the clock reaches them, the screen hauls AP down (a postponed sequence), hoists AP
  // (tapped during a sequence) and records the start.
  // AP down is sent once. Fired from a ticking effect, it would otherwise go again on every
  // tick until the refetch shows AP gone — and each repeat's invalidation cancelled that
  // very refetch, so the screen never saw it (docs/gotchas). A failure allows a retry.
  const apDownSent = useRef(false);
  useEffect(() => {
    if (sequence.kind !== "armed") return;
    const phase = phaseAt(sequence, now);
    if (phase.apUp) {
      // AP tapped during the sequence, and its time has come: up it goes — its sounds are
      // already booked by the player — and the sequence is over.
      dispatch({ type: "abort" });
      signal.mutate({ eventId, raceId: race.id, data: { signal: RaceSignal.AP } });
      return;
    }
    if (phase.apDown && race.signal === RaceSignal.AP && !apDownSent.current) {
      apDownSent.current = true;
      signal.mutate(
        { eventId, raceId: race.id, data: { signal: null } },
        { onError: () => (apDownSent.current = false) },
      );
    }
    if (now >= phase.startAt) {
      dispatch({ type: "abort" });
      start.mutate({ eventId, raceId: race.id, data: { preparatory: sequence.preparatory } });
    }
  }, [now, sequence, dispatch, start, signal, eventId, race.id, race.signal]);
  // Aborting (and restarting) cancels the tones already booked; reaching zero does not —
  // that would cut off the start's own sound.
  // A change of plan cancels the tones booked ahead; the player then books from whatever
  // the sequence has become, from the tap on.
  const rebook = (tap = Date.now()) => {
    silenceHorn();
    return tap;
  };
  const abortSequence = () => {
    rebook();
    dispatch({ type: "abort" });
  };
  const beginSequence = (at: "now" | "minute") => {
    const tap = rebook();
    unlockHorn(); // the tap is what lets the browser play the signals
    dispatch({ type: "start", now: tap, at });
  };

  // Abandoning is two taps: the first arms the button, the second does it.
  const [armed, setArmed] = useState<"resail" | "void" | null>(null);
  useEffect(() => {
    if (!armed) return;
    const timer = window.setTimeout(() => setArmed(null), 4000);
    return () => window.clearTimeout(timer);
  }, [armed]);

  // The AP button only hoists: while AP is up, the two sequence buttons are the way down.
  // AP up during a sequence is refused once tapped, and in the last 8 s (`apUpTime`).
  const apPossible =
    race.signal === RaceSignal.AP
      ? false
      : sequence.kind !== "armed" || (sequence.apUpAt === null && apUpTime(sequence, now) !== null);
  // The First Substitute is up after a general recall, until its lowering comes due.
  const firstSubstituteUp =
    (sequence.kind === "idle" && sequence.firstSubstitute) ||
    (sequence.kind === "armed" &&
      sequence.lowering === "firstSubstitute" &&
      now < sequence.warningAt - MINUTE);
  // While AP or the First Substitute is up, a sequence starts by lowering it: in 10 s or at
  // the full minute, counted in like any signal, the club flag a minute after. Tapped
  // again, it re-times.
  const flagUp: Lowering | null =
    race.signal === RaceSignal.AP ? "AP" : firstSubstituteUp ? "firstSubstitute" : null;
  const sequenceFrom = (at: "now" | "minute") => {
    if (!flagUp) return beginSequence(at);
    const tap = rebook();
    unlockHorn();
    dispatch({ type: "lower", flag: flagUp, now: tap, at });
  };

  const busy =
    start.isPending || recall.isPending || abandon.isPending || signal.isPending || finish.isPending;
  const failure = [start, recall, abandon, signal, finish].find((m) => m.isError);
  const setSignal = (value: RaceSignal | null) =>
    signal.mutate({ eventId, raceId: race.id, data: { signal: value } });

  const statusLine = (
    <div className="flex flex-wrap items-center gap-2">
      <span
        data-testid="race-control-status"
        data-status={race.status}
        className="rounded-full bg-surface-tertiary px-2.5 py-0.5 text-xs font-medium text-foreground ring-1 ring-inset ring-border"
      >
        {t(`status.${race.status}`)}
      </span>
      {race.signal && (
        <span
          data-testid="race-control-signal"
          className="rounded-full bg-warning-soft px-2.5 py-0.5 text-xs font-medium text-warning-soft-foreground ring-1 ring-inset ring-warning/50"
        >
          {t(`signal.${race.signal}`)}
        </span>
      )}
      {firstSubstituteUp && (
        <span
          data-testid="race-control-first-substitute"
          className="rounded-full bg-warning-soft px-2.5 py-0.5 text-xs font-medium text-warning-soft-foreground ring-1 ring-inset ring-warning/50"
        >
          {t("signal.firstSubstitute")}
        </span>
      )}
      {race.status === RaceStatus.running && race.started_at && (
        <span className="text-sm tabular-nums text-muted" data-testid="race-control-elapsed">
          {t("elapsed", { time: clock(now - Date.parse(race.started_at)) })}
        </span>
      )}
    </div>
  );

  if (race.status === RaceStatus.scheduled) {
    return (
      <Stack gap={4}>
        {statusLine}
        <FinishOrderPad race={race} boats={boats} order={order} disabled testIdPrefix="race-control" />

        {sequence.kind === "armed" ? (
          <>
            {!muted && !hornReady() && (
              <button
                type="button"
                onClick={unlockHorn}
                data-testid="race-control-sound-locked"
                className={`${BIG_WARN} flex w-full items-center justify-center gap-3`}
              >
                <SpeakerIcon muted className="size-6 shrink-0" />
                {t("buttons.soundLocked")}
              </button>
            )}
            <SequencePanel
              phase={phaseAt(sequence, now)}
              preparatory={sequence.preparatory}
              now={now}
              onAbort={abortSequence}
            />
          </>
        ) : (
          <fieldset className="flex flex-wrap items-center gap-2">
            <legend className="mb-1 text-sm text-muted">{t("sequence.preparatory")}</legend>
            {PREPARATORY_FLAGS.map((flag) => (
              <button
                key={flag}
                type="button"
                aria-pressed={preparatory === flag}
                onClick={() => setPreparatory(flag)}
                data-testid={`race-control-flag-${flag}`}
                className={`min-h-12 min-w-12 rounded-lg border-2 px-3 font-semibold ${
                  preparatory === flag
                    ? "border-accent bg-accent-soft text-accent-soft-foreground"
                    : "border-border text-foreground"
                }`}
              >
                {t(`flags.${flag}`)}
              </button>
            ))}
          </fieldset>
        )}

        <div className="grid grid-cols-2 gap-3">
          <button
            type="button"
            className={`${BIG_PRIMARY} col-span-2`}
            disabled={busy || flagUp !== null}
            onClick={() => {
              abortSequence();
              start.mutate({ eventId, raceId: race.id, data: { preparatory } });
            }}
            data-testid="race-control-start"
          >
            {t("buttons.start")}
          </button>
          {/* Starting a sequence while one runs is the restart: the same event again. */}
          <button
            type="button"
            className={BIG_SECONDARY}
            disabled={busy}
            onClick={() => sequenceFrom("now")}
            data-testid="race-control-start-sequence"
          >
            {flagUp
              ? t("buttons.lowerNow", { flag: t(`lowering.${flagUp}`) })
              : sequence.kind === "armed"
                ? t("buttons.restartNow")
                : t("buttons.startSequence")}
          </button>
          <button
            type="button"
            className={BIG_SECONDARY}
            disabled={busy}
            onClick={() => sequenceFrom("minute")}
            data-testid="race-control-sequence-minute"
          >
            {t(
              flagUp
                ? "buttons.lowerAt"
                : sequence.kind === "armed"
                  ? "buttons.restartAt"
                  : "buttons.sequenceAt",
              { time: hhmm(warningTime(now, "minute")), flag: flagUp && t(`lowering.${flagUp}`) },
            )}
          </button>
          <button
            type="button"
            className={`${BIG_WARN} col-span-2`}
            disabled={busy || !apPossible}
            onClick={() => {
              if (sequence.kind === "armed") {
                // AP during a sequence: in 10 s, counted in — at the latest 3 s before the
                // start; the sequence runs on until then.
                const tap = rebook();
                unlockHorn();
                dispatch({ type: "postpone", now: tap });
              } else {
                // AP up: two sounds, now — and any running sequence is off.
                abortSequence();
                unlockHorn();
                hornSounds("short", 2);
                setSignal(RaceSignal.AP);
              }
            }}
            data-testid="race-control-ap"
          >
            {race.signal === RaceSignal.AP ? t("buttons.apIsUp") : t("buttons.ap")}
          </button>
        </div>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <button
            type="button"
            onClick={() => {
              setHornMuted(!muted);
              setMuted(!muted);
            }}
            aria-pressed={!muted}
            aria-label={muted ? t("buttons.soundOff") : t("buttons.soundOn")}
            title={muted ? t("buttons.soundOff") : t("buttons.soundOn")}
            data-testid="race-control-sound"
            className={`flex size-12 items-center justify-center rounded-lg border-2 ${
              muted
                ? "border-danger/40 bg-danger-soft text-danger"
                : "border-border bg-surface text-foreground hover:bg-surface-secondary"
            }`}
          >
            <SpeakerIcon muted={muted} className="size-6" />
          </button>
          {/* Check the volume before racing, not at the first signal. */}
          <button
            type="button"
            disabled={muted}
            onClick={() => {
              // What a signal sounds like, ten seconds shortened to two: the ping, the
              // three low beeps, the high signal.
              unlockHorn();
              horn("ping", 0);
              for (const second of [2, 3, 4]) horn("beep", second);
              horn("short", 5);
            }}
            data-testid="race-control-sound-test"
            className="text-sm text-muted underline underline-offset-2 hover:text-foreground disabled:opacity-40"
          >
            {t("buttons.soundTest")}
          </button>
        </div>
        {failure && <ErrorMessage text={errorText(failure.error)} testId="race-control-error" />}
      </Stack>
    );
  }

  if (race.status === RaceStatus.running) {
    const overEarly = race.signal === RaceSignal.X ? OVER_EARLY_CODE[race.preparatory ?? PreparatoryFlag.P] : null;
    const canFinish = order.complete && order.duplicateBoats.size === 0 && !busy;
    return (
      <Stack gap={4}>
        {statusLine}
        {overEarly && (
          <p className="text-sm text-warning-soft-foreground" data-testid="race-control-x-hint">
            {t("xHint", { code: overEarly })}
          </p>
        )}
        <FinishOrderPad
          race={race}
          boats={boats}
          order={order}
          overEarlyCode={overEarly}
          disabled={busy}
          testIdPrefix="race-control"
        />
        <p className="text-xs text-muted">{t("localHint")}</p>
        {order.duplicateBoats.size > 0 && (
          <p role="alert" className="text-sm text-danger">
            {t("duplicateWarning")}
          </p>
        )}

        {/* Codes one tap below the pad: a native select opens the phone's own picker. */}
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
          {boats.map((boat) => {
            const row = order.rows[boat.number];
            if (!row) return null;
            const color = boatColor(boat.color);
            return (
              <label key={boat.number} className="flex items-center gap-2 text-sm">
                <span
                  aria-hidden
                  className="size-3 shrink-0 rounded-full ring-1 ring-border"
                  style={{ backgroundColor: color.hex }}
                />
                <Select
                  aria-label={t("codeLabel", { boat: color.name })}
                  size="touch"
                  className="flex-1"
                  value={row.code === ResultCode.FINISHED ? "" : row.code}
                  onChange={(e) =>
                    order.setField(boat.number, {
                      code: parseResultCode(e.target.value) ?? ResultCode.FINISHED,
                      finish_position: null,
                    })
                  }
                  testId={`race-control-code-${boat.number}`}
                >
                  <option value="">
                    {row.finish_position != null ? t("position", { position: row.finish_position }) : "—"}
                  </option>
                  {ON_WATER_CODES.map((code) => (
                    <option key={code} value={code}>
                      {code}
                    </option>
                  ))}
                </Select>
              </label>
            );
          })}
        </div>

        <div className="grid grid-cols-2 gap-3">
          <button
            type="button"
            className={BIG_PRIMARY}
            disabled={!canFinish}
            onClick={() => finish.mutate({ eventId, raceId: race.id, data: order.body() })}
            data-testid="race-control-finish"
          >
            {t("buttons.finish")}
          </button>
          <button
            type="button"
            className={BIG_WARN}
            disabled={busy}
            onClick={() => {
              if (race.signal !== RaceSignal.X) {
                unlockHorn();
                hornSounds("long", 2); // X up: two long sounds
              }
              setSignal(race.signal === RaceSignal.X ? null : RaceSignal.X);
            }}
            data-testid="race-control-x"
          >
            {race.signal === RaceSignal.X ? t("buttons.xDown") : t("buttons.x")}
          </button>
          <button
            type="button"
            className={BIG_SECONDARY}
            disabled={busy}
            onClick={() => setSignal(race.signal === RaceSignal.S ? null : RaceSignal.S)}
            data-testid="race-control-s"
          >
            {race.signal === RaceSignal.S ? t("buttons.shortenDown") : t("buttons.shorten")}
          </button>
          <button
            type="button"
            className={BIG_WARN}
            disabled={busy}
            onClick={() => {
              unlockHorn();
              hornSounds("long", 2); // general recall: two long sounds
              // The First Substitute is up now; lowering it starts the next sequence.
              dispatch({ type: "recall" });
              recall.mutate({ eventId, raceId: race.id });
            }}
            data-testid="race-control-recall"
          >
            {t("buttons.recall")}
          </button>
          <button
            type="button"
            className={BIG_DANGER}
            disabled={busy}
            onClick={() => {
              if (armed === "resail") {
                setArmed(null);
                abandon.mutate({ eventId, raceId: race.id, params: { resail: true } });
              } else {
                setArmed("resail");
              }
            }}
            data-testid="race-control-abandon-resail"
          >
            {armed === "resail" ? t("buttons.confirmAbandon") : t("buttons.abandonResail")}
          </button>
          <button
            type="button"
            className={BIG_DANGER}
            disabled={busy}
            onClick={() => {
              if (armed === "void") {
                setArmed(null);
                abandon.mutate({ eventId, raceId: race.id, params: { resail: false } });
              } else {
                setArmed("void");
              }
            }}
            data-testid="race-control-abandon-void"
          >
            {armed === "void" ? t("buttons.confirmAbandon") : t("buttons.abandonVoid")}
          </button>
        </div>
        {failure && <ErrorMessage text={errorText(failure.error)} testId="race-control-error" />}
      </Stack>
    );
  }

  // Finished or abandoned: read-only, and the way to the correction screen.
  const complete = race.entries.every((entry) =>
    resultComplete({
      boat_number: entry.boat_number,
      code: entry.code ?? ResultCode.FINISHED,
      finish_position: entry.finish_position ?? null,
      redress_points: entry.redress_points ?? null,
      redress_mode: "fixed",
    }),
  );
  return (
    <Stack gap={4}>
      {statusLine}
      <FinishOrderPad race={race} boats={boats} order={order} disabled testIdPrefix="race-control" />
      {race.status === RaceStatus.finished && !complete && (
        <p className="text-sm text-muted">{t("duplicateWarning")}</p>
      )}
      <Link
        to={`/events/${eventId}?view=results`}
        className="text-sm underline underline-offset-2"
        data-testid="race-control-correct"
      >
        {t("buttons.correct")}
      </Link>
    </Stack>
  );
}
