import { TokenScope } from "../api/types";
import { inDays, type McpEndpoint } from "./mcp";

/** Story S-11: what a connection may — one area (or everything), all of it or exactly one
 *  club, event or series of it, read or read and write, until when. */
export type ConnectionChoice = { area: McpEndpoint; targetId: number | null; scope: TokenScope; expires: string };

export const NEW_CHOICE: ConnectionChoice = { area: "club", targetId: null, scope: TokenScope.read, expires: inDays(30) };

/** The choice as the API takes it. */
export function choiceToSend(choice: ConnectionChoice) {
  return {
    scope: choice.scope,
    expires_on: choice.expires,
    areas: choice.area ? [choice.area] : undefined,
    target_id: choice.targetId ?? undefined,
  };
}

export function areaLabel(t: (key: string) => string, area: McpEndpoint): string {
  return area ? t(`tokens.areas.${area}`) : t("tokens.allAreas");
}
