import { describeStory, expect, test } from "./fixtures";
import { expectNoSidewaysScroll } from "./layout";
import { bearer, signIn } from "./session";

const ADMIN = "admin@sbl.example.com";
const BOARD = "board@asvw.example.com"; // ASVW's admin
const MCP_HEADERS = { Accept: "application/json, text/event-stream", "Content-Type": "application/json" };
const LIST = { jsonrpc: "2.0", id: 1, method: "tools/list", params: {} };

async function person(request: Parameters<typeof bearer>[0], email: string, name: string) {
  const made = await request.post("/api/auth/users", {
    headers: await bearer(request, ADMIN),
    data: { email, display_name: name, roles: [] },
  });
  expect(made.ok(), await made.text()).toBeTruthy();
}

describeStory("S-11: MCP access — connections listed in Me, a new one on a page of its own", () => {
  test("a token is shown once in the setup, works on its area, and stops when revoked", async ({ page, request }, testInfo) => {
    const email = `pat${Date.now()}${testInfo.project.name}@example.com`;
    await person(request, email, "Ava Token");

    await signIn(page, email);
    await page.goto("/me/profile/tokens");
    const section = page.getByTestId("my-space-tokens");
    await expect(page.getByTestId("my-space-tokens-empty")).toBeVisible();

    await page.getByTestId("my-space-tokens-new").click();
    await expect(page).toHaveURL(/\/me\/profile\/tokens\/new$/);
    await page.getByTestId("my-space-token-area").selectOption("me");
    await expect(page.getByTestId("my-space-token-target")).toContainText(/Only you|Nur Sie selbst/);
    await page.getByTestId("my-space-token-scope-read_write").click();
    await expect(page.getByTestId("my-space-token-address")).toContainText(/\/api\/mcp\/me$/);
    await expectNoSidewaysScroll(page, testInfo);

    const wide = (page.viewportSize()?.width ?? 0) >= 640;
    if (wide) await page.getByTestId("my-space-token-program-code").click();
    else await page.getByTestId("my-space-token-program").selectOption("code");
    await expect(page.getByTestId("my-space-token-setup")).toContainText("Bearer <TOKEN>");
    await page.getByTestId("my-space-token-create").click();
    await expect(page.getByTestId("my-space-token-made")).toBeVisible();
    const token = await page.getByTestId("my-space-token-secret").inputValue();
    expect(token).toMatch(/^sbl_pat_/);
    await expect(page.getByTestId("my-space-token-setup")).toContainText(
      new RegExp(`claude mcp add --transport http \\S+ \\S+/api/mcp/me --header "Authorization: Bearer ${token}"`),
    );

    await page.getByTestId("my-space-token-done").click();
    await expect(page).toHaveURL(/\/me\/profile\/tokens$/);
    await expect(section).not.toContainText(token);
    await expect(section.locator('[data-testid$="-what"]')).toContainText(/Only you|Nur Sie selbst/);

    const ask = (path: string) =>
      request.post(path, { headers: { ...MCP_HEADERS, Authorization: `Bearer ${token}` }, data: LIST });
    expect((await ask("/api/mcp/me")).status()).toBe(200);
    expect((await ask("/api/mcp/office")).status()).toBe(403);

    const revoke = section.locator('[data-testid$="-revoke"]').first();
    await revoke.click();
    await section.getByRole("button", { name: /revoke for good|endgültig widerrufen/i }).click();
    await expect(page.getByTestId("my-space-tokens-empty")).toBeVisible();
    expect((await ask("/api/mcp/me")).status()).toBe(401);
  });

  // Offered are only the clubs I hold a relation on myself (decided 2026-12-31) — the
  // league office's seeded admin holds none; ASVW's admin holds ASVW.
  test("a club token applies to one club, chosen by searching", async ({ page }, testInfo) => {
    await signIn(page, BOARD);
    await page.goto("/me/profile/tokens/new");
    await page.getByTestId("my-space-token-area").selectOption("club");
    const target = page.getByTestId("my-space-token-target");
    await expect(target).toHaveValue("");
    await page.getByTestId("my-space-token-target-search").fill("Warnem");
    const option = target.locator("option").nth(1);
    await expect(option).toBeAttached();
    const club = (await option.textContent())!.trim();
    await target.selectOption({ label: club });
    if ((page.viewportSize()?.width ?? 0) >= 640) await page.getByTestId("my-space-token-program-other").click();
    else await page.getByTestId("my-space-token-program").selectOption("other");
    await page.getByTestId("my-space-token-create").click();
    await expect(page.getByTestId("my-space-token-made")).toBeVisible();
    await expectNoSidewaysScroll(page, testInfo);
    await page.getByTestId("my-space-token-done").click();
    await expect(page.getByTestId("my-space-tokens-rows")).toContainText(club);
  });
});
