import { describe, expect, test } from "vitest";

import { dataUriFile, pastedPictures, pictureSource } from "../src/lib/paste";

/** A clipboard as a browser hands it over: its flavours by type, its files. */
function clipboard(flavours: Record<string, string>, files: File[] = []) {
  return {
    getData: (type: string) => flavours[type] ?? "",
    files: files as unknown as FileList,
  };
}

const png = new File([new Uint8Array([137, 80, 78, 71])], "image.png", { type: "image/png" });

/** Story R-1, REVIEW_2027-01 F.1: a paste from Word is its text, not its picture. */
describe("pastedPictures", () => {
  test("Word's paste — HTML, plain text and a picture of the selection — is text", () => {
    expect(pastedPictures(clipboard({ "text/html": "<p>Hi</p>", "text/plain": "Hi" }, [png]))).toEqual([]);
  });

  test("plain text beside a picture is text too", () => {
    expect(pastedPictures(clipboard({ "text/plain": "Hi" }, [png]))).toEqual([]);
  });

  test("a picture alone is a picture", () => {
    expect(pastedPictures(clipboard({}, [png]))).toEqual([png]);
  });

  test("no clipboard, no pictures", () => {
    expect(pastedPictures(null)).toEqual([]);
  });
});

/** Story R-1, F.2: Word's own pictures point at the writer's disk. */
describe("pictureSource", () => {
  test.each([
    ["/api/media/0123456789abcdef0123456789abcdef", "own"],
    ["/media/logo.webp", "own"],
    ["file:///C:/Users/x/AppData/Local/Temp/msohtmlclip1/01/clip_image001.png", "local"],
    ["FILE:///tmp/a.png", "local"],
    ["data:image/png;base64,iVBORw0KGgo=", "inline"],
    ["https://example.com/a.jpg", "outside"],
  ])("%s is %s", (src, kind) => {
    expect(pictureSource(src)).toBe(kind);
  });
});

describe("dataUriFile", () => {
  test("a base64 picture becomes a file of its type and bytes", async () => {
    const file = dataUriFile("data:image/png;base64,iVBORw==");
    expect(file?.type).toBe("image/png");
    expect(Array.from(new Uint8Array(await file!.arrayBuffer()))).toEqual([137, 80, 78, 71]);
  });

  test("not a data address, no file", () => {
    expect(dataUriFile("https://example.com/a.png")).toBeNull();
  });
});
