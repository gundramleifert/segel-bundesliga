import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { DEV_TOOLS } from "../../dev/devTools";
import { commit, environment, version } from "../../lib/environment";
import { useAssociation, useLocalized } from "../../content";
import { eventDates } from "../../lib/format";
import { href, type Act } from "../../lib/site";
import { useSite } from "../../lib/useSite";
import { useActTitle, useCurrentActs } from "./acts";
import { Card, CardRow, TextCard } from "./Cards";
import { SapAttribution } from "../SapAttribution";
import { useLeagues } from "./Frame";

/** The official pages' footer: the last band on the picture, built from the same pieces
 *  as the page above it — one column, the same grid (`Cards.tsx`), darkened behind it. A card per league, the association (signing in and the language are the account menu's,
 *  in the top row), and the line § 5 DDG wants on every page: the legal notice and privacy. */
export function GlassFooter() {
  const { t } = useTranslation("site");
  const { t: tc } = useTranslation();
  const localized = useLocalized();
  const leagues = useLeagues();
  const association = useAssociation().data;
  const site = useSite();
  const acts = useCurrentActs(leagues);
  const link = "text-muted hover:text-foreground hover:underline";
  return (
    // Darkened but not blurred: a blur here would make the footer a backdrop root, and its
    // cards' own glass could then blur nothing but this shade (docs/gotchas).
    <footer className="relative bg-background/70 text-sm text-foreground" data-testid="site-footer">
      <div data-column className="mx-auto max-w-6xl space-y-4 px-4 py-10">
        <CardRow columns={4} testId="site-footer-leagues">
          {leagues.map((league, i) => {
            const act = acts[i];
            return (
              <li key={league.slug}>
                <Card className="h-full p-4" testId={`site-footer-league-${league.slug}`}>
                  <Link data-testid={`site-footer-league-${league.slug}-link`} to={href.league(league.slug)} className="text-base font-semibold hover:underline">
                    {league.short_name}
                  </Link>
                  {act && <NextAct act={act} />}
                  {/* A row on a phone, a column from a wide screen: four leagues of four
                      links each would otherwise make the footer screens long. */}
                  <ul className="mt-3 flex flex-wrap gap-x-4 gap-y-1 lg:flex-col">
                    <li><Link data-testid={`site-footer-league-${league.slug}-standings`} to={href.standings(league.slug)} className={link}>{t("pages.standings")}</Link></li>
                    <li><Link data-testid={`site-footer-league-${league.slug}-season`} to={href.season(league.slug)} className={link}>{t("pages.season")}</Link></li>
                    <li><Link data-testid={`site-footer-league-${league.slug}-notice-board`} to={href.noticeBoard(league.slug)} className={link}>{t("pages.noticeBoard")}</Link></li>
                    <li><Link data-testid={`site-footer-league-${league.slug}-press`} to={href.press(league.slug)} className={link}>{t("pages.press")}</Link></li>
                  </ul>
                </Card>
              </li>
            );
          })}
        </CardRow>
        {site?.club ? (
          // A club's site (Story B-24): its name, its address and how to reach it — from its
          // settings, never the association's service.
          <TextCard testId="site-footer-club">
            <Link data-testid="site-footer-about" to={href.home()} className="text-base font-semibold text-foreground hover:underline">
              {site.name}
            </Link>
            {site.address && <p className="mt-2 whitespace-pre-line leading-relaxed" data-testid="site-footer-address">{site.address}</p>}
            {site.contact_email && (
              <p className="mt-2">
                <a href={`mailto:${site.contact_email}`} className={link} data-testid="site-footer-contact">{site.contact_email}</a>
              </p>
            )}
          </TextCard>
        ) : (
        <TextCard>
          <Link data-testid="site-footer-about" to={href.about()} className="text-base font-semibold text-foreground hover:underline">
            {site?.name}
          </Link>
          {association && <p className="mt-2 leading-relaxed">{localized(association.service)}</p>}
          <p className="mt-3 flex flex-wrap gap-x-4 gap-y-1">
            <Link data-testid="site-footer-calendar" to="/events" className={link}>{t("footer.calendar")}</Link>
            <Link data-testid="site-footer-all-clubs" to="/clubs" className={link}>{t("footer.allClubs")}</Link>
          </p>
        </TextCard>
        )}
        {/* The foot of every page, so the clearance for the fixed dev switches belongs here:
            without it they sit on the legal links § 5 DDG wants reachable. */}
        <div className={`flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2 border-t border-separator pt-4 text-xs text-muted ${DEV_TOOLS ? "pb-20" : ""}`}>
          <p className="flex flex-wrap gap-x-4 gap-y-1">
            {/* The site's own pages, wherever they live (`/impressum`, Story A-16). */}
            <Link to={site?.legal_notice?.path ?? "/legal-notice"} className={link} data-testid="site-footer-legal-notice">{tc("userMenu.legalNotice")}</Link>
            <Link data-testid="site-footer-privacy" to={site?.privacy?.path ?? "/privacy"} className={link}>{tc("userMenu.privacy")}</Link>
          </p>
          <div className="space-y-1">
            <p>{t("footer.credits")}</p>
            {/* SAP requires its credit on every page while the site uses SAP Sailing (B-21). */}
            <SapAttribution className="mt-2" testId="site-footer-sap-attribution" />
          </div>
        </div>
        {/* What runs here, for a question or a bug report — the last and quietest line. A
            release names its commit already; staging adds it, since rcs come and go. */}
        {version && (
          <p className="text-center text-[11px] tabular-nums text-muted opacity-70" data-testid="site-footer-version">
            {t("footer.version", { version })}
            {environment && commit && ` · ${commit}`}
          </p>
        )}
      </div>
    </footer>
  );
}

/** The league's act now or next, in one line. */
function NextAct({ act }: { act: Act }) {
  const { t } = useTranslation("site");
  const title = useActTitle()(act);
  if (act.state === "done" || act.state === "cancelled") return null;
  return (
    <p className="mt-1 text-xs text-muted">
      {t(act.state === "live" ? "footer.now" : "footer.next", { act: title, dates: eventDates(act.first) })}
    </p>
  );
}
