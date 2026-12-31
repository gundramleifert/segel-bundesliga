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
is refused wherever you would be. No *MCP access* under *Me*: this site has not switched
it on.

### A new connection {#ai-assistant-token}

[*Me* › *MCP access*](place:profile.tokens) lists your connections; *＋ New connection*
opens a page of its own.

1. *Area*: the one the assistant needs (see below), or *All areas*.
2. *Applies to*: *All my …*, or exactly one club, event or series — search for it.
3. *Rights*: *Read only*, or *Read and write*.
4. *Valid until*: a year ahead at most.
5. Pick the program: *claude.ai / ChatGPT* needs no token (see below); for *Claude Code*,
   *VS Code / Cursor* or *Other* tap *Create token* — the setup then holds it, shown only
   this once. *Done* goes back to the list.

> **Careful:** whoever holds the token acts as you. What the assistant sends to its
> provider is your decision.

### All, or exactly one {#ai-assistant-applies}

A connection narrowed to one club, event or series reads and changes that one alone:
lists show only it, anything else is refused, and what cannot be narrowed to it is not
offered. You can choose only what you hold a role on.

### Which area for which job {#ai-assistant-areas}

An assistant connected to one area sees all of that area's tools and nothing else —
fewer to choose from, less to go wrong. A token limited to areas works only there.

| Area | For |
|---|---|
| *League office* | clubs, series, people, accounts, who may do what |
| *Club administration* | your club's people, squads, lineups, entries |
| *Event organization* | an event's set-up, participants, notice board, draw |
| *Race committee and results* | races, results, penalties, the notice board on the day |
| *Jury office* | the judges' pool, requests to them, an event's jury |
| *News, press and pictures* | posts, press releases, the picture library |
| *My space* | your profile, waivers, documents, jury answers, claims |
| *All areas* | all of it at once (`/api/mcp`) |

### Connect Claude {#ai-assistant-connect}

**Claude Code:** the setup holds the line to paste into a terminal:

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

On an area the assistant sees all of that area's tools. On *All areas* it sees a few for
the frequent jobs — events, standings, news, the notice board, squads, lineups, results —
and finds everything else with *find_operations*.

### Connect claude.ai {#ai-assistant-claude-ai}

claude.ai and the Claude apps sign in themselves — no token to copy.

1. In claude.ai: *Settings* › *Connectors* › *Add custom connector*.
2. Address: this site's address, then `/api/mcp/` and an area (see above) — e.g.
   `/api/mcp/race`.
3. *Connect*: this site opens. Sign in as always.
4. The page names the app and the area it asks for. Choose what it applies to, *Read
   only* or *Read and write*, *Valid until* — then *Allow*.

The connection is listed under [*Me* › *MCP access*](place:profile.tokens) as "signed in
from the app"; *Revoke* ends it.

### A change names what it changes {#ai-assistant-names}

An assistant that changes an event, a club, a series, a person, an account or a post
gives its name beside its number — "Kiel 2027" beside event 38. Should the two not belong
together, nothing is changed and the assistant is told to look up the right number. Case,
umlauts, punctuation and a club's "e. V." do not matter; a club's short name or a
distinctive part of a name ("Warnemünde") is enough.

### What a token never does {#ai-assistant-never}

| | |
|---|---|
| *Read only* | any change |
| any token | end your account, accept the confidentiality undertaking or a club's data processing agreement, set or remove your password, make or revoke tokens, create a SEPA file or mark a payment paid |

Changes made with a token show in the audit log as "your address via MCP".

### Revoke a token {#ai-assistant-revoke}

[*Me* › *MCP access*](place:profile.tokens) → *Revoke* → *Revoke for good*. The next
call with it is refused; an expired token likewise.
