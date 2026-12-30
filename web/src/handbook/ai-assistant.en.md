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
4. *Areas*: leave all ticked, or only the ones the assistant needs (see below).
5. Tap *Make token* and copy it at once — it is shown only this once.

> **Careful:** whoever holds the token acts as you. What the assistant sends to its
> provider is your decision.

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
| *Everything* | all of it at once (`/api/mcp`) |

### Connect Claude {#ai-assistant-connect}

**Claude Code:** the box under the new token holds a line per area to paste into a
terminal:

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

On an area the assistant sees all of that area's tools. On *Everything* it sees a few for
the frequent jobs — events, standings, news, the notice board, squads, lineups, results —
and finds everything else with *find_operations*.

### Connect claude.ai {#ai-assistant-claude-ai}

claude.ai and the Claude apps sign in themselves — no token to copy.

1. In claude.ai: *Settings* › *Connectors* › *Add custom connector*.
2. Address: this site's address, then `/api/mcp/` and an area (see above) — e.g.
   `/api/mcp/race`.
3. *Connect*: this site opens. Sign in as always.
4. The page names the app and what it asks for. Choose *Read only* or *Read and write*,
   the areas, *Valid until* — then *Allow*.

The connection is listed under [*Me* › *Access tokens*](place:profile.tokens) as "signed
in from the app"; *Revoke* ends it.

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

[*Me* › *Access tokens*](place:profile.tokens) → *Revoke* → *Revoke for good*. The next
call with it is refused; an expired token likewise.
