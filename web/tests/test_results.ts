import { describe, expect, it } from "vitest";

import { ResultCode } from "../src/api/types";
import { NOT_FINISHED_CODES } from "../src/lib/results";

describe("NOT_FINISHED_CODES", () => {
  it("are the codes the API scores as starters + 1 (review 2.9)", () => {
    expect([...NOT_FINISHED_CODES].sort()).toEqual(
      [
        ResultCode.BFD,
        ResultCode.DNE,
        ResultCode.DNF,
        ResultCode.DNS,
        ResultCode.DSQ,
        ResultCode.OCS,
        ResultCode.RET,
        ResultCode.UFD,
      ].sort(),
    );
    expect(NOT_FINISHED_CODES.has(ResultCode.RDG)).toBe(false);
    expect(NOT_FINISHED_CODES.has(ResultCode.ZFP)).toBe(false);
  });
});
