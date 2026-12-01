import { afterEach, describe, expect, test, vi } from "vitest";

/** `lib/features.ts`: what `SBL_FEATURES` switches off is hidden; unwritten, all is on. */
// `lib/features.ts` reads the switch once, on import: each case imports it afresh. The
// workspace (which pulls in i18n, set up once per process) only in the one case; with
// every feature on it is `test_workspace.ts`'s.
async function load(written: string | undefined) {
  vi.resetModules();
  (globalThis as { sblFeatures?: string }).sblFeatures = written;
  if (written === undefined) delete (globalThis as { sblFeatures?: string }).sblFeatures;
  return import("../src/lib/features");
}

afterEach(() => {
  delete (globalThis as { sblFeatures?: string }).sblFeatures;
});

describe("payments, switched off", () => {
  test("no money section, no treasurer to grant", async () => {
    const features = await load("");
    const workspace = await import("../src/lib/workspace");
    expect(features.featureOn("payments")).toBe(false);
    expect(features.offeredRelations(["admin", "manager", "treasurer"])).toEqual(["admin", "manager"]);
    const club = workspace.sectionsFor("club", ["admin", "treasurer", "member"]);
    expect(club).not.toContain("decide-claims");
    expect(club).not.toContain("bank-account");
    expect(club).toContain("people");
    expect(workspace.sectionsFor("me", [])).not.toContain("bank");
  });

  test("listed in SBL_FEATURES, or where nothing was written (development), it is all there", async () => {
    for (const written of ["payments", undefined]) {
      const features = await load(written);
      expect(features.featureOn("payments")).toBe(true);
      expect(features.offeredRelations(["admin", "treasurer"])).toEqual(["admin", "treasurer"]);
    }
  });
});
