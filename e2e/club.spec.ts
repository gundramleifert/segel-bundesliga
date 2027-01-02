import type { APIRequestContext, Page } from "@playwright/test";

import { describeStory, expect, test } from "./fixtures";
import { expectNoSidewaysScroll, openSection, openSwitcher } from "./layout";
import { bearer, devUsers, managedClub, signIn, type DevUser } from "./session";

/** Stories V-12 and V-2: the team manager's own screen, with the matchdays and the lineup.
 *
 * `api/tests/stories/test_lineup.py` proves the rule (the crew comes from the squad);
 * `test_my_clubs.py` proves the list. What a browser adds: a team manager finds their
 * club's matchdays on `/club` without any admin route, names a crew there, and the public
 * matchday page shows it; and a person in two clubs picks one in the navigation, which
 * opens it (`?club=`), and a bare `/club` later opens the last one shown again — a
 * per-browser convenience, since an account has no home club (Story Z-2). Stories Z-5, V-8, V-9 and
 * V-10: the club's admin adds a person as member on the Members tab, and they leave again.
 */

test.describe.configure({ mode: "serial" });

const ADMIN = "admin@sbl.example.com";

async function aTeamManager(request: APIRequestContext): Promise<DevUser> {
  // ASVW is the test club (`app/seed_users.py`), with a team in every seeded series.
  const manager = (await devUsers(request)).find(
    // Its admin, who organizes it (and holds `team_manager` too) — by role, not by name.
    (a) => a.roles.includes("club_admin") && a.email.endsWith("@asvw.example.com"),
  );
  expect(manager, "the seed gives ASVW an admin").toBeTruthy();
  return manager!;
}

/** The club's page in my space (Stories S-7, Z-10), on one of its sections. */
async function openMyClub(
  page: Page,
  clubId: number,
  section: "people" | "crews" | "squads" = "crews",
): Promise<void> {
  await page.goto(`/me/club/${clubId}/${section}`);
  await expect(page.getByTestId("layout-breadcrumb")).toBeVisible();
  await expect(page.getByTestId(`workspace-content-club-${section}`)).toBeVisible();
}

describeStory("V-2/V-12/S-7: as a team manager I name the crew for a matchday from my club's page", () => {
  test("the matchdays are listed and a crew is named from the squad", async ({ page, request, season2 }) => {
    // The test club sails the 2. Liga's practice season; its planned act is still to be lined up.
    const CLUB_ACTS = [season2.final, season2.live, season2.planned];
    const PLANNED_ACT = season2.planned;
    const manager = await aTeamManager(request);
    const clubId = await managedClub(request, manager.email);
    // The practice crew of four again, as the season built it: an earlier run on this
    // stack added a fifth, and the squad of ten would run out of people to add.
    const squad = season2.squads[String(clubId)];
    const reset = await request.put(`/api/admin/events/${PLANNED_ACT}/crew`, {
      headers: await bearer(request, ADMIN),
      data: {
        team_id: season2.registrations[String(clubId)],
        members: squad.slice(0, 4).map((id, i) => ({ person_id: id, role: i === 0 ? "helm" : "crew" })),
      },
    });
    expect(reset.ok(), await reset.text()).toBeTruthy();
    await signIn(page, manager.email);
    await openMyClub(page, clubId);
    await expect(page.getByTestId("my-club-events-list")).toBeVisible();

    // Every act of the club's practice season is there — "these three", not "exactly
    // three": the lifecycle spec adds events on the same stack (see docs/gotchas).
    for (const act of CLUB_ACTS) {
      await expect(page.getByTestId(`my-club-event-${act}`)).toBeVisible();
    }

    await page.getByTestId(`my-club-event-open-${PLANNED_ACT}`).click();
    const prefix = `my-club-lineup-${PLANNED_ACT}`;
    await expect(page.getByTestId(prefix)).toBeVisible();
    await expect(page.getByTestId(`${prefix}-size-hint`)).toBeVisible();

    // The squad is on the left, not a search over everyone; a click moves a person to the
    // right, where their role for the day sits beside them; Save writes the list.
    const panes = `${prefix}-panes`;
    const available = page.getByTestId(`${panes}-available-list`).getByRole("listitem");
    await expect(available.first()).toBeVisible();
    const before = await available.count();
    const firstId = (await available.first().locator("button").getAttribute("data-testid"))!.replace(
      `${panes}-available-`,
      "",
    );
    await page.getByTestId(`${panes}-available-${firstId}`).click();
    await expect(page.getByTestId(`${panes}-selected-${firstId}`)).toBeVisible();
    await expect(available).toHaveCount(before - 1);
    await page.getByTestId(`${prefix}-role-${firstId}`).selectOption("helm");
    await expect(page.getByTestId(`${prefix}-unsaved`)).toBeVisible();
    await page.getByTestId(`${prefix}-save`).click();
    await expect(page.getByTestId(`${prefix}-message-success`)).toBeVisible();

    // The lineup survives a reload — it was written, not kept in the page.
    await page.reload();
    await expect(page.getByTestId(`${panes}-selected-${firstId}`)).toBeVisible();
    await expect(page.getByTestId(`${prefix}-role-${firstId}`)).toHaveValue("helm");

    // And the public matchday page shows the same person in the crew tab.
    const teams = (await (await request.get(`/api/events/${PLANNED_ACT}/crew`)).json()) as {
      teams: { team: { id: number }; crew: { id: number }[] }[];
    };
    const named = teams.teams.find((t) => t.crew.some((c) => c.id === Number(firstId)));
    expect(named, "the crew is on the public matchday").toBeTruthy();
    await page.goto(`/events/${PLANNED_ACT}/crews`);
    await expect(
      page.getByTestId(`matchday-crew-row-${named!.team.id}-${firstId}`),
    ).toBeVisible();
  });

  test("a person in two clubs finds both in my space, and is an organizer in only one", async ({
    page,
    request,
  }) => {
    const manager = await aTeamManager(request);
    // Make them a member of a second club as well. The league office adds someone who is
    // already in a club to a second one (#40); nobody has to accept it.
    const admin = await bearer(request, ADMIN);
    const clubs = (await (await request.get("/api/admin/clubs?limit=50", { headers: admin })).json()) as {
      items: { id: number; slug: string; name: string }[];
    };
    const second = clubs.items.find((c) => c.slug === "kyc-sh")!;
    const added = await request.post(`/api/clubs/${second.id}/members`, {
      headers: admin,
      data: { email: manager.email },
    });
    if (!added.ok()) {
      // The other browser project ran first on this stack and the membership exists.
      expect(added.status(), await added.text()).toBe(409);
      expect(await added.text()).toContain("membership-exists");
    }
    // Undone at the end: a spec after this one counts this person's clubs (Story Z-10's
    // real people) and would find KYC among them.
    try {
      await inBothClubs();
    } finally {
      await leaveClub(request, admin, second.id, manager.id);
    }

    async function inBothClubs() {
      await signIn(page, manager.email);
      // Both clubs are in the switcher (Story Z-10) — a member of the second, the
      // organizer of the first. Which club is open is the URL's business, nothing else.
      await page.goto("/me");
      const own = await managedClub(request, manager.email);
      await openSwitcher(page);
      await expect(page.getByTestId(`workspace-switcher-club-${own}-relations-admin`)).toBeVisible();
      const entry = page.getByTestId(`workspace-switcher-club-${second.id}`);
      await expect(entry.getByTestId(`workspace-switcher-club-${second.id}-relations-member`)).toBeVisible();
      await expect(entry.getByTestId(`workspace-switcher-club-${second.id}-relations-admin`)).toHaveCount(0);
      await entry.click();
      await expect(page).toHaveURL(new RegExp(`/me/club/${second.id}`));

      // A member, not an organizer, of the second club: the squad is shown read-only, and
      // the club's money is not theirs to see.
      await openSection(page, "club", "squads");
      await page.locator('[data-testid^="my-club-team-open-"]').first().click();
      await expect(page.getByTestId("admin-squad-management")).toBeVisible();
      await expect(page.getByTestId("admin-squad-panes")).toHaveCount(0);
      await expect(page.getByTestId("workspace-section-club-decide-claims")).toHaveCount(0);
    }
  });
});

describeStory("V-12: the club's squads and crews are tables, in the server's order, the waiting row marked", () => {
  test("each table shows the rows as the server orders them and marks what the badge counts", async ({ page, request }, testInfo) => {
    const manager = await aTeamManager(request);
    const clubId = await managedClub(request, manager.email);
    type Row = { team_id: number; event_id: number | null; number?: number; needs: string[] };
    const mine = (
      (await (await request.get("/api/clubs/mine", { headers: await bearer(request, manager.email) })).json()) as {
        club: { id: number };
        events: Row[];
        squads: Row[];
      }[]
    ).find((c) => c.club.id === clubId)!;
    const rowOf = (e: Row) => ((e.number ?? 1) > 1 ? `${e.event_id}-${e.number}` : String(e.event_id));

    await signIn(page, manager.email);
    await openMyClub(page, clubId, "squads");
    const squads = page.getByTestId("my-club-teams-list").locator("tbody tr");
    await expect(squads).toHaveCount(mine.squads.length);
    expect(await squads.evaluateAll((rows) => rows.map((r) => r.getAttribute("data-testid")))).toEqual(
      mine.squads.map((s) => `my-club-team-${s.team_id}`),
    );
    for (const squad of mine.squads) {
      await expect(page.getByTestId(`my-club-team-need-${squad.team_id}`)).toHaveCount(squad.needs.length);
    }
    await expectNoSidewaysScroll(page, testInfo);

    await openMyClub(page, clubId, "crews");
    const events = page.getByTestId("my-club-events-list").locator("tbody tr");
    await expect(events).toHaveCount(mine.events.length);
    expect(await events.evaluateAll((rows) => rows.map((r) => r.getAttribute("data-testid")))).toEqual(
      mine.events.map((e) => `my-club-event-${rowOf(e)}`),
    );
    for (const event of mine.events) {
      await expect(page.getByTestId(`my-club-event-need-${rowOf(event)}`)).toHaveCount(event.needs.length);
    }
    await expectNoSidewaysScroll(page, testInfo);
  });
});

describeStory("V-1: without a search, the squad's left pane is the club's own members", () => {
  test("the pane lists members only until a search widens it", async ({ page, request }) => {
    const manager = await aTeamManager(request);
    const clubId = await managedClub(request, manager.email);
    const headers = await bearer(request, manager.email);
    const members = new Set(
      (
        (await (await request.get(`/api/admin/people?club_id=${clubId}&limit=100`, { headers })).json()) as {
          items: { id: number }[];
        }
      ).items.map((p) => p.id),
    );
    const mine = (
      (await (await request.get("/api/clubs/mine", { headers })).json()) as {
        club: { id: number };
        squads: { team_id: number; series: unknown }[];
      }[]
    ).find((c) => c.club.id === clubId)!;
    const teamId = mine.squads.find((s) => s.series)!.team_id;

    await signIn(page, manager.email);
    await page.goto(`/me/club/${clubId}/squads/${teamId}`);
    const rows = page.locator('[data-testid^="admin-squad-panes-available-row-"]');
    await expect(rows.first().or(page.getByTestId("admin-squad-panes-available-empty"))).toBeVisible();
    const ids = await rows.evaluateAll((els) =>
      els.map((el) => Number(el.getAttribute("data-testid")!.replace("admin-squad-panes-available-row-", ""))),
    );
    expect(ids.filter((id) => !members.has(id)), "only the club's members without a search").toEqual([]);
  });
});

describeStory("Z-5/V-8/V-9/V-10: the Members tab — the admin adds by email, the member leaves", () => {
  test("the club's admin adds someone as member, they see the roster and leave again", async ({
    page,
    request,
  }) => {
    // The seed's one official per club is its admin; ASVW's is the manager used above.
    const clubAdmin = await aTeamManager(request);
    expect(clubAdmin.roles, "the seeded official is the club's admin").toContain("club_admin");
    const guest = "gast@sbl.example.com"; // seeded, no club, no role
    const clubs = (await (await request.get("/api/clubs/mine", { headers: await bearer(request, clubAdmin.email) })).json()) as {
      club: { id: number };
      may_admin: boolean;
    }[];
    const club = clubs.find((c) => c.may_admin)!.club;
    const object = `club:${club.id}`;
    const panel = `my-club-access-${club.id}`;

    // Clean slate for the guest with this club, whatever an earlier project run left.
    const admin = await bearer(request, ADMIN);
    const tuples = (await (await request.get(`/api/auth/tuples?object=${object}`, { headers: admin })).json()) as {
      id: number;
      user: string;
      relation: string;
    }[];
    for (const row of tuples.filter((r) => r.user === guest)) {
      const removed = await request.delete(`/api/auth/tuples/${row.id}`, { headers: admin });
      expect(removed.ok(), await removed.text()).toBeTruthy();
    }
    const guestHeaders = await bearer(request, guest);
    const guestId = ((await (await request.get("/api/auth/me", { headers: guestHeaders })).json()) as { id: number }).id;
    await leaveClub(request, admin, club.id, guestId);

    // The club's admin adds the guest by email: *＋ Person*, someone on record, a dialog —
    // the list stays put. A page of the list at a time, so the guest is found by address.
    await signIn(page, clubAdmin.email);
    await openMyClub(page, club.id, "people");
    await expect(page.getByTestId("my-club-people-table")).toBeVisible();
    await page.getByTestId("my-club-people-search-input").fill(guest);
    await expect(page.getByTestId(`my-club-member-relation-${guestId}-member`)).toHaveCount(0);
    await page.getByTestId(`${panel}-open`).click();
    await page.getByTestId(`${panel}-mode-email`).check();
    await page.getByTestId(`${panel}-email`).fill(guest);
    // Someone on record starts at member; a new member may take a second role at once.
    await expect(page.getByTestId(`${panel}-relation-member`)).toBeChecked();
    await page.getByTestId(`${panel}-relation-treasurer`).check();
    await page.getByTestId(`${panel}-add`).click();
    await expect(page.getByTestId(`${panel}-dialog`)).toHaveCount(0);
    // A member at once — no acceptance step, they are in no other club — so the list shows
    // them straight away, with both roles; the row's "⋯" takes one away.
    await expect(page.getByTestId(`my-club-member-relation-${guestId}-member`)).toBeVisible();
    const treasurer = page.getByTestId(`my-club-member-relation-${guestId}-treasurer`);
    await expect(treasurer).toBeVisible();
    await page.locator('[data-testid^="my-club-member-actions-"]').click();
    await page.locator('[data-testid^="my-club-member-revoke-treasurer-"]').click();
    await expect(treasurer).toHaveCount(0);
    // The same menu gives a role back — no second trip through *＋ Person*.
    await page.locator('[data-testid^="my-club-member-actions-"]').click();
    await page.locator('[data-testid^="my-club-member-grant-treasurer-"]').click();
    await expect(treasurer).toBeVisible();
    await page.locator('[data-testid^="my-club-member-actions-"]').click();
    await page.locator('[data-testid^="my-club-member-revoke-treasurer-"]').click();
    await expect(treasurer).toHaveCount(0);
    await expect(page.getByTestId(`my-club-member-relation-${guestId}-member`)).toBeVisible();

    // Membership is no role to take away from oneself: the admin's own row ends no
    // membership — that is *Leave*.
    await page.getByTestId("my-club-people-search-input").fill(clubAdmin.email);
    await expect(page.getByTestId(`my-club-member-relation-${clubAdmin.id}-admin`)).toBeVisible();
    await page.locator('[data-testid^="my-club-member-actions-"]').click();
    await expect(page.locator('[data-testid^="my-club-member-revoke-admin-"]')).toBeVisible();
    await expect(page.locator('[data-testid^="my-club-member-revoke-member-"]')).toHaveCount(0);
    await page.keyboard.press("Escape");

    // The guest now has the club: the roster, themselves and its admin in it, and the
    // way out — but neither *＋ Person* nor a row's "⋯", which are the organizers'.
    await signIn(page, guest);
    await openMyClub(page, club.id, "people");
    await expect(page.getByTestId("my-club-people-table")).toBeVisible();
    await page.getByTestId("my-club-people-search-input").fill(guest);
    await expect(page.getByTestId(`my-club-member-relation-${guestId}-member`)).toBeVisible();
    await page.getByTestId("my-club-people-search-input").fill(clubAdmin.email);
    await expect(page.getByTestId(`my-club-member-relation-${clubAdmin.id}-admin`)).toBeVisible();
    await expect(page.getByTestId(`${panel}-open`)).toHaveCount(0);
    await expect(page.locator('[data-testid^="my-club-member-actions-"]')).toHaveCount(0);
    await page.getByTestId("my-club-leave").click();
    await page.getByTestId("my-club-leave-confirm").click();
    // The club is no longer theirs: back on my space, without it.
    await expect(page.getByTestId("me-overview")).toBeVisible();
    await openSwitcher(page);
    await expect(page.getByTestId(`workspace-switcher-club-${club.id}`)).toHaveCount(0);

    // Back as the admin: the guest is no longer on the list.
    await signIn(page, clubAdmin.email);
    await openMyClub(page, club.id, "people");
    await page.getByTestId("my-club-people-search-input").fill(guest);
    await expect(page.getByTestId("my-club-people-table")).toBeVisible();
    await expect(page.getByTestId(`my-club-member-relation-${guestId}-member`)).toHaveCount(0);
  });
});

/** Ends the membership of the account `userId` in the club, if it has one — membership
 *  is a person's, not a tuple (#40), so the roster names the person to remove. */
async function leaveClub(request: APIRequestContext, headers: Record<string, string>, clubId: number, userId: number) {
  const roster = (await (await request.get(`/api/clubs/${clubId}/members`, { headers })).json()) as {
    person_id: number;
    user_id: number | null;
  }[];
  for (const member of roster.filter((m) => m.user_id === userId)) {
    const removed = await request.delete(`/api/clubs/${clubId}/members/${member.person_id}`, { headers });
    expect(removed.ok(), await removed.text()).toBeTruthy();
  }
}
