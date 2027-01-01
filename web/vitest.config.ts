import { defineConfig } from "vitest/config";

import { handbookMeta } from "./vite.handbook.ts";

// Unit tests live in `tests/` as `test_<name>.ts` (the platform's convention); a co-located
// `*.test.ts` would not run.
export default defineConfig({
  // The handbook store's `?meta` imports (`vite.handbook.ts`).
  plugins: [handbookMeta()],
  test: { include: ["tests/**/test_*.ts"] },
});
