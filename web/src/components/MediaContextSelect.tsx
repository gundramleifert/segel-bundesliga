import { keepPreviousData } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { useListAllEvents, useListAllSeries } from "../api/generated/sbl";
import { PAGE_SIZE } from "../api/useApi";
import { NO_CONTEXT, type MediaContext } from "../lib/mediaContext";
import { SearchSelect, useSearchTerm, type SearchOption } from "./SearchSelect";

const encode = (c: MediaContext) => (c.event_id ? `e${c.event_id}` : c.series_id ? `s${c.series_id}` : "");
const decode = (value: string): MediaContext =>
  value.startsWith("e")
    ? { event_id: Number(value.slice(1)), series_id: null }
    : value.startsWith("s")
      ? { event_id: null, series_id: Number(value.slice(1)) }
      : NO_CONTEXT;

/** A series or one of its events — searched on the server, both lists with the same
 *  term; each event drawn under its series, so a regatta is found under its season. */
export function MediaContextSelect({
  value,
  onChange,
  noneLabel,
  testId,
  size = "field",
}: {
  value: MediaContext;
  onChange: (context: MediaContext) => void;
  /** The empty choice: "all pictures" for a filter, "none" for a picture. */
  noneLabel: string;
  testId: string;
  size?: "field" | "inline";
}) {
  const { t } = useTranslation("admin");
  const search = useSearchTerm();
  const page = { q: search.q, limit: PAGE_SIZE };
  const keep = { query: { placeholderData: keepPreviousData } };
  const series = useListAllSeries(page, keep);
  const events = useListAllEvents(page, keep);
  // The chosen context by its id — a search that no longer finds it keeps its name.
  const chosenSeries = useListAllSeries({ id: value.series_id ?? undefined }, { query: { enabled: Boolean(value.series_id) } });
  const chosenEvent = useListAllEvents({ id: value.event_id ?? undefined }, { query: { enabled: Boolean(value.event_id) } });
  const chosen = chosenEvent.data?.items[0] ?? chosenSeries.data?.items[0];

  const ofSeries = (s: { id: number; name: string }): SearchOption => ({
    value: `s${s.id}`,
    label: t("media.contextWholeSeries", { name: s.name }),
    group: s.name,
  });
  const ofEvent = (e: { id: number; title: string; series?: { name: string } | null }): SearchOption => ({
    value: `e${e.id}`,
    label: e.title,
    group: e.series?.name ?? t("media.contextLoneEvents"),
  });
  const options = [...(series.data?.items ?? []).map(ofSeries), ...(events.data?.items ?? []).map(ofEvent)];
  const total =
    series.data && events.data ? series.data.total + events.data.total : undefined;

  return (
    <SearchSelect
      search={search}
      options={options}
      total={total}
      value={encode(value)}
      onChange={(next) => onChange(decode(next))}
      none={noneLabel}
      chosen={chosen ? ("title" in chosen ? ofEvent(chosen) : ofSeries(chosen)) : null}
      label={t("media.contextLabel")}
      size={size}
      testId={testId}
    />
  );
}
