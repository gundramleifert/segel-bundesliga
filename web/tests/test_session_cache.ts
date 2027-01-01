import { afterEach, describe, expect, it } from "vitest";

import { makeQueryClient } from "../src/api/queryClient";
import { setToken } from "../src/api/session";

/** Story Z-1, REVIEW_2027-01 F.4: on a shared computer, the next person sees nothing the
 *  one before fetched. */
describe("the query cache across a change of person", () => {
  afterEach(() => setToken(null));

  it("signing out forgets what was fetched for the one signed in", () => {
    setToken("alice");
    const client = makeQueryClient();
    client.setQueryData(["/api/me/contexts"], { clubs: ["Alice's club"] });
    setToken(null);
    expect(client.getQueryData(["/api/me/contexts"])).toBeUndefined();
  });

  it("signing in as someone else forgets the one before", () => {
    setToken("alice");
    const client = makeQueryClient();
    client.setQueryData(["/api/me/person"], { name: "Alice" });
    setToken("bob");
    expect(client.getQueryData(["/api/me/person"])).toBeUndefined();
  });

  it("the same token set again keeps the cache", () => {
    setToken("alice");
    const client = makeQueryClient();
    client.setQueryData(["/api/leagues"], ["1-liga"]);
    setToken("alice");
    expect(client.getQueryData(["/api/leagues"])).toEqual(["1-liga"]);
  });
});
