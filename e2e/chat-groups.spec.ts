import type { APIRequestContext } from "@playwright/test";

import { describeStory, expect, test } from "./fixtures";
import { openSection } from "./layout";
import { bearer, signIn } from "./session";

/** Stories VA-16 and S-10 (#72): a race officer gives a phone number in their profile, the
 * event's organizer finds it on the officials' list and keeps the chat groups' links, which
 * stand on the event's overview. Who sees which link is `test_event_chat_groups.py`'s. */

const ADMIN = "admin@sbl.example.com";
const ORGA = "orga@sbl.example.com";
const OFFICER = "regatta@sbl.example.com";
const PHONE = "+49 171 5550123";
const UMPIRES = "https://chat.whatsapp.com/E2eUmpires";

type Context = { kind: string; id: number; status?: string; relations: string[] };

/** Act 3 of the 2. Liga — the seeded event `orga@` organizes, still planned. */
async function act3(request: APIRequestContext): Promise<number> {
  const response = await request.get("/api/me/contexts", { headers: await bearer(request, ORGA) });
  expect(response.ok(), await response.text()).toBeTruthy();
  const { contexts } = (await response.json()) as { contexts: Context[] };
  const event = contexts.find((c) => c.kind === "event" && c.relations.includes("manager") && c.status === "planned");
  expect(event, "orga@ organizes a planned event in the seed").toBeTruthy();
  return event!.id;
}

/** `regatta@` race officer of the event; the undo takes the tuple, the number and the links
 *  away again — other specs count what `regatta@` holds. */
async function officerOn(request: APIRequestContext, event: number) {
  const admin = await bearer(request, ADMIN);
  const object = `event:${event}`;
  const added = await request.post("/api/auth/tuples", {
    headers: admin,
    data: { user: OFFICER, relation: "race_officer", object },
  });
  if (!added.ok()) expect(await added.text()).toContain("tuple-exists");
  return async () => {
    const rows = (await (await request.get(`/api/auth/tuples?object=${object}`, { headers: admin })).json()) as {
      id: number;
      user: string;
      relation: string;
    }[];
    for (const row of rows.filter((r) => r.user === OFFICER && r.relation === "race_officer")) {
      expect((await request.delete(`/api/auth/tuples/${row.id}`, { headers: admin })).ok()).toBeTruthy();
    }
    const officer = await bearer(request, OFFICER);
    expect((await request.patch("/api/people/me", { headers: officer, data: { phone: null } })).ok()).toBeTruthy();
    const orga = await bearer(request, ORGA);
    expect((await request.put(`/api/admin/events/${event}/chat-groups`, { headers: orga, data: {} })).ok()).toBeTruthy();
  };
}

describeStory("VA-16: the event's chat groups and its officials' phone list", () => {
  test("a race officer gives a number, the organizer sees it and keeps the groups' links", async ({ page, request }) => {
    const eventId = await act3(request);
    const undo = await officerOn(request, eventId);
    try {
      // S-10: the number is the officer's own, given in their profile.
      await signIn(page, OFFICER);
      await page.goto("/me/profile/account");
      await page.getByTestId("account-profile-phone-input").fill(PHONE);
      const saved = page.waitForResponse((r) => r.request().method() === "PATCH" && new URL(r.url()).pathname === "/api/people/me");
      await page.getByTestId("account-profile-save-button").click();
      expect((await saved).status()).toBe(200);

      // VA-16: the organizer finds it in Set up › People, and keeps the links there.
      await signIn(page, ORGA);
      await page.goto(`/me/event/${eventId}`);
      await openSection(page, "event", "people");
      const officials = page.getByTestId("me-event-officials");
      await expect(officials.getByText(PHONE)).toBeVisible();
      await page.getByTestId("me-event-chat-groups-umpires").fill(UMPIRES);
      await page.getByTestId("me-event-chat-groups-save").click();
      await expect(page.getByTestId("me-event-chat-groups-message-success")).toBeVisible();

      await openSection(page, "event", "overview");
      await expect(page.getByTestId("me-event-chat-group-umpires")).toHaveAttribute("href", UMPIRES);
      await expect(page.getByTestId("me-event-chat-group-sailors")).toHaveCount(0);
    } finally {
      await undo();
    }
  });
});
