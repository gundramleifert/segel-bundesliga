import { keepPreviousData } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { useListTokenTargets } from "../api/generated/sbl";
import { TokenScope } from "../api/types";
import { PAGE_SIZE } from "../api/useApi";
import { INPUT_CLASS } from "../lib/admin";
import { areaLabel, type ConnectionChoice } from "../lib/connection";
import { MCP_AREAS, areaTarget, inDays } from "../lib/mcp";
import { Field } from "./Form";
import { SearchSelect, useSearchTerm } from "./SearchSelect";
import { Select } from "./Select";

/** Story S-11: the fields of a connection (`lib/connection.ts`) — a token made under
 *  *Me › MCP access*, and the consent page of an AI app's sign-in (`areaFixed`: the area
 *  the app asked for). */
export function ConnectionFields({
  value,
  onChange,
  areaFixed = false,
  testId,
}: {
  value: ConnectionChoice;
  onChange: (next: ConnectionChoice) => void;
  areaFixed?: boolean;
  testId: string;
}) {
  const { t } = useTranslation("space");
  return (
    <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,14rem),1fr))] items-start gap-4" data-testid={`${testId}-fields`}>
      <Field label={t("tokens.areaLabel")}>
        {areaFixed ? (
          <span className="py-1.5 text-sm" data-testid={`${testId}-area`}>{areaLabel(t, value.area)}</span>
        ) : (
          <Select
            value={value.area ?? ""}
            onChange={(e) => onChange({ ...value, area: e.target.value || null, targetId: null })}
            testId={`${testId}-area`}
          >
            {MCP_AREAS.map((area) => (
              <option key={area} value={area}>{areaLabel(t, area)}</option>
            ))}
            <option value="">{areaLabel(t, null)}</option>
          </Select>
        )}
      </Field>
      <Field label={t("tokens.targetLabel")}>
        <TargetField value={value} onChange={onChange} testId={`${testId}-target`} />
      </Field>
      <Field label={t("tokens.rightsLabel")}>
        <div role="radiogroup" className="inline-flex w-fit rounded-md border border-border p-0.5" data-testid={`${testId}-scope`}>
          {[TokenScope.read, TokenScope.read_write].map((scope) => (
            <button
              key={scope}
              type="button"
              role="radio"
              aria-checked={value.scope === scope}
              onClick={() => onChange({ ...value, scope })}
              className={`whitespace-nowrap rounded px-3 py-1 text-sm ${value.scope === scope ? "bg-accent text-accent-foreground" : "text-muted hover:text-foreground"}`}
              data-testid={`${testId}-scope-${scope}`}
            >
              {t(`tokens.scopes.${scope}`)}
            </button>
          ))}
        </div>
      </Field>
      <Field label={t("tokens.expiresLabel")}>
        <input
          className={INPUT_CLASS}
          type="date"
          value={value.expires}
          min={inDays(0)}
          max={inDays(366)}
          onChange={(e) => onChange({ ...value, expires: e.target.value })}
          data-testid={`${testId}-expires`}
        />
      </Field>
    </div>
  );
}

/** "Applies to": all, or one object of the area's kind found by searching; an area with
 *  nothing to choose says what it reaches. */
function TargetField({ value, onChange, testId }: { value: ConnectionChoice; onChange: (next: ConnectionChoice) => void; testId: string }) {
  const { t } = useTranslation("space");
  const kind = areaTarget(value.area);
  const search = useSearchTerm();
  const area = value.area ?? "";
  const found = useListTokenTargets({ area, q: search.q, limit: PAGE_SIZE }, { query: { enabled: !!kind, placeholderData: keepPreviousData } });
  const chosen = useListTokenTargets({ area, id: value.targetId ?? undefined }, { query: { enabled: !!kind && value.targetId !== null } });
  if (!kind) {
    return <span className="py-1.5 text-sm" data-testid={testId}>{t(`tokens.reaches.${value.area ?? "all"}`)}</span>;
  }
  const option = (o: { id: number; name: string }) => ({ value: String(o.id), label: o.name });
  const picked = chosen.data?.items[0];
  return (
    <SearchSelect
      search={search}
      options={(found.data?.items ?? []).map(option)}
      // No "more" line here (decided by the owner 2026-12-31): the choice offers only my
      // own objects, a handful; the search still narrows a longer list.
      total={undefined}
      value={value.targetId === null ? "" : String(value.targetId)}
      onChange={(next) => onChange({ ...value, targetId: next ? Number(next) : null })}
      none={t(`tokens.allOf.${kind}`)}
      chosen={picked ? option(picked) : null}
      label={t("tokens.targetLabel")}
      testId={testId}
    />
  );
}
