import type { HTMLAttributes, ReactNode } from "react";

/** The class strings `Panel` draws; outside this file they are refused
 *  (`web/tests/test_panel.ts`), so the radius and padding cannot drift again. */
const PANEL = "rounded-lg border border-separator bg-surface";
const SHAPES = { box: `${PANEL} p-4`, list: `divide-y divide-separator ${PANEL} px-3 text-sm` } as const;

/** A bordered card on the internal screens (REVIEW_2027-01 F.17): `box` holds one thing
 *  with room around it — a claim, a waiver —, `list` is rows divided by lines — documents,
 *  clubs, a claim's items. The public site's glass cards are `site/Cards.tsx`'s. */
export function Panel({
  as: Tag = "div",
  shape = "box",
  className = "",
  testId,
  children,
  ...rest
}: {
  as?: "div" | "ul" | "li" | "section";
  shape?: keyof typeof SHAPES;
  className?: string;
  testId?: string;
  children: ReactNode;
} & Omit<HTMLAttributes<HTMLElement>, "className" | "children">) {
  return (
    <Tag {...rest} data-testid={testId} className={`${SHAPES[shape]} ${className}`.trim()}>
      {children}
    </Tag>
  );
}
