import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { featureOn } from "../lib/features";
import { shownSections, type LegalSection } from "../lib/legal";

/** The rendering of a contract in sections — the club's data processing agreement
 *  (`pages/me/ClubDpa.tsx`) and the confidentiality undertaking (`pages/me/Confidentiality.tsx`).
 *  The legal notice and the privacy policy were rendered here too until they became pages
 *  of the site's (Story A-16).
 *
 *  Pure text: a list of sections, each a heading with paragraphs and optionally a bullet
 *  list and an "open question" callout, from the `legal` i18n namespace.
 */
/** The sections' shape, and which lines hold only while a feature is on: `lib/legal.ts`. */
export type { LegalSection } from "../lib/legal";

/** Split pattern (capturing, so the markers survive in the result) and a separate
 *  non-global pattern for testing a fragment — `RegExp.test` on a `/g` regex advances
 *  `lastIndex` and would then skip every other match. */
const PENDING_SPLIT = /(«[^»]+»)/g;
const IS_PENDING = /^«[^»]+»$/;

/** Highlights «…» markers — values that are genuinely not available yet.
 *
 *  Marking them makes an incomplete entry look incomplete instead of hiding in the prose.
 */
function withPendingMarkers(text: string): ReactNode[] {
  return text.split(PENDING_SPLIT).map((part, index) =>
    IS_PENDING.test(part) ? (
      <mark
        key={index}
        data-testid="legal-pending-value"
        className="rounded bg-warning-soft px-1 font-mono text-[0.85em] font-semibold text-warning-soft-foreground ring-1 ring-warning/50"
      >
        {part}
      </mark>
    ) : (
      part
    ),
  );
}

export function LegalSections({
  sections,
  testIdPrefix,
}: {
  sections: LegalSection[];
  testIdPrefix: string;
}) {
  const { t } = useTranslation("legal");

  return (
    <div className="grid max-w-3xl gap-8">
      {/* A line of a feature that is off is not shown: a legal text claims only what the
          site does (Story S-11). */}
      {shownSections(sections, featureOn).map((section, index) => (
        <section key={section.heading} data-testid={`${testIdPrefix}-section-${index + 1}`}>
          <h2 className="mb-2 text-lg font-semibold text-foreground">{section.heading}</h2>
          {section.paragraphs.map((paragraph) => (
            <p key={paragraph} className="mb-2 whitespace-pre-line text-foreground">
              {withPendingMarkers(paragraph)}
            </p>
          ))}
          {section.items && (
            <ul className="mt-2 list-disc space-y-1 pl-5 text-foreground">
              {section.items.map((item) => (
                <li key={item}>{withPendingMarkers(item)}</li>
              ))}
            </ul>
          )}
          {section.open && (
            <p
              data-testid={`${testIdPrefix}-open-question-${index + 1}`}
              className="mt-3 border-l-4 border-warning/50 bg-warning-soft/60 py-2 pl-3 text-sm text-warning-soft-foreground"
            >
              <span className="font-semibold">{t("openQuestionLabel")}</span>{" "}
              {withPendingMarkers(section.open)}
            </p>
          )}
        </section>
      ))}
    </div>
  );
}
