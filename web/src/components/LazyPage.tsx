import { lazy, Suspense, type ComponentType, type ReactNode } from "react";

import { Loading } from "./Blocks";

/** A page loaded with its route, not with the site (REVIEW_2027-01 F.5).
 *
 * The office, my space, the handbook, race control and the pages that create things are
 * for signed-in people only; a guest reading a league's table should not download them.
 * `App.tsx` names each such page once — `const OfficePage = lazyPage(() =>
 * import("./pages/office/Office"), "OfficePage")` — and uses it like any component. A page
 * exported by name keeps its name; `React.lazy` wants a default export, which this
 * supplies. What shows while the chunk loads is `PageSuspense`'s. */
// oxlint-disable-next-line no-explicit-any -- any props: the page's own stay its type
export function lazyPage<M extends Record<K, ComponentType<any>>, K extends keyof M & string>(
  load: () => Promise<M>,
  name: K,
) {
  return lazy<M[K]>(() => load().then((module) => ({ default: module[name] })));
}

/** While a lazy page's chunk — or a namespace of its texts (`i18n/index.ts`) — is on its
 *  way: the same indicator a page shows while its data loads. Placed around each frame's
 *  `Outlet` (`Layout.tsx`), so the frame stays and only the page waits. */
export function PageSuspense({ children }: { children: ReactNode }) {
  return <Suspense fallback={<Loading testId="page-loading" />}>{children}</Suspense>;
}
