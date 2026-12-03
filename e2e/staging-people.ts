import type { APIRequestContext, Browser, Page } from "@playwright/test";

import { expect } from "./fixtures";
import { freshAddress, tokenByMail } from "./mailbox";
import { useToken } from "./staging-helpers";

/** The people a staging-safe journey needs, made by the journey itself.
 *
 * Staging has no `/api/dev`, no seeded accounts and no practice season, and its data is a
 * copy of production's that a walk must not touch. So a walk that is to run there
 * (`{ staging: true }`, `scripts/staging-journeys.sh`) signs everyone in by mail
 * (`e2e/mailbox.ts`), acts as the league office (`LEAGUE_OFFICE`, `officeSession` in `staging-helpers.ts`) to set up its starting
 * point, and makes its own club and people under fresh names — these are the helpers for
 * that. Locally they work the same, against `scripts/dev-stack.sh`'s Mailpit. */

export type Headers = Record<string, string>;

/** `Authorization` headers for a token. */
export function asBearer(token: string): Headers {
  return { Authorization: `Bearer ${token}` };
}

/** A browser of its own, signed in with `token` (from `tokenByMail`). */
export async function browserWith(
  browser: Browser,
  baseURL: string,
  token: string,
  options: { acceptDownloads?: boolean } = {},
): Promise<Page> {
  const page = await (await browser.newContext({ baseURL, locale: "en-US", ...options })).newPage();
  await useToken(page, token);
  return page;
}

/** Writes the tuple `user relation object` as the league office (Access). */
export async function grant(
  request: APIRequestContext,
  office: Headers,
  user: string,
  relation: string,
  object: string,
): Promise<void> {
  const granted = await request.post("/api/auth/tuples", { headers: office, data: { user, relation, object } });
  expect(granted.status(), await granted.text()).toBe(201);
}

export type Club = { id: number; name: string; short: string };

/** A club of its own, made by the league office. */
export async function newClub(request: APIRequestContext, office: Headers, name: string, short: string): Promise<Club> {
  const created = await request.post("/api/admin/clubs", {
    headers: office,
    data: { name, short_name: short, city: "Kiel" },
  });
  expect(created.status(), await created.text()).toBe(201);
  return { id: ((await created.json()) as { id: number }).id, name, short };
}

/** The club accepts the data processing agreement (V-17), as `headers` (its admin or the
 * league office) — before it works with its people. */
export async function acceptDpa(request: APIRequestContext, clubId: number, headers: Headers): Promise<void> {
  const dpa = await request.get(`/api/clubs/${clubId}/dpa`, { headers });
  expect(dpa.ok(), await dpa.text()).toBeTruthy();
  const { version } = (await dpa.json()) as { version: string };
  const accepted = await request.post(`/api/clubs/${clubId}/dpa`, { headers, data: { version, authorized: true } });
  expect(accepted.status(), await accepted.text()).toBe(201);
}

export type Person = { email: string; token: string };

/** A new person with an account, signed in by mail, holding `relation` on `object` —
 * or nothing, without one. */
export async function newPerson(
  request: APIRequestContext,
  office: Headers,
  who: string,
  name: string,
  relation?: { relation: string; object: string },
): Promise<Person> {
  const email = freshAddress(who);
  const token = await tokenByMail(request, email, name);
  if (relation) await grant(request, office, email, relation.relation, relation.object);
  return { email, token };
}

/** The club's admin adds `email` to the club — a member at once, being in no other club. */
export async function addMember(request: APIRequestContext, clubId: number, admin: Headers, email: string): Promise<void> {
  const added = await request.post(`/api/clubs/${clubId}/members`, { headers: admin, data: { email } });
  expect(added.status(), await added.text()).toBe(201);
}

/** A club of its own with its admin (the board) and its team manager, both members of
 * it, the agreement accepted by the admin — the starting point of a walk about a club's
 * people, as a club that has been on the site a while (Journeys J-11, J-2). */
export async function clubWithOfficials(
  request: APIRequestContext,
  office: Headers,
  stamp: string,
): Promise<{ club: Club; board: Person; teams: Person }> {
  const club = await newClub(request, office, `Journey Club ${stamp}`, `JC${stamp}`.slice(0, 16));
  const board = await newPerson(request, office, "journey-board", `Bea Board ${stamp}`, {
    relation: "admin",
    object: `club:${club.id}`,
  });
  const teams = await newPerson(request, office, "journey-teams", `Tom Teams ${stamp}`, {
    relation: "manager",
    object: `club:${club.id}`,
  });
  await acceptDpa(request, club.id, asBearer(board.token));
  for (const person of [board, teams]) await addMember(request, club.id, asBearer(board.token), person.email);
  return { club, board, teams };
}
