import type { JsonLdThing } from "../lib/jsonLd";

/** Story B-26: one schema.org thing as JSON-LD in the page (`lib/jsonLd.ts` builds it).
 *  React 19 renders a `<script>` where it stands; `<` is escaped so no text in the data
 *  can end the script early. */
export function JsonLd({ data, testId }: { data: JsonLdThing; testId?: string }) {
  const json = JSON.stringify(data).replace(/</g, "\\u003c");
  return <script type="application/ld+json" data-testid={testId} dangerouslySetInnerHTML={{ __html: json }} />;
}
