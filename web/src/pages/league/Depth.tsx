import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useParams } from "react-router-dom";

import { useGetSeriesTable, useListSeriesDocuments } from "../../api/generated/sbl";
import { PostKind, type LeagueSeason, type Series } from "../../api/types";
import { useAsync } from "../../api/useApi";
import { Async } from "../../components/Async";
import { Crest } from "../../components/Crest";
import { StandingsTable } from "../../components/StandingsTable";
import { Card, CardRow, Columns, MediaCard, Panel, TagChips, TextCard, tone } from "../../components/site/Cards";
import { JsonLd } from "../../components/JsonLd";
import { Block, DepthPage, Expand, PageLoading } from "../../components/site/Frame";
import { NotFound } from "../../components/site/NotFound";
import { ErrorMessage, Loading } from "../../components/Blocks";
import { YouTubePlayer } from "../../components/site/Media";
import { Gallery } from "../../components/site/Gallery";
import {
  PRESS_CONTACT,
  ASSOCIATION_NAME,
  articleOf,
  homeOf,
  tableMarks,
  useArticle,
  useGallery,
  useLeagueAbout,
  useLocalized,
  useNews,
  usePress,
  useVideos,
  type ArticleSummary,
  type Paged,
  type TableMarks,
} from "../../content";
import { formatDate, locationText } from "../../lib/format";
import { newsArticle } from "../../lib/jsonLd";
import { currentAct, href, seasonStarted } from "../../lib/site";
import { EnteredTeams, SeasonActs } from "./PreSeason";
import { RichText } from "../../components/RichText";
import { ArticleView } from "./ArticleView";
import { Documents } from "./act/NoticeBoard";
import { Dotted, HostedBy, LeagueGate, StateBadge, actDates, divisionName, useActTitle, type LeagueYear } from "./shared";

// The depth pages behind a league's chapters (Story B-14), each a `DepthPage`.

const kickerOf = ({ league, year }: LeagueYear) => (year ? `${league.short_name} · ${year}` : league.short_name);

// ---------------------------------------------------------------- standings

/** `/:league/standings` and `/:league/:year/standings` — every division's full table. */
export function StandingsPage() {
  const { t } = useTranslation("site");
  return (
    <LeagueGate keepPrevious>
      {(data) => {
        const { league, season, acts, year, stale } = data;
        // Before the first race only the season: no table of zeros (Story B-14).
        const before = season.series.length > 0 && !seasonStarted(season);
        return (
          <DepthPage
            league={league}
            title={before && year ? t("chapters.seasonOf", { year }) : t("pages.standings")}
            kicker={kickerOf(data)}
            busy={stale}
          >
            {before ? (
              <div data-testid="site-pre-season">
                <TextCard className="mb-6">{t("preSeason.note")}</TextCard>
                {/* Where the table will be: the clubs entered so far. */}
                <Block title={t("preSeason.clubs")}>
                  <EnteredTeams series={season.series} events={season.events} wide />
                </Block>
                {acts.length > 0 && (
                  <Block title={t("season.matchdays", { term: league.event_term })}>
                    <SeasonActs league={league} acts={acts} year={year} titled={false} />
                  </Block>
                )}
              </div>
            ) : season.series.length ? (
              // One division under the other: with a column per act, two tables side by
              // side left each too narrow to read.
              <>
                {season.series.map((s) => (
                  <Block key={s.id} title={s.name} testId={`site-standings-${s.slug}`}>
                    <Panel>
                      <DivisionTable series={s} marks={tableMarks(league.slug, s.level)} league={league.slug} year={year} />
                    </Panel>
                  </Block>
                ))}
              </>
            ) : (
              <TextCard>{t("standings.noSeries")}</TextCard>
            )}
            {season.years.length > 1 && (
              <Block title={t("standings.archive")}>
                <ul className="flex flex-wrap gap-2 text-sm">
                  {season.years.map((y) => (
                    <li key={y}>
                      <Link data-testid={`site-standings-archive-${y}`}
                        to={href.standings(league.slug, y)}
                        className={`block ${y === year ? tone.chipOn : tone.chip}`}
                      >
                        {y}
                      </Link>
                    </li>
                  ))}
                </ul>
              </Block>
            )}
          </DepthPage>
        );
      }}
    </LeagueGate>
  );
}

function DivisionTable({ series, marks, league, year }: { series: Series; marks: TableMarks; league: string; year: number | null }) {
  const { t } = useTranslation("site");
  const table = useAsync(useGetSeriesTable(series.id));
  return (
    <Async state={table} testId={`site-table-${series.slug}`}>
      {(data) =>
        data.rows.every((r) => (r.events_sailed ?? 0) === 0) ? (
          <p className="text-muted">{t("standings.notYet")}</p>
        ) : (
          // A table wider than a phone scrolls here, not the page (Story A-10).
          <div className="panel-scroll">
            <StandingsTable
              data={data}
              marks={marks}
              testId="site-standings"
              actHref={(event) =>
                year && event.matchday != null ? href.act(league, year, `act-${event.matchday}`, "results") : href.event(event.id)
              }
            />
          </div>
        )
      }
    </Async>
  );
}

// ---------------------------------------------------------------- season

/** `/:league/season` — every act of the year, expanding to its details and its tabs. */
export function SeasonPage() {
  const { t } = useTranslation("site");
  const actTitle = useActTitle();
  return (
    <LeagueGate>
      {(data) => {
        const { league, acts, year } = data;
        return (
          <DepthPage league={league} title={t("pages.season")} kicker={kickerOf(data)}>
            <Block title={t("season.matchdays", { term: league.event_term })}>
              {!acts.length && <TextCard>{t("season.empty")}</TextCard>}
              {acts.length > 0 && <Card className="px-4">
              {acts.map((act) => (
                <Expand
                  key={act.slug}
                  testId="site-season-act"
                  open={act.state === "next" || act.state === "live"}
                  summary={
                    <span className="flex items-center gap-4">
                      <span className={`w-32 shrink-0 text-sm ${tone.faint}`}>{actDates(act)}</span>
                      <span className="min-w-0 flex-1 truncate font-medium">{actTitle(act)}</span>
                      <StateBadge state={act.state} />
                    </span>
                  }
                >
                  <p>
                    <Dotted
                      parts={[
                        locationText(act.first),
                        act.first.host_club && <HostedBy key="host" club={act.first.host_club} />,
                        act.events.map(divisionName).join(" · "),
                      ]}
                    />
                  </p>
                  {year && (
                    <div className="mt-3 flex flex-wrap gap-2">
                      {(["notice-board", "results", "pairing", "crews", "live"] as const).map((tab) => (
                        <Link data-testid={`site-season-act-${act.slug}-${tab}`}
                          key={tab}
                          to={href.act(league.slug, year, act.slug, tab)}
                          className={tone.chip}
                        >
                          {t(`tabs.${tab}`)}
                        </Link>
                      ))}
                    </div>
                  )}
                </Expand>
              ))}
              </Card>}
            </Block>
          </DepthPage>
        );
      }}
    </LeagueGate>
  );
}

// ---------------------------------------------------------------- notice board

/** `/:league/notice-board` — the season's documents, per division as Manage2Sail has them
 *  (Story A-14); the act's own notices are on its page. */
export function NoticeBoardPage() {
  const { t } = useTranslation("site");
  const actTitle = useActTitle();
  return (
    <LeagueGate>
      {(data) => {
        const { league, acts, year } = data;
        const act = currentAct(acts);
        return (
          <DepthPage league={league} title={t("noticeBoard.season")} kicker={kickerOf(data)}>
            <TextCard className="mb-8">
              {t("noticeBoard.intro")}{" "}
              {act && year && (
                <Link data-testid="site-notice-board-act-link" to={href.act(league.slug, year, act.slug, "notice-board")} className={tone.link}>
                  {t("noticeBoard.ofAct", { act: actTitle(act) })} →
                </Link>
              )}
            </TextCard>
            {!data.season.series.length && <TextCard>{t("noticeBoard.none")}</TextCard>}
            {data.season.series.map((s) => (
              <Block key={s.id} title={s.name} testId={`site-season-documents-${s.slug}`}>
                <SeasonDocuments series={s} />
              </Block>
            ))}
          </DepthPage>
        );
      }}
    </LeagueGate>
  );
}

function SeasonDocuments({ series }: { series: LeagueSeason["series"][number] }) {
  const { t } = useTranslation("site");
  const documents = useAsync(useListSeriesDocuments(series.id));
  return (
    <Async state={documents} testId={`site-season-document-list-${series.slug}`} empty={t("noticeBoard.none")}>
      {(docs) => (
        <Card className="p-4">
          <Documents docs={docs} testId="site-season-document" />
        </Card>
      )}
    </Async>
  );
}

// ---------------------------------------------------------------- clubs

/** `/:league/clubs` — the clubs of each division, each leading to its own page. */
export function ClubsPage() {
  const { t } = useTranslation("site");
  return (
    <LeagueGate>
      {(data) => (
        <DepthPage league={data.league} title={t("pages.clubs")} kicker={kickerOf(data)}>
          {!data.season.series.length && <TextCard>{t("clubs.none")}</TextCard>}
          {data.season.series.map((s) => (
            <Block key={s.id} title={s.name}>
              <DivisionClubs series={s} />
            </Block>
          ))}
        </DepthPage>
      )}
    </LeagueGate>
  );
}

function DivisionClubs({ series }: { series: LeagueSeason["series"][number] }) {
  const { t } = useTranslation("site");
  const clubs = series.clubs ?? [];
  if (!clubs.length) return <TextCard>{t("clubs.none")}</TextCard>;
  return (
    <CardRow columns={6} testId={`site-clubs-${series.slug}`}>
      {clubs.map((club) => (
        <li key={club.id}>
          <Card to={href.club(club.id)} className="flex h-full flex-col items-center gap-2 p-4 text-center">
            <Crest src={club.logo_url} short={club.short_name} />
            <span className={`line-clamp-2 text-xs ${tone.muted}`}>{club.name}</span>
          </Card>
        </li>
      ))}
    </CardRow>
  );
}

// ---------------------------------------------------------------- news

export function NewsPage() {
  const { t } = useTranslation("site");
  return (
    <LeagueGate>
      {({ league }) => (
        <DepthPage league={league} title={t("pages.news")} kicker={league.short_name}>
          <NewsGrid league={league.slug} />
        </DepthPage>
      )}
    </LeagueGate>
  );
}

function NewsGrid({ league }: { league: string }) {
  const { t } = useTranslation("site");
  const news = useNews(league);
  return (
    <Async state={news} testId="site-news">
      {(items) => (
        <>
          <NewsCards items={items} link={(n) => href.article(league, n.slug)} />
          <MoreButton list={news} label={t("news.older")} testId="site-news-more-button" />
        </>
      )}
    </Async>
  );
}

/** The next page of a paged list, while there is one (Story R-1). */
function MoreButton<T>({ list, label, testId }: { list: Paged<T>; label: string; testId: string }) {
  if (!list.hasMore) return null;
  return (
    <p className="mt-6 text-center">
      <button
        type="button"
        onClick={list.more}
        disabled={list.loadingMore}
        className="rounded-full bg-default px-5 py-2 text-sm font-medium text-foreground backdrop-blur hover:bg-default-hover disabled:opacity-60"
        data-testid={testId}
      >
        {label}
      </button>
    </p>
  );
}

/** Articles as cards: picture, date, title, teaser — each leading to its own page. */
/** News cards, each opening where `link` says — a league's page keeps its league. */
function NewsCards({ items, link }: { items: ArticleSummary[]; link: (n: ArticleSummary) => string }) {
  return (
    <CardRow>
      {items.map((n) => (
        <li key={n.slug}>
          <MediaCard
            to={link(n)}
            chips={<TagChips association={n.association} leagues={n.leagues} />}
            image={n.photo}
            kicker={formatDate(n.date)}
            title={n.title}
            text={n.teaser}
            testId={`site-news-${n.slug}`}
          />
        </li>
      ))}
    </CardRow>
  );
}

/** `/:league/news/:slug` — one article in a league: the lead, the text, who wrote
 *  it, and the league's next articles. */
export function ArticlePage() {
  return <LeagueGate>{({ league }) => <Article league={league} />}</LeagueGate>;
}

/** `/news/:slug` — the association's article, under the association's frame (Story R-1):
 *  a post tagged with the association never borrows a league's. */
export function AssociationArticlePage() {
  return <Article league={null} />;
}

function Article({ league }: { league: LeagueSeason["league"] | null }) {
  const { t } = useTranslation("site");
  const { slug } = useParams();
  const { data: post, loading, error, notFound } = useArticle(slug);
  const article = post ? articleOf(post) : null;
  const more = (useNews(league?.slug).data ?? []).filter((n) => n.slug !== slug).slice(0, 3);
  // Back to the league's news, or to the home page, which has the association's.
  const back = league ? href.news(league.slug) : href.home();
  // A related article opens in this league — or, under the association, in its first tag.
  const link = (n: ArticleSummary) => href.article(league ? league.slug : homeOf(n), n.slug);
  // An unknown or withdrawn article is not found (Story B-27); a failure says so.
  if (notFound) return <NotFound />;
  if (loading) return <PageLoading><Loading testId="site-article-loading" /></PageLoading>;
  if (error || !post || !article) return <PageLoading><ErrorMessage text={error ?? ""} testId="site-article-error" /></PageLoading>;
  return (
    // Under the association no sub-menu: the home page has none either (Story R-1).
    <DepthPage
      league={league}
      title={article.title}
      kicker={`${t("pages.news")} · ${formatDate(article.date)}`}
      photo={article.photo}
      subnav={league ? undefined : false}
    >
      <JsonLd
        data={newsArticle(post, window.location.origin + href.article(league ? league.slug : homeOf(article), post.slug), ASSOCIATION_NAME)}
        testId="site-article-json-ld"
      />
      <ArticleView post={post} />
      <p className="-mt-6 mb-12 text-center">
        <Link to={back} className={`font-medium ${tone.link}`} data-testid="site-article-back">
          ← {t("news.more")}
        </Link>
      </p>
      {more.length > 0 && (
        <Block title={t("news.related")} more={{ to: back, label: t("news.more") }} testId="site-article-related">
          <NewsCards items={more} link={link} />
        </Block>
      )}
    </DepthPage>
  );
}

// ---------------------------------------------------------------- media

export function MediaPage() {
  const { t } = useTranslation("site");
  return (
    <LeagueGate>
      {({ league }) => (
        <DepthPage league={league} title={t("media.page")} kicker={league.short_name}>
          <MediaContent league={league.slug} />
        </DepthPage>
      )}
    </LeagueGate>
  );
}

export function MediaContent({ league, limit }: { league: string; limit?: number }) {
  const { t } = useTranslation("site");
  const videos = useVideos(league);
  const gallery = useGallery(league, limit ? limit + 1 : undefined);
  return (
    <>
      {/* No videos, no section — not an empty one (decided 2026-11-18). */}
      {!!videos.data?.length && (
        <Block title={t("media.videos")} testId="site-videos">
          <CardRow>
            {videos.data.slice(0, limit).map((v) => (
              <li key={v.id}>
                <YouTubePlayer id={v.id} title={v.title} />
              </li>
            ))}
          </CardRow>
        </Block>
      )}
      <Block title={t("media.photos")} testId="site-media-photos">
        <Async state={gallery} testId="site-gallery" empty={t("media.none")}>
          {(photos) => (
            <>
              <Gallery photos={limit ? photos.slice(0, limit + 1) : photos} />
              {!limit && <MoreButton list={gallery} label={t("media.morePhotos")} testId="site-media-more-button" />}
            </>
          )}
        </Async>
      </Block>
    </>
  );
}

// ---------------------------------------------------------------- press

/** `/:league/press` and `/:league/press/:slug` — the press centre; a release's own address
 *  opens it with that release unfolded (REVIEW_2027-01 L.3). */
export function PressPage() {
  const { t } = useTranslation("site");
  const { slug } = useParams();
  const named = useArticle(slug);
  if (slug && (named.notFound || (named.data && named.data.kind !== PostKind.press))) return <NotFound />;
  return (
    <LeagueGate>
      {({ league }) => (
        <DepthPage league={league} title={t("press.page")} kicker={league.short_name}>
          <Columns split="twoToOne">
            <Block title={t("press.releases")}>
              <Card className="px-4">
                <Releases league={league.slug} named={slug ? (named.data ? articleOf(named.data) : null) : undefined} />
              </Card>
            </Block>
            <div>
              {(["kit", "photos", "accreditation"] as const).map((key) => (
                <Card key={key} className="mb-3 p-4">
                  <p className={`font-semibold ${tone.text}`}>{t(`press.${key}`)}</p>
                  <p className={`text-sm ${tone.muted}`}>{t(`press.${key}Text`)}</p>
                </Card>
              ))}
              <Card className="mb-3 p-4">
                <p className={`font-semibold ${tone.text}`}>{t("press.contact")}</p>
                <p className={`text-sm ${tone.muted}`}>{PRESS_CONTACT}</p>
              </Card>
            </div>
          </Columns>
        </DepthPage>
      )}
    </LeagueGate>
  );
}

/** The league's releases, newest first. Without a release named in the address the newest
 *  is open; with one, that one — on top, if it is older than the pages read so far
 *  (`named`: `undefined` none named, `null` still on its way). */
function Releases({ league, named }: { league: string; named?: ArticleSummary | null }) {
  const { t } = useTranslation("site");
  const press = usePress(league);
  const navigate = useNavigate();
  const open = (release: ArticleSummary) =>
    navigate(href.release(league, release.slug), { replace: true, state: { keepScroll: true } });
  return (
    <Async state={press} testId="site-press">
      {(items) => {
        const extra = named && !items.some((p) => p.slug === named.slug) ? [named] : [];
        return (
          <>
            {[...extra, ...items].map((p, i) => (
              <Release
                key={p.slug}
                release={p}
                open={named === undefined ? i === 0 : p.slug === named?.slug}
                onOpen={() => open(p)}
              />
            ))}
            <MoreButton list={press} label={t("press.older")} testId="site-press-more-button" />
          </>
        );
      }}
    </Async>
  );
}

/** One release: its date and title, and its text read once it is opened — the list does
 *  not carry the text (Story R-1). Opening it puts its own address in the bar (L.3). */
function Release({ release, open, onOpen }: { release: ArticleSummary; open: boolean; onOpen: () => void }) {
  const [opened, setOpened] = useState(open);
  return (
    <Expand
      open={open}
      onOpen={onOpen}
      onToggle={(isOpen) => isOpen && setOpened(true)}
      testId={`site-press-release-${release.slug}`}
      summary={
        <span className="flex items-baseline gap-4">
          <span className={`w-28 shrink-0 text-sm ${tone.faint}`}>{formatDate(release.date)}</span>
          <span className="font-medium">{release.title}</span>
        </span>
      }
    >
      {opened && <ReleaseText slug={release.slug} />}
    </Expand>
  );
}

function ReleaseText({ slug }: { slug: string }) {
  const article = useArticle(slug);
  return (
    <Async state={article} testId={`site-press-text-${slug}`}>
      {(a) => <RichText html={a.body} testId={`site-press-text-${slug}`} />}
    </Async>
  );
}

// ---------------------------------------------------------------- about

/** `/:league/about` — what the league is and what is at stake. */
export function LeagueAboutPage() {
  const { t } = useTranslation("site");
  const localized = useLocalized();
  const { league: slug = "" } = useParams();
  const about = useLeagueAbout(slug).data;
  return (
    <LeagueGate>
      {({ league }) => (
        <DepthPage league={league} title={t("about.title", { league: league.short_name })} kicker={league.name}>
          {about ? (
            <>
              <TextCard className="mb-10 text-lg leading-relaxed">{localized(about.intro)}</TextCard>
              <Block title={t("about.stake")}>
                <CardRow>
                  {about.facts.map((f) => (
                    <li key={f.en}>
                      <Card className={`h-full p-4 text-sm leading-relaxed ${tone.muted}`}>{localized(f)}</Card>
                    </li>
                  ))}
                </CardRow>
              </Block>
            </>
          ) : (
            <TextCard className="text-lg leading-relaxed">{league.tagline ?? league.name}</TextCard>
          )}
        </DepthPage>
      )}
    </LeagueGate>
  );
}

