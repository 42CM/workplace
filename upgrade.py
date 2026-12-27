"""Brings a database of an older version to the state of schema.py. Runs once, when 2.6.0 or later opens it for the first time.

The whole way happens in one transaction: with an error the database is exactly what it was. Before the first step a copy is stored
next to it ("kern vor 2.6.0.db"). Afterwards the numbers of records before and after are compared. A value that has no field any more and
is not empty comes back in report["left"], so that nothing disappears without being named.

  1. older()       versions up to 2.5: missing tables and columns, contracts, strands, minutes, the one status of a project
  2. foundation()  2.6.0: employers with a period, one team, one log, one place for the terms of a contract

The text of the old tables is frozen here on purpose, nothing else in the app knows them. Uses only Python and SQLite.
"""
import datetime as dt
import json
import os
import re
import sqlite3
from pathlib import Path

import project_basics
import project_status
import schema

BACKUP = "kern vor 2.6.0"
LOOK = "look_"                    # meta: what a project note held when it was last compared, one entry for each project
NOTE = "upgrade_260"                 # meta: when it ran, the name of the copy, what was brought together, last entry of the log before it
new_id, minutes_of, MINUTES_PER_DAY = project_basics.new_id, project_basics.minutes_of, project_basics.MINUTES_PER_DAY

OLD_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
  k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS organisation (
  id TEXT PRIMARY KEY, name TEXT NOT NULL CHECK (length(trim(name)) >= 2), art TEXT NOT NULL DEFAULT 'kontakt' CHECK (art IN ('kunde','interessent','partner','netzwerk','kontakt','intern')),
  kurz TEXT NOT NULL DEFAULT '', region TEXT NOT NULL DEFAULT '', ort TEXT NOT NULL DEFAULT '', adresse TEXT NOT NULL DEFAULT '', website TEXT NOT NULL DEFAULT '',
  telefon TEXT NOT NULL DEFAULT '', email TEXT NOT NULL DEFAULT '', notiz TEXT NOT NULL DEFAULT '', erstellt TEXT, geaendert TEXT, geloescht TEXT, kundenstatus TEXT NOT NULL DEFAULT '',
  wiedervorlage TEXT NOT NULL DEFAULT '', nr INTEGER);
CREATE TABLE IF NOT EXISTS person (
  id TEXT PRIMARY KEY, name TEXT NOT NULL CHECK (instr(trim(name), ' ') > 0), organisation_id TEXT REFERENCES organisation(id), funktion TEXT NOT NULL DEFAULT '',
  email TEXT NOT NULL DEFAULT '', telefon TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'aktiv' CHECK (status IN ('aktiv','ehemalig')), notiz TEXT NOT NULL DEFAULT '',
  erstellt TEXT, geaendert TEXT, geloescht TEXT, nr INTEGER);
CREATE TABLE IF NOT EXISTS projekt (
  id TEXT PRIMARY KEY, name TEXT NOT NULL CHECK (length(trim(name)) >= 2), kunde_id TEXT REFERENCES organisation(id),
  phase TEXT NOT NULL DEFAULT 'Idee' CHECK (phase IN ('Idee','Gespräch','Angebot','Beauftragt','In Arbeit','Abgenommen','Abgeschlossen','pausiert','abgeschlossen','aktiv')),
  erkennung TEXT NOT NULL DEFAULT '', notiz_pfad TEXT, erstellt TEXT, geaendert TEXT, geloescht TEXT, paused INTEGER NOT NULL DEFAULT 0 CHECK (paused IN (0,1)), nr INTEGER);
CREATE TABLE IF NOT EXISTS termin (
  id TEXT PRIMARY KEY, titel TEXT NOT NULL CHECK (length(trim(titel)) >= 2), beginn TEXT NOT NULL CHECK (beginn GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]*'),
  ende TEXT NOT NULL DEFAULT '', projekt_id TEXT REFERENCES projekt(id), ort TEXT NOT NULL DEFAULT '', kalender_id TEXT, notiz TEXT NOT NULL DEFAULT '', erstellt TEXT, geaendert TEXT,
  geloescht TEXT, quelle TEXT NOT NULL DEFAULT '', entfallen TEXT, kal_key TEXT NOT NULL DEFAULT '', frueher TEXT NOT NULL DEFAULT '', mitbringen TEXT NOT NULL DEFAULT '',
  erwarten TEXT NOT NULL DEFAULT '', hinweise TEXT NOT NULL DEFAULT '', fuer TEXT NOT NULL DEFAULT '', nr INTEGER);
CREATE TABLE IF NOT EXISTS zugehoerig (
  person_id TEXT NOT NULL REFERENCES person(id), organisation_id TEXT NOT NULL REFERENCES organisation(id), funktion TEXT NOT NULL DEFAULT '', PRIMARY KEY (person_id, organisation_id));
CREATE TABLE IF NOT EXISTS beteiligt (
  projekt_id TEXT NOT NULL REFERENCES projekt(id), person_id TEXT NOT NULL REFERENCES person(id), rolle TEXT NOT NULL DEFAULT '', PRIMARY KEY (projekt_id, person_id));
CREATE TABLE IF NOT EXISTS teilnahme (
  termin_id TEXT NOT NULL REFERENCES termin(id), person_id TEXT NOT NULL REFERENCES person(id), PRIMARY KEY (termin_id, person_id));
CREATE TABLE IF NOT EXISTS alias (
  name TEXT NOT NULL COLLATE NOCASE, typ TEXT NOT NULL, ref_id TEXT NOT NULL, PRIMARY KEY (name, ref_id));
CREATE TABLE IF NOT EXISTS protokoll (
  nr INTEGER PRIMARY KEY AUTOINCREMENT, zeit TEXT NOT NULL, quelle TEXT NOT NULL, typ TEXT NOT NULL, ref_id TEXT NOT NULL, aktion TEXT NOT NULL, text TEXT NOT NULL DEFAULT '', vorher TEXT,
  nachher TEXT, zurueck TEXT);
CREATE TABLE IF NOT EXISTS spiegel (
  pfad TEXT PRIMARY KEY, hash TEXT NOT NULL, ref_id TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS aufgabe (
  nr INTEGER PRIMARY KEY, pfad TEXT NOT NULL DEFAULT '', text TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'offen', erstellt TEXT, gesehen TEXT, erledigt TEXT,
  frist TEXT NOT NULL DEFAULT '', geplant TEXT NOT NULL DEFAULT '', projekt_id TEXT, person_id TEXT, spalte TEXT NOT NULL DEFAULT '', note_text TEXT, note_due TEXT, note_status TEXT,
  conflict TEXT, state TEXT NOT NULL DEFAULT '', board_position INTEGER NOT NULL DEFAULT 0, priority TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS landmark (
  key TEXT PRIMARY KEY, kind TEXT NOT NULL DEFAULT '', title TEXT NOT NULL DEFAULT '', weight INTEGER NOT NULL DEFAULT 1, checked TEXT, mark TEXT NOT NULL DEFAULT '',
  other TEXT NOT NULL DEFAULT '', reason TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS project_plan (
  projekt_id TEXT PRIMARY KEY REFERENCES projekt(id), background TEXT NOT NULL DEFAULT '', objective TEXT NOT NULL DEFAULT '', objective_note TEXT, out_of_scope TEXT NOT NULL DEFAULT '',
  client_input TEXT NOT NULL DEFAULT '', assumptions TEXT NOT NULL DEFAULT '', contact_id TEXT REFERENCES person(id),
  contract_type TEXT NOT NULL DEFAULT 'service' CHECK (contract_type IN ('service','work')), billing_type TEXT NOT NULL DEFAULT 'effort' CHECK (billing_type IN ('effort','fixed')),
  day_rate_cents INTEGER NOT NULL DEFAULT 0 CHECK (day_rate_cents >= 0), expenses_cents INTEGER NOT NULL DEFAULT 0 CHECK (expenses_cents >= 0), cap_cents INTEGER CHECK (cap_cents >= 0),
  vat_percent REAL NOT NULL DEFAULT 19 CHECK (vat_percent >= 0), order_number TEXT NOT NULL DEFAULT '', funding_code TEXT NOT NULL DEFAULT '', created TEXT, changed TEXT,
  offer_number TEXT NOT NULL DEFAULT '', offer_date TEXT, offer_valid_until TEXT, offer_hide TEXT NOT NULL DEFAULT '', offer_template TEXT NOT NULL DEFAULT '', client_budget_cents INTEGER,
  client_budget_note TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS milestone (
  id TEXT PRIMARY KEY, projekt_id TEXT NOT NULL REFERENCES projekt(id), position INTEGER NOT NULL DEFAULT 0, name TEXT NOT NULL CHECK (length(trim(name)) >= 2), due_on TEXT,
  original_due_on TEXT, reached_on TEXT, decided_by_id TEXT REFERENCES person(id), payment_percent REAL CHECK (payment_percent BETWEEN 0 AND 100), created TEXT, changed TEXT, deleted TEXT);
CREATE TABLE IF NOT EXISTS work_package (
  id TEXT PRIMARY KEY, projekt_id TEXT NOT NULL REFERENCES projekt(id), milestone_id TEXT REFERENCES milestone(id), position INTEGER NOT NULL DEFAULT 0,
  name TEXT NOT NULL CHECK (length(trim(name)) >= 2), description TEXT NOT NULL DEFAULT '', result TEXT NOT NULL DEFAULT '', done_when TEXT NOT NULL DEFAULT '',
  client_input TEXT NOT NULL DEFAULT '', out_of_scope TEXT NOT NULL DEFAULT '', responsible_id TEXT REFERENCES person(id), planned_days REAL CHECK (planned_days >= 0),
  planned_is_estimate INTEGER NOT NULL DEFAULT 0 CHECK (planned_is_estimate IN (0,1)), remaining_days REAL CHECK (remaining_days >= 0), starts_on TEXT, ends_on TEXT,
  expenses_cents INTEGER NOT NULL DEFAULT 0 CHECK (expenses_cents >= 0), optional INTEGER NOT NULL DEFAULT 0 CHECK (optional IN (0,1)),
  status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','active','done','approved')), done_on TEXT, approved_on TEXT, approved_by_id TEXT REFERENCES person(id), created TEXT,
  changed TEXT, deleted TEXT, strand TEXT NOT NULL DEFAULT '', parent_id TEXT REFERENCES work_package(id), kind TEXT NOT NULL DEFAULT 'package' CHECK (kind IN ('package','category')),
  contract_id TEXT REFERENCES contract(id), strand_id TEXT REFERENCES strand(id), billing TEXT CHECK (billing IN ('fixed','time','none')), price_cents INTEGER CHECK (price_cents >= 0),
  priority TEXT NOT NULL DEFAULT '' CHECK (priority IN ('','low','medium','high')), progress_percent INTEGER CHECK (progress_percent BETWEEN 0 AND 100),
  board_position INTEGER NOT NULL DEFAULT 0, waiting INTEGER NOT NULL DEFAULT 0 CHECK (waiting IN (0,1)), waiting_for TEXT NOT NULL DEFAULT '',
  CHECK (starts_on IS NULL OR ends_on IS NULL OR ends_on >= starts_on));
CREATE TABLE IF NOT EXISTS package_dependency (
  package_id TEXT NOT NULL REFERENCES work_package(id), predecessor_id TEXT NOT NULL REFERENCES work_package(id), kind TEXT NOT NULL DEFAULT 'finish_start' CHECK (kind IN ('finish_start')),
  lag_days INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (package_id, predecessor_id), CHECK (package_id <> predecessor_id));
CREATE TABLE IF NOT EXISTS package_member (
  package_id TEXT NOT NULL REFERENCES work_package(id), person_id TEXT NOT NULL REFERENCES person(id), PRIMARY KEY (package_id, person_id));
CREATE TABLE IF NOT EXISTS package_task (
  aufgabe_nr INTEGER PRIMARY KEY REFERENCES aufgabe(nr), package_id TEXT NOT NULL REFERENCES work_package(id), position INTEGER NOT NULL DEFAULT 0, parent_nr INTEGER REFERENCES aufgabe(nr),
  CHECK (parent_nr IS NULL OR parent_nr <> aufgabe_nr));
CREATE TABLE IF NOT EXISTS package_meeting (
  termin_id TEXT PRIMARY KEY REFERENCES termin(id), package_id TEXT NOT NULL REFERENCES work_package(id));
CREATE TABLE IF NOT EXISTS time_entry (
  id TEXT PRIMARY KEY, package_id TEXT NOT NULL REFERENCES work_package(id), person_id TEXT REFERENCES person(id), termin_id TEXT REFERENCES termin(id), worked_on TEXT NOT NULL,
  days REAL NOT NULL CHECK (days > 0), activity TEXT NOT NULL DEFAULT '', billable INTEGER NOT NULL DEFAULT 1 CHECK (billable IN (0,1)), signed_on TEXT, created TEXT, changed TEXT,
  deleted TEXT, minutes INTEGER CHECK (minutes > 0), started_at TEXT, ended_at TEXT, rate_id TEXT REFERENCES rate(id), invoice_line_id TEXT REFERENCES invoice_line(id));
CREATE TABLE IF NOT EXISTS team_member (
  projekt_id TEXT NOT NULL REFERENCES projekt(id), person_id TEXT NOT NULL REFERENCES person(id), available_days REAL CHECK (available_days >= 0),
  internal_rate_cents INTEGER CHECK (internal_rate_cents >= 0), level TEXT, side TEXT CHECK (side IN ('own','partner','client')), role TEXT NOT NULL DEFAULT '', starts_on TEXT, ends_on TEXT,
  PRIMARY KEY (projekt_id, person_id));
CREATE TABLE IF NOT EXISTS absence (
  id TEXT PRIMARY KEY, person_id TEXT NOT NULL REFERENCES person(id), starts_on TEXT NOT NULL, ends_on TEXT NOT NULL, created TEXT, changed TEXT, deleted TEXT, CHECK (ends_on >= starts_on));
CREATE TABLE IF NOT EXISTS goal (
  id TEXT PRIMARY KEY, projekt_id TEXT NOT NULL REFERENCES projekt(id), position INTEGER NOT NULL DEFAULT 0, text TEXT NOT NULL CHECK (length(trim(text)) >= 2),
  level TEXT NOT NULL DEFAULT 'outcome' CHECK (level IN ('output','outcome','impact')), target_group TEXT NOT NULL DEFAULT '', due_on TEXT, accepted_by_id TEXT REFERENCES person(id),
  accepted_on TEXT, created TEXT, changed TEXT, deleted TEXT);
CREATE TABLE IF NOT EXISTS goal_package (
  goal_id TEXT NOT NULL REFERENCES goal(id), package_id TEXT NOT NULL REFERENCES work_package(id), PRIMARY KEY (goal_id, package_id));
CREATE TABLE IF NOT EXISTS indicator (
  id TEXT PRIMARY KEY, goal_id TEXT NOT NULL REFERENCES goal(id), name TEXT NOT NULL DEFAULT '', unit TEXT NOT NULL DEFAULT '', baseline REAL, target REAL, source TEXT NOT NULL DEFAULT '',
  rhythm TEXT NOT NULL DEFAULT '', collected_by TEXT REFERENCES person(id), created TEXT, changed TEXT, deleted TEXT);
CREATE TABLE IF NOT EXISTS measurement (
  id TEXT PRIMARY KEY, indicator_id TEXT NOT NULL REFERENCES indicator(id), measured_on TEXT NOT NULL, value REAL NOT NULL, source TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '',
  created TEXT, changed TEXT, deleted TEXT);
CREATE TABLE IF NOT EXISTS log_entry (
  id TEXT PRIMARY KEY, projekt_id TEXT NOT NULL REFERENCES projekt(id), number INTEGER NOT NULL, kind TEXT NOT NULL CHECK (kind IN ('risk','decision','change','question')),
  text TEXT NOT NULL CHECK (length(trim(text)) >= 2), owner_id TEXT REFERENCES person(id), recorded_on TEXT NOT NULL, due_on TEXT, action TEXT NOT NULL DEFAULT '',
  priority TEXT NOT NULL DEFAULT 'medium' CHECK (priority IN ('low','medium','high')), status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','active','closed')),
  probability TEXT CHECK (probability IN ('low','medium','high')), impact TEXT CHECK (impact IN ('low','medium','high')), extra_days REAL, extra_cents INTEGER, confirmed_on TEXT,
  source TEXT NOT NULL DEFAULT '', created TEXT, changed TEXT, deleted TEXT, shown INTEGER NOT NULL DEFAULT 0, UNIQUE (projekt_id, number));
CREATE TABLE IF NOT EXISTS document_version (
  id TEXT PRIMARY KEY, projekt_id TEXT NOT NULL REFERENCES projekt(id), kind TEXT NOT NULL CHECK (kind IN ('offer','plan','status','timesheet','approval','change','final')),
  number TEXT NOT NULL DEFAULT '', version INTEGER NOT NULL DEFAULT 1, issued_on TEXT, valid_until TEXT, recipient_id TEXT REFERENCES person(id), total_cents INTEGER,
  content TEXT NOT NULL DEFAULT '{}', file_path TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','sent','accepted','rejected')), created TEXT,
  changed TEXT, deleted TEXT, UNIQUE (projekt_id, kind, number, version));
CREATE TABLE IF NOT EXISTS evaluation (
  id TEXT PRIMARY KEY, projekt_id TEXT NOT NULL REFERENCES projekt(id), evaluated_on TEXT, kind TEXT NOT NULL DEFAULT 'final' CHECK (kind IN ('interim','final','follow_up')),
  goal_answer TEXT NOT NULL DEFAULT '', effect_answer TEXT NOT NULL DEFAULT '', economy_answer TEXT NOT NULL DEFAULT '', lasting_answer TEXT NOT NULL DEFAULT '',
  lessons_answer TEXT NOT NULL DEFAULT '', created TEXT, changed TEXT, deleted TEXT, show_lessons INTEGER NOT NULL DEFAULT 0, period_from TEXT, period_to TEXT);
CREATE TABLE IF NOT EXISTS picture_entry (
  projekt_id TEXT NOT NULL REFERENCES projekt(id), entry TEXT NOT NULL, strand TEXT NOT NULL DEFAULT '', hidden INTEGER NOT NULL DEFAULT 0 CHECK (hidden IN (0,1)),
  strand_id TEXT REFERENCES strand(id), PRIMARY KEY (projekt_id, entry));
CREATE TABLE IF NOT EXISTS suggestion (
  id TEXT PRIMARY KEY, projekt_id TEXT NOT NULL REFERENCES projekt(id), target_table TEXT NOT NULL, target_id TEXT, payload TEXT NOT NULL, text TEXT NOT NULL,
  source_path TEXT NOT NULL DEFAULT '', source_place TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','accepted','rejected')), created TEXT,
  changed TEXT, deleted TEXT);
CREATE TABLE IF NOT EXISTS strand (
  id TEXT PRIMARY KEY, projekt_id TEXT NOT NULL REFERENCES projekt(id), position INTEGER NOT NULL DEFAULT 0, name TEXT NOT NULL CHECK (length(trim(name)) >= 2),
  note TEXT NOT NULL DEFAULT '', role TEXT CHECK (role IN ('lead','contribute','advise','observe')),
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','waiting','paused','done')), starts_on TEXT, ends_on TEXT, created TEXT, changed TEXT, deleted TEXT,
  CHECK (starts_on IS NULL OR ends_on IS NULL OR ends_on >= starts_on));
CREATE TABLE IF NOT EXISTS task_strand (
  aufgabe_nr INTEGER PRIMARY KEY REFERENCES aufgabe(nr), strand_id TEXT NOT NULL REFERENCES strand(id));
CREATE TABLE IF NOT EXISTS contract (
  id TEXT PRIMARY KEY, projekt_id TEXT NOT NULL REFERENCES projekt(id), parent_id TEXT REFERENCES contract(id), position INTEGER NOT NULL DEFAULT 0,
  name TEXT NOT NULL CHECK (length(trim(name)) >= 2), kind TEXT NOT NULL DEFAULT 'time' CHECK (kind IN ('fixed','packages','time','framework')),
  legal_form TEXT NOT NULL DEFAULT 'service' CHECK (legal_form IN ('service','work')),
  step TEXT NOT NULL DEFAULT 'offer' CHECK (step IN ('tender','offer','order','delivery','acceptance','invoice','closed')), client_id TEXT REFERENCES organisation(id),
  contact_id TEXT REFERENCES person(id), order_number TEXT NOT NULL DEFAULT '', funding_code TEXT NOT NULL DEFAULT '', ordered_on TEXT, starts_on TEXT, ends_on TEXT,
  cap_cents INTEGER CHECK (cap_cents >= 0), expenses_cents INTEGER NOT NULL DEFAULT 0 CHECK (expenses_cents >= 0), vat_percent REAL NOT NULL DEFAULT 19 CHECK (vat_percent >= 0),
  payment_days INTEGER CHECK (payment_days >= 0), minutes_per_day INTEGER NOT NULL DEFAULT 480 CHECK (minutes_per_day BETWEEN 60 AND 1440),
  rounding_minutes INTEGER NOT NULL DEFAULT 15 CHECK (rounding_minutes IN (1,15,30,60)), offer_number TEXT NOT NULL DEFAULT '', offer_date TEXT, offer_valid_until TEXT,
  offer_hide TEXT NOT NULL DEFAULT '', offer_template TEXT NOT NULL DEFAULT '', folder TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '', created TEXT, changed TEXT, deleted TEXT,
  bill_name TEXT NOT NULL DEFAULT '', bill_unit TEXT NOT NULL DEFAULT '', bill_street TEXT NOT NULL DEFAULT '', bill_postcode TEXT NOT NULL DEFAULT '', bill_city TEXT NOT NULL DEFAULT '',
  bill_email TEXT NOT NULL DEFAULT '', bill_vat_id TEXT NOT NULL DEFAULT '', buyer_reference TEXT NOT NULL DEFAULT '', vat_note TEXT NOT NULL DEFAULT '',
  tender_kind TEXT NOT NULL DEFAULT '', tender_number TEXT NOT NULL DEFAULT '', tender_url TEXT NOT NULL DEFAULT '', tender_note TEXT NOT NULL DEFAULT '',
  CHECK (parent_id IS NULL OR parent_id <> id), CHECK (starts_on IS NULL OR ends_on IS NULL OR ends_on >= starts_on));
CREATE TABLE IF NOT EXISTS rate (
  id TEXT PRIMARY KEY, contract_id TEXT NOT NULL REFERENCES contract(id), label TEXT NOT NULL DEFAULT '', person_id TEXT REFERENCES person(id),
  unit TEXT NOT NULL DEFAULT 'day' CHECK (unit IN ('hour','day')), cents INTEGER NOT NULL DEFAULT 0 CHECK (cents >= 0), valid_from TEXT, valid_until TEXT, created TEXT, changed TEXT,
  deleted TEXT, fixed_on TEXT, CHECK (valid_from IS NULL OR valid_until IS NULL OR valid_until >= valid_from));
CREATE TABLE IF NOT EXISTS contract_deadline (
  id TEXT PRIMARY KEY, contract_id TEXT NOT NULL REFERENCES contract(id), name TEXT NOT NULL CHECK (length(trim(name)) >= 2), due_on TEXT NOT NULL, due_time TEXT NOT NULL DEFAULT '',
  done_on TEXT, note TEXT NOT NULL DEFAULT '', created TEXT, changed TEXT, deleted TEXT);
CREATE TABLE IF NOT EXISTS contract_duty (
  id TEXT PRIMARY KEY, contract_id TEXT NOT NULL REFERENCES contract(id), text TEXT NOT NULL CHECK (length(trim(text)) >= 2), owner_id TEXT REFERENCES person(id), due_on TEXT, done_on TEXT,
  source TEXT NOT NULL DEFAULT '', created TEXT, changed TEXT, deleted TEXT);
CREATE TABLE IF NOT EXISTS evidence (
  id TEXT PRIMARY KEY, name TEXT NOT NULL CHECK (length(trim(name)) >= 2), kind TEXT NOT NULL DEFAULT 'evidence' CHECK (kind IN ('evidence','declaration','guarantee','insurance')),
  organisation_id TEXT REFERENCES organisation(id), issued_on TEXT, valid_until TEXT, amount_cents INTEGER CHECK (amount_cents >= 0), file_path TEXT NOT NULL DEFAULT '',
  note TEXT NOT NULL DEFAULT '', created TEXT, changed TEXT, deleted TEXT);
CREATE TABLE IF NOT EXISTS evidence_use (
  evidence_id TEXT NOT NULL REFERENCES evidence(id), contract_id TEXT NOT NULL REFERENCES contract(id), required INTEGER NOT NULL DEFAULT 1 CHECK (required IN (0,1)),
  PRIMARY KEY (evidence_id, contract_id));
CREATE TABLE IF NOT EXISTS invoice (
  id TEXT PRIMARY KEY, contract_id TEXT NOT NULL REFERENCES contract(id), number TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','issued','paid','cancelled')), issued_on TEXT, due_on TEXT, paid_on TEXT, paid_cents INTEGER CHECK (paid_cents >= 0),
  period_from TEXT, period_to TEXT, cancels_id TEXT REFERENCES invoice(id), file_path TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '', created TEXT, changed TEXT, deleted TEXT,
  snapshot TEXT NOT NULL DEFAULT '', xml TEXT NOT NULL DEFAULT '', xml_path TEXT NOT NULL DEFAULT '', pdf_path TEXT NOT NULL DEFAULT '', sheet_path TEXT NOT NULL DEFAULT '', sent_on TEXT,
  kind TEXT NOT NULL DEFAULT 'single' CHECK (kind IN ('single','interim','final')));
CREATE TABLE IF NOT EXISTS invoice_line (
  id TEXT PRIMARY KEY, invoice_id TEXT NOT NULL REFERENCES invoice(id), position INTEGER NOT NULL DEFAULT 0, package_id TEXT REFERENCES work_package(id),
  text TEXT NOT NULL CHECK (length(trim(text)) >= 2), quantity REAL NOT NULL DEFAULT 1, unit TEXT NOT NULL DEFAULT 'day' CHECK (unit IN ('hour','day','piece')),
  price_cents INTEGER NOT NULL DEFAULT 0, vat_percent REAL NOT NULL DEFAULT 19 CHECK (vat_percent >= 0), created TEXT, changed TEXT, deleted TEXT,
  source TEXT NOT NULL DEFAULT 'manual' CHECK (source IN ('time','package','payment','manual')), milestone_id TEXT REFERENCES milestone(id), rate_id TEXT REFERENCES rate(id),
  share_percent REAL CHECK (share_percent > 0 AND share_percent <= 100), own_text INTEGER NOT NULL DEFAULT 0 CHECK (own_text IN (0,1)));
CREATE TABLE IF NOT EXISTS change_request (
  id TEXT PRIMARY KEY, contract_id TEXT NOT NULL REFERENCES contract(id), number INTEGER NOT NULL, title TEXT NOT NULL CHECK (length(trim(title)) >= 2), reason TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','sent','accepted','rejected')), sent_on TEXT, decided_on TEXT, decided_by_id TEXT REFERENCES person(id), created TEXT,
  changed TEXT, deleted TEXT, UNIQUE (contract_id, number), CHECK (status <> 'accepted' OR (decided_on IS NOT NULL AND decided_by_id IS NOT NULL)));
CREATE TABLE IF NOT EXISTS change_item (
  id TEXT PRIMARY KEY, change_id TEXT NOT NULL REFERENCES change_request(id), target_table TEXT NOT NULL, target_id TEXT, field TEXT NOT NULL, old_value TEXT, new_value TEXT, created TEXT,
  changed TEXT, deleted TEXT);
CREATE TABLE IF NOT EXISTS baseline (
  id TEXT PRIMARY KEY, contract_id TEXT NOT NULL REFERENCES contract(id), version INTEGER NOT NULL, reason TEXT NOT NULL CHECK (length(trim(reason)) >= 2), fixed_on TEXT NOT NULL,
  change_id TEXT REFERENCES change_request(id), created TEXT, UNIQUE (contract_id, version));
CREATE TABLE IF NOT EXISTS baseline_package (
  baseline_id TEXT NOT NULL REFERENCES baseline(id), package_id TEXT NOT NULL REFERENCES work_package(id), name TEXT NOT NULL, starts_on TEXT, ends_on TEXT, days REAL, cents INTEGER,
  optional INTEGER NOT NULL DEFAULT 0 CHECK (optional IN (0,1)), PRIMARY KEY (baseline_id, package_id));
CREATE TABLE IF NOT EXISTS criterion (
  id TEXT PRIMARY KEY, package_id TEXT REFERENCES work_package(id), aufgabe_nr INTEGER REFERENCES aufgabe(nr), position INTEGER NOT NULL DEFAULT 0,
  text TEXT NOT NULL CHECK (length(trim(text)) >= 2), done_on TEXT, created TEXT, changed TEXT, deleted TEXT, CHECK ((package_id IS NULL) <> (aufgabe_nr IS NULL)));
CREATE TABLE IF NOT EXISTS current_state (
  id TEXT PRIMARY KEY, projekt_id TEXT NOT NULL REFERENCES projekt(id), strand_id TEXT REFERENCES strand(id), text TEXT NOT NULL CHECK (length(trim(text)) >= 2), stated_on TEXT NOT NULL,
  source TEXT NOT NULL DEFAULT '', created TEXT, changed TEXT, deleted TEXT);
CREATE TABLE IF NOT EXISTS valid_fact (
  id TEXT PRIMARY KEY, projekt_id TEXT NOT NULL REFERENCES projekt(id), strand_id TEXT REFERENCES strand(id), position INTEGER NOT NULL DEFAULT 0,
  kind TEXT NOT NULL DEFAULT 'decision' CHECK (kind IN ('decision','frame','document','role','question')), text TEXT NOT NULL CHECK (length(trim(text)) >= 2), valid_from TEXT, ended_on TEXT,
  source TEXT NOT NULL DEFAULT '', created TEXT, changed TEXT, deleted TEXT);
"""

# Indexes and triggers of 2.6.0
RULES = """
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
CREATE INDEX i_package_task ON package_task(package_id);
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
"""

CONTRACT = {"contract_type": "legal_form", "expenses_cents": "expenses_cents", "cap_cents": "cap_cents", "vat_percent": "vat_percent", "order_number": "order_number", "funding_code": "funding_code",
            "offer_number": "offer_number", "offer_date": "offer_date", "offer_valid_until": "offer_valid_until", "offer_hide": "offer_hide", "offer_template": "offer_template"}
START = {"contract_type": "service", "billing_type": "effort", "vat_percent": 19}
PLAN_GONE = tuple(CONTRACT) + ("billing_type", "day_rate_cents", "objective_note")
BELONGS = """CREATE TABLE zugehoerig_new (
  id TEXT PRIMARY KEY, person_id TEXT NOT NULL REFERENCES person(id), organisation_id TEXT REFERENCES organisation(id),
  funktion TEXT NOT NULL DEFAULT '', main INTEGER NOT NULL DEFAULT 0 CHECK (main IN (0,1)), starts_on TEXT, ends_on TEXT,
  CHECK (organisation_id IS NOT NULL OR length(trim(funktion)) > 0), CHECK (main = 0 OR ends_on IS NULL),
  CHECK (starts_on IS NULL OR ends_on IS NULL OR ends_on >= starts_on))"""
ALIAS = """CREATE TABLE alias_new (name TEXT NOT NULL COLLATE NOCASE, typ TEXT NOT NULL, ref_id TEXT NOT NULL,
  kind TEXT NOT NULL DEFAULT 'name' CHECK (kind IN ('name','keyword')), PRIMARY KEY (name, ref_id, kind))"""
STEP_OF_PHASE = {"Idee": "tender", "Gespräch": "tender", "Angebot": "offer", "Beauftragt": "delivery", "aktiv": "delivery", "pausiert": "delivery", "abgeschlossen": "closed"}
MAIN_CONTRACT = "Hauptauftrag"
CASES = project_status.CASES
LEGACY = ("pausiert", "abgeschlossen", "aktiv")              # words of the status until 2.3.0
PHASE = "phase TEXT NOT NULL DEFAULT 'Idee' CHECK (phase IN (%s))"
# What contract.step of the main contract meant until 2.3.0, and where it said the same as the status
OF_STEP = project_status.OF_STEP
AGREE = {"Idee": ("tender", "offer"), "Gespräch": ("tender", "offer"), "Angebot": ("tender", "offer"), "Beauftragt": ("order", "delivery"), "aktiv": ("order", "delivery"), "In Arbeit": ("order", "delivery"),
         "Abgenommen": ("acceptance", "invoice"), "abgeschlossen": ("closed",), "Abgeschlossen": ("closed",)}


class Failed(Exception):
    """The text is meant for people."""


def _now():
    return dt.datetime.now().isoformat(timespec="seconds")


_fold = project_basics.fold


def rows(db, sql, *a):
    return [dict(r) for r in db.execute(sql, a)]


def one(db, sql, *a):
    return db.execute(sql, a).fetchone()[0]


# ---------------------------------------------------------------- tables
def parts(body):
    """Split the inside of a CREATE TABLE at the commas between columns and rules."""
    out, depth, quote, last = [], 0, "", 0
    for i, c in enumerate(body):
        if quote:
            quote = "" if c == quote else quote
        elif c in "'\"":
            quote = c
        elif c in "()":
            depth += 1 if c == "(" else -1
        elif c == "," and not depth:
            out.append(body[last:i].strip())
            last = i + 1
    return out + [body[last:].strip()]


def is_rule(p):
    return re.split(r"\W", p, maxsplit=1)[0].upper() in ("CHECK", "PRIMARY", "UNIQUE", "FOREIGN", "CONSTRAINT")


def rebuild(db, table, drop=(), change=None, add=()):
    """Build a table anew without some columns, with changed or further ones. SQLite cannot change a rule of a column in place
    (https://www.sqlite.org/lang_altertable.html). Columns that came later stand behind the rules of the table, here they move in front."""
    sql = one(db, "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?", table)
    have = {r[1] for r in db.execute("PRAGMA table_info(%s)" % table)}
    P = [p for p in parts(sql[sql.index("(") + 1:sql.rindex(")")]) if p.split()[0] not in drop]
    P = [(change or {}).get(p.split()[0], p) for p in P] + list(add)
    db.execute("CREATE TABLE %s_new (%s)" % (table, ",\n  ".join([p for p in P if not is_rule(p)] + [p for p in P if is_rule(p)])))
    cols = ", ".join(r[1] for r in db.execute("PRAGMA table_info(%s_new)" % table) if r[1] in have)
    db.execute("INSERT INTO %s_new (%s) SELECT %s FROM %s" % (table, cols, cols, table))
    swap(db, table)


def swap(db, table):
    db.execute("DROP TABLE " + table)
    db.execute("ALTER TABLE %s_new RENAME TO %s" % (table, table))


# ---------------------------------------------------------------- 1. up to 2.5
def _plans_without_contract(db):
    """Plans with data of an offer or order, for which there was never a contract."""
    return db.execute("SELECT x.*, p.phase, p.name AS project FROM project_plan x JOIN projekt p ON p.id = x.projekt_id WHERE x.projekt_id NOT IN (SELECT projekt_id FROM contract) AND "
                      "(x.day_rate_cents > 0 OR x.expenses_cents > 0 OR x.cap_cents IS NOT NULL OR x.vat_percent <> 19 OR x.order_number <> '' OR x.funding_code <> '' OR x.offer_number <> '' "
                      "OR x.offer_date IS NOT NULL OR x.offer_valid_until IS NOT NULL OR x.offer_hide <> '' OR x.offer_template <> '' OR x.billing_type <> 'effort' OR x.contract_type <> 'service' "
                      "OR x.projekt_id IN (SELECT projekt_id FROM document_version WHERE kind = 'offer' AND deleted IS NULL))").fetchall()


def _contracts(db):
    rows = _plans_without_contract(db)
    for r in rows:
        r = dict(r)
        offers = [x[0] for x in db.execute("SELECT status FROM document_version WHERE projekt_id = ? AND kind = 'offer' AND deleted IS NULL", (r["projekt_id"],))]
        step = STEP_OF_PHASE.get(r["phase"], "offer")
        if step == "tender" and offers:
            step = "offer"
        v = {"id": new_id("con"), "projekt_id": r["projekt_id"], "position": 1, "name": MAIN_CONTRACT, "kind": "fixed" if r["billing_type"] == "fixed" else "time", "step": step, "created": _now(), "changed": _now()}
        v.update({c: r[f] for f, c in CONTRACT.items()})
        db.execute("INSERT INTO contract (%s) VALUES (%s)" % (", ".join(v), ", ".join("?" * len(v))), list(v.values()))
        if r["day_rate_cents"]:
            db.execute("INSERT INTO rate (id, contract_id, unit, cents, created, changed) VALUES (?, ?, 'day', ?, ?, ?)", (new_id("rat"), v["id"], r["day_rate_cents"], _now(), _now()))
    return len(rows)


def _strands(db):
    """One strand per name and project. Names that are only similar stay separate and appear in the check of the database."""
    n = 0
    for table, key in (("work_package", "id"), ("picture_entry", "entry")):
        order = "position, created" if table == "work_package" else "entry"
        gone = " AND deleted IS NULL" if table == "work_package" else ""
        for r in db.execute("SELECT %s AS k, projekt_id, strand FROM %s WHERE strand <> '' AND strand_id IS NULL%s ORDER BY %s" % (key, table, gone, order)).fetchall():
            sid, new = project_basics.strand_id(db, r["projekt_id"], r["strand"])
            n += new
            if sid:
                db.execute("UPDATE %s SET strand_id = ? WHERE projekt_id = ? AND %s = ?" % (table, key), (sid, r["projekt_id"], r["k"]))
            else:                    # a single character is no name of a strand
                db.execute("UPDATE %s SET strand = '' WHERE projekt_id = ? AND %s = ?" % (table, key), (r["projekt_id"], r["k"]))
    return n


def _minutes(db):
    """Booked days become minutes. The sums before and after are compared, the days stay as they are."""
    rows = db.execute("SELECT id, days FROM time_entry WHERE minutes IS NULL").fetchall()
    for r in rows:
        db.execute("UPDATE time_entry SET minutes = ? WHERE id = ?", (minutes_of(r["days"]), r["id"]))
    d = db.execute("SELECT count(*), coalesce(sum(days), 0), coalesce(sum(minutes), 0) FROM time_entry").fetchone()
    if rows:
        got = db.execute("SELECT coalesce(sum(minutes), 0) FROM time_entry WHERE id IN (%s)" % ",".join("?" * len(rows)), [r["id"] for r in rows]).fetchone()[0] if len(rows) < 900 else d[2]
        want = sum(r["days"] for r in rows) * MINUTES_PER_DAY if len(rows) < 900 else d[1] * MINUTES_PER_DAY
        if abs(got - want) > len(rows):         # at most half a minute per entry is rounding (one minute for the shortest)
            raise ValueError("Umrechnung der Buchungen: %s Minuten statt %s" % (got, want))
    return {"entries": d[0], "days": round(d[1], 4), "minutes": d[2]}


def one_place(db):
    """Every value stands in one place (rule since 2.4.0). Clears what an older version or an old entry of the log wrote a second time.
    Where both places differ, the one counts that the project page has shown so far."""
    for r in db.execute("SELECT projekt_id, person_id, role FROM team_member WHERE role <> ''").fetchall():
        db.execute("INSERT OR IGNORE INTO beteiligt (projekt_id, person_id, rolle) VALUES (?, ?, '')", (r["projekt_id"], r["person_id"]))
        db.execute("UPDATE beteiligt SET rolle = ? WHERE projekt_id = ? AND person_id = ?", (r["role"], r["projekt_id"], r["person_id"]))
        db.execute("UPDATE team_member SET role = '' WHERE projekt_id = ? AND person_id = ?", (r["projekt_id"], r["person_id"]))
    db.execute("UPDATE work_package SET strand = '' WHERE strand <> '' AND strand_id IS NOT NULL")
    db.execute("UPDATE picture_entry SET strand = '' WHERE strand <> '' AND strand_id IS NOT NULL")
    for r in db.execute("SELECT c.id, c.projekt_id, c.contact_id, c.client_id, p.kunde_id FROM contract c JOIN projekt p ON p.id = c.projekt_id WHERE (c.contact_id IS NOT NULL OR c.client_id IS NOT NULL) "
                        "AND c.id = (SELECT id FROM contract WHERE projekt_id = c.projekt_id AND deleted IS NULL AND parent_id IS NULL ORDER BY position, created, id LIMIT 1)").fetchall():
        if r["contact_id"] and db.execute("SELECT 1 FROM project_plan WHERE projekt_id = ?", (r["projekt_id"],)).fetchone():
            db.execute("UPDATE project_plan SET contact_id = ? WHERE projekt_id = ?", (r["contact_id"], r["projekt_id"]))
            db.execute("UPDATE contract SET contact_id = NULL WHERE id = ?", (r["id"],))
        if r["client_id"] and r["client_id"] == r["kunde_id"]:
            db.execute("UPDATE contract SET client_id = NULL WHERE id = ?", (r["id"],))


def _status(db):
    """Old words become the one status of 2.4.0. Where the project and its main contract said something different, people decide (page „Prüfen“)."""
    first = not one(db, "SELECT count(*) FROM meta WHERE k = ?", CASES)
    cases, main = {}, {}
    for r in rows(db, "SELECT projekt_id, step FROM contract WHERE deleted IS NULL AND parent_id IS NULL ORDER BY position DESC, created DESC, id DESC"):
        main[r["projekt_id"]] = r["step"]                       # the first one is the main contract and is read last
    for r in rows(db, "SELECT id, phase, geloescht FROM projekt"):
        step, v = main.get(r["id"]), {}
        if r["phase"] in LEGACY:
            v = project_status.values(r["phase"])
            if v["paused"]:
                known = project_status.before_pause(db, r["id"]) or OF_STEP.get(step)
                v["phase"] = known or "Beauftragt"
                if first and not known and not r["geloescht"]:
                    cases[r["id"]] = {"phase": v["phase"], "step": ""}
            db.execute("UPDATE projekt SET phase = ?, paused = ? WHERE id = ?", (v["phase"], v["paused"], r["id"]))
        phase = v.get("phase", r["phase"])
        if first and step and not r["geloescht"] and step not in AGREE.get(phase, ()) and OF_STEP[step] != phase:
            cases[r["id"]] = {"phase": phase, "step": step}
    if first:
        db.execute("INSERT INTO meta (k, v) VALUES (?, ?)", (CASES, json.dumps(cases, ensure_ascii=False)))


def statements(sql):
    """One statement each. Inside a trigger no line ends with a semicolon, except its last one."""
    return [s for s in re.split(r";\s*\n(?=CREATE|\Z)", sql.strip() + "\n") if s.strip()]


def older(db):
    """Everything up to 2.5. Each step only takes what is not done yet, so it does not matter which version the database comes from."""
    for sql in statements(OLD_SCHEMA):
        db.execute(sql)
    for sql in statements(OLD_SCHEMA):
        table = sql.split("(")[0].split()[-1]
        have = {r[1] for r in db.execute("PRAGMA table_info(%s)" % table)}
        for p in parts(sql[sql.index("(") + 1:sql.rindex(")")]):
            name = p.split()[0]
            if name not in have and not is_rule(p):
                db.execute("ALTER TABLE %s ADD COLUMN %s" % (table, p))
    if "'In Arbeit'" not in one(db, "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'projekt'"):
        rebuild(db, "projekt", change={"phase": PHASE % ",".join("'%s'" % x for x in project_status.STATES + LEGACY)})
    _contracts(db)
    _strands(db)
    _minutes(db)
    one_place(db)
    _status(db)
    for t in ("organisation", "person", "projekt", "termin"):           # readable numbers in the order of creation
        n = max(one(db, "SELECT max(nr) FROM " + t) or 0, int((db.execute("SELECT v FROM meta WHERE k = ?", ("nr_" + t,)).fetchone() or ["0"])[0] or 0))
        for r in rows(db, "SELECT id FROM %s WHERE nr IS NULL ORDER BY erstellt, rowid" % t):
            n += 1
            db.execute("UPDATE %s SET nr = ? WHERE id = ?" % t, (n, r["id"]))
        db.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", ("nr_" + t, str(n)))


# ---------------------------------------------------------------- 2. to 2.6.0: contacts
def employers(db, rep):
    """person.organisation_id and person.funktion go to the table of memberships, where the main one is marked. Two different functions at
    the same organisation are kept side by side."""
    db.execute(BELONGS)
    n = 0
    for p in rows(db, "SELECT id, name, organisation_id, funktion FROM person ORDER BY nr"):
        more = {r["organisation_id"]: r["funktion"] for r in rows(db, "SELECT organisation_id, funktion FROM zugehoerig WHERE person_id = ? ORDER BY rowid", p["id"])}
        L = []
        if p["organisation_id"] or p["funktion"].strip():
            f = p["funktion"]
            if p["organisation_id"] in more:              # stood in both places
                other = more.pop(p["organisation_id"])
                f = ", ".join(dict.fromkeys(x.strip() for x in (f, other) if x.strip()))
                rep["double"]["employer"] += 1
            L.append((p["organisation_id"], f, 1))
        for o, f, main in L + [(o, f, 0) for o, f in more.items()]:
            n += 1
            db.execute("INSERT INTO zugehoerig_new (id, person_id, organisation_id, funktion, main) VALUES (?, ?, ?, ?, ?)", ("bel-%06d" % n, p["id"], o, f, main))
    swap(db, "zugehoerig")
    rebuild(db, "person", ("organisation_id", "funktion"))


def keywords(db):
    """The words that recognize the meetings of a project stand with the other names, marked as keyword: they need not be unique."""
    db.execute(ALIAS)
    db.execute("INSERT INTO alias_new (name, typ, ref_id) SELECT name, typ, ref_id FROM alias")
    for p in rows(db, "SELECT id, erkennung FROM projekt WHERE trim(erkennung) <> ''"):
        for w in dict.fromkeys(x.strip() for x in re.split(r"[;\n]", p["erkennung"]) if x.strip()):
            db.execute("INSERT OR IGNORE INTO alias_new (name, typ, ref_id, kind) VALUES (?, 'projekt', ?, 'keyword')", (w, p["id"]))
    swap(db, "alias")
    rebuild(db, "projekt", ("erkennung",), {"phase": PHASE % ",".join("'%s'" % x for x in project_status.STATES)})


# ---------------------------------------------------------------- projects
def team(db, rep):
    """beteiligt and team_member become one table. Who was only in team_member had left the project already and does not come back."""
    who = {r["id"]: r["name"] for r in rows(db, "SELECT id, name FROM person")}
    here = {(r["projekt_id"], r["person_id"]): r["rolle"] for r in rows(db, "SELECT * FROM beteiligt ORDER BY rowid")}
    for r in rows(db, "SELECT * FROM team_member"):
        key = (r["projekt_id"], r["person_id"])
        if key in here:
            continue
        rest = {c: v for c, v in r.items() if c not in ("projekt_id", "person_id") and v not in (None, "")}
        if r["role"]:
            here[key] = r["role"]                         # 2.5.x adds them to the project whenever it opens the database
        elif r["ends_on"]:
            here[key] = ""                                # left on a known day: that is history and stays
        else:
            if rest:
                rep["left"].append({"what": "Angaben zu einer Person, die nicht mehr im Projekt ist", "of": who[r["person_id"]], "value": rest})
            db.execute("DELETE FROM team_member WHERE projekt_id = ? AND person_id = ?", key)
    for (pid, per), role in here.items():
        db.execute("INSERT OR IGNORE INTO team_member (projekt_id, person_id) VALUES (?, ?)", (pid, per))
        if role:
            db.execute("UPDATE team_member SET role = ? WHERE projekt_id = ? AND person_id = ?", (role, pid, per))
    db.execute("DROP TABLE beteiligt")


def log(db, rep):
    """What counts now goes to the log. The extra effort of a change goes to a change request."""
    rebuild(db, "log_entry", change={"kind": "kind TEXT NOT NULL CHECK (kind IN ('risk','decision','change','question','frame'))"},
            add=("strand_id TEXT REFERENCES strand(id)", "ended_on TEXT", "position INTEGER NOT NULL DEFAULT 0"))
    day = lambda s: (s or dt.date.today().isoformat())[:10]
    for f in rows(db, "SELECT * FROM valid_fact ORDER BY projekt_id, position, created, id"):
        kind = f["kind"] if f["kind"] in ("decision", "question") else "frame"
        text = {"role": "Zuständigkeit: ", "document": "Dokument: "}.get(f["kind"], "") + f["text"]
        twin = next((x for x in rows(db, "SELECT * FROM log_entry WHERE projekt_id = ? AND kind = ? AND deleted IS NULL", f["projekt_id"], kind) if _fold(x["text"]).rstrip(" .") == _fold(text).rstrip(" .")), None)
        if twin and not f["deleted"]:
            db.execute("UPDATE log_entry SET strand_id = coalesce(strand_id, ?), ended_on = coalesce(ended_on, ?), position = ?, source = CASE WHEN source = '' THEN ? ELSE source END WHERE id = ?",
                       (f["strand_id"], f["ended_on"], f["position"], f["source"], twin["id"]))
            # the list "what counts now" was the more exact of the two: its state decides, and the report names the difference
            state = "closed" if f["ended_on"] or kind != "question" else "open"
            if (twin["status"] == "closed") != (state == "closed"):
                db.execute("UPDATE log_entry SET status = ?, confirmed_on = CASE WHEN ? = 'open' THEN NULL ELSE confirmed_on END WHERE id = ?", (state, state, twin["id"]))
                rep["left"].append({"what": "Eintrag im Logbuch war %s, nach „Was jetzt gilt“ %s" % (("erledigt", "ist er offen") if state == "open" else ("offen", "ist er abgeschlossen")),
                                    "of": one(db, "SELECT name FROM projekt WHERE id = ?", f["projekt_id"]), "value": twin["text"]})
            rep["double"]["decision"] += 1
            continue
        n = (one(db, "SELECT max(number) FROM log_entry WHERE projekt_id = ?", f["projekt_id"]) or 0) + 1
        db.execute("INSERT INTO log_entry (id, projekt_id, number, kind, text, recorded_on, status, source, strand_id, ended_on, position, created, changed, deleted) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   (f["id"], f["projekt_id"], n, kind, text, min(day(f["valid_from"] or f["created"]), f["ended_on"] or "9999"), "open" if kind == "question" and not f["ended_on"] else "closed", f["source"], f["strand_id"], f["ended_on"], f["position"], f["created"], f["changed"], f["deleted"]))
    db.execute("DROP TABLE valid_fact")
    for x in rows(db, "SELECT * FROM log_entry WHERE confirmed_on IS NOT NULL OR extra_days IS NOT NULL OR extra_cents IS NOT NULL"):
        extra = [("%g Tag%s" % (x["extra_days"], "" if x["extra_days"] == 1 else "e")).replace(".", ",") if x["extra_days"] else "", ("%.2f €" % (x["extra_cents"] / 100)).replace(".", ",") if x["extra_cents"] else ""]
        extra = ", ".join(e for e in extra if e)
        if x["kind"] == "decision" and x["confirmed_on"]:
            db.execute("UPDATE log_entry SET recorded_on = ? WHERE id = ?", (x["confirmed_on"], x["id"]))
        elif x["kind"] != "change" and x["confirmed_on"]:
            db.execute("UPDATE log_entry SET ended_on = coalesce(ended_on, ?), status = 'closed' WHERE id = ?", (x["confirmed_on"], x["id"]))
        if x["kind"] == "change" and x["confirmed_on"]:   # its package is in the plan already: the log says what was agreed
            db.execute("UPDATE log_entry SET text = text || ? WHERE id = ?", (" (%sbestätigt am %s)" % (extra + ", " if extra else "", ".".join(reversed(x["confirmed_on"].split("-")))), x["id"]))
        elif extra and x["kind"] == "change" and not x["deleted"]:
            request(db, x, rep)
        elif extra:
            db.execute("UPDATE log_entry SET text = text || ? WHERE id = ?", (" (%s)" % extra, x["id"]))
    rebuild(db, "log_entry", ("extra_days", "extra_cents", "confirmed_on"))


def request(db, x, rep):
    """A draft with the days and the price of this change, unless somebody has already made one out of it."""
    same = rows(db, "SELECT r.id FROM change_request r JOIN contract c ON c.id = r.contract_id WHERE c.projekt_id = ? AND r.deleted IS NULL AND (r.reason = ? OR r.title = ?)", x["projekt_id"], x["text"], x["text"][:120])
    if same:
        rep["double"]["change"] += 1
        return
    c = db.execute("SELECT id FROM contract WHERE projekt_id = ? AND deleted IS NULL AND parent_id IS NULL ORDER BY position, created, id LIMIT 1", (x["projekt_id"],)).fetchone()
    if c is None:
        c = ("con-" + x["id"],)
        db.execute("INSERT INTO contract (id, projekt_id, position, name, created, changed) VALUES (?, ?, 1, 'Hauptauftrag', ?, ?)", (c[0], x["projekt_id"], x["created"], x["changed"]))
        rep["new"]["contract"] += 1
    n = (one(db, "SELECT max(number) FROM change_request WHERE contract_id = ?", c[0]) or 0) + 1
    db.execute("INSERT INTO change_request (id, contract_id, number, title, reason, created, changed) VALUES (?,?,?,?,?,?,?)", ("chr-" + x["id"], c[0], n, x["text"][:120], x["text"], x["created"], x["changed"]))
    values = {"name": x["text"][:80], "planned_days": x["extra_days"] or None, "price_cents": x["extra_cents"] or None, "result": x["action"] or None}
    for f, v in values.items():
        if v is not None:
            db.execute("INSERT INTO change_item (id, change_id, target_table, target_id, field, old_value, new_value, created, changed) VALUES (?,?,'work_package','new:1',?,'null',?,?,?)",
                       ("chi-%s-%s" % (x["id"], f), "chr-" + x["id"], f, json.dumps(v, ensure_ascii=False), x["created"], x["changed"]))
    rep["new"]["change_request"] += 1


def plan(db, rep):
    """The old fields of the offer in the plan go. Each value must stand in the contract, otherwise the report names it."""
    for p in rows(db, "SELECT x.*, p.name AS project FROM project_plan x JOIN projekt p ON p.id = x.projekt_id"):
        c = rows(db, "SELECT * FROM contract WHERE projekt_id = ? AND parent_id IS NULL ORDER BY deleted IS NOT NULL, position, created, id LIMIT 1", p["projekt_id"])
        c = c[0] if c else {}
        rates = [r["cents"] for r in rows(db, "SELECT cents FROM rate WHERE contract_id = ?", c.get("id"))]
        for f in PLAN_GONE[:-1]:
            v = p[f]
            if v in (None, "", 0) or v == START.get(f):
                continue
            there = v in rates if f == "day_rate_cents" else c.get("kind") in ("fixed", "packages") if f == "billing_type" else c.get(CONTRACT[f]) == v
            if not there:
                rep["left"].append({"what": "älterer Wert im Projektplan, im Auftrag steht ein anderer", "of": p["project"], "value": {f: v}})
    rebuild(db, "project_plan", PLAN_GONE)


def packages(db, rep):
    for t, name in (("work_package", "name"), ("picture_entry", "entry")):
        for r in rows(db, "SELECT * FROM %s WHERE strand <> '' AND strand_id IS NULL" % t):
            rep["left"].append({"what": "Strang nur als Text", "of": r[name], "value": r["strand"]})
    rebuild(db, "work_package", ("strand",), {"status": "status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','active','waiting','done','approved'))"})
    db.execute("UPDATE work_package SET status = 'waiting' WHERE waiting = 1 AND status IN ('open','active')")
    rebuild(db, "work_package", ("waiting",))
    rebuild(db, "picture_entry", ("strand",))
    if one(db, "SELECT count(*) FROM time_entry WHERE minutes IS NULL"):
        raise Failed("Buchungen ohne Minuten")
    rebuild(db, "time_entry", ("days",), {"minutes": "minutes INTEGER NOT NULL CHECK (minutes > 0)"})


# ---------------------------------------------------------------- the whole way
SAME = ("organisation", "person", "projekt", "termin", "teilnahme", "aufgabe", "protokoll", "contract_deadline", "rate", "invoice", "invoice_line", "milestone", "work_package", "goal", "indicator",
        "measurement", "current_state", "document_version", "evaluation", "time_entry", "strand", "criterion", "baseline", "suggestion", "project_plan", "picture_entry")


def _numbers(db):
    """What must be the same before and after."""
    now = {t: one(db, "SELECT count(*) FROM " + t) for t in SAME}
    now["minutes"] = one(db, "SELECT coalesce(sum(minutes), 0) FROM time_entry WHERE deleted IS NULL")
    now["billed"] = one(db, "SELECT coalesce(sum(price_cents * quantity), 0) FROM invoice_line WHERE deleted IS NULL")
    return now


def last_look(db):
    """Until 2.5 a project note could be edited for goal, state and head. What was last the same on both sides is kept until the note was read one last time."""
    heads = {r["k"][5:]: json.loads(r["v"]) for r in rows(db, "SELECT k, v FROM meta WHERE k LIKE 'kopf\\_%' ESCAPE '\\'")}
    goals = {r["projekt_id"]: r["objective_note"] for r in rows(db, "SELECT projekt_id, objective_note FROM project_plan")}
    for p in rows(db, "SELECT id FROM projekt"):
        db.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", (LOOK + p["id"], json.dumps({"head": heads.get(p["id"]), "goal": goals.get(p["id"]), "at": _now()}, ensure_ascii=False)))
    db.execute("DELETE FROM meta WHERE k LIKE 'kopf\\_%' ESCAPE '\\'")


def foundation(db):
    rep = {"double": dict.fromkeys(("employer", "decision", "change"), 0), "new": dict.fromkeys(("contract", "change_request"), 0), "left": []}
    before = _numbers(db)
    names = one(db, "SELECT count(*) FROM alias")
    team_before = one(db, "SELECT count(*) FROM beteiligt")
    log_before = one(db, "SELECT count(*) FROM log_entry") + one(db, "SELECT count(*) FROM valid_fact")
    employed = one(db, "SELECT count(*) FROM person WHERE organisation_id IS NOT NULL OR trim(funktion) <> ''")
    last_look(db)
    employers(db, rep)
    keywords(db)
    team(db, rep)
    log(db, rep)
    plan(db, rep)
    packages(db, rep)
    for r in rows(db, "SELECT d.text, d.due_on, d.done_on, o.name AS owner, p.name FROM contract_duty d JOIN contract c ON c.id = d.contract_id JOIN projekt p ON p.id = c.projekt_id LEFT JOIN person o ON o.id = d.owner_id"):
        rep["left"].append({"what": "Pflicht aus einem Auftrag", "of": r["name"], "value": ", ".join([r["text"]] + [w + str(v) for w, v in (("zuständig ", r["owner"]), ("bis ", r["due_on"]), ("erledigt am ", r["done_on"])) if v])})
    db.execute("DROP TABLE contract_duty")
    after = _numbers(db)
    checks = [(t, n, after[t]) for t, n in before.items()] + [
        ("alias", names, one(db, "SELECT count(*) FROM alias WHERE kind = 'name'")), ("employers", employed, one(db, "SELECT count(*) FROM zugehoerig WHERE main = 1")),
        ("log", log_before - rep["double"]["decision"], one(db, "SELECT count(*) FROM log_entry"))]
    wrong = ["%s: %s statt %s" % (t, b, a) for t, a, b in checks if a != b]
    if one(db, "SELECT count(*) FROM team_member") < team_before:
        wrong.append("team")
    if wrong:
        raise Failed("Der Vergleich vorher und nachher stimmt nicht (%s)." % "; ".join(wrong))
    return rep


def needed(db):
    """False for a database that is up to date. A newer one is refused, a program must not write what it does not know."""
    v = one(db, "PRAGMA user_version")
    if v > schema.VERSION:
        raise Failed("Diese Datenbank gehört zu einer neueren Version von work/place. Bitte work/place auf diesem Gerät aktualisieren. Es wurde nichts geändert.")
    return v < schema.VERSION


def backup(path):
    """A complete copy before the first change. An existing copy stays, the next one gets the time as part of its name."""
    path = Path(path)
    target = path.with_name(BACKUP + ".db")
    if target.exists():
        target = path.with_name("%s (%s).db" % (BACKUP, dt.datetime.now().strftime("%Y-%m-%d %H%M%S")))
    tmp = target.with_name(target.name + ".teil")
    a, b = sqlite3.connect(str(path), timeout=15), sqlite3.connect(str(tmp))
    try:
        a.backup(b)
    finally:
        b.close()
        a.close()
    os.replace(str(tmp), str(target))
    return target.name


def run(db, path=""):
    """db: open connection with row names. path: file of the database, empty for a trial in memory. Gives the report, None if nothing was to do."""
    if not needed(db):
        return None
    copy = ""
    if path:
        try:
            copy = backup(path)
        except (OSError, sqlite3.Error) as ex:
            raise Failed("Die Sicherung der Datenbank vor der Umstellung hat nicht geklappt (%s). Es wurde nichts geändert." % ex)
    db.execute("PRAGMA foreign_keys = OFF")
    db.execute("PRAGMA legacy_alter_table = ON")          # renaming must not touch the references of other tables
    try:
        db.execute("BEGIN IMMEDIATE")
        try:
            if not needed(db):                            # another process was faster
                db.execute("ROLLBACK")
                return None
            for r in rows(db, "SELECT name, type FROM sqlite_master WHERE type IN ('index','trigger') AND sql IS NOT NULL"):
                db.execute("DROP %s %s" % (r["type"].upper(), r["name"]))
            older(db)
            rep = foundation(db)
            for sql in statements(RULES):
                db.execute(sql)
            rep.update(on=_now(), copy=copy, last=one(db, "SELECT max(nr) FROM protokoll") or 0)
            db.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", (NOTE, json.dumps(rep, ensure_ascii=False)))
            db.execute("DELETE FROM meta WHERE k = 'project_model'")
            schema.lock(db)
            bad = db.execute("PRAGMA foreign_key_check").fetchall()
            if bad:
                raise Failed("Verweise ins Leere: %s" % ", ".join("%s → %s" % (r[0], r[2]) for r in bad[:5]))
            db.execute("COMMIT")
        except Exception as ex:
            if db.in_transaction:
                db.execute("ROLLBACK")
            if isinstance(ex, Failed) or not isinstance(ex, (sqlite3.Error, ValueError, KeyError, TypeError)):
                raise
            raise Failed("Die Umstellung der Datenbank hat nicht geklappt (%s). Es wurde nichts geändert." % ex)
    finally:
        db.execute("PRAGMA legacy_alter_table = OFF")
        db.execute("PRAGMA foreign_keys = ON")
    return rep


def note(db):
    """What the change to 2.6.0 did, {} for a database that was built new."""
    r = db.execute("SELECT v FROM meta WHERE k = ?", (NOTE,)).fetchone()
    return json.loads(r[0]) if r else {}
