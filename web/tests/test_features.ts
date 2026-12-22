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

describe("switched off: payments and the jury", () => {
  test("no money section, no Jury section, none of their roles to grant", async () => {
    const features = await load("");
    const workspace = await import("../src/lib/workspace");
    expect(features.featureOn("payments")).toBe(false);
    expect(features.offeredRelations(["admin", "manager", "treasurer"])).toEqual(["admin", "manager"]);
    const club = workspace.sectionsFor("club", ["admin", "treasurer", "member"]);
    expect(club).not.toContain("decide-claims");
    expect(club).not.toContain("bank-account");
    expect(club).toContain("people");
    expect(workspace.sectionsFor("me", [])).not.toContain("bank");

    // The jury, off too: no Jury in the office or my space, no jury role to grant.
    expect(features.featureOn("jury")).toBe(false);
    expect(features.offeredRelations(["admin", "jury_organizer", "judge", "jury"])).toEqual(["admin"]);
    expect(workspace.sectionsFor("jury", ["admin", "jury_organizer"])).toEqual([]);
    expect(workspace.sectionsFor("jury-event", ["admin", "jury_organizer"])).toEqual([]);
    expect(workspace.sectionsFor("me", ["judge"])).not.toContain("jury");
  });

  test("listed in SBL_FEATURES, or where nothing was written (development), it is all there", async () => {
    for (const written of ["payments,jury", undefined]) {
      const features = await load(written);
      expect(features.featureOn("payments")).toBe(true);
      expect(features.featureOn("jury")).toBe(true);
      expect(features.offeredRelations(["admin", "treasurer"])).toEqual(["admin", "treasurer"]);
    }
  });
});
