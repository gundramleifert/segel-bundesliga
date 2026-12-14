import { useTranslation } from "react-i18next";

import { useGetSite, useListPages } from "../../api/generated/sbl";
import type { Site, SitePageSummary } from "../../api/types";
import { Loading } from "../../components/Blocks";
import { ChapterScroller, type ChapterSpec } from "../../components/site/Chapters";
import { Columns, MediaCard, TextCard } from "../../components/site/Cards";
import { GatheredHeadlines } from "../../components/site/Gathered";
import { PageLoading } from "../../components/site/Frame";
import { homeOf, useNews, type ArticleSummary } from "../../content";
import { href } from "../../lib/site";
import { AssociationHome } from "../league/Home";
import { NewsTiles } from "../league/LeagueHome";
import { photoOf } from "../../lib/sitePages";

/** `/` — derived from the site's settings, never switched (docs/club-site-architecture.md):
 *  a club's home while they name a club (Story B-24), else the association's, as it was
 *  (B-14). A failed settings request keeps the association's home. */
export function SiteHome() {
  const site = useGetSite({ query: { staleTime: Infinity, refetchOnWindowFocus: false } });
  if (site.isPending) return <PageLoading><Loading testId="site-home-loading" /></PageLoading>;
  return site.data?.club ? <ClubHome site={site.data} /> : <AssociationHome />;
}

/** A club's home page (Story B-24): a chapter page as a league's is — one chapter per top
 *  page (its picture, its preview, *more* → its page) and the news, three headlines then
 *  *more news*. The first chapter's title is the site's name, the page's one `h1`. */
function ClubHome({ site }: { site: Site }) {
  const { t } = useTranslation("site");
  const pages = useListPages({ query: { staleTime: 60_000 } });
  const news = useNews();
  if (pages.isPending) return <PageLoading><Loading testId="site-home-loading" /></PageLoading>;
  const top = (pages.data ?? []).filter((p) => p.parent_id == null);
  const articles = news.data ?? [];
  // From a club's home a post opens at `/news/<slug>`: it has no league (Story R-1).
  const articleHref = (n: ArticleSummary) => href.article(homeOf(n), n.slug);

  const chapters: ChapterSpec[] = top.map((page, i) => ({
    id: `page-${page.slug}`,
    label: page.title,
    title: i === 0 ? site.name : page.title,
    more: { to: href.page(page.slug), label: t("sitePage.more") },
    body: <PageChapter page={page} heading={i === 0} />,
  }));
  if (articles.length) {
    chapters.push({
      id: "news",
      label: t("chapters.news"),
      title: chapters.length ? t("chapters.news") : site.name,
      more: { to: href.siteNews(), label: t("news.more") },
      body: <NewsTiles items={articles.slice(0, 3)} link={articleHref} />,
    });
  }
  // A site with nothing yet still has its name on its home page.
  if (!chapters.length) chapters.push({ id: "home", label: site.short_name, title: site.name, body: <></> });
  return <ChapterScroller chapters={chapters} photo={top.map((p) => photoOf(p.picture)).find(Boolean)} />;
}

/** One top page as a chapter: its picture beside its preview — the first page's title
 *  heading its card, since the chapter is titled with the site's name. A page that lists
 *  the news gathered from other sites shows the three newest headlines too (B-25). */
function PageChapter({ page, heading }: { page: SitePageSummary; heading: boolean }) {
  const photo = photoOf(page.picture);
  const preview = (heading || page.preview) && (
    <TextCard className="text-lg" testId={`site-chapter-page-${page.slug}-preview`}>
      {heading && <h2 className="mb-2 text-2xl font-semibold text-foreground">{page.title}</h2>}
      {page.preview && <p className="leading-relaxed">{page.preview}</p>}
    </TextCard>
  );
  const text = page.shows_feeds ? (
    <div className="grid content-start gap-4">
      {preview}
      <GatheredHeadlines testId={`site-chapter-page-${page.slug}-gathered`} />
    </div>
  ) : (
    preview
  );
  if (!photo) return <>{text}</>;
  return (
    <Columns>
      <MediaCard image={photo} aspect="aspect-[3/2]" />
      {text || <span />}
    </Columns>
  );
}
