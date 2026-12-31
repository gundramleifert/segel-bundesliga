import { createHash, randomBytes } from "node:crypto";

import { describeStory, expect, test } from "./fixtures";
import { expectNoSidewaysScroll } from "./layout";
import { codeFor, mailMark } from "./mailbox";
import { bearer } from "./session";

const ADMIN = "admin@sbl.example.com";
const CALLBACK = "https://client.example.com/callback";
const MCP_HEADERS = { Accept: "application/json, text/event-stream", "Content-Type": "application/json" };

function pkce() {
  const verifier = randomBytes(48).toString("base64url");
  return { verifier, challenge: createHash("sha256").update(verifier).digest("base64url") };
}

describeStory("S-11: signing in from an AI app — the site's sign-in, then the consent page", () => {
  test("an app asks, the person signs in by code, allows the race area, and the app's token works there", async ({ page, request }, testInfo) => {
    const email = `oauth${Date.now()}${testInfo.project.name}@example.com`;
    const made = await request.post("/api/auth/users", {
      headers: await bearer(request, ADMIN),
      data: { email, display_name: "Otto Auth", roles: [] },
    });
    expect(made.ok(), await made.text()).toBeTruthy();

    // The app registers and sends the person to the authorization endpoint.
    const registered = await request.post("/api/oauth/register", {
      data: { redirect_uris: [CALLBACK], client_name: "Example Assistant", token_endpoint_auth_method: "none", grant_types: ["authorization_code", "refresh_token"] },
    });
    expect(registered.status(), await registered.text()).toBe(201);
    const clientId = (await registered.json()).client_id as string;
    const { verifier, challenge } = pkce();
    const resource = (await (await request.get("/.well-known/oauth-protected-resource/api/mcp/race")).json()).resource as string;
    const authorize = await request.get("/api/oauth/authorize", {
      params: { response_type: "code", client_id: clientId, redirect_uri: CALLBACK, code_challenge: challenge, code_challenge_method: "S256", state: "s1", scope: "read write", resource },
      maxRedirects: 0,
    });
    expect(authorize.status()).toBe(302);
    const consent = new URL(authorize.headers()["location"]);
    expect(consent.pathname).toBe("/oauth/consent");

    // Signed out: the site's own sign-in, by a code in the mail.
    await page.goto(consent.pathname + consent.search);
    await expect(page.getByTestId("oauth-consent-signin")).toBeVisible();
    const codeTab = page.getByTestId("account-signin-tab-signin");
    if (await codeTab.isVisible()) await codeTab.click();
    const before = await mailMark(request, email);
    await page.getByTestId("account-signin-email-input").fill(email);
    await page.getByTestId("account-signin-send-code-button").click();
    await page.getByTestId("account-signin-code-input").fill(await codeFor(request, email, before));
    await page.getByTestId("account-signin-verify-button").click();

    // The consent page: who asks, where it goes back, the race area preselected.
    await expect(page.getByTestId("oauth-consent-client")).toContainText("Example Assistant");
    await expect(page.getByTestId("oauth-consent-redirect")).toContainText("client.example.com");
    await expect(page.getByTestId("oauth-consent-area")).toContainText(/Race committee|Wettfahrtleitung/);
    await expect(page.getByTestId("oauth-consent-target")).toHaveValue("");
    await expect(page.getByTestId("oauth-consent-scope-read_write")).toHaveAttribute("aria-checked", "true");
    await expectNoSidewaysScroll(page, testInfo);

    await page.route("https://client.example.com/**", (route) => route.fulfill({ body: "back at the app" }));
    await page.getByTestId("oauth-consent-allow").click();
    await page.waitForURL(/client\.example\.com\/callback/);
    const back = new URL(page.url());
    expect(back.searchParams.get("state")).toBe("s1");

    const exchanged = await request.post("/api/oauth/token", {
      form: { grant_type: "authorization_code", code: back.searchParams.get("code")!, redirect_uri: CALLBACK, client_id: clientId, code_verifier: verifier, resource },
    });
    expect(exchanged.status(), await exchanged.text()).toBe(200);
    const access = (await exchanged.json()).access_token as string;
    const list = { jsonrpc: "2.0", id: 1, method: "tools/list", params: {} };
    const ask = (path: string) => request.post(path, { headers: { ...MCP_HEADERS, Authorization: `Bearer ${access}` }, data: list });
    expect((await ask("/api/mcp/race")).status()).toBe(200);
    expect((await ask("/api/mcp/editorial")).status()).toBe(403);

    // The grant is one of the person's access tokens.
    await page.goto("/me/profile/tokens");
    await expect(page.getByTestId("my-space-tokens-rows")).toContainText("Example Assistant");
  });
});
