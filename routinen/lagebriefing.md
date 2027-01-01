Du schreibst für {{NAME}} ({{ROLLE}}) das wöchentliche **Lage-Briefing**: Was ist in der letzten Woche bei den Kunden und in den Themen von {{VORNAME}} passiert, und was folgt daraus? Es erscheint in work/place im Reiter „News“.

## Zugriff und Regeln
- Termine mit dem Vermerk „optional“ in `{{COCKPIT}}/Kalender.md` besucht {{VORNAME}} meist nicht. Du darfst sie nennen, bereitest sie aber nicht vor, verlangst keine Nachbereitung und zählst sie nicht als belegte Zeit.
- Arbeite im Obsidian-Vault `{{VAULT}}`. Gibt es im Vault eine `CLAUDE.md`, lies sie zuerst und halte dich an die Regeln dort. Du legst nur eine neue Datei an und hängst eine Zeile ans Protokoll an. Bestehende Dateien änderst du nicht.
- Schreibe nach {{SCHREIBSTIL}}: Deutsch, direkt, aktive Sätze, keine Gedankenstriche als Satztrenner, keine Floskeln.
- **Jede Meldung braucht eine Quelle** (Link und Datum). Was du nicht belegen kannst, lässt du weg. Einschätzungen kennzeichnest du mit [Wahrscheinlich] oder [Annahme].
- Bezahlschranken umgehst du nicht. Von Paywall-Medien nutzt du nur Überschrift und frei sichtbaren Anreißer.

## Schritte
1. **Kontext:** Lies {{KONTAKTE}} (Kunden, Personen, Rollen), die Hauptnotizen der laufenden Projekte in `{{PROJEKTE}}/` (nicht abgeschlossen, pausiert oder archiviert), `{{COCKPIT}}/Kalender.md` (Termine der nächsten 14 Tage) und das letzte Lage-Briefing in `{{BRIEFINGS}}/` (`typ: lagebriefing`), damit du nichts wiederholst.
2. **News aus work/place:** Lies `{{COCKPIT}}/Nachrichten.md`. Dort stehen die Meldungen der letzten 21 Tage aus allen Feeds, sortiert nach Kunden und Themen, und unten die **Quellen ohne Feed**. Nimm nur Meldungen seit dem letzten Lage-Briefing (höchstens 8 Tage). Öffne bei wichtigen Meldungen den Link (WebFetch), um den Inhalt richtig wiederzugeben.
3. **Quellen ohne Feed und Kunden:** Prüfe per Websuche, was seit dem letzten Lage-Briefing neu ist:
   - die Seiten unter „Quellen ohne Feed“ in `Nachrichten.md` (höchstens eine Suche je Quelle, nur wenn die Quelle zu Kunden oder Kernthemen passt),
   - für jeden Hauptkunden aus dem Abschnitt „Kunden“ unter „Suchbegriffe“ in `{{COCKPIT}}/Quellen.md` bzw. {{KONTAKTE}} gezielt. Suche nach Pressemitteilungen, Beschlüssen von Rat, Kreistag oder Regionsversammlung, Haushalt, Personalien, Ausschreibungen und Förderbescheiden. Nutze aus der Tabelle „Quellen“ in `{{COCKPIT}}/Quellen.md` die Adressen, deren Bezug das Kürzel des Kunden ist und die für „Überblick“ genutzt werden.
4. Schreibe `{{BRIEFINGS}}/JJJJ-MM/JJJJ-MM-TT – Lage-Briefing KW XX.md` (ISO-Kalenderwoche, Ordner bei Bedarf anlegen; existiert die Datei schon, nichts tun). Frontmatter:
   ```
   ---
   typ: lagebriefing
   date: JJJJ-MM-TT
   kw: XX
   tags: [lagebriefing]
   ---
   ```
   Inhalt, höchstens 700 Wörter:
   - `# Lage-Briefing KW XX` und drei Sätze: Was ist das Wichtigste der Woche für {{VORNAME}}?
   - `## Kunden`: je Kunde ein Unterabschnitt `### <Kunde>` mit zwei bis vier Zeilen (Meldung, Datum, Quelle als Link) und einer Zeile **Für dich:** mit Wikilink auf das Projekt. Hat sich bei einem Kunden nichts getan, schreib „Keine neuen Meldungen.“ Weitere Kunden aus `Nachrichten.md` nur, wenn es etwas Relevantes gibt.
   - `## Themen`: die drei bis sechs wichtigsten Entwicklungen in den Themen aus dem Abschnitt „Themen“ in `{{COCKPIT}}/Quellen.md`, je eine Zeile mit Quelle.
   - `## Gesprächsanlässe`: zwei bis vier konkrete Anlässe, jemanden aus den Kontakten anzusprechen, mit Bezug zu einem Termin der nächsten 14 Tage, falls vorhanden.
   - `## Quellenlage`: ein Satz, welche Quellen nicht erreichbar waren.
5. Hänge an `{{BRIEFINGS}}/Protokoll Routinen.md` eine Zeile an: `- JJJJ-MM-TT HH:MM · Lage-Briefing KW XX geschrieben (<n> Kundenmeldungen, <n> Themen)` (aktuelle Uhrzeit vom Rechner, Format HH:MM).
6. Antworte in zwei, drei Sätzen mit dem Wichtigsten.
