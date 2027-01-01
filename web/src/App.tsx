import type { ReactElement } from "react";
import { Navigate, Route, Routes } from "react-router-dom";

import { Layout, SiteShell } from "./components/Layout";
import { NotFound } from "./components/site/NotFound";
import { LegacyRedirect, PrefixRedirect } from "./components/LegacyRedirect";
import { Invitation } from "./pages/Invitation";
import { LegalNotice } from "./pages/LegalNotice";
import { Privacy } from "./pages/Privacy";
import { Sailor } from "./pages/Sailor";
import { LiveNow } from "./pages/LiveNow";
import { Events } from "./pages/Events";
import { Club } from "./pages/Club";
import { Clubs } from "./pages/Clubs";
import { OFFICE_SECTIONS } from "./lib/workspace";
import { lazyPage } from "./components/LazyPage";
import { ActPage, EventPage, LiveRedirect, ResultsRedirect, YearRedirect } from "./pages/league/Act";
import {
  ArticlePage,
  AssociationArticlePage,
  ClubsPage,
  LeagueAboutPage,
  MediaPage,
  NewsPage,
  NoticeBoardPage,
  PressPage,
  SeasonPage,
  StandingsPage,
} from "./pages/league/Depth";
import { AssociationAboutPage, AssociationHome } from "./pages/league/Home";
import { LeagueHome } from "./pages/league/LeagueHome";
import { SeriesList } from "./pages/league/SeriesList";
import { SeriesPage } from "./pages/league/SeriesPage";

// What a guest never needs is loaded with its route (REVIEW_2027-01 F.5): signing in, my
// space, the office, the pages that create things, the handbook, race control (on ice), a
// photographer's upload, an AI app's consent. The public pages stay in the main chunk.
const Account = lazyPage(() => import("./pages/Account"), "Account");
const OAuthConsent = lazyPage(() => import("./pages/OAuthConsent"), "OAuthConsent");
const UploadPage = lazyPage(() => import("./pages/Upload"), "UploadPage");
const RaceControl = lazyPage(() => import("./pages/RaceControl"), "RaceControl");
const HelpLanding = lazyPage(() => import("./pages/Help"), "HelpLanding");
const HelpPageView = lazyPage(() => import("./pages/Help"), "HelpPageView");
const MeIndex = lazyPage(() => import("./pages/me/Redirects"), "MeIndex");
const ClubRedirect = lazyPage(() => import("./pages/me/Redirects"), "ClubRedirect");
const ProfilePage = lazyPage(() => import("./pages/me/Me"), "ProfilePage");
const ClubPage = lazyPage(() => import("./pages/me/ClubPage"), "ClubPage");
const MySeriesPage = lazyPage(() => import("./pages/me/SeriesPage"), "SeriesPage");
const MyEventPage = lazyPage(() => import("./pages/me/EventPage"), "EventPage");
const JuryOfficePage = lazyPage(() => import("./pages/office/jury/JuryOffice"), "JuryOfficePage");
const OfficePage = lazyPage(() => import("./pages/office/Office"), "OfficePage");
const AdminRedirect = lazyPage(() => import("./pages/office/Office"), "AdminRedirect");
const AdminClubNew = lazyPage(() => import("./pages/AdminClubNew"), "AdminClubNew");
const AdminEventNew = lazyPage(() => import("./pages/AdminEventNew"), "AdminEventNew");
const AdminSailorNew = lazyPage(() => import("./pages/AdminSailorNew"), "AdminSailorNew");
const AdminSeriesNew = lazyPage(() => import("./pages/AdminSeriesNew"), "AdminSeriesNew");
const AdminPostPage = lazyPage(() => import("./pages/admin/posts/PostEdit"), "AdminPostPage");

/** Every page of a league, by its path under `/:league` — one list, so the old DSBL
 *  addresses below cannot miss a page the league has. */
const LEAGUE_ROUTES: [sub: string, page: ReactElement][] = [
  ["", <LeagueHome />],
  ["about", <LeagueAboutPage />],
  ["standings", <StandingsPage />],
  [":year/standings", <StandingsPage />],
  ["season", <SeasonPage />],
  [":year/season", <SeasonPage />],
  ["notice-board", <NoticeBoardPage />],
  ["clubs", <ClubsPage />],
  ["news", <NewsPage />],
  ["news/:slug", <ArticlePage />],
  ["media", <MediaPage />],
  ["press", <PressPage />],
  ["press/:slug", <PressPage />],
  ["live", <LiveRedirect />],
  ["results", <ResultsRedirect />],
  // A year alone: its season, or not found (Story B-27).
  [":year", <YearRedirect />],
  [":year/:act", <ActPage />],
  [":year/:act/:tab", <ActPage />],
];

export default function App() {
  return (
    <Routes>
      {/* Issue #13: five homepage options to compare, each with its own header — so
          outside the site's Layout. Throwaway until one is chosen. */}
      <Route element={<SiteShell />}>
      {/* The site's structure (issue #14, docs/site-structure.md, Stories B-13–B-16): the
          association's home, each league's chapter page and the depth pages behind it.
          They draw their own frame. A league's path is one free segment, so the static
          routes below (`/me`, `/office`, …) win over it by react-router's ranking. */}
      <Route index element={<AssociationHome />} />
      {/* The DSBL was one league until 2026-10-16; its 1. Liga is its heir (Story B-16).
          Every path a league has, spelled out under `dsbl/`: a splat `dsbl/*` ranks below
          `:league/standings` (a static segment and a dynamic one beat a static one and a
          splat), so `/dsbl/standings` was the league "dsbl" — unknown, hence home. */}
      {LEAGUE_ROUTES.map(([sub]) => (
        <Route key={`dsbl/${sub}`} path={sub ? `dsbl/${sub}` : "dsbl"} element={<PrefixRedirect from="dsbl" to="1-liga" />} />
      ))}
      <Route path="about" element={<AssociationAboutPage />} />
      {/* Story R-1: the association's article, under the association's frame. */}
      <Route path="news/:slug" element={<AssociationArticlePage />} />
      {LEAGUE_ROUTES.map(([sub, page]) => (
        <Route key={`:league/${sub}`} path={sub ? `:league/${sub}` : ":league"} element={page} />
      ))}
      {/* An event in no league keeps its page; one in a league goes to its act (B-15, B-16). */}
      <Route path="events/:id" element={<EventPage />} />
      <Route path="events/:id/:tab" element={<EventPage />} />
      <Route element={<Layout />}>
        {/* A series in a league goes to its league's standings; one in no league keeps
            its own table (Story B-16). `/series` lists them all, every year (2026-12-01). */}
        <Route path="series" element={<SeriesList />} />
        <Route path="series/:id" element={<SeriesPage />} />
        <Route path="events" element={<Events />} />
        {/* Story WL-3: the race committee's screen on the water — a page, not a tab. */}
        <Route path="events/:id/race-control" element={<RaceControl />} />
        {/* Story B-5: the running event, else the next date. */}
        <Route path="live" element={<LiveNow />} />
        <Route path="clubs" element={<Clubs />} />
        <Route path="clubs/:id" element={<Club />} />
        <Route path="people/:id" element={<Sailor />} />
        {/* A sailor's page before #42, when a sailor and a member became one person. */}
        <Route path="sailors/:id" element={<LegacyRedirect to="/people/:id" />} />
        {/* Signed out: the sign-in page. Signed in, it forwards to /me/profile. */}
        <Route path="account" element={<Account />} />
        {/* Story V-16: a club's invitation link — the account, then the club. */}
        <Route path="invitation/:token" element={<Invitation />} />
        {/* Stories Z-8, S-7, Z-10: my space — the workspace. Each context has its sections
            at their own address, its overview at the bare one; `?tab=` redirects. */}
        <Route path="me" element={<MeIndex />} />
        <Route path="me/profile/:section?" element={<ProfilePage />} />
        <Route path="me/profile/:section/:item" element={<ProfilePage />} />
        <Route path="me/club/:id/:section?" element={<ClubPage />} />
        {/* A page inside a club's section: one squad, one event entry's crew. */}
        <Route path="me/club/:id/:section/:item" element={<ClubPage />} />
        <Route path="me/series/:id/:section?" element={<MySeriesPage />} />
        <Route path="me/event/:id/:section?" element={<MyEventPage />} />
        {/* Stories JU-1…JU-6, #91: the jury office, an event a page inside *Events*. */}
        <Route path="me/jury/:section?" element={<JuryOfficePage />} />
        <Route path="me/jury/:section/:item" element={<JuryOfficePage />} />
        {/* Creating without an office (Story A-11): an organizer of a series or a club an
            event (VA-6, A-6), a series' or an event's editor a post (R-1) — the office's
            pages, leading back to My space. */}
        <Route path="me/event/new" element={<AdminEventNew />} />
        <Route path="me/news/new" element={<AdminPostPage />} />
        <Route path="me/news/:id" element={<AdminPostPage />} />
        {/* The screens my space replaced, kept as redirects (Story S-7). */}
        <Route path="club" element={<ClubRedirect />} />
        <Route path="reimbursements" element={<Navigate to="/me" replace />} />
        {/* Stories Z-10, A-11: the league office, a context of the workspace (#32). */}
        {/* Each section spelled out: `office/clubs` would otherwise tie with the league
            route `:league/clubs` (one static and one dynamic segment each), and the league
            routes come first — "office" read as an unknown league (docs/gotchas). */}
        {OFFICE_SECTIONS.map((section) => (
          <Route key={section} path={`office/${section}`} element={<OfficePage section={section} />} />
        ))}
        <Route path="office/:section?" element={<OfficePage />} />
        {/* Creating is a page of its own per area, reached from the "＋" of its section. */}
        <Route path="office/clubs/new" element={<AdminClubNew />} />
        <Route path="office/series/new" element={<AdminSeriesNew />} />
        <Route path="office/events/new" element={<AdminEventNew />} />
        <Route path="office/people/new" element={<AdminSailorNew />} />
        <Route path="office/sailors" element={<Navigate to="/office/people" replace />} />
        <Route path="office/sailors/new" element={<Navigate to="/office/people/new" replace />} />
        <Route path="office/news/new" element={<AdminPostPage />} />
        <Route path="office/news/:id" element={<AdminPostPage />} />
        {/* `/admin` before #32: every address of it redirects to its `/office` one. */}
        <Route path="admin" element={<AdminRedirect />} />
        {/* Spelled out for the same reason as the office's sections: a splat ranks below
            `:league/:year/:act`, so `/admin/clubs/new` was an act of a league "admin". */}
        <Route path="admin/:area/new" element={<AdminRedirect />} />
        <Route path="admin/news/:id" element={<AdminRedirect />} />
        <Route path="admin/*" element={<AdminRedirect />} />
        {/* Story R-2: a photographer's upload link — the key in its #fragment. */}
        <Route path="upload" element={<UploadPage />} />
        {/* Story B-18: the handbook, pages from web/src/handbook/. */}
        <Route path="help" element={<HelpLanding />} />
        <Route path="help/:page" element={<HelpPageView />} />
        <Route path="legal-notice" element={<LegalNotice />} />
        <Route path="privacy" element={<Privacy />} />
        {/* Story S-11: an AI app's sign-in asks the person here (OAuth's consent). */}
        <Route path="oauth/consent" element={<OAuthConsent />} />
        {/* The former "standings" paths, from when the site presented a single league
            rather than several series — kept as redirects because they were the real URLs
            of a deployed build.

            Every route on this site is English. The German paths of the pre-rename build
            (`/tabelle`, `/termine`, `/spieltage`, `/vereine`, `/segler`, `/konto`,
            `/verwaltung`) and the German legal aliases (`/impressum`, `/datenschutz`) are
            deliberately gone: German is a language this site is *translated into*, never a
            second set of identifiers. The catch-all below tells anyone who still tries
            one that it leads nowhere. */}
        <Route path="standings" element={<Navigate to="/" replace />} />
        <Route path="standings/:id" element={<LegacyRedirect to="/series/:id" />} />
      </Route>
      {/* Anything else says it leads nowhere, in the site's frame (Story B-27) — never a
          silent jump to the home page. */}
      <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
