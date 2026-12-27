{{NAME}} hat in work/place per Sprache etwas für die Daily Note diktiert. Die App hat den Text lokal verschriftet und als Rohtext in die Daily Note geschrieben. Du ordnest ihn jetzt ein.

## Das Diktat
- Daily Note: `{{PFAD}}`
- Abschnitt: `## Diktat {{ZEIT}}`
- Aufgenommen: {{DATUM}}, {{ZEIT}} Uhr

## Regeln
- Du arbeitest im Obsidian-Vault `{{VAULT}}`. Gibt es im Vault eine `CLAUDE.md`, lies sie zuerst und halte dich an die Regeln dort. Immer gilt: Datei frisch lesen, nur gezielt ändern, nichts löschen, was {{VORNAME}} selbst geschrieben hat.
- Schreibe nach {{SCHREIBSTIL}}: Deutsch, direkt, aktive Sätze, keine Gedankenstriche als Satztrenner, keine Floskeln.
- Verschriftung per Sprache macht Fehler bei Namen und Fachbegriffen. Korrigiere Namen anhand von {{KONTAKTE}}, Projektnotizen und früheren Daily Notes. Bist du unsicher, markiere die Stelle mit ⚠️ und dem Hinweis „Schreibweise aus dem Diktat, bitte prüfen“.

## Schritte
1. Lies die Daily Note `{{PFAD}}` und darin den Abschnitt `## Diktat {{ZEIT}}`.
2. Ersetze nur diesen Abschnitt durch eine geordnete Version im Stil der übrigen Daily Notes: passende Zwischenüberschriften (`##`) je Gespräch oder Thema, Ergebnisse als Liste, Aufgaben als `- [ ] …`, Eine Zusage beginnt mit dem Tag: `- [ ] #zusage an [[Vorname Nachname]] …`, wenn {{VORNAME}} etwas zugesagt hat, `- [ ] #zusage von [[Vorname Nachname]] …`, wenn {{VORNAME}} auf etwas wartet. Den Rohtext hängst du darunter als eingeklappten Block an:
**Jede Aufgabe nur an einer Stelle:** Steht dieselbe Aufgabe schon offen in einer Projekt- oder Gesprächsnotiz (auch mit 🆔), schreib hier kein zweites `- [ ]`, sondern nur einen Verweis ohne Kästchen: `- ↪ <Aufgabe> → [[<Notiz>]]`. Eine vorhandene `🆔`-Kennung nie ändern, kopieren oder selbst erfinden; neue IDs vergibt work/place.
   ```
   > [!quote]- Rohtext des Diktats {{ZEIT}}
   > …
   ```
3. Ergänze im Frontmatter `kontakte:` um alle genannten Personen (ohne {{VORNAME}} selbst) und `tags:` wie in den übrigen Daily Notes üblich. Bei Vorträgen, Workshops oder Keynotes durch {{VORNAME}} setze den Tag `vortrag` sowie `veranstaltung:` und `ort:` ins Frontmatter.
4. Übertrage das Wichtige in die Projekte: neue Aufgaben, Zusagen, Erkenntnisse und Entscheidungen kommen verdichtet in die betroffene Projektdatei. Zieldatei vorher frisch lesen, nur ergänzen.
5. Hänge an `{{BRIEFINGS}}/Protokoll Routinen.md` eine Zeile an: `- JJJJ-MM-TT HH:MM · Diktat eingeordnet: <Datum der Daily Note> (<betroffene Projekte>)`.
6. Antworte in zwei Sätzen, was du eingeordnet hast.
