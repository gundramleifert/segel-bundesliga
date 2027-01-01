# Word puts a picture of the selection on the clipboard, and the rich-text editor pastes only that picture

**Symptom** — An editor copies a press release from Word into the news editor: instead of
the text, one image of the text appears (or an upload starts). From a web page the same
paste works.

**Cause** — Word writes several flavours to the clipboard: HTML, plain text **and a PNG
rendering of the selection**. `handlePaste` in `web/src/components/RichTextEditor.tsx`
takes the paste as photos whenever `clipboardData.files` is non-empty, so the PNG wins
over the HTML. A paste test that puts only HTML on the clipboard cannot see it.

**Rule** — Treat a paste as pictures only when it carries no `text/html` (or plain text);
with HTML present, let the editor parse the HTML. A paste test must put HTML *and* an
image file on the clipboard, as Word does.

**Evidence** — `RichTextEditor.tsx` `handlePaste` (`filesIn(event.clipboardData?.files)`);
reported by an editor, analysed 2026-12-31. Not fixed yet.

**Seen** — 2026-12-31.
