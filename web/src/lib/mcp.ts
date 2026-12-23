/** Story S-11: where an AI assistant connects — the site's MCP endpoint, at this site's own
 *  address (the API is served beside the pages). */
export function mcpUrl(origin: string = window.location.origin): string {
  return `${origin}/api/mcp`;
}

/** The name Claude Code files the server under: this site's host, so that the code names
 *  no site (`deutsche-segelliga-de` here, a club's host on its own installation). */
export function serverName(origin: string = window.location.origin): string {
  return new URL(origin).hostname.replace(/[^a-z0-9]+/gi, "-");
}

/** The line that connects Claude Code to the endpoint with an access token. */
export function claudeCodeCommand(token: string, origin: string = window.location.origin): string {
  return `claude mcp add --transport http ${serverName(origin)} ${mcpUrl(origin)} --header "Authorization: Bearer ${token}"`;
}
