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
    // opens the event's own page inside the jury office — no card inside a card.
    await openSection(page, "jury", "events");
    await expect(page.getByTestId(`jury-event-${event}-staffing`)).toHaveText(/\d+ approved · \d+ available · \d+ asked · \d+ declined/);
    await page.getByTestId(`jury-event-${event}-open`).click();
    await expect(page).toHaveURL(new RegExp(`/me/jury/events/${event}$`));
    await expect(page.getByTestId(`jury-event-${event}-jury`)).toBeVisible();
    await expect(page.getByTestId("workspace-content-jury-events")).toBeVisible();
    // The jury is picked as a club's squad is: the pool's judges not asked on the left,
    // searched on the server; moving one right is asking them.
    await expect(page.getByTestId(`jury-picker-selected-${userId}`)).toHaveCount(0);
    await page.getByTestId("jury-ask-note").fill("Bitte bis Freitag.");
    await page.getByTestId("jury-picker-filter-input").fill(email);
    await expect(page.getByTestId(`jury-picker-available-row-${userId}`)).toContainText("no licence given");
    await page.getByTestId(`jury-picker-available-${userId}`).click();
    await expect(page.getByTestId(`jury-picker-selected-${userId}`)).toContainText("Jule Richter");
    await expect(page.getByTestId(`jury-picker-available-row-${userId}`)).toHaveCount(0);
    await expect(page.getByTestId(`jury-${event}-${userId}-state`)).toHaveText(/asked/i);
    // JU-3: the × withdraws a request not approved — back under *Available*, gone from
    // the judge's Me › Jury, no mail — and asking again puts it back.
    // It asks first, in a dialog naming the judge.
    await page.getByTestId(`jury-picker-deselect-${userId}`).click();
    await expect(page.getByTestId("jury-leave")).toContainText("Withdraw the request to Jule Richter");
    await page.getByTestId("jury-leave-confirm").click();
    await expect(page.getByTestId("jury-leave")).toHaveCount(0);
    await expect(page.getByTestId(`jury-picker-selected-${userId}`)).toHaveCount(0);
    await expect(page.getByTestId(`jury-picker-available-row-${userId}`)).toBeVisible();
    const judge = await bearer(request, email);
    const mine = (await (await request.get("/api/me/jury", { headers: judge })).json()) as { requests: unknown[] };
    expect(mine.requests).toHaveLength(0);
    await page.getByTestId(`jury-picker-available-${userId}`).click();
    await expect(page.getByTestId(`jury-${event}-${userId}-state`)).toHaveText(/asked/i);
    await expectNoSidewaysScroll(page, testInfo);
    // Back to the list.
    await page.getByTestId("jury-event-back").click();
    await expect(page).toHaveURL(/\/me\/jury\/events$/);

    // The Season still shows the pool with the event as a column, its header leading to
    // the event's page.
    await page.goto(`/me/jury/season?q=${q}&events=${event}`);
    await expect(page.getByTestId(`jury-${event}-${userId}-state`)).toHaveText(/asked/i);
    await page.getByTestId(`jury-open-${event}`).click();
    await expect(page).toHaveURL(new RegExp(`/me/jury/events/${event}$`));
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

    // JU-5: the overview's to-do leads to the event's page; the judge stands as
    // available, and the organizer approves — taking off is then the way back.
    await signIn(page, ADMIN);
    await page.goto("/me/jury");
    await page.getByTestId(`jury-todo-available-${event}`).click();
    await expect(page).toHaveURL(new RegExp(`/me/jury/events/${event}$`));
    await expect(page.getByTestId(`jury-${event}-${userId}-state`)).toHaveText(/available/i);
    await page.getByTestId(`jury-${event}-${userId}-approve`).click();
    await expect(page.getByTestId(`jury-${event}-${userId}-state`)).toHaveText(/approved/i);
    await expect(page.getByTestId(`jury-${event}-${userId}-off`)).toBeVisible();
    // Taking off asks first too; Cancel changes nothing.
    await page.getByTestId(`jury-${event}-${userId}-off`).click();
    await expect(page.getByTestId("jury-leave")).toContainText("Take Jule Richter off");
    await page.getByTestId("jury-leave-cancel").click();
    await expect(page.getByTestId("jury-leave")).toHaveCount(0);
    await expect(page.getByTestId(`jury-${event}-${userId}-state`)).toHaveText(/approved/i);
    await expectNoSidewaysScroll(page, testInfo);

    // JU-6: below the event's jury, on the same page, writing to it by state — approved
    // by default, the count shown before sending.
    await expect(page.getByTestId("jury-messages-state-approved")).toBeChecked();
    // Whom it reaches, by name — one must know whom one writes to.
    await expect(page.getByTestId("jury-messages-count")).toHaveText(/^to [1-9]\d* judges?:/i);
    await expect(page.getByTestId("jury-messages-recipients")).toContainText("Jule Richter");
    await page.getByTestId("jury-messages-state-approved").uncheck();
    await expect(page.getByTestId("jury-messages-send")).toBeDisabled();
    await expect(page.getByTestId("jury-messages-count")).toHaveCount(0);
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
