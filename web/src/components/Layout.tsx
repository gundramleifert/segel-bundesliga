import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Outlet, useLocation, useNavigationType } from "react-router-dom";

import { DEV_TOOLS } from "../dev/devTools";
import { RoleSwitcher } from "../dev/RoleSwitcher";
import { Breadcrumb } from "./Breadcrumb";
import { HeaderSlotContext } from "./HeaderSlot";
import { PageSuspense } from "./LazyPage";
import { DevSwitch } from "./site/DevSwitch";
import { BAR_SHADE } from "./site/Cards";
import { GlassFooter } from "./site/Footer";
import { TopBar } from "./site/Frame";
import { useTheme } from "./site/settings";
import { useDocumentTitle } from "../lib/title";

/** Around every page: the development tools, wherever they are built in (`DEV_TOOLS`) —
 *  the role switcher bottom right, the DEV switch for the open variants bottom left
 *  (Story B-13). The league pages draw their own frame; everything else sits in `Layout`. */
export function SiteShell() {
  const { t } = useTranslation();
  useScrollToTop();
  useDocumentTheme();
  useDocumentTitle();
  return (
    <>
      {/* Once, for every page: the chapter pages and the depth pages draw their own frame,
          and each of them has a `main#content`. */}
      <a
        href="#content"
        data-testid="layout-skip-link"
        className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-[60] focus:rounded-md focus:bg-surface focus:px-4 focus:py-2 focus:ring-2 focus:ring-focus"
      >
        {t("skipToContent")}
      </a>
      <PageSuspense>
        <Outlet />
      </PageSuspense>
      {/* Gated on the *build* rather than on whether the backend happens to answer
          `/api/dev`: the switcher and the clearance `Layout` leaves for it must never
          disagree — they once did, and the switcher covered the legal links. A build opts
          in with `VITE_DEV_TOOLS=true`. */}
      {DEV_TOOLS && <RoleSwitcher />}
      {DEV_TOOLS && <DevSwitch />}
    </>
  );
}

/** The theme onto the document (Story B-19): `data-theme` is what gives the colour names
 *  their values (index.css), `dark` is HeroUI's. `index.html` sets it before the first
 *  paint; this keeps it in step when the switch is used. */
function useDocumentTheme() {
  const theme = useTheme();
  useEffect(() => {
    const root = document.documentElement;
    root.dataset.theme = theme;
    root.classList.toggle("dark", theme === "dark");
    document.querySelector<HTMLMetaElement>('meta[name="theme-color"]')?.setAttribute("content", theme === "dark" ? "#020617" : "#ebedf2");
  }, [theme]);
}

/** A new page opens at its top. The router keeps the window's scroll position, so a link
 *  in the footer opened the next page at *its* footer, past its picture and its title.
 *  Back and forward (`POP`) are left alone, and a link that scrolls on purpose — a
 *  matchday's tabs bring their row under the top bar — says so with `keepScroll`. */
function useScrollToTop() {
  const { pathname, state } = useLocation();
  const type = useNavigationType();
  const keep = (state as { keepScroll?: boolean } | null)?.keepScroll;
  useEffect(() => {
    if (type !== "POP" && !keep) window.scrollTo(0, 0);
  }, [pathname, type, keep]);
}

/** The frame of the pages outside the leagues — my space, administration, help, a club, a
 *  sailor, the legal pages (Stories B-13, A-12).
 *
 * Drawn like a page behind a league's chapter (`DepthPage`), without its picture: the top
 * row and a sub-menu row under it, sticking together — where you are on the left (the
 * breadcrumb, whose last crumb is the page's `h1`), the page's own tabs beside it as pills
 * (`InHeader`) — and the same footer.
 *
 * In the document's theme, like every page (`SiteShell`, Story B-19).
 */

export function Layout() {
  // State, not a ref: the page's portal has to render again once the slot exists.
  const [slot, setSlot] = useState<HTMLElement | null>(null);
  return (
    <div
      data-testid="layout"
      // `glass-plain`: the cards that are glass over a picture take the theme's surface on
      // this plain ground.
      className={`glass-plain flex min-h-dvh flex-col bg-background text-foreground`}
    >
      <div className={`sticky top-0 z-40 ${BAR_SHADE}`}>
        <TopBar />
        {/* With a sub-menu the whole row scrolls sideways on a phone, name and tabs
            together, as the league's row does — squeezed, the name wrapped into a column.
            Without one, the name truncates instead (`Breadcrumb`). */}
        <div data-testid="layout-header" className="border-b border-separator text-sm">
          <div className="scrollbar-none mx-auto flex h-12 w-full max-w-6xl min-w-0 items-center gap-3 px-4 has-[[role=tablist]]:overflow-x-auto has-[[role=tablist]]:[&>nav]:shrink-0 has-[[role=tablist]]:[&>nav]:whitespace-nowrap">
            <Breadcrumb />
            <div ref={setSlot} data-testid="layout-header-slot" className="contents" />
          </div>
        </div>
      </div>
      <main
        id="content"
        data-testid="layout-main"
        // `panel-scroll`: a table wider than the panel scrolls the panel, not the document
        // (Story A-10).
        className="panel-scroll w-full min-w-0 flex-1 px-4 pb-16 pt-8 sm:pt-12"
      >
        <div className="mx-auto w-full max-w-6xl">
          <HeaderSlotContext.Provider value={slot}>
            <PageSuspense>
              <Outlet />
            </PageSuspense>
          </HeaderSlotContext.Provider>
        </div>
      </main>
      <GlassFooter />
    </div>
  );
}
