import { Spinner } from "@heroui/react";
import { useEffect, useRef, useState, type HTMLAttributes, type ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { EventStatus, type EventSummary } from "../api/types";
import { POLL_MILLIS, type LiveState } from "../api/useLive";
import { locationText, matchdaySubtitle, statusText, eventDates } from "../lib/format";
import { setPageTitle } from "./breadcrumb";
import { LinkCard } from "./LinkCard";
import { Crest } from "./Crest";
import { slugify } from "../lib/testids";

export function Loading({ text, testId }: { text?: string; testId?: string }) {
  const { t } = useTranslation();
  return (
    <div
      data-testid={testId ?? "loading-indicator"}
      className="flex items-center justify-center gap-3 py-16 text-muted"
    >
      <Spinner size="sm" />
      <span>{text ?? t("loading")}</span>
    </div>
  );
}

/** Errors are named, not hidden — an empty table says nothing. */
export function ErrorMessage({ text, testId }: { text: string; testId?: string }) {
  return (
    <div
      role="alert"
      data-testid={testId ?? "error-message"}
      className="rounded-lg border border-danger/40 bg-danger-soft px-4 py-3 text-danger"
    >
      {text}
    </div>
  );
}

export function Empty({ children, testId }: { children: ReactNode; testId?: string }) {
  return (
    <p data-testid={testId ?? "empty-state"} className="py-12 text-center text-muted">
      {children}
    </p>
  );
}

/** What a badge's colour says. Named by meaning, not by colour, so a status map reads as
 *  a decision ("cancelled is danger") rather than as a palette. */
export type BadgeTone = "neutral" | "muted" | "success" | "warning" | "caution" | "danger" | "brand";

const TONE_STYLE: Record<BadgeTone, string> = {
  neutral: "bg-surface-tertiary text-foreground ring-border",
  muted: "bg-surface-tertiary text-muted ring-border",
  success: "bg-success-soft text-success-soft-foreground ring-success/50",
  warning: "bg-warning-soft text-warning-soft-foreground ring-warning/50",
  caution: "bg-warning-soft text-warning-soft-foreground ring-warning/50",
  danger: "bg-danger-soft text-danger ring-danger/40",
  brand: "bg-accent-soft text-accent-soft-foreground ring-accent/30",
};

/** A small rounded label — a status, a role, a warning — in one of a few tones.
 *
 *     <Badge tone="danger" testId="doc-expired">{t("documents.expired")}</Badge>
 *
 * `pulse` adds the green dot that says "happening now". Any other attribute (`role`,
 * `data-state`, …) is passed through to the `<span>`. */
export function Badge({
  tone = "neutral",
  pulse = false,
  testId,
  children,
  ...rest
}: {
  tone?: BadgeTone;
  pulse?: boolean;
  testId?: string;
  children: ReactNode;
} & Omit<HTMLAttributes<HTMLSpanElement>, "className" | "children">) {
  return (
    <span
      {...rest}
      data-testid={testId}
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${TONE_STYLE[tone]}`}
    >
      {pulse && <span className="size-1.5 animate-pulse rounded-full bg-success" aria-hidden />}
      {children}
    </span>
  );
}

const STATUS_TONE: Record<EventStatus, BadgeTone> = {
  [EventStatus.planned]: "neutral",
  [EventStatus.live]: "success",
  [EventStatus.final]: "brand",
  [EventStatus.cancelled]: "danger",
};

export function StatusBadge({ status, testId }: { status: EventStatus; testId?: string }) {
  return (
    <Badge
      tone={STATUS_TONE[status]}
      pulse={status === EventStatus.live}
      testId={testId ?? `status-badge-${status}`}
    >
      {statusText(status)}
    </Badge>
  );
}

const LIVE_TONE: Record<LiveState, BadgeTone> = {
  live: "success",
  reconnecting: "warning",
  off: "muted",
};

/** What `useLive` reports, as a badge (Story B-5).
 *
 * The rule it renders: a lost connection is a badge, never an empty page. The table stays
 * on screen while the stream reconnects, and if it falls back to polling the badge says
 * how often — a reader must never take a stale table for a current one, and must never
 * lose the one they had. `data-state` carries the state for the tests.
 */
export function LiveBadge({ state, testId }: { state: LiveState; testId?: string }) {
  const { t } = useTranslation();
  return (
    <Badge
      tone={LIVE_TONE[state]}
      pulse={state === "live"}
      testId={testId ?? "live-badge"}
      data-state={state}
      role="status"
    >
      {t(`live.${state}`, { seconds: POLL_MILLIS / 1000 })}
    </Badge>
  );
}

/** A matchday as a clickable card.
 *
 * The home page and the events list show the same card — they should behave the same
 * way in both places, so it lives here rather than twice in the pages.
 */
export function MatchdayCard({ event, testId }: { event: EventSummary; testId?: string }) {
  const subtitle = [matchdaySubtitle(event), locationText(event)].filter(Boolean).join(" · ");

  return (
    <LinkCard
      to={`/events/${event.id}`}
      testId={testId ?? `event-card-${event.id}`}
      title={event.title}
      description={subtitle}
      lead={<Crest src={event.logo_url} size="sm" />}
      aside={<StatusBadge status={event.status} />}
    >
      <p className="text-sm text-muted">{eventDates(event)}</p>
    </LinkCard>
  );
}

/** A row's text: the name, and under it a muted second line — where someone sails, the
 *  matchdays they are lined up for. Both lines truncate rather than wrap; anything else
 *  the row has to say goes in `children`, under them. */
export function TwoLine({
  primary,
  detail,
  detailTestId,
  children,
}: {
  primary: ReactNode;
  detail?: ReactNode;
  detailTestId?: string;
  children?: ReactNode;
}) {
  return (
    <span className="min-w-0 flex-1">
      <span className="block truncate">{primary}</span>
      {detail != null && detail !== "" && (
        <span className="block truncate text-xs text-faint" data-testid={detailTestId}>
          {detail}
        </span>
      )}
      {children}
    </span>
  );
}

/** A table, in a box that scrolls sideways when the table is wider than it — never the
 *  whole page (Story A-10). While it overflows, the edge with more behind it is shaded and
 *  a line under the table says it scrolls; `sticky` keeps the first one or two columns (a
 *  rank and a club, a race's number and flight) in place while the rest scrolls under them
 *  (REVIEW_2027-01 L.12). Sticky columns take the table's surface and the header band's
 *  tint (`.table-scroll` in `index.css`), so the table's header row must be tinted.
 *
 *  The surface stays on the table (`.data-table`), never on this box: a box is sized by
 *  its container, and a wider table would run off the end of its white (docs/gotchas).
 *  Vertical scrolling stays the page's own single scrollbar; there is deliberately no
 *  sticky table header. */
export function TableFrame({
  children,
  testId = "table-frame",
  sticky = 0,
}: {
  children: ReactNode;
  testId?: string;
  /** How many leading columns stay in place when the table scrolls sideways. */
  sticky?: 0 | 1 | 2;
}) {
  const { t } = useTranslation();
  const scroller = useRef<HTMLDivElement>(null);
  const [edges, setEdges] = useState({ left: false, right: false });
  useEffect(() => {
    const el = scroller.current;
    if (!el) return;
    const measure = () => {
      const end = el.scrollWidth - el.clientWidth;
      const left = el.scrollLeft > 1;
      const right = el.scrollLeft < end - 1;
      setEdges((prev) => (prev.left === left && prev.right === right ? prev : { left, right }));
      // The second sticky column starts where the first ends.
      if (sticky === 2) {
        const first = el.querySelector<HTMLElement>("tr > :first-child");
        el.style.setProperty("--table-sticky-first", `${first?.offsetWidth ?? 0}px`);
      }
    };
    measure();
    el.addEventListener("scroll", measure, { passive: true });
    const resized = new ResizeObserver(measure);
    resized.observe(el);
    if (el.firstElementChild) resized.observe(el.firstElementChild);
    return () => {
      el.removeEventListener("scroll", measure);
      resized.disconnect();
    };
  }, [sticky]);
  const overflowing = edges.left || edges.right;
  return (
    <div data-testid={testId} data-overflowing={overflowing || undefined}>
      <div className="relative">
        <div ref={scroller} className="table-scroll" data-sticky={sticky || undefined} data-testid={`${testId}-scroller`}>
          {children}
        </div>
        {edges.left && <div aria-hidden className="table-shade table-shade-start" />}
        {edges.right && <div aria-hidden className="table-shade table-shade-end" />}
      </div>
      {overflowing && (
        <p className="mt-1 text-right text-xs text-muted" data-testid={`${testId}-scroll-hint`}>
          {t("table.scrollHint")} <span aria-hidden>→</span>
        </p>
      )}
    </div>
  );
}

/** A page's identity, which is now entirely the breadcrumb (Story A-12).
 *
 * There is no `<h1>` here any more and no subtitle. The title was the same words the
 * breadcrumb above it already said, twice on every page, and the subtitles were mostly a
 * restatement of what the page then showed — "18 clubs" above a list of eighteen clubs.
 * What a page still needs is somewhere to put the one control that belongs to the page as
 * a whole (a status badge, a sign-out button); that is `right`.
 *
 * `title` stays in the API, and is still required, because it is what the breadcrumb
 * renders. Removing it would mean every page declaring its name a second way.
 */
export function PageHeader({
  title,
  right,
  testId,
}: {
  title: string;
  right?: ReactNode;
  testId?: string;
}) {
  const resolvedTestId = testId ?? `page-header-${slugify(title)}`;

  // Publishes this page's name to the header's breadcrumb (Story A-12). In an effect, so
  // it runs after the render that mounted this header rather than during it; the cleanup
  // clears it, so a page without a `PageHeader` shows one crumb instead of the previous
  // page's name.
  useEffect(() => {
    setPageTitle(title);
    return () => setPageTitle(null);
  }, [title]);

  // Nothing to draw on most pages — the component is mounted for the effect above, which
  // is what puts this page's name in the breadcrumb. So do not leave an empty element
  // behind: a `data-testid` on a box with no content is exactly the sort of thing a test
  // ends up waiting for, and it would say nothing about whether the page has its data.
  if (!right) return null;

  return (
    <header
      data-testid={resolvedTestId}
      className="mb-4 flex flex-wrap items-center justify-end gap-3"
    >
      {right}
    </header>
  );
}
