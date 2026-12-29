import { describeStory, expect, test } from "./fixtures";
import { expectNoSidewaysScroll } from "./layout";
import { bearer, signIn } from "./session";

const ADMIN = "admin@sbl.example.com";
const MCP_HEADERS = { Accept: "application/json, text/event-stream", "Content-Type": "application/json" };

describeStory("S-11: an access token for an AI assistant, made and revoked in Me", () => {
  test("a token is shown once with the line for Claude Code, works on the MCP endpoint, and stops when revoked", async ({ page, request }, testInfo) => {
    const email = `pat${Date.now()}${testInfo.project.name}@example.com`;
    const made = await request.post("/api/auth/users", {
      headers: await bearer(request, ADMIN),
      data: { email, display_name: "Ava Token", roles: [] },
    });
    expect(made.ok(), await made.text()).toBeTruthy();

    await signIn(page, email);
    await page.goto("/me/profile/tokens");
    const section = page.getByTestId("my-space-tokens");
    await expect(section).toBeVisible();
    await expect(page.getByTestId("my-space-tokens-empty")).toBeVisible();

    await page.getByTestId("my-space-token-name").fill("Claude on my laptop");
    await page.getByTestId("my-space-token-scope").selectOption("read_write");
    await page.getByTestId("my-space-token-create").click();
    const secret = page.getByTestId("my-space-token-secret");
    await expect(secret).toHaveValue(/^sbl_pat_/);
    const token = await secret.inputValue();
    await expect(page.getByTestId("my-space-token-command")).toHaveValue(
      new RegExp(`^claude mcp add --transport http \\S+ \\S+/api/mcp --header "Authorization: Bearer ${token}"$`),
    );
    await expectNoSidewaysScroll(page, testInfo);
    await page.getByTestId("my-space-token-done").click();
    await expect(page.getByTestId("my-space-token-made")).toHaveCount(0);
    await expect(section).not.toContainText(token);
    const row = section.locator('[data-testid^="my-space-token-"][data-testid$="-state"]');
    await expect(row).toHaveCount(1);

    // The token is the assistant's key to the MCP endpoint: the generic tools are listed.
    const list = { jsonrpc: "2.0", id: 1, method: "tools/list", params: {} };
    const listed = await request.post("/api/mcp", {
      headers: { ...MCP_HEADERS, Authorization: `Bearer ${token}` },
      data: list,
    });
    expect(listed.status(), await listed.text()).toBe(200);
    const names = ((await listed.json()).result.tools as { name: string }[]).map((t) => t.name);
    expect(names).toContain("call_operation");

    // Revoked, the next call is refused.
    const revoke = section.locator('[data-testid$="-revoke"]').first();
    await revoke.click();
    await section.getByRole("button", { name: /revoke for good|endgültig widerrufen/i }).click();
    await expect(page.getByTestId("my-space-tokens-empty")).toBeVisible();
    const refused = await request.post("/api/mcp", {
      headers: { ...MCP_HEADERS, Authorization: `Bearer ${token}` },
      data: list,
    });
    expect(refused.status()).toBe(401);
  });

  test("a token for one area shows that area's line alone and is refused on the others", async ({ page, request }, testInfo) => {
    const email = `pat-area${Date.now()}${testInfo.project.name}@example.com`;
    const made = await request.post("/api/auth/users", {
      headers: await bearer(request, ADMIN),
      data: { email, display_name: "Ava Area", roles: [] },
    });
    expect(made.ok(), await made.text()).toBeTruthy();

    await signIn(page, email);
    await page.goto("/me/profile/tokens");
    await page.getByTestId("my-space-token-name").fill("Results only");
    const areas = page.getByTestId("my-space-token-areas").locator('input[type="checkbox"]');
    for (const box of await areas.all()) await box.uncheck();
    await expect(page.getByTestId("my-space-token-create")).toBeDisabled();
    await page.getByTestId("my-space-token-area-race").check();
    await page.getByTestId("my-space-token-create").click();
    const token = await page.getByTestId("my-space-token-secret").inputValue();
    await expect(page.getByTestId("my-space-token-command-race")).toHaveValue(/\/api\/mcp\/race --header/);
    await expect(page.getByTestId("my-space-token-command")).toHaveCount(0);
    await expect(page.getByTestId("my-space-token-command-office")).toHaveCount(0);
    await expectNoSidewaysScroll(page, testInfo);

    const list = { jsonrpc: "2.0", id: 1, method: "tools/list", params: {} };
    const ask = (path: string) =>
      request.post(path, { headers: { ...MCP_HEADERS, Authorization: `Bearer ${token}` }, data: list });
    expect((await ask("/api/mcp/race")).status()).toBe(200);
    expect((await ask("/api/mcp/office")).status()).toBe(403);
    expect((await ask("/api/mcp")).status()).toBe(403);
  });
});
