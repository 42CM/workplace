<img src="web/bilder/workplace-logo.svg" alt="work/place" width="240">

# work/place

[English](README.md) · **Deutsch**

Eine Desktop-App für Windows und macOS (Vorschau), die deinen Obsidian-Vault und deinen Kalender liest und mit Claude Termine vorbereitet, Diktate einsortiert und Dokumente erstellt.

**Mehr auf der Website: [www.workplace-app.de](https://www.workplace-app.de/)**

- [Alle Funktionen](https://www.workplace-app.de/funktionen.html) mit Bildern und Erklärungen
- [Filme](https://www.workplace-app.de/#filme): ein Tag mit work/place und die Funktionen erklärt (Text im Bild, ohne Ton)
- [Vollständiges Handbuch](https://www.workplace-app.de/handbuch/index.html), auch mit jeder Einstellung
- [Download](https://www.workplace-app.de/download.html)

![Projektseite mit Beispieldaten](website/bilder/de/wp.jpg)

*Alle Bilder zeigen einen Beispiel-Vault mit erfundenen Namen.*

## Der Gedanke

work/place ist entstanden, um ein Second Brain aus Markdown-Dateien sichtbar zu machen und darin zu arbeiten. Notizen, Termine, Menschen, Aufgaben und Dokumente eines Projekts stehen zusammen. Gearbeitet wird am Inhalt, Dokumente und Präsentationen sind Ergebnisse daraus. Wer schon einen Obsidian-Vault führt, kann ihn direkt verwenden.

- **Für wen:** Menschen mit vielen Terminen, Kunden und Projekten, die ihre Notizen in Markdown führen.
- **Grundlage:** ein gewöhnlicher Ordner mit Markdown-Dateien. Obsidian ist nicht vorausgesetzt, beide Programme arbeiten nebeneinander mit demselben Ordner.
- **KI:** Claude von Anthropic über Claude Code, mit deinem eigenen bezahlten Konto. Termine, Aufgaben, Notizen und Diktat funktionieren auch ohne KI.
- **Lizenz:** EUPL-1.2, kostenlos, ohne Support.

## Was work/place kann

- **Termine vorbereiten:** Ziel, Personen, offene Punkte und das letzte Gespräch liegen vor dem Termin bereit. Ein kleines Fenster (Spickzettel) zeigt sie während des Gesprächs.
- **Einsprechen:** Ein Knopf für alles, die Spracherkennung läuft auf deinem Rechner. Claude macht daraus Aufgaben, Termine, Notizen und Aufträge für Dokumente beim passenden Projekt. Gespeichert wird, was du bestätigst.
- **Gespräche aufnehmen:** Mit Zustimmung aller Beteiligten entsteht auf deinem Rechner ein Transkript mit getrennten Stimmen. Claude fasst zusammen und schlägt Aufgaben, Termine und Notizen vor, gespeichert wird nur, was du übernimmst. Auf Wunsch bleibt ein Gespräch ganz ohne KI.
- **Aufgaben und Zusagen:** die offenen Punkte aller Projekte auf einer Seite. Haken aus Obsidian, vom Handy und aus der App werden abgeglichen.
- **Projekte:** Lage, offene Punkte, Dokumente, Termine und Personen eines Projekts auf einer Seite. Dazu Planung mit Arbeitspaketen, Board, Team und Auswertung.
- **Controlling:** Angebote, Auftragsbestand, Umsatz, offene Rechnungen und Auslastung aller Projekte, dazu alle Angebote und Rechnungen nach Jahr und Kunde.
- **Dokumente:** Texte und Präsentationen aus deinen Notizen und Vorlagen. Änderungen sagst du an, vorher legt work/place eine Kopie an.
- **Kontakte:** letzter Kontakt, offene Zusagen und nächster Termin je Kunde, mit Hinweis, wenn es lange still war. Vorhandene Adressbücher aus iPhone und Outlook übernimmst du per Datei. Ein Adressbuch in der Nextcloud gleicht work/place auf Wunsch stündlich ab, nur lesend.
- **Radar:** News, Veranstaltungen und Ausschreibungen aus deinen eigenen Quellen.
- **Zeitreise und Arbeitsbilanz:** durch die vergangenen Wochen fliegen, ein Projekt als Weg ansehen, wichtige Momente als Bilder wiederfinden und weiterdenken, das eigene Jahr als Jump-and-Run spielen, sehen, wohin die Arbeit gegangen ist.
- **Handy:** eine Web-App auf deinem eigenen Webspace, Ende-zu-Ende verschlüsselt.

| Spickzettel | Editor |
|---|---|
| ![Spickzettel](website/bilder/de/spick.jpg) | ![Editor](website/bilder/de/dokfenster.jpg) |

Was automatisch läuft, wann und aus welcher Quelle, steht in [docs/automatik.md](docs/automatik.md). Vorschläge speichert work/place erst nach deiner Zustimmung.

## Welche Daten deinen Rechner verlassen

- Notizen, Datenbank und Einstellungen liegen auf deinem Rechner. Es gibt kein Konto und keinen Server von work/place und keine Nutzungsstatistik.
- **Bei KI-Aufträgen gehen Inhalte an Anthropic in den USA.** Dazu gehören der Auftrag und die Notizen, die Claude dafür liest, auch personenbezogene Angaben. Das gilt auch für automatische Routinen, die sich einzeln abschalten lassen. Was Anthropic mit den Daten tun darf, regeln dein Vertrag und deine Kontoeinstellungen.
- Weitere Verbindungen richtest du selbst ein: Kalender-Link, News-Quellen, verbundene Social-Media-Kanäle, Handy-App. Für Ortsnamen von Organisationen fragt work/place OpenStreetMap ab. Ab Werk fragt es einmal am Tag GitHub nach der neuesten Version (einstellbar oder abschaltbar unter Einstellungen › Über & Update). Beim ersten Diktat lädt es einmalig ein Sprachmodell, beim ersten aufgenommenen Gespräch die Teile für die Trennung der Stimmen (von PyPI und GitHub).

## Sprache

Die Oberfläche gibt es auf Deutsch und Englisch. Die Sprache wählst du im Einrichtungsassistenten oder unter Einstellungen › Darstellung; „Automatisch“ folgt der Sprache des Systems. Notizen, Ordnernamen und Vorlagen im Vault bleiben, wie sie sind.

## Was du brauchst

- **Windows 10 oder 11**, oder **macOS 12 (Monterey) und neuer** (Mac-Version als Vorschau, siehe [Auf dem Mac](#auf-dem-mac-vorschau))
- **Python 3.10 bis 3.13.** Fehlt es, bietet die Installation an, Python 3.12 mit `winget` zu installieren.
- **Ein Ordner für deine Notizen** (Vault). Ein vorhandener Obsidian-Vault passt, Obsidian selbst ist nicht nötig. Der Einrichtungsassistent baut die nötigen Ordner.
- **Claude von Anthropic mit einem bezahlten Abo** (Pro, Max, Team oder Enterprise) oder einem Console-Konto mit Guthaben, für Vorbereitungen, Briefings und Dokumente. Das kostenlose Claude-Konto reicht nicht. work/place nutzt dafür das Programm Claude Code; der Einrichtungsassistent installiert es mit einem Klick (ohne Administratorrechte), danach meldest du dich einmal im Browser an. Die Claude-App für den Schreibtisch ist nicht nötig. Ohne KI zeigt work/place trotzdem Termine, Aufgaben und Notizen.
- **Andere KI-Anbieter** (zum Beispiel ChatGPT) sind derzeit nicht eingebaut. work/place ruft den Befehl `claude` auf. Wer einen anderen Anbieter anbinden möchte: Beiträge über GitHub sind willkommen.
- **Optional ein Kalender-Link:** ein veröffentlichter Outlook-Kalender oder ein ICS-Link.
- Rund 1 GB freier Platz (die Spracherkennung für Diktate lädt beim ersten Diktat ein Modell von etwa 500 MB).

## Installieren

1. Die [neueste Version herunterladen](https://github.com/42cm/workplace/releases/latest/download/workplace-main.zip) und die ZIP-Datei entpacken, zum Beispiel nach `Dokumente\Workplace`.
2. Im entpackten Ordner **`Installieren.cmd`** doppelklicken. Windows fragt eventuell nach, ob die Datei ausgeführt werden darf.
3. Ein Installationsfenster öffnet sich. Es sucht Python, richtet eine eigene Umgebung ein, legt Verknüpfungen an (Startmenü, Desktop, auf Wunsch Autostart) und startet die App. Beim ersten Mal dauert das einige Minuten.
4. Beim ersten Start öffnet sich der **Einrichtungsassistent**:
   - Zuerst wählst du die Sprache (Deutsch, Englisch oder wie Windows). Dieser erste Schritt steht in beiden Sprachen da, alles Weitere in der gewählten.
   - Du entscheidest, ob du erst ein **Beispiel** ansiehst oder gleich mit eigenen Notizen beginnst. Das Beispiel ist ein erfundenes Beratungshaus in einem eigenen Ordner; ein Rundgang mit acht Stationen zeigt die wichtigsten Seiten. KI, Kalender und eigene Notizen sind dafür nicht nötig.
   - Für die eigenen Notizen findet er die Vaults auf deinem Rechner, du wählst einen aus oder legst einen neuen Ordner an.
   - Er erkennt Daily Notes, Projekte, Inbox und Cockpit-Ordner oder legt fehlende Ordner und Vorlagen an. Bestehende Dateien überschreibt er nie.
   - Auf Wunsch legt er eine Grund-`CLAUDE.md` in deinen Vault (Regeln für die KI).
   - Schritt „KI verbinden“: Fehlt Claude Code, installiert ein Knopf es aus der offiziellen Quelle. „Jetzt anmelden“ öffnet den Browser für die Anmeldung mit deinem Claude-Konto. work/place erkennt beides von selbst und macht einen kurzen Testlauf. Dasselbe steht jederzeit unter **Einstellungen › KI & Aufnahme**.
   - Enthält dein Ordner schon Notizen zu Kunden, Projekten und Personen, liest er sie auf Wunsch einmal und schlägt Einträge für die Datenbank vor, jeweils mit Quelle. Er legt vorher eine Sicherung an und übernimmt nur, was du bestätigst.
   - Danach geht es durch Profil, Darstellung, Energie & Rhythmus, Kalender, News & Events und Sicherung. Für den Kalender-Link gibt es eine Anleitung zu Outlook, Google, Apple und Nextcloud.
   - Zum Schluss folgt ein Überblick über Vorbereitung, Routinen, Erinnerungen und Spickzettel. Außer dem Notizordner kannst du jeden Schritt überspringen.

Den Assistenten kannst du später unter **Einstellungen › Über & Update** neu starten.

Du arbeitest mit einem KI-Assistenten auf der Kommandozeile? Dann kannst du ihn auch bitten, das Repository zu holen und `Installieren.cmd` auszuführen. Nur die Frage nach Python und den Zugriff auf das Repository bestätigst du selbst.

## Auf dem Mac (Vorschau)

Die Mac-Version nutzt denselben Programmcode wie Windows. Die Hülle (`app_mac.py`) bringt Hauptfenster, Spickzettel, Symbol in der Menüleiste, Tastenkürzel und Mitteilungen auf den Mac. Sie wird bei jeder Änderung automatisch auf einem Mac von GitHub installiert und gestartet, im Alltag aber noch wenig erprobt.

1. **Python 3.10 bis 3.13** installieren, falls nicht vorhanden: von [python.org](https://www.python.org/downloads/macos/) oder mit `brew install python@3.12`.
2. Die [neueste Version herunterladen](https://github.com/42cm/workplace/releases/latest/download/workplace-main.zip) und entpacken.
3. Im entpackten Ordner **`Installieren (Mac).command`** per Rechtsklick › Öffnen starten. Oder im Terminal im Ordner: `sh install.sh`.
4. Das Skript richtet eine eigene Umgebung ein, baut **Workplace.app** in `~/Applications`, schaltet den Autostart ein und startet die App. work/place ins Dock ziehen, wenn du magst.
5. Beim ersten Diktat fragt macOS nach dem **Mikrofon**. Für die **Tastenkürzel** (⌃⌥ Leertaste, ⌃⌥N, ⌃⌥C, ⌃⌥H) unter Systemeinstellungen › Datenschutz & Sicherheit › Bedienungshilfen work/place (je nach System als „Python“ angezeigt) erlauben.

Was auf dem Mac anders ist:

- **Kalender:** über den Kalender-Link (ICS). Outlook liest work/place auf dem Mac nicht direkt, aber ein in Outlook veröffentlichter Kalender geht wie unter Windows.
- **Mitteilungen** erscheinen in der Mitteilungszentrale, aber ohne Knöpfe wie „Jetzt einsprechen“.
- **Dateien und Ordner** öffnen sich im Finder und mit den Mac-Programmen; PDF aus Word- und PowerPoint-Dateien braucht LibreOffice.
- **Updates:** „Nach Update suchen“ in der Menüleiste, oder neue ZIP entpacken und `install.sh` erneut ausführen.
- work/place ist nicht von Apple signiert. Die Installation baut die App auf deinem Mac selbst und nimmt bei ihr die Download-Markierung weg, damit macOS sie starten lässt.

| Was | Wo (Mac) |
|---|---|
| Programm | `~/Applications/Workplace.app` |
| Deine Einstellungen und Daten | `~/Library/Application Support/Workplace` |

## Wo deine Daten liegen

| Was | Wo |
|---|---|
| Programm | `%LOCALAPPDATA%\Programs\Workplace` |
| Deine Einstellungen, Kalender-Link, Profilbild, News, Sicherungen, Protokolle | `%LOCALAPPDATA%\Workplace` |
| Deine Notizen | in deinem Vault, wie bisher |

Das Programm läuft nur auf deinem Rechner (`http://127.0.0.1:8765`). Was bei KI-Aufträgen an Anthropic geht, steht oben unter „Welche Daten deinen Rechner verlassen“. In den Vault schreibt work/place nur eng begrenzt und mit Sicherungskopie (Aufgaben abhaken oder verschieben, Brain Dump, neue Gesprächsnotizen, Diktate, Kalender- und Nachrichtenübersicht). Notizen und Dokumente löscht es nie. Wie die Einstellungen aufgebaut sind, zeigt `config.beispiel.json`.

## Aktualisieren

Rechtsklick auf das Symbol neben der Uhr (Mac: in der Menüleiste) und **„Nach Update suchen“** wählen. work/place holt die neueste Version von GitHub und startet neu. Ab Werk sieht es täglich selbst nach und meldet eine neue Version, installiert wird erst nach deinem Klick. Ersetzt wird nur das Programm, deine Einstellungen und Daten bleiben. Von Hand geht es auch: neue Version als ZIP herunterladen, entpacken und wieder **`Installieren.cmd`** starten. Wer Versionen aus einem eigenen Ordner holen möchte, trägt ihn unter **Einstellungen › Über & Update › Eigener Update-Ordner** ein.

## Entfernen

`Deinstallieren.cmd` entfernt Programm und Verknüpfungen. Deine Daten bleiben, außer du stimmst ausdrücklich zu.

## Bedienung

Das Handbuch steckt in der App (Seitenleiste › **Handbuch**, oder das „?“ oben rechts auf jeder Seite) und steht auch [auf der Website](https://www.workplace-app.de/handbuch/index.html). Eine Übersicht mit Tastenkürzeln und den Neuerungen je Version steht in [`LIESMICH.md`](LIESMICH.md).

## Lizenz

work/place ist Open Source unter der **EUPL-1.2** (European Union Public Licence 1.2), siehe [`LICENSE`](LICENSE). Urheberangabe: [`NOTICE`](NOTICE). Zitieren: [`CITATION.cff`](CITATION.cff). Name und Logo: [`TRADEMARKS.md`](TRADEMARKS.md).

Obsidian und Claude sind Marken ihrer Inhaber. work/place ist ein unabhängiges Projekt und steht in keiner Verbindung zu Obsidian oder Anthropic.

## Rechtliche Hinweise

**Kostenlos und ohne Gewähr.** work/place wird unentgeltlich und so, wie es ist, zur Verfügung gestellt. Es gibt keine Zusage, dass die App fehlerfrei arbeitet, für einen bestimmten Zweck geeignet ist oder weiterentwickelt wird.

**Kein Support.** Für work/place gibt es weder Support noch persönliche Hilfe, weder bei der Einrichtung noch bei Fehlern. Ein Anspruch auf Beantwortung von Fragen, auf Fehlerbehebung oder auf Updates besteht nicht. Fehlerberichte und Vorschläge sind über GitHub willkommen, werden aber ohne Zusage einer Antwort gelesen.

**Haftung.** Die Nutzung geschieht auf eigene Verantwortung. Soweit gesetzlich zulässig, haftet der Herausgeber nicht für Schäden, die aus der Nutzung der App entstehen. Das gilt insbesondere für Datenverlust, beschädigte oder veränderte Dateien, entgangene Termine, fehlerhafte Inhalte und Folgeschäden. Die Haftung für Vorsatz und grobe Fahrlässigkeit sowie für Schäden aus der Verletzung von Leben, Körper oder Gesundheit bleibt unberührt.

**Eigene Datensicherung.** work/place liest und schreibt in deinem Notizordner. Sichere deine Daten regelmäßig selbst und unabhängig von der App.

**Inhalte der KI.** Texte, Vorschläge und Zusammenfassungen der KI können falsch oder unvollständig sein. Prüfe sie, bevor du dich darauf verlässt oder sie weitergibst. work/place ersetzt keine fachliche, rechtliche oder steuerliche Beratung.

**Dienste Dritter.** work/place nutzt Programme und Dienste anderer Anbieter, zum Beispiel für die KI und den Kalender. Für diese gelten deren eigene Bedingungen und Datenschutzregeln. Für deren Verfügbarkeit und Ergebnisse übernimmt der Herausgeber keine Verantwortung.

**Name und Logo.** „work/place“ ist ein eigenständiges Projekt und steht in keiner Verbindung zu anderen Produkten oder Unternehmen mit gleichem oder ähnlichem Namen. Name und Logo sind nicht Teil der Lizenz für den Quellcode. Abgewandelte Versionen müssen einen anderen Namen und ein anderes Logo tragen. Der Hinweis „basiert auf work/place“ ist erlaubt.

**Lizenz.** Der Quellcode steht unter der European Union Public Licence 1.2 (EUPL-1.2). Der vollständige Text liegt in der Datei LICENSE; alle Sprachfassungen der EUPL, auch die deutsche, sind gleich gültig. Name und Logo sind nicht Teil der Lizenz (Datei TRADEMARKS.md). Mitgelieferte Bestandteile anderer Urheber stehen unter ihren eigenen Lizenzen (Datei THIRD-PARTY-NOTICES.md).

## Mitmachen

Hinweise und Verbesserungen über GitHub sind willkommen, eine Antwort oder Übernahme ist aber nicht zugesagt (siehe „Kein Support“). Bitte vorher [`CONTRIBUTING.de.md`](CONTRIBUTING.de.md) lesen: Persönliche Daten gehören nie in den Code. Vor jedem Commit:

```
git config core.hooksPath .githooks          # einmal: Prüfung vor jedem Commit einschalten
python werkzeuge/datenschutz_pruefung.py     # von Hand prüfen
```

Eigene Namen, Kunden und Orte, die nie auftauchen dürfen, kommen zeilenweise in eine lokale Datei `.privat-woerter.txt` im Hauptordner. Sie wird nicht hochgeladen.
