# Glossary: German names in the code

[Contributing](../CONTRIBUTING.md) · [Beitragsregeln](../CONTRIBUTING.de.md) · [Back to the README](../README.md)

work/place started as a German app, so many files, functions and folders have German names. This page translates the most important ones. / Diese Seite übersetzt die wichtigsten deutschen Namen im Code ins Englische.

## The naming rule

- **New code gets English names.** This covers new files, functions, classes, variables, settings and tests. Use the English word from this page, so that the same thing is always called the same.
- **Existing German names stay.** Please do not rename them in a pull request. Many are used in several places at once: in the interface, the server, the tests and in people's data.
- **Folders and file names in the vault and in the data folder stay.** Existing installations and the update depend on them.

The rule covers names only. Interface texts are still needed in German and English.

## How to read the names

- Umlauts are written out: `ae` = ä, `oe` = ö, `ue` = ü, and `ss` often stands for ß. `aendern` is “ändern” (to change).
- Many names mix both languages, for example `load_zusagen` (load commitments).
- In `web/cockpit.html`, functions that belong together share a short prefix, for example `kt` for `Kontakte` (contacts) or `db` for the database page.

## Program files

| File | Meaning | What it does |
|---|---|---|
| `foresight.py` | foresight (UI: „Foresight“) | compares topics in the user's work with client studies, market and research; calculates only |
| `foresight_data.py` | foresight data: topic (UI: „Thema“), source („Quelle“), study („Studie“), finding („Aussage“), topic event („Ereignis“), forecast („Vorhersage“) | the tables behind Foresight and what its page shows |
| `analyse.py` | analysis | knowledge graph and radar, reads only |
| `aufgaben.py` | tasks | gives every task one home note and one ID |
| `bilanz.py` | work summary | what happened on which project and when, reads only |
| `cockpit.py` | cockpit (former app name) | reads the vault, writes in a few narrow cases |
| `daten.py` | data | data layer that reads one Markdown file per item |
| `dokfenster.py` | document window | the editor window of the desktop app |
| `einrichtung.py` | setup | setup assistant and export package |
| `einsortieren.py` | file away | sorts uploaded inbox files into projects |
| `github_update.py` | update (UI: „Nach Update suchen“) | finds, downloads and checks the latest release on GitHub |
| `update_every`, `tick_update` | update interval (UI: „Automatisch nach Updates suchen“) | `daily`, `weekly`, `monthly` or `off`; looks and reports, never installs |
| `calendar_feed.py` | calendar in ICS format | reads calendar subscriptions, exported calendar files and event feeds; series and time zones are calculated by `icalendar` and `recurring-ical-events` |
| `mail_file.py` | saved email | reads `.eml` and `.msg` from the inbox: subject, people, date, text, names of attachments |
| `release_notes.py`, `release_seen` | what’s new (UI: „Neuerungen ansehen“) | shows the changes once after an update, taken from `LIESMICH.md`; `release_seen` in the state file is the last version shown |
| `hinweis.py` | hint | hint of the day |
| `kern.py` | core | SQLite database for organisations, people, projects and meetings |
| `lernen.py` | learning | rules learned from the user's corrections |
| `mobil.py` | mobile | status file and inbox through a synchronised folder |
| `neu.py` | new | bin, bulk actions and other later additions |
| `quellen.py` | sources | search terms, topics and region in `Quellen.md`, testing an address |
| `source_list.py` | source list (UI: „Quellen und KI“) | the sources in the database, what each is used for, the one-time move out of the notes and the lists written back for reading |
| `quellenvorschlag.py` | source suggestion | AI suggestions for news, events, topics and institutions with studies |
| `vault_import.py`, `web/vault-import.js` | import (UI: „Vorhandene Notizen übernehmen“, „Übernahme“) | reads an existing vault once and suggests organisations, projects and people for the database |
| `org_logos.py`, `web/org-logos.js` | logos of organisations (UI: „Logos holen“) | reads the website of an organisation, shows the logos found there and keeps the one the user accepts |
| `contacts_import.py`, `web/contacts-import.js` | contacts import (UI: „Kontakte importieren“) | reads a vCard or CSV file from an address book and suggests new and changed contacts |
| `contacts_sync.py`, setting `contacts_sync` | contacts sync (UI: „Automatisch aus deiner Nextcloud“) | reads the address book of a Nextcloud over CardDAV, changes nothing there; the result are suggestions |
| `secret_store.py` | key store (UI: „Schlüsselspeicher“) | keeps passwords in Credential Manager or Keychain, never in a file |
| `unterwegs.py` | on the go | phone app through the user's own web space, end-to-end encrypted |
| `project_card` in `unterwegs.py`, setting `phone_private_projects` | project card for the phone | what the phone shows about one project: reasons, tasks, people, planned and past steps with title and date; private projects only if switched on |
| `report`, `comingUp`, `timeline`, `followCard` in `unterwegs/app.js` | short report, „Was kommt“, „Zeitlicher Verlauf“, follow-up question | parts of the phone pages, computed on the phone from the project cards |
| `vorlagen.py` | templates | Word and PowerPoint templates, document creation, PDF export |
| `vorschlag.py` | suggestion | suggestions that the user confirms |
| `landmarks.py`, `web/landmarks.js` | moments (UI: „Momente“) | turning points found in the notes, and their pictures for the time travel |
| `headline`, `reason` in `landmarks.py` | title, reason of a moment (UI: „Warum hier?“) | the sentence that names a moment, and why it was chosen |
| `document_author.py`, `worked_on` in `bilanz.py` | who saved a document last, day of the last work on it | read out of the file itself, the date of the file does not count |
| `document_peek.py` | look into a document (UI: „Warum hier?“, „Erste Seite“) | heading and first sentences of a file with a cryptic name, read only, nothing stored |
| `unclear` in `landmarks.py` | unclear title | last check of a title from the AI, such a moment is not shown |
| `goals_of` in `bilanz.py`, `web/goal-view.js` | goals (UI: „Ziel“, „Fernrohr“) | goals of a project, shown as islands behind the summit |
| `LM.highlights`, `LM.LANES` | success (UI: „Erfolge“), made („Gestaltet“), shaped („Geprägt“), low („Tiefpunkte“), special („Besonderes“) | the five lanes of the milestones view (internally still `galaxie`): what stands out across all projects |
| `LM.SPANS` | span (UI: „je Woche, Monat, Jahr“, „Alle Jahre“) | period for which the most important moments are chosen |
| `LM.sky` | celestial bodies (UI: „Himmelskörper“) | sun, planet, comet, black hole, moon and Earth, plus the flying saucer of the user |
| `LM.bodies` | bodies on the star map (UI: „Himmelskörper“, all others „kleine Sterne“) | picks the most important moments, spread out; computed, never stored |
| `project_plan.py`, `web/project-window.*` | project plan (UI: „Projektmanagement“, „Projektplan“) | planning and status of a project: tables, checks, suggestions, export as Markdown, and the window |
| `plan_ai.py` | AI for the project plan | prompt and reading of the answer |
| `work_package`, `milestone` | work package (UI: „Arbeitspaket“), milestone („Meilenstein“) | section of the work with its own result; a date by which packages are done |
| `journey`, `plan_marks` | the project plan as the interactive views need it | goals, milestones and packages for project trail, telescope, time travel and game |
| `tasks.py`, `task_person` | tasks, people of a task (UI: „Macht“, „Bekommt“, „Betrifft“) | the one place that changes tasks; the roles `does`, `gets` and `about` |
| `tasks_note.py` | tasks in notes (UI: „Aufgabe: Notiz sagt etwas anderes“) | takes over new tasks once, writes the line of a task, finds differences |
| `note_steps.py` | numbering while a note is open | keeps the numbers work/place adds to a note when the open editor saves its older text |
| `gap_ideas.py` | gaps, suggestions from notes (UI: „Zu ergänzen“, „aus deinen Notizen“) | the AI reads passages of the daily notes and suggests missing details of organisations, people and projects; stores nothing itself |
| `note_findings.py` | from notes (UI: „Aus Notizen“) | suggestions from lines that were not entered in work/place; stores only the answer |
| `conversation.py`, `web/conversation.js`, `talks`, `talk_…` | conversation (UI: „Gespräch“, „Gespräche aufnehmen“) | records a meeting, writes the transcript, tells speakers apart and turns the answers of the user into tasks, meetings and notes |
| `dictation.py`, `web/dictation.js`, target `smart`, `dc…` | dictation (UI: „Einsprechen“, „Vorschläge aus Diktaten“) | sorts a spoken text into suggestions (task, meeting, document, note), the user decides. Cards and saving come from `conversation.py` |
| `web/shared.js`, `web/shared.css`, `FRAME`, `FRAME_ACT` | shared window frame (UI: every dialog, „Abbrechen“, „Speichern“) | the one window, message and dictation button for all pages; `FRAME` holds what differs on a page, `werkzeuge/tests/sharedtest.py` fails if a page brings its own |
| `voiceStart`, `micBtn`, `VOICE` | recording into a field or window (UI: „Einsprechen“) | the one recording for all pages with one look and one word |
| `undoToast`, `undoable`, `trashIt` | delete and take back (UI: „In den Papierkorb“, „Rückgängig“) | deletes without a question and always offers to take it back; a question only comes before large consequences |
| `Note`, `turns`, `consent`, `keep_days` in `conversation.py` | note of a conversation, contributions (UI: „Beiträge“), consent („Zustimmung“), period („Ton aufbewahren“) | the note in the vault is the only place of the text; the sound waits in the data folder until the period ends |
| `speech_worker.py`, `worker` | own process for speech work | tells speakers apart and runs Parakeet beside the app, so that the pages stay usable |
| `file_versions`, `versions`, `file_back` | earlier states of a file (UI: „Frühere Stände“) | lists the copies made before each change and puts one back; stores nothing of its own |
| `made_from`, `listing` | files made from a conversation; all conversations | a translation moves along with its conversation |
| `filing.py`, `place`, `guess`, `relink`, `hold` | where a file lies (UI: „Speichern in“, „Verschieben …“) | suggests a folder, moves a file and lets the links follow; some files stay where they are |
| `file_history.py`, `events`, `bulks`, `understand` | what happened to files (UI: „Verlauf“, „neu“) | reads folders, times and the log, stores nothing; many files at once are one transfer; a spoken question becomes kind, day and words |
| `favorite`, `color` of `document`; `marks`, `mark`, `MARK` | favourite of a file or folder, colour of a folder (UI: „Favoriten-Dateien“, „Favoriten-Ordner“, „Farbe“) | stand in the database at the path of the file or folder and move along with it |
| `give_name`, `folder_keep`, `link_forms`, `former` | rename (UI: „Umbenennen“) | gives a file or folder another name and lets the links follow; says why a folder keeps its name; knows the earlier paths of a file |
| `web/foresight.js`, `fsPage` | foresight page (UI: „Foresight“ with „Blick nach vorn“, „Neu für dich“, „Themen“, „Auswertung“, „Quellen“, „Messung“) | draws what `foresight_data.view` returns, calculates nothing itself |
| `study_search.py` | search for studies (UI: „Studien suchen“, „Neu für dich“, „Übernehmen“, „Nicht wichtig“) | the AI searches by topic and client group, the app reads every quote in the source again, the result is a study with unconfirmed findings |
| `topic_ideas.py` | ideas of the AI for one topic (UI: „Vorschläge der KI“, „Offene Punkte“, „Fortbildung“, „Mögliche Angebote“) | wait in the table `suggestion` with `target_table` „topic“ until the user answers |
| `topic_words.py` | words, English terms and subtopics the AI proposes for a topic, and new topics from frequent words (UI: „Mit KI ergänzen“, „Themen von der KI vorschlagen lassen“) | kept in memory only until the user takes them with `foresight_data.extend` |
| `proposals`, `refuse_topic` | proposed topics (UI: „Vorschläge aus deinem Vault“) | from the topics under „Quellen“, from tags and from German names of a field of work in the text (`FIELD`), without the AI; everyday words (`EVERYDAY`) and places stay out; a no is stored like every other no in `suggestion` |
| `web/files-page.js`, `fpMount` | folders, history and preview (UI: „Dateien“, „Projekte › Dokumente“) | the one view for finding files, used wherever files of a folder are shown |
| `web/avatar-styles.js`, `avatar_style`, `porcelain`, `watercolor` | drawing style of the figures (UI: „Zeichenstil“, „Porzellan“, „Aquarell“) | how people, fox, owl and robot are drawn, with hand, party hat and sunglasses in the same style |
| `web/radar-views.js`, `peopleCircle`, `customerTiles`, `customerWarmth`, `customerYear` | radar pictures (UI: „Radar › Beziehungen“, „Radar › Kunden“, „Verlauf über 12 Monate“) | the circle with four rings, the four tiles by weight and warmth, the list beside them and the year of a customer |
| `web/effect-field.js`, `effortField`, `effortRows`, `projectResults`, `effortFindings`, `topicStrip` | effort and results (UI: „Insight › Einsatz und Ergebnis“) | every project as a point: effort in entries to the right, results upwards, the trail from the period before. Counted on display, never stored |
| `frozen`, `written` in `filing.py` | files that stay as they are | an issued invoice, a sent offer, a file written from the database |
| `web/folders.js`, `folMount` | folders of the vault as a tree (UI: „Alle Ordner“, „Anderer Ort …“) | the same tree for choosing, moving and browsing |
| `web/document-order.js`, `docOrder`, `docOrderSet`, `docMenu`, `wpOrder` | order for a document (UI: „Dokument erstellen“) | the one window for every document made by the AI, from the menu (`docMenu`) or for the open project (`wpOrder`) |
| `web/entry-windows.js`, `entryWin`, `personWin`, `ENTRY` | window of an entry (UI: „Neue Aufgabe“, „Neuer Termin“, „Neue Person“ …) | one window each for person, task, appointment, organisation and project; `ENTRY` holds what differs per page |
| `entries.py`, `similar`, `names_ok`, `same_as` | similar names (UI: „Gibt es diese Person schon?“) | asks before a person is created who is nearly called like somebody known |
| `web/people-picker.js` | field for several people (UI: „Beteiligte“) | the same field with suggestions wherever people are chosen |
| `web/parts.js`, `foldRows`, `foldToggle`, `FOLD`, `balanceCols`, `emptyLine` | fold, balance columns, empty line (UI: „5 mehr“, „Weniger zeigen“, „Noch leer“) | cards in two columns on the client page and in the project overview: two entries first, the rest folded, empty cards in one line |
| `web/parts.js`, `fileRow`, `fileMenu`, `FILE`, `uploadFiles`, `noteField`, `suggestBtns` | shared parts (UI: row of a file with ⋯, upload, „Notiz“, buttons of a suggestion) | drawn in one place for all pages; `FILE` holds what differs per page |
| `web/templates.js`, `tplChoice`, `tplRowHTML` | choice of a template (UI: „Vorlage“) | the same choice wherever a document is ordered |
| `web/meeting-prep.js`, `prep_info`, `prep_start` | meeting preparation (UI: „Termin vorbereiten“) | what is said about a meeting becomes a briefing, a document or both |
| `client_folder`, `client_templates` | template folder of an organisation (UI: „Vorlagen“) | exactly one folder for each organisation, reached from every page |
| `docs_open` | documents still being made | a file is not moved while the AI makes a document from it |
| `assign`, `talk_assign`, `revise` | put a conversation into a project (UI: „Projekt“ im Gespräch) | moves the note, its link in the daily note and the open suggestions |
| `meet`, `group` | symbol for a conversation with several people | at least two people in every design set; the microphone means speaking alone |
| `install_sherpa`, `fetch` | component for telling speakers apart | loaded once when the first conversation is transcribed |
| `task_match.py`, `suggestion` | sort tasks (UI: Board › „Zu ordnen“, view `sort`) | suggests projects and tasks to merge; stores only what was rejected |
| `events_posts.py`, `event`, `post` | events (UI: „Veranstaltungen“), posts („Beiträge“) | events and social media posts in the database, and the notes written from them |
| `take_over.py`, `upgrade_tasks.py` | take over, upgrade | one-time move of tasks, promises, events and posts to 2.7.0 |
| `meeting_project`, `document` | projects of a meeting, path of a file | one main project and further ones; one row per file or folder others point to |
| `task_split.py` | split tasks (UI: „Aufteilen“) | turns one line with several tasks into one line each, keeps person, due date and source |
| `news_summary.py`, `routinen/newssummary.md`, `newsSum`, `infoHTML` | news summary (UI: „Zusammengefasst“, „News zusammenfassen“) | the main topics of the last five days, written by the AI once a day; kept in `data/news-summary.json`, shown only on „Heute“ |
| `newsClients`, `newsAbout` | news about a client (UI: „Kundennews“, „News zum Projekt“) | the only place that decides which client an item is about; compares whole names and whole codes |
| `picked`, `heroBox`, `HERO` | picked item, detail panel (UI: „Ausgewählt“) | the item chosen on „Heute“ (`task`, `news`, `event`, `day`, `hint`, otherwise a calendar entry), its details and buttons |
| `bPick`, `boardHero`, `bList`, `BL` | picked task, detail panel and lists on the board (UI: „Board“) | sections (`bFold`), filter (`bFilter`) and sorting (`bSort`) live only in the open window |
| `past_day`, `dayRec` | past day (UI: „Nachtrag einsprechen“) | a dictation for an earlier day goes into the daily note of that day |
| `allTasks`, `bView` | all tasks, view (UI: „Kanban“, „Nach Datum“, „Nach Kunden“, „Nach Projekten“) | the one list all task views read; `wait` marks what others owe the user (UI: „Du wartest auf“) |
| `package_task.parent_nr`, `package_meeting` | subtask (UI: „Unteraufgabe“), meeting („Termin“) | a task below another task of the same package; an appointment that belongs to a package |
| `overview`, `report` in `project_plan.py` | overview, report | progress of all projects for status page and calendar; facts of one plan for documents |
| `schema.py` | tables of the database | the one place where all tables, triggers and the version number of the database stand |
| `upgrade.py` | upgrade (UI: „Umstellung“) | moves a database of an older version once to the tables of today, after a complete copy |
| `project_basics.py` | shared helpers for project data | new ids, comparison of names, state and percentage of a task |
| `privacy.py`, `forget` | data deletion (UI: „Daten endgültig löschen“) | removes a person from the database for good, the name becomes „Gelöschte Person“ with a number |
| `organisation_tag`, `tag_hints`, `refused` | tag of an organisation (UI: „Tags“), found tags („Vorschläge“), rejected or removed tag | given by the user only; what notes and projects contain is a suggestion |
| `zugehoerig`, `former` | membership (UI: „Gehört zu“, „Früher“) | person at an organisation with position and period, `main` marks the current main employer |
| `alias.kind` | name or keyword (UI: „weitere Namen“, „Termine erkennen an“) | another spelling of a name, or a word that recognises the meetings of a project |
| `contract`, `contracts.py`, `web/contracts.js` | contract (UI: „Auftrag“, menu item „Controlling“) | agreement with a client: term, folder, deadlines; the name in the interface is `PAGE_NAMES` |
| `project_status.py`, `phase`, `paused` | status (UI: „Status“, „Pausiert“) | the one status of a project, from idea to closing; paused is a switch |
| `step` of a contract | status of a call-off | only for call-offs of a framework contract, the main contract follows the project |
| `controlling.py` | controlling (UI: „Controlling“) | figures over all projects, documents by year and client, start values for new projects |
| `backlog`, `utilisation` | order backlog (UI: „Auftragsbestand“), utilisation („Auslastung“) | agreed and not yet invoiced; booked hours compared with a target |
| `kind` of an `invoice` | interim, final or single invoice (UI: „Zwischenrechnung“, „Schlussrechnung“, „Einzelrechnung“) | the final invoice deducts every payment received |
| `own_text` | own wording of an invoice line | otherwise a draft follows the name of the package |
| `tender_kind` | award procedure (UI: „Vergabe“) | how the client awards the contract, part of the offer |
| storage rule | „Speicherregel“ | every value in one field, every file in one place, see [storage.md](storage.md) |
| `strands.py`, `strand` | strand (UI: „Strang“) | a thread within a project with role, status, packages and tasks |
| `facts_now`, kind `frame` of a `log_entry` | what applies now (UI: „Was jetzt gilt“, „Rahmen“) | decisions, terms and open questions of the log without an end date |
| `periods`, `taskDay`, `taskLate` | period (UI: „Diese Woche“, „Nächste Woche“ …), day a task is worked on, overdue | the planned day comes first, then the due date; limits only in `tasks.periods` |
| `board.py`, `web/project-board.js` | board (UI: „Board“) | packages or tasks as cards in columns |
| `consistency.py` | consistency check (UI: „Prüfung“) | finds references, sums and statuses that do not match, and repairs them after a click |
| `project_metrics.py` | figures of a project | progress and planned progress from the work packages |
| `web/project-desk.*` | project page (UI: „Schreibtisch“) | the page of one project with its areas, the row of favourites and the overview „Alle Projekte“ |
| `web/project-actions.js`, `PAGE_ACTIONS` | action row (UI: „Einsprechen“ and the violet buttons) | dictation, AI tasks and undo for each page of a project |
| `project_log.py` | project log (UI: „Logbuch“, „Verlauf“) | readable history of a project, computed from the change log and `log_entry` |
| `PLAN_DRAFTS` | draft (UI: „Pakete vorschlagen“, „Lücken suchen“ …) | what the AI prepares for one page of the project, always as suggestions |
| `project_fill.py`, `fill` | fill (UI: „Aus Notizen füllen“) | what the vault already says about a project becomes suggestions for its fields |
| `project_fill.gather`, `missed`, `reading` | what was read (UI: „Gelesen“), what was left out (UI: „Nicht oder nur teilweise gelesen“) | the sources the AI got for filling, and those it did not get or not completely |
| `note_highlights.py`, `highlights` | highlights (UI: „Aus den letzten Notizen“) | telling lines of the latest notes about a project, quoted, read each time and never stored |
| `event_ignore`, `optional_meetings` | ignore (UI: „Ignorieren“, „Wieder zeigen“) | a title in the setting `optional_meetings`; with „=“ in front it has to match the whole title |
| `related_notes`, `mentions` | notes that lie elsewhere (UI: „liegt bei“, „Vorbereitung“) | pointers to conversations and preparations about a project; a mention in a daily note changes nothing in the data |
| `origin` | source of a suggestion (UI: small line below it) | title of the note or document the AI took an entry from |
| `goal`, `indicator`, `measurement` | goal (UI: „Ziel“), indicator („Messgröße“), measurement („Messwert“) | what should be achieved, how it is measured, and the measured values |
| `baseline`, `target`, `planned_days` | baseline (UI: „Ausgangswert“), target („Zielwert“), person-days („Personentage“) | fields of indicator and work package |
| `objective` | goal of the project (UI: „Ziel des Projekts“) | the one sentence shared by the plan and the pin board |
| `offer.py`, `web/project-window.*` | offer (UI: „Angebot“), costing („Kalkulation“) | price from days, daily rate and expenses; the text of the offer and of the time sheet |
| `document_version` | version (UI: „Version“) | an offer, change request, time sheet or report as it was when it was saved |
| `time_entry`, `effort` | effort (UI: „Aufwand“), time sheet („Leistungsnachweis“) | days worked per package, and what is still needed |
| `time_booking.py`, `web/reporting.js` | booking of hours (UI: „Reporting“) | duration, rounding, week and month, reading of a spoken sentence |
| `kind` of a `work_package` | package (UI: „Arbeitspaket“), category („Kategorie“) | one tree for offer, board and booking; hours are booked on the lowest level |
| `rate` | rate (UI: „Satz“) | price per hour or day, optionally per person or category, with a validity |
| `call-off` | call-off (UI: „Abruf“) | contract below a framework contract („Rahmenvertrag“), uses its rates |
| `change_request`, `change_requests.py` | change request (UI: „Änderungsantrag“) | old and new state side by side; the consent of the client („Zustimmung“) changes the plan |
| `baseline` of a contract | agreed plan (UI: „Vereinbarter Plan“) | frozen state of the packages at the time of an agreement |
| `invoice`, `invoices.py` | invoice (UI: „Rechnung“), draft („Entwurf“), cancellation invoice („Stornorechnung“) | lines with their origin, number, payment |
| `e_invoice.py` | electronic invoice (UI: „E-Rechnung“) | XRechnung as UBL 2.1 |
| `invoice_sender` | own details (UI: „Deine Angaben für Rechnungen“) | setting, stands only in the local `config.json` |
| `evidence`, `evidence.py` | evidence (UI: „Nachweis“) | certificate, declaration, guarantee or insurance with validity |
| `project_finance.py` | plan and actual (UI: „Plan und Ist“) | agreed, done, invoiced, expected in the end |
| `web/billing.js` | billing pages (UI: „Sätze und Abrechnung“, „Plan und Ist“, „Änderungen“, „Rechnungen“, „Nachweise“) | pages of a contract about money |
| `day_rate_cents`, `client_budget_cents` | daily rate (UI: „Tagessatz“), client's budget („Projektbudget des Kunden“) | own fee, never part of a report or picture; money the client has for the project |
| `log_entry` | log entry (UI: „Logbuch“) | risk, decision, change or open question |
| `evaluation`, `lesson` | assessment (UI: „Auswertung“), lessons learned („Erfahrungen“) | four questions about the result; internal notes for the next project |
| `project_reports.py`, `word_file.py` | reports, Word file | text of change request and final report; writes Word files, also into an own template |
| `project_picture.py`, `web/project-picture.*` | project views (UI: „Evaluation › Ansichten“) | line map, matrix, network and relief of one project |
| `picture_entry` | workstream (UI: „Arbeitsstrang“) | packages with the same name form one line; own choice of strand for an entry, or kept out of the presentation |
| `suggestion` | suggestion (UI: „Vorschlag“) | proposed entry of the plan, stored but without effect until accepted |
| `web/game-objects.js` | game objects | pictures of the moments for each design set of the game |
| `web/spiel.js` | game | the game inside the time travel view |
| `web/sources.js` | sources (UI: „Quellen und KI“) | the list by origin with the five symbols, suggestions and the source window |
| `topics.py`, `web/topics.js` | topics (UI: „Themen“) | fields of work, regions and the optional news search |
| `web/fields.json` | fields of work (UI: „Arbeitsfelder“) | catalogue: topics, search terms and trade sources per field of work |
| `web/places.json` | places | German towns and postcodes with coordinates (GeoNames) |
| `web/zeitreise.js` | time travel | timeline of all projects and of one project |

## Folders in the repository

| Folder or file | Meaning |
|---|---|
| `routinen/` | routines: the prompts for recurring AI runs |
| `vorlagen/` | templates: files for a new vault |
| `unterwegs/` | on the go: the phone app and its server script |
| `web/bilder/`, `website/bilder/` | images |
| `web/handbuch/` | images for the manual |
| `werkzeuge/` | tools: privacy check, demo data, tests |
| `werkzeuge/datenschutz_pruefung.py` | privacy check |
| `werkzeuge/catalog_check.py`, `data_catalog.json` | data catalog: every value with its meaning and its one place |
| `werkzeuge/tests/regeltest.py` | rule tests |
| `werkzeuge/tests/teststand.py` | test bench: starts the app on a throwaway copy |
| `website/bauen.py` | build: generates the website |
| `LIESMICH.md` | read me: German guide with the release notes |
| `Installieren.cmd`, `Deinstallieren.cmd` | install, uninstall |

## Folders in the vault

These names belong to people's data and never change.

| Folder | Meaning |
|---|---|
| `Artefakte` | artefacts: results and deliverables of a project |
| `Dokumente` | documents |
| `Gespräche` | conversations: meeting notes |
| `Organisationen` | organisations |
| `Papierkorb` | bin |
| `Personen` | people |
| `Projekte` | projects |
| `Tage` | days: daily notes |
| `Termine` | meetings, appointments |
| `Vorlagen` | templates |

## Words in function names, settings and the database

### Things

| German | English |
|---|---|
| `ampel` | traffic light, status colour |
| `ansicht` | view |
| `aufgabe`, `aufgaben` | task, tasks |
| `beteiligte` | participants, people involved |
| `bild`, `bilder` | image, images |
| `datei`, `dateien` | file, files |
| `datenbank` | database |
| `diktat` | dictation |
| `eingang` | incoming items, inbox |
| `eintrag` | entry |
| `fehler` | error |
| `fenster` | window |
| `frist` | due date |
| `handbuch` | manual |
| `kalender` | calendar |
| `ki` | AI |
| `kontakt`, `kontakte` | contact, contacts |
| `kunde`, `kunden` | client, clients |
| `leiste` | bar |
| `notiz`, `notizen` | note, notes |
| `ordner` | folder |
| `pfad` | path |
| `protokoll` | change log |
| `quelle`, `quellen` | source, sources |
| `rolle` | role |
| `schluessel` | key |
| `seite` | page |
| `sicherung` | backup |
| `spiegel` | mirror: Markdown files generated from the database |
| `termin`, `termine` | meeting, meetings |
| `titel` | title |
| `typ` | type |
| `umfeld` | environment around a client or topic |
| `verweis` | link, reference |
| `vorschau` | preview |
| `woche` | week |
| `zeile`, `zeilen` | line, lines |
| `ziel` | target |
| `zusage`, `zusagen` | commitment, commitments |

### Actions

| German | English |
|---|---|
| `abgleich` | sync, reconcile |
| `ablegen`, `ablage` | file away, filing |
| `aendern` | change |
| `anlegen` | create |
| `anmelden` | sign in |
| `aufraeumen` | clean up |
| `bauen` | build |
| `einrichten` | set up |
| `entschluesseln`, `verschluesseln` | decrypt, encrypt |
| `koppeln` | pair (a phone) |
| `laden` | load |
| `lesen` | read |
| `loeschen` | delete |
| `merken` | remember |
| `oeffnen`, `schliessen` | open, close |
| `pruefen`, `pruefung` | check |
| `schreiben` | write |
| `senden` | send |
| `sichern` | back up |
| `speichern` | save |
| `suche`, `suchen` | search |
| `uebernehmen` | apply, accept |
| `umbenennen` | rename |
| `verschieben` | move |
| `zurueck` | back, undo |
| `zusammenfuehren` | merge |

### States and small words

| German | English |
|---|---|
| `alt`, `neu` | old, new |
| `doppelt` | duplicate |
| `erledigt`, `fertig` | done, finished |
| `erstellt`, `geaendert`, `geloescht` | created, changed, deleted |
| `gleich` | same |
| `heute` | today |
| `geprägt` | shaped (mark set by the user) |
| `leer` | empty |
| `mit`, `ohne` | with, without |
| `offen` | open |
| `zusammenführen` | merge (`merge_orgs`, the entry that goes is `drop`, the one that stays is `keep`) |
| `Aussehen` | look (`Glass.look`, `data-look`) |
| `Hintergrund` | background (`glass_background`), the picture behind the panels |
| `Glas` | glass (`glass_strength`: 0 clear, 100 frosted) |
| `Symbole` | icon set (`icon_set`) |
| `weg` | gone, removed (also: path, way) |
| `year`, `client_year`, `yearCard` | twelve months of a customer (UI: „Verlauf über 12 Monate“), mentions per month, oldest first |

A word is missing? Please add it to this page in your pull request.
