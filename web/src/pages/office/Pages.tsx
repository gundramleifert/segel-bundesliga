import { Button } from "@heroui/react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { updatePage, useAdminListPages } from "../../api/generated/sbl";
import { errorText, useAsync, useInvalidate } from "../../api/useApi";
import { AddButton } from "../../components/AddButton";
import { Badge, ErrorMessage, Loading } from "../../components/Blocks";
import { Section } from "../../components/Form";
import { useSite } from "../../lib/useSite";
import { SITE_PAGE_PATHS, pageTree, type PageNode } from "../../lib/sitePages";
import { PublicationBadge } from "../admin/events/PublicationBadge";

/** Story R-4: the league office's *Pages* — every page of the site's, drafts too, as a
 *  tree in its order. ↑ and ↓ move a page among its siblings; ＋ writes a new one; a title
 *  opens the page's editor. The legal notice and the privacy policy are marked: the site
 *  is never without them (Story A-16). */
export function SitePagesAdmin() {
  const { t } = useTranslation("admin");
  const pages = useAsync(useAdminListPages());
  const site = useSite();
  const invalidate = useInvalidate();
  const [moving, setMoving] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);

  /** Moves a page one place among its siblings: the siblings are numbered afresh in their
   *  new order (1, 2, …), and only the pages whose number changed are written. */
  const move = async (node: PageNode, by: -1 | 1) => {
    const order = [...node.siblings];
    const from = order.findIndex((p) => p.id === node.page.id);
    const to = from + by;
    if (to < 0 || to >= order.length) return;
    [order[from], order[to]] = [order[to], order[from]];
    setMoving(true);
    setFailure(null);
    try {
      for (const [index, page] of order.entries()) {
        if ((page.position ?? 0) !== index + 1) await updatePage(page.id, { position: index + 1 });
      }
    } catch (error) {
      setFailure(errorText(error));
    } finally {
      invalidate(...SITE_PAGE_PATHS);
      setMoving(false);
    }
  };

  const legal = (slug: string) =>
    slug === site?.legal_notice?.slug ? t("sitePages.legalNotice") : slug === site?.privacy?.slug ? t("sitePages.privacy") : null;

  return (
    <Section
      title={t("sitePages.title")}
      testId="site-pages"
      action={<AddButton label={t("sitePages.newButton")} to="/office/pages/new" testId="site-pages-new-button" />}
    >
      <p className="text-sm text-muted">{t("sitePages.hint")}</p>
      {pages.loading && <Loading testId="site-pages-loading" />}
      {pages.error && <ErrorMessage text={pages.error} testId="site-pages-error" />}
      {failure && <ErrorMessage text={failure} testId="site-pages-move-error" />}
      {pages.data && (
        <ul className="divide-y divide-separator" data-testid="site-pages-list" aria-busy={moving || undefined}>
          {pageTree(pages.data).map((node) => {
            const { page, depth, siblings } = node;
            const index = siblings.findIndex((p) => p.id === page.id);
            const role = legal(page.slug);
            return (
              <li
                key={page.id}
                data-testid={`site-pages-row-${page.slug}`}
                data-slug={page.slug}
                data-depth={depth}
                className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2"
                style={{ paddingLeft: `${depth * 1.5}rem` }}
              >
                <span className="min-w-0 flex-1">
                  <Link
                    to={`/office/pages/${page.id}`}
                    className="font-medium underline-offset-2 hover:underline"
                    data-testid={`site-pages-link-${page.slug}`}
                  >
                    {depth > 0 && <span aria-hidden className="mr-1 text-faint">↳</span>}
                    {page.title}
                  </Link>
                  <span className="ml-2 break-all text-xs text-muted">/{page.slug}</span>
                </span>
                <span className="flex flex-wrap items-center gap-1">
                  {role && <Badge tone="brand" testId={`site-pages-legal-${page.slug}`}>{role}</Badge>}
                  <PublicationBadge published={page.published} testId={`site-pages-state-${page.slug}`} />
                </span>
                <span className="flex gap-1">
                  <Button
                    size="sm"
                    variant="ghost"
                    isIconOnly
                    aria-label={t("sitePages.up", { title: page.title })}
                    isDisabled={moving || index === 0}
                    onPress={() => void move(node, -1)}
                    data-testid={`site-pages-up-${page.slug}`}
                  >
                    ↑
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    isIconOnly
                    aria-label={t("sitePages.down", { title: page.title })}
                    isDisabled={moving || index === siblings.length - 1}
                    onPress={() => void move(node, 1)}
                    data-testid={`site-pages-down-${page.slug}`}
                  >
                    ↓
                  </Button>
                </span>
              </li>
            );
          })}
        </ul>
      )}
      {pages.data?.length === 0 && <p className="text-sm text-muted" data-testid="site-pages-empty">{t("sitePages.empty")}</p>}
    </Section>
  );
}
