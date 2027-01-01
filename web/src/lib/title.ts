import { useEffect } from "react";
import { useTranslation } from "react-i18next";

import { usePageCrumbs, usePageTitle } from "../components/breadcrumb";

/** The browser tab's title: the page's name, then the site's (REVIEW_2027-01 L.2) — what a
 *  bookmark, the history and a search result show. Without a name, the site's alone. */
export function documentTitle(page: string | null | undefined, site: string): string {
  const name = page?.trim();
  return name && name !== site ? `${name} – ${site}` : site;
}

/** Keeps `document.title` on the page mounted now: the title a `PageHeader` or a
 *  `DepthPage` publishes, else the last crumb a workspace page publishes. Mounted once, in
 *  `SiteShell`, so no page sets it twice and none leaves its own behind. */
export function useDocumentTitle(): void {
  const { t } = useTranslation();
  const page = usePageTitle();
  const crumbs = usePageCrumbs();
  const site = t("siteTitle");
  const name = page ?? crumbs?.at(-1)?.label ?? null;
  useEffect(() => {
    document.title = documentTitle(name, site);
  }, [name, site]);
}
