import { filesIn } from "./usePhotoUpload";

/** The files of a paste that is pictures — Story R-1, REVIEW_2027-01 F.1.
 *
 *  Word, Excel and LibreOffice put a PNG of the selection on the clipboard beside its HTML
 *  and plain text; the text is what was meant. So a paste is pictures only when it carries
 *  no text at all (gotcha `word-puts-a-picture-of-the-selection-…`). */
export function pastedPictures(data: Pick<DataTransfer, "files" | "getData"> | null | undefined): File[] {
  if (!data) return [];
  if (data.getData("text/html") || data.getData("text/plain")) return [];
  return filesIn(data.files);
}

/** What becomes of a picture's address in the text — Story R-1, F.2.
 *  - `own`: the library's or the files under `/media/`, kept — the server's
 *    `rich_text.own_picture`;
 *  - `local`: a file on the writer's computer (Word's `file:///…`) — nobody can fetch it, so
 *    it is left out, with one message for the paste;
 *  - `inline`: carried in the paste (`data:`) — made a file here and uploaded;
 *  - `outside`: another server's — copied into the library by the server. */
export type PictureSource = "own" | "local" | "inline" | "outside";

export function pictureSource(src: string): PictureSource {
  if (/^\/(api\/media|media)\/[\w.-]+$/.test(src)) return "own";
  if (/^file:/i.test(src)) return "local";
  if (/^data:/i.test(src)) return "inline";
  return "outside";
}

/** A `data:` address as a file to upload; `null` when it is not one. */
export function dataUriFile(src: string, name = "pasted"): File | null {
  const match = /^data:([^;,]*)(;base64)?,(.*)$/is.exec(src);
  if (!match) return null;
  const [, type, base64, payload] = match;
  let bytes: Uint8Array<ArrayBuffer>;
  try {
    bytes = base64
      ? Uint8Array.from(atob(payload), (c) => c.charCodeAt(0))
      : Uint8Array.from(new TextEncoder().encode(decodeURIComponent(payload)));
  } catch {
    return null;
  }
  return new File([bytes], name, { type: type || "application/octet-stream" });
}
