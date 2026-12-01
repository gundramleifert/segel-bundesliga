/** Parts of the site that can be switched off per installation, without a new build —
 *  `SBL_FEATURES` of the web container (deploy/compose), handed over by `/environment.js`
 *  like `SBL_ENVIRONMENT`: a comma-separated list of what is **on**.
 *
 *  Where no container wrote it — development, the e2e stacks — every feature is on, so
 *  the tests keep exercising everything. In staging and production only the listed ones.
 *
 *  `payments` — expense claims, deciding and paying them, payment runs, the bank account
 *  and the treasurer's role. Off since 2026-12-01 (the owner: "erst einmal verstecken");
 *  the backend is unchanged, only the screens and the offers to grant the role go. */
export type Feature = "payments";

const written = (globalThis as { sblFeatures?: string }).sblFeatures;

const on: ReadonlySet<string> | null =
  written === undefined
    ? null
    : new Set(
        written
          .split(",")
          .map((f) => f.trim())
          .filter(Boolean),
      );

export function featureOn(feature: Feature): boolean {
  return on === null || on.has(feature);
}

/** The relations a feature brings: not offered for granting while it is off. */
const RELATIONS_OF: Record<Feature, readonly string[]> = { payments: ["treasurer"] };

/** `relations` without those of a feature that is off — for every list that offers a
 *  role to grant. */
export function offeredRelations<R extends string>(relations: readonly R[]): R[] {
  const hidden = new Set(
    (Object.keys(RELATIONS_OF) as Feature[]).filter((f) => !featureOn(f)).flatMap((f) => RELATIONS_OF[f]),
  );
  return relations.filter((r) => !hidden.has(r));
}
