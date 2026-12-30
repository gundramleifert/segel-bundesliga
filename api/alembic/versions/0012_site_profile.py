"""What a site is, and its own pages (Stories A-16, R-4).

The association's installation gets its settings row with what the code named until now,
and its legal notice and privacy policy — until now texts in the frontend's catalogs — as
two published pages at `/impressum` and `/datenschutz`, word for word (the German text, the
binding one). Nothing else is touched. A fresh installation (no league yet) starts without
a row: its admin, its seed or its import writes its own.

Revision ID: 0012_site_profile
Revises: 0011_personal_token
Create Date: 2026-12-13
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0012_site_profile"
down_revision: str | None = "0011_personal_token"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

#: The association's site as the code named it on 2026-12-13 — frozen here, as a migration is;
#: the privacy policy as of 2026-12-23, as production shows it (mcp off, so its section
#: on access tokens is left out: a legal text claims only what the site does).
ASSOCIATION = {
    "name": "Deutsche Segel-Liga e.V.",
    "short_name": "Deutsche Segel-Liga",
    "logo_url": "/brand/deutsche-segelliga-logo.webp",
    "accent": None,
    "contact_email": "vorstand@deutsche-segelliga.de",
    "press_email": "presse@deutsche-segelliga.de",
    "address": "Deutsche Segel-Liga e.V.\n"
    "c/o Düsseldorfer Yacht-Club\n"
    "Rotterdamer Straße 30\n"
    "40474 Düsseldorf",
    "pages": [
        {
            "role": "legal_notice",
            "slug": "impressum",
            "title": "Impressum",
            "body": "<p><em>Stand: 7. November 2026</em></p>\n"
            "<h2>Anbieter</h2>\n"
            "<p>Deutsche Segel-Liga e.V.<br>c/o Düsseldorfer "
            "Yacht-Club<br>Rotterdamer Straße 30<br>40474 Düsseldorf</p>\n"
            "<h2>Vertreten durch den Vorstand</h2>\n"
            "<p>Vorsitzender: Peter Weichsel<br>Stellvertretender Vorsitzender: "
            "Markus Westerwalbesloh<br>Schatzmeister: Tom Lukas Voigt</p>\n"
            "<h2>Kontakt</h2>\n"
            "<p>E-Mail: vorstand@deutsche-segelliga.de</p>\n"
            "<h2>Registereintrag</h2>\n"
            "<p>Eingetragen im Vereinsregister.</p>\n"
            "<p>Registergericht: «folgt»<br>Vereinsregisternummer: «folgt»</p>\n"
            "<p>Registergericht und Registernummer sind noch nicht veröffentlicht. "
            "Für einen eingetragenen Verein verlangt § 5 DDG diese Angaben; sie "
            "werden hier ergänzt, sobald sie vorliegen.</p>\n"
            "<blockquote><p><strong>Offene Frage:</strong> Registergericht und "
            "Vereinsregisternummer müssen nachgetragen werden. Sie stehen auch auf "
            "deutsche-segelliga.de bisher als „[folgt]“ und dürfen nicht erfunden "
            "werden.</p></blockquote>\n"
            "<h2>Verantwortlich für den Inhalt nach § 18 Abs. 2 MStV</h2>\n"
            "<p>Peter Weichsel<br>c/o Düsseldorfer Yacht-Club<br>Rotterdamer Straße "
            "30<br>40474 Düsseldorf</p>\n"
            "<h2>Streitbeilegung</h2>\n"
            "<p>Wir sind nicht bereit und nicht verpflichtet, an "
            "Streitbeilegungsverfahren vor einer Verbraucherschlichtungsstelle "
            "teilzunehmen.</p>\n"
            "<p>Die frühere Pflichtangabe zur Plattform der EU-Kommission für "
            "Online-Streitbeilegung entfällt: Diese OS-Plattform wurde im Juli 2025 "
            "eingestellt.</p>\n"
            "<h2>Haftung für Inhalte</h2>\n"
            "<p>Als Diensteanbieter sind wir für eigene Inhalte auf diesen Seiten "
            "nach den allgemeinen Gesetzen verantwortlich. Wir sind nicht "
            "verpflichtet, übermittelte oder gespeicherte fremde Informationen zu "
            "überwachen oder nach Umständen zu forschen, die auf eine rechtswidrige "
            "Tätigkeit hinweisen (§§ 7 bis 10 DDG). Sobald wir von einer konkreten "
            "Rechtsverletzung Kenntnis erlangen, entfernen wir den betroffenen Inhalt "
            "unverzüglich.</p>\n"
            "<p>Ergebnisse, Tabellen und Wettfahrtdaten werden nach bestem Wissen "
            "erfasst. Verbindlich ist allein das Ergebnis, das die Wettfahrtleitung "
            "der jeweiligen Veranstaltung veröffentlicht.</p>\n"
            "<h2>Haftung für Links</h2>\n"
            "<p>Unser Angebot verweist auf externe Seiten, auf deren Inhalte wir "
            "keinen Einfluss haben. Für diese Inhalte ist stets der jeweilige "
            "Anbieter verantwortlich. Zum Zeitpunkt der Verlinkung waren keine "
            "rechtswidrigen Inhalte erkennbar; ohne konkreten Anlass ist eine "
            "dauerhafte inhaltliche Kontrolle nicht zumutbar.</p>\n"
            "<h2>Urheberrecht</h2>\n"
            "<p>Texte, Ergebnislisten und Tabellen, die wir auf diesen Seiten "
            "veröffentlichen, dürfen frei verwendet werden, auch kommerziell, unter "
            "der Lizenz Creative Commons Namensnennung 4.0 International (CC BY 4.0, "
            "https://creativecommons.org/licenses/by/4.0/deed.de) — nennen Sie als "
            "Quelle „Deutsche Segel-Liga e.V.“ und verlinken Sie online auf die "
            "Seite. Das gilt auch für unsere Nachrichten und Pressemitteilungen.</p>\n"
            "<p>Ausgenommen sind Fotos, die Werke der jeweils genannten Fotografinnen "
            "und Fotografen bleiben, sowie Vereinswappen und Logos, die Eigentum "
            "ihrer Vereine sind. Deren Rechte können wir nicht einräumen; fragen Sie "
            "die Rechteinhaber.</p>",
        },
        {
            "role": "privacy",
            "slug": "datenschutz",
            "title": "Datenschutzerklärung",
            "body": "<p><em>Stand: 23. Dezember 2026</em></p>\n"
            "<h2>Geltungsbereich</h2>\n"
            "<p>Diese Erklärung beschreibt, welche personenbezogenen Daten diese "
            "Website und die Werkzeuge dahinter verarbeiten und auf welcher "
            "Grundlage. Betrieben wird die Website vom Deutsche Segel-Liga e.V.</p>\n"
            "<p>Sie wird auf verschiedene Weise genutzt: Besucher lesen öffentliche "
            "Seiten ohne Konto; Seglerinnen, Segler und Vereinsverantwortliche "
            "melden sich an, um Mitglieder, Kader, Profile, Haftungserklärungen, "
            "Abrechnungen und Zahlungen zu pflegen; die Wettfahrtleitung erfasst "
            "Ergebnisse; der Verband besetzt die Jury seiner Veranstaltungen aus "
            "einem Pool von Schiedsrichterinnen und Schiedsrichtern; die Redaktion "
            "veröffentlicht Nachrichten, Pressemitteilungen und Bilder; und ein "
            "Verein kann hier eine eigene Veranstaltung durchführen. Was wir "
            "verarbeiten, hängt davon ab, was davon auf Sie zutrifft.</p>\n"
            "<h2>Verantwortlicher</h2>\n"
            "<p>Deutsche Segel-Liga e.V.<br>c/o Düsseldorfer "
            "Yacht-Club<br>Rotterdamer Straße 30<br>40474 Düsseldorf</p>\n"
            "<p>Vertretungsberechtigt: der Vorstand (siehe Impressum)<br>E-Mail: "
            "vorstand@deutsche-segelliga.de<br>Impressum: "
            "https://www.deutsche-segelliga.de/legal-notice</p>\n"
            "<p>Einen Datenschutzbeauftragten haben wir nicht benannt: Der Verein "
            "ist dazu nicht verpflichtet (Art. 37 DSGVO, § 38 BDSG). Bei jeder Frage "
            "zu Ihren Daten schreiben Sie an den Vorstand unter der oben genannten "
            "Adresse.</p>\n"
            "<h2>Wer verantwortlich ist: Ihr Verein oder der Verband</h2>\n"
            "<p>Für einen Teil der Daten auf dieser Website ist nicht der Verband "
            "verantwortlich, sondern Ihr Verein. Jeder Verein, der hier mit seinen "
            "Mitgliedern arbeitet, nimmt vorher einen Auftragsverarbeitungsvertrag "
            "an (Art. 28 DSGVO): Für diese Daten ist der Verein Verantwortlicher, "
            "und der Deutsche Segel-Liga e.V. verarbeitet sie nur in seinem "
            "Auftrag.</p>\n"
            "<p>Der Verein ist Verantwortlicher für die Verwaltung seiner Mitglieder "
            "(Mitgliedschaften, Einladungen, Beitrittsanfragen, Rollen im Verein), "
            "für Kader, Crews und Aufstellungen, für die Haftungserklärungen, für "
            "die Abrechnungen und Zahlungen des Vereins mit seiner Bankverbindung "
            "und den SEPA-Dateien sowie für seine eigenen Veranstaltungen, die zu "
            "keiner Serie des Verbandes gehören.</p>\n"
            "<p>Der Deutsche Segel-Liga e.V. ist Verantwortlicher für Konten und "
            "Anmeldung, für seine eigenen Wettbewerbe — Meldungen, Ergebnisse, "
            "Tabellen und die öffentliche Teilnahme, auch wenn ein Verein eine "
            "Veranstaltung davon ausrichtet —, für den Schiedsrichter- und Jurypool, "
            "für Abrechnungen, über die er selbst entscheidet, und für das Feedback, "
            "das über die Website geschickt wird.</p>\n"
            "<p>Ihre Rechte zu Daten, für die Ihr Verein verantwortlich ist, richten "
            "Sie an Ihren Verein, bei einer eigenen Veranstaltung an den "
            "ausrichtenden Verein. Erreicht uns ein solches Anliegen, leiten wir es "
            "an den Verein weiter.</p>\n"
            "<h2>Arten der verarbeiteten Daten</h2>\n"
            "<p>Je nachdem, wie Sie die Website nutzen:</p>\n"
            "<ul><li>Kontodaten: E-Mail-Adresse, Anzeigename, ob die Adresse "
            "bestätigt ist, und der Zeitpunkt Ihrer letzten "
            "Anmeldung.</li><li>Anmeldedaten: welches Verfahren Sie nutzen (Google, "
            "Microsoft, Code per E-Mail oder Passwort) und die Kennung des Anbieters "
            "für Sie; Einmalcodes und Passwörter nur als "
            "Hash.</li><li>Personendaten: Vor- und Nachname, Geburtsdatum, optional "
            "E-Mail-Adresse und DSV-Nummer, ob die Profilseite öffentlich ist, und "
            "ein Profilfoto. Ein Verein kann eine Person ohne Konto erfassen — ein "
            "Kind, ein Crewmitglied, das sich nie anmeldet.</li><li>Mitgliedschafts- "
            "und Rollendaten: in welchen Vereinen Sie Mitglied sind und welche Rolle "
            "Sie in Vereinen, Serien und Veranstaltungen haben (etwa Organisation, "
            "Verwaltung, Wettfahrtleitung, Jury, Helfer, Kasse, Redaktion); bei "
            "Eltern die Verknüpfung als Erziehungsberechtigte eines "
            "Kindes.</li><li>Sportliche Daten: Kader- und Aufstellungseinträge, "
            "Bootszuteilungen und Wettfahrtergebnisse je "
            "Team.</li><li>Haftungserklärungen: welche Fassung des Textes bestätigt "
            "wurde, wann, in welcher Sprache, auf welchem Weg, von welchem Konto, "
            "die Browserkennung dieser Bestätigung und bei Minderjährigen der Name "
            "der erziehungsberechtigten Person und der Scan des unterschriebenen "
            "Formulars.</li><li>Geld: Abrechnungen von Auslagen mit Positionen und "
            "Belegen, Name und IBAN des Kontos, auf das ausgezahlt wird, die "
            "Entscheidungen darüber und die Zahlungen; die SEPA-Dateien, mit denen "
            "ein Verein sie anweist; Ihre gespeicherte Bankverbindung (Inhaber, "
            "IBAN, BIC) und die eines Vereins.</li><li>Persönliche Dokumente, die "
            "Sie selbst hochladen: Scheine und Nachweise mit Art, Titel und "
            "Ablaufdatum.</li><li>Jury: ob Sie im Schiedsrichterpool des Verbandes "
            "sind, die Lizenzen, die Sie selbst angeben, und zu jeder Veranstaltung "
            "Anfrage, Antwort und Berufung.</li><li>Redaktionelle Inhalte: Beiträge "
            "mit dem Namen der Autorin oder des Autors, wie angegeben, und Bilder "
            "mit dem Namen der Fotografin oder des Fotografen.</li><li>Feedback, das "
            "Sie über die Website schicken, mit der Seite, von der es kam, Sprache, "
            "Programmversion, Fenstergröße und Browserkennung.</li><li>Technische "
            "Daten: die IP-Adresse, mit der Ihr Gerät die Seite erreicht, Zeitpunkt "
            "und aufgerufene Adresse im Anfrageprotokoll des Servers.</li></ul>\n"
            "<h2>Zwecke der Verarbeitung</h2>\n"
            "<p>Die Zwecke sind die eines Segelligabetriebs und seiner Website:</p>\n"
            "<ul><li>Durchführung des Wettbewerbs: Meldungen, Kader, Aufstellungen, "
            "Pairing-Listen, Ergebnisse und Tabellen.</li><li>Veröffentlichung der "
            "sportlichen Ergebnisse und der Teilnahme sowie von Nachrichten, "
            "Pressemitteilungen und Bildern zu den Regatten.</li><li>Anmeldung und "
            "Zugriffskontrolle, damit nur die Richtigen Daten sehen und ändern "
            "können.</li><li>Dokumentation der Haftungserklärungen als Nachweis, "
            "dass sie erteilt wurden.</li><li>Erstattung von Auslagen: Abrechnungen "
            "entscheiden und an das richtige Konto zahlen.</li><li>Damit die "
            "Organisation eines Vereins oder einer Veranstaltung die Scheine der für "
            "sie Tätigen prüfen kann.</li><li>Die Jury der Veranstaltungen besetzen: "
            "Schiedsrichterinnen und Schiedsrichter anfragen, ihre Antworten sammeln "
            "und sie berufen.</li><li>Feedback zur Website lesen und "
            "beantworten.</li><li>Sicherheit, Fehlersuche und gesetzliche "
            "Aufbewahrungspflichten, wo sie bestehen.</li></ul>\n"
            "<h2>Maßgebliche Rechtsgrundlagen</h2>\n"
            "<p>Wir verarbeiten personenbezogene Daten auf folgenden Grundlagen der "
            "DSGVO:</p>\n"
            "<p>Neben der DSGVO gelten nationale Regelungen, insbesondere das "
            "Bundesdatenschutzgesetz (BDSG) mit eigenen Vorgaben zu Auskunft, "
            "Löschung, Widerspruch, besonderen Datenkategorien und automatisierter "
            "Entscheidungsfindung. Zusätzlich können Landesdatenschutzgesetze zur "
            "Anwendung kommen.</p>\n"
            "<ul><li>Einwilligung, Art. 6 Abs. 1 lit. a DSGVO — wo wir ausdrücklich "
            "danach fragen, insbesondere für das geplante, noch nicht genutzte "
            "Positions-Tracking.</li><li>Vertrag und Mitgliedschaft, Art. 6 Abs. 1 "
            "lit. b DSGVO — Erstattung der Auslagen derer, die für einen Verein oder "
            "eine Veranstaltung tätig sind, und die Mitgliedschaft in einem "
            "Verein.</li><li>Berechtigte Interessen, Art. 6 Abs. 1 lit. f DSGVO — "
            "Betrieb und Absicherung der Seite, Durchführung des Wettbewerbs sowie "
            "Veröffentlichung der sportlichen Ergebnisse und der Teilnahme. Das gilt "
            "auch für Teilnehmende unter 18; ihre Fotos sind ausgenommen und werden "
            "nie öffentlich gezeigt.</li><li>Rechtliche Verpflichtung, Art. 6 Abs. 1 "
            "lit. c DSGVO — soweit handels- oder steuerrechtliche "
            "Aufbewahrungspflichten bestehen.</li></ul>\n"
            "<h2>Sicherheitsmaßnahmen</h2>\n"
            "<p>Wir treffen technische und organisatorische Maßnahmen, die dem "
            "Risiko angemessen sind, und berücksichtigen den Datenschutz schon bei "
            "Auswahl und Bau der Software. Insbesondere:</p>\n"
            "<ul><li>Die Identität kommt von Google, Microsoft, einem per E-Mail "
            "gesendeten Einmalcode oder einem Passwort, das Sie selbst gesetzt "
            "haben. Ein Passwort wird nur als Argon2id-Hash gespeichert — nie lesbar "
            "—, und nach fünf Fehlversuchen wird das Konto für eine wachsende Zeit "
            "gesperrt.</li><li>Einmalcodes werden nur als Argon2-Hash gespeichert, "
            "laufen nach zehn Minuten ab, erlauben fünf Versuche und gelten "
            "einmal.</li><li>Der gesamte Verkehr läuft über HTTPS "
            "(TLS).</li><li>Berechtigungen werden bei jeder einzelnen Anfrage gegen "
            "die Datenbank geprüft; ein Entzug wirkt sofort, nicht erst bei der "
            "nächsten Anmeldung.</li><li>Scans von Haftungserklärungen, Belege und "
            "persönliche Dokumente liegen unter zufälligen Namen, nie unter einer "
            "öffentlichen Adresse, und werden nur über je einen Endpunkt "
            "ausgeliefert, der prüft, wer fragt. Jeder Blick auf einen Scan wird "
            "protokolliert, ebenso jeder Blick auf den Beleg oder das Dokument eines "
            "anderen.</li><li>Profilfotos und die auf der Website gezeigten Bilder "
            "werden neu kodiert; dabei fallen die ursprünglichen Metadaten weg — "
            "auch ein Aufnahmeort, den die Kamera gespeichert hat. Die "
            "Bildbibliothek der Redaktion bewahrt das hochgeladene Original mit "
            "seinen Metadaten privat auf und zeigt es nie.</li><li>Das Profilfoto "
            "einer minderjährigen Person wird überhaupt nicht öffentlich "
            "ausgeliefert (siehe unten).</li></ul>\n"
            "<h2>Empfänger und Auftragsverarbeiter</h2>\n"
            "<p>Wir setzen Dienstleister ein, die Daten in unserem Auftrag "
            "verarbeiten. Sie sind an unsere Weisungen gebunden und dürfen die Daten "
            "nicht für eigene Zwecke nutzen. Die hier hochgeladenen Dateien — Fotos, "
            "Scans, Belege, Dokumente — liegen auf unserem eigenen Server, nicht bei "
            "einem weiteren Anbieter.</p>\n"
            "<p>Über diese Dienstleister hinaus sehen Daten diejenigen, die sie für "
            "ihre Aufgabe brauchen: die Verantwortlichen eines Vereins dessen "
            "Mitglieder, die Organisation eines Vereins oder einer Veranstaltung "
            "deren Teilnehmende, Aufstellungen, den Stand der Haftungserklärungen "
            "und die Scheine der dort Tätigen, eine Kasse die Abrechnungen, über die "
            "sie entscheidet, die Kasse und die Verwaltung eines Vereins dessen "
            "Zahlungsläufe und SEPA-Dateien, die Wettfahrtleitung die Scans einer "
            "Veranstaltung, der Jury-Organisator des Verbandes den "
            "Schiedsrichterpool und die Empfänger des Feedbacks das Feedback.</p>\n"
            "<ul><li>Hetzner Online GmbH, Gunzenhausen — der Server, auf dem "
            "Website, Datenbank und Dateien laufen, in einem Rechenzentrum in "
            "Deutschland; Vertrag zur Auftragsverarbeitung nach Art. 28 DSGVO "
            "geschlossen am 22. Dezember 2026.</li><li>STRATO GmbH, Berlin — "
            "Postfach und SMTP-Server für ausgehende E-Mails; Vertrag zur "
            "Auftragsverarbeitung nach Art. 28 DSGVO geschlossen, zuletzt erneuert "
            "am 24. Juli 2025.</li></ul>\n"
            "<h2>Internationale Datentransfers</h2>\n"
            "<p>Website, Datenbank und Dateien laufen in Deutschland, und unsere "
            "E-Mails gehen über einen deutschen Anbieter hinaus; wir übermitteln "
            "Ihre Daten in kein Land außerhalb der EU oder des EWR.</p>\n"
            "<p>Die einzige Ausnahme ist Ihre eigene Wahl: Die Anmeldung mit Google "
            "oder Microsoft ist eine Verarbeitung durch diesen Anbieter und kann "
            "eine Übermittlung in die USA einschließen (siehe unten).</p>\n"
            "<h2>Speicherdauer und Löschung</h2>\n"
            "<p>Wir löschen personenbezogene Daten, sobald der Zweck ihrer Erhebung "
            "entfällt, sofern keine gesetzliche Pflicht eine längere Aufbewahrung "
            "verlangt — handels- und steuerrechtliche Unterlagen wie ausgezahlte "
            "Abrechnungen sind nach deutschem Recht bis zu zehn Jahre "
            "aufzubewahren.</p>\n"
            "<p>Sie können Ihr Konto jederzeit selbst löschen. Anmeldewege, Rollen, "
            "Passwort, persönliche Dokumente und Bankverbindung gehen mit, ebenso "
            "nie eingereichte Abrechnungen. Ihr Personeneintrag bleibt, vom Konto "
            "gelöst, weil Ergebnisse, Kader und Haftungserklärungen zum sportlichen "
            "Protokoll gehören; eingereichte Abrechnungen behalten für die "
            "Buchhaltung Namen und IBAN, auf die gezahlt wurde. Ein von der "
            "Verwaltung entferntes Konto wird deaktiviert, nicht gelöscht.</p>\n"
            "<p>Automatisch gelöscht werden heute nur die Einmalcodes, das "
            "Anfrageprotokoll und das Änderungsprotokoll. Die Fristen für "
            "Haftungserklärungen und Abrechnungen gelten ebenso; die Löschung nach "
            "ihrem Ablauf nimmt der Verband vor — eine automatische Routine dafür "
            "gibt es noch nicht. Die erste dieser Fristen läuft 2029 ab.</p>\n"
            "<p>Konkret gelten diese Fristen:</p>\n"
            "<ul><li>Einmalcodes für die Anmeldung: 7 Tage nach ihrem Ablauf — "
            "automatisch gelöscht.</li><li>Anfrageprotokoll des Servers (mit "
            "IP-Adresse): 14 Tage — automatisch gelöscht.</li><li>Internes "
            "Änderungsprotokoll: 3 Jahre — automatisch "
            "gelöscht.</li><li>Bestätigungen und Scans von Haftungserklärungen: 3 "
            "Jahre nach Ende der Saison, für die sie gelten — so lange können "
            "Ansprüche daraus geltend gemacht werden (§ 195 "
            "BGB).</li><li>Abrechnungen, ihre Belege, die Zahlungen und die "
            "SEPA-Dateien der Zahlungsläufe: 10 Jahre (§ 147 "
            "AO).</li><li>Hochgeladene Fotos, Beiträge und persönliche Dokumente: "
            "bis sie gelöscht werden — von Ihnen, der Redaktion oder mit Ihrem "
            "Konto.</li><li>Feedback: bis es gelöscht wird, spätestens mit dem "
            "Konto, von dem es kam.</li></ul>\n"
            "<h2>Rechte der betroffenen Personen</h2>\n"
            "<p>Nach Art. 15 bis 21 DSGVO haben Sie das Recht auf:</p>\n"
            "<p>Zur Wahrnehmung genügt eine E-Mail an "
            "vorstand@deutsche-segelliga.de. Außerdem haben Sie das Recht, sich bei "
            "einer Datenschutz-Aufsichtsbehörde zu beschweren, insbesondere in dem "
            "Mitgliedstaat Ihres Aufenthaltsorts, Ihres Arbeitsplatzes oder des "
            "vermuteten Verstoßes.</p>\n"
            "<ul><li>Auskunft — Bestätigung, ob wir Daten über Sie verarbeiten, und "
            "eine Kopie dieser Daten;</li><li>Berichtigung — Korrektur unrichtiger "
            "und Vervollständigung unvollständiger Daten;</li><li>Löschung — "
            "Entfernung Ihrer Daten, soweit keine Aufbewahrungspflicht "
            "entgegensteht;</li><li>Einschränkung der Verarbeitung als Alternative "
            "zur Löschung;</li><li>Datenübertragbarkeit — die von Ihnen "
            "bereitgestellten Daten in einem strukturierten, gängigen, "
            "maschinenlesbaren Format;</li><li>Widerspruch — gegen eine Verarbeitung "
            "auf Grundlage berechtigter Interessen, aus Gründen Ihrer besonderen "
            "Situation;</li><li>Widerruf einer Einwilligung — jederzeit, ohne dass "
            "die Rechtmäßigkeit der Verarbeitung bis zum Widerruf berührt "
            "wird.</li></ul>\n"
            "<h2>Bereitstellung des Onlineangebots</h2>\n"
            "<p>Um die Seiten auszuliefern, wird die IP-Adresse Ihres Geräts "
            "verarbeitet — technisch unvermeidlich, denn ohne sie erreicht Sie keine "
            "Antwort.</p>\n"
            "<p>Das Anfrageprotokoll des Servers verzeichnet zu jeder Anfrage Ihre "
            "IP-Adresse, den Zeitpunkt und die aufgerufene Adresse. Es dient nur der "
            "Fehlersuche und der Sicherheit, wird von niemand anderem gelesen und zu "
            "keinem anderen Zweck ausgewertet. Es gibt keine Webanalyse, keine "
            "Werbung, kein Tracking-Pixel und keine Profilbildung über Besucher auf "
            "dieser Website.</p>\n"
            "<p>Das Protokoll wird nach 14 Tagen automatisch gelöscht.</p>\n"
            "<h2>Lokaler Speicher statt Cookies</h2>\n"
            "<p>Diese Seite setzt keine Cookies. Sie speichert genau zwei Werte im "
            "lokalen Speicher Ihres Browsers:</p>\n"
            "<p>Beide sind für von Ihnen gewünschte Funktionen unbedingt "
            "erforderlich; ein Einwilligungsbanner ist deshalb nach § 25 Abs. 2 "
            "TDDDG nicht nötig. Keiner der Werte wird an Dritte weitergegeben oder "
            "dazu genutzt, Sie über Websites hinweg wiederzuerkennen. Ist keine "
            "Sprache gespeichert, entscheidet die Spracheinstellung Ihres "
            "Browsers.</p>\n"
            "<ul><li>Ihr Zugangstoken, damit Sie angemeldet bleiben — es wird beim "
            "Abmelden entfernt;</li><li>die von Ihnen gewählte Sprache der "
            "Oberfläche.</li></ul>\n"
            "<h2>Konto und Anmeldung</h2>\n"
            "<p>Ein Konto enthält Ihre E-Mail-Adresse (kleingeschrieben "
            "gespeichert), Ihren Anzeigenamen, ob die Adresse bestätigt ist, und den "
            "Zeitpunkt Ihrer letzten Anmeldung. Zu jedem Konto gehört genau ein "
            "Personeneintrag; Ihre Vereine und Rollen hängen an ihm, nicht am "
            "Konto.</p>\n"
            "<p>Melden Sie sich mit einem Code per E-Mail an, speichern wir die "
            "Adresse, einen Hash des Codes, seinen Ablauf, die Zahl der Versuche und "
            "ob er verwendet wurde. Setzen Sie ein Passwort, speichern wir seinen "
            "Argon2id-Hash, wann es zuletzt geändert wurde, die Zahl der "
            "Fehlversuche und eine daraus folgende Sperre; Setzen, Ändern und "
            "Entfernen werden ohne das Passwort protokolliert. Nach erfolgreicher "
            "Anmeldung hält Ihr Browser ein Zugangstoken, das zwölf Stunden gilt; "
            "auf unseren Servern wird es nicht gespeichert.</p>\n"
            "<p>Verwendete und abgelaufene Einmalcode-Einträge werden 7 Tage nach "
            "ihrem Ablauf automatisch gelöscht.</p>\n"
            "<h2>Anmeldung über Google oder Microsoft</h2>\n"
            "<p>Wählen Sie diesen Weg, melden Sie sich bei Google oder Microsoft an, "
            "und wir erhalten von dort ein Identitätstoken, das wir prüfen. Aus "
            "diesem Token lesen und speichern wir nur drei Angaben: Ihre "
            "E-Mail-Adresse, die dauerhafte Kennung des Anbieters für Sie und Ihren "
            "Namen.</p>\n"
            "<p>Zur Prüfung der Signatur ruft unser Server die öffentlichen "
            "Schlüssel des Anbieters ab; Daten über Sie übermitteln wir dabei nicht. "
            "Ihre Nutzung des Anmeldedienstes ist gleichwohl eine Verarbeitung durch "
            "diesen Anbieter nach dessen eigener Datenschutzerklärung und kann eine "
            "Übermittlung in die USA umfassen. Wer das vermeiden möchte, nutzt "
            "stattdessen den Code per E-Mail — er führt zum selben Konto.</p>\n"
            "<h2>Vereinsmitgliedschaft und Rollen</h2>\n"
            "<p>Die Mitgliedschaft in einem Verein ist ein Eintrag, den die "
            "Vereinsverwaltung schreibt: der betroffene Verein, dass Sie Mitglied "
            "sind, und wann der Eintrag geschrieben wurde. Verantwortlich dafür ist "
            "Ihr Verein (siehe oben). Sie können den Eintrag jederzeit selbst "
            "beenden. Jeder Eintrag und jede Löschung wird mit handelndem Konto und "
            "Zeitpunkt protokolliert.</p>\n"
            "<p>Ihre E-Mail-Adresse sehen die Vereinsverwaltung und die "
            "Geschäftsstelle, nicht die übrigen Mitglieder. Mitglieder desselben "
            "Vereins sehen Ihren Anzeigenamen und ob Sie eine Verwaltungsrolle "
            "haben.</p>\n"
            "<h2>Seglerprofile, Veröffentlichung und Ergebnisse</h2>\n"
            "<p>Ein Seglerdatensatz enthält Vor- und Nachnamen, das Geburtsdatum, "
            "optional eine E-Mail-Adresse, die das Profil mit einem Konto verbindet, "
            "und eine Verbandsnummer, sofern erfasst.</p>\n"
            "<p>Öffentlich — also ohne jede Anmeldung — werden nur Name und Rolle "
            "gezeigt, dazu der Verein, die Kader und die Acts, an denen eine Person "
            "teilgenommen hat. E-Mail-Adresse, Geburtsdatum und Verbandsnummer "
            "werden nie veröffentlicht.</p>\n"
            "<p>Tabellen und Ergebnisse werden je Team erfasst, nicht je Person. "
            "Namen werden über Kader- und Aufstellungslisten Teil des öffentlichen "
            "Bestands.</p>\n"
            "<p>Rechtsgrundlage ist unser berechtigtes Interesse (Art. 6 Abs. 1 lit. "
            "f DSGVO), auch für Teilnehmende unter 18: Ergebnisse und Aufstellungen "
            "eines öffentlichen Wettbewerbs nennen, wer gesegelt ist. Sie können dem "
            "nach Art. 21 DSGVO widersprechen — eine E-Mail an "
            "vorstand@deutsche-segelliga.de genügt; wir prüfen dann im Einzelfall, "
            "ob Ihr Name nur noch als Text ohne Profilseite oder gar nicht mehr "
            "erscheint.</p>\n"
            "<h2>Profilfotos und Schutz Minderjähriger</h2>\n"
            "<p>Ein Foto kann nur die Seglerin oder der Segler selbst hochladen, aus "
            "dem eigenen bestätigten Konto, und jederzeit wieder löschen. Es wird "
            "verkleinert, quadratisch zugeschnitten und neu kodiert; dabei fallen "
            "die ursprünglichen Metadaten weg — auch ein Aufnahmeort, den die Kamera "
            "gespeichert hat.</p>\n"
            "<p>Das Foto eines Erwachsenen ist öffentlich sichtbar, sofern die "
            "Person ihre Profilseite nicht abgeschaltet hat. Das Foto einer "
            "minderjährigen Person nicht: Es wird nur ihr selbst, der Verwaltung und "
            "der Organisation der Vereine ausgeliefert, in denen sie Mitglied ist. "
            "Alle anderen werden abgewiesen, auch angemeldete Fremde.</p>\n"
            "<p>Das Alter ergibt sich aus dem Geburtsdatum im Eintrag, mit 18 als "
            "Grenze. Ohne Geburtsdatum wird ein Foto wie das einer minderjährigen "
            "Person geschützt.</p>\n"
            "<h2>Haftungserklärungen</h2>\n"
            "<p>Wird eine Haftungserklärung für eine Serie oder eine Veranstaltung "
            "bestätigt, bewahren wir die Bestätigung als Nachweis auf. Sie wird "
            "nachträglich nicht verändert; eine korrigierte Erklärung ist eine neue "
            "Bestätigung. Sie enthält:</p>\n"
            "<p>Minderjährige können eine Haftungserklärung nicht selbst bestätigen. "
            "Entweder unterschreibt eine erziehungsberechtigte Person das gedruckte "
            "Formular und der Scan wird hochgeladen, oder ein Elternteil, den der "
            "Verein des Kindes als erziehungsberechtigt verknüpft hat, nimmt online "
            "aus dem eigenen Konto an. Eine IP-Adresse wird mit einer Bestätigung "
            "nicht gespeichert.</p>\n"
            "<p>Einen Scan sehen nur die Seglerin oder der Segler selbst, die "
            "Organisation ihrer Vereine, Organisation und Wettfahrtleitung der "
            "Veranstaltung und die Verwaltung — und jeder einzelne Blick darauf wird "
            "protokolliert.</p>\n"
            "<p>Bestätigungen und Scans werden 3 Jahre nach Ende der Saison, für die "
            "sie gelten, gelöscht — so lange können Ansprüche aus der Veranstaltung "
            "geltend gemacht werden. Die Löschung nimmt der Verband vor; automatisch "
            "geschieht sie noch nicht (siehe „Speicherdauer und Löschung“).</p>\n"
            "<ul><li>welche Person und welche genaue Fassung des Textes;</li><li>der "
            "Zeitpunkt der Bestätigung und die Sprache, in der der Text gezeigt "
            "wurde;</li><li>ob online, von einer erziehungsberechtigten Person "
            "online oder von ihr auf Papier bestätigt wurde;</li><li>welches Konto "
            "sie erfasst hat, und die Browserkennung, mit der sie abgegeben "
            "wurde;</li><li>bei Minderjährigen: der Name der erziehungsberechtigten "
            "Person und bei einem Papierformular der Scan.</li></ul>\n"
            "<h2>Abrechnungen und Bankverbindung</h2>\n"
            "<p>Wer bei einer Veranstaltung tätig oder Mitglied eines Vereins ist, "
            "kann seine Auslagen abrechnen. Eine Abrechnung enthält ihre Positionen "
            "(Fahrt, Unterkunft, sonstige Kosten), die dazu hochgeladenen Belege und "
            "die Entscheidung mit Datum und Vermerk. Beim Einreichen werden Name und "
            "IBAN Ihrer gespeicherten Bankverbindung in die Abrechnung übernommen, "
            "damit eine spätere Änderung eine schon entschiedene Abrechnung nicht "
            "verändert.</p>\n"
            "<p>Ihre gespeicherte Bankverbindung lesen nur Sie. Eine Abrechnung, "
            "ihre Belege und die IBAN darauf sehen Sie und diejenigen, die über sie "
            "entscheiden — Organisation oder Kasse der Veranstaltung oder die Kasse "
            "des Vereins; der Blick auf den Beleg eines anderen wird protokolliert. "
            "Wir melden uns nie bei einer Bank an.</p>\n"
            "<p>Die Zahlung geht als SEPA-Datei an die Bank, die die Kasse im "
            "Online-Banking des Vereins hochlädt. Die Datei wird mit dem "
            "Zahlungslauf gespeichert, damit ein erneutes Herunterladen genau die "
            "Datei ergibt, die die Bank erhalten hat. Sie enthält Namen, IBAN und "
            "Beträge der Zahlungsempfänger und die Bankverbindung des Vereins, ist "
            "nur für die Kasse und die Verwaltung des Vereins abrufbar und wird wie "
            "die Zahlung aufbewahrt: 10 Jahre (§ 147 AO).</p>\n"
            "<h2>Persönliche Dokumente</h2>\n"
            "<p>Sie können Ihre Scheine und Nachweise hochladen — "
            "Sportbootführerscheine, Funkzeugnis, Erste Hilfe, Schiedsrichter- oder "
            "Wettfahrtleiterlizenz — mit Ablaufdatum, damit Sie sie nicht für jede "
            "Veranstaltung neu schicken müssen.</p>\n"
            "<p>Sie sehen Sie selbst, die Organisation der Vereine, in denen Sie "
            "Mitglied sind, und die Organisation der Veranstaltungen, bei denen Sie "
            "tätig sind. Jeder Blick durch jemand anderen als Sie wird "
            "protokolliert. Ein abgelaufenes Dokument wird gekennzeichnet, nicht "
            "gelöscht.</p>\n"
            "<h2>Schiedsrichter- und Jurypool</h2>\n"
            "<p>Der Verband besetzt die Jury seiner Veranstaltungen aus einem Pool "
            "von Schiedsrichterinnen und Schiedsrichtern. Verantwortlicher dafür ist "
            "der Deutsche Segel-Liga e.V. In den Pool nimmt Sie der Jury-Organisator "
            "des Verbandes auf, und er kann Sie wieder herausnehmen.</p>\n"
            "<p>Verarbeitet wird, dass Sie im Pool sind; die Lizenzen, die Sie "
            "selbst angeben (Umpire, nationaler oder regionaler Schiedsrichter) — "
            "niemand prüft sie; und zu jeder Veranstaltung, für die Sie angefragt "
            "werden, wann gefragt wurde, Ihre Antwort und wann Sie geantwortet "
            "haben, und ob und wann Sie berufen wurden. Der Hinweis in einer Anfrage "
            "und Mitteilungen des Jury-Organisators gehen nur per E-Mail an Sie und "
            "werden nicht gespeichert.</p>\n"
            "<p>Zweck ist, jede Veranstaltung mit einer Jury zu besetzen. "
            "Rechtsgrundlage ist unser berechtigtes Interesse an einem geordneten "
            "Wettbewerb (Art. 6 Abs. 1 lit. f DSGVO); sobald Sie berufen sind, Ihre "
            "Tätigkeit für die Veranstaltung (Art. 6 Abs. 1 lit. b DSGVO).</p>\n"
            "<p>Den Pool mit Name, E-Mail-Adresse, Lizenzen und dem Stand jeder "
            "Anfrage sieht nur der Jury-Organisator des Verbandes; Sie sehen Ihre "
            "eigenen Anfragen. Mit der Berufung sind Sie Jury der Veranstaltung: Sie "
            "erscheint in Ihrem Bereich, Sie können dort Auslagen abrechnen, und die "
            "Kasse des ausrichtenden Vereins entscheidet darüber.</p>\n"
            "<p>Nimmt der Jury-Organisator Sie aus dem Pool, werden Ihre offenen "
            "Anfragen gelöscht; eine Berufung bleibt Teil der Veranstaltung. Ihre "
            "Lizenzangaben können Sie, solange Sie im Pool sind, selbst ändern und "
            "entfernen. Im Übrigen bleiben Angaben, Antworten und Berufungen "
            "gespeichert; eine Löschfrist ist dafür noch nicht festgelegt, und eine "
            "automatische Löschung gibt es nicht. Einen Löschwunsch richten Sie an "
            "vorstand@deutsche-segelliga.de.</p>\n"
            "<h2>E-Mails, die wir versenden</h2>\n"
            "<p>Die Website sendet E-Mails nur, wenn etwas Sie unmittelbar betrifft. "
            "Es gibt keinen Newsletter und keine Werbung. Jede E-Mail sagt, warum "
            "sie kam und an wen Sie sich wenden können.</p>\n"
            "<p>E-Mails gehen über den SMTP-Server unseres Postfachanbieters hinaus. "
            "Die Empfängeradresse steht im Betriebsprotokoll, solange dieses "
            "aufbewahrt wird. Wir senden:</p>\n"
            "<ul><li>Anmeldecodes, wenn Sie selbst einen anfordern;</li><li>die "
            "Einladung eines Vereins zu einem Konto, die die Vereinsverwaltung an "
            "die Adresse eines künftigen Mitglieds schickt;</li><li>an "
            "Schiedsrichterinnen und Schiedsrichter im Pool: Jury-Anfragen, "
            "Mitteilungen des Jury-Organisators und die Nachricht über die Berufung "
            "in die Jury einer Veranstaltung;</li><li>an die Empfänger des Feedbacks "
            "im Verband: jedes neue Feedback, mit Name und E-Mail-Adresse des "
            "Absenders, der Seite, von der es kam, Sprache, Programmversion, "
            "Fenstergröße und Browserkennung.</li></ul>\n"
            "<h2>Protokolldaten und internes Änderungsprotokoll</h2>\n"
            "<p>Das Anfrageprotokoll des Servers verzeichnet IP-Adresse, Zeitpunkt "
            "und Adresse jeder Anfrage (siehe „Bereitstellung der Website“); das "
            "Betriebsprotokoll die Empfängeradresse jeder gesendeten E-Mail.</p>\n"
            "<p>Änderungen — etwa an Mitgliedschaften, Rollen, Haftungserklärungen, "
            "Abrechnungen und Zahlungen — und jeder Blick auf einen Scan oder auf "
            "den Beleg oder das Dokument eines anderen werden mit der E-Mail-Adresse "
            "des handelnden Kontos in ein internes Änderungsprotokoll geschrieben, "
            "damit sie sich nachvollziehen lassen. Es speichert keine "
            "IP-Adresse.</p>\n"
            "<p>Einträge des Änderungsprotokolls werden nach 3 Jahren automatisch "
            "gelöscht; das Betriebsprotokoll mit dem Anfrageprotokoll nach 14 "
            "Tagen.</p>\n"
            "<h2>Geplant: Positionsdaten von Teilnehmer-Telefonen</h2>\n"
            "<p>Geplant ist eine Live-Verfolgung der Boote über die Telefone der "
            "Teilnehmenden. Sie ist nicht gebaut: Heute werden keine Positionsdaten "
            "erhoben, gespeichert oder übermittelt.</p>\n"
            "<p>Wird sie gebaut, verarbeitet sie während einer Wettfahrt eine "
            "Gerätekennung, einen Zeitstempel, Breite und Länge, Geschwindigkeit und "
            "Kurs und übergibt diese an das für die Liga genutzte Zeitnahme- und "
            "Analysesystem. Positionsdaten sind Bewegungsdaten und können erheblich "
            "mehr zeigen als eine Regattaspur — sie werden deshalb auf Ihrer "
            "ausdrücklichen, je Veranstaltung erteilten und widerruflichen "
            "Einwilligung beruhen und niemals stillschweigend eingeschaltet.</p>\n"
            "<blockquote><p><strong>Offene Frage:</strong> Das Löschkonzept für "
            "Positionsdaten, der genaue Wortlaut der Einwilligung im Tracker und die "
            "Frage, wie lange Spuren für Wiederholungen aufbewahrt werden dürfen, "
            "sind offen. Das muss geklärt sein, bevor die Funktion eingeschaltet "
            "wird; diese Erklärung ist keine Freigabe dafür. Vor dem Einschalten ist "
            "eine Datenschutz-Folgenabschätzung (Art. 35 DSGVO) fällig — und mit ihr "
            "nach § 38 Abs. 1 BDSG ein Datenschutzbeauftragter.</p></blockquote>\n"
            "<h2>Importe, Exporte und redaktionelle Inhalte</h2>\n"
            "<p>Ergebnisse, Vereine und Teams werden aus der Wertung der Liga und "
            "aus Manage2Sail übernommen. Diese Importe enthalten Vereine, Teamnamen, "
            "Segelnummern und Ergebnisse — keine Namen von Seglerinnen und Seglern. "
            "Das Schwarze Brett verlinkt die Dokumente, die Manage2Sail "
            "veröffentlicht; wir kopieren sie nicht.</p>\n"
            "<p>Die Redaktion veröffentlicht Nachrichten, Pressemitteilungen und "
            "Bilder. Ein Beitrag nennt seine Autorin oder seinen Autor, wie "
            "angegeben; ein Bild seine Fotografin oder seinen Fotografen. Fotografen "
            "können Bilder ohne Konto über einen Upload-Link liefern; wir speichern "
            "nur den Namen, unter dem sie veröffentlicht werden. Wer ein Foto einer "
            "erkennbaren Person veröffentlicht, muss sicherstellen, dass die nötige "
            "Einwilligung vorliegt.</p>\n"
            "<blockquote><p><strong>Offene Frage:</strong> Ein Weg, ein Foto oder "
            "einen Beitrag entfernen zu lassen, gegen den jemand Einwände hat, ist "
            "noch festzulegen. Die Übergabe von Ergebnissen an ein externes "
            "Zeitnahme- und Analysesystem ist geplant und nicht "
            "aktiv.</p></blockquote>\n"
            "<h2>Änderung und Aktualisierung</h2>\n"
            "<p>Wir passen diese Erklärung an, wenn sich die Website ändert. Solange "
            "neue Funktionen hinzukommen — insbesondere die Positionsverfolgung —, "
            "wird sie sich weiter ändern; das Datum oben zeigt, welche Fassung Sie "
            "lesen.</p>\n"
            "<h2>Begriffsdefinitionen</h2>\n"
            "<p>Kurz und ohne juristische Feinheiten:</p>\n"
            "<ul><li>Personenbezogene Daten — alle Angaben zu einer "
            "identifizierbaren Person: ein Name, eine E-Mail-Adresse oder eine "
            "Position auf dem Wasser gleichermaßen.</li><li>Verarbeitung — alles, "
            "was mit solchen Daten geschieht: erheben, speichern, anzeigen, "
            "übermitteln, löschen.</li><li>Verantwortlicher — wer entscheidet, warum "
            "und wie Daten verarbeitet werden; hier die Deutsche Segel-Liga e.V. "
            "oder, für die Daten seiner Mitglieder, Ihr Verein (siehe "
            "oben).</li><li>Auftragsverarbeiter — wer Daten nach Weisung des "
            "Verantwortlichen verarbeitet: der Verband für die Daten eines Vereins, "
            "der Hosting- oder Mailanbieter für den Verband.</li><li>Betroffene "
            "Person — die Person, um deren Daten es geht; Sie.</li></ul>",
        },
    ],
}


def upgrade() -> None:
    pages = op.create_table(
        "site_page",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("title", sa.String(length=200, collation="und-x-icu"), nullable=False),
        sa.Column("preview", sa.String(length=600), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("media_id", sa.Integer(), nullable=True),
        sa.Column("position", sa.Integer(), server_default="0", nullable=False),
        sa.Column("parent_id", sa.Integer(), nullable=True),
        sa.Column("published", sa.Boolean(), server_default="0", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["media_id"],
            ["media_item.id"],
            name=op.f("fk_site_page_media_id_media_item"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["site_page.id"],
            name=op.f("fk_site_page_parent_id_site_page"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_site_page")),
    )
    op.create_index(op.f("ix_site_page_slug"), "site_page", ["slug"], unique=True)
    op.create_index(op.f("ix_site_page_parent_id"), "site_page", ["parent_id"], unique=False)
    settings = op.create_table(
        "site_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("short_name", sa.String(length=80), nullable=False),
        sa.Column("logo_url", sa.String(length=500), nullable=True),
        sa.Column("accent", sa.String(length=7), nullable=True),
        sa.Column("contact_email", sa.String(length=254), nullable=True),
        sa.Column("press_email", sa.String(length=254), nullable=True),
        sa.Column("address", sa.String(length=500), nullable=True),
        sa.Column("legal_notice_page_id", sa.Integer(), nullable=True),
        sa.Column("privacy_page_id", sa.Integer(), nullable=True),
        sa.Column("club_id", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("id = 1", name=op.f("ck_site_settings_one_row")),
        sa.ForeignKeyConstraint(
            ["club_id"],
            ["club.id"],
            name=op.f("fk_site_settings_club_id_club"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["legal_notice_page_id"],
            ["site_page.id"],
            name=op.f("fk_site_settings_legal_notice_page_id_site_page"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["privacy_page_id"],
            ["site_page.id"],
            name=op.f("fk_site_settings_privacy_page_id_site_page"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_site_settings")),
    )

    # The association's installation: it has leagues. A fresh database has none yet.
    bind = op.get_bind()
    if not bind.execute(sa.text("SELECT EXISTS (SELECT 1 FROM league)")).scalar():
        return
    values = {k: v for k, v in ASSOCIATION.items() if k != "pages"}
    for page in ASSOCIATION["pages"]:
        page_id = bind.execute(
            pages.insert()
            .values(slug=page["slug"], title=page["title"], body=page["body"], published=True)
            .returning(pages.c.id)
        ).scalar_one()
        values[f"{page['role']}_page_id"] = page_id
    op.execute(settings.insert().values(id=1, club_id=None, **values))


def downgrade() -> None:
    op.drop_table("site_settings")
    op.drop_index(op.f("ix_site_page_parent_id"), table_name="site_page")
    op.drop_index(op.f("ix_site_page_slug"), table_name="site_page")
    op.drop_table("site_page")
