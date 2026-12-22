import { Button } from "@heroui/react";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import {
  getGetMyConfidentialityQueryKey,
  useAcceptMyConfidentiality,
  useGetMyConfidentiality,
} from "../../api/generated/sbl";
import { errorText, useInvalidate } from "../../api/useApi";
import { ErrorMessage } from "../../components/Blocks";
import { formatDate } from "../../lib/format";
import { LegalSections, type LegalSection } from "../../components/LegalText";

/** Story A-17: whoever holds the site's `admin` reads and accepts the confidentiality
 * undertaking in force — until then the role is not in effect (`confidentiality-required`).
 * Once accepted, one line says when, and the text stays readable. Nothing for anyone
 * else. */
export function Confidentiality() {
  const { t } = useTranslation("space");
  const { t: legal } = useTranslation("legal");
  const status = useGetMyConfidentiality();
  const invalidate = useInvalidate();
  const accept = useAcceptMyConfidentiality({
    mutation: {
      // The role takes effect: my space, the account's roles and every page change.
      onSuccess: () => invalidate(getGetMyConfidentialityQueryKey(), "/api/"),
    },
  });
  const [reading, setReading] = useState(false);

  if (!status.data || !status.data.required) return null;
  const sections = legal("confidentiality.sections", { returnObjects: true }) as LegalSection[];
  const text = (
    <div className="mt-4 rounded-md bg-surface p-4" data-testid="confidentiality-text">
      <LegalSections sections={sections} testIdPrefix="confidentiality" />
    </div>
  );

  if (status.data.accepted) {
    return (
      <section data-testid="confidentiality-accepted" className="rounded-lg border border-border p-4">
        <p className="text-sm text-foreground">
          {t("confidentiality.accepted", {
            version: status.data.version,
            date: status.data.accepted_at ? formatDate(status.data.accepted_at) : "",
          })}
        </p>
        <Button
          size="sm"
          variant="outline"
          className="mt-2"
          onPress={() => setReading((v) => !v)}
          data-testid="confidentiality-read"
        >
          {reading ? t("confidentiality.hide") : t("confidentiality.read")}
        </Button>
        {reading && text}
      </section>
    );
  }

  return (
    <section
      data-testid="confidentiality"
      className="rounded-lg border-2 border-warning/50 bg-warning-soft/40 p-4 sm:p-6"
    >
      <h2 className="text-lg font-semibold text-foreground">{t("confidentiality.title")}</h2>
      <p className="mt-1 text-sm text-foreground">{t("confidentiality.why")}</p>
      <p className="mt-1 text-sm text-muted">{t("confidentiality.version", { version: status.data.version })}</p>
      {text}
      <Button
        className="mt-3"
        isDisabled={accept.isPending}
        onPress={() => accept.mutate({ data: { version: status.data.version } })}
        data-testid="confidentiality-accept"
      >
        {t("confidentiality.accept")}
      </Button>
      {accept.isError && <ErrorMessage text={errorText(accept.error)} testId="confidentiality-error" />}
    </section>
  );
}
