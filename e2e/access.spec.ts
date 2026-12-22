import { describeStory, expect, test } from "./fixtures";
import { freshAddress } from "./mailbox";
import { openSection } from "./layout";
import { bearer, signIn } from "./session";

/** Story A-8 (2026-12-01): the league office makes an account for someone — first name,
 * last name, address — and gives it the role it starts with, in one dialog of *Access*. */

const ADMIN = "admin@sbl.example.com";

describeStory("A-8: the league office makes an account with its role", () => {
  test("New account: names, address and the club's admin, in one go", async ({ page, request }) => {
    const clubs = (await (await request.get("/api/clubs?q=ASVW&limit=10", { headers: await bearer(request, ADMIN) })).json())
      .items as { id: number; name: string; short_name: string }[];
    const club = clubs.find((c) => c.short_name === "ASVW")!;
    const email = freshAddress("a8-new");

    await signIn(page, ADMIN);
    await page.goto("/office");
    await openSection(page, "office", "accounts");
    await page.getByTestId("admin-accounts-new-open").click();
    // Nothing to grant until the person is named.
    await expect(page.getByTestId("admin-accounts-tuple-submit-new")).toBeDisabled();
    await page.getByTestId("admin-accounts-new-first-name").fill("Svea");
    await page.getByTestId("admin-accounts-new-last-name").fill("Segler Neu");
    await page.getByTestId("admin-accounts-new-email").fill(email);
    // Only what the form can pick an object of, each worded — `person` was offered with no
    // list and its raw key for a label (2026-12-22).
    const types = page.getByTestId("admin-accounts-tuple-type-new").locator("option");
    expect(await types.evaluateAll((os) => os.map((o) => (o as HTMLOptionElement).value))).toEqual(["site", "club", "series", "event"]);
    await expect(types.filter({ hasText: "objectTypeLabels" })).toHaveCount(0);
    await page.getByTestId("admin-accounts-tuple-type-new").selectOption("club");
    await page.getByTestId("admin-accounts-tuple-relation-new").selectOption("admin");
    await page.getByTestId("admin-accounts-tuple-object-new").selectOption(String(club.id));
    await page.getByTestId("admin-accounts-tuple-submit-new").click();

    // The dialog closes and the list shows the new account, with its role.
    await expect(page.getByTestId("admin-accounts-new-dialog")).toHaveCount(0);
    await expect(page.getByTestId("admin-accounts-search-input")).toHaveValue(email);
    const made = (await (await request.get(`/api/auth/users?q=${encodeURIComponent(email)}`, { headers: await bearer(request, ADMIN) })).json())
      .items[0] as { id: number; display_name: string };
    expect(made.display_name).toBe("Svea Segler Neu");
    await expect(page.getByTestId(`admin-accounts-tuples-${made.id}`)).toContainText(club.name);
  });
});
