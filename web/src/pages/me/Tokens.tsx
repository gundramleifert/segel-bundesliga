import { Button } from "@heroui/react";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import {
  getListMyTokensQueryKey,
  useCreateMyToken,
  useListMyTokens,
  useRevokeMyToken,
} from "../../api/generated/sbl";
import { TokenScope, type PersonalToken, type PersonalTokenCreated } from "../../api/types";
import { errorText, useAsync, useInvalidate } from "../../api/useApi";
import { Async } from "../../components/Async";
import { Badge, Empty, ErrorMessage } from "../../components/Blocks";
import { ConfirmButton } from "../../components/ConfirmButton";
import { Field, Section } from "../../components/Form";
import { Select } from "../../components/Select";
import { INPUT_CLASS } from "../../lib/admin";
import { formatDate } from "../../lib/format";
import { MCP_AREAS, claudeCodeCommand, endpointsOf, type McpEndpoint } from "../../lib/mcp";

/** Story S-11: *Me › Access tokens* — the keys I give an AI assistant to act on the
 *  site's MCP endpoints with my rights: made with a name, a scope, an expiry date and the
 *  areas it may be used on, shown once with a line per endpoint, listed by their first
 *  characters, revoked. */

function inDays(days: number): string {
  const day = new Date();
  day.setDate(day.getDate() + days);
  return day.toISOString().slice(0, 10);
}

export function TokensTab() {
  const { t } = useTranslation("space");
  const tokens = useAsync(useListMyTokens());
  const [made, setMade] = useState<PersonalTokenCreated | null>(null);
  return (
    <Section title={t("tokens.title")} testId="my-space-tokens">
      <p className="text-sm text-muted">{t("tokens.intro")}</p>
      <NewToken onMade={setMade} />
      {made && <ShownOnce made={made} onDone={() => setMade(null)} />}
      <Async state={tokens} testId="my-space-tokens-list" empty={<Empty testId="my-space-tokens-empty">{t("tokens.empty")}</Empty>}>
        {(rows) => (
          <ul className="divide-y divide-separator" data-testid="my-space-tokens-rows">
            {rows.map((row) => (
              <TokenRow key={row.id} row={row} />
            ))}
          </ul>
        )}
      </Async>
    </Section>
  );
}

function NewToken({ onMade }: { onMade: (made: PersonalTokenCreated) => void }) {
  const { t } = useTranslation("space");
  const invalidate = useInvalidate();
  const [name, setName] = useState("");
  const [scope, setScope] = useState<TokenScope>(TokenScope.read);
  const [expires, setExpires] = useState(inDays(30));
  const [areas, setAreas] = useState<readonly string[]>(MCP_AREAS);
  const toggle = (area: string) =>
    setAreas((held) => (held.includes(area) ? held.filter((a) => a !== area) : MCP_AREAS.filter((a) => a === area || held.includes(a))));
  const create = useCreateMyToken({
    mutation: {
      onSuccess: (made) => {
        invalidate(getListMyTokensQueryKey());
        setName("");
        onMade(made);
      },
    },
  });
  return (
    <form
      className="grid grid-cols-[minmax(0,1fr)] items-end gap-3 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_minmax(0,1fr)_auto]"
      data-testid="my-space-token-form"
      onSubmit={(e: FormEvent) => {
        e.preventDefault();
        // Every area ticked is no limit at all — the whole set included.
        const limited = areas.length < MCP_AREAS.length ? [...areas] : undefined;
        create.mutate({ data: { name: name.trim(), scope, expires_on: expires, areas: limited } });
      }}
    >
      <Field label={t("tokens.nameLabel")}>
        <input
          className={INPUT_CLASS}
          value={name}
          maxLength={120}
          onChange={(e) => setName(e.target.value)}
          placeholder={t("tokens.namePlaceholder")}
          data-testid="my-space-token-name"
        />
      </Field>
      <Field label={t("tokens.scopeLabel")}>
        <Select value={scope} onChange={(e) => setScope(e.target.value as TokenScope)} testId="my-space-token-scope">
          <option value={TokenScope.read}>{t("tokens.scopes.read")}</option>
          <option value={TokenScope.read_write}>{t("tokens.scopes.read_write")}</option>
        </Select>
      </Field>
      <Field label={t("tokens.expiresLabel")}>
        <input
          className={INPUT_CLASS}
          type="date"
          value={expires}
          min={inDays(0)}
          max={inDays(366)}
          onChange={(e) => setExpires(e.target.value)}
          data-testid="my-space-token-expires"
        />
      </Field>
      <fieldset className="sm:col-span-4" data-testid="my-space-token-areas">
        <legend className="mb-1 text-sm font-medium">{t("tokens.areasLabel")}</legend>
        <div className="flex flex-wrap gap-x-4 gap-y-1">
          {MCP_AREAS.map((area) => (
            <label key={area} className="flex items-center gap-1.5 text-sm">
              <input type="checkbox" checked={areas.includes(area)} onChange={() => toggle(area)} data-testid={`my-space-token-area-${area}`} />
              {t(`tokens.areas.${area}`)}
            </label>
          ))}
        </div>
      </fieldset>
      <Button type="submit" isDisabled={create.isPending || !name.trim() || !expires || areas.length === 0} data-testid="my-space-token-create">
        {t("tokens.create")}
      </Button>
      {create.error && <ErrorMessage text={errorText(create.error)} testId="my-space-token-error" />}
    </form>
  );
}

/** The new token and, per endpoint it may use, the line that connects Claude Code with
 *  it — the only time it can be seen. */
function ShownOnce({ made, onDone }: { made: PersonalTokenCreated; onDone: () => void }) {
  const { t } = useTranslation("space");
  const [copied, setCopied] = useState<string | null>(null);
  const copy = (what: string, value: string) => void navigator.clipboard?.writeText(value).then(() => setCopied(what));
  return (
    <div className="grid gap-2 rounded-md border border-warning/50 bg-warning-soft p-3 text-sm" data-testid="my-space-token-made">
      <p className="font-medium text-warning-soft-foreground">{t("tokens.shownOnce", { name: made.name })}</p>
      <CopyLine value={made.token} what="token" copied={copied} onCopy={copy} testId="my-space-token-secret" />
      <p className="text-xs text-muted">{t("tokens.claudeCode")}</p>
      {endpointsOf(made.areas).map((area) => (
        <div key={area ?? "all"} className="grid gap-1">
          <span className="text-xs font-medium">{endpointLabel(t, area)}</span>
          <CopyLine
            value={claudeCodeCommand(made.token, undefined, area)}
            what={area ?? "all"}
            copied={copied}
            onCopy={copy}
            testId={area ? `my-space-token-command-${area}` : "my-space-token-command"}
          />
        </div>
      ))}
      <div>
        <Button size="sm" variant="ghost" onPress={onDone} data-testid="my-space-token-done">
          {t("tokens.done")}
        </Button>
      </div>
    </div>
  );
}

function endpointLabel(t: (key: string) => string, area: McpEndpoint): string {
  return area ? t(`tokens.areas.${area}`) : t("tokens.everything");
}

function CopyLine({
  value,
  what,
  copied,
  onCopy,
  testId,
}: {
  value: string;
  what: string;
  copied: string | null;
  onCopy: (what: string, value: string) => void;
  testId: string;
}) {
  const { t } = useTranslation("space");
  return (
    <div className="flex flex-wrap items-center gap-2">
      <input readOnly value={value} onFocus={(e) => e.target.select()} className={`${INPUT_CLASS} min-w-0 flex-1 font-mono text-xs`} data-testid={testId} />
      <Button size="sm" onPress={() => onCopy(what, value)} data-testid={`${testId}-copy`}>
        {copied === what ? t("tokens.copied") : t("tokens.copy")}
      </Button>
    </div>
  );
}

function TokenRow({ row }: { row: PersonalToken }) {
  const { t } = useTranslation("space");
  const invalidate = useInvalidate();
  const revoke = useRevokeMyToken({ mutation: { onSuccess: () => invalidate(getListMyTokensQueryKey()) } });
  return (
    <li className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2 text-sm" data-testid={`my-space-token-${row.id}`}>
      <span className="min-w-0 flex-1">
        <span className="font-medium">{row.name}</span> <span className="font-mono text-xs text-muted">{row.prefix}…</span>
        <span className="block text-xs text-muted">
          {t(`tokens.scopes.${row.scope}`)} · {t("tokens.validUntil", { date: formatDate(row.expires_at) })}
          {row.areas && <> · {row.areas.map((area) => t(`tokens.areas.${area}`)).join(", ")}</>}
        </span>
      </span>
      <Badge tone={row.expired ? "muted" : "success"} testId={`my-space-token-${row.id}-state`}>
        {row.expired ? t("tokens.expired") : t("tokens.active")}
      </Badge>
      <ConfirmButton
        size="sm"
        label={t("tokens.revoke")}
        confirmLabel={t("tokens.revokeConfirm")}
        cancelLabel={t("tokens.revokeCancel")}
        busy={revoke.isPending}
        onConfirm={() => revoke.mutate({ tokenId: row.id })}
        testId={`my-space-token-${row.id}-revoke`}
      />
    </li>
  );
}
