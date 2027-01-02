"""The database of work/place: every table with every column, in one place. Nothing else in the app creates or changes a table.

A new database is built from here. A database of an older version is brought to this state once by upgrade.py. The meaning of
each column stands in werkzeuge/data_catalog.json, the rules in docs/storage.md.

- Every value stands in exactly one column. Amounts are whole cents, times are whole minutes, sums are calculated and never stored.
- People, organisations, packages, strands and contracts are connected by id only.
- A person belongs to an organisation in zugehoerig and works in a project in team_member, both with a period.
- A task has one state (aufgabe.status). A promise is a task with people in task_person: who does it, who gets it. Nobody named: the user does it.
- A path of a note or file stands once, in document.
"""

VERSION = 300                       # PRAGMA user_version. Goes up with every change of a table, together with a step in upgrade.py

SCHEMA = """
-- People, organisations, projects, meetings, tasks
CREATE TABLE meta (
  k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE organisation (
  id TEXT PRIMARY KEY, name TEXT NOT NULL CHECK (length(trim(name)) >= 2),
  art TEXT NOT NULL DEFAULT 'kontakt' CHECK (art IN ('kunde','interessent','partner','netzwerk','kontakt','intern')), kurz TEXT NOT NULL DEFAULT '',
  region TEXT NOT NULL DEFAULT '', ort TEXT NOT NULL DEFAULT '', adresse TEXT NOT NULL DEFAULT '', website TEXT NOT NULL DEFAULT '', telefon TEXT NOT NULL DEFAULT '',
  email TEXT NOT NULL DEFAULT '', notiz TEXT NOT NULL DEFAULT '', erstellt TEXT, geaendert TEXT, geloescht TEXT, kundenstatus TEXT NOT NULL DEFAULT '',
  wiedervorlage TEXT NOT NULL DEFAULT '', nr INTEGER);
CREATE TABLE person (
  id TEXT PRIMARY KEY, name TEXT NOT NULL CHECK (instr(trim(name), ' ') > 0), email TEXT NOT NULL DEFAULT '', telefon TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'aktiv' CHECK (status IN ('aktiv','ehemalig')), notiz TEXT NOT NULL DEFAULT '', erstellt TEXT, geaendert TEXT, geloescht TEXT, nr INTEGER);
CREATE TABLE zugehoerig (
  id TEXT PRIMARY KEY, person_id TEXT NOT NULL REFERENCES person(id), organisation_id TEXT REFERENCES organisation(id), funktion TEXT NOT NULL DEFAULT '',
  main INTEGER NOT NULL DEFAULT 0 CHECK (main IN (0,1)), starts_on TEXT, ends_on TEXT, CHECK (organisation_id IS NOT NULL OR length(trim(funktion)) > 0),
  CHECK (main = 0 OR ends_on IS NULL), CHECK (starts_on IS NULL OR ends_on IS NULL OR ends_on >= starts_on));
CREATE TABLE projekt (
  id TEXT PRIMARY KEY, name TEXT NOT NULL CHECK (length(trim(name)) >= 2), kunde_id TEXT REFERENCES organisation(id),
  phase TEXT NOT NULL DEFAULT 'Idee' CHECK (phase IN ('Idee','Gespräch','Angebot','Beauftragt','In Arbeit','Abgenommen','Abgeschlossen')),
  erstellt TEXT, geaendert TEXT, geloescht TEXT, paused INTEGER NOT NULL DEFAULT 0 CHECK (paused IN (0,1)), nr INTEGER,
  document_id TEXT REFERENCES document(id));
CREATE TABLE team_member (
  projekt_id TEXT NOT NULL REFERENCES projekt(id), person_id TEXT NOT NULL REFERENCES person(id), available_days REAL CHECK (available_days >= 0),
  internal_rate_cents INTEGER CHECK (internal_rate_cents >= 0), level TEXT, side TEXT CHECK (side IN ('own','partner','client')), role TEXT NOT NULL DEFAULT '',
  starts_on TEXT, ends_on TEXT, PRIMARY KEY (projekt_id, person_id));
CREATE TABLE termin (
  id TEXT PRIMARY KEY, titel TEXT NOT NULL CHECK (length(trim(titel)) >= 2), beginn TEXT NOT NULL CHECK (beginn GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]*'),
  ende TEXT NOT NULL DEFAULT '', ort TEXT NOT NULL DEFAULT '', kalender_id TEXT, notiz TEXT NOT NULL DEFAULT '', erstellt TEXT,
  geaendert TEXT, geloescht TEXT, quelle TEXT NOT NULL DEFAULT '', entfallen TEXT, kal_key TEXT NOT NULL DEFAULT '', frueher TEXT NOT NULL DEFAULT '',
  mitbringen TEXT NOT NULL DEFAULT '', erwarten TEXT NOT NULL DEFAULT '', hinweise TEXT NOT NULL DEFAULT '', fuer TEXT NOT NULL DEFAULT '', nr INTEGER);
CREATE TABLE teilnahme (
  termin_id TEXT NOT NULL REFERENCES termin(id), person_id TEXT NOT NULL REFERENCES person(id), PRIMARY KEY (termin_id, person_id));
CREATE TABLE meeting_project (
  termin_id TEXT NOT NULL REFERENCES termin(id), projekt_id TEXT NOT NULL REFERENCES projekt(id), main INTEGER NOT NULL DEFAULT 1 CHECK (main IN (0,1)),
  PRIMARY KEY (termin_id, projekt_id));
CREATE TABLE aufgabe (
  nr INTEGER PRIMARY KEY, text TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'offen' CHECK (status IN ('offen','in Arbeit','wartet','erledigt','freigegeben','entfallen')),
  projekt_id TEXT REFERENCES projekt(id), package_id TEXT REFERENCES work_package(id), strand_id TEXT REFERENCES strand(id), parent_nr INTEGER REFERENCES aufgabe(nr),
  log_id TEXT REFERENCES log_entry(id), document_id TEXT REFERENCES document(id), frist TEXT NOT NULL DEFAULT '', geplant TEXT NOT NULL DEFAULT '',
  spalte TEXT NOT NULL DEFAULT '', board_position INTEGER NOT NULL DEFAULT 0, priority TEXT NOT NULL DEFAULT '', erstellt TEXT, erledigt TEXT, geaendert TEXT, geloescht TEXT,
  CHECK (package_id IS NULL OR strand_id IS NULL), CHECK (parent_nr IS NULL OR (parent_nr <> nr AND package_id IS NOT NULL)),
  CHECK (status = 'entfallen' OR (status IN ('erledigt','freigegeben')) = (erledigt IS NOT NULL)));
CREATE TABLE task_person (
  aufgabe_nr INTEGER NOT NULL REFERENCES aufgabe(nr), person_id TEXT NOT NULL REFERENCES person(id), role TEXT NOT NULL CHECK (role IN ('does','gets','about')),
  PRIMARY KEY (aufgabe_nr, person_id, role));
CREATE TABLE alias (
  name TEXT NOT NULL COLLATE NOCASE, typ TEXT NOT NULL, ref_id TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'name' CHECK (kind IN ('name','keyword')),
  PRIMARY KEY (name, ref_id, kind));
-- refused: taken away by the user, a tag found in notes is not suggested again
CREATE TABLE organisation_tag (
  organisation_id TEXT NOT NULL REFERENCES organisation(id), tag TEXT NOT NULL CHECK (length(tag) >= 2), refused INTEGER NOT NULL DEFAULT 0 CHECK (refused IN (0,1)),
  PRIMARY KEY (organisation_id, tag));
CREATE TABLE protokoll (
  nr INTEGER PRIMARY KEY AUTOINCREMENT, zeit TEXT NOT NULL, quelle TEXT NOT NULL, typ TEXT NOT NULL, ref_id TEXT NOT NULL, aktion TEXT NOT NULL,
  text TEXT NOT NULL DEFAULT '', vorher TEXT, nachher TEXT, zurueck TEXT);
CREATE TABLE spiegel (
  pfad TEXT PRIMARY KEY, hash TEXT NOT NULL, ref_id TEXT NOT NULL);
-- One place for every path, lists that stood in notes until 2.6
CREATE TABLE document (
  id TEXT PRIMARY KEY, path TEXT NOT NULL UNIQUE CHECK (length(trim(path)) > 0), created TEXT,
  favorite INTEGER NOT NULL DEFAULT 0 CHECK (favorite IN (0,1)),
  color TEXT NOT NULL DEFAULT '' CHECK (color IN ('','red','orange','yellow','green','teal','blue','purple')));
CREATE TABLE event (
  id TEXT PRIMARY KEY, title TEXT NOT NULL CHECK (length(trim(title)) >= 2),
  starts_on TEXT CHECK (starts_on GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]' OR starts_on GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]'), ends_on TEXT,
  place TEXT NOT NULL DEFAULT '', organizer TEXT NOT NULL DEFAULT '', relation TEXT NOT NULL DEFAULT '', kind TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT '' CHECK (status IN ('','vortrag','dabei','geplant','interessant','nein')), link TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '',
  created TEXT, changed TEXT, deleted TEXT);
CREATE TABLE post (
  id TEXT PRIMARY KEY, title TEXT NOT NULL CHECK (length(trim(title)) >= 2),
  status TEXT NOT NULL DEFAULT 'offen' CHECK (status IN ('offen','gemerkt','verworfen','gepostet')), occasion TEXT NOT NULL DEFAULT '', topic TEXT NOT NULL DEFAULT '',
  format TEXT NOT NULL DEFAULT '', reason TEXT NOT NULL DEFAULT '', check_first TEXT NOT NULL DEFAULT '', text TEXT NOT NULL DEFAULT '', created TEXT, changed TEXT, deleted TEXT);
CREATE TABLE post_image (
  post_id TEXT NOT NULL REFERENCES post(id), position INTEGER NOT NULL, document_id TEXT NOT NULL REFERENCES document(id), alt TEXT NOT NULL DEFAULT '',
  by_ai INTEGER NOT NULL DEFAULT 0 CHECK (by_ai IN (0,1)), PRIMARY KEY (post_id, position));
CREATE TABLE landmark (
  key TEXT PRIMARY KEY, kind TEXT NOT NULL DEFAULT '', title TEXT NOT NULL DEFAULT '', weight INTEGER NOT NULL DEFAULT 1, checked TEXT, mark TEXT NOT NULL DEFAULT '',
  other TEXT NOT NULL DEFAULT '', reason TEXT NOT NULL DEFAULT '');

-- Contract and invoice
CREATE TABLE contract (
  id TEXT PRIMARY KEY, projekt_id TEXT NOT NULL REFERENCES projekt(id), parent_id TEXT REFERENCES contract(id), position INTEGER NOT NULL DEFAULT 0,
  name TEXT NOT NULL CHECK (length(trim(name)) >= 2), kind TEXT NOT NULL DEFAULT 'time' CHECK (kind IN ('fixed','packages','time','framework')),
  legal_form TEXT NOT NULL DEFAULT 'service' CHECK (legal_form IN ('service','work')),
  step TEXT NOT NULL DEFAULT 'offer' CHECK (step IN ('tender','offer','order','delivery','acceptance','invoice','closed')), client_id TEXT REFERENCES organisation(id),
  contact_id TEXT REFERENCES person(id), order_number TEXT NOT NULL DEFAULT '', funding_code TEXT NOT NULL DEFAULT '', ordered_on TEXT, starts_on TEXT, ends_on TEXT,
  cap_cents INTEGER CHECK (cap_cents >= 0), expenses_cents INTEGER NOT NULL DEFAULT 0 CHECK (expenses_cents >= 0),
  vat_percent REAL NOT NULL DEFAULT 19 CHECK (vat_percent >= 0), payment_days INTEGER CHECK (payment_days >= 0),
  minutes_per_day INTEGER NOT NULL DEFAULT 480 CHECK (minutes_per_day BETWEEN 60 AND 1440),
  rounding_minutes INTEGER NOT NULL DEFAULT 15 CHECK (rounding_minutes IN (1,15,30,60)), offer_number TEXT NOT NULL DEFAULT '', offer_date TEXT, offer_valid_until TEXT,
  offer_hide TEXT NOT NULL DEFAULT '', offer_template TEXT NOT NULL DEFAULT '', folder TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '', created TEXT,
  changed TEXT, deleted TEXT, bill_name TEXT NOT NULL DEFAULT '', bill_unit TEXT NOT NULL DEFAULT '', bill_street TEXT NOT NULL DEFAULT '',
  bill_postcode TEXT NOT NULL DEFAULT '', bill_city TEXT NOT NULL DEFAULT '', bill_email TEXT NOT NULL DEFAULT '', bill_vat_id TEXT NOT NULL DEFAULT '',
  buyer_reference TEXT NOT NULL DEFAULT '', vat_note TEXT NOT NULL DEFAULT '', tender_kind TEXT NOT NULL DEFAULT '', tender_number TEXT NOT NULL DEFAULT '',
  tender_url TEXT NOT NULL DEFAULT '', tender_note TEXT NOT NULL DEFAULT '', CHECK (parent_id IS NULL OR parent_id <> id),
  CHECK (starts_on IS NULL OR ends_on IS NULL OR ends_on >= starts_on));
CREATE TABLE rate (
  id TEXT PRIMARY KEY, contract_id TEXT NOT NULL REFERENCES contract(id), label TEXT NOT NULL DEFAULT '', person_id TEXT REFERENCES person(id),
  unit TEXT NOT NULL DEFAULT 'day' CHECK (unit IN ('hour','day')), cents INTEGER NOT NULL DEFAULT 0 CHECK (cents >= 0), valid_from TEXT, valid_until TEXT, created TEXT,
  changed TEXT, deleted TEXT, fixed_on TEXT, CHECK (valid_from IS NULL OR valid_until IS NULL OR valid_until >= valid_from));
CREATE TABLE contract_deadline (
  id TEXT PRIMARY KEY, contract_id TEXT NOT NULL REFERENCES contract(id), name TEXT NOT NULL CHECK (length(trim(name)) >= 2), due_on TEXT NOT NULL,
  due_time TEXT NOT NULL DEFAULT '', done_on TEXT, note TEXT NOT NULL DEFAULT '', created TEXT, changed TEXT, deleted TEXT);
CREATE TABLE evidence (
  id TEXT PRIMARY KEY, name TEXT NOT NULL CHECK (length(trim(name)) >= 2),
  kind TEXT NOT NULL DEFAULT 'evidence' CHECK (kind IN ('evidence','declaration','guarantee','insurance')), organisation_id TEXT REFERENCES organisation(id),
  issued_on TEXT, valid_until TEXT, amount_cents INTEGER CHECK (amount_cents >= 0), note TEXT NOT NULL DEFAULT '', created TEXT,
  changed TEXT, deleted TEXT, document_id TEXT REFERENCES document(id));
CREATE TABLE evidence_use (
  evidence_id TEXT NOT NULL REFERENCES evidence(id), contract_id TEXT NOT NULL REFERENCES contract(id), required INTEGER NOT NULL DEFAULT 1 CHECK (required IN (0,1)),
  PRIMARY KEY (evidence_id, contract_id));
CREATE TABLE invoice (
  id TEXT PRIMARY KEY, contract_id TEXT NOT NULL REFERENCES contract(id), number TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','issued','paid','cancelled')), issued_on TEXT, due_on TEXT, paid_on TEXT,
  paid_cents INTEGER CHECK (paid_cents >= 0), period_from TEXT, period_to TEXT, cancels_id TEXT REFERENCES invoice(id), file_path TEXT NOT NULL DEFAULT '',
  note TEXT NOT NULL DEFAULT '', created TEXT, changed TEXT, deleted TEXT, snapshot TEXT NOT NULL DEFAULT '', xml TEXT NOT NULL DEFAULT '',
  xml_path TEXT NOT NULL DEFAULT '', pdf_path TEXT NOT NULL DEFAULT '', sheet_path TEXT NOT NULL DEFAULT '', sent_on TEXT,
  kind TEXT NOT NULL DEFAULT 'single' CHECK (kind IN ('single','interim','final')));
CREATE TABLE invoice_line (
  id TEXT PRIMARY KEY, invoice_id TEXT NOT NULL REFERENCES invoice(id), position INTEGER NOT NULL DEFAULT 0, package_id TEXT REFERENCES work_package(id),
  text TEXT NOT NULL CHECK (length(trim(text)) >= 2), quantity REAL NOT NULL DEFAULT 1, unit TEXT NOT NULL DEFAULT 'day' CHECK (unit IN ('hour','day','piece')),
  price_cents INTEGER NOT NULL DEFAULT 0, vat_percent REAL NOT NULL DEFAULT 19 CHECK (vat_percent >= 0), created TEXT, changed TEXT, deleted TEXT,
  source TEXT NOT NULL DEFAULT 'manual' CHECK (source IN ('time','package','payment','manual')), milestone_id TEXT REFERENCES milestone(id),
  rate_id TEXT REFERENCES rate(id), share_percent REAL CHECK (share_percent > 0 AND share_percent <= 100), own_text INTEGER NOT NULL DEFAULT 0 CHECK (own_text IN (0,1)));
CREATE TABLE change_request (
  id TEXT PRIMARY KEY, contract_id TEXT NOT NULL REFERENCES contract(id), number INTEGER NOT NULL, title TEXT NOT NULL CHECK (length(trim(title)) >= 2),
  reason TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','sent','accepted','rejected')), sent_on TEXT, decided_on TEXT,
  decided_by_id TEXT REFERENCES person(id), created TEXT, changed TEXT, deleted TEXT, UNIQUE (contract_id, number),
  CHECK (status <> 'accepted' OR (decided_on IS NOT NULL AND decided_by_id IS NOT NULL)));
CREATE TABLE change_item (
  id TEXT PRIMARY KEY, change_id TEXT NOT NULL REFERENCES change_request(id), target_table TEXT NOT NULL, target_id TEXT, field TEXT NOT NULL, old_value TEXT,
  new_value TEXT, created TEXT, changed TEXT, deleted TEXT);
CREATE TABLE baseline (
  id TEXT PRIMARY KEY, contract_id TEXT NOT NULL REFERENCES contract(id), version INTEGER NOT NULL, reason TEXT NOT NULL CHECK (length(trim(reason)) >= 2),
  fixed_on TEXT NOT NULL, change_id TEXT REFERENCES change_request(id), created TEXT, UNIQUE (contract_id, version));
CREATE TABLE baseline_package (
  baseline_id TEXT NOT NULL REFERENCES baseline(id), package_id TEXT NOT NULL REFERENCES work_package(id), name TEXT NOT NULL, starts_on TEXT, ends_on TEXT, days REAL,
  cents INTEGER, optional INTEGER NOT NULL DEFAULT 0 CHECK (optional IN (0,1)), PRIMARY KEY (baseline_id, package_id));

-- Plan of a project
CREATE TABLE project_plan (
  projekt_id TEXT PRIMARY KEY REFERENCES projekt(id), background TEXT NOT NULL DEFAULT '', objective TEXT NOT NULL DEFAULT '', out_of_scope TEXT NOT NULL DEFAULT '',
  client_input TEXT NOT NULL DEFAULT '', assumptions TEXT NOT NULL DEFAULT '', contact_id TEXT REFERENCES person(id), created TEXT, changed TEXT,
  client_budget_cents INTEGER, client_budget_note TEXT NOT NULL DEFAULT '');
CREATE TABLE strand (
  id TEXT PRIMARY KEY, projekt_id TEXT NOT NULL REFERENCES projekt(id), position INTEGER NOT NULL DEFAULT 0, name TEXT NOT NULL CHECK (length(trim(name)) >= 2),
  note TEXT NOT NULL DEFAULT '', role TEXT CHECK (role IN ('lead','contribute','advise','observe')),
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','waiting','paused','done')), starts_on TEXT, ends_on TEXT, created TEXT, changed TEXT, deleted TEXT,
  CHECK (starts_on IS NULL OR ends_on IS NULL OR ends_on >= starts_on));
CREATE TABLE milestone (
  id TEXT PRIMARY KEY, projekt_id TEXT NOT NULL REFERENCES projekt(id), position INTEGER NOT NULL DEFAULT 0, name TEXT NOT NULL CHECK (length(trim(name)) >= 2),
  due_on TEXT, original_due_on TEXT, reached_on TEXT, decided_by_id TEXT REFERENCES person(id), payment_percent REAL CHECK (payment_percent BETWEEN 0 AND 100),
  created TEXT, changed TEXT, deleted TEXT);
CREATE TABLE work_package (
  id TEXT PRIMARY KEY, projekt_id TEXT NOT NULL REFERENCES projekt(id), milestone_id TEXT REFERENCES milestone(id), position INTEGER NOT NULL DEFAULT 0,
  name TEXT NOT NULL CHECK (length(trim(name)) >= 2), description TEXT NOT NULL DEFAULT '', result TEXT NOT NULL DEFAULT '', done_when TEXT NOT NULL DEFAULT '',
  client_input TEXT NOT NULL DEFAULT '', out_of_scope TEXT NOT NULL DEFAULT '', responsible_id TEXT REFERENCES person(id), planned_days REAL CHECK (planned_days >= 0),
  planned_is_estimate INTEGER NOT NULL DEFAULT 0 CHECK (planned_is_estimate IN (0,1)), remaining_days REAL CHECK (remaining_days >= 0), starts_on TEXT, ends_on TEXT,
  expenses_cents INTEGER NOT NULL DEFAULT 0 CHECK (expenses_cents >= 0), optional INTEGER NOT NULL DEFAULT 0 CHECK (optional IN (0,1)),
  status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','active','waiting','done','approved')), done_on TEXT, approved_on TEXT,
  approved_by_id TEXT REFERENCES person(id), created TEXT, changed TEXT, deleted TEXT, parent_id TEXT REFERENCES work_package(id),
  kind TEXT NOT NULL DEFAULT 'package' CHECK (kind IN ('package','category')), contract_id TEXT REFERENCES contract(id), strand_id TEXT REFERENCES strand(id),
  billing TEXT CHECK (billing IN ('fixed','time','none')), price_cents INTEGER CHECK (price_cents >= 0),
  priority TEXT NOT NULL DEFAULT '' CHECK (priority IN ('','low','medium','high')), progress_percent INTEGER CHECK (progress_percent BETWEEN 0 AND 100),
  board_position INTEGER NOT NULL DEFAULT 0, waiting_for TEXT NOT NULL DEFAULT '', CHECK (starts_on IS NULL OR ends_on IS NULL OR ends_on >= starts_on));
CREATE TABLE package_dependency (
  package_id TEXT NOT NULL REFERENCES work_package(id), predecessor_id TEXT NOT NULL REFERENCES work_package(id),
  kind TEXT NOT NULL DEFAULT 'finish_start' CHECK (kind IN ('finish_start')), lag_days INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (package_id, predecessor_id),
  CHECK (package_id <> predecessor_id));
CREATE TABLE package_member (
  package_id TEXT NOT NULL REFERENCES work_package(id), person_id TEXT NOT NULL REFERENCES person(id), PRIMARY KEY (package_id, person_id));
CREATE TABLE package_meeting (
  termin_id TEXT PRIMARY KEY REFERENCES termin(id), package_id TEXT NOT NULL REFERENCES work_package(id));
CREATE TABLE criterion (
  id TEXT PRIMARY KEY, package_id TEXT REFERENCES work_package(id), aufgabe_nr INTEGER REFERENCES aufgabe(nr), position INTEGER NOT NULL DEFAULT 0,
  text TEXT NOT NULL CHECK (length(trim(text)) >= 2), done_on TEXT, created TEXT, changed TEXT, deleted TEXT, CHECK ((package_id IS NULL) <> (aufgabe_nr IS NULL)));
CREATE TABLE time_entry (
  id TEXT PRIMARY KEY, package_id TEXT NOT NULL REFERENCES work_package(id), person_id TEXT REFERENCES person(id), termin_id TEXT REFERENCES termin(id),
  worked_on TEXT NOT NULL, activity TEXT NOT NULL DEFAULT '', billable INTEGER NOT NULL DEFAULT 1 CHECK (billable IN (0,1)), signed_on TEXT, created TEXT, changed TEXT,
  deleted TEXT, minutes INTEGER NOT NULL CHECK (minutes > 0), started_at TEXT, ended_at TEXT, rate_id TEXT REFERENCES rate(id),
  invoice_line_id TEXT REFERENCES invoice_line(id));
CREATE TABLE absence (
  id TEXT PRIMARY KEY, person_id TEXT NOT NULL REFERENCES person(id), starts_on TEXT NOT NULL, ends_on TEXT NOT NULL, created TEXT, changed TEXT, deleted TEXT,
  CHECK (ends_on >= starts_on));

-- Effect, log, documents of a project
CREATE TABLE goal (
  id TEXT PRIMARY KEY, projekt_id TEXT NOT NULL REFERENCES projekt(id), position INTEGER NOT NULL DEFAULT 0, text TEXT NOT NULL CHECK (length(trim(text)) >= 2),
  level TEXT NOT NULL DEFAULT 'outcome' CHECK (level IN ('output','outcome','impact')), target_group TEXT NOT NULL DEFAULT '', due_on TEXT,
  accepted_by_id TEXT REFERENCES person(id), accepted_on TEXT, created TEXT, changed TEXT, deleted TEXT);
CREATE TABLE goal_package (
  goal_id TEXT NOT NULL REFERENCES goal(id), package_id TEXT NOT NULL REFERENCES work_package(id), PRIMARY KEY (goal_id, package_id));
CREATE TABLE indicator (
  id TEXT PRIMARY KEY, goal_id TEXT NOT NULL REFERENCES goal(id), name TEXT NOT NULL DEFAULT '', unit TEXT NOT NULL DEFAULT '', baseline REAL, target REAL,
  source TEXT NOT NULL DEFAULT '', rhythm TEXT NOT NULL DEFAULT '', collected_by TEXT REFERENCES person(id), created TEXT, changed TEXT, deleted TEXT);
CREATE TABLE measurement (
  id TEXT PRIMARY KEY, indicator_id TEXT NOT NULL REFERENCES indicator(id), measured_on TEXT NOT NULL, value REAL NOT NULL, source TEXT NOT NULL DEFAULT '',
  note TEXT NOT NULL DEFAULT '', created TEXT, changed TEXT, deleted TEXT);
CREATE TABLE log_entry (
  id TEXT PRIMARY KEY, projekt_id TEXT NOT NULL REFERENCES projekt(id), number INTEGER NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('risk','decision','change','question','frame')), text TEXT NOT NULL CHECK (length(trim(text)) >= 2),
  owner_id TEXT REFERENCES person(id), recorded_on TEXT NOT NULL,
  priority TEXT NOT NULL DEFAULT 'medium' CHECK (priority IN ('low','medium','high')), status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','active','closed')),
  probability TEXT CHECK (probability IN ('low','medium','high')), impact TEXT CHECK (impact IN ('low','medium','high')), source TEXT NOT NULL DEFAULT '', created TEXT,
  changed TEXT, deleted TEXT, shown INTEGER NOT NULL DEFAULT 0, strand_id TEXT REFERENCES strand(id), ended_on TEXT, position INTEGER NOT NULL DEFAULT 0,
  UNIQUE (projekt_id, number));
CREATE TABLE current_state (
  id TEXT PRIMARY KEY, projekt_id TEXT NOT NULL REFERENCES projekt(id), strand_id TEXT REFERENCES strand(id), text TEXT NOT NULL CHECK (length(trim(text)) >= 2),
  stated_on TEXT NOT NULL, source TEXT NOT NULL DEFAULT '', created TEXT, changed TEXT, deleted TEXT);
CREATE TABLE document_version (
  id TEXT PRIMARY KEY, projekt_id TEXT NOT NULL REFERENCES projekt(id),
  kind TEXT NOT NULL CHECK (kind IN ('offer','plan','status','timesheet','approval','change','final')), number TEXT NOT NULL DEFAULT '',
  version INTEGER NOT NULL DEFAULT 1, issued_on TEXT, valid_until TEXT, recipient_id TEXT REFERENCES person(id), total_cents INTEGER, content TEXT NOT NULL DEFAULT '{}',
  file_path TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','sent','accepted','rejected')), created TEXT, changed TEXT,
  deleted TEXT, UNIQUE (projekt_id, kind, number, version));
CREATE TABLE evaluation (
  id TEXT PRIMARY KEY, projekt_id TEXT NOT NULL REFERENCES projekt(id), evaluated_on TEXT,
  kind TEXT NOT NULL DEFAULT 'final' CHECK (kind IN ('interim','final','follow_up')), goal_answer TEXT NOT NULL DEFAULT '', effect_answer TEXT NOT NULL DEFAULT '',
  economy_answer TEXT NOT NULL DEFAULT '', lasting_answer TEXT NOT NULL DEFAULT '', lessons_answer TEXT NOT NULL DEFAULT '', created TEXT, changed TEXT, deleted TEXT,
  show_lessons INTEGER NOT NULL DEFAULT 0, period_from TEXT, period_to TEXT);
CREATE TABLE picture_entry (
  projekt_id TEXT NOT NULL REFERENCES projekt(id), entry TEXT NOT NULL, hidden INTEGER NOT NULL DEFAULT 0 CHECK (hidden IN (0,1)), strand_id TEXT REFERENCES strand(id),
  PRIMARY KEY (projekt_id, entry));
CREATE TABLE suggestion (
  id TEXT PRIMARY KEY, projekt_id TEXT REFERENCES projekt(id), target_table TEXT NOT NULL, target_id TEXT, payload TEXT NOT NULL, text TEXT NOT NULL,
  source_path TEXT NOT NULL DEFAULT '', source_place TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','accepted','rejected')),
  created TEXT, changed TEXT, deleted TEXT);

-- Foresight
CREATE TABLE topic (
  id TEXT PRIMARY KEY, parent_id TEXT REFERENCES topic(id), name TEXT NOT NULL CHECK (length(trim(name)) >= 2), words TEXT NOT NULL DEFAULT '',
  research_words TEXT NOT NULL DEFAULT '', position INTEGER NOT NULL DEFAULT 0, hidden INTEGER NOT NULL DEFAULT 0 CHECK (hidden IN (0,1)), created TEXT, changed TEXT, deleted TEXT);
-- a source of news, events and studies. The five for_ fields say what it is used for
CREATE TABLE source (
  id TEXT PRIMARY KEY, name TEXT NOT NULL CHECK (length(trim(name)) >= 2),
  origin TEXT NOT NULL DEFAULT 'news' CHECK (origin IN ('news','events','statistics','research','association','consulting','clients')), about TEXT NOT NULL DEFAULT '',
  website TEXT NOT NULL DEFAULT '', news_url TEXT NOT NULL DEFAULT '', news_kind TEXT NOT NULL DEFAULT '' CHECK (news_kind IN ('','rss','web','podcast','paywall')),
  calendar_url TEXT NOT NULL DEFAULT '', relation TEXT NOT NULL DEFAULT '', sells INTEGER NOT NULL DEFAULT 0 CHECK (sells IN (0,1)),
  for_news INTEGER NOT NULL DEFAULT 0 CHECK (for_news IN (0,1)), for_events INTEGER NOT NULL DEFAULT 0 CHECK (for_events IN (0,1)),
  for_foresight INTEGER NOT NULL DEFAULT 0 CHECK (for_foresight IN (0,1)), for_clients INTEGER NOT NULL DEFAULT 0 CHECK (for_clients IN (0,1)),
  for_overview INTEGER NOT NULL DEFAULT 0 CHECK (for_overview IN (0,1)), created TEXT, changed TEXT, deleted TEXT);
CREATE TABLE study (
  id TEXT PRIMARY KEY, title TEXT NOT NULL CHECK (length(trim(title)) >= 2), source_id TEXT REFERENCES source(id), url TEXT NOT NULL DEFAULT '',
  kind TEXT NOT NULL DEFAULT '' CHECK (kind IN ('','survey','statistics','research','projection')), grade TEXT NOT NULL DEFAULT '' CHECK (grade IN ('','A','B','C','D')),
  published_on TEXT, sample INTEGER CHECK (sample >= 1), off INTEGER NOT NULL DEFAULT 0 CHECK (off IN (0,1)),
  created TEXT, changed TEXT, deleted TEXT);
CREATE TABLE finding (
  id TEXT PRIMARY KEY, topic_id TEXT NOT NULL REFERENCES topic(id), study_id TEXT NOT NULL REFERENCES study(id), client_group TEXT NOT NULL DEFAULT '',
  text TEXT NOT NULL CHECK (length(trim(text)) >= 2), series TEXT NOT NULL DEFAULT '', unit TEXT NOT NULL DEFAULT '', value REAL, measured INTEGER,
  need INTEGER NOT NULL DEFAULT 0 CHECK (need IN (0,1)), confirmed_on TEXT, created TEXT, changed TEXT, deleted TEXT, CHECK ((value IS NULL) = (measured IS NULL)));
CREATE TABLE topic_study_off (
  topic_id TEXT NOT NULL REFERENCES topic(id), study_id TEXT NOT NULL REFERENCES study(id), PRIMARY KEY (topic_id, study_id));
-- what will happen to a topic, like the end of a funding programme. happens_on: a year, a month or a day
CREATE TABLE topic_event (
  id TEXT PRIMARY KEY, topic_id TEXT NOT NULL REFERENCES topic(id), study_id TEXT REFERENCES study(id),
  happens_on TEXT NOT NULL CHECK (happens_on GLOB '[0-9][0-9][0-9][0-9]*'), text TEXT NOT NULL CHECK (length(trim(text)) >= 2),
  created TEXT, changed TEXT, deleted TEXT);
CREATE TABLE forecast (
  id TEXT PRIMARY KEY, topic_id TEXT NOT NULL REFERENCES topic(id), study_id TEXT NOT NULL REFERENCES study(id), series TEXT NOT NULL, year INTEGER NOT NULL,
  low REAL NOT NULL, middle REAL NOT NULL, high REAL NOT NULL, fixed_on TEXT NOT NULL, CHECK (low <= middle AND middle <= high), UNIQUE (topic_id, study_id, series, year, fixed_on));

CREATE INDEX i_finding_topic ON finding(topic_id);
CREATE INDEX i_contract_project ON contract(projekt_id);
CREATE INDEX i_criterion_package ON criterion(package_id);
CREATE INDEX i_criterion_task ON criterion(aufgabe_nr);
CREATE INDEX i_invoice_contract ON invoice(contract_id);
CREATE INDEX i_invoice_line ON invoice_line(invoice_id);
CREATE INDEX i_log_project ON log_entry(projekt_id, kind);
CREATE INDEX i_measure_indicator ON measurement(indicator_id, measured_on);
CREATE INDEX i_package_meeting ON package_meeting(package_id);
CREATE INDEX i_package_parent ON work_package(parent_id);
CREATE INDEX i_package_project ON work_package(projekt_id);
CREATE INDEX i_package_strand ON work_package(strand_id);
CREATE INDEX i_task_package ON aufgabe(package_id);
CREATE INDEX i_task_project ON aufgabe(projekt_id);
CREATE INDEX i_task_log ON aufgabe(log_id);
CREATE INDEX i_task_person ON task_person(person_id);
CREATE INDEX i_meeting_project ON meeting_project(projekt_id);
CREATE UNIQUE INDEX u_meeting_main ON meeting_project(termin_id) WHERE main = 1;
CREATE INDEX i_rate_contract ON rate(contract_id);
CREATE INDEX i_state_project ON current_state(projekt_id, stated_on);
CREATE INDEX i_strand_project ON strand(projekt_id);
CREATE INDEX i_time_invoice ON time_entry(invoice_line_id);
CREATE INDEX i_time_package ON time_entry(package_id);
CREATE INDEX i_zugehoerig_org ON zugehoerig(organisation_id);
CREATE UNIQUE INDEX u_invoice_number ON invoice(number) WHERE number <> '';
CREATE UNIQUE INDEX u_org_name ON organisation(name COLLATE NOCASE) WHERE geloescht IS NULL;
CREATE UNIQUE INDEX u_organisation_nr ON organisation(nr) WHERE nr IS NOT NULL;
CREATE UNIQUE INDEX u_per_name ON person(name COLLATE NOCASE) WHERE geloescht IS NULL;
CREATE UNIQUE INDEX u_person_nr ON person(nr) WHERE nr IS NOT NULL;
CREATE UNIQUE INDEX u_prj_name ON projekt(name COLLATE NOCASE) WHERE geloescht IS NULL;
CREATE UNIQUE INDEX u_projekt_nr ON projekt(nr) WHERE nr IS NOT NULL;
CREATE UNIQUE INDEX u_ter_kal ON termin(kalender_id) WHERE geloescht IS NULL AND kalender_id IS NOT NULL AND kalender_id <> '';
CREATE UNIQUE INDEX u_termin_nr ON termin(nr) WHERE nr IS NOT NULL;
CREATE UNIQUE INDEX u_zugehoerig_main ON zugehoerig(person_id) WHERE main = 1;
CREATE UNIQUE INDEX u_zugehoerig_now ON zugehoerig(person_id, organisation_id) WHERE ends_on IS NULL;

-- A task in a package belongs to the project of the package
CREATE TRIGGER task_in_package_new BEFORE INSERT ON aufgabe WHEN NEW.package_id IS NOT NULL
  AND NEW.projekt_id IS NOT (SELECT projekt_id FROM work_package WHERE id = NEW.package_id) BEGIN SELECT RAISE(ABORT, 'task follows its package'); END;
CREATE TRIGGER task_in_package BEFORE UPDATE OF package_id, projekt_id ON aufgabe WHEN NEW.package_id IS NOT NULL
  AND NEW.projekt_id IS NOT (SELECT projekt_id FROM work_package WHERE id = NEW.package_id) BEGIN SELECT RAISE(ABORT, 'task follows its package'); END;

-- What was sent, agreed or issued does not change any more
CREATE TRIGGER document_version_frozen BEFORE UPDATE OF content, total_cents, number, version, issued_on, valid_until ON document_version
  WHEN OLD.status <> 'draft' BEGIN SELECT RAISE(ABORT, 'sent versions are frozen'); END;
CREATE TRIGGER package_two_levels_new BEFORE INSERT ON work_package WHEN NEW.parent_id IS NOT NULL
  AND (NEW.parent_id = NEW.id OR EXISTS (SELECT 1 FROM work_package p WHERE p.id = NEW.parent_id AND (p.parent_id IS NOT NULL OR p.projekt_id <> NEW.projekt_id)))
  BEGIN SELECT RAISE(ABORT, 'two levels at most'); END;
CREATE TRIGGER package_two_levels BEFORE UPDATE OF parent_id ON work_package WHEN NEW.parent_id IS NOT NULL
  AND (NEW.parent_id = NEW.id OR EXISTS (SELECT 1 FROM work_package p WHERE p.id = NEW.parent_id AND (p.parent_id IS NOT NULL OR p.projekt_id <> NEW.projekt_id))
       OR EXISTS (SELECT 1 FROM work_package c WHERE c.parent_id = NEW.id AND c.deleted IS NULL))
  BEGIN SELECT RAISE(ABORT, 'two levels at most'); END;
CREATE TRIGGER invoice_frozen BEFORE UPDATE OF contract_id, number, issued_on, due_on, period_from, period_to, cancels_id, deleted ON invoice
  WHEN OLD.status <> 'draft' BEGIN SELECT RAISE(ABORT, 'issued invoices are frozen'); END;
CREATE TRIGGER invoice_kind_frozen BEFORE UPDATE OF kind ON invoice WHEN OLD.status <> 'draft' BEGIN SELECT RAISE(ABORT, 'issued invoices are frozen'); END;
CREATE TRIGGER invoice_no_way_back BEFORE UPDATE OF status ON invoice WHEN OLD.status <> 'draft' AND NEW.status = 'draft'
  BEGIN SELECT RAISE(ABORT, 'issued invoices are frozen'); END;
CREATE TRIGGER invoice_line_frozen BEFORE UPDATE ON invoice_line WHEN (SELECT status FROM invoice WHERE id = OLD.invoice_id) <> 'draft'
  BEGIN SELECT RAISE(ABORT, 'issued invoices are frozen'); END;
CREATE TRIGGER invoice_line_late BEFORE INSERT ON invoice_line WHEN (SELECT status FROM invoice WHERE id = NEW.invoice_id) <> 'draft'
  BEGIN SELECT RAISE(ABORT, 'issued invoices are frozen'); END;
CREATE TRIGGER time_entry_billed BEFORE UPDATE OF package_id, person_id, worked_on, minutes, activity, billable, rate_id, invoice_line_id, deleted ON time_entry
  WHEN OLD.invoice_line_id IS NOT NULL AND (SELECT i.status FROM invoice_line l JOIN invoice i ON i.id = l.invoice_id WHERE l.id = OLD.invoice_line_id) IN ('issued','paid')
  BEGIN SELECT RAISE(ABORT, 'billed entries are frozen'); END;
CREATE TRIGGER invoice_content_frozen BEFORE UPDATE OF snapshot, xml ON invoice WHEN OLD.status <> 'draft'
  BEGIN SELECT RAISE(ABORT, 'issued invoices are frozen'); END;
CREATE TRIGGER invoice_stays BEFORE DELETE ON invoice WHEN OLD.status <> 'draft' BEGIN SELECT RAISE(ABORT, 'issued invoices are frozen'); END;
CREATE TRIGGER invoice_line_stays BEFORE DELETE ON invoice_line WHEN (SELECT status FROM invoice WHERE id = OLD.invoice_id) <> 'draft'
  BEGIN SELECT RAISE(ABORT, 'issued invoices are frozen'); END;
CREATE TRIGGER invoice_cancelled_stays BEFORE UPDATE OF status ON invoice WHEN OLD.status = 'cancelled' AND NEW.status <> 'cancelled'
  BEGIN SELECT RAISE(ABORT, 'cancelled invoices stay cancelled'); END;
CREATE TRIGGER rate_agreed BEFORE UPDATE OF contract_id, label, person_id, unit, cents, valid_from, deleted ON rate WHEN OLD.fixed_on IS NOT NULL
  BEGIN SELECT RAISE(ABORT, 'agreed rates are frozen'); END;
CREATE TRIGGER baseline_frozen BEFORE UPDATE ON baseline BEGIN SELECT RAISE(ABORT, 'baselines are frozen'); END;
CREATE TRIGGER baseline_package_frozen BEFORE UPDATE ON baseline_package BEGIN SELECT RAISE(ABORT, 'baselines are frozen'); END;
CREATE TRIGGER forecast_frozen BEFORE UPDATE ON forecast BEGIN SELECT RAISE(ABORT, 'forecasts are frozen'); END;
CREATE TRIGGER forecast_stays BEFORE DELETE ON forecast BEGIN SELECT RAISE(ABORT, 'forecasts are frozen'); END;
"""

# The database refuses these on its own. This is what people read.
REFUSED = {"task follows its package": "Die Aufgabe steht in einem Arbeitspaket und gehört deshalb zu dessen Projekt.",
           "two levels at most": "Ein Unterpaket kann keine weiteren Unterpakete haben.",
           "issued invoices are frozen": "Eine gestellte Rechnung lässt sich nicht mehr ändern. Bitte stornieren und neu erstellen.",
           "cancelled invoices stay cancelled": "Eine stornierte Rechnung bleibt storniert. Bitte eine neue Rechnung erstellen.",
           "billed entries are frozen": "Diese Buchung steht schon in einer Rechnung und lässt sich nicht mehr ändern.",
           "agreed rates are frozen": "Dieser Satz ist mit dem Auftrag vereinbart. Ein neuer Preis ist ein neuer Satz mit späterem Beginn.",
           "baselines are frozen": "Ein festgeschriebener Plan lässt sich nicht ändern. Bitte eine neue Version festschreiben."}

# Views with the names of three tables that ended with 2.6.0. A version before that would build the tables again and show empty teams;
# with a view in their place its start breaks off before anything is written.
LOCK = ("beteiligt", "contract_duty", "valid_fact")
HINT = "Diese Datenbank gehört zu work/place 2.7.0 oder neuer. Bitte work/place auf diesem Gerät aktualisieren."


def lock(db):
    for name in LOCK:
        db.execute("DROP VIEW IF EXISTS %s" % name)
        db.execute("CREATE VIEW %s AS SELECT '%s' AS hint" % (name, HINT))
    db.execute("PRAGMA user_version = %d" % VERSION)


def build(db):
    """All tables of a new, empty database."""
    db.executescript("BEGIN;" + SCHEMA + "COMMIT;")
    lock(db)
