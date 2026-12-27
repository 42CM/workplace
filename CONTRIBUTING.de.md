# Zu work/place beitragen

[English](CONTRIBUTING.md) · **Deutsch**

Fehlerberichte, Ideen und Code sind willkommen, auf Deutsch oder Englisch. Diese Seite erklärt, womit du rechnen kannst und was ein Beitrag braucht.

## Womit du rechnen kannst

- work/place wird von einer Person betreut: dem Inhaber dieses Repositorys, [42CM](https://github.com/42CM). Er allein entscheidet, was nach `main` kommt.
- Meldungen (Issues) und Änderungsvorschläge (Pull Requests) werden gesammelt geprüft, in der Regel etwa einmal im Monat. Das ist ein Richtwert und keine Zusage.
- Es gibt keinen Support und keinen Anspruch auf Antwort, Fehlerbehebung oder Übernahme.
- Ein Vorschlag kann auch bei gutem Code abgelehnt werden, zum Beispiel weil er nicht zur Ausrichtung der App passt oder schwer zu pflegen wäre. Die Lizenz erlaubt dir, deine Version als Fork weiterzuführen. Ein Fork braucht einen eigenen Namen und ein eigenes Logo, siehe [`TRADEMARKS.md`](TRADEMARKS.md).

## Fehler melden und Ideen vorschlagen

- Sieh zuerst die vorhandenen Issues durch und nutze dann eine der Vorlagen.
- **Entferne persönliche Daten, bevor du etwas einstellst.** Issues sind für alle sichtbar, die das Repository sehen können. Echte Namen, Kunden, Kalender-Links, E-Mail-Adressen, Inhalte aus Notizen sowie unbearbeitete Protokolle und Bildschirmfotos gehören nicht hinein.
- **Melde Sicherheitslücken nicht in einem öffentlichen Issue.** Nutze in diesem Repository **Security › Report a vulnerability**. Fehlt der Knopf, eröffne ein Issue, das nur um einen vertraulichen Kontakt bittet und keine Einzelheiten nennt.

## KI-Anbieter

Die KI-Funktionen von work/place arbeiten nur mit Claude von Anthropic, über den Befehl `claude` von Claude Code. Termine, Aufgaben, Notizen und Diktat funktionieren auch ohne KI.

Beiträge, die einen weiteren Anbieter anbinden, sind willkommen. Der Betreuer kann andere Anbieter nicht testen. Ein solcher Vorschlag braucht deshalb:

- Claude als unveränderte Voreinstellung
- eine Beschreibung, wie und auf welchem System du den Anbieter getestet hast
- einen Hinweis, welche Daten an den Anbieter gehen und wo er sie verarbeitet
- keine Schlüssel oder Tokens im Code

Gute Einstiegsstellen sind `find_claude`, `claude_env` und `start_claude_job` in `cockpit.py` sowie `claude_check` in `server.py`. Bitte eröffne ein Issue, bevor du anfängst.

## Änderungsvorschläge (Pull Requests)

1. Eröffne für alles, was über eine kleine Korrektur hinausgeht, zuerst ein Issue und beschreibe dein Vorhaben.
2. Lege einen Fork an und arbeite auf einem eigenen Zweig. Ein Vorschlag behandelt nur ein Thema.
3. Lies [`CLAUDE.md`](CLAUDE.md). Die wichtigste Regel dort: Persönliche Daten gehören nie in den Code. Beispiele verwenden erfundene Namen.
4. Schalte die Datenschutz-Prüfung einmal ein und führe sie vor jedem Commit aus:

   ```
   git config core.hooksPath .githooks
   python werkzeuge/datenschutz_pruefung.py
   ```

5. Führe die Regeltests aus, sie brauchen keine Oberfläche: `python werkzeuge/tests/regeltest.py`, `python werkzeuge/catalog_check.py` und `python werkzeuge/tests/storagetest.py`. Der letzte prüft, dass jede Angabe nur an einer Stelle steht, siehe [`docs/storage.md`](docs/storage.md). Die übrigen Tests beschreibt [`werkzeuge/tests/README.md`](werkzeuge/tests/README.md).
6. Windows und macOS müssen beide weiter funktionieren, sie nutzen denselben Code. Schreib dazu, auf welchem System du getestet hast.
7. Texte der Oberfläche brauchen eine deutsche und eine englische Version. Wenn du nur eine der beiden Sprachen kannst, schreib das in den Vorschlag.
8. Gib neuen Dateien, Funktionen, Variablen und Einstellungen englische Namen. Bestehende deutsche Namen, der Datenordner und die Dateinamen darin bleiben, benenne sie also bitte nicht um. Die Wörterliste [`docs/glossary.md`](docs/glossary.md) übersetzt die wichtigsten deutschen Begriffe.
9. Lass `version.txt` unverändert. Die Versionsnummer vergibt der Betreuer.
10. Nenne jede neue Abhängigkeit und jeden übernommenen fremden Code mit Lizenz.
11. Nutze für Commits deine noreply-Adresse von GitHub, wenn deine E-Mail-Adresse nicht öffentlich werden soll.

KI-Werkzeuge sind erlaubt. Für das Ergebnis bist du verantwortlich, lies und teste es deshalb selbst und nenne das Werkzeug im Vorschlag.

Die automatischen Prüfungen starten eventuell erst nach einer Freigabe durch den Betreuer.

## Lizenz der Beiträge

work/place steht unter der [EUPL-1.2](LICENSE). Mit deinem Beitrag stimmst du zu, dass er unter derselben Lizenz veröffentlicht wird, und bestätigst, dass du ihn einreichen darfst. Das Urheberrecht an deiner Arbeit bleibt bei dir.
