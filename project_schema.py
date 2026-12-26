"""Tables of the projects from 2.2.0 on: strands, contracts, rates, evidence, invoices, baselines, change requests, facts, criteria.

project_plan.py holds the first part (2.1.16/2.1.17), this file the second. Everything here is only added: an older version of the
app can still open the database. All tables of the coming versions exist from now on, so that a database is converted once.

Rules of the model:
- Amounts are whole cents, times are whole minutes. Sums, progress and forecasts are calculated, never stored.
- People, packages, strands and contracts are connected by id only.
- One package is the only place for planning, board, booking and invoice.
The functions take an open kern.Kern as first argument and never import kern.
"""
import datetime as dt
import json
import re
import uuid

MINUTES_PER_DAY = 480

SCHEMA = """
CREATE TABLE IF NOT EXISTS strand (
  id TEXT PRIMARY KEY, projekt_id TEXT NOT NULL REFERENCES projekt(id), position INTEGER NOT NULL DEFAULT 0,
  name TEXT NOT NULL CHECK (length(trim(name)) >= 2), note TEXT NOT NULL DEFAULT '',
  role TEXT CHECK (role IN ('lead','contribute','advise','observe')),
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','waiting','paused','done')),
  starts_on TEXT, ends_on TEXT, created TEXT, changed TEXT, deleted TEXT,
  CHECK (starts_on IS NULL OR ends_on IS NULL OR ends_on >= starts_on));
CREATE TABLE IF NOT EXISTS task_strand (
  aufgabe_nr INTEGER PRIMARY KEY REFERENCES aufgabe(nr), strand_id TEXT NOT NULL REFERENCES strand(id));
CREATE TABLE IF NOT EXISTS contract (
  id TEXT PRIMARY KEY, projekt_id TEXT NOT NULL REFERENCES projekt(id), parent_id TEXT REFERENCES contract(id),
  position INTEGER NOT NULL DEFAULT 0, name TEXT NOT NULL CHECK (length(trim(name)) >= 2),
  kind TEXT NOT NULL DEFAULT 'time' CHECK (kind IN ('fixed','packages','time','framework')),
  legal_form TEXT NOT NULL DEFAULT 'service' CHECK (legal_form IN ('service','work')),
  step TEXT NOT NULL DEFAULT 'offer' CHECK (step IN ('tender','offer','order','delivery','acceptance','invoice','closed')),
  client_id TEXT REFERENCES organisation(id), contact_id TEXT REFERENCES person(id), order_number TEXT NOT NULL DEFAULT '',
  funding_code TEXT NOT NULL DEFAULT '', ordered_on TEXT, starts_on TEXT, ends_on TEXT,
  cap_cents INTEGER CHECK (cap_cents >= 0), expenses_cents INTEGER NOT NULL DEFAULT 0 CHECK (expenses_cents >= 0),
  vat_percent REAL NOT NULL DEFAULT 19 CHECK (vat_percent >= 0), payment_days INTEGER CHECK (payment_days >= 0),
  minutes_per_day INTEGER NOT NULL DEFAULT 480 CHECK (minutes_per_day BETWEEN 60 AND 1440),
  rounding_minutes INTEGER NOT NULL DEFAULT 15 CHECK (rounding_minutes IN (1,15,30,60)),
  offer_number TEXT NOT NULL DEFAULT '', offer_date TEXT, offer_valid_until TEXT, offer_hide TEXT NOT NULL DEFAULT '',
  offer_template TEXT NOT NULL DEFAULT '', folder TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '',
  created TEXT, changed TEXT, deleted TEXT, CHECK (parent_id IS NULL OR parent_id <> id),
  CHECK (starts_on IS NULL OR ends_on IS NULL OR ends_on >= starts_on));
CREATE TABLE IF NOT EXISTS rate (
  id TEXT PRIMARY KEY, contract_id TEXT NOT NULL REFERENCES contract(id), label TEXT NOT NULL DEFAULT '', person_id TEXT REFERENCES person(id),
  unit TEXT NOT NULL DEFAULT 'day' CHECK (unit IN ('hour','day')), cents INTEGER NOT NULL DEFAULT 0 CHECK (cents >= 0),
  valid_from TEXT, valid_until TEXT, created TEXT, changed TEXT, deleted TEXT,
  CHECK (valid_from IS NULL OR valid_until IS NULL OR valid_until >= valid_from));
CREATE TABLE IF NOT EXISTS contract_deadline (
  id TEXT PRIMARY KEY, contract_id TEXT NOT NULL REFERENCES contract(id), name TEXT NOT NULL CHECK (length(trim(name)) >= 2),
  due_on TEXT NOT NULL, due_time TEXT NOT NULL DEFAULT '', done_on TEXT, note TEXT NOT NULL DEFAULT '', created TEXT, changed TEXT, deleted TEXT);
CREATE TABLE IF NOT EXISTS contract_duty (
  id TEXT PRIMARY KEY, contract_id TEXT NOT NULL REFERENCES contract(id), text TEXT NOT NULL CHECK (length(trim(text)) >= 2),
  owner_id TEXT REFERENCES person(id), due_on TEXT, done_on TEXT, source TEXT NOT NULL DEFAULT '', created TEXT, changed TEXT, deleted TEXT);
CREATE TABLE IF NOT EXISTS evidence (
  id TEXT PRIMARY KEY, name TEXT NOT NULL CHECK (length(trim(name)) >= 2),
  kind TEXT NOT NULL DEFAULT 'evidence' CHECK (kind IN ('evidence','declaration','guarantee','insurance')),
  organisation_id TEXT REFERENCES organisation(id), issued_on TEXT, valid_until TEXT, amount_cents INTEGER CHECK (amount_cents >= 0),
  file_path TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '', created TEXT, changed TEXT, deleted TEXT);
CREATE TABLE IF NOT EXISTS evidence_use (
  evidence_id TEXT NOT NULL REFERENCES evidence(id), contract_id TEXT NOT NULL REFERENCES contract(id),
  required INTEGER NOT NULL DEFAULT 1 CHECK (required IN (0,1)), PRIMARY KEY (evidence_id, contract_id));
CREATE TABLE IF NOT EXISTS invoice (
  id TEXT PRIMARY KEY, contract_id TEXT NOT NULL REFERENCES contract(id), number TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','issued','paid','cancelled')), issued_on TEXT, due_on TEXT, paid_on TEXT,
  paid_cents INTEGER CHECK (paid_cents >= 0), period_from TEXT, period_to TEXT, cancels_id TEXT REFERENCES invoice(id),
  file_path TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '', created TEXT, changed TEXT, deleted TEXT);
CREATE TABLE IF NOT EXISTS invoice_line (
  id TEXT PRIMARY KEY, invoice_id TEXT NOT NULL REFERENCES invoice(id), position INTEGER NOT NULL DEFAULT 0, package_id TEXT REFERENCES work_package(id),
  text TEXT NOT NULL CHECK (length(trim(text)) >= 2), quantity REAL NOT NULL DEFAULT 1, unit TEXT NOT NULL DEFAULT 'day' CHECK (unit IN ('hour','day','piece')),
  price_cents INTEGER NOT NULL DEFAULT 0, vat_percent REAL NOT NULL DEFAULT 19 CHECK (vat_percent >= 0), created TEXT, changed TEXT, deleted TEXT);
CREATE TABLE IF NOT EXISTS change_request (
  id TEXT PRIMARY KEY, contract_id TEXT NOT NULL REFERENCES contract(id), number INTEGER NOT NULL, title TEXT NOT NULL CHECK (length(trim(title)) >= 2),
  reason TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','sent','accepted','rejected')),
  sent_on TEXT, decided_on TEXT, decided_by_id TEXT REFERENCES person(id), created TEXT, changed TEXT, deleted TEXT, UNIQUE (contract_id, number),
  CHECK (status <> 'accepted' OR (decided_on IS NOT NULL AND decided_by_id IS NOT NULL)));
CREATE TABLE IF NOT EXISTS change_item (
  id TEXT PRIMARY KEY, change_id TEXT NOT NULL REFERENCES change_request(id), target_table TEXT NOT NULL, target_id TEXT,
  field TEXT NOT NULL, old_value TEXT, new_value TEXT, created TEXT, changed TEXT, deleted TEXT);
CREATE TABLE IF NOT EXISTS baseline (
  id TEXT PRIMARY KEY, contract_id TEXT NOT NULL REFERENCES contract(id), version INTEGER NOT NULL, reason TEXT NOT NULL CHECK (length(trim(reason)) >= 2),
  fixed_on TEXT NOT NULL, change_id TEXT REFERENCES change_request(id), created TEXT, UNIQUE (contract_id, version));
CREATE TABLE IF NOT EXISTS baseline_package (
  baseline_id TEXT NOT NULL REFERENCES baseline(id), package_id TEXT NOT NULL REFERENCES work_package(id), name TEXT NOT NULL,
  starts_on TEXT, ends_on TEXT, days REAL, cents INTEGER, PRIMARY KEY (baseline_id, package_id));
CREATE TABLE IF NOT EXISTS criterion (
  id TEXT PRIMARY KEY, package_id TEXT REFERENCES work_package(id), aufgabe_nr INTEGER REFERENCES aufgabe(nr), position INTEGER NOT NULL DEFAULT 0,
  text TEXT NOT NULL CHECK (length(trim(text)) >= 2), done_on TEXT, created TEXT, changed TEXT, deleted TEXT,
  CHECK ((package_id IS NULL) <> (aufgabe_nr IS NULL)));
CREATE TABLE IF NOT EXISTS current_state (
  id TEXT PRIMARY KEY, projekt_id TEXT NOT NULL REFERENCES projekt(id), strand_id TEXT REFERENCES strand(id),
  text TEXT NOT NULL CHECK (length(trim(text)) >= 2), stated_on TEXT NOT NULL, source TEXT NOT NULL DEFAULT '', created TEXT, changed TEXT, deleted TEXT);
CREATE TABLE IF NOT EXISTS valid_fact (
  id TEXT PRIMARY KEY, projekt_id TEXT NOT NULL REFERENCES projekt(id), strand_id TEXT REFERENCES strand(id), position INTEGER NOT NULL DEFAULT 0,
  kind TEXT NOT NULL DEFAULT 'decision' CHECK (kind IN ('decision','frame','document','role','question')),
  text TEXT NOT NULL CHECK (length(trim(text)) >= 2), valid_from TEXT, ended_on TEXT, source TEXT NOT NULL DEFAULT '', created TEXT, changed TEXT, deleted TEXT);
CREATE INDEX IF NOT EXISTS i_strand_project ON strand(projekt_id);
CREATE INDEX IF NOT EXISTS i_contract_project ON contract(projekt_id);
CREATE INDEX IF NOT EXISTS i_rate_contract ON rate(contract_id);
CREATE INDEX IF NOT EXISTS i_invoice_contract ON invoice(contract_id);
CREATE INDEX IF NOT EXISTS i_invoice_line ON invoice_line(invoice_id);
CREATE INDEX IF NOT EXISTS i_criterion_package ON criterion(package_id);
CREATE INDEX IF NOT EXISTS i_criterion_task ON criterion(aufgabe_nr);
CREATE INDEX IF NOT EXISTS i_state_project ON current_state(projekt_id, stated_on);
CREATE INDEX IF NOT EXISTS i_fact_project ON valid_fact(projekt_id);
"""

# Columns for tables that exist already. kern.py adds them when it opens a database.
NEW_COLUMNS = {
    "work_package": [("parent_id", "TEXT REFERENCES work_package(id)"), ("kind", "TEXT NOT NULL DEFAULT 'package' CHECK (kind IN ('package','category'))"),
                     ("contract_id", "TEXT REFERENCES contract(id)"), ("strand_id", "TEXT REFERENCES strand(id)"), ("billing", "TEXT CHECK (billing IN ('fixed','time','none'))"),
                     ("price_cents", "INTEGER CHECK (price_cents >= 0)"), ("priority", "TEXT NOT NULL DEFAULT '' CHECK (priority IN ('','low','medium','high'))"),
                     ("progress_percent", "INTEGER CHECK (progress_percent BETWEEN 0 AND 100)"), ("board_position", "INTEGER NOT NULL DEFAULT 0"),
                     ("waiting", "INTEGER NOT NULL DEFAULT 0 CHECK (waiting IN (0,1))"), ("waiting_for", "TEXT NOT NULL DEFAULT ''")],
    "time_entry": [("minutes", "INTEGER CHECK (minutes > 0)"), ("started_at", "TEXT"), ("ended_at", "TEXT"), ("rate_id", "TEXT REFERENCES rate(id)"), ("invoice_line_id", "TEXT REFERENCES invoice_line(id)")],
    "team_member": [("side", "TEXT CHECK (side IN ('own','partner','client'))"), ("role", "TEXT NOT NULL DEFAULT ''"), ("starts_on", "TEXT"), ("ends_on", "TEXT")],
    "package_dependency": [("kind", "TEXT NOT NULL DEFAULT 'finish_start' CHECK (kind IN ('finish_start'))"), ("lag_days", "INTEGER NOT NULL DEFAULT 0")],
    "picture_entry": [("strand_id", "TEXT REFERENCES strand(id)")],
    # 2.3.0: who gets the invoice, and what an issued invoice said. snapshot and xml are the original that has to be kept.
    "contract": [("bill_name", "TEXT NOT NULL DEFAULT ''"), ("bill_unit", "TEXT NOT NULL DEFAULT ''"), ("bill_street", "TEXT NOT NULL DEFAULT ''"), ("bill_postcode", "TEXT NOT NULL DEFAULT ''"),
                 ("bill_city", "TEXT NOT NULL DEFAULT ''"), ("bill_email", "TEXT NOT NULL DEFAULT ''"), ("bill_vat_id", "TEXT NOT NULL DEFAULT ''"), ("buyer_reference", "TEXT NOT NULL DEFAULT ''"),
                 ("vat_note", "TEXT NOT NULL DEFAULT ''"),
                 # 2.4.0: how the client awards the contract, an attribute of the offer
                 ("tender_kind", "TEXT NOT NULL DEFAULT ''"), ("tender_number", "TEXT NOT NULL DEFAULT ''"), ("tender_url", "TEXT NOT NULL DEFAULT ''"), ("tender_note", "TEXT NOT NULL DEFAULT ''"),],
    "rate": [("fixed_on", "TEXT")],                 # 2.4.0: agreed since this day, see the trigger below
    "invoice": [("snapshot", "TEXT NOT NULL DEFAULT ''"), ("xml", "TEXT NOT NULL DEFAULT ''"), ("xml_path", "TEXT NOT NULL DEFAULT ''"), ("pdf_path", "TEXT NOT NULL DEFAULT ''"), ("sheet_path", "TEXT NOT NULL DEFAULT ''"), ("sent_on", "TEXT"),
                ("kind", "TEXT NOT NULL DEFAULT 'single' CHECK (kind IN ('single','interim','final'))")],          # 2.4.0: interim invoices and the final one that deducts them
    "invoice_line": [("source", "TEXT NOT NULL DEFAULT 'manual' CHECK (source IN ('time','package','payment','manual'))"), ("milestone_id", "TEXT REFERENCES milestone(id)"), ("rate_id", "TEXT REFERENCES rate(id)"),
                     ("share_percent", "REAL CHECK (share_percent > 0 AND share_percent <= 100)"),        # 2.4.0: part of a package, empty is the whole one
                     ("own_text", "INTEGER NOT NULL DEFAULT 0 CHECK (own_text IN (0,1))")],               # 2.4.0: people wrote the text. Otherwise a draft follows the name of its package
    "baseline_package": [("optional", "INTEGER NOT NULL DEFAULT 0 CHECK (optional IN (0,1))")],
    # note_*: what the line in the note said at the last comparison. conflict: note and database were changed differently since then.
    "aufgabe": [("note_text", "TEXT"), ("note_due", "TEXT"), ("note_status", "TEXT"), ("conflict", "TEXT"), ("state", "TEXT NOT NULL DEFAULT ''"), ("board_position", "INTEGER NOT NULL DEFAULT 0"),
                ("priority", "TEXT NOT NULL DEFAULT ''")],
}

# Needs the columns above, so kern.py runs it after adding them
AFTER = """
CREATE INDEX IF NOT EXISTS i_package_strand ON work_package(strand_id);
CREATE INDEX IF NOT EXISTS i_package_parent ON work_package(parent_id);
CREATE INDEX IF NOT EXISTS i_time_invoice ON time_entry(invoice_line_id);
CREATE TRIGGER IF NOT EXISTS package_two_levels_new BEFORE INSERT ON work_package WHEN NEW.parent_id IS NOT NULL
  AND (NEW.parent_id = NEW.id OR EXISTS (SELECT 1 FROM work_package p WHERE p.id = NEW.parent_id AND (p.parent_id IS NOT NULL OR p.projekt_id <> NEW.projekt_id)))
  BEGIN SELECT RAISE(ABORT, 'two levels at most'); END;
CREATE TRIGGER IF NOT EXISTS package_two_levels BEFORE UPDATE OF parent_id ON work_package WHEN NEW.parent_id IS NOT NULL
  AND (NEW.parent_id = NEW.id OR EXISTS (SELECT 1 FROM work_package p WHERE p.id = NEW.parent_id AND (p.parent_id IS NOT NULL OR p.projekt_id <> NEW.projekt_id))
       OR EXISTS (SELECT 1 FROM work_package c WHERE c.parent_id = NEW.id AND c.deleted IS NULL))
  BEGIN SELECT RAISE(ABORT, 'two levels at most'); END;
CREATE TRIGGER IF NOT EXISTS invoice_frozen BEFORE UPDATE OF contract_id, number, issued_on, due_on, period_from, period_to, cancels_id, deleted ON invoice
  WHEN OLD.status <> 'draft' BEGIN SELECT RAISE(ABORT, 'issued invoices are frozen'); END;
CREATE TRIGGER IF NOT EXISTS invoice_kind_frozen BEFORE UPDATE OF kind ON invoice WHEN OLD.status <> 'draft' BEGIN SELECT RAISE(ABORT, 'issued invoices are frozen'); END;
CREATE TRIGGER IF NOT EXISTS invoice_no_way_back BEFORE UPDATE OF status ON invoice WHEN OLD.status <> 'draft' AND NEW.status = 'draft'
  BEGIN SELECT RAISE(ABORT, 'issued invoices are frozen'); END;
CREATE TRIGGER IF NOT EXISTS invoice_line_frozen BEFORE UPDATE ON invoice_line WHEN (SELECT status FROM invoice WHERE id = OLD.invoice_id) <> 'draft'
  BEGIN SELECT RAISE(ABORT, 'issued invoices are frozen'); END;
CREATE TRIGGER IF NOT EXISTS invoice_line_late BEFORE INSERT ON invoice_line WHEN (SELECT status FROM invoice WHERE id = NEW.invoice_id) <> 'draft'
  BEGIN SELECT RAISE(ABORT, 'issued invoices are frozen'); END;
CREATE TRIGGER IF NOT EXISTS time_entry_billed BEFORE UPDATE OF package_id, person_id, worked_on, days, minutes, activity, billable, rate_id, invoice_line_id, deleted ON time_entry
  WHEN OLD.invoice_line_id IS NOT NULL AND (SELECT i.status FROM invoice_line l JOIN invoice i ON i.id = l.invoice_id WHERE l.id = OLD.invoice_line_id) IN ('issued','paid')
  BEGIN SELECT RAISE(ABORT, 'billed entries are frozen'); END;
CREATE UNIQUE INDEX IF NOT EXISTS u_invoice_number ON invoice(number) WHERE number <> '';
CREATE TRIGGER IF NOT EXISTS invoice_content_frozen BEFORE UPDATE OF snapshot, xml ON invoice WHEN OLD.status <> 'draft'
  BEGIN SELECT RAISE(ABORT, 'issued invoices are frozen'); END;
CREATE TRIGGER IF NOT EXISTS invoice_stays BEFORE DELETE ON invoice WHEN OLD.status <> 'draft' BEGIN SELECT RAISE(ABORT, 'issued invoices are frozen'); END;
CREATE TRIGGER IF NOT EXISTS invoice_line_stays BEFORE DELETE ON invoice_line WHEN (SELECT status FROM invoice WHERE id = OLD.invoice_id) <> 'draft'
  BEGIN SELECT RAISE(ABORT, 'issued invoices are frozen'); END;
CREATE TRIGGER IF NOT EXISTS invoice_cancelled_stays BEFORE UPDATE OF status ON invoice WHEN OLD.status = 'cancelled' AND NEW.status <> 'cancelled'
  BEGIN SELECT RAISE(ABORT, 'cancelled invoices stay cancelled'); END;
CREATE TRIGGER IF NOT EXISTS rate_agreed BEFORE UPDATE OF contract_id, label, person_id, unit, cents, valid_from, deleted ON rate WHEN OLD.fixed_on IS NOT NULL
  BEGIN SELECT RAISE(ABORT, 'agreed rates are frozen'); END;
CREATE TRIGGER IF NOT EXISTS baseline_frozen BEFORE UPDATE ON baseline BEGIN SELECT RAISE(ABORT, 'baselines are frozen'); END;
CREATE TRIGGER IF NOT EXISTS baseline_package_frozen BEFORE UPDATE ON baseline_package BEGIN SELECT RAISE(ABORT, 'baselines are frozen'); END;
"""

# The database refuses these on its own. This is what people read.
REFUSED = {"two levels at most": "Ein Unterpaket kann keine weiteren Unterpakete haben.",
           "issued invoices are frozen": "Eine gestellte Rechnung lässt sich nicht mehr ändern. Bitte stornieren und neu erstellen.",
           "cancelled invoices stay cancelled": "Eine stornierte Rechnung bleibt storniert. Bitte eine neue Rechnung erstellen.",
           "billed entries are frozen": "Diese Buchung steht schon in einer Rechnung und lässt sich nicht mehr ändern.",
           "agreed rates are frozen": "Dieser Satz ist mit dem Auftrag vereinbart. Ein neuer Preis ist ein neuer Satz mit späterem Beginn.",
           "baselines are frozen": "Ein festgeschriebener Plan lässt sich nicht ändern. Bitte eine neue Version festschreiben."}

# Fields of project_plan that stand in the contract from 2.2.0 on: name in the plan → column of the contract
MOVED = {"contract_type": "legal_form", "expenses_cents": "expenses_cents", "cap_cents": "cap_cents", "vat_percent": "vat_percent", "order_number": "order_number", "funding_code": "funding_code",
         "offer_number": "offer_number", "offer_date": "offer_date", "offer_valid_until": "offer_valid_until", "offer_hide": "offer_hide", "offer_template": "offer_template"}
# The type of billing and the daily rate need more than a new name, see contracts.py
MOVED_ALL = tuple(MOVED) + ("billing_type", "day_rate_cents")
EMPTY = {"contract_type": "service", "billing_type": "effort", "vat_percent": 19}
STEP_OF_PHASE = {"Idee": "tender", "Gespräch": "tender", "Angebot": "offer", "Beauftragt": "delivery", "aktiv": "delivery", "pausiert": "delivery", "abgeschlossen": "closed"}
# Columns whose value stands in another place. They stay empty and only exist for older versions of the app: the name of a strand
# (strand_id), the role of a person (beteiligt.rolle), the contact of the main contract (project_plan.contact_id).
# time_entry.days is written along for 2.3.0 and never read, minutes count.
RETIRED = {"work_package": ("strand",), "picture_entry": ("strand",), "team_member": ("role",), "time_entry": ("days",)}
MAIN_CONTRACT = "Hauptauftrag"
META = "project_model"


def _now():
    return dt.datetime.now().isoformat(timespec="seconds")


def new_id(prefix):
    return "%s-%s" % (prefix, uuid.uuid4().hex[:8])


def fold_name(s):
    """Two names that differ only in case, spaces or punctuation are the same strand."""
    return re.sub(r"[\W_]+", " ", str(s or "").casefold()).strip()


def minutes_of(days, per_day=MINUTES_PER_DAY):
    return max(1, int(round(float(days or 0) * per_day)))


def days_of(minutes, per_day=MINUTES_PER_DAY):
    d = round((minutes or 0) / per_day, 4)
    return int(d) if d == int(d) else d


def migrate(k):
    """Bring the records of older versions into the new tables. Runs whenever a database is opened and only takes what has no
    counterpart yet, so it also picks up what an older version wrote in between. One transaction: with an error nothing changes."""
    db = k.db
    todo = db.execute("SELECT 1 FROM meta WHERE k = ?", (META,)).fetchone() is None or \
        db.execute("SELECT 1 FROM time_entry WHERE minutes IS NULL LIMIT 1").fetchone() or \
        db.execute("SELECT 1 FROM work_package WHERE strand <> '' AND strand_id IS NULL AND deleted IS NULL LIMIT 1").fetchone() or \
        db.execute("SELECT 1 FROM picture_entry WHERE strand <> '' AND strand_id IS NULL LIMIT 1").fetchone() or _plans_without_contract(db)
    if not todo:
        if any(db.execute("SELECT 1 FROM %s LIMIT 1" % x).fetchone() for x in ("team_member WHERE role <> ''", "work_package WHERE strand <> '' AND strand_id IS NOT NULL",
                          "picture_entry WHERE strand <> '' AND strand_id IS NOT NULL", "contract WHERE contact_id IS NOT NULL OR client_id IS NOT NULL")):
            db.execute("BEGIN IMMEDIATE")
            try:
                one_place(db)
                db.execute("COMMIT")
            except Exception:
                db.execute("ROLLBACK")
                raise
        return
    db.execute("BEGIN IMMEDIATE")
    try:
        n = {"contracts": _contracts(db), "strands": _strands(db), "entries": 0, "days": 0, "minutes": 0}
        n.update(_minutes(db))
        one_place(db)
        old = db.execute("SELECT v FROM meta WHERE k = ?", (META,)).fetchone()
        if not old:
            db.execute("INSERT INTO meta (k, v) VALUES (?, ?)", (META, json.dumps(dict(n, on=_now()), ensure_ascii=False)))
        db.execute("COMMIT")
    except Exception:
        db.execute("ROLLBACK")
        raise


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
        v.update({c: r[f] for f, c in MOVED.items()})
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
            sid, new = strand_id(db, r["projekt_id"], r["strand"])
            n += new
            if sid:
                db.execute("UPDATE %s SET strand_id = ? WHERE projekt_id = ? AND %s = ?" % (table, key), (sid, r["projekt_id"], r["k"]))
            else:                    # a single character is no name of a strand
                db.execute("UPDATE %s SET strand = '' WHERE projekt_id = ? AND %s = ?" % (table, key), (r["projekt_id"], r["k"]))
    return n


def strand_id(db, pid, name):
    """(id of the strand with this name, was it created now?)"""
    name = re.sub(r"\s+", " ", str(name or "")).strip()[:120]
    if len(name) < 2:
        return None, 0
    for r in db.execute("SELECT id, name FROM strand WHERE projekt_id = ? AND deleted IS NULL", (pid,)):
        if fold_name(r["name"]) == fold_name(name):
            return r["id"], 0
    sid = new_id("str")
    pos = (db.execute("SELECT max(position) FROM strand WHERE projekt_id = ? AND deleted IS NULL", (pid,)).fetchone()[0] or 0) + 1
    db.execute("INSERT INTO strand (id, projekt_id, position, name, created, changed) VALUES (?, ?, ?, ?, ?, ?)", (sid, pid, pos, name, _now(), _now()))
    return sid, 1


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


def migration_note(k):
    r = k.db.execute("SELECT v FROM meta WHERE k = ?", (META,)).fetchone()
    try:
        return json.loads(r["v"]) if r else None
    except ValueError:
        return None


# ------------------------------------------------------------------ tasks: the line in the note and the record
def merge_task(record, line, of_project):
    """Compare the line of a task with its record, field by field. line: {"text", "frist", "status"} as the note says now.
    Only the note changed since the last comparison: the new value counts. Only the record changed, or both differently: the record
    stays and "conflict" keeps what the note says, until somebody decides. Tasks without a project follow their note, as before."""
    seen = {"note_text": line["text"], "note_due": line["frist"], "note_status": line["status"]}
    fields = (("text", "note_text"), ("frist", "note_due"), ("status", "note_status"))
    if record is None or not of_project or record["status"] not in ("offen", "erledigt") or all(record[n] is None for _, n in fields):
        return dict(line, conflict=None, **seen)
    out, open_ = {}, {}
    for f, n in fields:
        now, last, mine = line[f], record[n], record[f]
        if now == mine or (now != last and mine == last):
            out[f] = now
        else:
            out[f], open_[f] = mine, now
    if open_:                       # keep the old comparison for the fields in question, otherwise the case would vanish at the next look
        seen.update({n: record[n] for f, n in fields if f in open_})
    return dict(out, conflict=json.dumps(open_, ensure_ascii=False, sort_keys=True) if open_ else None, **seen)
