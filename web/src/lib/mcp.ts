import declaration from "./workspace.json";

/** Story S-11: where an AI assistant connects — the site's MCP endpoints, at this site's
 *  own address (the API is served beside the pages): `/api/mcp` with everything, and one
 *  per area. The areas are the API's own, read from the one declaration both sides share
 *  (`workspace.json` `areas`, `api/app/mcp_areas.py`). */
export const MCP_AREAS: readonly string[] = Object.keys(declaration.areas);

/** `null`: the whole set. */
export type McpEndpoint = string | null;

export function mcpUrl(origin: string = window.location.origin, area: McpEndpoint = null): string {
  return area ? `${origin}/api/mcp/${area}` : `${origin}/api/mcp`;
}

/** The name Claude Code files the server under: this site's host (and the area), so that
 *  the code names no site (`example-org-race` on example.org, each installation its own host). */
export function serverName(origin: string = window.location.origin, area: McpEndpoint = null): string {
  return new URL(origin).hostname.replace(/[^a-z0-9]+/gi, "-") + (area ? `-${area}` : "");
}

/** The line that connects Claude Code to an endpoint with an access token. */
export function claudeCodeCommand(token: string, origin: string = window.location.origin, area: McpEndpoint = null): string {
  return `claude mcp add --transport http ${serverName(origin, area)} ${mcpUrl(origin, area)} --header "Authorization: Bearer ${token}"`;
}

/** The endpoints a token may use: with no areas named, the whole set and every area; else
 *  its areas alone (the whole set refuses a limited token). */
export function endpointsOf(areas: readonly string[] | null | undefined): McpEndpoint[] {
  return areas ? MCP_AREAS.filter((area) => areas.includes(area)) : [null, ...MCP_AREAS];
}

/** What a token of an area may be narrowed to — "applies to" (`workspace.json`
 *  `areas.*.target`): a club, an event, a series, or nothing to choose. */
export type TargetKind = "club" | "event" | "series";

export function areaTarget(area: McpEndpoint): TargetKind | null {
  if (!area) return null;
  const rule = (declaration.areas as Record<string, { target?: string }>)[area];
  return (rule?.target as TargetKind | undefined) ?? null;
}

/** The programs a connection is set up in, each with its own instructions. */
export const PROGRAMS = ["oauth", "code", "json", "other"] as const;
export type Program = (typeof PROGRAMS)[number];

/** The `mcp.json` entry VS Code and Cursor read. */
export function jsonConfig(token: string, origin: string = window.location.origin, area: McpEndpoint = null): string {
  const entry = { type: "http", url: mcpUrl(origin, area), headers: { Authorization: `Bearer ${token}` } };
  return JSON.stringify({ servers: { [serverName(origin, area)]: entry } }, null, 2);
}

/** A day `days` from today, as a date input holds it — a token's default expiry. */
export function inDays(days: number): string {
  const day = new Date();
  day.setDate(day.getDate() + days);
  return day.toISOString().slice(0, 10);
}
