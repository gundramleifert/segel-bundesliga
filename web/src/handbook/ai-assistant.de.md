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
4. *Bereiche*: alle angehakt lassen oder nur die, die der Assistent braucht (siehe unten).
5. Tippen Sie auf *Token erstellen* und kopieren Sie es sofort – es wird nur dieses eine Mal
   angezeigt.

> **Vorsicht:** Wer das Token hat, handelt als Sie. Was der Assistent an seinen Anbieter
> sendet, entscheiden Sie.

### Welcher Bereich für welche Aufgabe {#ai-assistant-areas}

Ein Assistent, der mit einem Bereich verbunden ist, sieht alle Werkzeuge dieses Bereichs
und keine anderen – weniger Auswahl, weniger Fehler. Ein auf Bereiche beschränktes Token gilt nur dort.

| Bereich | Für |
|---|---|
| *Ligabüro* | Vereine, Serien, Personen, Konten, wer was darf |
| *Vereinsverwaltung* | die Personen Ihres Vereins, Kader, Aufstellungen, Meldungen |
| *Veranstaltungsorganisation* | Einrichtung einer Veranstaltung, Teilnehmer, Aushänge, Auslosung |
| *Wettfahrtleitung und Ergebnisse* | Wettfahrten, Ergebnisse, Strafen, Aushänge am Tag |
| *Jurybüro* | der Pool der Schiedsrichter, Anfragen an sie, die Jury einer Veranstaltung |
| *Nachrichten, Presse und Bilder* | Beiträge, Pressemitteilungen, die Bildbibliothek |
| *Mein Bereich* | Ihr Profil, Haftungsausschlüsse, Dokumente, Jury-Antworten, Abrechnungen |
| *Alles* | alles auf einmal (`/api/mcp`) |

### Claude verbinden {#ai-assistant-connect}

**Claude Code:** Der Kasten unter dem neuen Token enthält je Bereich eine Zeile für das
Terminal:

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

In einem Bereich sieht der Assistent alle Werkzeuge dieses Bereichs. Bei *Alles* sieht er
wenige für die häufigen Aufgaben – Veranstaltungen, Tabellen, Nachrichten, Aushänge, Kader,
Aufstellungen, Ergebnisse – und findet alles andere mit *find_operations*.

### claude.ai verbinden {#ai-assistant-claude-ai}

claude.ai und die Claude-Apps melden sich selbst an – kein Token zum Kopieren.

1. In claude.ai: *Einstellungen* › *Konnektoren* › *Benutzerdefinierten Konnektor
   hinzufügen*.
2. Adresse: die Adresse dieser Website, dann `/api/mcp/` und ein Bereich (siehe oben) –
   z. B. `/api/mcp/race`.
3. *Verbinden*: Diese Website öffnet sich. Melden Sie sich wie immer an.
4. Die Seite nennt die App und was sie möchte. Wählen Sie *Nur lesen* oder *Lesen und
   schreiben*, die Bereiche, *Gültig bis* – dann *Erlauben*.

Die Verbindung steht unter [*Ich* › *Zugangstokens*](place:profile.tokens) als „aus der App
angemeldet“; *Widerrufen* beendet sie.

### Eine Änderung nennt, was sie ändert {#ai-assistant-names}

Ein Assistent, der eine Veranstaltung, einen Verein, eine Serie, eine Person, ein Konto
oder einen Beitrag ändert, nennt dessen Namen neben der Nummer – „Kiel 2027“ neben
Veranstaltung 38. Passen beide nicht zusammen, wird nichts geändert, und der Assistent
erfährt, dass er die richtige Nummer nachschlagen soll. Groß- und Kleinschreibung,
Umlaute, Satzzeichen und das „e. V.“ eines Vereins zählen nicht; das Kürzel eines Vereins
oder ein kennzeichnender Teil des Namens („Warnemünde“) genügt.

### Was ein Token nie tut {#ai-assistant-never}

| | |
|---|---|
| *Nur lesen* | irgendetwas ändern |
| jedes Token | Ihr Konto beenden, die Verpflichtung zur Vertraulichkeit oder den Auftragsverarbeitungsvertrag eines Vereins annehmen, Ihr Passwort setzen oder entfernen, Tokens erstellen oder widerrufen, eine SEPA-Datei erstellen oder eine Zahlung als bezahlt markieren |

Änderungen mit einem Token stehen im Änderungsprotokoll als „Ihre Adresse via MCP“.

### Ein Token widerrufen {#ai-assistant-revoke}

[*Ich* › *Zugangstokens*](place:profile.tokens) → *Widerrufen* → *Endgültig widerrufen*. Der
nächste Aufruf damit wird abgewiesen; ein abgelaufenes Token ebenso.
