---
id: journey-sap-scored
type: journey
order: 80
audience: [event-organizer, race-committee]
stories: [VA-14, VA-15, VA-8, WL-5, B-20, VA-10]
journey: J-10
route: null
tags: [sap, sap sailing, live scoring, leaderboard, matchday, spieltag, act, wertung, protest]
title: A matchday scored live on SAP Sailing
---

## A matchday scored live on SAP Sailing

Who: the event organizer, the race committee, the jury, a visitor — and SAP Sailing.

Configuration flows to SAP, results flow back: the race committee works in SAP alone,
and the event's pages here follow by themselves.

- **Start:** a published series with a planned event, its teams entered and its pairing
  list drawn.

| Step | Who | What is then true | How |
|---|---|---|---|
| J-10.1 | Event organizer | the event's results are to come from SAP Sailing | [Choose SAP Sailing](#sap-scoring-choose) |
| J-10.16 | Event organizer | SAP has the event, its teams, boats and pairing list | [Send the event to SAP](#sap-scoring-send) |
| J-10.4 | Event organizer | the event is *live* | [Start the event](#run-event-start) |
| J-10.5 | Race committee | a race's result is in SAP Sailing | SAP's Race Manager app |
| J-10.7 | Site | within half a minute the result is here and the points derived | [Results from SAP](#sap-scoring-results) |
| J-10.10 | Visitor | the open pages show it without reloading | the public site |
| J-10.11 | Visitor | the event's *Live* tab leads to the race at SAP | the public site |
| J-10.12 | Race committee | the event is *final* | [Racing is over](#close-event-finish) |
| J-10.15 | Visitor | the series table includes the event | the public site |

### If … {#journey-sap-scored-variations}

- **A result is entered here (J-10.6):** refused — results are entered in SAP.
- **SAP does not answer (J-10.8):** the last results stay and say since when.
- **SAP's points differ (J-10.9):** *Scoring* lists the teams; the points here stand.
- **A protest is decided later (J-10.13, J-10.14):** the jury's decision is entered in
  SAP; a race officer presses *Fetch results now* once. [Results from SAP](#sap-scoring-results)
