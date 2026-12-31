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

/** The mails `email` already has, by id — taken before asking for a new one, so the new
 * one is told apart by Mailpit's own ids. Not by time: this machine's clock and the
 * server's differ (WSL drifts by seconds), and a mail stamped by the server before this
 * clock's "now" was overlooked — three journeys red on staging, 2026-12-31. */
export type MailMark = ReadonlySet<string>;

async function mailsTo(request: APIRequestContext, email: string): Promise<Summary[]> {
  const found = await request.get(`${MAILPIT}/api/v1/search`, {
    params: { query: `to:"${email}"`, limit: 20 },
  });
  expect(found.ok(), `no Mailpit at ${MAILPIT} — see e2e/mailbox.ts`).toBeTruthy();
  return ((await found.json()).messages ?? []) as Summary[];
}

export async function mailMark(request: APIRequestContext, email: string): Promise<MailMark> {
  return new Set((await mailsTo(request, email)).map((m) => m.ID));
}

/** The newest mail to `email` not in `before`, waited for. */
async function newestMail(request: APIRequestContext, email: string, before: MailMark): Promise<string> {
  let text = "";
  await expect
    .poll(
      async () => {
        const fresh = (await mailsTo(request, email)).find((m) => !before.has(m.ID));
        if (!fresh) return false;
        text = (await (await request.get(`${MAILPIT}/api/v1/message/${fresh.ID}`)).json()).Text as string;
        return true;
      },
      // 60 s: staging's Mailpit, reached through an SSH tunnel, can lag under a run.
      { message: `a mail to ${email}`, timeout: 60_000 },
    )
    .toBe(true);
  return text;
}

/** The one-time code of the newest login mail to `email` not in `before`. */
export async function codeFor(request: APIRequestContext, email: string, before: MailMark): Promise<string> {
  const text = await newestMail(request, email, before);
  const code = /(?:code is|lautet):\s*(\d{4,})/.exec(text)?.[1];
  expect(code, `no code in the mail to ${email}:\n${text}`).toBeTruthy();
  return code!;
}

/** A token for `email`, got the way a person gets one — a code by mail, redeemed — through
 * the API. `register` rather than asking for a code: it answers the same for a known
 * address, and makes the account otherwise, with a date of birth, which registration asks
 * for (a known account keeps its own). Works wherever the site's mail reaches Mailpit:
 * locally (`scripts/dev-stack.sh`) and on staging (`scripts/staging-journeys.sh`) — so a
 * walk that signs in only this way can be walked on staging (`{ staging: true }`). */
export async function tokenByMail(request: APIRequestContext, email: string, name = "Journey"): Promise<string> {
  const before = await mailMark(request, email);
  const sent = await request.post("/api/auth/register", {
    data: { email, first_name: name, last_name: "Journey", birth_date: "1980-01-01" },
  });
  expect(sent.status(), await sent.text()).toBe(202);
  const code = await codeFor(request, email, before);
  const verified = await request.post("/api/auth/email/verify", { data: { email, code } });
  expect(verified.ok(), await verified.text()).toBeTruthy();
  return ((await verified.json()) as { access_token: string }).access_token;
}

/** Accepts the confidentiality undertaking for the account behind `token` if it is asked of
 * it (Story A-18) — as a new site admin does once: on staging the league office the journeys
 * act as (`SBL_ADMIN_EMAILS`) is a fresh admin on every copy of production. Nothing when it
 * is not asked or already accepted (the seeded `admin@`). */
export async function acceptConfidentialityIfAsked(request: APIRequestContext, token: string): Promise<void> {
  const headers = { Authorization: `Bearer ${token}` };
  const state = await request.get("/api/me/confidentiality", { headers });
  expect(state.ok(), await state.text()).toBeTruthy();
  const { version, required, accepted } = (await state.json()) as { version: string; required: boolean; accepted: boolean };
  if (!required || accepted) return;
  const accept = await request.post("/api/me/confidentiality", { headers, data: { version } });
  expect(accept.status(), await accept.text()).toBe(201);
}

/** `Authorization` headers for `email`, signed in by mail (`tokenByMail`) — the staging-safe
 * counterpart of `session.ts`'s `bearer`, which needs `/api/dev`. */
export async function headersByMail(request: APIRequestContext, email: string): Promise<Record<string, string>> {
  return { Authorization: `Bearer ${await tokenByMail(request, email)}` };
}

/** Signs `email` in, by mail (`tokenByMail`), and puts the token where the app reads it.
 * For the people a journey is not about; the one it is about clicks through `/account`. */
export async function signInByMail(page: Page, email: string, name = "Journey"): Promise<void> {
  const token = await tokenByMail(page.request, email, name);
  await page.addInitScript(([key, value]) => window.localStorage.setItem(key, value), ["sbl.token", token]);
}
