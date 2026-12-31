import { Button } from "@heroui/react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";

import {
  getListMyTokensQueryKey,
  useCreateMyToken,
  useListMyTokens,
  useRevokeMyToken,
} from "../../api/generated/sbl";
import type { PersonalToken, PersonalTokenCreated } from "../../api/types";
import { errorText, useAsync, useInvalidate } from "../../api/useApi";
import { AddButton } from "../../components/AddButton";
import { Async } from "../../components/Async";
import { Badge, Empty, ErrorMessage, TableFrame } from "../../components/Blocks";
import { ConfirmButton } from "../../components/ConfirmButton";
import { ConnectionFields } from "../../components/ConnectionFields";
import { NEW_CHOICE, areaLabel, choiceToSend, type ConnectionChoice } from "../../lib/connection";
import { Field, Section } from "../../components/Form";
import { BackLink } from "../../components/RowLink";
import { Select } from "../../components/Select";
import { formatDate } from "../../lib/format";
import { PROGRAMS, areaTarget, claudeCodeCommand, jsonConfig, mcpUrl, type Program } from "../../lib/mcp";

/** Story S-11: *Me › MCP access* — my connections (tokens and grants from an AI app), each
 *  with its area, what it applies to, its rights and expiry, revoked with a confirmation;
 *  *＋ New connection* opens a page of its own (`/me/profile/tokens/new`). */

const LIST = "/me/profile/tokens";
const TOKEN_PLACEHOLDER = "<TOKEN>";

export function TokensTab() {
  const { t } = useTranslation("space");
  const tokens = useAsync(useListMyTokens());
  return (
    <Section
      title={t("tokens.title")}
      action={<AddButton label={t("tokens.newButton")} to={`${LIST}/new`} testId="my-space-tokens-new" />}
      testId="my-space-tokens"
    >
      <Async state={tokens} testId="my-space-tokens-list" empty={<Empty testId="my-space-tokens-empty">{t("tokens.empty")}</Empty>}>
        {(rows) => (
          <TableFrame testId="my-space-tokens-frame">
            <table className="data-table w-full border-collapse text-sm" data-testid="my-space-tokens-rows">
              <thead>
                <tr>
                  <th className="px-3 py-2">{t("tokens.columns.connection")}</th>
                  <th className="hidden px-3 py-2 sm:table-cell">{t("tokens.columns.what")}</th>
                  <th className="hidden px-3 py-2 md:table-cell">{t("tokens.columns.until")}</th>
                  <th className="px-3 py-2">{t("tokens.columns.state")}</th>
                  <th className="px-3 py-2" aria-hidden />
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <TokenRow key={row.id} row={row} />
                ))}
              </tbody>
            </table>
          </TableFrame>
        )}
      </Async>
    </Section>
  );
}

function TokenRow({ row }: { row: PersonalToken }) {
  const { t } = useTranslation("space");
  const invalidate = useInvalidate();
  const revoke = useRevokeMyToken({ mutation: { onSuccess: () => invalidate(getListMyTokensQueryKey()) } });
  const area = row.areas?.length === 1 ? row.areas[0] : null;
  const applies = row.target_name ?? (area && areaTarget(area) ? t(`tokens.allOf.${areaTarget(area)}`) : t(`tokens.reaches.${area ?? "all"}`));
  const areas = row.areas && row.areas.length > 1 ? row.areas.map((a) => t(`tokens.areas.${a}`)).join(", ") : areaLabel(t, area);
  const what = `${areas} · ${applies} · ${t(`tokens.scopes.${row.scope}`)}`;
  const until = t("tokens.validUntil", { date: formatDate(row.expires_at) });
  return (
    <tr data-testid={`my-space-token-${row.id}`}>
      <td className="px-3 py-2 align-top">
        <span className="font-medium">{row.name}</span>
        <span className="block font-mono text-xs text-muted">{row.signed_in_from_app ? t("tokens.fromApp") : `${row.prefix}…`}</span>
        <span className="block text-muted sm:hidden">{what}</span>
        <span className="block text-xs text-muted md:hidden">{until}</span>
      </td>
      <td className="hidden px-3 py-2 align-top sm:table-cell" data-testid={`my-space-token-${row.id}-what`}>
        {what}
      </td>
      <td className="hidden px-3 py-2 align-top whitespace-nowrap text-muted md:table-cell">{formatDate(row.expires_at)}</td>
      <td className="px-3 py-2 align-top">
        <Badge tone={row.expired ? "muted" : "success"} testId={`my-space-token-${row.id}-state`}>
          {row.expired ? t("tokens.expired") : t("tokens.active")}
        </Badge>
      </td>
      <td className="px-3 py-2 text-right align-top">
        <ConfirmButton
          size="sm"
          label={t("tokens.revoke")}
          confirmLabel={t("tokens.revokeConfirm")}
          cancelLabel={t("tokens.revokeCancel")}
          busy={revoke.isPending}
          onConfirm={() => revoke.mutate({ tokenId: row.id })}
          testId={`my-space-token-${row.id}-revoke`}
        />
      </td>
    </tr>
  );
}

/** `/me/profile/tokens/new`: what the connection may, its address, and per program the
 *  setup — a token made here is shown this once; *Done* goes back to the list. */
export function NewConnection() {
  const { t } = useTranslation("space");
  const navigate = useNavigate();
  const invalidate = useInvalidate();
  const [choice, setChoice] = useState<ConnectionChoice>(NEW_CHOICE);
  const [program, setProgram] = useState<Program>("oauth");
  const [made, setMade] = useState<PersonalTokenCreated | null>(null);
  const create = useCreateMyToken({
    mutation: {
      onSuccess: (answer) => {
        invalidate(getListMyTokensQueryKey());
        setMade(answer);
      },
    },
  });
  const change = (next: ConnectionChoice) => {
    setChoice(next);
    setMade(null);
  };
  const url = mcpUrl(undefined, choice.area);
  const token = made?.token ?? TOKEN_PLACEHOLDER;
  const what = `${areaLabel(t, choice.area)} · ${t(`tokens.programs.${program}`)}`;
  const setup: Record<Program, string> = {
    oauth: t("tokens.oauthSteps", { url }),
    code: claudeCodeCommand(token, undefined, choice.area),
    json: jsonConfig(token, undefined, choice.area),
    other: t("tokens.otherSetup", { url, token }),
  };
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-4" data-testid="my-space-token-new">
      <BackLink to={LIST} label={t("tokens.title")} testId="my-space-token-back" />
      <Section title={t("tokens.newTitle")} testId="my-space-token-form">
        <ConnectionFields value={choice} onChange={change} testId="my-space-token" />
        <Field label={t("tokens.addressLabel")}>
          <CopyLine value={url} testId="my-space-token-address" />
        </Field>
        <ProgramChoice value={program} onChange={setProgram} />
        <div className="relative" data-testid={`my-space-token-setup-${program}`}>
          <pre className="whitespace-pre-wrap break-all rounded-md border border-border bg-surface-secondary p-3 pr-24 font-mono text-xs" data-testid="my-space-token-setup">
            {setup[program]}
          </pre>
          <div className="absolute right-2 top-2">
            <CopyButton value={setup[program]} testId="my-space-token-setup-copy" />
          </div>
        </div>
        {program !== "oauth" && (
          <div className="flex flex-wrap items-center gap-3">
            {made ? (
              <span className="text-xs text-muted" data-testid="my-space-token-made">{t("tokens.shownOnce")}</span>
            ) : (
              <Button
                isDisabled={create.isPending || !choice.expires}
                onPress={() => create.mutate({ data: { name: what, ...choiceToSend(choice) } })}
                data-testid="my-space-token-create"
              >
                {t("tokens.create")}
              </Button>
            )}
            {made && <input type="hidden" value={made.token} data-testid="my-space-token-secret" readOnly />}
          </div>
        )}
        {create.error && <ErrorMessage text={errorText(create.error)} testId="my-space-token-error" />}
        <div>
          <Button variant="ghost" onPress={() => navigate(LIST)} data-testid="my-space-token-done">
            {t("tokens.done")}
          </Button>
        </div>
      </Section>
    </div>
  );
}

/** The program as tabs; on a narrow screen as a dropdown. */
function ProgramChoice({ value, onChange }: { value: Program; onChange: (next: Program) => void }) {
  const { t } = useTranslation("space");
  return (
    <>
      <div role="tablist" aria-label={t("tokens.programLabel")} className="hidden gap-1 border-b border-separator sm:flex" data-testid="my-space-token-programs">
        {PROGRAMS.map((program) => (
          <button
            key={program}
            type="button"
            role="tab"
            aria-selected={value === program}
            onClick={() => onChange(program)}
            className={`-mb-px whitespace-nowrap border-b-2 px-3 py-2 text-sm font-medium ${value === program ? "border-accent text-foreground" : "border-transparent text-muted hover:text-foreground"}`}
            data-testid={`my-space-token-program-${program}`}
          >
            {t(`tokens.programs.${program}`)}
          </button>
        ))}
      </div>
      <div className="sm:hidden">
        <Select aria-label={t("tokens.programLabel")} value={value} onChange={(e) => onChange(e.target.value as Program)} testId="my-space-token-program">
          {PROGRAMS.map((program) => (
            <option key={program} value={program}>{t(`tokens.programs.${program}`)}</option>
          ))}
        </Select>
      </div>
    </>
  );
}

function CopyButton({ value, testId }: { value: string; testId: string }) {
  const { t } = useTranslation("space");
  const [copied, setCopied] = useState(false);
  return (
    <Button size="sm" onPress={() => void navigator.clipboard?.writeText(value).then(() => setCopied(true))} data-testid={testId}>
      {copied ? t("tokens.copied") : t("tokens.copy")}
    </Button>
  );
}

function CopyLine({ value, testId }: { value: string; testId: string }) {
  return (
    <div className="flex items-center gap-2">
      <code className="min-w-0 flex-1 truncate rounded-md border border-border bg-surface-secondary px-2 py-1.5 font-mono text-xs" data-testid={testId}>
        {value}
      </code>
      <CopyButton value={value} testId={`${testId}-copy`} />
    </div>
  );
}
