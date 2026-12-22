import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router-dom";

import type { SitePage } from "../../api/types";
import { EditPen } from "../../components/EditPen";
import { RichText } from "../../components/RichText";
import { CardRow, MediaCard, Panel, tone } from "../../components/site/Cards";
import { GatheredNews } from "../../components/site/Gathered";
import { Block, DepthPage } from "../../components/site/Frame";
import { href } from "../../lib/site";
import { photoOf } from "../../lib/sitePages";
import { hasSection } from "../../lib/workspace";
import { useMySpace } from "../me/shared";

/** Whether the reader keeps the site's pages — the office's *Pages* is theirs (Story R-4):
 *  then a page carries the pen that opens its editor. */
function useMayEditPages(): boolean {
  const { space } = useMySpace();
  return hasSection("office", "pages", space.data?.office?.relations ?? []);
}

/** A page of the site's at its own path (Stories R-4, B-24): its picture behind, its title,
 *  its text, and its children, each leading to its own page; a child names its parent. An
 *  editor sees the pen on the text — the edit is on the object, never a button beside it. */
export function SitePageView({ page }: { page: SitePage }) {
  const { t } = useTranslation("site");
  const navigate = useNavigate();
  const mayEdit = useMayEditPages();
  const children = page.children ?? [];
  return (
    <DepthPage league={null} title={page.title} photo={photoOf(page.picture)} subnav={false}>
      {page.parent && (
        <p className="mb-4">
          <Link to={page.parent.path} className={`inline-block text-sm ${tone.chip}`} data-testid="site-page-parent">
            ← {page.parent.title}
          </Link>
        </p>
      )}
      <div className="group relative mb-12">
        <Panel testId="site-page">
          {/* A long address in a legal text breaks rather than widen the page (Story A-10). */}
          <RichText html={page.body} className="[overflow-wrap:anywhere]" testId="site-page-body" />
        </Panel>
        {mayEdit && (
          <EditPen label={t("sitePage.edit")} onPress={() => navigate(`/office/pages/${page.id}`)} testId="site-page-edit" />
        )}
      </div>
      {/* A page editorial marked lists the news gathered from other sites (R-5, B-25). */}
      {page.shows_feeds && <GatheredNews />}
      {children.length > 0 && (
        <Block title={t("sitePage.children")} testId="site-page-children">
          <CardRow>
            {children.map((child) => (
              <li key={child.id}>
                <MediaCard
                  to={href.page(child.slug)}
                  image={photoOf(child.picture)}
                  title={child.title}
                  text={child.preview ?? undefined}
                  testId={`site-page-child-${child.slug}`}
                />
              </li>
            ))}
          </CardRow>
        </Block>
      )}
    </DepthPage>
  );
}
