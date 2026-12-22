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

    // The jury office (#91): its own context, reached from the switcher's list of offices.
    await signIn(page, ADMIN);
    await page.goto("/me/jury");
    await expect(page.getByTestId("workspace-jury")).toBeVisible();
    await expectNoSidewaysScroll(page, testInfo);
    // *Office › Jury* is gone; its address leads to the Season.
    await page.goto(`/office/jury?events=${event}`);
    await expect(page).toHaveURL(new RegExp(`/me/jury/season\\?events=${event}$`));
    // An event's own pages before it opened in place lead to its row in *Events*.
    await page.goto(`/me/jury/event/${event}/messages`);
    await expect(page).toHaveURL(new RegExp(`/me/jury/events\\?event=${event}$`));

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

    // JU-3: *Events* lists every event to staff with its counts, one row each; a click
    // opens it in place (`?event=`), a second closes it — as a club's teams.
    await openSection(page, "jury", "events");
    await expect(page.getByTestId(`jury-event-${event}-staffing`)).toHaveText(/\d+ approved · \d+ available · \d+ asked · \d+ declined/);
    await page.getByTestId(`jury-event-${event}-toggle`).click();
    await expect(page).toHaveURL(new RegExp(`/me/jury/events\\?event=${event}$`));
    await expect(page.getByTestId(`jury-event-${event}-jury`)).toBeVisible();
    // The pool's judge is not asked yet: *＋ Judge* finds them, and asking is adding.
    await expect(page.getByTestId(`jury-member-${userId}`)).toHaveCount(0);
    await page.getByTestId("jury-ask-open").click();
    await page.getByTestId("jury-ask-search").fill(email);
    await page.getByTestId("jury-ask-note").fill("Bitte bis Freitag.");
    await page.getByTestId(`jury-ask-${userId}`).click();
    await expect(page.getByTestId(`jury-ask-${userId}`)).toHaveCount(0);
    await page.getByTestId("jury-ask-search").press("Escape");
    await expect(page.getByTestId("jury-ask-search")).toHaveCount(0);
    await expect(page.getByTestId(`jury-${event}-${userId}-state`)).toHaveText(/asked/i);
    await expect(page.getByTestId("jury-group-invited")).toContainText("Jule Richter");
    await expectNoSidewaysScroll(page, testInfo);

    // The Season still shows the pool with the event as a column, its header leading to
    // the event's row.
    await page.goto(`/me/jury/season?q=${q}&events=${event}`);
    await expect(page.getByTestId(`jury-${event}-${userId}-state`)).toHaveText(/asked/i);
    await page.getByTestId(`jury-open-${event}`).click();
    await expect(page).toHaveURL(new RegExp(`/me/jury/events\\?event=${event}$`));
    await expect(page.getByTestId(`jury-event-${event}-jury`)).toBeVisible();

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

    // JU-5: the overview's to-do leads to the event's row, open; the judge stands among
    // those available, and the organizer approves.
    await signIn(page, ADMIN);
    await page.goto("/me/jury");
    await page.getByTestId(`jury-todo-available-${event}`).click();
    await expect(page).toHaveURL(new RegExp(`/me/jury/events\\?event=${event}$`));
    await expect(page.getByTestId("jury-group-available")).toContainText("Jule Richter");
    await page.getByTestId(`jury-${event}-${userId}-approve`).click();
    await expect(page.getByTestId(`jury-${event}-${userId}-state`)).toHaveText(/approved/i);
    await expect(page.getByTestId("jury-group-approved")).toContainText("Jule Richter");
    await expect(page.getByTestId(`jury-${event}-${userId}-off`)).toBeVisible();
    await expectNoSidewaysScroll(page, testInfo);

    // JU-6: below the event's jury, writing to it by state — approved by default, the
    // count shown before sending.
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
    // A second click on the row closes it.
    await page.getByTestId(`jury-event-${event}-toggle`).click();
    await expect(page.getByTestId(`jury-event-${event}-jury`)).toHaveCount(0);
    await expect(page).toHaveURL(/\/me\/jury\/events$/);
    await expectNoSidewaysScroll(page, testInfo);

    await signIn(page, email);
    await page.goto("/me/profile/jury");
    await expect(page.getByTestId(`me-jury-state-${event}`)).toHaveText(/approved/i);
    await expect(page.getByTestId(`me-jury-available-${event}`)).toHaveCount(0);

    // Leave the seeded event's jury as it was.
    await request.delete(`/api/jury/events/${event}/judges/${userId}`, { headers: admin });
  });
});
