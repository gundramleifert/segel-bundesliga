import { describe, expect, test } from "vitest";

import { sizedEdge, sizedPicture } from "../src/lib/pictures";

/** Story B-23: a crest or a photo is asked for in the size it is drawn. */
describe("sizedPicture", () => {
  test("a crest drawn at 32 px asks for 32 and 64, after its version stamp", () => {
    expect(sizedPicture("/api/clubs/7/logo?v=123", 32)).toEqual({
      src: "/api/clubs/7/logo?v=123&w=32",
      srcSet: "/api/clubs/7/logo?v=123&w=32 1x, /api/clubs/7/logo?v=123&w=64 2x",
    });
  });

  test("a photo without a query gets one; an odd size is rounded up to a kept one", () => {
    expect(sizedPicture("/api/people/3/photo", 80).src).toBe("/api/people/3/photo?w=128");
  });

  test("a crest hosted elsewhere is left as it is", () => {
    expect(sizedPicture("https://example.com/crest.png", 32)).toEqual({ src: "https://example.com/crest.png" });
  });

  test("nothing larger than the largest kept size", () => {
    expect(sizedEdge(4000)).toBe(512);
    expect(sizedPicture("/api/clubs/1/logo", 400)).toEqual({ src: "/api/clubs/1/logo?w=512" });
  });
});
