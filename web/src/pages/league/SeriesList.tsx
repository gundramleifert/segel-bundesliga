import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { useListSeries } from "../../api/generated/sbl";
import type { SeriesOut } from "../../api/generated/model/seriesOut";
import { useAsync } from "../../api/useApi";
import { Async } from "../../components/Async";
import { Empty, PageHeader } from "../../components/Blocks";

/** `/series` — every published series of every year, newest year first (Story B-16,
 *  2026-12-01: it led to the home page). Each links to `/series/:id`, which takes a series
 *  in a league on to its league's standings. */
export function SeriesList() {
  const { t } = useTranslation("standings");
  const series = useAsync(useListSeries({ all_years: true }));
  return (
    <Async state={series} testId="series-list">
      {(rows) => {
        const years = new Map<number | null, SeriesOut[]>();
        for (const s of rows) years.set(s.year ?? null, [...(years.get(s.year ?? null) ?? []), s]);
        return (
          <>
            <PageHeader title={t("seriesList.title")} testId="series-list-header" />
            {rows.length === 0 && <Empty testId="series-list-empty">{t("seriesList.empty")}</Empty>}
            <div className="flex flex-col gap-6">
              {[...years].map(([year, list]) => (
                <section key={year ?? "none"} className="flex flex-col gap-2" data-testid={`series-list-year-${year ?? "none"}`}>
                  <h2 className="text-lg font-semibold text-foreground">{year ?? t("seriesList.noYear")}</h2>
                  <ul className="flex flex-col gap-1">
                    {list.map((s) => (
                      <li key={s.id}>
                        <Link
                          to={`/series/${s.id}`}
                          className="text-link underline-offset-2 hover:underline"
                          data-testid={`series-list-${s.id}`}
                        >
                          {s.name}
                        </Link>
                      </li>
                    ))}
                  </ul>
                </section>
              ))}
            </div>
          </>
        );
      }}
    </Async>
  );
}
