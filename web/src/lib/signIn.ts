/** Where signing in returns to — Story Z-1, REVIEW_2027-01 F.12.
 *
 *  A page behind sign-in sends a guest to `/account?next=<the page>`; signed in, the
 *  account page follows `next`. Only a path on this site is followed — never another
 *  origin (`//evil.example`, `https:…`, `/\evil`), so the link cannot be turned into a
 *  way off the site. */
export function signInPath(at: { pathname: string; search?: string; hash?: string }): string {
  const here = `${at.pathname}${at.search ?? ""}${at.hash ?? ""}`;
  if (!safePath(here) || at.pathname === "/account") return "/account";
  return `/account?next=${encodeURIComponent(here)}`;
}

/** The page to return to after signing in, from the account page's query; `null` for none
 *  or one that is not a path on this site. */
export function returnTo(search: string | URLSearchParams): string | null {
  const next = new URLSearchParams(search).get("next");
  return next && safePath(next) ? next : null;
}

const safePath = (path: string) => path.startsWith("/") && !path.startsWith("//") && !path.startsWith("/\\");
