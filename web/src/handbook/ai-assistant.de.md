---
id: ai-assistant
type: guide
order: 270
audience: [sailor]
stories: [S-11]
journey: null
route: /me/profile/tokens
tags: [ai, ki, claude, mcp, token, assistant, assistent, zugangstoken]
title: Ein KI-Assistent mit Ihren Rechten
---

## Ein KI-Assistent mit Ihren Rechten

Mit einem Zugangstoken arbeitet ein KI-Assistent – Claude oder ein anderer MCP-Client – auf
dieser Website als Sie: Er liest, was Sie lesen dürfen, und ändert, wenn Sie es erlauben,
was Sie ändern dürfen. Wo Sie abgewiesen würden, wird auch er abgewiesen. Keine
*Zugangstokens* unter *Ich*: Diese Website hat es nicht eingeschaltet.

### Ein Token erstellen {#ai-assistant-token}

[*Ich* › *Zugangstokens*](place:profile.tokens).

1. *Für*: wofür es ist, z. B. „Claude auf meinem Laptop“.
2. *Darf*: *Nur lesen* oder *Lesen und schreiben*.
3. *Gültig bis*: höchstens ein Jahr im Voraus.
4. Tippen Sie auf *Token erstellen* und kopieren Sie es sofort – es wird nur dieses eine Mal
   angezeigt.

> **Vorsicht:** Wer das Token hat, handelt als Sie. Was der Assistent an seinen Anbieter
> sendet, entscheiden Sie.

### Claude verbinden {#ai-assistant-connect}

**Claude Code:** Der Kasten unter dem neuen Token enthält die Zeile für das Terminal:

```
claude mcp add --transport http <name> https://<diese Website>/api/mcp --header "Authorization: Bearer <token>"
```

**Claude Desktop:** in seiner Konfigurationsdatei (`claude_desktop_config.json`), über
`mcp-remote`:

```json
{
  "mcpServers": {
    "<name>": {
      "command": "npx",
      "args": ["mcp-remote", "https://<diese Website>/api/mcp", "--header", "Authorization:${AUTH}"],
      "env": { "AUTH": "Bearer <token>" }
    }
  }
}
```

Der Assistent sieht wenige Werkzeuge für die häufigen Aufgaben – Veranstaltungen, Tabellen,
Nachrichten, Aushänge, Kader, Aufstellungen, Ergebnisse – und findet alles andere mit
*find_operations*.

### Was ein Token nie tut {#ai-assistant-never}

| | |
|---|---|
| *Nur lesen* | irgendetwas ändern |
| jedes Token | Ihr Konto beenden, die Verpflichtung zur Vertraulichkeit oder den Auftragsverarbeitungsvertrag eines Vereins annehmen, Ihr Passwort setzen oder entfernen, Tokens erstellen oder widerrufen, eine SEPA-Datei erstellen oder eine Zahlung als bezahlt markieren |

Änderungen mit einem Token stehen im Änderungsprotokoll als „Ihre Adresse via MCP“.

### Ein Token widerrufen {#ai-assistant-revoke}

[*Ich* › *Zugangstokens*](place:profile.tokens) → *Widerrufen* → *Endgültig widerrufen*. Der
nächste Aufruf damit wird abgewiesen; ein abgelaufenes Token ebenso.
