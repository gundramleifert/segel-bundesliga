import { useTranslation } from "react-i18next";

import { TokenScope } from "../api/types";
import { INPUT_CLASS } from "../lib/admin";
import { MCP_AREAS, inDays } from "../lib/mcp";
import { Field } from "./Form";
import { Select } from "./Select";

/** Story S-11: what an access token may — read or read and write, until when, on which
 *  areas. One set of fields for both ways to get a token: made under *Me › Access tokens*,
 *  and granted on the consent page of an AI app's sign-in. */
export type TokenChoiceValue = { scope: TokenScope; expires: string; areas: readonly string[] };

export function TokenChoice({
  value,
  onChange,
  testId,
}: {
  value: TokenChoiceValue;
  onChange: (next: TokenChoiceValue) => void;
  testId: string;
}) {
  const { t } = useTranslation("space");
  const toggle = (area: string) =>
    onChange({
      ...value,
      areas: value.areas.includes(area)
        ? value.areas.filter((a) => a !== area)
        : MCP_AREAS.filter((a) => a === area || value.areas.includes(a)),
    });
  return (
    <>
      <Field label={t("tokens.scopeLabel")}>
        <Select value={value.scope} onChange={(e) => onChange({ ...value, scope: e.target.value as TokenScope })} testId={`${testId}-scope`}>
          <option value={TokenScope.read}>{t("tokens.scopes.read")}</option>
          <option value={TokenScope.read_write}>{t("tokens.scopes.read_write")}</option>
        </Select>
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
      <fieldset className="col-span-full" data-testid={`${testId}-areas`}>
        <legend className="mb-1 text-sm font-medium">{t("tokens.areasLabel")}</legend>
        <div className="flex flex-wrap gap-x-4 gap-y-1">
          {MCP_AREAS.map((area) => (
            <label key={area} className="flex items-center gap-1.5 text-sm">
              <input type="checkbox" checked={value.areas.includes(area)} onChange={() => toggle(area)} data-testid={`${testId}-area-${area}`} />
              {t(`tokens.areas.${area}`)}
            </label>
          ))}
        </div>
      </fieldset>
    </>
  );
}

/** The areas as the API takes them: every one ticked is no limit at all. */
export function areasToSend(areas: readonly string[]): string[] | undefined {
  return areas.length < MCP_AREAS.length ? [...areas] : undefined;
}
