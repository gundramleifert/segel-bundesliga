import { useState } from "react";
import { useTranslation } from "react-i18next";

import { useListFeedSources } from "../../api/generated/sbl";
import type { GatheredItem } from "../../api/types";
import { useGathered } from "../../content";
import { formatDate } from "../../lib/format";
import { Async } from "../Async";
import { Panel, TextCard, tone } from "./Cards";

/** The news gathered from other sites' feeds (Story B-25), on a page marked to show them:
 *  newest first, a page at a time, each headline leading to its article on its own site in
 *  a new tab — nothing of it is kept here but its feed's short summary. A choice of
 *  source narrows the list on the server. Nothing at all while the site has no feeds. */
export function GatheredNews({ testId = "gathered" }: { testId?: string }) {
  const { t } = useTranslation("site");
  const sources = useListFeedSources({ query: { staleTime: 60_000 } });
  const [feedId, setFeedId] = useState<number | undefined>(undefined);
  const list = useGathered(feedId);
  const feeds = sources.data ?? [];
  if (!feeds.length) return null;
  return (
    <section className="mb-12" data-testid={testId} aria-label={t("gathered.title")}>
      {feeds.length > 1 && (
        <div className="mb-4 flex flex-wrap gap-2" role="group" aria-label={t("gathered.sources")} data-testid={`${testId}-sources`}>
          {[{ id: undefined, label: t("gathered.all") }, ...feeds].map((source) => (
            <button
              key={source.id ?? "all"}
              type="button"
              aria-pressed={feedId === source.id}
              onClick={() => setFeedId(source.id)}
              className={`text-sm ${feedId === source.id ? tone.chipOn : tone.chip}`}
              data-testid={`${testId}-source-${source.id ?? "all"}`}
            >
              {source.label}
            </button>
          ))}
        </div>
      )}
      <Async state={list} testId={`${testId}-list`} empty={t("gathered.empty")}>
        {(items) => (
          <Panel>
            <ul className={`divide-y ${tone.line}`}>
              {items.map((item) => (
                <li key={item.id} className="py-3 first:pt-0 last:pb-0" data-testid={`${testId}-item`}>
                  <Headline item={item} />
                </li>
              ))}
            </ul>
            {list.hasMore && (
              <p className="mt-4 text-center">
                <button
                  type="button"
                  onClick={list.more}
                  disabled={list.loadingMore}
                  className={`text-sm ${tone.chip} disabled:opacity-60`}
                  data-testid={`${testId}-more-button`}
                >
                  {t("gathered.older")}
                </button>
              </p>
            )}
          </Panel>
        )}
      </Async>
    </section>
  );
}

/** One headline: its source and date, its title leading out, its feed's summary. */
function Headline({ item, short = false }: { item: GatheredItem; short?: boolean }) {
  return (
    <article className="min-w-0 [overflow-wrap:anywhere]">
      <p className={`text-xs ${tone.muted}`}>
        <span data-testid="gathered-item-source">{item.source.label}</span> ·{" "}
        <time dateTime={item.published_at}>{formatDate(item.published_at)}</time>
      </p>
      <h3 className="mt-0.5 font-semibold leading-snug">
        <a href={item.link} target="_blank" rel="noopener noreferrer" className={tone.link} data-testid="gathered-item-link">
          {item.title}
        </a>
      </h3>
      {!short && item.summary && <p className={`mt-1 text-sm leading-relaxed ${tone.muted}`}>{item.summary}</p>}
    </article>
  );
}

/** The newest few headlines as a club home's chapter shows them (Story B-25). */
export function GatheredHeadlines({ count = 3, testId }: { count?: number; testId: string }) {
  const list = useGathered(undefined, count);
  const items = list.data ?? [];
  if (!items.length) return null;
  return (
    <TextCard testId={testId}>
      <ul className={`divide-y ${tone.line}`}>
        {items.map((item) => (
          <li key={item.id} className="py-2 first:pt-0 last:pb-0">
            <Headline item={item} short />
          </li>
        ))}
      </ul>
    </TextCard>
  );
}
