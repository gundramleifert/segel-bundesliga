import { useQueries } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { getGetLeagueSeasonQueryOptions } from "../../api/generated/sbl";
import { ClubLink } from "../../components/ClubLink";
import { ChapterScroller, type ChapterSpec } from "../../components/site/Chapters";
import { Card, CardRow, Columns, MediaCard, TextCard, tone } from "../../components/site/Cards";
import { Block, DepthPage, useLeagues } from "../../components/site/Frame";
import { Img } from "../../components/site/Media";
import { JsonLd } from "../../components/JsonLd";
import { MEMBER_LEAGUES, boardPhoto, homeOf, useLocalized, useNews, useSiteAbout, type ArticleSummary } from "../../content";
import { sportsOrganization } from "../../lib/jsonLd";
import { actsOf, currentAct, href } from "../../lib/site";
import { useSite } from "../../lib/useSite";
import { NewsTiles } from "./LeagueHome";
import { StateBadge, actDates, useActTitle } from "./shared";

/** `/` — the association's home, a chapter page too: the competitions and what each is
 *  sailing, news, the service for clubs, the association (Story B-14). */
export function AssociationHome() {
  const { t } = useTranslation("site");
  const localized = useLocalized();
  const actTitle = useActTitle();
  const leagues = useLeagues();
  const site = useSite();
  const association = useSiteAbout();
  const board = association?.board ?? [];
  const news = useNews().data ?? [];
  // From the association's home a post opens in its first tag, Verein first (Story R-1).
  const articleHref = (n: ArticleSummary) => href.article(homeOf(n), n.slug);
  const seasons = useQueries({ queries: leagues.map((l) => getGetLeagueSeasonQueryOptions(l.slug)) });

  const chapters: ChapterSpec[] = [
    {
      id: "now",
      label: t("chapters.now"),
      // The page's one h1 names the page; every other chapter is titled with its name.
      title: site?.name ?? "",
      // The competitions in one chapter: what each is sailing now and what each is, on
      // one card — once a list here and the same four leagues as cards in a second one.
      body: (
        <>
        <CardRow columns={4} testId="site-home-now">
          {leagues.map((l, i) => {
            const season = seasons[i]?.data;
            const act = season ? currentAct(actsOf(season)) : null;
            const about = l.about;
            return (
              <li key={l.slug}>
                <Card to={href.league(l.slug)} className="flex h-full flex-col p-5">
                  <p className="text-2xl font-semibold">{l.short_name}</p>
                  {act ? (
                    <p className="mt-2 flex flex-wrap items-center gap-2 text-sm">
                      <span className="font-medium">{actTitle(act)}</span>
                      <StateBadge state={act.state} />
                      <span className="w-full text-muted">{actDates(act)}</span>
                    </p>
                  ) : null}
                  <p className="mt-3 text-sm text-muted">{l.tagline}</p>
                  {about && <p className="mt-2 line-clamp-3 text-sm leading-relaxed text-muted">{localized(about.intro)}</p>}
                </Card>
              </li>
            );
          })}
        </CardRow>
        <CardRow testId="site-home-figures">
          {(["competitions", "clubs", "since"] as const).map((k) => (
            <li key={k}>
              {/* The member clubs' figure opens their list on the association's page (feedback #7). */}
              <Card to={k === "clubs" ? href.about() : undefined} className="h-full p-4" testId={`site-home-figure-${k}`}>
                <p className="text-3xl font-semibold tabular-nums">{t(`home.figures.${k}.value`, { count: leagues.length })}</p>
                <p className="mt-1 text-xs uppercase tracking-widest text-muted">{t(`home.figures.${k}.label`)}</p>
              </Card>
            </li>
          ))}
        </CardRow>
        </>
      ),
    },
    {
      id: "news",
      label: t("chapters.news"),
      title: t("chapters.news"),
      body: <NewsTiles items={news.slice(0, 3)} rest={news.slice(3, 6)} link={articleHref} />,
    },
    {
      id: "clubs",
      label: t("chapters.forClubs"),
      title: t("chapters.forClubs"),
      body: (
        <>
        <TextCard className="text-lg">{association?.service ? localized(association.service) : null}</TextCard>
        <CardRow testId="site-home-services">
          {(["pairing", "results", "live", "waivers", "expenses", "own"] as const).map((k) => (
            <li key={k}>
              <Card className="h-full p-4">
                <p className="font-semibold">{t(`home.services.${k}.title`)}</p>
                <p className="mt-1 text-sm leading-relaxed text-muted">{t(`home.services.${k}.text`)}</p>
              </Card>
            </li>
          ))}
        </CardRow>
        </>
      ),
    },
    {
      id: "about",
      label: t("chapters.about"),
      title: t("chapters.about"),
      more: { to: href.about(), label: t("home.aboutMore") },
      // The text and the board each a card, side by side on a wide screen. Nothing said
      // about the site (its row's `about` empty): no chapter.
      body: association && (
        <Columns>
          <TextCard>
            {association.founded && <p className="text-lg text-foreground">{t("home.founded", { date: localized(association.founded) })}</p>}
            {association.history && <p className="mt-3 leading-relaxed">{localized(association.history)}</p>}
            {association.record && <p className="mt-3 text-sm text-muted">{localized(association.record)}</p>}
          </TextCard>
          {board.length > 0 && (
            <Card className="p-4 sm:p-5">
              <ul className="space-y-3">
                {board.map((b) => {
                  const photo = boardPhoto(b, site?.name ?? "");
                  return (
                    <li key={b.name} className="flex items-center gap-3">
                      <span className="size-12 shrink-0 overflow-hidden rounded-full bg-default">
                        {photo && <Img photo={photo} />}
                      </span>
                      <span className="text-sm">
                        <b className="block">{b.name}</b>
                        <span className="text-muted">{localized(b.role)}</span>
                      </span>
                    </li>
                  );
                })}
              </ul>
            </Card>
          )}
        </Columns>
      ),
    },
  ];
  return (
    <>
      <JsonLd data={sportsOrganization(site?.name ?? "", window.location.origin, leagues)} testId="site-home-json-ld" />
      <ChapterScroller chapters={chapters} />
    </>
  );
}

/** `/about` — the association: history, board, member clubs. */
export function AssociationAboutPage() {
  const { t } = useTranslation("site");
  const localized = useLocalized();
  const site = useSite();
  const association = useSiteAbout();
  const members = useQueries({ queries: MEMBER_LEAGUES.map((l) => getGetLeagueSeasonQueryOptions(l)) });
  // The member leagues' clubs, once — each season names its own (Story B-14).
  // Sorted by abbreviation, as the league office asked (feedback #7).
  const clubs = [
    ...new Map(members.flatMap((m) => m.data?.clubs ?? []).map((c) => [c.id, c])).values(),
  ].sort((a, b) => a.short_name.localeCompare(b.short_name, "de"));
  return (
    <DepthPage league={null} title={site?.name ?? ""} kicker={t("home.aboutKicker")}>
      {association && (
        <>
          <TextCard className="mb-10">
            {association.history && <p className="text-lg leading-relaxed">{localized(association.history)}</p>}
            {association.record && <p className={`mt-3 ${tone.faint}`}>{localized(association.record)}</p>}
          </TextCard>
        </>
      )}
      {(association?.board ?? []).length > 0 && (
        <Block title={t("home.board")}>
          <CardRow>
            {(association?.board ?? []).map((b) => (
              <li key={b.name}>
                <MediaCard image={boardPhoto(b, site?.name ?? "")} aspect="aspect-[4/5]" title={b.name} text={localized(b.role)} />
              </li>
            ))}
          </CardRow>
        </Block>
      )}
      {clubs.length > 0 && (
        <Block title={t("home.members", { count: clubs.length })}>
          <Card className="p-4">
            <ul className={`grid grid-cols-[minmax(0,1fr)] gap-x-8 gap-y-1 text-sm md:grid-cols-2 ${tone.muted}`}>
              {clubs.map((c) => (
                <li key={c.id}>
                  <ClubLink club={c} tip={null} testId={`site-home-member-${c.id}`} className="hover:text-foreground hover:underline">
                    <b className={`inline-block w-24 ${tone.text}`}>{c.short_name}</b>
                    {c.name}
                  </ClubLink>
                </li>
              ))}
            </ul>
          </Card>
        </Block>
      )}
    </DepthPage>
  );
}
