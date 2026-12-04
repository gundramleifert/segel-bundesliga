---
id: journey-hosted-event
type: journey
order: 70
audience: [club, event-organizer, race-committee]
stories: [VA-6, VA-8, VA-13, V-6, A-9, VA-7, VA-10]
journey: J-8
route: null
tags: [club cup, own event, hosting, ausrichten, vereinsregatta, bewerbung, application, host club, ausrichter]
title: Ein Verein richtet eine eigene Veranstaltung aus
---

## Ein Verein richtet eine eigene Veranstaltung aus

Wer: die Verwaltung des Ausrichters, sein Teammanager, andere Vereine, die
Wettfahrtleitung, ein Besucher.

Die Website ist auch ein Angebot an Vereine: Ein Verein richtet hier seine eigene Regatta
aus — einen Vereinspokal, ein Trainingswochenende — außerhalb jeder Serie.

- **Anfang:** Die Vereine existieren; der Ausrichter hat eine Verwaltung und einen
  Teammanager.
- **Ende:** eine beendete, öffentliche Veranstaltung in keiner Serie, mit beiden Teams des
  Ausrichters und einem Verein, den der Ausrichter angenommen hat; sie zählt in keiner
  Serientabelle.

| Schritt | Wer | Was danach gilt | Wie |
|---|---|---|---|
| J-8.2 | Vereinsverwaltung | die Veranstaltung existiert als Entwurf, ausgerichtet vom Verein, in keiner Serie; die Verwaltung benennt den Teammanager als ihre Organisation — das Ausrichten allein macht niemanden zur Organisation | [Veranstaltung anlegen](#create-event-wizard) |
| J-8.3 | Vereinsverwaltung | die Wettfahrtleitung hat diese Rolle auf der Veranstaltung — nur eine Verwaltung benennt die Personen der Veranstaltung | [Personen der Veranstaltung](#run-event-helpers) |
| J-8.4 | Veranstaltungsleitung | die Veranstaltung ist veröffentlicht, auch wenn ihr Feld nicht vollständig ist | [Veröffentlichen](#run-event-publish) |
| J-8.5 | Veranstaltungsleitung | die eingeladenen Vereine und der Ausrichter zweimal (`ASVW`, `ASVW 2`) sind gemeldet | [Was noch fehlt](#run-event-readiness) |
| J-8.6 | Teammanager | ein weiterer Verein hat sich beworben — noch nicht gemeldet | [Wie der Verein hineinkommt](#squad-and-lineup-apply) |
| J-8.7 | Veranstaltungsleitung | die Bewerbung ist angenommen: der Verein ist gemeldet | [Vereine, die sich bewerben](#run-event-applications) |
| J-8.10 | Veranstaltungsleitung | das Datum ist gesetzt; es fehlt nichts mehr | [Was noch fehlt](#run-event-readiness) |
| J-8.11 | Veranstaltungsleitung | die Pairing-Liste ist ausgelost, mit dem angenommenen Verein | [Auslosen](#run-event-draw) |
| J-8.12 | Veranstaltungsleitung | die Veranstaltung *läuft* | [Starten](#run-event-start) |
| J-8.13 | Wettfahrtleitung | jede Wettfahrt hat ihr Ergebnis — die Organisation allein trägt keines ein | [Ergebnisse eintragen](#results-entry-enter) |
| J-8.14 | Wettfahrtleitung | die Veranstaltung ist *beendet* | [Wettfahrten sind beendet](#close-event-finish) |
| J-8.15 | Besucher | die Seite der Veranstaltung zeigt die Ergebnisse aller Teams, ihren Ausrichter und keine Serie | die öffentliche Website |

### Wenn … {#journey-hosted-event-variations}

- **Eine Veranstaltung in einer fremden Serie (J-8.1):** abgelehnt — die Verwaltung eines
  Vereins legt nur Veranstaltungen außerhalb einer Serie an.
  [Veranstaltung anlegen](#create-event-wizard)
- **Die Bewerbung wird abgelehnt (J-8.8, J-8.9):** *Ablehnen* mit Begründung; der Verein
  liest sie neben seiner Bewerbung. [Vereine, die sich bewerben](#run-event-applications)
