import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useLocation, useNavigate } from "react-router-dom";

import { useMyContexts } from "../api/generated/sbl";
import { setToken } from "../api/session";
import type { Account } from "../api/types";
import { useDisclosure } from "../lib/useDisclosure";
import { SUPPORTED_LANGUAGES, type SupportedLanguage } from "../i18n";
import { helpFor, helpPath } from "../handbook";
import { isForMe, useReaderAudiences } from "../lib/helpAudiences";
import { FeedbackDialog } from "./FeedbackDialog";
import { sectionPath, sectionsFor } from "../lib/workspace";

/** Everything that is about *you*, top right in the one row (Story A-12).
 *
 * **A guest gets no menu**: the language, as a dropdown, and *Sign in*, side by side —
 * the only two things about the reader a guest has, so a menu that opened to two entries
 * was a tap more than either needed.
 *
 * **Signed in**, the account button opens a menu: my space, profile, the league office
 * (only with a site relation — the `office` of the same answer, Stories Z-10, A-11), help
 * (the handbook is internal), *Feedback* (Story S-9 — a dialog, so it is on every page
 * without taking room from any), the language and, last, *Sign out* (from any page, not
 * only from my profile — the owner looked for it here, 2026-12-01). Each is
 * used rarely and none is about the page being read, so as separate items they competed
 * with the navigation for room. The legal pages are not here: both footers carry them on
 * every page, which is what § 5 DDG asks.
 *
 * Signed in, the button carries a **badge** with the number of things that need the
 * person — my space's `total`, each thing once (Story Z-8) — so it is seen from any page,
 * and *My space* in the menu repeats it. It reads the same request as my space, so
 * whatever clears a need there (every such mutation invalidates it) clears the badge.
 * The request is a heavy one, and the button is on every page: it is not refetched on
 * every focus or page change.
 */
export function UserMenu({ account, loading }: { account: Account | null; loading: boolean }) {
  const { t, i18n } = useTranslation();
  const menu = useDisclosure("user-menu");
  // Held here, not in the panel: the menu closes as the dialog opens (Story S-9).
  const [feedback, setFeedback] = useState(false);
  const space = useMyContexts({
    query: { enabled: Boolean(account), staleTime: 5 * 60_000, refetchOnWindowFocus: false },
  });
  const needs = account ? (space.data?.total ?? 0) : 0;
  // The league office is offered only with a site relation — the model's answer, the one
  // the office's own guard reads — because a link that ends in "not found" is worse than
  // no link (Story A-12). A summary role would not do: `race_officer` means "somewhere".
  // Each office by its own declaration (#91): the league office with work there, the
  // jury office for its organizers.
  const site = (account && space.data?.office?.relations) || [];
  const office = sectionsFor("office", site).some((s) => s !== "overview");
  const jury = sectionsFor("jury", site).length > 0;
  const { pathname } = useLocation();
  const navigate = useNavigate();
  // Help for this page (Story B-18): the handbook page whose route is this screen, else
  // the help's landing page. The handbook is internal, so only a signed-in account is
  // offered it, and a public screen never has a page of its own (`helpFor`).
  // Only a page written for the reader (B-18, 2026-11-24): another role's page would say
  // "not for you", so the overview is the better answer.
  const { mine } = useReaderAudiences();
  const found = account ? helpFor(pathname, i18n.resolvedLanguage) : undefined;
  const pageHelp = found && isForMe(found, mine) ? found : undefined;

  // Not known yet: a quiet placeholder of the button's size, so the row does not jump
  // from the guest's controls to the avatar when a stored session turns out valid.
  if (!account && loading) {
    return <div aria-hidden className="size-8 shrink-0 animate-pulse rounded-full bg-surface-tertiary" />;
  }
  if (!account) return <GuestControls />;

  // My space and my own page in it (Stories Z-8, S-7).
  const links = [
    { to: "/me", key: "mySpace" },
    { to: "/me/profile", key: "profile" },
    ...(office ? [{ to: "/office", key: "office" }] : []),
    ...(jury ? [{ to: sectionPath({ kind: "jury" }), key: "jury" }] : []),
    { to: pageHelp ? helpPath(pageHelp.id) : helpPath(), key: "help" },
  ];

  return (
    <div className="relative shrink-0">
      <button
        type="button"
        {...menu.triggerProps}
        aria-label={needs ? `${t("userMenu.label")} — ${t("userMenu.needs", { count: needs })}` : t("userMenu.label")}
        data-testid="layout-profile-button"
        className="relative grid size-8 shrink-0 place-items-center rounded-full bg-accent text-xs font-bold uppercase text-accent-foreground transition-colors hover:bg-accent-hover"
      >
        {needs > 0 && (
          <span
            aria-hidden
            data-testid="layout-profile-badge"
            className="absolute -right-1.5 -top-1.5 grid h-4 min-w-4 place-items-center rounded-full bg-warning px-1 text-[10px] font-bold leading-none text-warning-foreground ring-2 ring-background"
          >
            {needs > 9 ? "9+" : needs}
          </span>
        )}
        {initials(account.display_name)}
      </button>

      {menu.open && (
        <div
          {...menu.panelProps}
          data-testid="layout-user-menu"
          // Anchored to the button and pinned to its right edge, so it opens inward from
          // whichever corner the button is in and never off the side of the screen.
          className="absolute right-0 z-50 mt-2 w-56 rounded-xl bg-overlay p-2 shadow-xl ring-1 ring-foreground/5"
        >
          <p className="truncate px-3 pb-2 pt-1 text-sm font-medium text-foreground">
            {account.display_name}
          </p>

          <ul>
            {links.map((link) => (
              <li key={link.key}>
                <Link
                  to={link.to}
                  data-testid={`layout-user-menu-${link.key}`}
                  className="flex items-center justify-between gap-2 rounded-md px-3 py-2 text-sm text-foreground hover:bg-surface-tertiary"
                >
                  {link.key === "help" && pageHelp ? (
                    <span data-testid="help-for-this-page">{t("forThisPage", { ns: "help" })}</span>
                  ) : (
                    t(`userMenu.${link.key}`)
                  )}
                  {link.key === "mySpace" && needs > 0 && (
                    <span
                      className="rounded-full bg-warning-soft px-2 text-xs font-medium text-warning-soft-foreground"
                      data-testid="layout-user-menu-mySpace-needs"
                    >
                      {needs}
                    </span>
                  )}
                </Link>
              </li>
            ))}
            <li>
              <button
                type="button"
                onClick={() => {
                  menu.close();
                  setFeedback(true);
                }}
                data-testid="layout-user-menu-feedback"
                className="flex w-full items-center rounded-md px-3 py-2 text-left text-sm text-foreground hover:bg-surface-tertiary"
              >
                {t("feedback.menu")}
              </button>
            </li>
            <li>
              <LanguageChoice />
            </li>
            <li className="mt-1 border-t border-separator pt-1">
              <button
                type="button"
                onClick={() => {
                  menu.close();
                  setToken(null);
                  navigate("/");
                }}
                data-testid="layout-user-menu-sign-out"
                className="flex w-full items-center rounded-md px-3 py-2 text-left text-sm text-foreground hover:bg-surface-tertiary"
              >
                {t("userMenu.signOut")}
              </button>
            </li>
          </ul>
        </div>
      )}
      <FeedbackDialog open={feedback} onOpenChange={setFeedback} />
    </div>
  );
}

/** A guest's two things, in the row itself: the language and the way in. */
function GuestControls() {
  const { t } = useTranslation();
  return (
    <div className="flex shrink-0 items-center gap-1 sm:gap-2">
      <LanguageMenu />
      <Link
        to="/account"
        data-testid="layout-sign-in"
        className="whitespace-nowrap rounded-full bg-accent px-3 py-1.5 text-sm font-medium text-accent-foreground hover:bg-accent-hover"
      >
        {t("userMenu.signIn")}
      </Link>
    </div>
  );
}

/** The guest's language: an entry of the row that opens a small menu in the account
 *  menu's style — a panel, each language named **in itself** ("English", "Deutsch":
 *  someone looking for their own language looks for the word they would recognise), the
 *  current one checked. Not a native `<select>`: the list a browser opens for one cannot
 *  be styled, and on the site it looked like a form, not like the row it hangs from. Not
 *  an EN|DE pair either: a third language fits a list and would not fit the pair. */
function LanguageMenu() {
  const { t, i18n } = useTranslation();
  const menu = useDisclosure("language-menu");
  const current = (i18n.resolvedLanguage ?? i18n.language) as SupportedLanguage;
  return (
    <div className="relative shrink-0">
      <button
        type="button"
        {...menu.triggerProps}
        aria-haspopup="menu"
        aria-label={`${t("language.label")}: ${t(`language.${current}`)}`}
        data-testid="layout-language"
        className={`flex items-center gap-1 rounded-full px-2.5 py-1.5 text-[13px] font-medium transition hover:bg-default hover:text-foreground sm:px-3 sm:text-sm ${
          menu.open ? "bg-default text-foreground" : ""
        }`}
      >
        <svg aria-hidden viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} className="size-4">
          <circle cx="12" cy="12" r="9" />
          <path d="M3 12h18M12 3c2.5 2.6 3.8 5.6 3.8 9s-1.3 6.4-3.8 9c-2.5-2.6-3.8-5.6-3.8-9s1.3-6.4 3.8-9z" />
        </svg>
        <span className="uppercase">{current}</span>
        <svg
          aria-hidden
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth={2}
          strokeLinecap="round"
          strokeLinejoin="round"
          className={`size-3.5 transition-transform ${menu.open ? "rotate-180" : ""}`}
        >
          <path d="M6 9l6 6 6-6" />
        </svg>
      </button>
      {menu.open && (
        <div {...menu.panelProps} className="absolute right-0 z-50 mt-2 w-44 rounded-xl bg-overlay p-1.5 shadow-xl ring-1 ring-foreground/5">
        <ul role="menu" data-testid="language-switcher">
          {SUPPORTED_LANGUAGES.map((lang) => (
            <li key={lang} role="none">
              <button
                type="button"
                role="menuitemradio"
                aria-checked={current === lang}
                onClick={() => {
                  void i18n.changeLanguage(lang);
                  menu.close();
                }}
                data-testid={`language-switcher-${lang}`}
                className={`flex w-full items-center justify-between gap-2 rounded-lg px-3 py-2 text-sm transition hover:bg-surface-tertiary ${
                  current === lang ? "bg-accent-soft font-semibold text-link" : "text-foreground"
                }`}
              >
                <span>{t(`language.${lang}`)}</span>
                <span className="text-xs uppercase text-faint">{lang}</span>
              </button>
            </li>
          ))}
        </ul>
        </div>
      )}
    </div>
  );
}

/** Initials for the avatar — there's no separate first/last name on `Account`, only
 *  `display_name`, so this splits on whitespace instead. One word gives its first two
 *  letters, several words give the first letter of the first and last. */
function initials(displayName: string): string {
  const parts = displayName.trim().split(/\s+/).filter(Boolean);
  if (!parts.length) return "";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0].charAt(0)}${parts[parts.length - 1].charAt(0)}`.toUpperCase();
}

/** The language, as a submenu rather than a pair of toggle buttons.
 *
 * Two languages fitted a segmented EN|DE control; a third would not, and the control read
 * as a widget wedged into a list of links rather than as one of its entries. A row that
 * says what the language currently is, and opens to the choices, is the same shape as
 * everything else in this menu and does not change when a language is added.
 *
 * Each language is named **in itself** — "English", "Deutsch" — never translated. Someone
 * looking for their own language is looking for the word they would recognise, which is
 * not the word for it in a language they do not read.
 */
function LanguageChoice() {
  const { t, i18n } = useTranslation();
  const [side, setSide] = useState<"right" | "left" | null>(null);
  const open = side !== null;
  const current = (i18n.resolvedLanguage ?? i18n.language) as SupportedLanguage;

  /** Opens beside the row — to the right, or to the left when there is no room there.
   *
   *  The account menu is anchored to the top right of the window, so "to the right" is
   *  off-screen as often as not. Decided when it opens, from the row's own rectangle,
   *  rather than assumed: a flyout that hangs off the edge of a phone is not a menu. */
  const toggle = (event: { currentTarget: HTMLElement }) => {
    if (open) return setSide(null);
    const rect = event.currentTarget.getBoundingClientRect();
    setSide(rect.right + SUBMENU_WIDTH + 8 <= window.innerWidth ? "right" : "left");
  };

  return (
    <div className="relative">
      <button
        type="button"
        aria-expanded={open}
        aria-controls="user-menu-language"
        aria-haspopup="menu"
        onClick={toggle}
        data-testid="layout-user-menu-language"
        className="flex w-full items-center justify-between gap-2 rounded-md px-3 py-2 text-sm text-foreground hover:bg-surface-tertiary"
      >
        <span>{t("language.label")}</span>
        {/* The chosen language stays on this row, so the menu says what it is without
            being opened. */}
        <span className="flex items-center gap-1 text-muted">
          {t(`language.${current}`)}
          <svg
            aria-hidden
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth={2}
            strokeLinecap="round"
            strokeLinejoin="round"
            className="size-3.5"
          >
            <path d="M9 6l6 6-6 6" />
          </svg>
        </span>
      </button>

      {open && (
        <ul
          id="user-menu-language"
          data-testid="language-switcher"
          role="menu"
          className={`absolute top-0 z-10 w-40 rounded-xl bg-overlay p-2 shadow-xl ring-1 ring-foreground/5 ${
            side === "right" ? "left-full ml-1" : "right-full mr-1"
          }`}
        >
          {SUPPORTED_LANGUAGES.map((lang) => (
            <li key={lang} role="none">
              <button
                type="button"
                role="menuitemradio"
                // `menuitemradio` + `aria-checked`: a set of alternatives of which
                // exactly one holds, which is what this is — not two independent toggles,
                // which is what `aria-pressed` would have claimed.
                aria-checked={current === lang}
                onClick={() => void i18n.changeLanguage(lang)}
                data-testid={`language-switcher-${lang}`}
                className={`flex w-full items-center gap-2 rounded-md py-1.5 pl-7 pr-3 text-sm hover:bg-surface-tertiary ${
                  current === lang ? "font-medium text-foreground" : "text-muted"
                }`}
              >
                <span aria-hidden className="w-3 text-link">
                  {current === lang ? "✓" : ""}
                </span>
                {t(`language.${lang}`)}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** Matches `w-40` on the panel below — the number the flip decision needs. */
const SUBMENU_WIDTH = 160;
