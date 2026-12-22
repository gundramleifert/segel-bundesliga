import { Button } from "@heroui/react";
import { ClubLink } from "./ClubLink";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { useAcceptApplication, useListPendingApplications, useRejectApplication } from "../api/generated/sbl";
import type { ApplicationOut } from "../api/generated/model/applicationOut";
import { useAsync, useInvalidate } from "../api/useApi";
import { INPUT_CLASS, errorText } from "../lib/admin";
import { ErrorMessage } from "./Blocks";
import { Section } from "./Form";

/** Story A-9: the clubs' applications to one series or one event still waiting for a
 *  decision — each accepted, or rejected with an optional reason the club reads in its own
 *  list (V-5, V-6). Nothing at all while none waits.
 *
 *  The series' *Clubs & registrations* and the event's *Clubs* both show it above their
 *  field; `onDecided` refetches what a decision changed there (the field) — the
 *  applications and my space's to-dos are refetched here. `testId` names the section,
 *  `rowTestId` prefixes each application's ids (`${rowTestId}-${team_id}-accept`, …). */
export function ApplicationDecisions({
  scope,
  testId,
  rowTestId,
  onDecided,
  framed = true,
}: {
  scope: { series_id: number } | { event_id: number };
  testId: string;
  rowTestId: string;
  onDecided: () => void;
  /** Its own card (beside the series' clubs), or a titled block inside a card that
   *  already frames it (the event's *Clubs*). */
  framed?: boolean;
}) {
  const { t } = useTranslation("space");
  const rows = useAsync(useListPendingApplications(scope));
  if (!rows.data?.length) return null;
  const list = (
    <ul className="flex flex-col divide-y divide-separator">
      {rows.data.map((row) => (
        <Decision key={row.team_id} row={row} id={`${rowTestId}-${row.team_id}`} onDecided={onDecided} />
      ))}
    </ul>
  );
  if (!framed) {
    return (
      <div data-testid={testId}>
        <h3 className="text-sm font-semibold text-foreground">{t("applications.title")}</h3>
        {list}
      </div>
    );
  }
  return (
    <Section title={t("applications.title")} testId={testId}>
      {list}
    </Section>
  );
}

function Decision({ row, id, onDecided }: { row: ApplicationOut; id: string; onDecided: () => void }) {
  const { t } = useTranslation("space");
  const invalidate = useInvalidate();
  const [note, setNote] = useState("");
  const decided = () => {
    invalidate("/api/admin/applications", "/api/applications", "/api/me/contexts");
    onDecided();
  };
  const accept = useAcceptApplication({ mutation: { onSuccess: decided } });
  const reject = useRejectApplication({ mutation: { onSuccess: decided } });
  const busy = accept.isPending || reject.isPending;
  const failed = accept.error ?? reject.error;
  return (
    <li className="flex flex-col gap-2 py-3" data-testid={id}>
      <span>
        <ClubLink club={row.club} tip={null} testId={`${id}-club`}>{row.club.name}</ClubLink>
      </span>
      <div className="flex flex-wrap items-center gap-2">
        <div className="min-w-0 flex-1">
          <input
            className={INPUT_CLASS}
            value={note}
            maxLength={500}
            onChange={(e) => setNote(e.target.value)}
            placeholder={t("applications.rejectNote")}
            aria-label={t("applications.rejectNote")}
            data-testid={`${id}-note`}
          />
        </div>
        <Button size="sm" isDisabled={busy} onPress={() => accept.mutate({ teamId: row.team_id, data: null })} data-testid={`${id}-accept`}>
          {t("applications.accept")}
        </Button>
        <Button
          size="sm"
          variant="danger"
          isDisabled={busy}
          onPress={() => reject.mutate({ teamId: row.team_id, data: { note: note.trim() || null } })}
          data-testid={`${id}-reject`}
        >
          {t("applications.reject")}
        </Button>
      </div>
      {failed && <ErrorMessage text={errorText(failed)} testId={`${id}-error`} />}
    </li>
  );
}
