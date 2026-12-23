import { useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { useDebounced } from "../lib/useDebounced";
import { Select, type SelectSize } from "./Select";

/** What has been typed, and the settled term the server is asked with (`q`). */
export interface SearchTerm {
  text: string;
  setText: (text: string) => void;
  /** The typed text once it stood still, trimmed — `undefined` for no search. */
  q: string | undefined;
}

/** The search half of a {@link SearchSelect}: the text, debounced into `q` so the server
 *  is asked once a name stands still. */
export function useSearchTerm(): SearchTerm {
  const [text, setText] = useState("");
  const q = useDebounced(text.trim()) || undefined;
  return { text, setText, q };
}

export interface SearchOption {
  value: string;
  label: string;
  /** An `<optgroup>`'s label — options of one group are drawn together, in the order the
   *  server answered them. */
  group?: string;
}

/** A dropdown over a list that grows — clubs, series, events: a search box that asks the
 *  server, and a `Select` offering the first page of what it found, in the server's order.
 *
 *  Never "the whole list" filtered in the browser: past a hundred rows that left the rest
 *  unpickable, without a word (#90). When the server found more than it sent, the line
 *  under the field says so — type to narrow. The chosen option stays in the select when
 *  a later search no longer finds it: its label is kept from the answer it was picked out
 *  of, or given as `chosen`.
 *
 *  Test ids: the select is `testId` (so `selectOption` works as on any `Select`), the box
 *  `${testId}-search`, the "more" line `${testId}-more`. */
export function SearchSelect({
  search,
  options,
  total,
  value,
  onChange,
  none,
  chosen,
  label,
  size = "field",
  testId,
}: {
  search: SearchTerm;
  options: SearchOption[];
  /** How many the server found — more than `options.length` shows the "more" line. */
  total: number | undefined;
  value: string;
  onChange: (value: string, option: SearchOption | null) => void;
  /** The empty choice's label ("—", "all pictures"); without it there is none. */
  none?: string;
  /** The chosen option's label when it was not picked here (an existing value). */
  chosen?: SearchOption | null;
  label: string;
  size?: SelectSize;
  testId: string;
}) {
  const { t } = useTranslation("common");
  const [picked, setPicked] = useState<SearchOption | null>(null);
  const current = options.find((o) => o.value === value)
    ?? (picked?.value === value ? picked : null)
    ?? (chosen?.value === value ? chosen : null);
  const shown = current && !options.includes(current) ? [current, ...options] : options;

  const groups = new Map<string | undefined, SearchOption[]>();
  for (const option of shown) groups.set(option.group, [...(groups.get(option.group) ?? []), option]);
  const render = (o: SearchOption): ReactNode => (
    <option key={o.value} value={o.value}>{o.label}</option>
  );
  const more = total !== undefined ? total - options.length : 0;

  return (
    <div className="flex min-w-0 flex-col gap-1">
      <input
        type="search"
        value={search.text}
        onChange={(e) => search.setText(e.target.value)}
        placeholder={t("searchSelect.placeholder")}
        aria-label={t("searchSelect.label", { what: label })}
        data-testid={`${testId}-search`}
        className="w-full rounded-md border border-border bg-surface px-2 py-1 text-sm text-foreground outline-none focus:border-focus focus:ring-1 focus:ring-focus/30"
      />
      <Select
        size={size}
        value={value}
        aria-label={label}
        testId={testId}
        onChange={(e) => {
          const option = shown.find((o) => o.value === e.target.value) ?? null;
          setPicked(option);
          onChange(e.target.value, option);
        }}
      >
        {none !== undefined && <option value="">{none}</option>}
        {[...groups].map(([group, list]) =>
          group === undefined ? list.map(render) : (
            <optgroup key={group} label={group}>{list.map(render)}</optgroup>
          ),
        )}
      </Select>
      {more > 0 && (
        <p className="text-xs text-muted" data-testid={`${testId}-more`}>
          {t("searchSelect.more", { count: more })}
        </p>
      )}
    </div>
  );
}
