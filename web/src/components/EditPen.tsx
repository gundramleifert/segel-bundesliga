import { Tip } from "./Tip";

/** The pen — what says "you may change this" on the thing it changes (Stories V-3, V-11). */
export function PenIcon({ className = "size-4" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden
      className={className}
    >
      <path d="M12 20h9" />
      <path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z" />
    </svg>
  );
}

/** A pen in the top-right corner of the card it edits (Story V-11) — never a separate
 *  "Edit" button beside it. Shown on hover of the card (its parent carries `group`) and on
 *  keyboard focus; on a touch screen, with no hover, it stays visible. Render it only when
 *  the viewer may edit: without the right there is no pen at all. */
export function EditPen({ label, onPress, testId }: { label: string; onPress: () => void; testId: string }) {
  return (
    <Tip text={label}>
      <button
        type="button"
        onClick={onPress}
        aria-label={label}
        data-testid={testId}
        className="absolute right-3 top-3 grid size-8 place-items-center rounded-full border border-separator bg-surface text-muted shadow-sm outline-none transition-opacity hover:text-foreground focus-visible:ring-2 focus-visible:ring-focus pointer-fine:opacity-0 pointer-fine:group-hover:opacity-100 pointer-fine:focus-visible:opacity-100"
      >
        <PenIcon />
      </button>
    </Tip>
  );
}
