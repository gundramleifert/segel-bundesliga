import type { Feature } from "./features";

/** A legal text's paragraph or list item: a string, or one that holds only while a feature
 *  is on — a legal text claims only what the site does (`mcp`'s paragraphs, decided
 *  2026-12-23). */
export type LegalLine = string | { text: string; feature: Feature };

export interface LegalSection {
  heading: string;
  paragraphs: LegalLine[];
  /** Optional bullet list below the paragraphs. */
  items?: LegalLine[];
  /** Optional marked open question — a point that still needs a human decision. */
  open?: string;
  /** The whole section holds only while this feature is on. */
  feature?: Feature;
}

/** What a reader is shown: the sections, paragraphs and items of the features that are on,
 *  every line a plain string. */
export type ShownSection = Omit<LegalSection, "paragraphs" | "items" | "feature"> & {
  paragraphs: string[];
  items?: string[];
};

export function shownSections(sections: readonly LegalSection[], on: (feature: Feature) => boolean): ShownSection[] {
  const lines = (list: readonly LegalLine[]) =>
    list.flatMap((line) => (typeof line === "string" ? [line] : on(line.feature) ? [line.text] : []));
  return sections
    .filter((section) => !section.feature || on(section.feature))
    .map(({ feature: _feature, paragraphs, items, ...rest }) => ({
      ...rest,
      paragraphs: lines(paragraphs),
      ...(items ? { items: lines(items) } : {}),
    }));
}
