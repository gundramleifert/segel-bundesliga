---
id: run-event
type: guide
order: 120
audience: [event-organizer]
stories: [VA-8, VA-7, B-3, VA-12, VA-13]
journey: null
route: /office/events
tags: [readiness, draw, seed, publish, start, frozen, print, pdf, people, auslosung, pairing-liste, veröffentlichen, helfer]
title: "Eine Veranstaltung vorbereiten und starten"
---
## Eine Veranstaltung vorbereiten und starten

Alles liegt im eigenen Kontext der Veranstaltung in Mein Bereich — die Geschäftsstelle
öffnet ihn über [*Ligabüro* › *Veranstaltungen*](place:admin.events). Jeder Bereich
speichert für sich.

### Was noch fehlt {#run-event-readiness}

*Es fehlt noch*, in [*die Veranstaltung* › *Veröffentlichung*](place:event.publication)
und auf der *Übersicht* einer geplanten Veranstaltung, listet, was Auslosung und Start
blockiert; ist es leer: *Bereit: diese Veranstaltung kann ausgelost und gestartet werden.*

| Es steht dort | Was zu tun ist |
|---|---|
| die gemeldeten Vereine passen nicht zum Zuschnitt | [*die Veranstaltung* › *Vereine*](place:event.clubs): unter *Gemeldete Teams: … von …* Vereine an- oder abwählen, dann *… Vereine melden* |
| noch kein Datum | [*die Veranstaltung* › *Allgemein*](place:event.organize): *Beginn* setzen, *Datum speichern* |
| keine vorberechnete Liste für diesen Zuschnitt, oder die Boote passen nicht | *Allgemein*: andere *Teams und Boote* wählen, dann *Speichern*; Farben und Namen stehen unter *Boote* |

Mehrere Teams eines Vereins: *Teams pro Verein* erhöhen (*Allgemein* oder *Vereine*),
dann für ihn *Teams von …* wählen; `ASVW`, `ASVW 2`, … stellen alle aus seinem einen
Kader auf.

![Die *Veröffentlichung* der Veranstaltung: ob sie bereit ist, und *Veröffentlichen* oder *Zurückziehen*](shot:help-event-readiness)

### Die Pairing-Liste auslosen {#run-event-draw}

[*die Veranstaltung* › *Pairing-Liste*](place:event.pairing): *Auslosen*, sobald *Es
fehlt noch* leer ist. Jede Organisation der Veranstaltung lost aus ([Rollen](#roles-matrix)).

- Der *Los-Seed* mischt die Startpositionen; derselbe Seed ergibt dieselbe Auslosung.
- *Neu auslosen* ersetzt die Liste, bis die erste Wettfahrt beginnt.

### Veröffentlichen {#run-event-publish}

- *Veröffentlichen* (*Veröffentlichung*): Die Veranstaltung erscheint auf der
  öffentlichen Seite. Setzt nichts Vollständiges voraus.
- *Zurückziehen*: wieder ein Entwurf; Pairing-Liste und Ergebnisse bleiben.
- Eine Serie im Entwurf verbirgt ihre Veranstaltungen ([Zustände](#terms-event-states)).

### Vereine, die sich bewerben {#run-event-applications}

Ein Verein bewirbt sich für eine veröffentlichte Veranstaltung, die noch nicht begonnen
hat — für eine Veranstaltung einer Serie erst, wenn er für die Serie gemeldet ist
([wie](#squad-and-lineup-apply)). In [*die Veranstaltung* › *Vereine*](place:event.clubs),
*Anmeldungen zu entscheiden*: *Annehmen* nimmt ihn auf; *Ablehnen* verlangt eine
*Begründung, falls abgelehnt*, die der Verein sieht. Das Ankreuzen im Feld entscheidet
keine Bewerbung.

### Wie die Liste gedruckt wird {#run-event-print}

*Wie es gedruckt wird*, unter der Auslosung: *Schriftgröße*, *Querformat*, *Eine Seite
je Team*, *Druckeinstellungen speichern*. Die öffentliche Pairing-Liste trägt das PDF, wo
diese Installation drucken kann.

### Starten {#run-event-start}

*Veranstaltung starten*, in [*die Veranstaltung* › *Wettfahrtleitung*](place:event.race),
für Organisation und Wettfahrtleitung, braucht ein leeres *Es fehlt noch* und eine
Pairing-Liste — bis dahin gesperrt, mit Grund. Ein Datum startet nie eine Veranstaltung. Danach [trägt die Wettfahrtleitung die Ergebnisse
ein](#results-entry-enter).

### Nach der ersten Wettfahrt {#run-event-frozen}

Bis dahin ändern *Allgemein* und *Boote* alles; ein neuer Zuschnitt verwirft eine
ausgeloste Liste. Eine gestartete Wettfahrt oder ein Ergebnis legt die Konfiguration fest;
*Veröffentlichung* zeigt *Es wird gesegelt …*.

| Steht fest | Bleibt änderbar |
|---|---|
| Zuschnitt, Serie und Nummer, Teams pro Verein, Vereine, Boote, Pairing-Liste | Titel, Ausrichter, Revier, Datum, Veröffentlichung, Druckeinstellungen, Ergebnisse — eine Protestentscheidung Monate später landet trotzdem |

### Personen der Veranstaltung {#run-event-helpers}

[*die Veranstaltung* › *Personen*](place:event.people): *E-Mail eines bestehenden Kontos*,
*Als* (*Wettfahrtleitung*, *Helfer* …), *Hinzufügen*; ✕ entfernt.

| | |
|---|---|
| *Helfer* (RIB, Steg, Boote) | haben keine Befugnis über die Veranstaltung; ihre Organisation darf ihre Dokumente sehen |
| wer diesen Bereich hat | die Verwaltung der Veranstaltung, ihrer Serie oder (außerhalb einer Serie) ihres Ausrichters und die Geschäftsstelle; wer nur Organisation ist, sieht ihn nicht |

[Veranstaltung in Mein Bereich öffnen](place:event.overview)
