import { describe, expect, test } from "vitest";

import { returnTo, signInPath } from "../src/lib/signIn";

/** Story Z-1, REVIEW_2027-01 F.12: a link from a mail leads there after signing in. */
describe("signing in returns to the page", () => {
  test("a page behind sign-in sends the guest to the account page with itself", () => {
    expect(signInPath({ pathname: "/me/club/7/claims", search: "?tab=open", hash: "#x" })).toBe(
      "/account?next=%2Fme%2Fclub%2F7%2Fclaims%3Ftab%3Dopen%23x",
    );
  });

  test("the account page follows it back", () => {
    expect(returnTo("?next=%2Fme%2Fclub%2F7%2Fclaims%3Ftab%3Dopen%23x")).toBe("/me/club/7/claims?tab=open#x");
  });

  test("the account page itself is no place to return to", () => {
    expect(signInPath({ pathname: "/account" })).toBe("/account");
  });

  test.each(["//evil.example/x", "https://evil.example", "/\\evil.example", "javascript:alert(1)", ""])(
    "never off the site: %s",
    (next) => {
      expect(returnTo(`?next=${encodeURIComponent(next)}`)).toBeNull();
    },
  );

  test("no next, nowhere in particular", () => {
    expect(returnTo("")).toBeNull();
  });
});
