// The site's editorial content — news, press, media, documents, the about texts.
//
// **News and press releases come from the API** — editorial writes them on the site
// (Story R-1). The rest is **static for now, shaped for an API later** (Story B-14):
// whether documents are the official notice board is an open question of issue #14. So
// every page reads its content through a hook that returns what a generated query returns
// — `{ data, error, loading }` — and renders it through `Async`; the day an endpoint
// exists, the hook's body becomes a generated query and no page changes.
//
// Content is data, not interface copy: an article stays in the language it was written
// in. The texts that describe the leagues and the site are rows (`GET /api/site`'s
// `about`, a league's `about`), given in both languages because they stand where
// interface copy would.

import { keepPreviousData, useQueries, type QueryKey, type UseQueryOptions } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";

import {
  getListFeedItemsQueryOptions,
  getListLeagueMediaQueryOptions,
  getListPostsQueryOptions,
  useGetPost,
  useListLeagueMedia,
} from "../api/generated/sbl";
import type { PageFeedItemOut } from "../api/generated/model/pageFeedItemOut";
import type { PagePostSummary } from "../api/generated/model/pagePostSummary";
import type { PagePublicPicture } from "../api/generated/model/pagePublicPicture";
import type { PublicPicture } from "../api/generated/model/publicPicture";
import type { ApiError } from "../api/http";
import { PostKind, type GatheredItem, type Post, type PostSummary } from "../api/types";
import { errorText, useAsync, type AsyncState } from "../api/useApi";
import type { BoardMember } from "../api/generated/model/boardMember";
import type { SiteAbout } from "../api/generated/model/siteAbout";
import { useSite } from "../lib/useSite";
import type { Photo } from "./photos";

export type { Photo } from "./photos";

/** A text in both of the site's languages. */
export type Localized = { en: string; de: string };

/** The text in the reader's language, falling back to English. */
export function useLocalized() {
  const { i18n } = useTranslation();
  const german = i18n.language?.startsWith("de");
  return (text: Localized) => (german ? text.de : text.en);
}

const ready = <T,>(data: T): AsyncState<T> => ({ data, error: null, loading: false });

// ---------------------------------------------------------------- the site
//
// What a league is and what is at stake is the league's own `about` (`League.about`).

/** What the site says about itself on its home page — founding, history, record, its
 *  service, its board — from its settings row (Story A-16): content, never code. Null
 *  while it loads and on a site that says nothing; the chapters are then left out. */
export function useSiteAbout(): SiteAbout | null {
  return useSite()?.about ?? null;
}

/** A board member's portrait as a photo, credited to the site whose picture it is. */
export function boardPhoto(member: BoardMember, credit: string): Photo | undefined {
  if (!member.photo) return undefined;
  return { src: member.photo.src, srcset: member.photo.srcset ?? undefined, alt: member.name, credit, license: "", page: "" };
}

/** Where a table marks promotion, relegation and requalification — the league's rules,
 *  per division (`Series.level`). Content for now; it belongs to the series' rules
 *  (`Series.scoring`) once someone needs to change it without a release. */
export type TableMarks = { promotion?: number; relegation?: number; requalify?: [number, number] };

const TABLE_MARKS: Record<string, Record<number, TableMarks>> = {
  // The 1. Liga's last four and the 2. Liga's 13–18 requalify in the DSL-Pokal — nobody
  // goes straight down (the league office, 2026-12-22: "Relegation" was the cup's old
  // name); the 2. Liga's first four go up.
  "1-liga": { 1: { requalify: [15, 18] } },
  "2-liga": { 2: { promotion: 4, requalify: [13, 18] } },
};

export const tableMarks = (league: string, level: number | null | undefined): TableMarks =>
  (level != null && TABLE_MARKS[league]?.[level]) || {};

// ---------------------------------------------------------------- news and press

/** An article as a list shows it — a card or a line. Written by editorial on the site
 *  (Story R-1) — the hooks below read `GET /api/posts` and turn a post into this shape.
 *  The text is not here: a list does not carry it, the article's own page reads it. */
export type ArticleSummary = {
  slug: string;
  title: string;
  date: string;
  /** The leagues it is tagged with, in their order (Story R-1). */
  leagues: { slug: string; name: string }[];
  /** Tagged with the association — the chip *Verein*. */
  association: boolean;
  teaser: string;
  /** None when the post has none (decided 2026-10-23: no picture stands in). */
  photo?: Photo;
  /** Written to fill the page, not real news — the article says so (Story B-14). */
  example?: boolean;
};

/** An article as its own page shows it. */
export type Article = ArticleSummary & {
  /** HTML from the editor, cleaned by the server on every write — shown as it is. */
  body: string;
  author?: string;
};

/** A post's own picture — none when it has none: the card and the article then go without
 *  one rather than borrowing a picture the post is not about. */
function postPhoto(post: PostSummary): Photo | undefined {
  if (!post.photo_url) return undefined;
  return {
    src: post.photo_url,
    srcset: post.photo_srcset ?? undefined,
    alt: post.title,
    credit: post.photo_credit ?? "",
    license: "",
    page: "",
  };
}

function toSummary(post: PostSummary): ArticleSummary {
  return {
    slug: post.slug,
    title: post.title,
    date: post.published_on,
    leagues: (post.leagues ?? []).map((l) => ({ slug: l.slug, name: l.short_name })),
    association: post.association ?? false,
    teaser: post.teaser ?? "",
    photo: postPhoto(post),
    example: post.example,
  };
}

/** Where a post opens from the home page (Story R-1): tagged *Verein* (or not at all),
 *  under the association (null); else under its first league, in the leagues' order. */
export function homeOf(post: { association: boolean; leagues: { slug: string }[] }): string | null {
  return post.association ? null : (post.leagues[0]?.slug ?? null);
}

/** A post as its own page shows it — also what editorial's preview renders. */
export function articleOf(post: Post): Article {
  return {
    ...toSummary(post),
    body: post.body,
    author: post.author ?? undefined,
  };
}

/** A list read a page at a time (Story R-1: the news page reaches every post, not only
 *  the newest fifty). `more()` asks for the next page; the pages already read stay. */
export type Paged<T> = AsyncState<T[]> & {
  total: number;
  hasMore: boolean;
  loadingMore: boolean;
  more: () => void;
};

type PageOf = { items: unknown[]; total: number };

/** One query per page read so far, their items joined. ``key`` names the list: when it
 *  changes — another league — reading starts again from the first page. */
function usePages<P extends PageOf, R>(
  key: string,
  query: (offset: number) => UseQueryOptions<P, ApiError, P, QueryKey>,
  size: number,
  map: (item: P["items"][number]) => R,
): Paged<R> {
  const { t } = useTranslation();
  const [read, setRead] = useState({ key, pages: 1 });
  const pages = read.key === key ? read.pages : 1;
  const results = useQueries({
    queries: Array.from({ length: pages }, (_, page) => ({ ...query(page * size), placeholderData: keepPreviousData })),
  });
  const first = results[0];
  // Keyed on when each page last changed, so a page gets the same array back until one
  // does — the number of pages varies, and a dependency list may not.
  const stamp = results.map((r) => r.dataUpdatedAt).join();
  const items = useMemo(() => results.flatMap((r) => r.data?.items ?? []).map(map), [stamp, map]);
  const total = first?.data?.total ?? 0;
  return {
    data: first?.data ? items : null,
    error: first?.isError ? errorText(first.error, t("errors.loadFailed")) : null,
    loading: !!first?.isPending,
    total,
    hasMore: items.length < total,
    loadingMore: results.slice(1).some((r) => r.isPending),
    more: () => setRead({ key, pages: pages + 1 }),
  };
}

/** Whether a list has answered, and with nothing — not while it loads, not when it failed:
 *  what leaves an empty chapter out (decided 2026-11-18). */
export const answeredEmpty = (list: Paged<unknown>) => !list.loading && !list.error && list.data?.length === 0;

/** How many posts a list reads at a time. */
export const NEWS_PAGE = 12;

/** A league's news and the association's, newest first, a page at a time; without a
 *  league, everything. A card row reads `data` and needs only the first page. */
export function useNews(league?: string, size = NEWS_PAGE) {
  return usePages<PagePostSummary, ArticleSummary>(
    `news:${league ?? ""}:${size}`,
    (offset) => getListPostsQueryOptions({ kind: PostKind.news, league, limit: size, offset }),
    size,
    toSummary,
  );
}

/** How many gathered headlines a list reads at a time (Story B-25). */
export const GATHERED_PAGE = 20;
const same = (item: GatheredItem) => item;

/** The headlines gathered from other sites' feeds, newest first, a page at a time; one
 *  source's when `feedId` is given — narrowed on the server, never here (Story B-25). */
export function useGathered(feedId?: number, size = GATHERED_PAGE): Paged<GatheredItem> {
  return usePages<PageFeedItemOut, GatheredItem>(
    `gathered:${feedId ?? ""}:${size}`,
    (offset) => getListFeedItemsQueryOptions({ feed_id: feedId, limit: size, offset }),
    size,
    same,
  );
}

/** A league's press releases and the association's, newest first — the press centre
 *  lists their dates and titles, and reads a release's text with `useArticle`. */
export function usePress(league: string, size = 20) {
  return usePages<PagePostSummary, ArticleSummary>(
    `press:${league}:${size}`,
    (offset) => getListPostsQueryOptions({ kind: PostKind.press, league, limit: size, offset }),
    size,
    toSummary,
  );
}

/** One published article, as the server answers it — `ArticleView` renders it, and
 *  `articleOf` turns it into the page's shape. `notFound` tells an unknown or withdrawn
 *  one (a 404) from a failure, so the page can lead back to the news for the one and say
 *  so for the other. */
export function useArticle(slug: string | undefined) {
  const query = useGetPost(slug ?? "", { query: { enabled: !!slug } });
  return { ...useAsync(query), notFound: query.error?.status === 404 };
}

// ---------------------------------------------------------------- media

export type Video = { id: string; title: string; start: number };

// The league's YouTube videos; played muted as a background loop in the
// "video" setting, and with sound and controls on the media pages. None since
// 2026-11-18 (taken off the site): with none, every video section, the media chapter's
// tiles and the "video" setting are gone, and come back when one is listed here.
export const VIDEOS: Video[] = [];

export function useVideos(_league: string) {
  return ready(VIDEOS);
}

/** A picture on a league's media page: the library's, with what it is of; or one of the
 *  site's own (`context` empty). */
export type GalleryPhoto = Photo & { id: string; context: string | null; width?: number; height?: number };

export const fromLibrary = (p: PublicPicture): GalleryPhoto => ({
  id: String(p.id),
  src: p.url,
  srcset: p.srcset,
  alt: p.alt,
  credit: p.credit ?? "",
  license: "",
  page: "",
  context: p.context ?? null,
  backdrop: p.backdrop,
  width: p.width,
  height: p.height,
});

/** How many pictures a page's backdrop takes turns with. */
const BACKDROPS = 12;

/** The pictures behind a page — the library's of this league's regattas, or of every
 *  league's on the association's pages (Story R-3). Empty while there are none, while
 *  they load, and when the request fails: a page without pictures has a plain background,
 *  never an error, so pictures may be deleted from the library at any time. */
export function useBackdrops(league?: string | null): Photo[] {
  const query = useListLeagueMedia({ ...(league ? { league } : {}), limit: BACKDROPS });
  return useMemo(() => (query.data?.items ?? []).map(fromLibrary), [query.data]);
}

/** How many pictures the media page reads at a time. */
export const GALLERY_PAGE = 24;

/** A league's photos — the library's pictures of its regattas (Story R-3), newest regatta
 *  first, a page at a time. None is the normal state of a new league, and the page says so. */
export function useGallery(league: string, size = GALLERY_PAGE): Paged<GalleryPhoto> {
  return usePages<PagePublicPicture, GalleryPhoto>(
    `gallery:${league}:${size}`,
    (offset) => getListLeagueMediaQueryOptions({ league, limit: size, offset }),
    size,
    fromLibrary,
  );
}

/** The association's members are the clubs of the 1. and 2. Liga
 *  (`docs/site-structure.md`) — content, because membership has no model of its own yet.
 *  The first also hosts the association's own news, which belongs to no league. */
export const MEMBER_LEAGUES = ["1-liga", "2-liga"] as const;
