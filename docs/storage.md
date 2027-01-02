# Wo welche Angabe steht

[Zurück zur README](../README.de.md) · English summary: every value is stored in one field and every file in one place. All views, documents and exports read it from there. `werkzeuge/tests/storagetest.py` checks this table.

## Die Regel

1. **Eine Angabe steht in genau einem Feld der Datenbank.** Seiten, Berichte und Dokumente lesen sie von dort und speichern keine Kopie.
2. **Eine Datei liegt an genau einem Ort.** Andere Seiten, auch Controlling › Dokumente, verweisen auf sie.
3. **Summen werden gerechnet, nie gespeichert.** Für jede Kennzahl gibt es genau eine Funktion.
4. **Festgehaltene Stände sind erlaubt, wenn sie ein Datum tragen und sich nicht mehr ändern.** Es gibt fünf: eine festgehaltene Version eines Angebots oder Berichts, die Sätze eines Vertrags ab der Zusage, eine gestellte Rechnung, der vereinbarte Plan und eine festgehaltene Vorhersage in Foresight.
5. **Sicherungen, Papierkorb, Protokoll und die Markdown-Dateien aus der Datenbank sind Ausgaben.** work/place liest sie nicht als Quelle.

Die Zusammenfassung der News (`data/news-summary.json`) ist ebenfalls eine Ausgabe: Sie trägt Datum und Zeitraum und nennt nur die Kennungen der Meldungen. Die Meldungen selbst stehen weiter an einer Stelle, und keine andere Funktion liest die Zusammenfassung.

Wer eine neue Spalte oder Tabelle anlegt, trägt sie in `werkzeuge/tests/storagetest.py` ein: als Quelle mit allen Ausgaben (dann auch in die Tabelle hier) oder mit dem Grund, warum sie keine ist. Ohne Eintrag schlägt der Test fehl.

Der Datenkatalog `werkzeuge/data_catalog.json` führt alle Felder der Datenbank, auch Kontakte, Termine und Aufgaben, dazu die Einträge in `state.json`, die Einstellungen und die Dateien im Datenordner. Je Eintrag nennt er die Bedeutung und was damit geplant ist: bleibt (`keep`), zieht um (`move`) oder entfällt (`drop`). `werkzeuge/catalog_check.py` vergleicht ihn mit dem Programm und weist jede Abweichung zurück. Änderungen am Datenkatalog gibt der Inhaber frei.

## Angaben zum Projekt

Der Test ändert jede dieser Quellen einmal. Der neue Wert muss in allen genannten Ausgaben stehen, der alte darf in keiner mehr stehen, und der neue Wert darf in der Datenbank nur in diesem einen Feld vorkommen.

| Angabe | Quelle | Ausgaben |
|---|---|---|
| Projektname | `projekt.name` | Projektseite, Angebot, Projektplan, Controlling, Rechnung, Leistungsnachweis |
| Name des Kunden | `organisation.name` | Projektseite, Angebot, Projektplan, Controlling, Leistungsnachweis |
| Name einer Person | `person.name` | Projektseite, Angebot, Projektplan, Leistungsnachweis |
| Rolle im Projekt | `team_member.role` | Projektseite, Angebot, Projektplan |
| Ausgangslage | `project_plan.background` | Projektseite, Angebot, Projektplan |
| Ziel des Projekts | `project_plan.objective` | Projektseite, Angebot, Projektplan, Berichte |
| Nicht enthalten | `project_plan.out_of_scope` | Projektseite, Angebot, Projektplan |
| Beitrag des Kunden | `project_plan.client_input` | Projektseite, Angebot, Projektplan |
| Annahmen | `project_plan.assumptions` | Projektseite, Angebot, Projektplan |
| Erläuterung zum Projektbudget | `project_plan.client_budget_note` | Projektseite, Projektplan, Berichte |
| Arbeitspaket | `work_package.name` | Projektseite, Angebot, Projektplan, Berichte, Rechnung, Leistungsnachweis |
| Beschreibung des Pakets | `work_package.description` | Projektseite, Angebot, Projektplan |
| Ergebnis des Pakets | `work_package.result` | Projektseite, Angebot, Projektplan, Berichte |
| Fertig, wenn | `work_package.done_when` | Projektseite, Angebot, Projektplan |
| Beitrag des Kunden zum Paket | `work_package.client_input` | Projektseite, Angebot, Projektplan, Berichte |
| Nicht im Paket enthalten | `work_package.out_of_scope` | Projektseite, Angebot, Projektplan |
| Personentage | `work_package.planned_days` | Projektseite, Angebot, Projektplan |
| Beginn des Pakets | `work_package.starts_on` | Projektseite, Angebot, Projektplan |
| Ende des Pakets | `work_package.ends_on` | Projektseite, Angebot, Projektplan |
| Meilenstein | `milestone.name` | Projektseite, Angebot, Projektplan, Berichte |
| Termin des Meilensteins | `milestone.due_on` | Projektseite, Angebot, Projektplan, Berichte |
| Strang | `strand.name` | Projektseite, Projektplan |
| Ziel mit Messgröße | `goal.text` | Projektseite, Projektplan, Berichte |
| Messgröße | `indicator.name` | Projektseite, Projektplan, Berichte |
| Messwert | `measurement.value` | Projektseite, Projektplan, Berichte |
| Logbuch | `log_entry.text` | Projektseite, Projektplan, Berichte. Der Verlauf daneben wird beim Öffnen aus der Tabelle `protokoll` gelesen (`project_log.py`) und nicht gespeichert |
| Auswertung | `evaluation.goal_answer` | Projektseite, Projektplan, Berichte |
| Kriterium | `criterion.text` | Projektseite |
| Was jetzt gilt | `log_entry.text`, Art „Rahmen“, „Entscheidung“ oder „Frage“ ohne `log_entry.ended_on` | Projektseite, Projektplan. Der Bereich wird aus dem Logbuch gelesen und hat keinen eigenen Speicher |
| Stand | `current_state.text` | Projektseite |
| Bezeichnung des Auftrags | `contract.name` | Projektseite, Controlling |
| Auftragsnummer | `contract.order_number` | Projektseite, Rechnung, Leistungsnachweis |
| Förderkennzeichen | `contract.funding_code` | Projektseite |
| Rechnungsempfänger | `contract.bill_name` | Projektseite, Rechnung |
| Straße des Rechnungsempfängers | `contract.bill_street` | Projektseite, Rechnung |
| Leitweg-ID | `contract.buyer_reference` | Projektseite, Rechnung |
| Vergabenummer | `contract.tender_number` | Projektseite |
| Umsatzsteuer | `contract.vat_percent` | Angebot |
| Ende des Vertrags | `contract.ends_on` | Projektseite, Controlling |
| Frist | `contract_deadline.name` | Projektseite, Controlling |
| Tagessatz | `rate.cents` | Projektseite, Angebot |
| Tätigkeit einer Buchung | `time_entry.activity` | Projektseite, Leistungsnachweis |
| Zeit einer Buchung | `time_entry.minutes` | Projektseite, Leistungsnachweis |
| Nachweis | `evidence.name` | Projektseite, Controlling |
| Hinweis auf der Rechnung | `invoice.note` | Projektseite, Rechnung |

Der Status des Projekts steht in `projekt.phase`, „Pausiert“ in `projekt.paused`. Ein Abruf aus einem Rahmenvertrag hat einen eigenen Status in `contract.step`.

## Festgehaltene Stände

| Stand | Ort | Geschützt durch |
|---|---|---|
| Version eines Angebots oder Berichts | `document_version.content` | wird nur gelesen, eine Änderung ist eine neue Version |
| Sätze ab der Zusage | `rate`, `rate.fixed_on` | Auslöser `rate_agreed` |
| Gestellte Rechnung | `invoice.snapshot`, `invoice.xml`, `invoice_line` | Auslöser `invoice_frozen`, `invoice_content_frozen`, `invoice_line_frozen` |
| Vereinbarter Plan | `baseline`, `baseline_package` | Auslöser `baseline_frozen`, `baseline_package_frozen` |
| Vorhersage in Foresight mit ihrem Datum | `forecast` | Auslöser `forecast_frozen`, `forecast_stays` |

Der Entwurf einer Rechnung ist kein festgehaltener Stand. Bezeichnung und Umsatzsteuer liest er aus dem Projekt. Ändert sich dort ein Preis, ein Satz oder ein Anteil, nennt der Entwurf den neuen Betrag und lässt sich erst stellen, wenn er übernommen ist.

## Dateien

| Datei | Ort | Verweis in |
|---|---|---|
| Angebot, Bericht, Leistungsnachweis | Ordner des Auftrags oder „Dokumente“ im Projekt | `document_version.file_path` |
| Rechnung, E-Rechnung, PDF | Ordner des Auftrags oder „Dokumente“ im Projekt | `invoice.file_path`, `xml_path`, `pdf_path`, `sheet_path` |
| Nachweis | dort, wo die Datei abgelegt wurde | `evidence.document_id` › `document.path` |
| AGB, Vorlagen und Nachweise für alle Projekte | eigener Ordner „Controlling“ im Vault mit Unterordnern | keine Angabe in der Datenbank, der Ordner ist die Quelle |
| Vorlagen einer Organisation | `Projekte/<Organisation>/Vorlagen`, genau ein Ordner je Organisation | keine Angabe in der Datenbank, der Ordner ist die Quelle. Kunde, Organisation, Projekt › Dokumente und „Termin vorbereiten“ zeigen und füllen denselben Ordner (`vorlagen.kunde_dir`, `web/templates.js`). Bei der eigenen Organisation gilt der eigene Vorlagenordner. In einem vorhandenen Ordner einer Organisation legt work/place den leeren Ordner selbst an |
| Transkript, Zusammenfassung und Notizen eines Gesprächs | Gesprächsnotiz im Ordner „Gespräche“ des Projekts, ohne Projekt im Ordner „Gespräche“ des Vaults, oder im Ordner, den der Nutzer wählt | keine Angabe in der Datenbank, die Notiz ist die Quelle. Die Daily Note verweist nur darauf |
| Logo einer Organisation | `System/Logos/<Nummer der Organisation>.png`, ein Bild je Organisation | keine Angabe in der Datenbank, die Nummer ist der Dateiname. Listen, Karten und Projekte zeigen dieselbe Datei (`org_logos.py`). Abgelegt wird erst nach „Übernehmen“, das alte Bild wandert in den Papierkorb. Beim Zusammenführen zweier Organisationen geht das Bild auf die bleibende Nummer über, wenn diese noch keines hat. Hat sie eines, bleibt das andere beim gelöschten Eintrag liegen, wie beim Löschen |
| Dokumente aus Aufträgen an die KI, Übersetzungen | der Ordner unter „Speichern in“, ein Ort je Datei | keine Angabe in der Datenbank. Die Daily Note verweist darauf, beim Verschieben zieht der Verweis mit (`filing.relink`) |
| Seite „Dateien“, Verlauf und „neu“-Zahlen, „Letzte Transkripte“ in der Inbox | werden bei jedem Aufruf gelesen und nirgends gespeichert | Ordner und Zeiten aus dem Vault, was geschah aus Protokoll und Aufträgen an die KI (`file_history.py`). Verschoben wird nur über `filing.move` mit `file_moved`, der Fall `one_way_out` in `storagetest.py` lehnt neue Stellen ab, die Dateien daran vorbei verschieben |
| Ton eines Gesprächs | Datenordner, `aufnahmen/<Kennung>`, bis die eingestellte Frist endet | Kopf der Gesprächsnotiz, `aufnahme:` |

## Einstellungen

| Angabe | Quelle | Bedeutung |
|---|---|---|
| Name und Firma | `config.json`, Einstellungen › Profil | Absender auf Angebot und Rechnung |
| Anschrift, Steuernummer, Bankverbindung | `config.json`, Einstellungen › Controlling › Rechnungen | Absender auf der Rechnung |
| Sätze, Zahlungsziel, Rundung und weitere Startwerte | `config.json`, Einstellungen › Controlling | Startwert beim Anlegen, danach gilt der Wert im Projekt |
| Gemeinsamer Ordner für AGB, Vorlagen und Nachweise | `config.json`, Einstellungen › Controlling › Ordner | leer heißt: der Ordner „Controlling“ neben den Projekten |
| Verbundenes Adressbuch: Adresse der Nextcloud und Benutzername | `config.json`, Eintrag `contacts_sync`, Kontakte › Importieren | nur Zugang. Das App-Passwort liegt im Schlüsselspeicher des Betriebssystems, nie in einer Datei. Gelesene Kontakte bleiben bis zum Beenden im Arbeitsspeicher und sind nur Vorschläge |
| Frist für den Ton, Länge der Zusammenfassung, Spracherkennung und Sprechertrennung bei Gesprächen | `config.json`, Eintrag `talks`, Einstellungen › KI & Aufnahme | Startwert für neue Gespräche, die Frist gilt für alle |

## Angaben zu Kontakten

Auch diese Quellen ändert der Test einmal und vergleicht alle Ausgaben. „Datei“ meint die Dateien unter `Personen/`, `Organisationen/` und `Termine/`, „Kopf der Projektnotiz“ die Angaben am Anfang der Notiz.

| Angabe | Quelle | Ausgaben |
|---|---|---|
| Name eines Kontakts | `person.name` | Kontakte, Termine, Datei, Kopf der Projektnotiz, Projektseite, Heute und Board, Zeile in der Notiz, `Zusagen.md` |
| Telefon einer Person | `person.telefon` | Kontakte, Datei |
| E-Mail einer Person | `person.email` | Kontakte, Datei |
| Notiz zu einer Person | `person.notiz` | Kontakte, Datei |
| Funktion bei einer Organisation | `zugehoerig.funktion` | Kontakte, Datei |
| Name einer Organisation | `organisation.name` | Kontakte, Datei, Kopf der Projektnotiz, Projektseite |
| Kürzel einer Organisation | `organisation.kurz` | Kontakte, Datei |
| Ort einer Organisation | `organisation.ort` | Kontakte, Datei |
| Adresse einer Organisation | `organisation.adresse` | Kontakte, Datei. Die Anschrift für Rechnungen steht im Auftrag (`contract.bill_street`) |
| Notiz zu einer Organisation | `organisation.notiz` | Kontakte, Datei |
| Tag einer Organisation | `organisation_tag.tag` | Kontakte, Datei. Gilt nur mit `refused` = 0. In Projekten und Notizen gefundene Tags sind nur Vorschläge (`neu.organisation_tags`). Abgelehnte stehen mit `refused` = 1 |
| Wiedervorlage eines Kunden | `organisation.wiedervorlage` | Kontakte |

Diese Angaben verbinden Einträge miteinander:

| Angabe | Quelle | Ausgaben |
|---|---|---|
| Weitere Schreibweise eines Namens | `alias.name` mit `alias.kind` = `name` | Erkennung in Terminen, Notizen und Diktaten. Nach einer Umbenennung bleibt der frühere Name hier stehen, damit alte Verweise stimmen |
| Stichwort, an dem ein Termin zu einem Projekt erkannt wird | `alias.name` mit `alias.kind` = `keyword` | Zuordnung von Terminen |
| Arbeitgeber mit Zeitraum | `zugehoerig.organisation_id`, `starts_on`, `ends_on`, der aktuelle mit `main` | Kontakte, Projektseite, Personendatei |
| Wer am Projekt beteiligt ist | `team_member` mit Rolle und Zeitraum | Projektseite, Kontakte, Kopf der Projektnotiz |

Wechselt eine Person den Arbeitgeber, bekommt der bisherige Eintrag ein Ende und ein neuer kommt hinzu. Frühere Arbeitgeber bleiben sichtbar.

## Notizen: was Ausgabe ist und was gelesen wird

Der Kopf einer Projektnotiz, die Abschnitte „Ziel“ und „Stand“ sowie die Dateien unter `Personen/` und `Organisationen/` entstehen aus der Datenbank. work/place liest sie nicht zurück. Geändert werden diese Angaben in work/place. Es gibt eine Ausnahme, und sie betrifft nur freien Text: Was jemand in der Datei einer Person, einer Organisation oder eines Termins unter dem Hinweis ergänzt, übernimmt work/place in das Feld „Notiz“ (`person.notiz`, `organisation.notiz`, `termin.notiz`). Ein umbenannter oder verschobener Ordner ändert nur den gemerkten Ort der Datei (`document.path`), nie einen Namen. Fehlt ein Projektordner, bleibt das Projekt. `Institutionen.md` liest nur noch ein Ordner ohne Datenbank.

| Angabe | Quelle | Zweite Stelle |
|---|---|---|
| Text, Frist und Haken einer Aufgabe | `aufgabe` in der Datenbank | Zeile in der Notiz, von work/place geschrieben |
| Zusagen und Warten auf | `aufgabe` mit Personen in `task_person` | `Zusagen.md` |
| Eigene Veranstaltungen und ihr Status | `event` | `Veranstaltungen.md` |
| Quellen für News, Events, Foresight, Kunden und Überblick | `source` | Tabelle „Quellen“ in `Quellen.md`, Abschnitt „Feeds“ in `Veranstaltungen.md` |
| Beiträge und Ideen für Social Media | `post`, Bilder in `post_image` | `Workplace Beiträge.md` |

Der Test ändert Namen, Texte, Haken und Fristen in diesen Dateien von Hand und prüft, dass die Datenbank gleich bleibt.

**Feste Regel seit 2.12.0: Eine Änderung an einer Notiz ändert nie eine Angabe in der Datenbank.** Aus Notizen liest work/place nur Texte. Was dabei auffällt, ist ein Vorschlag, und der Nutzer entscheidet:

| In der Notiz | Was work/place tut |
|---|---|
| neue Zeile mit Kästchen | Vorschlag unter Board › „Zu ordnen“ (`note_findings.py`) |
| anderer Text, Haken oder anderes Datum in der Zeile einer Aufgabe, Zeile gelöscht | Fund in der Prüfung mit zwei Knöpfen (`tasks_note.differences`) |
| neuer Status, neues Ziel oder neuer Stand, den die KI in einem Text bemerkt | Vorschlag im selben Fenster |
| Name, Kunde, Beteiligte, Ziel oder Stand im Kopf einer Datei geändert, Datei umbenannt, Projektordner gelöscht | Hinweis in der Prüfung, die Datei wird neu geschrieben oder bleibt, wo sie liegt |

Eingaben in work/place sind keine Änderung von außen. Schreibt der Nutzer im Editor von work/place eine Zeile mit Kästchen, spricht er etwas ein oder legt er eine Datei in die Inbox, wird daraus ohne Nachfrage eine Aufgabe (`tasks_note.OWN`, `server.input_job`). Beim Einrichten der Datenbank liest work/place vorhandene Notizen einmal ein.

## Termine

| Angabe | Quelle | Ausgaben |
|---|---|---|
| Name des Projekts an Terminen und Aufgaben | `projekt.name` | Termine, Datei, Projektseite, Heute und Board |
| Titel eines Termins | `termin.titel` | Termine, Datei |
| Beginn eines Termins | `termin.beginn` | Termine, Datei |
| Ort eines Termins | `termin.ort` | Termine, Datei |
| Notiz zu einem Termin | `termin.notiz` | Termine, Datei |
| Ich bringe ein | `termin.mitbringen` | Termine |
| Ich erwarte | `termin.erwarten` | Termine |

Titel, Zeit und Ort eines Termins aus dem Kalender gibt der Kalender vor. work/place übernimmt sie und lässt sie dort ändern, nicht hier. Projekt, Teilnehmende und Notiz gehören zu work/place und bleiben auch, wenn der Termin verschoben wird. Eine Datei unter `Termine/` bekommen nur Termine, die in work/place angelegt sind.

## Aufgaben

| Angabe | Quelle | Ausgaben |
|---|---|---|
| Text einer Aufgabe | `aufgabe.text` | Heute und Board, Board im Projekt, Zeile in der Notiz, `Zusagen.md` |
| Frist einer Aufgabe | `aufgabe.frist` | Heute und Board, Board im Projekt, Zeile in der Notiz, `Zusagen.md` |
| Geplanter Tag einer Aufgabe | `aufgabe.geplant` | Heute und Board, Zeile in der Notiz |
| Ort der Notiz einer Aufgabe | `document.path` | Heute und Board, Board im Projekt, `Zusagen.md` |

## Veranstaltungen und Beiträge

| Angabe | Quelle | Ausgaben |
|---|---|---|
| Titel einer Veranstaltung | `event.title` | Events, `Veranstaltungen.md` |
| Ort einer Veranstaltung | `event.place` | Events, `Veranstaltungen.md` |
| Veranstalter | `event.organizer` | Events, `Veranstaltungen.md` |
| Notiz zu einer Veranstaltung | `event.note` | Events, `Veranstaltungen.md` |
| Titel eines Beitrags | `post.title` | Social Media, `Workplace Beiträge.md` |
| Text eines Beitrags | `post.text` | Social Media, `Workplace Beiträge.md` |
| Bildbeschreibung | `post_image.alt` | Social Media, `Workplace Beiträge.md` |

## Foresight

| Angabe | Quelle | Ausgaben |
|---|---|---|
| Name eines Themas oder Unterthemas | `topic.name` | Foresight |
| Name einer Quelle | `source.name` | Foresight, `Quellen.md` |
| Titel einer Studie | `study.title` | Foresight |
| Aussage einer Studie | `finding.text` | Foresight |
| Wert aus einer Studie | `finding.value` | Foresight |
| Ereignis zu einem Thema | `topic_event.text` | Foresight |

Eigener Stand, Einstufung, Spanne und Vorschläge werden bei jedem Aufruf gerechnet (`foresight_data.view`). Forschungszahlen liegen im Zwischenspeicher `data/foresight.json` und lassen sich neu laden. Eine Aussage zählt erst, wenn der Nutzer sie bestätigt hat (`finding.confirmed_on`). Herausgeber einer Studie ist ihre Quelle (`study.source_id`). Dort steht einmal, ob sie selbst Leistungen dazu verkauft und ob ihre Aussagen zu Markt (`source.for_foresight`) und Kunden (`source.for_clients`) zählen. Gewichte und Kundengruppen stehen in `config.json`, Eintrag `foresight`, Bereiche des Vaults, die nicht mitzählen, im Eintrag `foresight_folders_off`. Die Suchwörter für News stehen in `Quellen.md` und haben einen anderen Zweck: Sie wählen Überschriften aus.

## Stand, Personen und Verweise auf Dateien

| Angabe | Quelle | Bedeutung |
|---|---|---|
| Stand einer Aufgabe | `aufgabe.status` | offen, in Arbeit, wartet, erledigt, freigegeben oder entfallen. Die Spalten „Diese Woche“ und „Nächste Woche“ und die Zeiträume im Board werden aus geplantem Tag und Frist gerechnet (`tasks.periods`) |
| Personen einer Aufgabe | `task_person.role` | `does` macht es, `gets` bekommt es, `about` ist im Text genannt. Ohne `does` macht es der Nutzer selbst |
| Maßnahme aus dem Logbuch | `aufgabe.log_id` | Frist und Text stehen in der Aufgabe, das Logbuch zeigt sie an |
| Projekte eines Termins | `meeting_project` | eines mit `main`, weitere ohne |
| Ort einer Datei oder eines Ordners | `document.path` | andere Tabellen verweisen auf `document.id`. Zieht die Datei um, ändert sich nur diese Zeile |
| Favorit und Farbe auf der Seite „Dateien“ | `document.favorite`, `document.color` | stehen beim Pfad der Datei oder des Ordners und ziehen beim Verschieben und Umbenennen in work/place mit. Einen Stern können Dateien und Ordner tragen. Jeder der üblichen Ordner bekommt ihn einmal beim Öffnen der Seite, der Merker `folder_favorites` in `meta` nennt die Ordner, die schon dran waren. Benennt jemand die Datei in einem anderen Programm um, zeigt die Seite den Favoriten als „liegt nicht mehr hier“ und ändert nichts |
| Vorschlag und Nein dazu | `suggestion` | Vorschläge der KI für einen Projektplan, aus einem Gespräch und aus einem Diktat stehen hier mit Quelle, bis sie übernommen oder verworfen sind. Der Text eines Diktats steht nur in der Daily Note. Erst das Übernehmen schreibt in die Felder. Vorschläge für Projekte und doppelte Aufgaben werden gerechnet. Gespeichert wird das Nein, damit dieselbe Frage nicht wiederkommt. Das gilt auch für abgelehnte Einträge aus vorhandenen Notizen (`vault_import.py`) und aus dem Adressbuch (`contacts_import.py`, dort nur als Prüfwert ohne Namen). Alles andere daraus wird bei jedem Lesen neu ermittelt, die Datei und die Kontakte aus der Nextcloud (`contacts_sync.py`) werden nicht aufgehoben |

Der Vermerk „intern“ oder „privat“ steht nur im Kopf der Projektnotiz. Freier Text steht nur in der Notiz.

„Heute“, Board, „Nach Datum“, „Nach Kunden“ und „Nach Projekten“ lesen alle aus derselben Funktion `allTasks()` in `web/cockpit.html`. Eine Ansicht ordnet nur und speichert keine eigene Liste. Arbeitspakete ohne offene Aufgabe kommen aus `work_package` dazu (`board.cards`), solange ihr Projekt läuft. Die Zeile „Fokus“ auf „Heute“ rechnet `dayFocus()` aus denselben Listen, sie wird nicht gespeichert.

## Umzug älterer Datenbanken

`upgrade.py` ordnet eine Datenbank aus einer älteren Version einmal um. Vorher entsteht unter `System/` eine vollständige Kopie. Felder und Tabellen, die dabei wegfallen, gibt es danach nicht mehr. Eine ältere Version öffnet die neue Datenbank nicht und verändert sie nicht. Mit 2.28.0 kommen nur die beiden Spalten für Favorit und Farbe dazu (Kopie `System/kern vor 2.28.0.db`), mit 2.39.0 nur die sieben leeren Tabellen für Foresight (Kopie `System/kern vor 2.39.0.db`), mit 2.40.0 nur die leere Tabelle für Tags (Kopie `System/kern vor 2.40.0.db`). Alle übrigen Einträge bleiben, wie sie sind.
