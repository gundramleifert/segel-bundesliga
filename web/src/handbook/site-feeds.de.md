---
id: site-feeds
type: guide
order: 270
audience: [administration]
stories: [R-5, B-25]
journey: null
route: null
tags: [feeds, feed, rss, atom, gathered news, club news, vereinsleben, neuigkeiten, quellen]
title: Die Neuigkeiten anderer Websites sammeln
---

## Die Neuigkeiten anderer Websites sammeln

Für *Redaktion* und *Admin* der Website: [*Ligabüro* › *Feeds*](place:admin.feeds). Die
Website ruft die Feeds anderer Websites — der Vereine eigene — stündlich ab und behält von
jedem Feed die neuesten 20 Überschriften: den Titel, das Datum, die kurze Zusammenfassung
des Feeds und den Link zum Artikel auf seiner eigenen Website. Vom Artikel wird nichts
kopiert.

### Einen Feed hinzufügen {#site-feeds-add}

1. *Feed hinzufügen* wählen, die *Adresse des Feeds* (RSS oder Atom; bei einer
   WordPress-Website ihre Adresse gefolgt von `/feed/`), die *Bezeichnung*, die Lesende
   neben einer Überschrift sehen, und wahlweise den *Verein* eintragen.
2. *Hinzufügen und abrufen* ruft ihn sofort ab.

### Der Stand eines Feeds {#site-feeds-status}

Jeder Feed zeigt, wann er zuletzt abgerufen wurde und wie viele Überschriften er enthält —
oder warum es nicht ging: *Nicht erreichbar*, *Kein Feed*, *Zu groß*, *Nicht im
öffentlichen Internet*. Ein Feed, der nicht geht, behält seine Überschriften. *Jetzt
abrufen* fragt erneut; ↑ und ↓ ordnen die Feeds; *Entfernen* entfernt einen Feed und
seine Überschriften.

### Auf einer Seite zeigen {#site-feeds-page}

Auf einer Seite unter [*Seiten*](place:admin.pages) *Zeigt die gesammelten Neuigkeiten
anderer Websites* ankreuzen: Die Seite listet die Überschriften unter ihrem Text, die
neuesten zuerst, mit einer Wahl der Quelle. Eine oberste Seite, die sie zeigt, trägt die
drei neuesten in ihrem Kapitel auf der Startseite.
