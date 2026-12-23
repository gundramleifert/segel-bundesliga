---
id: ai-assistant
type: guide
order: 270
audience: [sailor]
stories: [S-11]
journey: null
route: /me/profile/tokens
tags: [ai, ki, claude, mcp, token, assistant, assistent, zugangstoken]
title: An AI assistant with your rights
---

## An AI assistant with your rights

An access token lets an AI assistant — Claude, or any other MCP client — work on this site
as you: it reads what you may read and, if you allow it, changes what you may change. It
is refused wherever you would be. No *Access tokens* under *Me*: this site has not
switched it on.

### Make a token {#ai-assistant-token}

[*Me* › *Access tokens*](place:profile.tokens).

1. *For*: what it is for, e.g. "Claude on my laptop".
2. *May*: *Read only*, or *Read and write*.
3. *Valid until*: a year ahead at most.
4. Tap *Make token* and copy it at once — it is shown only this once.

> **Careful:** whoever holds the token acts as you. What the assistant sends to its
> provider is your decision.

### Connect Claude {#ai-assistant-connect}

**Claude Code:** the box under the new token holds the line to paste into a terminal:

```
claude mcp add --transport http <name> https://<this site>/api/mcp --header "Authorization: Bearer <token>"
```

**Claude Desktop:** in its configuration file (`claude_desktop_config.json`), through
`mcp-remote`:

```json
{
  "mcpServers": {
    "<name>": {
      "command": "npx",
      "args": ["mcp-remote", "https://<this site>/api/mcp", "--header", "Authorization:${AUTH}"],
      "env": { "AUTH": "Bearer <token>" }
    }
  }
}
```

The assistant sees a few tools for the frequent jobs — events, standings, news, the notice
board, squads, lineups, results — and finds everything else with *find_operations*.

### What a token never does {#ai-assistant-never}

| | |
|---|---|
| *Read only* | any change |
| any token | end your account, accept the confidentiality undertaking or a club's data processing agreement, set or remove your password, make or revoke tokens, create a SEPA file or mark a payment paid |

Changes made with a token show in the audit log as "your address via MCP".

### Revoke a token {#ai-assistant-revoke}

[*Me* › *Access tokens*](place:profile.tokens) → *Revoke* → *Revoke for good*. The next
call with it is refused; an expired token likewise.
