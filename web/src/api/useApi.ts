import { type QueryClient, useQueryClient } from "@tanstack/react-query";
import { useCallback, useSyncExternalStore } from "react";
import { useTranslation } from "react-i18next";

import i18n from "../i18n";
import { getGetEventAccessQueryKey, useGetEventAccess, useMe } from "./generated/sbl";
import { ApiError } from "./http";
import { getToken, onTokenChange } from "./session";
import type { Account, EventAccess, Role } from "./types";

export interface AsyncState<T> {
  data: T | null;
  error: string | null;
  loading: boolean;
}

/** What a screen needs from a generated query hook, and nothing else.
 *
 * The hooks in `generated/sbl.ts` return TanStack's full `UseQueryResult` — twenty fields,
 * of which the pages here use three. This narrows it to those three and turns the error
 * into a sentence on the way, which is the part that must not be repeated: an `ApiError`
 * already carries a translated message from its problem code, and anything else has to
 * fall back to a generic one. Done per page, one of them would eventually render
 * "[object Object]".
 *
 *     const { data, error, loading } = useAsync(useListClubs());
 *
 * Reach past it — `const q = useListClubs()` — whenever a screen genuinely needs more:
 * `isFetching` for a background refresh, `refetch` for a retry button.
 */
export function useAsync<Q extends QueryLike>(query: Q): AsyncState<Payload<Q>> {
  const { t } = useTranslation();
  return {
    data: (query.data ?? null) as Payload<Q> | null,
    error: query.isError ? errorText(query.error, t("errors.loadFailed")) : null,
    loading: query.isPending,
  };
}

/** How many rows to ask for when a list is bounded by its own subject — the judges asked
 *  for one event — and a screen groups or counts all of it.
 *
 * Story A-13 caps a page at `MAX_LIMIT` (100, `api/app/pagination.py`). **Not** for a list
 * that grows with the site — clubs, series, events, people: those are paged (`Pager`,
 * `useListParams`) or searched on the server (`SearchSelect`), because a whole list
 * narrowed in the browser silently stops at its hundredth row (#90). Every use is named
 * with its reason in `web/scripts/check-lists.mjs`, which refuses any other.
 */
export const WHOLE_LIST = 100;

/** Rows per page on the screens that page.
 *
 * The same number the backend defaults to (`app/pagination.py::DEFAULT_LIMIT`), named
 * beside {@link WHOLE_LIST} so that asking for a page and asking for the whole list read
 * as two different decisions rather than two magic numbers.
 */
export const PAGE_SIZE = 25;

/** The rows of a paged answer, for a screen that wants the list and not the envelope.
 *
 *     const series = useAsyncRows(useListAllSeries({ id: seriesId }));
 *     series.data?.[0]        // SeriesAdminOut, not the envelope
 *
 * A screen that actually pages reads the envelope instead and hands it to `Pager`; this is
 * for the other kind, where `{ items, total, limit, offset }` would only cost every line
 * downstream an `.items`.
 */
export function useAsyncRows<Q extends QueryLike>(query: Q): AsyncState<Rows<Q>> {
  const state = useAsync(query);
  const page = state.data as { items: unknown } | null;
  return { ...state, data: (page?.items ?? null) as Rows<Q> | null };
}

/** The rows of whatever page the query resolves to.
 *
 * Inferred **from the argument**, for the same reason as {@link Payload} right below:
 * `UseQueryResult` is a union over pending, error and success, and `data` is `undefined`
 * in two of them. Declaring the parameter as `{ data: { items: T[] } | undefined }` and
 * letting TypeScript unify `T` across the union infers `unknown`, and then every `.map`
 * on the calling page fails with an error that points at the page rather than at this line.
 */
type Rows<Q extends QueryLike> =
  NonNullable<Q["data"]> extends { items: infer T } ? T : never;

/** The four fields taken off a query result, and nothing more. */
interface QueryLike {
  data: unknown;
  isError: boolean;
  error: unknown;
  isPending: boolean;
}

/** What the query resolves to.
 *
 * Inferred *from the argument* rather than declared as `useAsync<T>(q: UseQueryResult<T>)`.
 * `UseQueryResult` is a union over the pending, error and success states, and in two of
 * them `data` is `undefined`; asking TypeScript to unify `T` across all three infers it as
 * `never`, and then every `data.map(...)` on the page stops compiling with an error that
 * points at the page rather than at this line.
 */
type Payload<Q extends QueryLike> = NonNullable<Q["data"]>;

/** The sentence to show for a failed request or mutation.
 *
 * The server's own message, not a made-up one — an `ApiError` already carries one,
 * translated from its problem code, and it says what went wrong. Anything else (a network
 * failure, a bug) falls back to a generic sentence: `fallback`, or "the action failed".
 * The one place this decision is made — `useAsync` and every mutation's error use it.
 */
export function errorText(error: unknown, fallback?: string): string {
  return error instanceof ApiError
    ? error.message
    : (fallback ?? i18n.t("common:errors.actionFailed"));
}

/** Invalidates cached queries — after every mutation. Takes two kinds of argument:
 *
 * - **A generated key**, `getListAllClubsQueryKey()`, for one query. Never a key written
 *   out by hand here: one that no longer matches any query invalidates nothing, silently,
 *   and the screen simply keeps showing what it showed before.
 * - **A path prefix**, `"/api/clubs"`, for every query underneath it — the list *and*
 *   `/api/clubs/7` *and* `/api/clubs/7/members`. Generated keys start with the request
 *   path, so a prefix is the honest way to say "anything about clubs is now stale".
 *   Naming each affected page instead means the one that gets forgotten shows a stale
 *   club until the tab is reloaded. A prefix that ends in an id needs its trailing slash:
 *   `"/api/events/1"` also matches `/api/events/12`, `"/api/events/1/"` does not.
 */
/** What `useInvalidate` and `useLive` take: a generated query key (matched as a key
 *  prefix, so `getGetLeagueSeasonQueryKey("1-liga")` covers every year of that league), or
 *  a path prefix string matched against the key's path. */
export type InvalidateTarget = readonly unknown[] | string;

/** Marks the queries the targets name as stale; the ones on screen refetch. */
export function invalidateTargets(client: QueryClient, targets: readonly InvalidateTarget[]) {
  for (const target of targets) {
    if (typeof target === "string") {
      void client.invalidateQueries({
        predicate: (query) => {
          const path = query.queryKey[0];
          return typeof path === "string" && path.startsWith(target);
        },
      });
    } else {
      void client.invalidateQueries({ queryKey: target });
    }
  }
}

export function useInvalidate() {
  const client = useQueryClient();
  // Stable, so a callback built on it can sit in a memo's dependencies without
  // rebuilding it every render.
  return useCallback((...targets: InvalidateTarget[]) => invalidateTargets(client, targets), [client]);
}

/** Whether someone is currently signed in. Reacts to sign-in/out in the same tab.
 *
 * `useSyncExternalStore` over a state copy kept in step by an effect: the first render
 * already has the token, and no render ever sees a stale one. */
export function useToken(): string | null {
  return useSyncExternalStore(onTokenChange, getToken, () => null);
}

export interface AccountState {
  account: Account | null;
  loading: boolean;
  /** Why the account could not be read while a token is held (a 401 drops the token, so
   *  this is the server or the network failing, not an expired session). */
  error: unknown;
  hasRole: (...roles: Role[]) => boolean;
}

/** The own account, including roles. Without a token, it's not even requested. */
export function useAccount(): AccountState {
  const token = useToken();
  const query = useMe({
    query: {
      // The token is part of the key on purpose: signing in as someone else must not be
      // answered from the previous account's cache entry, and signing out must not leave
      // the old roles behind. The generated key alone does not know about identity.
      queryKey: ["/api/auth/me", token],
      enabled: Boolean(token),
      // An expired token isn't an error worth retrying.
      retry: false,
    },
  });

  const account = token ? (query.data ?? null) : null;
  return {
    account,
    loading: Boolean(token) && query.isPending,
    error: token ? query.error : null,
    hasRole: (...roles) => Boolean(account && roles.some((r) => account.roles.includes(r))),
  };
}

const NO_ACCESS: EventAccess = { record_results: false, control: false, manage: false };

/** What the signed-in person may do on this event (Story WL-2) — the server's answer,
 *  computed with the permission model, so a race officer of one event sees the
 *  committee's tools there and nowhere else, and one appointed through the series or the
 *  host club sees them too. Never gate an event's tools on `hasRole`: the summary roles
 *  say *somewhere*, not *here*.
 *
 *  The token is part of the key for the same reason as `useAccount`'s: the answer depends
 *  on who asks, and switching accounts must not be answered from the last one's cache. */
export function useEventAccess(eventId: number): EventAccess & { loading: boolean } {
  const token = useToken();
  const query = useGetEventAccess(eventId, {
    query: {
      queryKey: [...getGetEventAccessQueryKey(eventId), token],
      enabled: Boolean(token) && Number.isFinite(eventId),
    },
  });
  if (!token) return { ...NO_ACCESS, loading: false };
  return { ...(query.data ?? NO_ACCESS), loading: query.isPending };
}

