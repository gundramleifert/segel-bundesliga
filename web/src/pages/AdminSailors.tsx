import { keepPreviousData } from "@tanstack/react-query";
import { createColumnHelper } from "@tanstack/react-table";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useTranslation } from "react-i18next";

import {
  useListAllSeries,
  useListPeople,
} from "../api/generated/sbl";
import type { PersonAdmin, SeriesAdmin } from "../api/types";
import { PAGE_SIZE, useAsync, useAsyncRows } from "../api/useApi";
import { SearchSelect, useSearchTerm } from "../components/SearchSelect";
import { DataTable } from "../components/DataTable";
import { TABLE_FEATURES } from "../lib/table";
import { useListParams, type ListParams } from "../lib/listParams";
import { ErrorMessage, Loading, Empty } from "../components/Blocks";
import { SquadPanel } from "../components/SquadPanel";
import { Section, Field } from "../components/Form";
import { AddButton } from "../components/AddButton";
import { Select } from "../components/Select";
import { fullName } from "../lib/format";

/** Stories V-4 and V-1: Create sailors and register a squad for a series.
 *
 * Two levels that must not be confused: The **person** exists independently of
 * any competition. The **squad** is their registration for a series—from that, a lineup
 * is drawn for each matchday.
 */
export function SailorsAdmin() {
  return (
    <>
      <Sailors />
      <Squad />
    </>
  );
}

// ------------------------------------------------------------------------ Person

function Sailors() {
  const { t } = useTranslation("admin");

  // Every registered sailor has a row here — a couple of hundred, so paged, sorted and
  // searched on the server, with all three in the URL (Story A-13).
  const list = useListParams();
  const results = useAsync(
    useListPeople(
      { ...list.request, q: list.q || undefined, sort: list.sort ?? undefined },
      { query: { placeholderData: keepPreviousData } },
    ),
  );

  return (
    <Section
      title={t("sailors.title")}
      testId="admin-people-section"
      action={<AddButton label={t("sailors.newButton")} to="/office/people/new" testId="admin-people-new-button" />}
    >
      {results.loading && <Loading text={t("sailors.loadingText")} testId="admin-people-loading" />}
      {results.error && <ErrorMessage text={results.error} testId="admin-people-error" />}
      {results.data && <SailorList page={results.data} params={list} />}
    </Section>
  );
}

const sailorColumn = createColumnHelper<typeof TABLE_FEATURES, PersonAdmin>();

function SailorList({ page, params }: { page: SailorPage; params: ListParams }) {
  const { t } = useTranslation("admin");
  // Memoised, as the library asks: a fresh column array every render rebuilds the table.
  // The headers are translated, so `t` is what it depends on.
  const columns = useMemo(
    () =>
      sailorColumn.columns([
        sailorColumn.accessor("last_name", {
          header: t("sailors.nameHeader"),
          // Sortable exactly where the server can sort (`SAILOR_SORT` in
          // `app/routers/sailors.py`) — a header that promises more would 422.
          enableSorting: true,
          cell: ({ row }) => (
            <Link
              to={`/people/${row.original.id}`}
              data-testid={`admin-people-link-${row.original.id}`}
              className="font-medium underline-offset-2 hover:underline"
            >
              {fullName(row.original)}
            </Link>
          ),
        }),
        sailorColumn.accessor("email", {
          header: t("sailors.emailHeader"),
          enableSorting: true,
          cell: ({ row }) => (
            <span className="text-muted">{row.original.email ?? "—"}</span>
          ),
        }),
        sailorColumn.accessor("squads", {
          header: t("sailors.squadsHeader"),
          enableSorting: false,
          cell: ({ row }) => (
            <span className="text-faint">
              {/* An ICU plural (`{count, plural, one {…} other {…}}`), so the count reaches
                  the singular too — a hand-rolled pair showed "{{count}} registration" once. */}
              {t("sailors.registrationsLabel", { count: row.original.squads ?? 0 })}
            </span>
          ),
        }),
      ]),
    [t],
  );

  return (
    <DataTable
      columns={columns}
      page={page}
      params={params}
      testId="admin-people"
      empty={t("sailors.emptyText")}
      search={t("sailors.searchHint")}
      rowTestId={(sailor) => sailor.id}
    />
  );
}

type SailorPage = { items: PersonAdmin[]; total: number; limit: number; offset: number };

// ------------------------------------------------------------------------- Squad

function Squad() {
  const { t } = useTranslation("admin");
  // A selector over a list that grows every year: searched on the server (#90).
  const search = useSearchTerm();
  const seriesList = useAsync(
    useListAllSeries({ q: search.q, limit: PAGE_SIZE }, { query: { placeholderData: keepPreviousData } }),
  );
  const [seriesId, setSeriesId] = useState<number | null>(null);
  // The chosen one by its id, fresh after every change to its squads.
  const chosen = useAsyncRows(useListAllSeries({ id: seriesId ?? undefined }, { query: { enabled: seriesId !== null } }));
  const series = seriesId !== null ? (chosen.data?.[0] ?? null) : null;

  return (
    <Section
      title={t("squad.title")}
      testId="admin-squad-section"
    >
      {seriesList.loading && <Loading text={t("squad.seriesLoadingText")} testId="admin-squad-series-loading" />}
      {seriesList.error && <ErrorMessage text={seriesList.error} testId="admin-squad-series-error" />}

      {seriesList.data && (
        <Field label={t("squad.seriesLabel")}>
          <SearchSelect
            search={search}
            options={seriesList.data.items.map((s) => ({ value: String(s.id), label: s.name }))}
            total={seriesList.data.total}
            value={seriesId === null ? "" : String(seriesId)}
            chosen={series && { value: String(series.id), label: series.name }}
            onChange={(value) => setSeriesId(value ? Number(value) : null)}
            none={t("squad.seriesNone")}
            label={t("squad.seriesLabel")}
            testId="admin-squad-series-select"
          />
        </Field>
      )}

      {series && <SeriesSquad series={series} />}
    </Section>
  );
}

function SeriesSquad({ series }: { series: SeriesAdmin }) {
  const { t } = useTranslation("admin");
  const [teamId, setzeTeamId] = useState<number | null>(null);
  const clubs = series.clubs ?? [];
  const selectedClub = clubs.find((v) => v.team_id === teamId) ?? null;

  if (!clubs.length) {
    return <Empty testId="admin-squad-club-empty">{t("squad.clubEmptyText")}</Empty>;
  }

  return (
    <>
      <Field label={t("squad.clubLabel")}>
        <Select
          value={teamId ?? ""}
          onChange={(e) => setzeTeamId(e.target.value ? Number(e.target.value) : null)}
          testId="admin-squad-club-select"
        >
          <option value="">{t("squad.clubNone")}</option>
          {clubs.map((clubName) => (
            <option key={clubName.team_id} value={clubName.team_id}>
              {clubName.name}
            </option>
          ))}
        </Select>
      </Field>

      {selectedClub && <SquadPanel teamId={selectedClub.team_id} title={selectedClub.name} mayAddPeople />}
    </>
  );
}
