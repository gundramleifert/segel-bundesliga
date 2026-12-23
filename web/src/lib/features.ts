/** Parts of the site that can be switched off per installation, without a new build —
 *  `SBL_FEATURES` of the web container (deploy/compose), handed over by `/environment.js`
 *  like `SBL_ENVIRONMENT`: a comma-separated list of what is **on**.
 *
 *  Where no container wrote it — development, the e2e stacks — every feature is on, so
 *  the tests keep exercising everything. In staging and production only the listed ones.
 *
 *  `payments` — expense claims, deciding and paying them, payment runs, the bank account
 *  and the treasurer's role. Off since 2026-12-01 (the owner: "erst einmal verstecken");
 *  the backend is unchanged, only the screens and the offers to grant the role go.
 *
 *  `jury` — the league's pool of judges, the requests to them and every event's jury
 *  (Stories JU-1…JU-6): the jury office (#91) and my space's *Jury*, and the roles `jury_organizer`,
 *  `judge` and `jury` to grant. Off since 2026-12-01, likewise.
 *
 *  `mcp` — the MCP endpoint for AI assistants and *Me › Access tokens* (Stories S-11,
 *  B-26). The API reads the same `SBL_FEATURES` (`app/config.py::feature_on`): off, the
 *  endpoint does not exist. */
export type Feature = "payments" | "jury" | "mcp";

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
const RELATIONS_OF: Record<Feature, readonly string[]> = {
  payments: ["treasurer"],
  jury: ["jury_organizer", "judge", "jury"],
  mcp: [],
};

/** `relations` without those of a feature that is off — for every list that offers a
 *  role to grant. */
export function offeredRelations<R extends string>(relations: readonly R[]): R[] {
  const hidden = new Set(
    (Object.keys(RELATIONS_OF) as Feature[]).filter((f) => !featureOn(f)).flatMap((f) => RELATIONS_OF[f]),
  );
  return relations.filter((r) => !hidden.has(r));
}
