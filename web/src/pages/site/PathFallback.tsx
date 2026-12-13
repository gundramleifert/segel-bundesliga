import { Navigate, useLocation } from "react-router-dom";

import { useGetPage, useOldAddress } from "../../api/generated/sbl";
import type { SitePage } from "../../api/types";
import { Loading } from "../../components/Blocks";
import { Panel } from "../../components/site/Cards";
import { DepthPage, PageLoading } from "../../components/site/Frame";
import { RichText } from "../../components/RichText";
import { href } from "../../lib/site";

/** An address none of the app's routes knows (Stories R-4, A-17, B-24), in this order: a
 *  page of the site's at `/<slug>` (`/impressum`, `/satzung`) — published only, a draft is
 *  a 404 like any unknown path —, else an old address the site once had (a WordPress
 *  permalink, a page's former path), followed; else home, as before. Where a league's
 *  free segment or the catch-all would have sent someone home, they come here. */
export function PathFallback() {
  const { pathname } = useLocation();
  const segments = pathname.split("/").filter(Boolean);
  const slug = segments.length === 1 ? decodeURIComponent(segments[0]) : "";
  const page = useGetPage(slug, { query: { enabled: !!slug, retry: false } });
  const askOld = !slug || page.error?.status === 404;
  const old = useOldAddress({ path: pathname }, { query: { enabled: askOld, retry: false } });
  if ((slug && page.isLoading) || (askOld && old.isLoading)) {
    return <PageLoading><Loading testId="site-path-loading" /></PageLoading>;
  }
  if (page.data) return <SitePageView page={page.data} />;
  if (old.data) return <Navigate to={old.data.to} replace />;
  return <Navigate to={href.home()} replace />;
}

/** A page of the site's, at its own path. Deliberately plain — its title over its
 *  picture, the text on a panel; the club home's depth page (Story B-24) builds on it. */
export function SitePageView({ page }: { page: SitePage }) {
  return (
    <DepthPage league={null} title={page.title} subnav={false}>
      <Panel testId="site-page">
        {/* A long address in a legal text breaks rather than widen the page (Story A-10). */}
        <RichText html={page.body} className="[overflow-wrap:anywhere]" testId="site-page-body" />
      </Panel>
    </DepthPage>
  );
}
