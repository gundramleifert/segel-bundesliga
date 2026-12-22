import { useTranslation } from "react-i18next";

import { Badge } from "./Blocks";

/** Story V-18: older than the series allows — its oldest age class, by year of birth.
 *  Shown only where the server sends it: to the club's team manager and the event's
 *  organizers, never on a public page. It refuses nothing; the jury decides. */
export function OverAgeBadge({ show, testId }: { show: boolean | undefined; testId: string }) {
  const { t } = useTranslation("common");
  if (!show) return null;
  return (
    <Badge tone="warning" testId={testId} title={t("overAge.hint")}>
      {t("overAge.label")}
    </Badge>
  );
}
