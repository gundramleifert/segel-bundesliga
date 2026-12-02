import type { APIRequestContext, Page } from "@playwright/test";

import { expect } from "./fixtures";

/** The mail the site sent, read from Mailpit's API — for the journeys that register and
 * sign in **the real way**, with the code from the email, rather than through `/api/dev`.
 *
 * Locally that is compose.dev.yml's Mailpit, which `scripts/dev-stack.sh` sends every mail
 * to; on staging it is staging's own (docs/deploy-server.md § Staging's mailbox), reached
 * through the SSH tunnel `scripts/staging-journeys.sh` opens. `MAILPIT_URL` says where;
 * neither is ever reachable from the internet, and the site has no back door for this. */

export const MAILPIT = process.env.MAILPIT_URL ?? "http://127.0.0.1:8025";

/** The league office the journeys act as: the seeded admin locally; on staging an address
 * in its `SBL_ADMIN_EMAILS`, which becomes admin as it first signs in. */
export const LEAGUE_OFFICE = process.env.JOURNEY_ADMIN ?? "admin@sbl.example.com";

type Summary = { ID: string; Created: string; To: { Address: string }[] };

/** An address nobody has used: `<who>-<time>@example.com`, so a run on staging, whose data
 * stays until the next deploy, never meets the last run's people. */
export function freshAddress(who: string): string {
  return `${who}-${Date.now().toString(36)}${Math.floor(Math.random() * 1e4)}@example.com`;
}

/** The newest mail to `email` that arrived after `since`, waited for. */
async function newestMail(request: APIRequestContext, email: string, since: Date): Promise<string> {
  let text = "";
  await expect
    .poll(
      async () => {
        const found = await request.get(`${MAILPIT}/api/v1/search`, {
          params: { query: `to:"${email}"`, limit: 5 },
        });
        expect(found.ok(), `no Mailpit at ${MAILPIT} — see e2e/mailbox.ts`).toBeTruthy();
        const messages = ((await found.json()).messages ?? []) as Summary[];
        const fresh = messages.find((m) => new Date(m.Created) >= since);
        if (!fresh) return false;
        text = (await (await request.get(`${MAILPIT}/api/v1/message/${fresh.ID}`)).json()).Text as string;
        return true;
      },
      { message: `a mail to ${email}`, timeout: 20_000 },
    )
    .toBe(true);
  return text;
}

/** The one-time code of the newest login mail to `email` since `since`. */
export async function codeFor(request: APIRequestContext, email: string, since: Date): Promise<string> {
  const text = await newestMail(request, email, since);
  const code = /(?:code is|lautet):\s*(\d{4,})/.exec(text)?.[1];
  expect(code, `no code in the mail to ${email}:\n${text}`).toBeTruthy();
  return code!;
}

/** Signs `email` in the way a person does — a code by mail, redeemed — through the API, and
 * puts the token where the app reads it. For the people a journey is not about; the one it
 * is about clicks through `/account` (`registerInBrowser`). `register` rather than asking
 * for a code: it answers the same for a known address, and makes the account otherwise —
 * with a date of birth, which registration asks for (a known account keeps its own). */
export async function signInByMail(page: Page, email: string, name = "Journey"): Promise<void> {
  const since = new Date(Date.now() - 1000);
  const sent = await page.request.post("/api/auth/register", {
    data: { email, first_name: name, last_name: "Journey", birth_date: "1980-01-01" },
  });
  expect(sent.status(), await sent.text()).toBe(202);
  const code = await codeFor(page.request, email, since);
  const verified = await page.request.post("/api/auth/email/verify", { data: { email, code } });
  expect(verified.ok(), await verified.text()).toBeTruthy();
  const { access_token: token } = (await verified.json()) as { access_token: string };
  await page.addInitScript(([key, value]) => window.localStorage.setItem(key, value), ["sbl.token", token]);
}
