import type { APIRequestContext, Page } from "@playwright/test";

import { acceptConfidentialityIfAsked, LEAGUE_OFFICE, tokenByMail } from "./mailbox";

/** Helpers for walks that run on staging as well (`{ staging: true }`, e2e/mailbox.ts). */

/** A signed-in session: the token, and the headers a spec's own API calls send with it. */
export type Session = { token: string; headers: Record<string, string> };

/** The league office, signed in by mail once per walk — one code for the walk's API calls
 * and its browser alike (`useToken`), rather than one per use: two codes asked for the same
 * address within a second could be read off the same mail (`codeFor` takes the newest since
 * a second ago). Tried again on a failed redeem, for the same reason across stacks: locally
 * every stack's league office is one address in one Mailpit. */
export async function officeSession(request: APIRequestContext): Promise<Session> {
  let last: unknown;
  for (let attempt = 0; attempt < 3; attempt++) {
    try {
      const token = await tokenByMail(request, LEAGUE_OFFICE);
      await acceptConfidentialityIfAsked(request, token);
      return { token, headers: { Authorization: `Bearer ${token}` } };
    } catch (error) {
      last = error;
      await new Promise((resolve) => setTimeout(resolve, 1500));
    }
  }
  throw last;
}

/** Puts a token where the app reads it, before the bundle runs (as `signInByMail` does). */
export async function useToken(page: Page, token: string): Promise<void> {
  await page.addInitScript(([key, value]) => window.localStorage.setItem(key, value), ["sbl.token", token]);
}
