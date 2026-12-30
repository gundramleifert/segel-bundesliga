import { describe, expect, test } from "vitest";

import { MCP_AREAS, claudeCodeCommand, endpointsOf } from "../src/lib/mcp";

/** Story S-11: the token page's lines come from the areas the API builds its endpoints from. */
describe("S-11: an endpoint per area", () => {
  test("the areas are the declaration's, in its order", () => {
    expect(MCP_AREAS).toEqual(["office", "club", "event", "race", "jury", "editorial", "me"]);
  });

  test("a token for all areas gets the whole set and each area; a limited one its areas", () => {
    expect(endpointsOf(null)).toEqual([null, ...MCP_AREAS]);
    expect(endpointsOf(["me", "race"])).toEqual(["race", "me"]);
  });

  test("the line names the area's endpoint and files it under the host and the area", () => {
    expect(claudeCodeCommand("sbl_pat_x", "https://site.example.com", "race")).toBe(
      'claude mcp add --transport http site-example-com-race https://site.example.com/api/mcp/race --header "Authorization: Bearer sbl_pat_x"',
    );
    expect(claudeCodeCommand("sbl_pat_x", "https://site.example.com")).toContain(" site-example-com https://site.example.com/api/mcp ");
  });
});
