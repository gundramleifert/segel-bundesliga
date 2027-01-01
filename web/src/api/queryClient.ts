import { QueryClient } from "@tanstack/react-query";

import { onTokenChange } from "./session";

/** The app's one query cache — and it belongs to one person (REVIEW_2027-01 F.4).
 *
 *  Most keys do not name the token (`useAccount` and `useEventAccess` do), so when the token
 *  changes — signing out, signing in, switching to someone else, a dead token dropped at
 *  its first 401 — the cache is reset: nothing fetched for the one before is shown to, or
 *  left in memory for, the next. The pages on screen fetch again with the new token. */
export function makeQueryClient(): QueryClient {
  const client = new QueryClient({
    defaultOptions: {
      queries: {
        // Results and standings change during a matchday, rarely otherwise. Staying fresh
        // for half a minute saves requests while browsing without anything looking stale.
        staleTime: 30_000,
        // A 404 or 403 doesn't get better by retrying.
        retry: (attempt, error) => {
          const status = (error as { status?: number }).status;
          if (status && status >= 400 && status < 500) return false;
          return attempt < 2;
        },
      },
    },
  });
  onTokenChange(() => {
    client.getMutationCache().clear();
    void client.resetQueries();
  });
  return client;
}
