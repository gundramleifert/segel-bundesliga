import { useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { TwoLine } from "./Blocks";
import { Tip } from "./Tip";

/** Two-pane transfer list: left what is available, right what is chosen.
 *
 * Clicking an entry moves it across; there is no separate add/remove button, the click
 * target already says what it does. The left pane carries a filter, useful once there are
 * more than a handful of entries to scan. Written for the clubs of an event
 * (`ClubSelector`) and generalised when the lineup needed the same movement with one
 * more thing on the right — a role per person (`LineupPanel`, Story V-2).
 *
 * The caller owns the selection and its order: `selected` is rendered as given, so a
 * caller can keep the helm first. Something a chosen row needs besides its label — a
 * role select — goes in `selectedExtra`; it is rendered *beside* the move-back button,
 * not inside it, so a click on the select does not unselect the person.
 *
 * Both lists have a **fixed** height, not a maximum. With a server-side search the left
 * list is empty for a moment after every keystroke, and a max-height box collapsed to one
 * line and sprang back with the answer — the whole panel below it jumping with it.
 */
export function TransferList<T extends { id: number }>({
  available,
  selected,
  label,
  secondary,
  detail,
  disabledReason,
  matches,
  filterValue,
  onFilterChange,
  filterPlaceholder,
  availableLoading = false,
  more = 0,
  onSelect,
  onDeselect,
  selectedExtra,
  selectedDetail,
  keepReason,
  blocked,
  testId,
  id,
}: {
  available: T[];
  selected: T[];
  /** The main text of a row. */
  label: (item: T) => ReactNode;
  /** A muted addition to the right of the label — a short name, a role in the squad. */
  secondary?: (item: T) => ReactNode;
  /** A second, muted line under an available row — where a person already sails. */
  detail?: (item: T) => ReactNode;
  /** Why an available row cannot be chosen; the row is then shown, said, and not a button. */
  disabledReason?: (item: T) => ReactNode | null | undefined;
  /** Whether an available row matches the filter text (already lower-cased). Not used
   *  when the filter is controlled — the caller has already searched. */
  matches?: (item: T, term: string) => boolean;
  /** Controlled filter: the caller owns the text and answers it with `available` — for a
   *  search that has to go to the server. */
  filterValue?: string;
  onFilterChange?: (value: string) => void;
  filterPlaceholder?: string;
  /** The caller is still fetching what is available — say so instead of "no matches". */
  availableLoading?: boolean;
  /** How many more the server found than it sent — "type to narrow" under the list. */
  more?: number;
  onSelect: (item: T) => void;
  onDeselect: (item: T) => void;
  selectedExtra?: (item: T) => ReactNode;
  /** A second, muted line under a selected row — the matchdays a squad member sails. */
  selectedDetail?: (item: T) => ReactNode;
  /** Why a selected row cannot be moved back — a judge asked, whose request has no way
   *  back (Story JU-3). The × is then shown greyed, with the reason as its tip. */
  keepReason?: (item: T) => string | null | undefined;
  /** Why nothing on the left can be chosen right now — the squad is full. Said once,
   *  above the list, rather than on every row; the rows are then not buttons. */
  blocked?: ReactNode;
  testId: string;
  id?: string;
}) {
  const { t } = useTranslation();
  const [ownFilter, setOwnFilter] = useState("");
  const controlled = onFilterChange !== undefined;
  const filter = controlled ? (filterValue ?? "") : ownFilter;
  const setFilter = controlled ? onFilterChange : setOwnFilter;
  const term = filter.trim().toLowerCase();
  const shown =
    controlled || !matches ? available : available.filter((item) => !term || matches(item, term));

  return (
    <div id={id} data-testid={testId} className="grid grid-cols-[minmax(0,1fr)] gap-3 sm:grid-cols-2">
      <div className="rounded-md border border-separator bg-surface">
        <div className="border-b border-separator p-2">
          <input
            type="search"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            placeholder={filterPlaceholder ?? t("common:transferList.filterPlaceholder")}
            aria-label={filterPlaceholder ?? t("common:transferList.filterPlaceholder")}
            data-testid={`${testId}-filter-input`}
            className="w-full rounded border border-border px-2 py-1 text-sm outline-none focus:border-focus focus:ring-1 focus:ring-focus/30"
          />
        </div>
        <p className="px-2 pt-2 text-xs font-medium uppercase tracking-wide text-muted">
          {t("common:transferList.available", { count: shown.length })}
        </p>
        {blocked && (
          <p data-testid={`${testId}-blocked`} className="px-2 pt-1 text-xs text-warning-soft-foreground">
            {blocked}
          </p>
        )}
        <ul data-testid={`${testId}-available-list`} className="h-64 overflow-y-auto p-1">
          {shown.map((item) => {
            const reason = disabledReason?.(item);
            const choosable = !reason && !blocked;
            const inner = (
              <>
                <span aria-hidden className="text-faint">
                  {choosable ? "+" : "·"}
                </span>
                <TwoLine primary={label(item)} detail={detail?.(item)}>
                  {reason && (
                    <span
                      data-testid={`${testId}-available-taken-${item.id}`}
                      className="block text-xs text-warning-soft-foreground"
                    >
                      {reason}
                    </span>
                  )}
                </TwoLine>
                {choosable && secondary && (
                  <span className="shrink-0 text-xs text-faint">{secondary(item)}</span>
                )}
              </>
            );
            return (
              <li key={item.id} data-testid={`${testId}-available-row-${item.id}`}>
                {!choosable ? (
                  <div className="flex w-full items-center gap-2 rounded px-2 py-1 text-left text-sm text-muted">
                    {inner}
                  </div>
                ) : (
                  <button
                    type="button"
                    onClick={() => onSelect(item)}
                    data-testid={`${testId}-available-${item.id}`}
                    className="flex w-full items-center gap-2 rounded px-2 py-1 text-left text-sm hover:bg-surface-secondary"
                  >
                    {inner}
                  </button>
                )}
              </li>
            );
          })}
          {!shown.length && (
            <li
              data-testid={`${testId}-available-${availableLoading ? "loading" : "empty"}`}
              className="px-2 py-3 text-center text-sm text-faint"
            >
              {availableLoading ? t("common:transferList.loading") : t("common:transferList.noneAvailable")}
            </li>
          )}
        </ul>
        {more > 0 && (
          <p data-testid={`${testId}-more`} className="border-t border-separator px-2 py-1 text-xs text-muted">
            {t("common:searchSelect.more", { count: more })}
          </p>
        )}
      </div>

      <div className="rounded-md border border-separator bg-surface">
        <p className="border-b border-separator px-2 py-2 text-xs font-medium uppercase tracking-wide text-muted">
          {t("common:transferList.selected", { count: selected.length })}
        </p>
        <ul data-testid={`${testId}-selected-list`} className="h-64 overflow-y-auto p-1">
          {selected.map((item) => (
            <li
              key={item.id}
              data-testid={`${testId}-selected-${item.id}`}
              className="flex items-center gap-2 rounded px-2 py-1 text-sm hover:bg-surface-secondary"
            >
              <TwoLine
                primary={label(item)}
                detail={selectedDetail?.(item)}
                detailTestId={`${testId}-selected-detail-${item.id}`}
              />
              {selectedExtra ? (
                selectedExtra(item)
              ) : (
                secondary && <span className="shrink-0 text-xs text-faint">{secondary(item)}</span>
              )}
              {(() => {
                const kept = keepReason?.(item);
                return kept ? (
                  // `aria-disabled`, not `disabled`: a disabled button gets no pointer
                  // events, and the tip is the whole point of showing it.
                  <Tip text={kept}>
                    <button
                      type="button"
                      aria-disabled="true"
                      aria-label={kept}
                      data-testid={`${testId}-deselect-${item.id}`}
                      className="shrink-0 cursor-not-allowed rounded px-1.5 text-faint opacity-50"
                    >
                      <span aria-hidden>×</span>
                    </button>
                  </Tip>
                ) : (
                  <button
                    type="button"
                    onClick={() => onDeselect(item)}
                    aria-label={t("common:transferList.remove")}
                    data-testid={`${testId}-deselect-${item.id}`}
                    className="shrink-0 rounded px-1.5 text-faint hover:bg-surface-tertiary hover:text-foreground"
                  >
                    <span aria-hidden>×</span>
                  </button>
                );
              })()}
            </li>
          ))}
          {!selected.length && (
            <li data-testid={`${testId}-selected-empty`} className="px-2 py-3 text-center text-sm text-faint">
              {t("common:transferList.noneSelected")}
            </li>
          )}
        </ul>
      </div>
    </div>
  );
}
