---
id: admin-accounts
type: guide
order: 220
audience: [administration]
stories: [Z-2, A-8, Z-6, A-11, A-13, A-15, S-9]
journey: null
route: null
tags: [account, konto, access, zugriff, role, rolle, grant, revoke, password, search, suche]
title: Konten und wer was darf
---

## Konten und wer was darf

Das *Ligabüro* hat einen Bereich je Aufgabe; eine Rolle sieht nur die Bereiche, die sie
nutzen darf. *Zugriff* gehört allein der Verwaltung der Seite.

![Die Bereiche des Ligabüros, in der Reihenfolge, in der eine Saison eingerichtet wird](shot:help-admin-tabs)

### Woher Konten kommen {#admin-accounts-create}

- Eine Person registriert sich auf [ihrer Kontoseite](/account) und bestätigt den
  zugeschickten Code ([registrieren](#account-register)).
- Eine Anmeldung mit unbekannter Adresse legt nichts an; sie wird abgelehnt.
- Oder Sie legen es an: *＋ Neues Konto* unter *Zugriff* — Vorname, Nachname, E-Mail und
  die Rolle, mit der es beginnt, in einem Schritt. Die Person meldet sich dann mit einem
  Code an, der an diese Adresse geht.
- *＋ Zugriff vergeben* in einer Zeile braucht ein Konto: Eine unbekannte Adresse wird
  dort abgelehnt.

### Zugriff vergeben {#admin-accounts-grant}

Mit Bildern: [Jemanden zur Verwaltung eines Vereins machen](#guide-access-grant-steps).

1. [*Zugriff*](place:admin.accounts): die Person nach Name oder E-Mail suchen.
2. Spalte *Zugriff*: *＋ Zugriff vergeben*.
3. *Für* (*Gesamte Seite*, *Einen Verein*, *Eine Serie*, *Eine Veranstaltung*), *Als*,
   *Welche*.
4. *Vergeben*: Eine neue Zeile zeigt die Rolle und wo sie gilt.

- **Die erste Verwaltung eines Vereins kommt von Ihnen:** *Einen Verein*, *Verwaltung*.
  Danach nimmt sie unter [*Personen*](place:club.people) die Personen des Vereins auf und
  benennt seine Organisation ([Vereinsmitglieder](#club-members-add)). *Zugriff* zeigt
  Rollen, keine Vereinsmitgliedschaften.
- Rollen auf der *Gesamte Seite* — *Verwaltung*, *Redaktion*, *Wettfahrtleitung* — werden
  nur hier vergeben.
- Ebenso im Feld *Personen* einer Serie ([Organisation der Serie](#admin-series-manager))
  und unter *die Veranstaltung* › [*Personen*](place:event.people) — aus
  [*Veranstaltungen*](place:admin.events) mit *In Mein Bereich öffnen*.
- Abgelehnt: eine Rolle, die dort schon besteht. Änderungen gelten sofort ([Rollen](#roles-list)).

### Zugriff entziehen {#admin-accounts-remove}

- ✕ *Entziehen* entfernt genau diese Zeile; die übrigen Rollen der Person bleiben.
- Abgelehnt: Ihre eigene *Verwaltung* der Seite (das tut eine andere Verwaltung); die
  letzte *Verwaltung* eines Vereins — benennen Sie zuerst eine weitere.
- *Passwort löschen*: Die Person meldet sich mit einem Code an und kann ein neues setzen.
- Kein Knopf entfernt oder sperrt ein Konto; eines ohne Rollen meldet sich weiter an.

### Ein Konto unter Hunderten finden {#admin-accounts-lists}

| | |
|---|---|
| Seiten | *Zugriff*, *Personen* und die Liste unter *Veranstaltungen*: 25 Zeilen je Seite, *Zurück* und *Weiter* |
| Suche | überall in Name oder Adresse (Veranstaltungen: Titel, Revier, Ausrichter), gleich in welcher Schreibung |
| Sortierung | *Name* oder *E-Mail* sortiert *Zugriff* oder *Personen*; nochmals kehrt um |
| Adresse | enthält Seite, Sortierung und Suche: Neu laden behält sie; ein geschickter Link zeigt genau diese Liste |
| *Vereine*, *Serien* | alle Zeilen auf einmal, ohne Suche |

### Feedback {#admin-accounts-feedback}

*Feedback*, im Benutzermenü auf jeder Seite, nimmt Seite, Sprache, Version, Fenster und
Browser mit. [*Feedback*](place:admin.feedback) führt es, das Neueste zuerst, für die
Verwaltung der Seite und jeden *Feedback-Empfang* (eine Rolle auf *Gesamte Seite*), der
außerdem jede Nachricht per Mail erhält: nach Art und *Offen*/*Erledigt* filtern; *Als
erledigt markieren*, *Wieder öffnen*. Antworten gehen per Mail.

[Ligabüro öffnen](place:admin.accounts)
