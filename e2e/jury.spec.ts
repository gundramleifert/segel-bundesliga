import { describeStory, expect, test } from "./fixtures";
import { expectNoSidewaysScroll, openSection } from "./layout";
import { bearer, signIn } from "./session";

const ADMIN = "admin@sbl.example.com"; // the site's admin is jury organizer too (JU-1)

describeStory("JU-1/JU-2/JU-3/JU-4/JU-5/JU-6: the jury organizer staffs an event from the pool of judges", () => {
  test("added to the pool, asked, answering and approved", async ({ page, request }, testInfo) => {
    const admin = await bearer(request, ADMIN);
    // A fresh account each run, so the pool and its requests start empty for them.
    const email = `ju-${Date.now()}-${test.info().project.name}@example.com`;
    const made = await request.post("/api/auth/users", { headers: admin, data: { email, display_name: "Jule Richter", roles: [] } });
    expect(made.ok(), await made.text()).toBeTruthy();
    const userId = ((await made.json()) as { id: number }).id;
    const events = (await (await request.get("/api/jury/events?limit=100", { headers: admin })).json()) as {
      items: { id: number }[];
    };
    const event = events.items[0].id;
    const q = encodeURIComponent(email);

    // The jury office (#91): its own context, reached from the switcher's list of offices;
    // its overview lists the events to staff with their counts, each leading inside.
    await signIn(page, ADMIN);
    await page.goto("/me/jury");
    await expect(page.getByTestId("workspace-jury")).toBeVisible();
    await expect(page.getByTestId(`jury-event-${event}-staffing`)).toHaveText(/\d+ approved · \d+ available · \d+ asked · \d+ declined/);
    await expectNoSidewaysScroll(page, testInfo);
    // *Office › Jury* is gone; its address leads to the Season.
    await page.goto(`/office/jury?events=${event}`);
    await expect(page).toHaveURL(new RegExp(`/me/jury/season\\?events=${event}$`));

    // JU-1: the organizer finds the account and puts it in the pool.
    await page.goto(`/me/jury/pool?q=${q}`);
    await page.getByTestId("jury-add-open").click();
    await page.getByTestId("jury-candidate-search").fill(email);
    await page.getByTestId(`jury-candidate-add-${userId}`).click();
    // Escape inside the dialog: the added candidate's button is gone, and with it the focus.
    await page.getByTestId("jury-candidate-search").press("Escape");
    await expect(page.getByTestId("jury-candidate-search")).toHaveCount(0);
    await expect(page.getByTestId(`jury-pool-row-${userId}`)).toBeVisible();
    await expectNoSidewaysScroll(page, testInfo);

    // JU-3: in the Season, the event a column, the judge ticked and asked.
    await openSection(page, "jury", "season");
    await page.goto(`/me/jury/season?q=${q}`);
    await page.getByTestId("jury-pick").selectOption(String(event));
    await expect(page.getByTestId(`jury-${event}-${userId}-state`)).toHaveText("—");
    await page.getByTestId(`jury-tick-${userId}`).check();
    await page.getByTestId("jury-note").fill("Bitte bis Freitag.");
    await page.getByTestId("jury-invite").click();
    await expect(page.getByTestId("jury-invite-success")).toBeVisible();
    await expect(page.getByTestId(`jury-${event}-${userId}-state`)).toHaveText(/asked/i);
    await expectNoSidewaysScroll(page, testInfo);

    // JU-2, JU-4: the judge says their licences and answers — a to-do until then.
    await signIn(page, email);
    await page.goto("/me/profile/jury");
    await page.getByTestId("me-jury-licence-umpire").check();
    await page.getByTestId("me-jury-licences-save").click();
    await expect(page.getByTestId("me-jury-licences-success")).toBeVisible();
    await page.getByTestId(`me-jury-available-${event}`).click();
    await expect(page.getByTestId(`me-jury-state-${event}`)).toHaveText(/available/i);
    await expectNoSidewaysScroll(page, testInfo);
    // A judge has no jury office.
    await page.goto("/me/jury");
    await expect(page.getByTestId("jury-not-found")).toBeVisible();

    // JU-5: the overview's to-do leads to the event's Staffing, filtered to those who can;
    // the organizer approves, and the judge sees it.
    await signIn(page, ADMIN);
    await page.goto("/me/jury");
    await page.getByTestId(`jury-todo-available-${event}`).click();
    await expect(page).toHaveURL(new RegExp(`/me/jury/event/${event}/staffing\\?at_${event}=available$`));
    await page.goto(`/me/jury/event/${event}/staffing?q=${q}&at_${event}=available&licence=umpire`);
    await page.getByTestId(`jury-${event}-${userId}-approve`).click();
    // Approved, they no longer match "available" — the filter that found them.
    await expect(page.getByTestId(`jury-staffing-row-${userId}`)).toHaveCount(0);
    await page.goto(`/me/jury/event/${event}/staffing?q=${q}&at_${event}=approved`);
    await expect(page.getByTestId(`jury-${event}-${userId}-state`)).toHaveText(/approved/i);
    await expectNoSidewaysScroll(page, testInfo);

    // JU-6: the event's judges written to by their state, from its Messages — approved by
    // default, the count shown before sending.
    await openSection(page, "jury-event", "messages");
    await expect(page.getByTestId("jury-messages-state-approved")).toBeChecked();
    await expect(page.getByTestId("jury-messages-count")).toHaveText(/reaches [1-9]\d* judges?/i);
    await page.getByTestId("jury-messages-state-approved").uncheck();
    await expect(page.getByTestId("jury-messages-send")).toBeDisabled();
    await page.getByTestId("jury-messages-state-approved").check();
    await page.getByTestId("jury-messages-state-available").check();
    await page.getByTestId("jury-messages-subject").fill("Anreise");
    await page.getByTestId("jury-messages-text").fill("Treffen Freitag 18 Uhr am Hafen.");
    await page.getByTestId("jury-messages-send").click();
    await expect(page.getByTestId("jury-messages-success")).toHaveText(/[1-9]\d* mails? sent/i);
    await expectNoSidewaysScroll(page, testInfo);

    await signIn(page, email);
    await page.goto("/me/profile/jury");
    await expect(page.getByTestId(`me-jury-state-${event}`)).toHaveText(/approved/i);
    await expect(page.getByTestId(`me-jury-available-${event}`)).toHaveCount(0);

    // Leave the seeded event's jury as it was.
    await request.delete(`/api/jury/events/${event}/judges/${userId}`, { headers: admin });
  });
});
