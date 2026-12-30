import { afterEach, describe, expect, it, vi } from "vitest";

import { http } from "../src/api/http";
import { getToken, setToken } from "../src/api/session";

describe("an expired sign-in", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    setToken(null);
  });

  const answer = (status: number) =>
    vi.fn(async () => new Response(JSON.stringify({ code: "not-authenticated", title: "x", status }), { status, headers: { "Content-Type": "application/problem+json" } }));

  it("is forgotten at the first 401, so the site stops asking with it", async () => {
    setToken("expired");
    vi.stubGlobal("fetch", answer(401));
    await expect(http("/api/auth/me")).rejects.toMatchObject({ status: 401 });
    expect(getToken()).toBeNull();
  });

  it("is kept on a 403 — signed in, only not allowed", async () => {
    setToken("valid");
    vi.stubGlobal("fetch", answer(403));
    await expect(http("/api/admin/clubs")).rejects.toMatchObject({ status: 403 });
    expect(getToken()).toBe("valid");
  });
});
