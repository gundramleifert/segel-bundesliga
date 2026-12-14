import { Button } from "@heroui/react";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import {
  createFeed,
  deleteFeed,
  fetchFeed,
  updateFeed,
  useAdminListFeeds,
  useListClubs,
} from "../../api/generated/sbl";
import type { FeedAdmin } from "../../api/types";
import { errorText, useAsync, useInvalidate } from "../../api/useApi";
import { Badge, ErrorMessage, Loading } from "../../components/Blocks";
import { ConfirmButton } from "../../components/ConfirmButton";
import { Field, Message, Section } from "../../components/Form";
import { Select } from "../../components/Select";
import { INPUT_CLASS } from "../../lib/admin";
import { formatDateTime } from "../../lib/format";

/** What a change to a feed makes stale: the office's list and the public headlines. */
const FEED_PATHS = ["/api/admin/site/feeds", "/api/site/feed"];

/** Story R-5: the league office's *Feeds* — the feeds of other sites the site gathers,
 *  in their order, each with how its last fetch went: when, its error, how many headlines
 *  it holds. ＋ adds one and fetches it at once; ↑ / ↓ move it; *Fetch now* asks again.
 *  Which page lists the headlines is a page's own setting (*Pages*). */
export function FeedsAdmin() {
  const { t } = useTranslation("admin");
  const feeds = useAsync(useAdminListFeeds());
  const invalidate = useInvalidate();
  const [adding, setAdding] = useState(false);
  const [busy, setBusy] = useState<number | null>(null);
  const [failure, setFailure] = useState<string | null>(null);

  const run = async (id: number | null, work: () => Promise<unknown>) => {
    setBusy(id ?? -1);
    setFailure(null);
    try {
      await work();
    } catch (error) {
      setFailure(errorText(error));
    } finally {
      invalidate(...FEED_PATHS);
      setBusy(null);
    }
  };

  /** Swaps a feed with its neighbour; the feeds are numbered afresh (1, 2, …) and only
   *  those whose number changed are written. */
  const move = (list: FeedAdmin[], index: number, by: -1 | 1) =>
    run(list[index].id, async () => {
      const order = [...list];
      [order[index], order[index + by]] = [order[index + by], order[index]];
      for (const [i, feed] of order.entries()) {
        if (feed.position !== i + 1) await updateFeed(feed.id, { position: i + 1 });
      }
    });

  const list = feeds.data ?? [];
  return (
    <Section
      title={t("feeds.title")}
      testId="feeds"
      action={
        !adding && (
          <Button size="sm" variant="primary" onPress={() => setAdding(true)} data-testid="feeds-new-button">
            ＋ {t("feeds.newButton")}
          </Button>
        )
      }
    >
      <p className="text-sm text-muted">{t("feeds.hint")}</p>
      {adding && (
        <FeedForm
          onCancel={() => setAdding(false)}
          onSave={async (fields) => {
            const created = await createFeed({ ...fields, position: list.length + 1 });
            setAdding(false);
            // At once, rather than at the next hourly round: the editor sees whether it works.
            await run(created.id, () => fetchFeed(created.id));
          }}
        />
      )}
      {feeds.loading && <Loading testId="feeds-loading" />}
      {feeds.error && <ErrorMessage text={feeds.error} testId="feeds-error" />}
      {failure && <ErrorMessage text={failure} testId="feeds-action-error" />}
      {list.length > 0 && (
        <ul className="divide-y divide-separator" data-testid="feeds-list" aria-busy={busy != null || undefined}>
          {list.map((feed, index) => (
            <FeedRow
              key={feed.id}
              feed={feed}
              busy={busy === feed.id}
              first={index === 0}
              last={index === list.length - 1}
              onMove={(by) => void move(list, index, by)}
              onFetch={() => void run(feed.id, () => fetchFeed(feed.id))}
              onRemove={() => void run(feed.id, () => deleteFeed(feed.id))}
              onSave={(fields) => updateFeed(feed.id, fields).then(() => invalidate(...FEED_PATHS))}
            />
          ))}
        </ul>
      )}
      {feeds.data?.length === 0 && !adding && (
        <p className="text-sm text-muted" data-testid="feeds-empty">{t("feeds.empty")}</p>
      )}
    </Section>
  );
}

type FeedFields = { url: string; label: string; club_id: number | null };

function FeedRow({
  feed,
  busy,
  first,
  last,
  onMove,
  onFetch,
  onRemove,
  onSave,
}: {
  feed: FeedAdmin;
  busy: boolean;
  first: boolean;
  last: boolean;
  onMove: (by: -1 | 1) => void;
  onFetch: () => void;
  onRemove: () => void;
  onSave: (fields: FeedFields) => Promise<unknown>;
}) {
  const { t } = useTranslation("admin");
  const [editing, setEditing] = useState(false);
  const testId = `feeds-row-${feed.id}`;
  if (editing) {
    return (
      <li className="py-3" data-testid={testId}>
        <FeedForm
          feed={feed}
          onCancel={() => setEditing(false)}
          onSave={async (fields) => {
            await onSave(fields);
            setEditing(false);
          }}
        />
      </li>
    );
  }
  return (
    <li className="grid gap-2 py-3" data-testid={testId} data-label={feed.label}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <button
          type="button"
          className="font-medium underline-offset-2 hover:underline"
          onClick={() => setEditing(true)}
          data-testid={`${testId}-edit`}
        >
          {feed.label}
        </button>
        {feed.club && <span className="text-sm text-muted">{feed.club.name}</span>}
        <span className="min-w-0 basis-full break-all text-xs text-muted">{feed.url}</span>
      </div>
      <FeedStatus feed={feed} testId={`${testId}-status`} />
      <div className="flex flex-wrap items-center gap-1">
        <Button size="sm" variant="outline" isDisabled={busy} onPress={onFetch} data-testid={`${testId}-fetch`}>
          {busy ? t("feeds.fetching") : t("feeds.fetchButton")}
        </Button>
        <Button
          size="sm"
          variant="ghost"
          isIconOnly
          aria-label={t("feeds.up", { label: feed.label })}
          isDisabled={busy || first}
          onPress={() => onMove(-1)}
          data-testid={`${testId}-up`}
        >
          ↑
        </Button>
        <Button
          size="sm"
          variant="ghost"
          isIconOnly
          aria-label={t("feeds.down", { label: feed.label })}
          isDisabled={busy || last}
          onPress={() => onMove(1)}
          data-testid={`${testId}-down`}
        >
          ↓
        </Button>
        <ConfirmButton
          size="sm"
          label={t("feeds.removeButton")}
          confirmLabel={t("feeds.removeConfirm")}
          cancelLabel={t("feeds.removeCancel")}
          busy={busy}
          onConfirm={onRemove}
          testId={`${testId}-remove`}
        />
      </div>
    </li>
  );
}

/** When the feed was last fetched, how many headlines it holds — or why it failed. */
function FeedStatus({ feed, testId }: { feed: FeedAdmin; testId: string }) {
  const { t } = useTranslation("admin");
  if (!feed.fetched_at) {
    return <p className="text-sm text-muted" data-testid={testId} data-state="never">{t("feeds.never")}</p>;
  }
  const when = formatDateTime(feed.fetched_at);
  return (
    <p className="flex flex-wrap items-center gap-2 text-sm" data-testid={testId} data-state={feed.error ? "error" : "ok"}>
      {feed.error ? (
        <>
          <Badge tone="danger" testId={`${testId}-error`}>
            {t(`feeds.errors.${feed.error}`, { defaultValue: t("feeds.errors.unreachable") })}
          </Badge>
          <span className="text-muted">
            {t("feeds.failedAt", { when })}
            {feed.error_detail && <> · <span className="break-all">{feed.error_detail}</span></>}
          </span>
        </>
      ) : (
        <Badge tone="success" testId={`${testId}-ok`}>{t("feeds.fetchedAt", { when })}</Badge>
      )}
      <span className="text-muted" data-testid={`${testId}-count`}>
        {t("feeds.itemCount", { count: feed.item_count })}
      </span>
    </p>
  );
}

/** A feed's address, label and club — adding one, or changing it. */
function FeedForm({
  feed,
  onSave,
  onCancel,
}: {
  feed?: FeedAdmin;
  onSave: (fields: FeedFields) => Promise<unknown>;
  onCancel: () => void;
}) {
  const { t } = useTranslation("admin");
  const [fields, setFields] = useState<FeedFields>({
    url: feed?.url ?? "",
    label: feed?.label ?? "",
    club_id: feed?.club_id ?? null,
  });
  const [clubQuery, setClubQuery] = useState("");
  // The clubs to choose from, narrowed on the server (`app/filters.py`).
  const clubs = useListClubs({ q: clubQuery || undefined, limit: 50, sort: "name" });
  const [pending, setPending] = useState(false);
  const [failure, setFailure] = useState<unknown>(null);
  const prefix = feed ? `feeds-edit-${feed.id}` : "feeds-new";

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setPending(true);
    setFailure(null);
    try {
      await onSave({ ...fields, url: fields.url.trim(), label: fields.label.trim() });
    } catch (error) {
      setFailure(error);
    } finally {
      setPending(false);
    }
  };

  const options = clubs.data?.items ?? [];
  const named = feed?.club && !options.some((c) => c.id === feed.club?.id) ? [feed.club] : [];
  return (
    <form onSubmit={(e) => void submit(e)} className="grid gap-3 rounded-md border border-border p-3" data-testid={`${prefix}-form`}>
      <Field label={t("feeds.urlLabel")} hint={t("feeds.urlHint")}>
        <input
          className={INPUT_CLASS}
          type="url"
          required
          maxLength={2000}
          value={fields.url}
          onChange={(e) => setFields({ ...fields, url: e.target.value })}
          placeholder="https://…/feed/"
          data-testid={`${prefix}-url`}
        />
      </Field>
      <Field label={t("feeds.labelLabel")} hint={t("feeds.labelHint")}>
        <input
          className={INPUT_CLASS}
          required
          maxLength={80}
          value={fields.label}
          onChange={(e) => setFields({ ...fields, label: e.target.value })}
          data-testid={`${prefix}-label`}
        />
      </Field>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label={t("feeds.clubLabel")}>
          <Select
            value={fields.club_id == null ? "" : String(fields.club_id)}
            onChange={(e) => setFields({ ...fields, club_id: e.target.value ? Number(e.target.value) : null })}
            testId={`${prefix}-club`}
          >
            <option value="">{t("feeds.noClub")}</option>
            {[...named, ...options].map((club) => (
              <option key={club.id} value={club.id}>
                {club.name}
              </option>
            ))}
          </Select>
        </Field>
        <Field label={t("feeds.clubSearchLabel")}>
          <input
            className={INPUT_CLASS}
            type="search"
            value={clubQuery}
            onChange={(e) => setClubQuery(e.target.value)}
            data-testid={`${prefix}-club-search`}
          />
        </Field>
      </div>
      <Message error={failure ? errorText(failure) : null} testId={`${prefix}-save`} />
      <div className="flex flex-wrap gap-2">
        <Button type="submit" variant="primary" isDisabled={pending} data-testid={`${prefix}-save-button`}>
          {feed ? t("feeds.saveButton") : t("feeds.addButton")}
        </Button>
        <Button variant="ghost" onPress={onCancel} data-testid={`${prefix}-cancel`}>
          {t("feeds.cancelButton")}
        </Button>
      </div>
    </form>
  );
}
