# Wo welche Angabe steht

[Zurück zur README](../README.de.md) · English summary: every value is stored in one field and every file in one place. All views, documents and exports read it from there. `werkzeuge/tests/storagetest.py` checks this table.

## Die Regel

1. **Eine Angabe steht in genau einem Feld der Datenbank.** Seiten, Berichte und Dokumente lesen sie von dort und speichern keine Kopie.
2. **Eine Datei liegt an genau einem Ort.** Andere Seiten, auch Controlling › Dokumente, verweisen auf sie.
3. **Summen werden gerechnet, nie gespeichert.** Für jede Kennzahl gibt es genau eine Funktion.
4. **Festgehaltene Stände sind erlaubt, wenn sie ein Datum tragen und sich nicht mehr ändern.** Es gibt vier: eine festgehaltene Version eines Angebots oder Berichts, die Sätze eines Vertrags ab der Zusage, eine gestellte Rechnung und der vereinbarte Plan.
5. **Sicherungen, Papierkorb, Protokoll und die Markdown-Dateien aus der Datenbank sind Ausgaben.** work/place liest sie nicht als Quelle.

Wer eine neue Spalte anlegt, trägt sie in `werkzeuge/tests/storagetest.py` ein: als Quelle mit allen Ausgaben (dann auch in die Tabelle hier) oder mit dem Grund, warum sie keine ist. Ohne Eintrag schlägt der Test fehl.

Der Datenkatalog `werkzeuge/data_catalog.json` führt alle Felder der Datenbank, auch Kontakte, Termine und Aufgaben, dazu die Einträge in `state.json`, die Einstellungen und die Dateien im Datenordner. Je Eintrag nennt er die Bedeutung und was damit geplant ist: bleibt (`keep`), zieht um (`move`) oder entfällt (`drop`). `werkzeuge/catalog_check.py` vergleicht ihn mit dem Programm und weist jede Abweichung zurück. Änderungen am Datenkatalog gibt der Inhaber frei.

## Angaben zum Projekt

Der Test ändert jede dieser Quellen einmal. Der neue Wert muss in allen genannten Ausgaben stehen, der alte darf in keiner mehr stehen, und der neue Wert darf in der Datenbank nur in diesem einen Feld vorkommen.

| Angabe | Quelle | Ausgaben |
|---|---|---|
| Projektname | `projekt.name` | Projektseite, Angebot, Projektplan, Controlling, Rechnung, Leistungsnachweis |
| Name des Kunden | `organisation.name` | Projektseite, Angebot, Projektplan, Controlling, Leistungsnachweis |
| Name einer Person | `person.name` | Projektseite, Angebot, Projektplan, Leistungsnachweis |
| Rolle im Projekt | `beteiligt.rolle` | Projektseite, Angebot, Projektplan |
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
| Was jetzt gilt | `valid_fact.text` | Projektseite, Projektplan |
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

Der Entwurf einer Rechnung ist kein festgehaltener Stand. Bezeichnung und Umsatzsteuer liest er aus dem Projekt. Ändert sich dort ein Preis, ein Satz oder ein Anteil, nennt der Entwurf den neuen Betrag und lässt sich erst stellen, wenn er übernommen ist.

## Dateien

| Datei | Ort | Verweis in |
|---|---|---|
| Angebot, Bericht, Leistungsnachweis | Ordner des Auftrags oder „Dokumente“ im Projekt | `document_version.file_path` |
| Rechnung, E-Rechnung, PDF | Ordner des Auftrags oder „Dokumente“ im Projekt | `invoice.file_path`, `xml_path`, `pdf_path`, `sheet_path` |
| Nachweis | dort, wo die Datei abgelegt wurde | `evidence.file_path` |
| AGB, Vorlagen und Nachweise für alle Projekte | eigener Ordner „Controlling“ im Vault mit Unterordnern | keine Angabe in der Datenbank, der Ordner ist die Quelle |

## Einstellungen

| Angabe | Quelle | Bedeutung |
|---|---|---|
| Name und Firma | `config.json`, Einstellungen › Profil | Absender auf Angebot und Rechnung |
| Anschrift, Steuernummer, Bankverbindung | `config.json`, Einstellungen › Controlling › Rechnungen | Absender auf der Rechnung |
| Sätze, Zahlungsziel, Rundung und weitere Startwerte | `config.json`, Einstellungen › Controlling | Startwert beim Anlegen, danach gilt der Wert im Projekt |
| Gemeinsamer Ordner für AGB, Vorlagen und Nachweise | `config.json`, Einstellungen › Controlling › Ordner | leer heißt: der Ordner „Controlling“ neben den Projekten |

## Zwei Stellen zum Bearbeiten, eine Quelle

Diese Angaben lassen sich auch in der Notiz ändern, weil der Vault mit anderen Programmen lesbar bleiben soll. work/place gleicht beide Stellen ab. Wurden beide seit dem letzten Abgleich verschieden geändert, gilt die genannte Quelle.

| Angabe | Quelle | Zweite Stelle |
|---|---|---|
| Ziel des Projekts | `project_plan.objective` | Abschnitt „Ziel“ in der Projektnotiz |
| Stand | Abschnitt „Stand“ in der Projektnotiz | `current_state` hält jeden Wortlaut mit seinem Tag fest, daraus entsteht der Verlauf |
| Text, Frist und Haken einer Aufgabe | Zeile in der Notiz | `aufgabe` in der Datenbank |
| Kunde, Status und Beteiligte im Kopf der Projektnotiz | Datenbank | Kopf der Notiz |

Der Vermerk „intern“ oder „privat“ steht nur im Kopf der Projektnotiz.

„Heute“, Board, „Nach Datum“, „Nach Kunden“ und „Nach Projekten“ lesen alle aus derselben Funktion `allTasks()` in `web/cockpit.html`. Eine Ansicht ordnet nur und speichert keine eigene Liste.

## Spalten älterer Versionen

Diese Spalten bleiben, damit eine ältere Version die Datenbank noch öffnen kann. work/place schreibt dort nichts Neues hinein und liest sie nicht: `work_package.strand`, `picture_entry.strand`, `team_member.role`, `project_plan.contract_type`, `project_plan.expenses_cents`, `project_plan.cap_cents`, `project_plan.vat_percent`, `project_plan.order_number`, `project_plan.funding_code`, `project_plan.offer_number`, `project_plan.offer_date`, `project_plan.offer_valid_until`, `project_plan.offer_hide`, `project_plan.offer_template`, `project_plan.billing_type`, `project_plan.day_rate_cents`. `time_entry.days` wird für 2.3.0 mitgeschrieben und nicht gelesen.
