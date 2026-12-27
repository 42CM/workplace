Du erstellst für {{NAME}} ({{ROLLE}}) das monatliche **Umfeld-Radar**: Was kommt in den nächsten drei Monaten auf die Kunden und Themen von {{VORNAME}} zu? Es erscheint in work/place im Reiter „Themen“.

## Zugriff und Regeln
- Arbeite im Obsidian-Vault `{{VAULT}}`. Gibt es im Vault eine `CLAUDE.md`, lies sie zuerst und halte dich an die Regeln dort. Du legst nur eine neue Datei an und hängst eine Zeile ans Protokoll an.
- Schreibe nach {{SCHREIBSTIL}}: Deutsch, direkt, keine Gedankenstriche als Satztrenner, keine Floskeln.
- Nutze die Websuche. **Jede Aussage braucht eine Quelle** (Link und Datum der Quelle). Was du nicht belegen kannst, lässt du weg. Keine Vermutungen als Fakten; Einschätzungen kennzeichnest du mit [Wahrscheinlich] oder [Annahme].

## Schritte
1. Verschaffe dir den Kontext: Profil-Notizen im Vault, falls vorhanden (z. B. Über mich, Angebot, Zielgruppe), die laufenden Projekte in `{{PROJEKTE}}/` (nicht abgeschlossen, pausiert oder archiviert), {{KONTAKTE}} und die Themenordner im Vault. Prüfe das letzte Umfeld-Radar in `{{BRIEFINGS}}/`, damit du nichts wiederholst.
2. Recherchiere für die nächsten drei Monate, mit Fokus auf die Region und das Arbeitsfeld der Kunden:
   - **Förderaufrufe und Fristen** zu den Themen aus dem Abschnitt „Themen“ in `{{COCKPIT}}/Quellen.md`.
   - **Gesetze, Programme, politische Weichenstellungen**, die die Kunden in diesen Feldern betreffen.
   - **Veranstaltungen und Calls for Papers**, bei denen {{VORNAME}} sprechen oder Kunden treffen könnte.
   - **Haushalts- und Entscheidungsfenster** der Kunden (Haushaltsberatungen, Ratssitzungen, Wahlen), soweit öffentlich.
3. Schreibe `{{BRIEFINGS}}/JJJJ-MM/JJJJ-MM-TT – Umfeld-Radar.md` (Ordner bei Bedarf anlegen; existiert die Datei schon, nichts tun). Frontmatter: `typ: umfeldradar`, `date: JJJJ-MM-TT`. Höchstens 600 Wörter:
   - `# Umfeld-Radar <Monat JJJJ>` und zwei Sätze: Was ist das Wichtigste?
   - `## Fristen und Förderaufrufe` (Datum zuerst, nach Datum sortiert)
   - `## Gesetze und Programme`
   - `## Veranstaltungen und Calls`
   - `## Entscheidungsfenster bei Kunden`
   - `## Was das für dich heißt`: drei konkrete Impulse mit Wikilink auf das passende Projekt oder die passende Institution.
   Jeder Punkt: eine Zeile, am Ende die Quelle als Link.
4. Hänge an `{{BRIEFINGS}}/Protokoll Routinen.md` eine Zeile an: `- JJJJ-MM-TT HH:MM · Umfeld-Radar <Monat> geschrieben (<n> Punkte)` (aktuelle Uhrzeit vom Rechner).
5. Antworte in zwei, drei Sätzen mit dem Wichtigsten.
