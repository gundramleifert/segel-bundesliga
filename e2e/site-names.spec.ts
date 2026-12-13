import type { APIRequestContext, Page } from "@playwright/test";

import { describeStory, expect, test } from "./fixtures";
import { freshAddress, newestMessage, type MailMessage } from "./mailbox";
import { bearer, managedClub, signIn } from "./session";

/** Story A-16: a site names itself from its settings row — its mails, its home texts, its
 *  footer, its press contact and its data processing agreement — never from the code. The
 *  association's installation says what the code said until 2026-12-13; a club's says its
 *  own name and never the association's (docs/club-site-architecture.md). */

const ADMIN = "admin@sbl.example.com";

/** A login mail, the way someone new gets one: registering a fresh address. */
async function loginMail(request: APIRequestContext): Promise<MailMessage> {
  const email = freshAddress("a16-mail");
  const since = new Date(Date.now() - 1000);
  const sent = await request.post("/api/auth/register", {
    data: { email, first_name: "Mia", last_name: "Mail", birth_date: "1980-01-01" },
  });
  expect(sent.status(), await sent.text()).toBe(202);
  const mail = await newestMessage(request, email, since);
  return { ...mail, Text: mail.Text.replace(/\r\n/g, "\n") };
}

/** The club's data processing agreement as its admin reads it, accepted or not. */
async function dpaText(page: Page, club: number) {
  await page.goto(`/me/club/${club}/people`);
  const read = page.getByTestId("club-dpa-read");
  const text = page.getByTestId("club-dpa-text");
  await expect(read.or(text).first()).toBeVisible();
  if (await read.isVisible()) await read.click();
  return text;
}

describeStory("A-16: the association's site names itself from its row, as the code did", () => {
  test("its mails come from the association, its footer word for word", async ({ request }) => {
    const mail = await loginMail(request);
    expect(mail.From.Name).toBe("Deutsche Segel-Liga");
    expect(mail.Subject).toBe("Ihr Anmeldecode für Deutsche Segel-Liga");
    expect(mail.Text).toContain(
      "-- \nDeutsche Segel-Liga e.V.\nc/o Düsseldorfer Yacht-Club · Rotterdamer Straße 30 · 40474 Düsseldorf\n",
    );
    expect(mail.Text).toContain("vorstand@deutsche-segelliga.de");
  });

  test("its home texts, board, leagues and press contact are its data", async ({ page }) => {
    await page.goto("/");
    await expect(page.getByTestId("site-home-now")).toContainText("The top of German club sailing since 2013");
    await expect(page.locator("main")).toContainText("The Deutsche Segel-Bundesliga was started on 7 April 2013");
    await expect(page.locator("main")).toContainText("Markus Westerwalbesloh");
    await expect(page.getByTestId("site-footer")).toContainText("Pairing lists, results, live tracking, waivers and expense claims");

    await page.goto("/about");
    await expect(page.locator("main")).toContainText("Record champion: Norddeutscher Regatta Verein");
    await expect(page.getByRole("img", { name: "Tom Lukas Voigt" })).toHaveAttribute("src", "/media/DSF4037.webp");

    await page.goto("/junioren-liga/about");
    await expect(page.locator("main")).toContainText("Under the patronage of the Deutsche Segel-Liga e.V.");
    await expect(page.locator("main")).toContainText("Open to youth teams of every German sailing club.");

    await page.goto("/1-liga/press");
    await expect(page.locator("main")).toContainText("presse@deutsche-segelliga.de");
  });

  test("its data processing agreement names the association as the processor", async ({ page, request }) => {
    const board = "board@asvw.example.com"; // the seeded test club's admin
    const club = await managedClub(request, board);
    await signIn(page, board);
    const text = await dpaText(page, club);
    await expect(text).toContainText("The processor is the operator of this website, Deutsche Segel-Liga e.V.");
    await expect(page.getByTestId("club-dpa-section-3")).toContainText("The processor's obligations");
  });
});

describeStory(
  "A-16: a club's site names itself, never the association",
  () => {
    test("its mails come from the club", async ({ request }) => {
      const mail = await loginMail(request);
      expect(mail.From.Name).toBe("PSC");
      expect(mail.Subject).toBe("Ihr Anmeldecode für PSC");
      expect(mail.Text).toContain("-- \nPractice Sailing Club e. V.\nHarbour Road 1 · 00000 Example Town\n");
      expect(mail.Text).toContain("board@example.com");
      expect(`${mail.From.Name} ${mail.Subject} ${mail.Text}`).not.toContain("Segel-Liga");
    });

    test("its home and its footer name the club", async ({ page }) => {
      await page.goto("/");
      await expect(page.locator("body")).toContainText("Practice Sailing Club");
      await expect(page.getByTestId("site-footer")).toContainText("Practice Sailing Club e. V.");
      await expect(page.locator("body")).not.toContainText("Segel-Liga");
      await expect(page.locator("body")).not.toContainText("Segel-Bundesliga");
    });

    test("its data processing agreement names the club's site as the processor", async ({ page, request }) => {
      const admin = await bearer(request, ADMIN);
      const club = ((await (await request.get("/api/site")).json()) as { club: { id: number } }).club.id;
      // The club's admin — made here: the practice site has a site admin, no club admin.
      const email = freshAddress("a16-psc-admin");
      const made = await request.post("/api/auth/users", { headers: admin, data: { email, display_name: "Paula Practice", roles: [] } });
      expect(made.ok(), await made.text()).toBeTruthy();
      const granted = await request.post("/api/auth/tuples", {
        headers: admin,
        data: { user: email, relation: "admin", object: `club:${club}` },
      });
      expect(granted.ok(), await granted.text()).toBeTruthy();

      await signIn(page, email);
      const text = await dpaText(page, club);
      await expect(text).toContainText("The processor is the operator of this website, Practice Sailing Club e. V.");
      await expect(page.getByTestId("club-dpa")).not.toContainText("Segel-Liga");
    });
  },
  { profile: "club" },
);
