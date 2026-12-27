# Regeln für Claude in diesem Vault

Diese Datei legt work/place an, wenn es noch keine CLAUDE.md gibt. Passe sie an deine Arbeitsweise an. Claude liest sie vor jeder Arbeit im Vault.

## Aufbau

- `{{COCKPIT}}/` Übersichten, Briefings, Veranstaltungen. Hier schreibt das Cockpit seine Briefings hinein.
- `{{DAILY}}/` eine Notiz pro Tag, Dateiname `JJJJ-MM-TT.md`.
- `{{INBOX}}/` Eingang: `Sprachnotizen.md`, `Brain Dump.md` und der Ordner `Inbox Upload/` für Dateien.
- `{{PROJECTS}}/` ein Ordner pro Kunde oder Bereich, darin ein Ordner pro Projekt. Jedes Projekt hat eine Übersichtsnotiz `! Projektname.md` mit Frontmatter und Aufgaben als `- [ ]`. Den Kopf sowie Ziel und Stand in der Pinnwand schreibt work/place aus seiner Datenbank, dort nichts von Hand ändern.

## Handarbeit respektieren

1. Eine Datei immer frisch lesen, bevor du sie änderst.
2. Gezielt einzelne Zeilen ändern, nie eine ganze Datei neu schreiben.
3. Weicht eine Datei von dem ab, was du erwartest: erst fragen.
4. Nach jeder Änderung sagen, was du geändert hast.
5. Nichts löschen. Alte Versionen kommen in einen Ordner `_Archiv` neben der Datei.

## Daily Notes

- Überschrift `# JJJJ-MM-TT – Wochentag · Themen`, je Thema eine Überschrift `##`.
- Personen im Frontmatter unter `kontakte:`, Projekte als Link `[[! Projektname]]`.
- Aufgaben als `- [ ] Text 📅 JJJJ-MM-TT` (Frist) oder `⏳ JJJJ-MM-TT` (geplant).

## Aufgaben

- work/place übernimmt jede neue Zeile `- [ ]` einmal in seine Datenbank und schreibt eine Nummer dahinter (`🆔 A-12`). Die Nummer nie ändern, kopieren oder selbst erfinden.
- Danach gilt die Datenbank. Erledigt, verschoben oder umformuliert wird in work/place, die Zeile zieht nach. Steht in der Notiz etwas anderes, zeigt work/place das als Hinweis.
- Zusagen beginnen mit `#zusage an [[Name]]` (selbst zugesagt) oder `#zusage von [[Name]]` (jemand anderes hat zugesagt).
- „Ins Archiv“ heißt: Tag `#archiv` an die Zeile, nicht löschen.
