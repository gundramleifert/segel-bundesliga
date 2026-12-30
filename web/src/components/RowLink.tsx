import type { ReactNode } from "react";
import { Link } from "react-router-dom";

/** A row of a list that opens **a page of its own inside the same section** — a club's
 *  squad, one of its event entries, an event of the jury office (#91, decided 2026-12-23:
 *  rows opening in place put a card inside a card). The whole row is the link, `→` on the
 *  right; the page it opens starts with a `BackLink` to the list. */
export function RowLink({ to, testId, children }: { to: string; testId: string; children: ReactNode }) {
  return (
    <Link
      to={to}
      data-testid={testId}
      className="flex flex-wrap items-center gap-3 rounded-lg border border-separator bg-surface p-4 hover:bg-surface-secondary"
    >
      {children}
      <span aria-hidden className="text-muted">
        →
      </span>
    </Link>
  );
}

/** The way back from a page inside a section to its list — the first line of the page. */
export function BackLink({ to, label, testId }: { to: string; label: string; testId: string }) {
  return (
    <Link to={to} className="w-fit text-sm text-muted underline-offset-2 hover:text-foreground hover:underline" data-testid={testId}>
      ← {label}
    </Link>
  );
}
