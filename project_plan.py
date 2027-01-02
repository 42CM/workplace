"""Project management (from 2.1.16): plan, work packages, milestones, goals, measurements, log and versions of a project.

All fields live in the core database (System/kern.db) next to organisations, people, projects, meetings and tasks. People,
tasks and meetings are linked, never copied: a task points to its package, its strand or its entry of the log. What an entry of the log wants done
("action", "due_on") is such a task, the entry shows it and does not keep it a second time.
After every change the app writes one readable Markdown file per project ("Projektplan …md" in the project folder, see
kern.mirror), so that Claude and Obsidian can read the plan. Every change goes to the log of the database with undo.

The functions take an open kern.Kern as first argument. This module does not import kern, because kern.py is also a program.
Texts shown to people are German like the rest of the interface (web/i18n translates them), names in the code are English.
"""
import datetime as dt
import json
import re
import sqlite3
import uuid

import board
import contracts
import offer
import project_metrics
import project_reports
import project_basics
import project_status
import schema
import strands
import tasks
import time_booking
from take_over import fold

LOG_TYPE = "projektplan"            # type of the entries in the log of the database ("protokoll")
# What may be edited: field → kind. Kinds: line, text, date, num, bool, person, choice:…, ref:<table>, meeting
TABLES = {
    "project_plan": {"background": "text", "objective": "line", "out_of_scope": "text", "client_input": "text", "assumptions": "text",
                     "contact_id": "person", "contract_type": "choice:service|work", "billing_type": "choice:effort|fixed", "day_rate_cents": "num",
                     "expenses_cents": "num", "cap_cents": "num", "vat_percent": "num", "order_number": "line", "funding_code": "line",
                     "offer_number": "line", "offer_date": "date", "offer_valid_until": "date", "offer_hide": "line", "offer_template": "line", "client_budget_cents": "num", "client_budget_note": "line"},
    "milestone": {"name": "line", "due_on": "date", "original_due_on": "date", "reached_on": "date", "decided_by_id": "person", "payment_percent": "num", "position": "num"},
    "work_package": {"name": "line", "description": "text", "result": "text", "done_when": "text", "client_input": "text", "out_of_scope": "text",
                     "milestone_id": "ref:milestone", "responsible_id": "person", "planned_days": "num", "planned_is_estimate": "bool", "remaining_days": "num",
                     "starts_on": "date", "ends_on": "date", "expenses_cents": "num", "optional": "bool", "status": "choice:open|active|waiting|done|approved",
                     "approved_on": "date", "approved_by_id": "person", "position": "num", "strand_id": "ref:strand", "parent_id": "ref:work_package", "kind": "choice:package|category",
                     "contract_id": "ref:contract", "billing": "choice:fixed|time|none", "price_cents": "num", "priority": "choice:|low|medium|high", "progress_percent": "num", "waiting_for": "line"},
    "goal": {"text": "line", "level": "choice:output|outcome|impact", "target_group": "line", "due_on": "date", "accepted_by_id": "person", "accepted_on": "date", "position": "num"},
    "indicator": {"goal_id": "ref:goal", "name": "line", "unit": "line", "baseline": "num", "target": "num", "source": "line", "rhythm": "line", "collected_by": "person"},
    "measurement": {"indicator_id": "ref:indicator", "measured_on": "date", "value": "num", "source": "line", "note": "line"},
    "time_entry": {"package_id": "ref:work_package", "person_id": "person", "termin_id": "meeting", "worked_on": "date", "days": "num", "minutes": "num", "activity": "line", "billable": "bool", "signed_on": "date",
                   "rate_id": "ref:rate", "started_at": "moment", "ended_at": "moment"},
    "team_member": {"person_id": "person", "available_days": "num", "internal_rate_cents": "num", "level": "choice:board|lead|team|unit|outside",
                    "side": "choice:own|partner|client", "role": "line", "starts_on": "date", "ends_on": "date"},
    "absence": {"person_id": "person", "starts_on": "date", "ends_on": "date"},
    "log_entry": {"kind": "choice:risk|decision|change|question|frame", "text": "line", "owner_id": "person", "recorded_on": "date", "due_on": "date", "action": "line",
                  "priority": "choice:low|medium|high", "status": "choice:open|active|closed", "probability": "choice:low|medium|high", "impact": "choice:low|medium|high",
                  "source": "line", "shown": "bool", "strand_id": "ref:strand", "ended_on": "date", "position": "num"},
    "evaluation": {"evaluated_on": "date", "kind": "choice:interim|final|follow_up", "goal_answer": "text", "effect_answer": "text", "economy_answer": "text",
                   "lasting_answer": "text", "lessons_answer": "text", "show_lessons": "bool", "period_from": "date", "period_to": "date"},
    "strand": {"name": "line", "note": "text", "role": "choice:lead|contribute|advise|observe", "status": "choice:active|waiting|paused|done", "starts_on": "date", "ends_on": "date", "position": "num"},
    "contract": {"name": "line", "kind": "choice:fixed|packages|time|framework", "parent_id": "ref:contract", "step": "choice:offer|order|delivery|acceptance|closed", "client_id": "organisation",
                 "contact_id": "person", "order_number": "line", "funding_code": "line", "ordered_on": "date", "starts_on": "date", "ends_on": "date", "cap_cents": "num", "payment_days": "num",
                 "minutes_per_day": "num", "rounding_minutes": "num", "note": "text", "position": "num",
                 "legal_form": "choice:service|work", "vat_percent": "num", "vat_note": "line", "bill_name": "line", "bill_unit": "line", "bill_street": "line", "bill_postcode": "line", "bill_city": "line",
                 "bill_email": "line", "bill_vat_id": "line", "buyer_reference": "line", "tender_kind": "choice:|direct|negotiated|restricted|open|eu|framework", "tender_number": "line", "tender_url": "line", "tender_note": "text"},
    "rate": {"contract_id": "ref:contract", "label": "line", "person_id": "person", "unit": "choice:hour|day", "cents": "num", "valid_from": "date", "valid_until": "date"},
    "contract_deadline": {"contract_id": "ref:contract", "name": "line", "due_on": "date", "due_time": "line", "done_on": "date", "note": "line"},
    "criterion": {"package_id": "ref:work_package", "text": "line", "done_on": "date", "position": "num"},
}
MEASURE = ("action", "due_on")          # fields of an entry of the log that are kept as a task
KEYS = {"project_plan": ("projekt_id",), "picture_entry": ("projekt_id", "entry"), "package_dependency": ("package_id", "predecessor_id"), "package_member": ("package_id", "person_id"),
        "package_meeting": ("termin_id",), "team_member": ("projekt_id", "person_id"), "goal_package": ("goal_id", "package_id"),
        "aufgabe": ("nr",), "task_person": ("aufgabe_nr", "person_id", "role"), "baseline_package": ("baseline_id", "package_id"), "evidence_use": ("evidence_id", "contract_id")}
PREFIX = {"milestone": "mil", "work_package": "pkg", "goal": "goa", "indicator": "ind", "measurement": "mea", "time_entry": "tim", "absence": "abs",
          "log_entry": "log", "document_version": "doc", "evaluation": "eva", "suggestion": "sug", "strand": "str", "contract": "con", "rate": "rat", "contract_deadline": "dea",
          "criterion": "cri", "current_state": "sta", "invoice": "inv", "invoice_line": "lin", "change_request": "chr", "change_item": "chi", "evidence": "evi"}
# These have rules of their own and are only changed by their modules: invoices.py, change_requests.py, evidence.py
OWN_MODULES = ("invoice", "invoice_line", "change_request", "change_item", "evidence")
NEEDED = {"milestone": ("name",), "work_package": ("name",), "goal": ("text",), "log_entry": ("text",), "indicator": ("goal_id",), "measurement": ("indicator_id",), "time_entry": ("package_id",), "strand": ("name",),
          "contract": ("name",), "rate": ("contract_id",), "contract_deadline": ("contract_id", "due_on"), "criterion": ("package_id", "text"), "absence": ("person_id", "starts_on", "ends_on")}       # never empty
PERSON_COLUMNS = {"project_plan": ("contact_id",), "milestone": ("decided_by_id",), "work_package": ("responsible_id", "approved_by_id"), "time_entry": ("person_id",),
                  "absence": ("person_id",), "goal": ("accepted_by_id",), "indicator": ("collected_by",), "log_entry": ("owner_id",), "document_version": ("recipient_id",),
                  "contract": ("contact_id",), "rate": ("person_id",), "change_request": ("decided_by_id",)}
LABELS = {"project_plan": "Projektplan", "strand": "Strang", "contract": "Auftrag", "rate": "Satz", "contract_deadline": "Frist", "criterion": "Kriterium", "current_state": "Stand", "milestone": "Meilenstein", "work_package": "Arbeitspaket", "goal": "Ziel", "indicator": "Messgröße", "measurement": "Messwert",
          "time_entry": "Aufwand", "team_member": "Team", "absence": "Abwesenheit", "log_entry": "Logbuch", "evaluation": "Auswertung", "document_version": "Version", "invoice": "Rechnung", "invoice_line": "Position", "change_request": "Änderungsantrag", "change_item": "Änderung", "evidence": "Nachweis", "evidence_use": "Nachweis", "baseline": "Basisplan", "baseline_package": "Basisplan"}
FIELD_LABELS = {"background": "Ausgangslage", "objective": "Ziel des Projekts", "out_of_scope": "Gehört nicht dazu", "client_input": "Beitrag des Kunden", "assumptions": "Annahmen",
                "name": "Name", "text": "Text", "due_on": "Termin", "starts_on": "Beginn", "ends_on": "Ende", "planned_days": "Personentage", "status": "Status", "measured_on": "Datum",
                "value": "Wert", "worked_on": "Datum", "days": "Tage", "milestone_id": "Meilenstein", "responsible_id": "Verantwortlich", "goal_id": "Ziel", "contact_id": "Ansprechperson",
                "day_rate_cents": "Tagessatz", "expenses_cents": "Nebenkosten", "vat_percent": "Umsatzsteuer in %", "cap_cents": "Obergrenze", "billing_type": "Abrechnung", "contract_type": "Vertragsart",
                "order_number": "Auftragsnummer", "ordered_on": "Beauftragt am", "funding_code": "Förderkennzeichen", "offer_number": "Angebotsnummer", "offer_date": "Angebotsdatum", "offer_valid_until": "Gültig bis", "client_budget_cents": "Projektbudget des Kunden",
                "client_budget_note": "Erläuterung zum Projektbudget", "optional": "Optional", "remaining_days": "Noch nötige Tage", "payment_percent": "Zahlung in %", "package_id": "Arbeitspaket", "activity": "Tätigkeit", "owner_id": "Zuständig", "action": "Maßnahme",
                "probability": "Wahrscheinlichkeit", "impact": "Auswirkung", "priority": "Priorität", "ended_on": "Gilt bis",
                "kind": "Art", "goal_answer": "Ziele erreicht", "effect_answer": "Veränderung", "economy_answer": "Aufwand und Nutzen", "lasting_answer": "Was bleibt",
                "lessons_answer": "Erfahrungen", "evaluated_on": "Stand vom", "level": "Ebene", "role": "Rolle", "side": "Zugehörigkeit", "note": "Notiz", "strand_id": "Strang", "parent_id": "Gehört zu", "minutes": "Minuten", "indicator_id": "Messgröße",
                "cents": "Betrag", "valid_from": "Gültig ab", "valid_until": "Gültig bis", "minutes_per_day": "Stunden je Tag", "waiting_for": "Wartet auf", "rounding_minutes": "Rundung", "rate_id": "Satz", "label": "Bezeichnung", "price_cents": "Preis", "billing": "Abrechnung", "payment_days": "Zahlungsziel", "bill_name": "Rechnungsempfänger", "bill_street": "Straße", "bill_postcode": "Postleitzahl",
                "bill_city": "Ort", "bill_email": "E-Mail für Rechnungen", "buyer_reference": "Leitweg-ID", "started_at": "Beginn", "ended_at": "Ende", "description": "Beschreibung", "result": "Ergebnis", "done_when": "Fertig, wenn", "person_id": "Person", "available_days": "Verfügbare Tage", "step": "Status", "tender_kind": "Art der Vergabe", "tender_number": "Vergabenummer", "tender_url": "Adresse der Vergabeplattform", "tender_note": "Hinweise zur Vergabe", "contract_id": "Auftrag"}
CHOICES = {"service": "Dienstvertrag", "work": "Werkvertrag", "effort": "nach Aufwand mit Obergrenze", "fixed": "Festpreis"}
STATUS = {"open": "offen", "active": "in Arbeit", "waiting": "wartet", "done": "fertig", "approved": "freigegeben"}
LOG_KINDS = {"risk": "Risiko", "decision": "Entscheidung", "change": "Änderung", "question": "Offene Frage", "frame": "Rahmen"}
UNFINISHED = ("open", "active", "waiting")  # states of a package that is not done yet
OPEN_SQL = "('open','active','waiting')"
RATING = {"low": "gering", "medium": "mittel", "high": "hoch"}
ANSWERS = ("goal_answer", "effect_answer", "economy_answer", "lasting_answer", "lessons_answer")
DOCUMENTS = {"offer": "Angebot", "timesheet": "Leistungsnachweis", "change": "Änderungsantrag", "final": "Bericht"}
STRAND_WORDS = {**strands.ROLES, "active": "läuft", "waiting": "wartet", "paused": "Pause", "done": "fertig"}
SIDES = {"own": "Eigene Leute", "partner": "Partner", "client": "Kunde"}
LEVELS = {"output": "Leistung", "outcome": "Wirkung", "impact": "Langfristige Wirkung"}
RUNNING = project_status.RUNNING             # from here on a moved milestone keeps its first date
AGREED = ("planned_days", "price_cents", "expenses_cents", "optional", "contract_id", "billing")       # what the client agreed to in a package


def _now():
    return dt.datetime.now().isoformat(timespec="seconds")


def _today():
    return dt.date.today().isoformat()


def _line(v, n=2000):
    return re.sub(r"\s+", " ", str(v if v is not None else "")).strip()[:n]


def _key(table, row):
    return {c: row[c] for c in KEYS.get(table, ("id",))}


def _row(k, table, key):
    r = k.db.execute("SELECT * FROM %s WHERE %s" % (table, " AND ".join("%s = ?" % c for c in key)), list(key.values())).fetchone()
    return dict(r) if r else None


def _rows(k, sql, *args):
    return [dict(r) for r in k.db.execute(sql, args)]


FINAL = ("gestellt", "storniert", "endgültig gelöscht")            # an invoice went out or was cancelled, the data of a person is gone: no way back in the log
QUIET = ("changed",)                         # bookkeeping: no reason to refuse an undo, never restored by one


class _Edit:
    """Collects all rows one action changes, so that the log holds them together and undo restores them together."""
    def __init__(self, k):
        self.k, self.rows, self.agreed = k, [], False           # agreed: the client said yes to this change, so the agreed scope may move

    def put(self, table, key, values):
        try:
            self._write(table, key, values)
        except sqlite3.IntegrityError as ex:
            if str(ex) in schema.REFUSED:
                raise self.k.Error(schema.REFUSED[str(ex)])
            raise self.k.Error("Das passt nicht zu den übrigen Daten. Es wurde nichts geändert. (%s: %s)" % (LABELS.get(table, table), ex))

    def _write(self, table, key, values):
        """Insert or update one row, values=None removes a link row. Rows with content are never removed, only marked (deleted)."""
        before = _row(self.k, table, key)
        if values is None:
            if before:
                self.k.db.execute("DELETE FROM %s WHERE %s" % (table, " AND ".join("%s = ?" % c for c in key)), list(key.values()))
        elif before:
            values = {c: v for c, v in values.items() if before[c] != v}
            if not values:
                return
            if "changed" in before:
                values["changed"] = _now()
            self.k.db.execute("UPDATE %s SET %s WHERE %s" % (table, ", ".join("%s = ?" % c for c in values), " AND ".join("%s = ?" % c for c in key)), list(values.values()) + list(key.values()))
        else:
            values = dict(key, **values)
            if table in PREFIX or table == "project_plan":
                values.update(created=_now(), changed=_now())
            self.k.db.execute("INSERT INTO %s (%s) VALUES (%s)" % (table, ", ".join(values), ", ".join("?" * len(values))), list(values.values()))
        after = _row(self.k, table, key)
        if before != after:
            self.rows.append([table, key, before, after])

    def log(self, pid, action, text):
        if not self.rows:
            return False
        first, last = {}, {}
        for t, key, b, a in self.rows:              # one row changed twice in the same action: first state and last state count
            i = t + json.dumps(key, sort_keys=True)
            first.setdefault(i, [t, key, b])
            last[i] = [t, key, a]
        self.k._log(LOG_TYPE, pid, action, _line(text, 300), {"rows": list(first.values())}, {"rows": list(last.values())})
        return True


# ------------------------------------------------------------------ checking
def project_id(k, project):
    _, r = k.find(project, "projekt")
    if not r:
        raise k.Error("Projekt nicht gefunden: %s" % project)
    return r["id"]


def _owner(k, table, row):
    """Project a row belongs to."""
    if "projekt_id" in row:
        return row["projekt_id"]
    if table == "evidence":
        return None                 # belongs to the own company, not to one project
    if row.get("contract_id"):
        return (_row(k, "contract", {"id": row["contract_id"]}) or {}).get("projekt_id")
    if table == "criterion" and row["aufgabe_nr"]:
        return (_row(k, "aufgabe", {"nr": row["aufgabe_nr"]}) or {}).get("projekt_id")
    up = {"criterion": ("work_package", "package_id"), "indicator": ("goal", "goal_id"), "measurement": ("indicator", "indicator_id"), "time_entry": ("work_package", "package_id"),
          "invoice_line": ("invoice", "invoice_id"), "change_item": ("change_request", "change_id")}.get(table)
    if not up:
        return None
    r = _row(k, up[0], {"id": row[up[1]]})
    return _owner(k, up[0], r) if r else None


def _check(k, pid, table, data):
    out, fields = {}, TABLES[table]
    for f, v in data.items():
        if f not in fields:
            raise k.Error("Unbekanntes Feld für %s: %s" % (LABELS[table], f))
        kind, label = fields[f], FIELD_LABELS.get(f, f)
        if kind == "line":
            v = _line(v)
        elif kind == "text":
            v = str(v if v is not None else "").replace("\r", "").strip()[:20000]
        elif kind == "date":
            v = _line(v) or None
            if v:
                try:
                    v = dt.date.fromisoformat(v[:10]).isoformat()
                except ValueError:
                    raise k.Error("%s: Datum nicht lesbar (%s)" % (label, v))
                if not "1900" <= v[:4] <= "2199":       # halb getippte Jahreszahl
                    raise k.Error("%s: Bitte das Jahr mit vier Ziffern eintragen" % label)
        elif kind == "num":
            v = offer.typed(_line(v)) if isinstance(v, str) else v
            if v in ("", None):
                v = None
            else:
                try:
                    v = float(v)
                except (TypeError, ValueError):
                    raise k.Error("%s: Bitte eine Zahl eintragen" % label)
                if v != v or abs(v) > 1e12:
                    raise k.Error("%s: Bitte eine Zahl eintragen" % label)
                if v < 0 and f not in ("value", "baseline", "target"):
                    raise k.Error("%s: Der Wert darf nicht negativ sein" % label)
                if v > 100 and f.endswith("_percent"):
                    raise k.Error(label + ": Mehr als 100 % geht nicht")
                v = int(v) if v == int(v) else round(v, 4)
            if v is None and f in ("position", "day_rate_cents", "expenses_cents", "vat_percent", "cents"):
                v = 0
            if (f.endswith("cents") or f.endswith("minutes") or f == "payment_days") and v is not None:
                v = int(round(v))
        elif kind == "moment":
            v = _line(v) or None
            if v:
                try:
                    v = dt.datetime.fromisoformat(v).isoformat(timespec="minutes")
                except ValueError:
                    raise k.Error("%s: Uhrzeit nicht lesbar (%s)" % (label, v))
        elif kind == "bool":
            v = 1 if v in (True, 1, "1", "true", "ja") else 0
        elif kind.startswith("choice:"):
            opts = kind[7:].split("|")
            v = _line(v) or ("" if "" in opts else None)
            if v not in opts and not (v is None and f in ("probability", "impact", "level", "side", "role", "billing")):
                raise k.Error("%s: Bitte eins davon wählen: %s" % (label, ", ".join(opts)))
        elif kind in ("person", "meeting", "organisation"):
            typ = "termin" if kind == "meeting" else kind
            if v in ("", None):
                v = None
            else:
                _, r = k.find(v, typ)
                if not r:
                    raise k.Error("„%s“ gibt es noch nicht unter Kontakte. Bitte zuerst anlegen." % _line(v, 80))
                v = r["id"]
        elif kind.startswith("ref:"):
            t = kind[4:]
            if v in ("", None):
                v = None
            else:
                r = _row(k, t, {"id": str(v)}) or next((x for x in _rows(k, "SELECT * FROM %s WHERE projekt_id = ? AND deleted IS NULL" % t, pid) if "name" in x and x["name"].casefold() == _line(v).casefold()), None) \
                    if t in ("milestone", "work_package", "strand", "contract") else _row(k, t, {"id": str(v)})
                if not r or r["deleted"] or _owner(k, t, r) != pid:
                    raise k.Error("%s nicht gefunden" % LABELS[t])
                v = r["id"]
        out[f] = v
    for f in ("name", "text"):
        if f in out and f in fields and table in ("milestone", "work_package", "goal", "log_entry", "strand", "contract", "contract_deadline", "criterion") and len(out[f]) < 2:
            raise k.Error("Bitte mindestens zwei Zeichen eintragen." if out[f] else "Bitte einen Namen eintragen." if f == "name" else "Bitte einen Text eintragen.")
    return out


def _next_position(k, table, pid):
    return (k.db.execute("SELECT max(position) FROM %s WHERE projekt_id = ? AND deleted IS NULL" % table, (pid,)).fetchone()[0] or 0) + 1


def _title(table, row):
    if table == "document_version":
        return "%s, Version %d" % (row["number"], row["version"])
    return row.get("name") or row.get("text") or LABELS.get(table, table)


def _called(table, row):
    """„: Name“ for the log. A record without a name says which one it is by its values."""
    if table == "measurement":
        return ": %s, %s" % (_num(row["value"]), _day(row["measured_on"]))
    name = row.get("label") if table == "rate" else row.get("activity") if table == "time_entry" else _title(table, row)
    return ": " + name if name and name != LABELS.get(table) else ""


# ------------------------------------------------------------------ writing
def _ensure_plan(k, e, pid):
    if not _row(k, "project_plan", {"projekt_id": pid}):
        e.put("project_plan", {"projekt_id": pid}, {})


def _join(k, e, pid, person):
    """Whoever works in a package belongs to the project: the person also appears under "Menschen" on the project page."""
    key = {"projekt_id": pid, "person_id": person}
    if person:
        r = _row(k, "team_member", key)
        if not r or (r["ends_on"] and r["ends_on"] < _today()):
            e.put("team_member", key, {"ends_on": None})


def leave(k, e, pid, person):
    """Whoever worked in the project stays in its history with the day of leaving."""
    key = {"projekt_id": pid, "person_id": person}
    r = _row(k, "team_member", key)
    if not r:
        raise k.Error("Eintrag nicht gefunden. Bitte neu laden.")
    worked = k.db.execute("SELECT 1 FROM time_entry t JOIN work_package w ON w.id = t.package_id WHERE w.projekt_id = ? AND t.person_id = ? AND t.deleted IS NULL LIMIT 1", (pid, person)).fetchone()
    e.put("team_member", key, {"ends_on": (dt.date.today() - dt.timedelta(days=1)).isoformat()} if worked or r["starts_on"] else None)


def _period(k, row):
    """No period of a record ends before it begins."""
    for a, b in (("starts_on", "ends_on"), ("valid_from", "valid_until"), ("recorded_on", "ended_on"), ("period_from", "period_to")):
        if row.get(a) and row.get(b) and row[b] < row[a]:
            raise k.Error("Das Ende liegt vor dem Beginn.")


def _put(k, e, pid, table, data, rid=None):
    """One record with everything that follows from it. Returns the id."""
    data = dict(data)
    links = {n: data.pop(n) for n in ("after", "members", "packages") if n in data}
    typed = data.pop("strand", None) if table == "work_package" else None
    v = _check(k, pid, table, data)
    _ensure_plan(k, e, pid)
    if typed is not None:           # a package can name its strand as text, a new name makes a new strand
        v["strand_id"] = strands.by_name(k, e, pid, typed)
    if table == "project_plan":
        e.put(table, {"projekt_id": pid}, contracts.put_plan_fields(k, e, pid, v))
        return pid
    if table == "team_member":
        if not v.get("person_id"):
            raise k.Error("Bitte eine Person wählen.")
        person = v.pop("person_id")
        _period(k, dict(_row(k, table, {"projekt_id": pid, "person_id": person}) or {}, **v))
        if "ends_on" not in v:
            _join(k, e, pid, person)
        e.put(table, {"projekt_id": pid, "person_id": person}, v)
        return person
    old = _row(k, table, {"id": rid}) if rid else None
    long = _day_lengths(k, pid) if table in ("contract", "work_package") else {}
    if rid and (not old or old["deleted"] or (table != "absence" and _owner(k, table, old) != pid)):
        raise k.Error("%s nicht gefunden. Bitte neu laden." % LABELS[table])
    new = dict(old or {}, **v)
    _period(k, new)
    if table == "milestone" and old and "due_on" in v and old["due_on"] and v["due_on"] != old["due_on"] and not old["original_due_on"] and (k.get("projekt", pid) or {}).get("phase") in RUNNING:
        v["original_due_on"] = old["due_on"]
    if table == "milestone" and old and v.get("due_on") and v["due_on"] == old["original_due_on"]:
        v["original_due_on"] = None
    if table == "work_package":
        _package_rules(k, e, pid, v, old)
        _agreed_scope(k, e, pid, v, old)
    if table == "contract":
        _contract_rules(k, pid, v, old)
        first = contracts.main(k, pid)
        if first is None or (old and old["id"] == first["id"]):     # contact and client of the main contract are those of the project
            if "contact_id" in v:
                e.put("project_plan", {"projekt_id": pid}, {"contact_id": v.pop("contact_id")})
            if v.get("client_id") and v["client_id"] == k.get("projekt", pid)["kunde_id"]:
                v["client_id"] = None
    if table == "rate":
        _rate_rules(k, new, rid if old else None)
    if table == "time_entry":
        _whole_minutes(k, v, old)
    if table == "time_entry" and old:
        _not_in_draft(k, old)
        if ("minutes" in v or "worked_on" in v) and "started_at" not in v and old["started_at"]:
            v.update(started_at=None, ended_at=None)        # the length no longer follows from the times of day
    if table == "work_package" and "status" in v:
        done = v["status"] in ("done", "approved")
        was = bool(old) and old["status"] in ("done", "approved")
        if done != was:
            v["done_on"] = _today() if done else None
        if v["status"] != "approved":
            v.update(approved_on=None, approved_by_id=None)
        elif not new.get("approved_on"):
            v["approved_on"] = _today()
    measure = {f: v.pop(f) for f in MEASURE if f in v} if table == "log_entry" else {}
    if table == "log_entry":
        _log_rules(v, old)
    for f in ("worked_on", "measured_on", "evaluated_on", "recorded_on"):
        if old and table != "rate" and f in v and not v[f]:
            del v[f]                    # these always have a day: an emptied field keeps the one it had
    for f in NEEDED.get(table, ()):
        if not v.get(f) and (f in v or not old):
            raise k.Error("Bitte „%s“ ausfüllen." % FIELD_LABELS.get(f, LABELS.get(table)))
    if not old:
        rid = "%s-%s" % (PREFIX[table], uuid.uuid4().hex[:8])
        if "projekt_id" in [c[1] for c in k.db.execute("PRAGMA table_info(%s)" % table)]:
            v["projekt_id"] = pid
        if table in ("milestone", "work_package", "goal", "strand", "contract") and not v.get("position"):
            v["position"] = _next_position(k, table, pid)
        if table == "log_entry":
            v["number"] = (k.db.execute("SELECT max(number) FROM log_entry WHERE projekt_id = ?", (pid,)).fetchone()[0] or 0) + 1
            v["recorded_on"] = v.get("recorded_on") or _today()
            v.setdefault("kind", "question")
            if (v["kind"] == "frame" or (v["kind"] == "decision" and not measure.get("due_on"))) and "status" not in v:
                v["status"] = "closed"          # without a deadline a decision is one that was already made
        if table == "evaluation":
            v["evaluated_on"] = v.get("evaluated_on") or _today()
    if table == "strand" and "name" in v and any(project_basics.fold_name(r["name"]) == project_basics.fold_name(v["name"]) for r in
                                                 _rows(k, "SELECT id, name FROM strand WHERE projekt_id = ? AND deleted IS NULL AND id IS NOT ?", pid, rid if old else None)):
        raise k.Error("Den Strang „%s“ gibt es in diesem Projekt schon." % v["name"])
    if table == "time_entry" and not old:
        if not v.get("worked_on"):
            v["worked_on"] = _today()
    if table == "time_entry" and ("minutes" in v or not old) and not v.get("minutes"):
        raise k.Error("Bitte die Tage eintragen, zum Beispiel 0,5.")
    if table == "measurement" and not old:
        v["measured_on"] = v.get("measured_on") or _today()
    if table == "measurement" and ("value" in v or not old) and v.get("value") is None:
        raise k.Error("Bitte einen Wert eintragen.")
    e.put(table, {"id": rid}, v)
    if table == "contract" or (table == "work_package" and old and {"contract_id", "parent_id"} & set(v)):
        _same_day_length(k, pid, long)
    if table == "time_entry":
        _spend(k, e, _row(k, table, {"id": rid}), old)
        _join(k, e, pid, v.get("person_id"))
    if table == "work_package":
        _join(k, e, pid, v.get("responsible_id"))
        if "after" in links:
            _links(k, e, pid, "package_dependency", "package_id", rid, "predecessor_id", links["after"])
            _no_circle(k, rid)
        if "members" in links:
            ids = _check_people(k, links["members"])
            for p in ids:
                _join(k, e, pid, p)
            _set_links(k, e, "package_member", "package_id", rid, "person_id", ids)
        if "status" in v or "milestone_id" in v:
            for m in {(old or {}).get("milestone_id"), new.get("milestone_id")} - {None}:
                _milestone_state(k, e, m)
        if "status" in v:
            _family_state(k, e, rid)
    if table == "log_entry":
        _measure(k, e, pid, _row(k, table, {"id": rid}), old, measure)
    if table == "goal" and "packages" in links:
        _links(k, e, pid, "goal_package", "goal_id", rid, "package_id", links["packages"])
    return rid


def _package_rules(k, e, pid, v, old):
    """What follows from the new values of a package before they are written: what it waits for, at most two levels."""
    if v.get("waiting_for") and v.get("status", (old or {}).get("status") or "open") in ("open", "active"):
        v["status"] = "waiting"             # whoever says what a package waits for says that it waits
    if v.get("status", (old or {}).get("status") or "open") != "waiting":
        v["waiting_for"] = ""
    if old and v.get("kind", old["kind"]) != old["kind"]:
        raise k.Error("Aus einem Arbeitspaket wird keine Kategorie und umgekehrt. Leg den Eintrag bitte neu an.")
    if v.get("parent_id"):
        up = _row(k, "work_package", {"id": v["parent_id"]})
        if up["parent_id"] or (old and (up["id"] == old["id"] or _children(k, old["id"]))):
            raise k.Error(schema.REFUSED["two levels at most"])
        if _booked(k, up["id"]):
            raise k.Error("Auf „%s“ ist schon Aufwand gebucht. Gebucht wird auf die unterste Ebene, deshalb kann es keine Unterpakete bekommen." % up["name"])
    if old and any(f in v and v[f] != old[f] for f in ("contract_id", "parent_id")) and _booked(k, old["id"]):
        up = _row(k, "work_package", {"id": v.get("parent_id", old["parent_id"])}) or {}       # without a contract of its own a subpackage belongs to that of its package
        cid = v.get("contract_id", old["contract_id"]) or up.get("contract_id")
        day = _row(k, "contract", {"id": cid}) if cid else contracts.main(k, pid)
        if (day or {"minutes_per_day": project_basics.MINUTES_PER_DAY})["minutes_per_day"] != contracts.minutes_per_day(k, old["id"]):
            raise k.Error("Auf „%s“ ist schon Aufwand gebucht, und im anderen Auftrag ist ein Arbeitstag anders lang. Das Paket bleibt deshalb beim bisherigen Auftrag." % old["name"])
    if v.get("status") in UNFINISHED and old:
        kids = _children(k, old["id"])
        if kids and all(x["status"] in ("done", "approved") for x in kids):
            raise k.Error("Alle Unterpakete sind fertig. Öffne zuerst eins davon wieder.")


def _agreed_scope(k, e, pid, v, old):
    """After the client said yes, days, price and scope of a package change through a change request. Subpackages only divide the work."""
    if e.agreed or v.get("parent_id", (old or {}).get("parent_id")) or v.get("kind", (old or {}).get("kind")) == "category":
        return
    c = contracts.of_package(k, old["id"]) if old else _row(k, "contract", {"id": v["contract_id"]}) if v.get("contract_id") else contracts.main(k, pid)
    if not contracts.locked(k, c):
        return
    moved = [f for f in AGREED if old and f in v and (v[f] or None) != (old[f] or None)]
    if moved:
        raise k.Error("„%s“ ist mit dem Kunden vereinbart. %s ändern sich über „Auftrag › Änderungen“." % (old["name"], " und ".join(FIELD_LABELS.get(f, f) for f in moved)))
    if not old and v.get("billing") != "none":
        raise k.Error("Der Umfang ist mit dem Kunden vereinbart. Ein neues Paket kommt über „Auftrag › Änderungen“ dazu, oder direkt mit der Abrechnung „wird nicht berechnet“.")


def _children(k, package):
    return _rows(k, "SELECT * FROM work_package WHERE parent_id = ? AND deleted IS NULL ORDER BY position, created", package)


def _booked(k, package):
    return k.db.execute("SELECT count(*) FROM time_entry WHERE package_id = ? AND deleted IS NULL", (package,)).fetchone()[0]


def _family_state(k, e, rid):
    """A package with subpackages is as far as they are. Finishing it finishes the open ones."""
    a, kids = _row(k, "work_package", {"id": rid}), _children(k, rid)
    if kids and a["status"] in ("done", "approved"):
        for x in kids:
            if x["status"] not in ("done", "approved"):
                e.put("work_package", {"id": x["id"]}, {"status": "done", "done_on": _today(), "waiting_for": ""})
    if a["parent_id"]:
        kids, up = _children(k, a["parent_id"]), _row(k, "work_package", {"id": a["parent_id"]})
        now = "done" if all(x["status"] in ("done", "approved") for x in kids) else "active" if any(x["status"] != "open" for x in kids) else "open"
        if now != up["status"] and up["status"] not in {"done": ("approved",)}.get(now, ("waiting",)):          # a package that waits as a whole goes on waiting
            e.put("work_package", {"id": up["id"]}, {"status": now, "done_on": _today() if now == "done" else None, "approved_on": None, "approved_by_id": None, "waiting_for": ""})
            if up["milestone_id"]:
                _milestone_state(k, e, up["milestone_id"])


def _contract_rules(k, pid, v, old):
    if v.get("parent_id"):
        up = _row(k, "contract", {"id": v["parent_id"]})
        if up["parent_id"] or up["kind"] != "framework" or (old and up["id"] == old["id"]):
            raise k.Error("Ein Abruf gehört immer zu einem Rahmenvertrag.")
        if not old:                 # a call-off starts with what the framework contract says
            for f in ("minutes_per_day", "rounding_minutes", "payment_days", "vat_percent", "vat_note", "legal_form"):
                v.setdefault(f, up[f])
    if "minutes_per_day" in v:
        if not v["minutes_per_day"] or not 60 <= v["minutes_per_day"] <= 1440:
            raise k.Error("Ein Arbeitstag hat zwischen 1 und 24 Stunden.")
    if "rounding_minutes" in v and v["rounding_minutes"] not in (1, 15, 30, 60):
        raise k.Error("Gerundet wird auf 1, 15, 30 oder 60 Minuten.")


def _day_lengths(k, pid):
    """{package with bookings: minutes of its working day}."""
    return {r["id"]: contracts.minutes_per_day(k, r["id"]) for r in _rows(k, "SELECT DISTINCT w.id FROM time_entry t JOIN work_package w ON w.id = t.package_id WHERE w.projekt_id = ? AND t.deleted IS NULL", pid)}


def _same_day_length(k, pid, before):
    """Booked minutes would mean other days and other amounts if a working day changed its length afterwards."""
    now = _day_lengths(k, pid)
    if any(now.get(i, n) != n for i, n in before.items()):
        raise k.Error("In diesem Projekt ist schon Aufwand gebucht, deshalb bleibt die Zahl der Stunden je Tag, wie sie ist.")


def _lowest_level(k, packages):
    """What undo brings back must keep the rule of saving: time is booked on the lowest level. Otherwise it would count twice."""
    for x in filter(None, packages):
        if _booked(k, x) and _children(k, x):
            raise k.Error("„%s“ hätte sonst Unterpakete und gebuchten Aufwand zugleich. Gebucht wird auf die unterste Ebene. Ändere zuerst das eine oder das andere." % _row(k, "work_package", {"id": x})["name"])


def _days(k, entry):
    return project_basics.days_of(entry["minutes"], contracts.minutes_per_day(k, entry["package_id"]))


def _whole_minutes(k, v, old):
    """Minutes are what counts. Days are only another way to say them."""
    package, days = v.get("package_id") or (old or {}).get("package_id"), v.pop("days", 0)
    if package and _children(k, package) and (not old or package != old["package_id"]):
        raise k.Error("Gebucht wird auf die unterste Ebene. Bitte ein Unterpaket wählen.")
    if days is None and "minutes" not in v:
        raise k.Error("Bitte die Tage eintragen, zum Beispiel 0,5.")
    if days and not v.get("minutes"):
        v["minutes"] = project_basics.minutes_of(days, contracts.minutes_per_day(k, package) if package else project_basics.MINUTES_PER_DAY)


def _log_rules(v, old):
    """A question or a risk ends on the day it was settled. A decision and a frame end on the day they no longer count."""
    kind = v.get("kind", (old or {}).get("kind") or "question")
    if kind in ("decision", "change") and old and old["status"] != "closed" and v.get("status") == "closed":
        v.setdefault("recorded_on", _today())           # the day it was decided or agreed is what counts from now on
    if kind not in ("question", "risk"):
        return
    if v.get("ended_on") and "status" not in v:
        v["status"] = "closed"
    elif v.get("status") == "closed" and not v.get("ended_on", (old or {}).get("ended_on")):
        v["ended_on"] = _today()
    elif v.get("status") in ("open", "active") or ("ended_on" in v and not v["ended_on"] and old and old["status"] == "closed"):
        v.update(ended_on=None, status=v.get("status", "open"))


def _task_of_entry(k, rid):
    return next(iter(_rows(k, "SELECT * FROM aufgabe WHERE log_id = ? AND geloescht IS NULL ORDER BY nr LIMIT 1", rid)), None)


def _measure(k, e, pid, x, old, given):
    """What an entry wants done is a task of the project that points to the entry. Without words of its own the task is to clear the entry,
    its text stays empty then."""
    t = _task_of_entry(k, x["id"])
    text, due = _line(given.get("action", t["text"] if t else ""), 500), given.get("due_on", t["frist"] if t else "") or ""
    if not text and not due:
        if t and given:
            e.put("aufgabe", {"nr": t["nr"]}, {"geloescht": _now()})
        return
    v = {"text": text, "frist": due}
    if old is None or old["status"] != x["status"]:
        done = x["status"] == "closed"
        v.update(status="erledigt" if done else "in Arbeit" if x["status"] == "active" else tasks.open_state(k, [x["owner_id"]]), erledigt=(t or {}).get("erledigt") or _now() if done else None)
    elif t and old["owner_id"] != x["owner_id"] and t["status"] == tasks.open_state(k, [old["owner_id"]]):
        v["status"] = tasks.open_state(k, [x["owner_id"]])
    if old is None or old["strand_id"] != x["strand_id"]:
        if not (t or {}).get("package_id"):
            v["strand_id"] = x["strand_id"]
    if t:
        nr = t["nr"]
    else:
        nr, v = tasks.new_numbers(k, 1)[0], dict({"status": tasks.open_state(k, [x["owner_id"]]), "strand_id": x["strand_id"]}, projekt_id=pid, log_id=x["id"], erstellt=_now(), **v)
    e.put("aufgabe", {"nr": nr}, v)
    if t is None or (old or {}).get("owner_id") != x["owner_id"]:
        for who, put in (((old or {}).get("owner_id"), None), (x["owner_id"], {})):
            if who and not (put is None and not _row(k, "task_person", {"aufgabe_nr": nr, "person_id": who, "role": "does"})):
                e.put("task_person", {"aufgabe_nr": nr, "person_id": who, "role": "does"}, put)


def with_measures(k, L):
    """Entries of the log together with what they want done: "action", "due_on", the number of the task and whether it is done."""
    out = []
    for x in L:
        t = _task_of_entry(k, x["id"])
        out.append(dict(x, action=t["text"] if t else "", due_on=(t["frist"] or None) if t else None, task="A-%d" % t["nr"] if t else "", task_done=bool(t) and t["status"] in tasks.CLOSED))
    return out


def _spend(k, e, entry, old=None):
    """Days were worked: the days still needed go down with them, if somebody entered them, and the package is in progress from now on."""
    package = entry["package_id"]
    for rid, d in ([(old["package_id"], -_days(k, old))] if old else []) + [(package, _days(k, entry))]:
        a = _row(k, "work_package", {"id": rid})
        v = {"remaining_days": max(0, offer.total([a["remaining_days"], -d]))} if a["remaining_days"] is not None else {}
        if d > 0 and a["status"] == "open":
            v["status"] = "active"
        if v:
            e.put("work_package", {"id": rid}, v)
        if "status" in v and a["parent_id"]:
            _family_state(k, e, rid)
    _begin(k, e, package)


def _begin(k, e, package):
    """The first booking says that the work has begun: the contract it belongs to is „In Arbeit“ from now on. It never goes back on its own."""
    c, pid = contracts.of_package(k, package), _row(k, "work_package", {"id": package})["projekt_id"]
    first = contracts.main(k, pid)
    if c and first and c["id"] != first["id"]:
        if c["step"] in ("tender", "offer", "order"):
            e.put("contract", {"id": c["id"]}, {"step": "delivery"})
    p = _row(k, "projekt", {"id": pid})
    if p["phase"] == "Beauftragt":
        e.put("projekt", {"id": pid}, {"phase": "In Arbeit", "geaendert": _now()})


def _not_in_draft(k, entry):
    """A line of an invoice is the sum of its bookings. While it stands in a draft, the bookings stay as they are."""
    if entry["invoice_line_id"] and (_row(k, "invoice_line", {"id": entry["invoice_line_id"]}) or {"deleted": 1})["deleted"] is None:
        raise k.Error("Diese Buchung steht in einer Rechnung. Im Entwurf lässt sich die Position herausnehmen, eine gestellte Rechnung bitte stornieren.")


def _billed(k, column, rid):
    """Is a package, a milestone … part of an invoice that counts? Drafts count as well."""
    return k.db.execute("SELECT 1 FROM invoice_line l JOIN invoice i ON i.id = l.invoice_id WHERE l.%s = ? AND l.deleted IS NULL AND i.deleted IS NULL AND i.status <> 'cancelled' AND i.cancels_id IS NULL" % column, (rid,)).fetchone() is not None


def _needed_by_others(k, table, r):
    """Raises when invoices or accepted changes build on a record that is about to go away."""
    if table == "contract":
        if k.db.execute("SELECT 1 FROM invoice WHERE contract_id = ? AND deleted IS NULL", (r["id"],)).fetchone():
            raise k.Error("Zu „%s“ gibt es noch Abrufe oder Rechnungen." % r["name"])
        if k.db.execute("SELECT 1 FROM change_request WHERE contract_id = ? AND deleted IS NULL AND status = 'accepted'", (r["id"],)).fetchone():
            raise k.Error("Zu „%s“ gibt es vereinbarte Änderungen. Der Auftrag bleibt deshalb erhalten." % r["name"])
    elif _billed(k, "package_id" if table == "work_package" else "milestone_id", r["id"]) or (table == "work_package" and any(_billed(k, "package_id", x["id"]) for x in _children(k, r["id"]))):
        raise k.Error("„%s“ steht in einer Rechnung und bleibt deshalb erhalten." % r["name"])


def _rate_rules(k, new, rid):
    """Two rates for the same case that begin on the same day would leave open which one counts."""
    for r in _rows(k, "SELECT * FROM rate WHERE contract_id = ? AND deleted IS NULL AND id IS NOT ?", new.get("contract_id"), rid):
        if (r["label"], r["person_id"], r["valid_from"]) == (new.get("label") or "", new.get("person_id"), new.get("valid_from") or None):
            raise k.Error("Diesen Satz gibt es ab demselben Tag schon. Gib ihm eine andere Bezeichnung oder einen anderen Beginn.")


def _check_people(k, names):
    out = []
    for n in names or []:
        _, r = k.find(n, "person")
        if not r:
            raise k.Error("„%s“ gibt es noch nicht unter Kontakte. Bitte zuerst anlegen." % _line(n, 80))
        out.append(r["id"])
    return out


def _links(k, e, pid, table, own, rid, col, ids):
    good = [x for x in ids or [] if x != rid and (_row(k, "work_package", {"id": x}) or {}).get("projekt_id") == pid]
    _set_links(k, e, table, own, rid, col, good)


def _set_links(k, e, table, own, rid, col, ids):
    have = {r[0] for r in k.db.execute("SELECT %s FROM %s WHERE %s = ?" % (col, table, own), (rid,))}
    for x in have - set(ids):
        e.put(table, {own: rid, col: x}, None)
    for x in ids:
        if x not in have:
            e.put(table, {own: rid, col: x}, {})


def _no_circle(k, rid):
    seen, todo = set(), [rid]
    while todo:
        for (x,) in k.db.execute("SELECT predecessor_id FROM package_dependency WHERE package_id = ?", (todo.pop(),)):
            if x == rid:
                raise k.Error("Das ergibt einen Kreis: Die Arbeitspakete würden gegenseitig aufeinander warten.")
            if x not in seen:
                seen.add(x)
                todo.append(x)


def _milestone_state(k, e, mid):
    """A milestone is reached when all its packages are done. Opening a package again takes that back."""
    m = _row(k, "milestone", {"id": mid})
    if not m or m["deleted"]:
        return
    L = _rows(k, "SELECT status, done_on FROM work_package WHERE milestone_id = ? AND deleted IS NULL AND optional = 0", mid)
    done = bool(L) and all(x["status"] in ("done", "approved") for x in L)
    if done and not m["reached_on"]:
        e.put("milestone", {"id": mid}, {"reached_on": max(x["done_on"] or _today() for x in L)})
    elif not done and m["reached_on"]:
        e.put("milestone", {"id": mid}, {"reached_on": None})


def save(k, project, table, data, rid=None, text=""):
    """Create (rid=None) or change one record. data uses the names from TABLES, for packages also after (predecessors) and members, for goals packages."""
    if table not in TABLES or table in OWN_MODULES:
        raise k.Error("Unbekannter Bereich: %s" % table)
    pid = project_id(k, project)
    with k.lock, k._tx():
        e = _Edit(k)
        new = _put(k, e, pid, table, data, rid)
        member = not any(t == "team_member" and (b is None or (b["ends_on"] and a and not a["ends_on"])) for t, _, b, a in e.rows)
        row = _row(k, table, {"id": new} if table in PREFIX else {"projekt_id": pid} if table == "project_plan" else {"projekt_id": pid, "person_id": new})
        st = data.get("status") if table == "work_package" and rid else None
        what = text or ("Arbeitspaket %s: %s" % (STATUS[st], _title(table, row)) if st in STATUS else
                        "%s: %s" % ("Team geändert" if member else "Neu im Team", k.name_of("person", new)) if table == "team_member" else
                        "%s %s%s" % (LABELS[table], "geändert" if rid or table == "project_plan" else "angelegt", _called(table, row) if table in PREFIX else ": " + k.name_of("projekt", pid)))
        e.log(pid, "geändert" if rid else "angelegt", what)
    return new


def remove(k, project, table, rid):
    """Mark as deleted. Undo brings the record back with all its links; tasks of a package stay."""
    pid = project_id(k, project)
    with k.lock, k._tx():
        e = _Edit(k)
        if table == "team_member":
            busy = _rows(k, "SELECT name FROM work_package WHERE projekt_id = ? AND responsible_id = ? AND deleted IS NULL AND status IN %s ORDER BY position" % OPEN_SQL, pid, rid)
            if busy:
                raise k.Error("%s ist noch für „%s“%s verantwortlich. Trag dort zuerst jemand anderen ein." % (k.name_of("person", rid), busy[0]["name"], " und %d weitere Pakete" % (len(busy) - 1) if len(busy) > 1 else ""))
            leave(k, e, pid, rid)
            e.log(pid, "geändert", "%s gehört nicht mehr zum Team: %s" % (k.name_of("person", rid), k.name_of("projekt", pid)))
            return
        else:
            r = _row(k, table, {"id": rid}) if table in PREFIX and table not in OWN_MODULES else None
            if not r or r["deleted"] or (table != "absence" and _owner(k, table, r) != pid):
                raise k.Error("Eintrag nicht gefunden. Bitte neu laden.")
            if table == "document_version" and r["status"] != "draft":
                raise k.Error("Eine verschickte Version bleibt erhalten. Setze sie zuerst wieder auf „Festgehalten“, wenn sie ein Versehen war.")
            if table == "work_package" and (_booked(k, rid) or any(_booked(k, x["id"]) for x in _children(k, rid))):
                raise k.Error("Auf „%s“ ist Aufwand gebucht. Das Paket lässt sich abschließen, aber nicht löschen." % r["name"])
            if table == "time_entry":
                _not_in_draft(k, r)
            if table == "contract" and k.db.execute("SELECT 1 FROM contract WHERE parent_id = ? AND deleted IS NULL", (rid,)).fetchone():
                raise k.Error("Zu „%s“ gibt es noch Abrufe oder Rechnungen." % r["name"])
            if table in ("contract", "work_package", "milestone"):
                _needed_by_others(k, table, r)
            if table == "work_package" and not r["parent_id"] and r["kind"] == "package" and r["billing"] != "none" and contracts.locked(k, contracts.of_package(k, rid)):
                raise k.Error("„%s“ ist mit dem Kunden vereinbart. Entfallen kann es über „Auftrag › Änderungen“." % r["name"])
            long = _day_lengths(k, pid) if table == "contract" else {}
            e.put(table, {"id": rid}, {"deleted": _now()})
            _release(k, e, table, rid)
            _same_day_length(k, pid, long)
            if table == "time_entry" and not (_row(k, "work_package", {"id": r["package_id"]}) or {"deleted": 1})["deleted"]:
                a = _row(k, "work_package", {"id": r["package_id"]})
                if a["remaining_days"] is not None:
                    e.put("work_package", {"id": a["id"]}, {"remaining_days": offer.total([a["remaining_days"], _days(k, r)])})
            if table == "work_package" and r["milestone_id"]:
                _milestone_state(k, e, r["milestone_id"])
            e.log(pid, "gelöscht", "%s gelöscht%s" % (LABELS[table], _called(table, r)))
            return


def _release(k, e, table, rid):
    """A record goes away. What pointed to it stays and loses the reference, only subpackages go with their package. Undo brings it all back."""
    if table == "strand":
        strands.release(k, e, rid)
    if table == "log_entry":            # what the entry wanted done goes with it, unless it was done already
        for t in _rows(k, "SELECT nr, status FROM aufgabe WHERE log_id = ? AND geloescht IS NULL", rid):
            e.put("aufgabe", {"nr": t["nr"]}, {} if t["status"] in tasks.CLOSED else {"geloescht": _now()})
    if table in ("contract", "milestone"):
        for p in _rows(k, "SELECT id FROM work_package WHERE %s_id = ? AND deleted IS NULL" % table, rid):
            e.put("work_package", {"id": p["id"]}, {table + "_id": None})
    if table in ("contract", "evidence"):
        for x in _rows(k, "SELECT * FROM evidence_use WHERE %s_id = ?" % table, rid):
            e.put("evidence_use", {f: x[f] for f in ("evidence_id", "contract_id")}, None)
    if table == "rate":
        for t in _rows(k, "SELECT id FROM time_entry WHERE rate_id = ? AND invoice_line_id IS NULL AND deleted IS NULL", rid):
            e.put("time_entry", {"id": t["id"]}, {"rate_id": None})
    if table == "goal":
        for g in _rows(k, "SELECT * FROM goal_package WHERE goal_id = ?", rid):
            e.put("goal_package", {"goal_id": rid, "package_id": g["package_id"]}, None)
    if table == "work_package":
        for p in _children(k, rid):
            e.put("work_package", {"id": p["id"]}, {"deleted": _now()})
            _release(k, e, table, p["id"])
        for x in _rows(k, "SELECT nr FROM aufgabe WHERE package_id = ? ORDER BY parent_nr IS NULL", rid):
            e.put("aufgabe", {"nr": x["nr"]}, {"package_id": None, "parent_nr": None})
        for t, cols in (("package_meeting", ("termin_id",)), ("package_member", ("package_id", "person_id")), ("goal_package", ("goal_id", "package_id"))):
            for x in _rows(k, "SELECT * FROM %s WHERE package_id = ?" % t, rid):
                e.put(t, {c: x[c] for c in cols}, None)
        for x in _rows(k, "SELECT * FROM package_dependency WHERE package_id = ? OR predecessor_id = ?", rid, rid):
            e.put("package_dependency", {"package_id": x["package_id"], "predecessor_id": x["predecessor_id"]}, None)


LINK_ENDS = {"package_dependency": {"package_id": "work_package", "predecessor_id": "work_package"}, "package_meeting": {"package_id": "work_package"},
             "package_member": {"package_id": "work_package"}, "goal_package": {"goal_id": "goal", "package_id": "work_package"}, "picture_entry": {"strand_id": "strand"},
             "aufgabe": {"package_id": "work_package", "strand_id": "strand", "log_id": "log_entry"}, "evidence_use": {"evidence_id": "evidence", "contract_id": "contract"}}


def _still_there(k, t, values, back, cur=None):
    """An older state is about to return. What it pointed to may be deleted by now: then the record comes back without this reference, a link not at all.
    back: ids that come back in the same step. cur: the record as it is, what it points to now may stay."""
    out, cur = dict(values), cur if cur and not cur.get("deleted") else {}
    ends = LINK_ENDS.get(t) or {f: kind[4:] for f, kind in TABLES.get(t, {}).items() if kind.startswith("ref:")}
    for f, target in ends.items():
        if not out.get(f) or out[f] in back or out[f] == cur.get(f) or (_row(k, target, {"id": out[f]}) or {"deleted": 1})["deleted"] is None:
            continue
        if t in LINK_ENDS and t not in ("picture_entry", "aufgabe"):
            return None
        if f in NEEDED.get(t, ()):
            raise k.Error("Der Eintrag gehört zu etwas, das inzwischen gelöscht ist (%s). Hol das zuerst zurück." % LABELS[target])
        out[f] = None
    return out if t != "picture_entry" or out["strand_id"] or out["hidden"] or out["entry"].startswith(PICTURE_REST + ":") else None


def order(k, project, table, ids):
    """New order of packages, milestones or goals after dragging."""
    pid = project_id(k, project)
    if table not in ("milestone", "work_package", "goal", "strand", "log_entry"):
        raise k.Error("Unbekannter Bereich: %s" % table)
    with k.lock, k._tx():
        e = _Edit(k)
        for i, rid in enumerate(ids, 1):
            r = _row(k, table, {"id": rid})
            if r and r["projekt_id"] == pid and not r["deleted"]:
                e.put(table, {"id": rid}, {"position": i})
        e.log(pid, "geändert", "Reihenfolge geändert: " + k.name_of("projekt", pid))


STATE_OF_COLUMN = {"open": "offen", "active": "in Arbeit", "waiting": "wartet", "done": "erledigt", "approved": "freigegeben"}


def put_on_board(k, project, kind, rid, column, before=""):
    """A card was dropped in a column, in front of another card or at the end (before=""). Returns True when a task was finished or opened
    again, then the server brings the line in its note up to date."""
    pid = project_id(k, project)
    v = view(k, pid)
    if kind not in ("packages", "tasks") or column not in dict(board.COLUMNS):
        raise k.Error("Unbekannter Bereich: %s" % column)
    old, card = next(((c, x) for c in v["board"][kind] for x in v["board"][kind][c] if x["id"] == rid), (None, None))
    if not card:
        raise k.Error("Die Karte gibt es nicht mehr. Bitte neu laden.")
    ids = [x["id"] for x in v["board"][kind][column] if x["id"] != rid]
    ids.insert(ids.index(before) if before in ids else len(ids), rid)
    title = "%s: %s" % (dict(board.COLUMNS)[column], card["text"])
    with k.lock, k._tx():
        e = _Edit(k)
        if kind == "packages":
            if old != column:
                _put(k, e, pid, "work_package", {"status": column}, rid)
            for i, x in enumerate(ids, 1):
                e.put("work_package", {"id": x}, {"board_position": i})
        else:
            if old != column:
                state = STATE_OF_COLUMN[column]
                t = _row(k, "aufgabe", {"nr": tasks.number(rid)})
                e.put("aufgabe", {"nr": t["nr"]}, {"status": state, "spalte": "", "erledigt": (t["erledigt"] or _now()) if state in tasks.CLOSED else None})
            for i, x in enumerate(ids, 1):
                e.put("aufgabe", {"nr": tasks.number(x)}, {"board_position": i})
        e.log(pid, "geändert", title)
    return kind == "tasks" and (column in ("done", "approved")) != (old in ("done", "approved"))


def set_task(k, project, task, strand=None, priority=None):
    """Strand and priority of a task. In a package a task always belongs to the strand of the package."""
    pid, a = project_id(k, project), tasks.get(k, task)
    if not a:
        raise k.Error("Aufgabe nicht gefunden. Bitte neu laden.")
    with k.lock, k._tx():
        e = _Edit(k)
        if strand is not None:
            if a["package_id"]:
                raise k.Error("Die Aufgabe steht in einem Arbeitspaket und gehört zu dessen Strang.")
            s = _row(k, "strand", {"id": strand}) if strand else None
            if strand and (not s or s["deleted"] or s["projekt_id"] != pid):
                raise k.Error("Strang nicht gefunden. Bitte neu laden.")
            e.put("aufgabe", {"nr": a["nr"]}, dict(_home(k, a["nr"], pid) if strand else {}, strand_id=strand or None))
        if priority is not None:
            if priority not in ("", "low", "medium", "high"):
                raise k.Error("Unbekannte Priorität.")
            e.put("aufgabe", {"nr": a["nr"]}, {"priority": priority})
        e.log(pid, "geändert", "Aufgabe geändert: " + a["text"])


def merge_strands(k, project, old, new):
    """Two names for the same strand: everything goes to the second one, in one step with one undo."""
    pid = project_id(k, project)
    a, b = (_row(k, "strand", {"id": x}) for x in (old, new))
    if not a or not b or a["deleted"] or b["deleted"] or a["id"] == b["id"] or {a["projekt_id"], b["projekt_id"]} != {pid}:
        raise k.Error("Strang nicht gefunden. Bitte neu laden.")
    with k.lock, k._tx():
        e = _Edit(k)
        strands.move(k, e, a["id"], b["id"])
        e.put("strand", {"id": a["id"]}, {"deleted": _now()})
        e.log(pid, "geändert", "Stränge zusammengelegt: %s gehört jetzt zu %s" % (a["name"], b["name"]))


def state(k, pid):
    """Where the project stands, in the last wording. Empty when it was taken away."""
    return next((r["text"] for r in _rows(k, "SELECT text FROM current_state WHERE projekt_id = ? AND deleted IS NULL ORDER BY stated_on DESC, created DESC, rowid DESC LIMIT 1", pid)), "")


def set_state(k, pid, text, day="", source=""):
    """Every new wording is kept with its day. An empty text takes the state away, the earlier ones stay in the log of the project."""
    text = str(text or "").strip()[:5000]
    if text == state(k, pid) or len(text) == 1:
        return False
    with k.lock, k._tx():
        if text:
            k.db.execute("INSERT INTO current_state (id, projekt_id, text, stated_on, source, created, changed) VALUES (?, ?, ?, ?, ?, ?, ?)",
                         (project_basics.new_id("sta"), pid, text, day or _today(), source, _now(), _now()))
        else:
            k.db.execute("UPDATE current_state SET deleted = ? WHERE projekt_id = ? AND deleted IS NULL", (_now(), pid))
    return True


def take_goal(k, pid, text):
    """The goal out of a project note, read once. No undo: taking it back here would erase it in the note as well."""
    with k.lock, k._tx():
        note_log(k, pid, "Ziel des Projekts", objective(k, pid), text)
        k.db.execute("INSERT OR IGNORE INTO project_plan (projekt_id, created) VALUES (?, ?)", (pid, _now()))
        k.db.execute("UPDATE project_plan SET objective = ?, changed = ? WHERE projekt_id = ?", (text, _now(), pid))


def objective(k, pid):
    return _line((_row(k, "project_plan", {"projekt_id": pid}) or {}).get("objective"))


def _package(k, pid, package):
    p = _row(k, "work_package", {"id": package}) if package else None
    if package and (not p or p["deleted"] or p["projekt_id"] != pid):
        raise k.Error("Arbeitspaket nicht gefunden. Bitte neu laden.")
    return p


def _home(k, nr, project):
    """The task belongs to this project from now on. The entry of the log it was a measure for stays with the project before."""
    a = _row(k, "aufgabe", {"nr": nr})
    return {} if a["projekt_id"] == project else {"projekt_id": project, "log_id": None}


def _put_task(k, e, nr, package, parent=None):
    """One task into a package. A subtask always stands in the package of its task, and there is one level only."""
    if parent:
        up = _row(k, "aufgabe", {"nr": parent})
        if not up or up["package_id"] != package or up["parent_nr"] or parent == nr:
            raise k.Error("Die übergeordnete Aufgabe gehört nicht zu diesem Arbeitspaket. Bitte neu laden.")
    pid = _row(k, "work_package", {"id": package})["projekt_id"]
    n = (k.db.execute("SELECT max(board_position) FROM aufgabe WHERE package_id = ?", (package,)).fetchone()[0] or 0) + 1
    e.put("aufgabe", {"nr": nr}, dict(_home(k, nr, pid), strand_id=None, package_id=package, board_position=n, parent_nr=parent))     # from now on the strand of the package counts
    for (x,) in k.db.execute("SELECT nr FROM aufgabe WHERE parent_nr = ? ORDER BY board_position", (nr,)).fetchall():
        n += 1
        e.put("aufgabe", {"nr": x}, dict(_home(k, x, pid), strand_id=None, package_id=package, board_position=n, parent_nr=None if parent else nr))


def link_task(k, project, task, package, parent=""):
    """Connect a task (A-12) with a package, package="" releases it. parent: task above it."""
    pid = project_id(k, project)
    a, up = tasks.get(k, task), tasks.get(k, parent) if parent else None
    if not a or (parent and not up):
        raise k.Error("Aufgabe nicht gefunden. Bitte neu laden.")
    p = _package(k, pid, package)
    with k.lock, k._tx():
        e = _Edit(k)
        if p:
            _put_task(k, e, a["nr"], package, up and up["nr"])
        else:
            for (x,) in k.db.execute("SELECT nr FROM aufgabe WHERE parent_nr = ?", (a["nr"],)).fetchall():
                e.put("aufgabe", {"nr": x}, {"parent_nr": None})       # subtasks stay in the package
            e.put("aufgabe", {"nr": a["nr"]}, {"package_id": None, "parent_nr": None})
        e.log(pid, "geändert", "Aufgabe gehört zum Paket „%s“: %s" % (p["name"], a["text"]) if p else "Aufgabe aus dem Paket gelöst: " + a["text"])


def link_meeting(k, project, meeting, package):
    """Connect an appointment of the project with a package, package="" releases it."""
    pid = project_id(k, project)
    t = _row(k, "termin", {"id": meeting})
    of = [r[0] for r in k.db.execute("SELECT projekt_id FROM meeting_project WHERE termin_id = ?", (meeting,))]
    if not t or t["geloescht"] or (package and of and pid not in of):
        raise k.Error("Termin nicht gefunden. Bitte neu laden.")
    p = _package(k, pid, package)
    with k.lock, k._tx():
        e = _Edit(k)
        e.put("package_meeting", {"termin_id": meeting}, {"package_id": package} if p else None)
        e.log(pid, "geändert", "Termin gehört zu %s: %s" % (p["name"], t["titel"]) if p else "Termin gelöst: " + t["titel"])


def change_to_package(k, project, rid):
    """A change becomes a work package, in one step with one undo. Days and price of a change stand in its change request. Returns the id of the package."""
    pid = project_id(k, project)
    x = _row(k, "log_entry", {"id": rid})
    if not x or x["deleted"] or x["projekt_id"] != pid or x["kind"] != "change":
        raise k.Error("Eintrag nicht gefunden. Bitte neu laden.")
    x = with_measures(k, [x])[0]
    with k.lock, k._tx():
        e = _Edit(k)
        name = x["text"] if len(x["text"]) <= 80 else x["text"][:80].rsplit(" ", 1)[0] + " …"
        new = _put(k, e, pid, "work_package", {"name": name, "description": x["text"] if name != x["text"] else "", "result": x["action"], "strand_id": x["strand_id"], "responsible_id": x["owner_id"]})
        e.put("log_entry", {"id": rid}, {"status": "closed"})
        e.log(pid, "angelegt", "Änderung in den Plan übernommen: " + name)
    return new


PICTURE_REST = "*"      # „Übergreifend“ in the pictures (project_picture.REST)


def assign_entry(k, project, entry, strand=None, hidden=None):
    """One entry of the picture of the project (a talk, a document …): put it into a strand, or keep it out of the presentation. "" and False take that back."""
    pid, entry = project_id(k, project), _line(entry, 400)
    if not entry:
        raise ValueError("Eintrag nicht gefunden. Bitte neu laden.")
    with k.lock, k._tx():
        e, key = _Edit(k), {"projekt_id": pid, "entry": entry}
        row = _row(k, "picture_entry", key) or {"strand_id": None, "hidden": 0}
        rest = _line(strand, 120) == PICTURE_REST
        sid = row["strand_id"] if strand is None else None if rest or not strand else next((i for i, n in strands.names(k, pid).items() if project_basics.fold_name(n) == project_basics.fold_name(_line(strand, 120))), "")
        if sid == "":
            raise k.Error("Den Strang „%s“ gibt es in diesem Projekt nicht." % _line(strand, 80))
        if strand is not None:          # "of no strand" is a choice as well, otherwise the search by words would bring the entry back
            e.put("picture_entry", dict(key, entry=PICTURE_REST + ":" + entry), {"strand_id": None, "hidden": 0} if rest else None)
        new = {"strand_id": sid, "hidden": row["hidden"] if hidden is None else int(bool(hidden))}
        e.put("picture_entry", key, new if sid or new["hidden"] else None)
        e.log(pid, "geändert", "Ansichten geändert: " + k.name_of("projekt", pid))


def picture_choice(k, project):
    pid = project_id(k, project)
    names = strands.names(k, pid)
    L, mark = _rows(k, "SELECT * FROM picture_entry WHERE projekt_id = ?", pid), PICTURE_REST + ":"
    out = {r["entry"]: {"strand": names.get(r["strand_id"], ""), "hidden": bool(r["hidden"])} for r in L if not r["entry"].startswith(mark)}
    for r in L:
        if r["entry"].startswith(mark):
            out.setdefault(r["entry"][len(mark):], {"hidden": False})["strand"] = PICTURE_REST
    return out


# ------------------------------------------------------------------ versions of the offer
def _numbers(k, but=None):
    """All offer numbers in use, of every project."""
    return [r[0] for r in k.db.execute("SELECT offer_number FROM contract WHERE deleted IS NULL AND projekt_id IS NOT ? UNION SELECT number FROM document_version WHERE kind = 'offer' AND deleted IS NULL AND projekt_id IS NOT ?", (but, but))]


def _next_version(k, pid, kind, number):
    return (k.db.execute("SELECT max(version) FROM document_version WHERE projekt_id = ? AND kind = ? AND number = ? AND deleted IS NULL", (pid, kind, number)).fetchone()[0] or 0) + 1


def add_version(k, project, kind, number, content, total=None, path=""):
    """Keep a document as it is now. The content stays the same, whatever happens to the plan. Returns the id."""
    pid = project_id(k, project)
    with k.lock, k._tx():
        e = _Edit(k)
        _ensure_plan(k, e, pid)
        n = _next_version(k, pid, kind, number)
        if kind == "offer" and content.get("version") != n:
            raise k.Error("Inzwischen gibt es schon eine neuere Version. Bitte neu laden.")
        for r in _rows(k, "SELECT id FROM document_version WHERE projekt_id = ? AND kind = ? AND number = ? AND version = ? AND deleted IS NOT NULL", pid, kind, number, n):
            # a deleted version still holds the number: it moves behind all others
            low = k.db.execute("SELECT min(version) FROM document_version WHERE projekt_id = ? AND kind = ? AND number = ?", (pid, kind, number)).fetchone()[0]
            k.db.execute("UPDATE document_version SET version = ? WHERE id = ?", (min(low, 0) - 1, r["id"]))
        rid = "doc-" + uuid.uuid4().hex[:8]
        e.put("document_version", {"id": rid}, {"projekt_id": pid, "kind": kind, "number": number, "version": n, "issued_on": content.get("date") or _today(), "valid_until": content.get("valid_until") or None,
                                                "total_cents": total, "content": json.dumps(content, ensure_ascii=False), "file_path": path})
        if kind == "offer":
            contracts.put_plan_fields(k, e, pid, {"offer_number": number})
        e.log(pid, "angelegt", "%s %s, Version %d festgehalten: %s" % (DOCUMENTS[kind], number, n, k.name_of("projekt", pid)))
    return rid


def _version(k, pid, rid):
    r = _row(k, "document_version", {"id": rid})
    if not r or r["deleted"] or r["projekt_id"] != pid:
        raise k.Error("Version nicht gefunden. Bitte neu laden.")
    return r


def version_content(k, project, rid):
    r = _version(k, project_id(k, project), rid)
    return dict(r, content=json.loads(r["content"]))


def set_version_file(k, project, rid, path):
    """Where the Word file lies. Only a hint for the button, so no entry in the log."""
    r = _version(k, project_id(k, project), rid)
    with k.lock, k._tx():
        k.db.execute("UPDATE document_version SET file_path = ? WHERE id = ?", (path, r["id"]))


def set_version_status(k, project, rid, status):
    """Sent, accepted, rejected or back to fixed. The status of the project follows in the same step, but never goes backwards. Accepted also means:
    scope and price stand in the contract as its first baseline, and its rates stay as they are. Returns the new status or ""."""
    pid = project_id(k, project)
    r, p = _version(k, pid, rid), _row(k, "projekt", {"id": pid})
    if r["kind"] != "offer" or status not in offer.STATUS:
        raise k.Error("Unbekannter Stand für diese Version.")
    phase = {"sent": "Angebot", "accepted": "Beauftragt"}.get(status)
    if not phase or p["phase"] not in ("Idee", "Gespräch", "Angebot") or p["phase"] == phase:
        phase = ""
    with k.lock, k._tx():
        e = _Edit(k)
        e.put("document_version", {"id": rid}, {"status": status})
        if status in ("sent", "accepted"):
            contracts.ensure(k, e, pid)
        if status == "accepted" and r["status"] != "accepted":
            contracts.agree(k, e, contracts.main(k, pid))
            contracts.fix_baseline(k, e, contracts.main(k, pid)["id"], "Angebot %s angenommen" % _title("document_version", r), json.loads(r["content"] or "{}").get("packages") or [])
        if phase:
            e.put("projekt", {"id": pid}, {"phase": phase, "geaendert": _now()})
        e.log(pid, "geändert", "Angebot %s: %s" % (_title("document_version", r), offer.STATUS[status]) + (", Status: " + phase if phase else ""))
    return phase


def _versions(k, v):
    """Versions for the window, newest first, and the accepted offer that counts as agreed."""
    pid, L, ok = v["project"]["id"], [], None
    for r in _rows(k, "SELECT * FROM document_version WHERE projekt_id = ? AND deleted IS NULL ORDER BY created DESC, rowid DESC", pid):
        o = json.loads(r.pop("content") or "{}")
        if r["kind"] == "offer":
            r["days"] = o["costs"]["days"]
            if r["status"] == "accepted" and not ok:
                ok = o
        L.append(r)
    return L, ok


def _same(cur, logged, table=""):
    """Is a row still as the log describes it?"""
    if not cur or not logged:
        return not cur and not logged
    skip = QUIET + (("contact_id", "client_id") if table == "contract" and not cur["parent_id"] else ())
    return all((cur.get(c) if cur.get(c) != "" else None) == (v if v != "" else None) for c, v in logged.items() if c not in skip)


def undo(k, entry):
    """Take back one entry of the log. Only if nothing has changed the same rows since."""
    import change_requests          # both build on this module
    import invoices
    if entry["aktion"] in FINAL:
        raise k.Error("Eine gestellte Rechnung lässt sich nicht zurücknehmen. Bitte stornieren.")
    before, after = json.loads(entry["vorher"])["rows"], json.loads(entry["nachher"])["rows"]
    change_requests.may_undo(k, after, before)
    now_, invoiced = {}, any(t in ("invoice", "invoice_line") for t, _, _ in before)
    over = invoices.over_agreed(k, entry["ref_id"]) if invoiced else 0
    for (t, key, b), (_, _, a) in zip(before, after):
        cur = _row(k, t, key)
        if t == "projekt":                  # only the phase belongs to this step, everything else of the project may have changed since
            if cur and cur["phase"] == a["phase"]:
                now_["projekt"] = (t, key, {"phase": b["phase"], "geaendert": _now()})
            continue
        if t == "aufgabe":                  # only what this step changed is taken back, the place on the board only while nobody moved the card
            mine = {f: v for f, v in b.items() if v != a[f] and f != "geaendert"} if b else {"geloescht": _now()}
            if cur["package_id"] and "package_id" not in mine:
                mine.pop("strand_id", None)         # went into a package since: the strand of the package counts
            into = mine.get("package_id") and "strand_id" not in mine and cur["strand_id"]      # got a strand of its own since it left the package: both together do not work
            if into or any(cur[f] != a[f] for f in mine if f not in ("board_position", "document_id")):
                raise k.Error("Seitdem hat sich die Aufgabe „%s“ wieder geändert. Nimm zuerst die späteren Änderungen zurück." % _line(tasks.get(k, cur["nr"])["text"], 80))
            now_[t + json.dumps(key)] = (t, key, {f: v for f, v in mine.items() if cur[f] == a[f]})
            continue
        if t == "project_plan" and b is None and cur:      # the frame of the plan stays, only what this step filled in goes
            mine = {c: v for c, v in a.items() if c not in key and c not in QUIET and c != "created" and v not in (None, "")}
            if any(cur[c] != v for c, v in mine.items()):
                raise k.Error("Seitdem hat sich der Projektplan an dieser Stelle wieder geändert. Nimm zuerst die späteren Änderungen zurück.")
            if mine:
                now_[t] = (t, key, {c: "" if isinstance(v, str) and not c.endswith("_id") else None for c, v in mine.items()})
            continue
        if not _same(cur, a, t):
            if t == "team_member" and entry["text"].split(":")[0] not in ("Team geändert", "Neu im Team"):
                continue                # joined on the way and got a role meanwhile: the person stays in the project
            raise k.Error("Seitdem hat sich der Projektplan an dieser Stelle wieder geändert. Nimm zuerst die späteren Änderungen zurück.")
        if t == "work_package" and b is None and _booked(k, cur["id"]):
            raise k.Error("Auf „%s“ ist inzwischen Aufwand gebucht. Das Paket bleibt deshalb bestehen." % cur["name"])
        if b is None and t in ("work_package", "contract") and k.db.execute("SELECT 1 FROM %s WHERE parent_id = ? AND deleted IS NULL" % t, (cur["id"],)).fetchone():
            raise k.Error("Zu „%s“ gehören inzwischen weitere Einträge. Nimm zuerst diese zurück." % cur["name"])
        if (b is None or b.get("deleted")) and cur and t in ("contract", "work_package", "milestone"):
            _needed_by_others(k, t, cur)
        now_[t + json.dumps(key, sort_keys=True)] = (t, key, b)
    with k._tx():
        e = _Edit(k)
        e.agreed = True
        back = {x[1].get("id") for x in now_.values() if x[2] and not x[2].get("deleted")}
        long = _day_lengths(k, entry["ref_id"])
        for t, key, b in sorted(now_.values(), key=lambda x: (x[2] is None, 0 if x[0] in PREFIX else (2 if x[2] is None else 1) if x[0] == "baseline" else (1 if x[2] is None else 2))):    # records first, then their links; the frame of a baseline before its packages, and removed after them
            cur = _row(k, t, key)
            if b is None:
                e.put(t, key, {"deleted": _now()} if cur and "deleted" in cur else None)
                if cur and "deleted" in cur:
                    _release(k, e, t, key["id"])
            else:
                b = b if b.get("deleted") or t == "projekt" else _still_there(k, t, dict(key, **b), back, cur)
                if b is None:
                    e.put(t, key, None)
                    continue
                e.put(t, key, {c: v for c, v in b.items() if c not in key and c not in QUIET})
                if b.get("deleted") and cur and not cur["deleted"]:
                    _release(k, e, t, key["id"])
        _lowest_level(k, [b.get("package_id" if t == "time_entry" else "parent_id") for t, _, b in now_.values() if b and not b.get("deleted") and t in ("time_entry", "work_package")])
        if any(x[0] in ("contract", "time_entry", "work_package") for x in now_.values()):
            _same_day_length(k, entry["ref_id"], long)
        if any(x[0] in ("invoice", "invoice_line", "time_entry") for x in now_.values()):
            invoices.no_double(k)
        if invoiced and invoices.over_agreed(k, entry["ref_id"]) > over:
            raise k.Error("Zahlungen und Pakete ergäben zusammen mehr als vereinbart. Die Leistung steht inzwischen in einer anderen Rechnung.")
        k.db.execute("UPDATE protokoll SET zurueck = ? WHERE nr = ?", (_now(), entry["nr"]))
        e.log(entry["ref_id"], "zurückgenommen", "Zurückgenommen: " + entry["text"])


# ------------------------------------------------------------------ people: merge and check
def move_person(k, old, new):
    """Two contacts are the same person: everything in the plans goes to "new". Returns what is needed to take it back."""
    e = _Edit(k)
    for t, cols in PERSON_COLUMNS.items():
        for c in cols:
            for r in _rows(k, "SELECT * FROM %s WHERE %s = ?" % (t, c), old):
                e.put(t, _key(t, r), {c: new})
    for r in _rows(k, "SELECT * FROM package_member WHERE person_id = ?", old):          # the team of the projects moves in kern.py
        e.put("package_member", {"package_id": r["package_id"], "person_id": new}, {})
        e.put("package_member", {"package_id": r["package_id"], "person_id": old}, None)
    return [[t, key, b, a] for t, key, b, a in e.rows]


def move_person_back(k, rows, old, new):
    e = _Edit(k)
    for t, key, b, a in reversed(rows):
        cur = _row(k, t, key)
        if t in PERSON_COLUMNS:
            back = {c: old for c in PERSON_COLUMNS[t] if cur and b and b[c] == old and cur[c] == new}
            if back:
                e.put(t, key, back)
        elif b is None:
            e.put(t, key, None)
        elif cur is None:
            e.put(t, key, {c: v for c, v in b.items() if c not in key})


def move_client(k, gone, stays):
    """An organisation was merged into another one: see contracts.move_client."""
    return contracts.move_client(k, _Edit(k), gone, stays)


def move_client_back(k, moved):
    contracts.move_client_back(k, _Edit(k), moved)


def packages_of(k, person):
    return [r["name"] for r in _rows(k, "SELECT w.name FROM work_package w JOIN projekt p ON p.id = w.projekt_id WHERE w.responsible_id = ? AND w.deleted IS NULL "
                                     "AND p.geloescht IS NULL AND w.status IN %s ORDER BY w.name" % OPEN_SQL, person)]


def booked_in(k, person):
    """Projects with time booked on this person."""
    return [r["name"] for r in _rows(k, "SELECT DISTINCT p.name FROM time_entry t JOIN work_package w ON w.id = t.package_id JOIN projekt p ON p.id = w.projekt_id "
                                     "WHERE t.person_id = ? AND t.deleted IS NULL AND p.geloescht IS NULL ORDER BY p.name", person)]


def problems(k):
    """Findings for the check of the database: links the database itself cannot forbid."""
    return [{"art": "leer", "text": "Arbeitspaket %s (%s): Die verantwortliche Person ist gelöscht" % (r["name"], r["projekt"]), "id": r["projekt_id"]}
            for r in _rows(k, "SELECT w.name, w.projekt_id, p.name AS projekt FROM work_package w JOIN projekt p ON p.id = w.projekt_id JOIN person x ON x.id = w.responsible_id "
                           "WHERE w.deleted IS NULL AND p.geloescht IS NULL AND x.geloescht IS NOT NULL ORDER BY p.name, w.position")]


# ------------------------------------------------------------------ suggestions (spoken text, documents from the inbox)
def _show(f, v):
    """A value the way people read it."""
    if f.endswith("_cents"):
        return offer.money(v)
    if "date" in (TABLES["project_plan"].get(f), TABLES["contract"].get(f)) and v:
        return _day(v)
    return CHOICES.get(v) or (_num(v) if isinstance(v, (int, float)) else str(v))


def _measure_text(i):
    """An indicator for people. Only what is known: a missing number stays missing."""
    L = ["Messgröße: " + i["name"]] if i.get("name") else []
    L += ["%s %s" % (t, " ".join(x for x in (_num(i[f]), i.get("unit")) if x)) for f, t in (("baseline", "Ausgangswert"), ("target", "Zielwert")) if i.get(f) is not None]
    return " · ".join(L + ["%s: %s" % (t, i[f]) for f, t in (("source", "Quelle"), ("rhythm", "Rhythmus")) if i.get(f)])


def _new_measure(k, goal, given):
    """What the AI found for the indicator of a goal that exists. Values somebody entered stay, only empty fields are filled."""
    now = next(iter(_rows(k, "SELECT * FROM indicator WHERE goal_id = ? AND deleted IS NULL ORDER BY created, rowid LIMIT 1", goal["id"])), None) or {}
    given = given or {}
    if now.get("name") and given.get("name") and _line(given["name"]).casefold() != now["name"].casefold():
        return {}               # another indicator than the one that is agreed
    out = {f: v for f, v in given.items() if v not in (None, "") and now.get(f) in (None, "")}
    return dict(out, name=out.get("name") or now.get("name") or "") if out else {}


def _suggestion_text(table, d):
    if table == "log_entry":
        extra = [d.get("recorded_on") and "vom " + _day(d["recorded_on"]), d.get("owner_id") and "zuständig " + d["owner_id"], d.get("due_on") and "bis " + _day(d["due_on"]), d.get("action")]
        return " · ".join([LOG_KINDS[d["kind"]] + ": " + d["text"]] + [x for x in extra if x])
    if table == "measurement":
        return " · ".join(x for x in (d["name"], (_num(d["value"]) + " " + d["unit"]).strip(), _day(d["measured_on"]), d["note"]) if x)
    if table == "evaluation":
        return " · ".join("%s: %s" % (FIELD_LABELS[f], x) for f, x in d.items())
    if table == "team_member":
        return " · ".join([d["person_id"]] + ["%s: %s" % (FIELD_LABELS[f], SIDES.get(d[f], d[f])) for f in ("role", "side") if d.get(f)])
    if table == "current_state":
        return "%s · Stand vom %s" % (d["text"], _day(d["stated_on"]))
    if table == "strand":
        return " · ".join([d["name"]] + ["%s: %s" % (FIELD_LABELS[f], STRAND_WORDS.get(d[f], d[f])) for f in ("role", "status", "note") if d.get(f)])
    if table in ("project_plan", "contract"):
        return " · ".join("%s: %s" % (FIELD_LABELS.get(f, f), _show(f, v)) for f, v in d.items())
    if table == "time_entry":
        return " · ".join(x for x in (d["package"], _day(d["worked_on"]), d.get("length") or offer.days(d["days"]), d["activity"], d["person_id"]) if x)
    if table == "aufgabe":
        extra = [d["package"] and "Paket: " + d["package"], d.get("strand") and "Strang: " + d["strand"], d.get("person") and "macht: " + d["person"], d["due"] and "bis " + _day(d["due"]),
                 d["subtasks"] and "Unteraufgaben: " + ", ".join(d["subtasks"]), d.get("nr") and "vorhandene Aufgabe"]
        return " · ".join([d["text"]] + [x for x in extra if x])
    extra = [d.get("result") and "Ergebnis: " + d["result"], d.get("strand") and "Strang: " + d["strand"], d.get("responsible_id") and "verantwortlich " + d["responsible_id"], d.get("planned_days") and "%s Personentage" % _num(d["planned_days"]),
             d.get("expenses_cents") and "Sachkosten " + offer.money(d["expenses_cents"]), d.get("optional") and "optional",
             d.get("starts_on") and d.get("ends_on") and "%s bis %s" % (_day(d["starts_on"]), _day(d["ends_on"])), d.get("due_on") and "bis " + _day(d["due_on"])]
    i = d.get("indicator") or {}
    if i.get("name"):
        extra.append(_measure_text(i))
    return " · ".join([_title(table, d)] + [x for x in extra if x])


def _differences(k, table, row, d):
    """Which values of d are new for an existing record? Returns {field: value} and the text for people."""
    out, text = {}, []
    for f, v in d.items():
        kind = TABLES[table].get(f, "")
        if f in ("name", "text", "after", "indicator", "recorded_on") or not kind and f != "strand":
            continue
        if kind == "person":
            old = k.name_of("person", row[f])
        elif f == "strand":             # the name the package gets its strand by
            old = strands.names(k, row["projekt_id"]).get(row["strand_id"], "")
            if project_basics.fold_name(old) == project_basics.fold_name(v):
                continue
        elif kind.startswith("ref:"):
            old = (_row(k, kind[4:], {"id": row[f]}) or {}).get("name") or ""
        else:
            old = row[f]
        if (old or "") == (v or "") or str(old or "").casefold() == str(v).casefold():
            continue
        out[f] = v
        show = lambda x: (STRAND_WORDS.get(x) if table == "strand" else None) or LOG_KINDS.get(x) or RATING.get(x) or {"closed": "erledigt"}.get(x) or STATUS.get(x) or LEVELS.get(x) or (("nein", "ja")[bool(x)] if kind == "bool" else offer.money(x) if f.endswith("_cents") else "") or (_day(x) if kind == "date" else _num(x) if kind == "num" else str(x))
        text.append("%s: %s%s" % (FIELD_LABELS.get("strand_id" if f == "strand" else f, LABELS.get(kind[4:], f)), _line(show(v), 200), " (bisher %s)" % _line(show(old), 80) if old not in (None, "") else ""))
    return out, " · ".join(text)


def _same_task(text, L):
    """The task of L that says the same: the same words, or all words of the shorter one when little is missing. One different word makes it another task."""
    a = set(fold(text).split())
    for t in L:
        b = set(fold(t["text"]).split())
        if a == b or (a <= b or b <= a) and min(len(a), len(b)) >= 3 and len(a & b) / len(a | b) >= .7:
            return t
    return None


def _proposed_tasks(k, L, have, package="", me=()):
    """Tasks from the answer of the AI: a text or {"text", "due", "subtasks", "person", "strand"}. Tasks the project already has fall away. One that stands in
    no package yet is named with its number, to put it into this one.
    have: tasks of the project, with "loose" for those. It grows, so that nothing is named twice. me: names of the user, who does a task when nobody is named."""
    out = []
    for x in (L if isinstance(L, list) else [])[:40]:
        x = x if isinstance(x, dict) else {"text": x}
        text = _line(x.get("text"), 300) if isinstance(x.get("text"), str) else ""
        if len(text) < 2 or not fold(text):
            continue
        old = _same_task(text, have)
        if old and not (package and old.get("loose")):
            continue
        d = {"text": old["text"] if old else text, "due": "", "subtasks": [], "package": package}
        try:
            d["due"] = dt.date.fromisoformat(str(x.get("due") or "")).isoformat()
        except ValueError:
            pass
        if old:
            old["loose"] = False
            d.update(nr=old["nr"], due=old["frist"] or d["due"])
        else:
            have.append({"text": text})
        for y in (x.get("subtasks") if isinstance(x.get("subtasks"), list) else [])[:20]:
            y = _line(y.get("text") if isinstance(y, dict) else y, 300) if isinstance(y, (str, dict)) else ""
            if len(y) > 1 and fold(y) and not _same_task(y, have):
                have.append({"text": y})
                d["subtasks"].append(y)
        if not old and not package and isinstance(x.get("strand"), str) and len(_line(x["strand"])) > 1:         # in a package its strand counts
            d["strand"] = _line(x["strand"], 120)
        who = k.find(_line(x["person"], 200), "person")[1] if not old and isinstance(x.get("person"), str) and _line(x["person"]) else None
        if who and who["name"] not in me:
            d["person"] = who["name"]
        out.append(dict(d, origin=x.get("origin")))
    return out


CONTRACT_FIELDS = ("ordered_on", "starts_on", "ends_on", "funding_code", "contact_id", "note")          # what the AI may suggest for the main contract


def _proposed_contract(k, pid, given):
    """Dates, funding code and contact of the main contract, one suggestion per field. What is entered already falls away."""
    now, out = dict(contracts.main(k, pid) or {}), {}
    now["contact_id"] = (_row(k, "project_plan", {"projekt_id": pid}) or {}).get("contact_id")
    for f in CONTRACT_FIELDS if isinstance(given, dict) else ():
        try:
            v = _check(k, pid, "contract", {f: given[f]})[f] if given.get(f) else None
        except k.Error:
            continue                    # unreadable date, unknown person
        if v and v != now.get(f):
            out[f] = k.name_of("person", v) if f == "contact_id" else v
    start, end = out.get("starts_on") or now.get("starts_on"), out.get("ends_on") or now.get("ends_on")
    if start and end and end < start:
        out.pop("starts_on", None), out.pop("ends_on", None)
    return [{f: v} for f, v in out.items()]


def _proposed_people(k, pid, L):
    """People the AI found in the material. Only contacts that exist. Whoever is in the project already only gets what is still empty there."""
    out, have = [], {}
    for x in k.beteiligte(pid):
        have[x] = _row(k, "team_member", {"projekt_id": pid, "person_id": x})
    for x in (L if isinstance(L, list) else [])[:40]:
        try:
            person = _check(k, pid, "team_member", {"person_id": x.get("name")})["person_id"] if isinstance(x, dict) and x.get("name") else None
        except k.Error:
            continue
        if person and (person not in have or have[person]):
            now = have.get(person) or {"role": "", "side": None}
            have[person] = None             # named twice in the same answer: once is enough
            d = {"person_id": k.name_of("person", person), "role": _line(x.get("role"), 120) if isinstance(x.get("role"), str) else "", "side": x["side"] if x.get("side") in SIDES else "", "origin": x.get("origin")}
            d = {f: v for f, v in d.items() if v and (f == "person_id" or not now.get(f))}
            if "role" in d or "side" in d or not now.get("person_id"):
                out.append(d)
    return out


PROPOSED = ("background", "objective", "out_of_scope", "client_input", "assumptions", "day_rate_cents", "expenses_cents", "cap_cents", "vat_percent", "billing_type", "contract_type", "order_number",
            "offer_number", "offer_valid_until", "client_budget_cents")      # what the AI may suggest for the order itself


def _proposed_time(k, pid, L):
    """Worked days from the answer of the AI, checked. Entries that exist already fall away."""
    out = []
    for x in (L if isinstance(L, list) else [])[:60]:
        if not isinstance(x, dict) or not _line(x.get("package")):
            continue
        d = {"package": _line(x["package"], 200), "person_id": "", "worked_on": _today(), "days": None, "activity": _line(x.get("activity"), 300) if isinstance(x.get("activity"), str) else ""}
        for f, g in (("person_id", "person"), ("worked_on", "date"), ("days", "days")):
            try:
                v = _check(k, pid, "time_entry", {f: x.get(g)})[f]
                d[f] = (k.name_of("person", v) if f == "person_id" else v) or d[f]
            except k.Error:
                pass
        day = (contracts.main(k, pid) or {}).get("minutes_per_day") or project_basics.MINUTES_PER_DAY
        if x.get("from") and x.get("to"):
            d.update(start=str(x["from"])[:5], end=str(x["to"])[:5])
        elif isinstance(x.get("minutes"), (int, float)) and not isinstance(x["minutes"], bool) and 1 <= x["minutes"] <= 1440:
            d["minutes"] = int(x["minutes"])
        if (d.get("start") or d.get("minutes")) and d["worked_on"] <= _today():
            try:                    # the same rules as in the form: rounding of the contract, readable times
                v = time_booking.values(k, "", {f: d[f] for f in ("worked_on", "minutes", "start", "end") if d.get(f)})[0]
                d["days"], day = project_basics.days_of(v["minutes"], day), v["minutes"] / project_basics.days_of(v["minutes"], day)
                d["length"] = time_booking.hours(v["minutes"])
            except k.Error:
                continue
        if not d["days"] or d["worked_on"] > _today():
            continue
        same = _rows(k, "SELECT t.*, w.name FROM time_entry t JOIN work_package w ON w.id = t.package_id WHERE w.projekt_id = ? AND t.deleted IS NULL AND t.worked_on = ? AND abs(t.minutes - ?) < 8", pid, d["worked_on"], d["days"] * day)
        if any(r["name"].casefold() == d["package"].casefold() and k.name_of("person", r["person_id"]) == d["person_id"] for r in same):
            continue
        out.append(d)
    return out


def _proposed_values(k, pid, L):
    """Measured values from the answer of the AI. They need a goal with an indicator that exists; a value that is already there falls away."""
    out = []
    I = _rows(k, "SELECT i.*, g.text AS goal FROM indicator i JOIN goal g ON g.id = i.goal_id WHERE g.projekt_id = ? AND g.deleted IS NULL AND i.deleted IS NULL", pid)
    for x in (L if isinstance(L, list) else [])[:40]:
        if not isinstance(x, dict):
            continue
        names = {_line(x.get(f)).casefold() for f in ("goal", "indicator") if isinstance(x.get(f), str)} - {""}
        i = next((i for i in I if names & {i["name"].casefold(), i["goal"].casefold()}), None)
        try:
            v = _check(k, pid, "measurement", {"value": x.get("value"), "measured_on": x.get("date"), "note": x.get("note") if isinstance(x.get("note"), str) else ""})
        except k.Error:
            continue
        v["measured_on"] = v["measured_on"] or _today()
        if not i or v["value"] is None or v["measured_on"] > _today():
            continue
        if not _rows(k, "SELECT 1 FROM measurement WHERE indicator_id = ? AND measured_on = ? AND value = ? AND deleted IS NULL", i["id"], v["measured_on"], v["value"]):
            out.append(dict(v, indicator_id=i["id"], name=i["name"] or i["goal"], unit=i["unit"]))
    return out


def _latest_evaluation(k, pid):
    """The evaluation of the whole project. Interim reports have answers of their own."""
    return next(iter(_rows(k, "SELECT * FROM evaluation WHERE projekt_id = ? AND deleted IS NULL AND kind <> 'interim' ORDER BY evaluated_on DESC, created DESC LIMIT 1", pid)), None)


def source_moved(k, old, new):
    """A file or folder lies somewhere else now: suggestions read from it name the new place. Called by kern.moved, inside its transaction."""
    k.db.execute("UPDATE suggestion SET source_path = ? || substr(source_path, ?) WHERE source_path = ? OR substr(source_path, 1, ?) = ?", (new, len(old) + 1, old, len(old) + 1, old + "/"))


def _store(k, pid, table, target, payload, text, source, place):
    rid = "sug-" + uuid.uuid4().hex[:8]
    k.db.execute("INSERT INTO suggestion (id, projekt_id, target_table, target_id, payload, text, source_path, source_place, created, changed) VALUES (?,?,?,?,?,?,?,?,?,?)",
                 (rid, pid, table, target, json.dumps(payload, ensure_ascii=False), text, source, place, _now(), _now()))
    return rid


def _proposed_state(k, pid, given, fill):
    """Where the project stands. Only when it is newer than what is entered: a run over old notes never goes back behind what people wrote."""
    given = given if isinstance(given, dict) else {"text": given}
    text = str(given.get("text") or "").strip()[:4000]
    try:
        day = min(dt.date.fromisoformat(str(given.get("date") or "")[:10]).isoformat(), _today())
    except ValueError:
        day = ""
    last = next(iter(_rows(k, "SELECT text, stated_on FROM current_state WHERE projekt_id = ? AND deleted IS NULL ORDER BY stated_on DESC, created DESC, rowid DESC LIMIT 1", pid)), None)
    if not day and not (fill and last):         # a run over old notes that names no day says nothing about today
        day = _today()
    if len(text) < 6 or last and (fold(last["text"]) == fold(text) or day < last["stated_on"] or fill and day == last["stated_on"]):
        return []
    return [{"text": text, "stated_on": day}]


CHECKED = ("aufgabe", "time_entry", "measurement", "evaluation", "contract", "team_member", "current_state")        # suggestions that are complete when suggest() gets to them


def suggest(k, project, proposal, source="", place="", origins=(), me=(), fill=False):
    """Store the answer of the AI as suggestions. Nothing changes in the plan until somebody accepts them.
    An entry with the name of an existing one becomes a suggestion to change it, with the old value next to the new one.
    proposal: {"plan": {…}, "milestones": […], "packages": […], "goals": […]}. Unusable parts are left out.
    origins: titles of the sources an entry may name. me: names of the user. fill: the AI went over what already exists, so a „no“ from before still counts."""
    pid = project_id(k, project)
    titles, out = {_line(x).casefold(): _line(x) for x in origins}, []
    short = [(re.sub(r"^\d{4}-\d{2}-\d{2}[,:]?\s*", "", x), titles[x]) for x in titles]          # the AI may leave out the day in front of the title
    for x, title in short:
        if [y for y, _ in short].count(x) == 1:
            titles.setdefault(x, title)
    where = lambda x: " · ".join(y for y in (place, titles.get(_line(x.pop("origin", "")).casefold())) if y)
    known = {t: {_title(t, r).casefold(): r for r in _rows(k, "SELECT * FROM %s WHERE projekt_id = ? AND deleted IS NULL" % t, pid)} for t in ("milestone", "work_package", "goal", "log_entry", "strand")}
    asked = _rows(k, "SELECT target_table, target_id, status, payload, text FROM suggestion WHERE projekt_id = ? AND status IN ('open', 'rejected') AND deleted IS NULL AND NOT %s" % tasks.ABOUT_EXISTING, pid)
    asked = [r for r in asked if r["status"] == "open" or fill]
    waiting = {(r["target_table"], r["text"]) for r in asked}
    refused = set()                 # packages nobody wanted: what the AI puts into them stands on its own
    for r in asked if fill else ():
        name = _title(r["target_table"], json.loads(r["payload"])).casefold()
        if r["target_table"] in known and not r["target_id"] and name not in known[r["target_table"]]:
            known[r["target_table"]][name] = None
            if r["target_table"] == "work_package" and r["status"] == "rejected":
                refused.add(name)
    items = [("project_plan", {f: v}) for f, v in (proposal.get("plan") or {}).items() if f in PROPOSED and _line(v)] \
        if isinstance(proposal.get("plan"), dict) else []
    items += [("contract", x) for x in _proposed_contract(k, pid, proposal.get("contract"))] + [("team_member", x) for x in _proposed_people(k, pid, proposal.get("people"))]
    for t, name in (("strand", "strands"), ("milestone", "milestones"), ("work_package", "packages"), ("goal", "goals"), ("log_entry", "log")):
        items += [(t, x) for x in (proposal.get(name) if isinstance(proposal.get(name), list) else [])[:40] if isinstance(x, dict)]
    have = [dict(r, loose=r["package_id"] is None and r["log_id"] is None and r["status"] in tasks.OPEN)
            for r in _rows(k, "SELECT nr, text, frist, status, package_id, log_id FROM aufgabe WHERE projekt_id = ? AND geloescht IS NULL AND status <> 'entfallen' ORDER BY nr", pid)]
    named = [dict(json.loads(r["payload"]), nr=None) for r in asked if r["target_table"] == "aufgabe"]          # these wait already
    for d in named:
        old = _same_task(d["text"], have)
        if old:
            old["loose"] = False
    have += [{"text": x} for d in named for x in [d["text"]] + d["subtasks"]]
    for t, p in list(items):
        if t == "work_package" and _line(p.get("name")):
            name = _line(p["name"], 200)
            items += [("aufgabe", x) for x in _proposed_tasks(k, p.get("tasks"), have, "" if name.casefold() in refused else name, me)]
    items += [("aufgabe", x) for x in _proposed_tasks(k, proposal.get("tasks"), have, "", me)]
    items += [("time_entry", x) for x in _proposed_time(k, pid, proposal.get("time"))] + [("measurement", x) for x in _proposed_values(k, pid, proposal.get("values"))]
    given, last = proposal.get("evaluation"), _latest_evaluation(k, pid) or {}
    items += [("evaluation", {f: str(given[f]).strip()[:5000]}) for f in ANSWERS if isinstance(given.get(f), str) and given[f].strip() and given[f].strip() != last.get(f)] if isinstance(given, dict) else []
    items += [("current_state", x) for x in _proposed_state(k, pid, proposal.get("state"), fill)]
    if fill:                        # going over what exists: a strand that has ended is no strand to start, and an open question that is a task already stands there
        over = {_line(x.get("name")).casefold() for t, x in items if t == "strand" and x.get("status") == "done"} - set(known["strand"])
        items = [(t, {f: v for f, v in x.items() if f != "strand" or _line(v).casefold() not in over} if t in ("work_package", "aufgabe") else x) for t, x in items
                 if not (t == "strand" and _line(x.get("name")).casefold() in over)
                 and not (t == "log_entry" and x.get("kind") in ("question", "decision") and x.get("status") != "closed" and _same_task(_line(x.get("text")), have))]
    with k.lock, k._tx():
        now_ = contracts.overlay(k, pid, _row(k, "project_plan", {"projekt_id": pid}))
        for t, x in items:
            origin = where(x)
            if t in CHECKED:
                text = _suggestion_text(t, x) + (" (ersetzt die bisherige Antwort)" if t == "evaluation" and last.get(next(iter(x))) else "")
                if (t, text) not in waiting:
                    out.append(_store(k, pid, t, None, x, text, source, origin))
                continue
            d = {}
            for f in TABLES[t]:
                if x.get(f) in (None, "") or f in ("position", "original_due_on", "approved_on", "approved_by_id", "accepted_by_id", "accepted_on", "reached_on", "ended_on", "shown"):
                    continue
                if TABLES[t][f].startswith("ref:"):
                    d[f] = _line(x[f], 200)
                    continue
                if f == "status" and x[f] not in {"log_entry": ("open", "active", "closed"), "strand": ("active", "waiting", "paused", "done")}.get(t, ("open", "active", "waiting", "done")):
                    continue
                try:
                    v = _check(k, pid, t, {f: x[f]})[f]
                    d[f] = k.name_of("person", v) if TABLES[t][f] == "person" else v
                except k.Error:
                    continue                # unreadable date, unknown person: the rest of the entry still helps
            if t == "goal" and isinstance(x.get("indicator"), dict):
                i = {}
                for f in ("name", "unit", "baseline", "target", "source", "rhythm"):
                    try:
                        i.update({f: _check(k, pid, "indicator", {f: x["indicator"][f]})[f]} if x["indicator"].get(f) not in (None, "") else {})
                    except k.Error:
                        pass
                if i:
                    d["indicator"] = i
            if t == "work_package" and isinstance(x.get("strand"), str) and len(_line(x["strand"])) > 1:
                d["strand"] = _line(x["strand"], 120)
            if (d.get("recorded_on") or "") > _today():
                d.pop("recorded_on")
            if t == "work_package" and isinstance(x.get("after"), list):
                d["after"] = [_line(n, 200) for n in x["after"][:10] if _line(n)]
            if d.get("starts_on") and d.get("ends_on") and d["ends_on"] < d["starts_on"]:
                d.pop("starts_on"), d.pop("ends_on")
            if t == "log_entry" and "kind" not in d:
                continue
            title, target = "" if t == "project_plan" else _title(t, d), None
            if t != "project_plan" and title.casefold() in known[t]:
                target = known[t][title.casefold()]
                ind = _new_measure(k, target, d.get("indicator")) if target and t == "goal" else {}
                d, text = _differences(k, t, target, d) if target else ({}, "")
                if ind:
                    d, text = dict(d, indicator=ind), " · ".join(x for x in (text, _measure_text(ind)) if x)
                if not d:
                    continue
            elif t == "project_plan":
                f, v = next(iter(d.items()), ("", ""))
                if not f or now_.get(f) == v:
                    continue
            elif len(title) < 2 or title == LABELS[t]:
                continue
            text = ("%s · %s" if t == "goal" else "%s ändern · %s") % (title, text) if target else _suggestion_text(t, d)
            if fill and t == "log_entry" and not target and not d.get("recorded_on") and d["kind"] in ("decision", "frame") and d.get("status") != "open":
                text += " · ohne Datum in der Quelle, eingetragen wird der Tag der Übernahme"
            if (t, text) in waiting:
                continue
            if t in known and not target:
                known[t][title.casefold()] = None       # named twice in the same answer: once is enough
            out.append(_store(k, pid, t, target and target["id"], d, text, source, origin))
    return out


def _touches_agreed(k, pid, r):
    """Would this suggestion change what the client agreed to?"""
    c, d = contracts.main(k, pid), json.loads(r["payload"])
    if not contracts.locked(k, c):
        return False
    if r["target_table"] == "project_plan":
        rate = contracts.day_rate(k, c["id"])
        return "day_rate_cents" in d and (d["day_rate_cents"] or 0) != (rate["cents"] if rate else 0)
    if r["target_table"] != "work_package":
        return False
    old = _row(k, "work_package", {"id": r["target_id"]}) if r["target_id"] else None
    return any(f in d and (d[f] or None) != (old[f] or None) for f in AGREED) if old else d.get("billing") != "none"


def _loose_task(k, pid, nr):
    """An open task of the project that stands in no package, None when it is not one any more."""
    t = _row(k, "aufgabe", {"nr": nr})
    return t if t and not t["geloescht"] and t["projekt_id"] == pid and not t["package_id"] and t["status"] in tasks.OPEN else None


def _accept_task(k, e, pid, d):
    """A suggested task with its subtasks. d["nr"]: the task exists already and only goes into the package, unless it was finished, deleted or moved since."""
    home = next((x["id"] for x in _rows(k, "SELECT id, name FROM work_package WHERE projekt_id = ? AND deleted IS NULL", pid) if d["package"] and x["name"].casefold() == d["package"].casefold()), None)
    if d["package"] and not home:
        raise k.Error("Zuerst das Arbeitspaket „%s“ übernehmen, dann die Aufgaben dazu." % _line(d["package"], 80))
    old = _loose_task(k, pid, d["nr"]) if d.get("nr") else None
    if d.get("nr") and not old:
        raise k.Error("Die Aufgabe „%s“ ist inzwischen erledigt oder anders zugeordnet. Bitte den Vorschlag verwerfen." % _line(d["text"], 80))
    nrs = ([d["nr"]] if old else []) + tasks.new_numbers(k, len(d["subtasks"]) + (not old))
    who = k.find(d["person"], "person")[1] if d.get("person") else None
    for nr, text in zip(nrs, [d["text"]] + d["subtasks"]):
        top = nr == nrs[0]
        if top and old:
            e.put("aufgabe", {"nr": nr}, {"frist": old["frist"] or d["due"]})
        else:
            e.put("aufgabe", {"nr": nr}, {"text": text, "projekt_id": pid, "frist": d["due"] if top else "", "status": tasks.open_state(k, [who["id"]] if top and who else []), "erstellt": _now()})
        if home:
            _put_task(k, e, nr, home, None if top else nrs[0])
        elif top and d.get("strand"):
            e.put("aufgabe", {"nr": nr}, {"strand_id": strands.by_name(k, e, pid, d["strand"])})
    if who:
        e.put("task_person", {"aufgabe_nr": nrs[0], "person_id": who["id"], "role": "does"}, {})
    return nrs[0]


EDITABLE = {"goal": ("text", "level", "target_group", "due_on"), "measurement": ("value", "measured_on", "note")}         # what can be changed in a suggestion before it is accepted
MEASURED = ("name", "unit", "baseline", "target", "source", "rhythm")


def _changed(k, pid, r, data):
    """A suggestion with what the person changed in it first. Values are checked like any other input."""
    t, d = r["target_table"], json.loads(r["payload"])
    if t not in EDITABLE:
        raise k.Error("Dieser Vorschlag lässt sich nach dem Übernehmen ändern.")
    new = {f: data[f] for f in EDITABLE[t] if f in data}
    if t == "measurement" and str(new.get("value", "0")).strip() == "":
        raise k.Error("Bitte einen Messwert eintragen.")
    if t == "goal" and "text" in new and not _line(new["text"]):
        raise k.Error("Bitte ein Ziel eintragen.")
    d.update(_check(k, pid, t, new))
    if t == "measurement" and (d["measured_on"] or "") > _today():
        raise k.Error("Ein Messwert kann nicht in der Zukunft liegen.")
    given = data.get("indicator")
    if t == "goal" and isinstance(given, dict):
        i = {f: v for f, v in _check(k, pid, "indicator", {f: given[f] for f in MEASURED if f in given}).items() if v not in (None, "")}
        d.pop("indicator", None)
        if i:
            d["indicator"] = i
    return dict(r, payload=json.dumps(d, ensure_ascii=False))


def accept(k, project, ids, data=None):
    """Take over suggestions in one step (one entry in the log, one undo): milestones first, so that packages find them.
    data: what the person changed in a single suggestion before."""
    pid = project_id(k, project)
    rows = [r for r in (_row(k, "suggestion", {"id": x}) for x in ids) if r and r["projekt_id"] == pid and r["status"] == "open" and not r["deleted"]]
    if not rows:
        raise k.Error("Diese Vorschläge gibt es nicht mehr. Bitte neu laden.")
    if data and len(rows) == 1:
        rows = [_changed(k, pid, rows[0], data)]
    if len(rows) > 1:                # what is agreed with the client stays a suggestion and does not hold up the rest
        rows = [r for r in rows if not _touches_agreed(k, pid, r)] or rows[:1]
    rank = {t: i for i, t in enumerate(("project_plan", "contract", "team_member", "strand", "milestone", "goal", "work_package", "aufgabe", "time_entry", "log_entry", "measurement", "evaluation", "current_state"))}
    created = {}
    with k.lock, k._tx():
        e, after = _Edit(k), []
        for r in sorted(rows, key=lambda r: rank.get(r["target_table"], 9)):
            t, d = r["target_table"], json.loads(r["payload"])
            if t == "current_state":
                rid = project_basics.new_id("sta")
                e.put(t, {"id": rid}, {"projekt_id": pid, "text": d["text"], "stated_on": d["stated_on"], "source": "suggestion"})
                e.put("suggestion", {"id": r["id"]}, {"status": "accepted", "target_id": rid})
                continue
            if t == "team_member":
                if not k.find(d["person_id"], "person")[1]:
                    raise k.Error("„%s“: Den Kontakt gibt es nicht mehr. Bitte den Vorschlag verwerfen." % _line(d["person_id"], 80))
                now = _row(k, t, {"projekt_id": pid, "person_id": k.find(d["person_id"], "person")[1]["id"]}) or {}
                d = {f: v for f, v in d.items() if f == "person_id" or not now.get(f)}         # what somebody entered since stays
                e.put("suggestion", {"id": r["id"]}, {"status": "accepted", "target_id": _put(k, e, pid, t, d)})
                continue
            if t == "contract":
                if "contact_id" in d and not k.find(d["contact_id"], "person")[1]:
                    raise k.Error("„%s“: Den Kontakt gibt es nicht mehr. Bitte den Vorschlag verwerfen." % _line(d["contact_id"], 80))
                _ensure_plan(k, e, pid)
                e.put("suggestion", {"id": r["id"]}, {"status": "accepted", "target_id": _put(k, e, pid, t, d, contracts.ensure(k, e, pid)["id"])})
                continue
            if t == "time_entry":
                home = next((x["id"] for x in _rows(k, "SELECT id, name FROM work_package WHERE projekt_id = ? AND deleted IS NULL", pid) if x["name"].casefold() == d["package"].casefold()), None)
                if not home:
                    raise k.Error("Zuerst das Arbeitspaket „%s“ übernehmen, dann den Aufwand dazu." % _line(d["package"], 80))
                d.pop("package")
                d.pop("length", None)
                if d.get("minutes") or d.get("start"):
                    d.pop("days")
                    d = dict(d, **time_booking.values(k, home, d)[0])
                    d.pop("start", None)
                    d.pop("end", None)
                if d["person_id"] and not k.find(d["person_id"], "person")[1]:
                    d["person_id"] = ""
                e.put("suggestion", {"id": r["id"]}, {"status": "accepted", "target_id": _put(k, e, pid, t, dict(d, package_id=home))})
                continue
            if t == "measurement":
                i = _row(k, "indicator", {"id": d["indicator_id"]})
                if not i or i["deleted"]:
                    raise k.Error("„%s“: Den Eintrag gibt es nicht mehr. Bitte den Vorschlag verwerfen." % _line(r["text"], 80))
                e.put("suggestion", {"id": r["id"]}, {"status": "accepted", "target_id": _put(k, e, pid, t, {f: d[f] for f in ("indicator_id", "measured_on", "value", "note")})})
                continue
            if t == "evaluation":
                e.put("suggestion", {"id": r["id"]}, {"status": "accepted", "target_id": _put(k, e, pid, t, d, (_latest_evaluation(k, pid) or {}).get("id"))})
                continue
            if t == "aufgabe":
                if len(rows) > 1 and d.get("nr") and not _loose_task(k, pid, d["nr"]):        # finished or moved since: does not hold up the rest
                    e.put("suggestion", {"id": r["id"]}, {"status": "rejected"})
                    continue
                e.put("suggestion", {"id": r["id"]}, {"status": "accepted", "target_id": "A-%d" % _accept_task(k, e, pid, d)})
                continue
            ind, prev = d.pop("indicator", None), d.pop("after", [])
            if d.get("milestone_id"):
                m = next((x["id"] for x in _rows(k, "SELECT * FROM milestone WHERE projekt_id = ? AND deleted IS NULL", pid) if x["name"].casefold() == d["milestone_id"].casefold()), None)
                d["milestone_id"] = m
            for f in [f for f in d if TABLES[t].get(f) == "person" and not k.find(d[f], "person")[1]]:
                d.pop(f)            # deleted in Contacts since the suggestion
            gone = r["target_id"] and (_row(k, t, {"id": r["target_id"]}) or {"deleted": 1}).get("deleted")
            if gone:
                raise k.Error("„%s“: Den Eintrag gibt es nicht mehr. Bitte den Vorschlag verwerfen." % _line(r["text"], 80))
            same = next((i for i, n in strands.names(k, pid).items() if project_basics.fold_name(n) == project_basics.fold_name(d.get("name"))), None) if t == "strand" and not r["target_id"] else None
            rid = _put(k, e, pid, t, d, same or (r["target_id"] if t != "project_plan" else None))      # a package accepted before may have created the strand by its name
            if ind:
                old = next(iter(_rows(k, "SELECT id FROM indicator WHERE goal_id = ? AND deleted IS NULL ORDER BY created, rowid LIMIT 1", rid)), None)
                _put(k, e, pid, "indicator", dict(ind, goal_id=rid), old and old["id"])
            created[r["id"]] = rid
            after += [(rid, n) for n in prev]
            e.put("suggestion", {"id": r["id"]}, {"status": "accepted", "target_id": rid})
        names = {x["name"].casefold(): x["id"] for x in _rows(k, "SELECT id, name FROM work_package WHERE projekt_id = ? AND deleted IS NULL", pid)}
        for rid, n in after:
            p = names.get(n.casefold())
            if p and p != rid and not _row(k, "package_dependency", {"package_id": rid, "predecessor_id": p}):
                e.put("package_dependency", {"package_id": rid, "predecessor_id": p}, {})
                try:
                    _no_circle(k, rid)
                except k.Error:
                    e.put("package_dependency", {"package_id": rid, "predecessor_id": p}, None)
        e.log(pid, "angelegt", "%d %s übernommen: %s" % (len(rows), "Vorschlag" if len(rows) == 1 else "Vorschläge", k.name_of("projekt", pid)))
    return created


def reject(k, project, ids):
    pid = project_id(k, project)
    with k.lock, k._tx():
        e = _Edit(k)
        for x in ids:
            r = _row(k, "suggestion", {"id": x})
            if r and r["projekt_id"] == pid and r["status"] == "open":
                e.put("suggestion", {"id": x}, {"status": "rejected"})
        e.log(pid, "geändert", "%d %s verworfen: %s" % (len(ids), "Vorschlag" if len(ids) == 1 else "Vorschläge", k.name_of("projekt", pid)))


def drop_source(k, path):
    """The document was taken back out of the project: its open suggestions go with it."""
    with k.lock, k._tx():
        k.db.execute("UPDATE suggestion SET status = 'rejected', changed = ? WHERE source_path = ? AND status = 'open'", (_now(), path))


# ------------------------------------------------------------------ reading
def note_log(k, pid, label, old, new):
    """A line of the project note changed that has no field of its own in the database: for the log of the project only."""
    import project_log                     # builds on this module
    if _line(old) != _line(new):
        k._log(project_log.NOTE_TYPE, pid, "geändert", label + " geändert", {label: _line(old)}, {label: _line(new)})


def exists(k, pid):
    """Is there a plan worth a file? The goal alone stands in the project note already."""
    p = _row(k, "project_plan", {"projekt_id": pid})
    return bool(p) and (any(k.db.execute("SELECT 1 FROM %s WHERE projekt_id = ? AND deleted IS NULL LIMIT 1" % t, (pid,)).fetchone() for t in
                            ("work_package", "milestone", "goal", "log_entry", "document_version", "evaluation", "strand", "contract")) or any(v for f, v in p.items() if f not in ("projekt_id", "objective", "created", "changed")))


def _tasks_of(k, package):
    """Tasks of a package, every subtask right behind its task."""
    L = [{"tid": "A-%d" % r["nr"], "text": r["text"], "done": r["status"] in tasks.CLOSED, "due": r["frist"], "path": r["pfad"], "parent": "A-%d" % r["parent_nr"] if r["parent_nr"] else ""}
         for r in sorted(tasks.rows(k, True, "a.package_id = ? AND a.status <> 'entfallen'", (package,)), key=lambda r: (r["board_position"], r["nr"]))]
    top = {t["tid"] for t in L if not t["parent"]}
    for t in L:                     # the task above was deleted: the subtask moves up
        t["parent"] = t["parent"] if t["parent"] in top else ""
    return [x for t in L if not t["parent"] for x in [t] + [y for y in L if y["parent"] == t["tid"]]]


def _meeting(r):
    begin = r["beginn"] if len(r["beginn"]) > 10 else r["beginn"] + "T00:00"
    return {"id": r["id"], "title": r["titel"], "start": r["beginn"], "end": r["ende"], "key": r["kal_key"] or "%s|%s" % (begin[:16], r["titel"])}


def meetings_of_keys(k, keys):
    """Calendar appointments the app has recognised as part of the project (keywords, organisation), but which carry no project in the database."""
    if not keys:
        return []
    rows = _rows(k, "SELECT * FROM termin WHERE id NOT IN (SELECT termin_id FROM meeting_project) AND geloescht IS NULL AND entfallen IS NULL AND quelle <> 'block' "
                    "AND id NOT IN (SELECT termin_id FROM package_meeting) ORDER BY beginn")
    return [m for m in map(_meeting, rows) if m["key"] in keys][:60]


def _kids(every, a, spent, name):
    """Subpackages or subcategories with their own values."""
    L = [x for x in every if x["parent_id"] == a["id"]]
    return [{f: x[f] for f in ("id", "name", "status", "kind", "planned_days", "starts_on", "ends_on", "billing", "contract_id", "price_cents", "done_on")} | {"spent_days": spent.get(x["id"], 0), "responsible": name(x["responsible_id"])} for x in L]


def view(k, project):
    """The whole plan with names instead of ids, plus everything that is calculated and stored nowhere (progress, checks)."""
    import change_requests          # these build on this module
    import evidence
    import invoices
    import project_finance
    pid = project_id(k, project)
    p = k.get("projekt", pid)
    name = lambda x: k.name_of("person", x)
    plan = _row(k, "project_plan", {"projekt_id": pid})
    terms, first = contracts.overlay(k, pid, plan), contracts.main(k, pid)
    miles = _rows(k, "SELECT * FROM milestone WHERE projekt_id = ? AND deleted IS NULL ORDER BY position, due_on, created", pid)
    every = _rows(k, "SELECT * FROM work_package WHERE projekt_id = ? AND deleted IS NULL ORDER BY position, created", pid)
    packs = [a for a in every if not a["parent_id"] and a["kind"] == "package"]
    lanes = strands.names(k, pid)
    goals = _rows(k, "SELECT * FROM goal WHERE projekt_id = ? AND deleted IS NULL ORDER BY position, created", pid)
    ids = {x["id"] for x in packs}
    for m in miles:
        m["decided_by"] = name(m["decided_by_id"])
    spent = {r["package_id"]: r["n"] for r in _rows(k, "SELECT t.package_id, sum(t.minutes) AS n FROM time_entry t JOIN work_package w ON w.id = t.package_id WHERE w.projekt_id = ? AND t.deleted IS NULL GROUP BY 1", pid)}
    spent = {i: project_basics.days_of(n, contracts.minutes_per_day(k, i)) for i, n in spent.items()}
    for a in packs:                 # sums of subpackages are calculated here and stored nowhere
        a["children"] = _kids(every, a, spent, name)
        if a["children"]:
            given = [x["planned_days"] for x in a["children"] if x["planned_days"] is not None]
            a["planned_days"] = offer.total(given) if given else a["planned_days"]
            spent[a["id"]] = offer.total([spent.get(a["id"], 0)] + [x["spent_days"] for x in a["children"]])
        a["strand"] = lanes.get(a["strand_id"], "")
        a["criteria"] = _rows(k, "SELECT id, text, done_on FROM criterion WHERE package_id = ? AND deleted IS NULL ORDER BY position, created", a["id"])
    kinds = [{f: a[f] for f in ("id", "name", "kind", "contract_id", "status", "billing")} | {"children": _kids(every, a, spent, name)} | {"spent_days": offer.total([spent.get(x["id"], 0) for x in every if a["id"] in (x["id"], x["parent_id"])])} for a in every if not a["parent_id"] and a["kind"] == "category"]
    for i, a in enumerate(packs, 1):
        a.update(number=i, responsible=name(a["responsible_id"]), approved_by=name(a["approved_by_id"]), spent_days=spent.get(a["id"], 0),
                 after=[r[0] for r in k.db.execute("SELECT predecessor_id FROM package_dependency WHERE package_id = ?", (a["id"],)) if r[0] in ids],
                 members=[n for n in (name(r[0]) for r in k.db.execute("SELECT person_id FROM package_member WHERE package_id = ?", (a["id"],))) if n],
                 tasks=_tasks_of(k, a["id"]), meetings=[_meeting(r) for r in _rows(k, "SELECT t.* FROM package_meeting m JOIN termin t ON t.id = m.termin_id WHERE m.package_id = ? "
                                                                             "AND t.geloescht IS NULL AND t.entfallen IS NULL ORDER BY t.beginn", a["id"])])
    for g in goals:
        g["accepted_by"] = name(g["accepted_by_id"])
        g["packages"] = [r[0] for r in k.db.execute("SELECT package_id FROM goal_package WHERE goal_id = ?", (g["id"],)) if r[0] in ids]
        g["indicators"] = _rows(k, "SELECT * FROM indicator WHERE goal_id = ? AND deleted IS NULL ORDER BY created", g["id"])
        for i in g["indicators"]:
            i["collected_by_name"] = name(i["collected_by"])
            i["values"] = _rows(k, "SELECT id, measured_on, value, source, note FROM measurement WHERE indicator_id = ? AND deleted IS NULL ORDER BY measured_on, created", i["id"])
    team = {r["person_id"]: r for r in _rows(k, "SELECT * FROM team_member WHERE projekt_id = ?", pid)}
    people = []
    for x in k.beteiligte(pid):
        r, t = k.get("person", x), team.get(x) or {}
        side = t.get("side") or suggested_side(k, r, p["kunde_id"])
        people.append({"id": x, "name": r["name"], "role": t.get("role") or "", "side": side, "side_suggested": bool(side) and not t.get("side"), "starts_on": t.get("starts_on"), "ends_on": t.get("ends_on"), "position": r["funktion"], "organisation": k.name_of("organisation", r["organisation_id"]), "email": r["email"],
                       "available_days": (team.get(x) or {}).get("available_days"), "level": (team.get(x) or {}).get("level") or "", "planned_days": sum(a["planned_days"] or 0 for a in packs if a["responsible_id"] == x and not a["optional"]),
                       "packages": [a["id"] for a in packs if a["responsible_id"] == x or r["name"] in a["members"]]})
    sugg = [dict(r, payload=json.loads(r["payload"])) for r in _rows(k, "SELECT * FROM suggestion WHERE projekt_id = ? AND status = 'open' AND deleted IS NULL AND NOT %s ORDER BY created, rowid" % tasks.ABOUT_EXISTING, pid)]
    out = {"project": {"id": pid, "nr": "P-%s" % p["nr"], "name": p["name"], "kunde": k.name_of("organisation", p["kunde_id"]), "phase": p["phase"], "paused": bool(p["paused"]), "status": project_status.label(p), "path": p["notiz_pfad"] or ""},
           "exists": bool(plan), "plan": dict(terms, contact=name((plan or {}).get("contact_id"))), "milestones": miles, "packages": packs, "categories": kinds, "goals": goals, "people": people, "suggestions": sugg,
           "meetings": [_meeting(r) for r in _rows(k, "SELECT * FROM termin WHERE id IN (SELECT termin_id FROM meeting_project WHERE projekt_id = ?) AND geloescht IS NULL AND entfallen IS NULL AND quelle <> 'block' AND beginn >= ? "
                                                   "AND id NOT IN (SELECT termin_id FROM package_meeting) ORDER BY beginn LIMIT 60", pid, (dt.date.today() - dt.timedelta(days=30)).isoformat())]}
    out["entries"] = [dict(r, person=k.name_of("person", r["person_id"], deleted=True)) for r in _rows(k, "SELECT t.*, w.name AS package, w.position AS place FROM time_entry t JOIN work_package w ON w.id = t.package_id "
                                                                           "WHERE w.projekt_id = ? AND t.deleted IS NULL AND w.deleted IS NULL ORDER BY t.worked_on DESC, t.created DESC", pid)]
    out["log"] = [dict(r, owner=name(r["owner_id"])) for r in sorted(with_measures(k, _rows(k, "SELECT * FROM log_entry WHERE projekt_id = ? AND deleted IS NULL ORDER BY number DESC", pid)), key=lambda x: (x["status"] == "closed", x["due_on"] is None, x["due_on"] or ""))]
    out["evaluations"] = _rows(k, "SELECT * FROM evaluation WHERE projekt_id = ? AND deleted IS NULL ORDER BY evaluated_on DESC, created DESC", pid)
    out["main"] = first and {f: first[f] for f in ("id", "kind", "minutes_per_day", "rounding_minutes")}
    long = {i: contracts.minutes_per_day(k, i) for i in {t["package_id"] for t in out["entries"]}}
    for t in out["entries"]:
        t["days"] = project_basics.days_of(t["minutes"], long[t["package_id"]])
    time_booking.enrich(k, out)
    out["places"] = time_booking.places(k, pid)
    out["unbooked"] = time_booking.unbooked(out)
    out["costs"] = offer.costs(out)
    out["versions"], ok = _versions(k, out)
    out["accepted"] = ok = contracts.agreed(k, out, ok)
    out["effort"] = offer.effort(out)
    number = out["plan"].get("offer_number") or offer.next_number(_numbers(k, pid) + [r["number"] for r in out["versions"] if r["kind"] == "offer"])
    out["offer"] = {"number": number, "version": _next_version(k, pid, "offer", number), "difference": offer.difference(ok, out) if ok else None, "gaps": offer.gaps(out)}
    out["summary"] = _summary(out)
    out["contracts"] = contracts.view(k, out)
    out["invoices"], out["changes"], out["evidence"] = invoices.of_project(k, pid), change_requests.of_project(k, out), evidence.of_project(k, pid)
    out["finance"] = project_finance.view(out)
    out["strands"], out["open_tasks"] = strands.view(k, out, _today())
    out["facts_now"] = with_measures(k, _rows(k, "SELECT * FROM log_entry WHERE projekt_id = ? AND deleted IS NULL AND ended_on IS NULL AND (kind = 'frame' OR (kind = 'decision' AND status = 'closed') OR (kind = 'question' AND status <> 'closed')) "
                                "ORDER BY position = 0, position, number DESC", pid))
    out["states"] = _rows(k, "SELECT id, text, stated_on, source FROM current_state WHERE projekt_id = ? AND deleted IS NULL ORDER BY stated_on DESC, created DESC, rowid DESC LIMIT 30", pid)
    out["board"] = board.view(k, out)
    out["decision"] = next_decision(out)
    out["checks"] = checks(out)
    return out


def review(k, v):
    """What only the pages of the evaluation need: facts per question and lessons of other projects."""
    v["facts"] = dict(project_reports.review_facts(v, reached), lessons_answer=project_reports.own_facts(v))
    v["reached"] = {g["id"]: project_reports.goal_state(g, reached) for g in v["goals"]}
    v["lessons"] = _rows(k, "SELECT p.name AS project, e.lessons_answer AS text, e.evaluated_on AS day FROM evaluation e JOIN projekt p ON p.id = e.projekt_id WHERE e.projekt_id <> ? AND e.deleted IS NULL "
                            "AND p.geloescht IS NULL AND e.lessons_answer <> '' ORDER BY e.evaluated_on DESC LIMIT 20", v["project"]["id"])
    return v


def suggested_side(k, person, client):
    """Own people, partner or client? Follows from the organisation of the contact, until somebody says otherwise."""
    o = k.get("organisation", person["organisation_id"]) if person["organisation_id"] else None
    if not o or o["geloescht"]:
        return ""
    return "client" if o["id"] == client else {"intern": "own", "partner": "partner", "kunde": "client"}.get(o["art"], "")


def people_near(k, pid):
    """Contacts of the client and of the organisations already in the team who are not in the project yet, for a quick choice."""
    p, have = k.get("projekt", pid), set(k.beteiligte(pid))
    orgs = {p["kunde_id"]} | {k.get("person", x)["organisation_id"] for x in have} - {None}
    return [{"name": r["name"], "organisation": k.name_of("organisation", r["organisation_id"]), "side": suggested_side(k, r, p["kunde_id"])} for r in k.rows("person") if r["organisation_id"] in orgs and r["id"] not in have][:12]


def next_decision(v, shown=False):
    """The open decision with the nearest deadline. shown: only those released for the presentation."""
    L = [x for x in v["log"] if x["kind"] == "decision" and x["status"] != "closed" and (x["shown"] or not shown)]
    x = min(L, key=lambda x: (x["due_on"] or "9", x["number"])) if L else None
    return {f: x[f] for f in ("id", "text", "due_on", "owner")} if x else None


def _summary(v):
    main = [a for a in v["packages"] if not a["optional"]]
    done = [a for a in main if a["status"] in ("done", "approved")]
    days = sum(a["planned_days"] or 0 for a in main)
    nxt = next((m for m in sorted(v["milestones"], key=lambda m: m["due_on"] or "9") if not m["reached_on"]), None)
    return {"packages": len(main), "done": len(done), "active": len([a for a in main if a["status"] == "active"]), "days": days, "done_days": sum(a["planned_days"] or 0 for a in done),
            "share": project_metrics.done_share(v["packages"]), "starts_on": min([a["starts_on"] for a in main if a["starts_on"]] or [None], key=lambda x: x or ""),
            "ends_on": max([x for x in [a["ends_on"] for a in main] + [m["due_on"] for m in v["milestones"]] if x] or [None], key=lambda x: x or ""),
            "next": {"id": nxt["id"], "name": nxt["name"], "due_on": nxt["due_on"]} if nxt else None,
            "overdue": [a["id"] for a in main if a["status"] in UNFINISHED and a["ends_on"] and a["ends_on"] < _today()]}


def checks(v):
    """What is missing or does not fit, the most important first. kind says what the button does, id where it leads."""
    out, by, ti = [], {a["id"]: a for a in v["packages"]}, _today()
    add = lambda rank, kind, t, rid, text: out.append({"rank": rank, "kind": kind, "table": t, "id": rid, "text": text})
    running = v["project"]["status"] in RUNNING
    for a in v["packages"]:
        open_ = a["status"] in UNFINISHED
        if a["ends_on"] and a["ends_on"] < ti and open_ and running:
            add(1, "late", "work_package", a["id"], "„%s“ sollte am %s fertig sein." % (a["name"], _day(a["ends_on"])))
        if open_ and a["tasks"] and all(t["done"] for t in a["tasks"]):
            add(1, "finish", "work_package", a["id"], "In „%s“ sind alle Aufgaben erledigt. Ist das Paket fertig?" % a["name"])
        for x in a["after"]:
            b = by[x]
            if a["starts_on"] and b["ends_on"] and a["starts_on"] <= b["ends_on"] and open_:
                add(2, "shift", "work_package", a["id"], "„%s“ beginnt am %s, „%s“ endet erst am %s." % (a["name"], _day(a["starts_on"]), b["name"], _day(b["ends_on"])))
        if a["responsible_id"] and not a["responsible"]:
            add(2, "who", "work_package", a["id"], "„%s“: Die verantwortliche Person ist gelöscht." % a["name"])
        elif not a["responsible_id"] and open_:
            add(3, "who", "work_package", a["id"], "„%s“ hat noch keine verantwortliche Person." % a["name"])
        if not a["done_when"] and open_:
            add(4, "done_when", "work_package", a["id"], "„%s“: Woran ist zu erkennen, dass es fertig ist?" % a["name"])
        if not a["planned_days"] and open_:
            add(5, "days", "work_package", a["id"], "„%s“ hat noch keine Personentage." % a["name"])
    for m in v["milestones"]:
        if m["due_on"] and m["due_on"] < ti and not m["reached_on"] and running:
            add(1, "late", "milestone", m["id"], "Der Meilenstein „%s“ war am %s fällig." % (m["name"], _day(m["due_on"])))
        late = [a for a in v["packages"] if a["milestone_id"] == m["id"] and a["ends_on"] and m["due_on"] and a["ends_on"] > m["due_on"] and not a["optional"]]
        if late:
            add(2, "milestone", "milestone", m["id"], "„%s“ endet nach dem Meilenstein „%s“ (%s)." % (late[0]["name"], m["name"], _day(m["due_on"])))
    for g in v["goals"]:
        if not any(i["name"] and i["target"] is not None for i in g["indicators"]):
            add(4, "measure", "goal", g["id"], "Ziel „%s“: Woran wird es gemessen?" % g["text"])
    for x in v["log"]:
        if x["status"] == "closed":
            continue
        if x["due_on"] and x["due_on"] < ti and not x["task_done"]:
            add(1, "log", "log_entry", x["id"], "%s seit dem %s offen: „%s“" % (LOG_KINDS[x["kind"]], _day(x["due_on"]), _line(x["text"], 120)))
        elif x["kind"] == "risk" and "high" in (x["probability"], x["impact"]) and "low" not in (x["probability"], x["impact"]) and not x["action"]:
            add(2, "log", "log_entry", x["id"], "Risiko ohne Maßnahme: „%s“" % _line(x["text"], 120))
    for g in v["goals"]:
        I = [i for i in g["indicators"] if i["name"] and i["target"] is not None]
        if running and I and all(i["baseline"] is None and not i["values"] for i in I):
            add(3, "value", "goal", g["id"], "Ziel „%s“: Ohne Ausgangswert lässt sich später keine Veränderung zeigen." % g["text"])
        elif g["due_on"] and g["due_on"] < ti and I and not all(any(w["measured_on"] >= g["due_on"] for w in i["values"]) or reached(i) for i in I):
            add(2, "value", "goal", g["id"], "Ziel „%s“ war bis zum %s geplant. Der Messwert dazu fehlt." % (g["text"], _day(g["due_on"])))
    if v["project"]["phase"] == project_status.DONE and v["packages"] and all(x["kind"] == "interim" for x in v["evaluations"]):
        add(3, "review", "evaluation", "", "Das Projekt ist abgeschlossen. Die Auswertung fehlt noch.")
    ef = v["effort"]                        # in days and per cent only: these texts also appear on the project page, which others may see
    if running and ef["agreed"]:
        if ef["share"] >= 100:
            add(1, "effort", "time_entry", "", "Die vereinbarten %s sind geleistet." % offer.days(ef["agreed"]) if ef["billable"] <= ef["agreed"] else
                "%s sind geleistet, vereinbart sind %s." % (offer.days(ef["billable"]), _num(ef["agreed"])))
        elif ef["share"] >= offer.WARN_SHARE:
            add(2, "effort", "time_entry", "", "%d %% der vereinbarten Tage sind geleistet (%s von %s)." % (ef["share"], _num(ef["billable"]), _num(ef["agreed"])))
        for r in ef["rows"]:
            if r["spent"] and r["status"] == "active" and r["planned"] and r["forecast"] > r["planned"]:
                add(2, "effort", "time_entry", r["id"], "„%s“ braucht voraussichtlich %s, geplant sind %s." % (r["name"], offer.days(r["forecast"]), _num(r["planned"])))
    if v["offer"]["difference"]:
        add(3, "offer", "document_version", "", "Der Plan weicht vom angenommenen Angebot ab: %s." % offer.difference_text(v["offer"]["difference"]))
    sent = next((r for r in v["versions"] if r["kind"] == "offer" and r["status"] == "sent"), None)
    if sent and not v["accepted"] and sent["valid_until"] and sent["valid_until"] <= (dt.date.today() + dt.timedelta(days=7)).isoformat():
        add(1, "offer", "document_version", sent["id"], "Das Angebot %s %s bis zum %s." % (sent["number"], "galt" if sent["valid_until"] < ti else "gilt nur noch", _day(sent["valid_until"])))
    if v["costs"]["payments"] and v["costs"]["payment_percent"] != 100:
        add(3, "payment", "project_plan", "", "Die Zahlungen je Meilenstein ergeben %s %% statt 100 %%." % _num(v["costs"]["payment_percent"]))
    for x in v["people"]:
        if x["available_days"] is not None and x["planned_days"] > x["available_days"]:
            add(2, "load", "team_member", x["id"], "%s ist mit %s Tagen verplant, verfügbar sind %s." % (x["name"], _num(x["planned_days"]), _num(x["available_days"])))
    return sorted(out, key=lambda x: x["rank"])


def last_change(k, pid):
    """What „Rückgängig“ takes back next: the latest change of the project, unless it is final or a task was changed since: going further
    back than to it would take back something people no longer have in mind."""
    r = k.db.execute("SELECT nr, text, aktion FROM protokoll WHERE typ = ? AND ref_id = ? AND zurueck IS NULL AND aktion <> 'zurückgenommen' ORDER BY nr DESC LIMIT 1", (LOG_TYPE, pid)).fetchone()
    if not r or r["aktion"] in FINAL or k.db.execute("SELECT 1 FROM protokoll WHERE typ = 'aufgabe' AND nr > ? AND nachher IS NOT NULL AND zurueck IS NULL AND (instr(vorher, ?) OR instr(nachher, ?)) LIMIT 1",
                                                     (r["nr"], '"%s"' % pid, '"%s"' % pid)).fetchone():
        return None
    return {"nr": r["nr"], "text": r["text"]}


def short(k, name):
    """The facts the project page needs. "exists" says whether there is a plan yet."""
    _, r = k.find(name, "projekt")
    if not r:
        return None
    import project_log                     # builds on this module
    v = view(k, r["id"])
    last = next((r for r in v["versions"] if r["kind"] == "offer" and r["status"] != "rejected"), None)
    return dict(v["summary"], strands=v["strands"], open_tasks=v["open_tasks"], facts=v["facts_now"], states=v["states"], contracts=v["contracts"], package_names={a["id"]: a["name"] for a in v["packages"]},
                packages_open=[{f: a[f] for f in ("id", "number", "name", "status", "responsible", "starts_on", "ends_on", "strand_id", "waiting_for", "priority")} for a in v["packages"] if a["status"] in ("open", "active")],
                sides={x["name"]: x["side"] for x in v["people"]}, offer={f: last[f] for f in ("number", "version", "status", "issued_on", "valid_until")} if last else None, exists=v["exists"], project_id=r["id"], objective=v["plan"].get("objective") or "", goals=len(v["goals"]), suggestions=len(v["suggestions"]), checks=v["checks"][:12], latest=project_log.latest(k, r["id"]), last=last_change(k, r["id"]), minutes=sum(t["minutes"] or 0 for t in v["entries"]),
                ready=[{f: a[f] for f in ("id", "name")} for a in v["packages"] if a["status"] == "open" and not a["optional"] and all(x["status"] in ("done", "approved") for x in v["packages"] if x["id"] in a["after"])][:3],
                decision=v["decision"], log=sum(x["status"] != "closed" for x in v["log"]),
                milestones=[{f: m[f] for f in ("id", "name", "due_on", "reached_on", "original_due_on")} for m in v["milestones"]],
                current=[{f: a[f] for f in ("id", "number", "name", "status", "responsible", "ends_on")} for a in v["packages"] if a["status"] in ("open", "active")][:4],
                tasks={t["tid"]: a["name"] for a in v["packages"] for t in a["tasks"]},
                parents={t["tid"]: p["text"] for a in v["packages"] for t in a["tasks"] for p in a["tasks"] if t["parent"] and p["tid"] == t["parent"]},
                meetings={m["key"]: a["name"] for a in v["packages"] for m in a["meetings"]},
                deadlines=[{f: a[f] for f in ("id", "number", "name", "ends_on", "responsible")} for a in v["packages"] if a["status"] in UNFINISHED and a["ends_on"]])


def overview(k):
    """Progress of every project with a plan for the pages about all projects, and the dates for the calendar."""
    out = {}
    for r in _rows(k, "SELECT p.id FROM project_plan x JOIN projekt p ON p.id = x.projekt_id WHERE p.geloescht IS NULL"):
        v = view(k, r["id"])
        if v["packages"] or v["milestones"]:
            s = v["summary"]
            out[v["project"]["name"]] = {"packages": s["packages"], "done": s["done"], "share": s["share"], "next": s["next"], "late": len(s["overdue"]) + sum(1 for m in v["milestones"] if m["due_on"] and m["due_on"] < _today() and not m["reached_on"]),
                                         "milestones": [{"id": m["id"], "name": m["name"], "due_on": m["due_on"], "reached": bool(m["reached_on"])} for m in v["milestones"] if m["due_on"]]}
    return out


def report(k, name):
    """The facts of the plan for documents the AI writes: progress, milestones, results, measured values. Without planned days
    per person, availability, assumptions and open suggestions, because such documents often go to the client. "" without a plan."""
    _, r = k.find(name, "projekt")
    if not r or not exists(k, r["id"]):
        return ""
    v = view(k, r["id"])
    s, L = v["summary"], []
    if v["plan"].get("objective"):
        L.append("Ziel des Projekts: " + _line(v["plan"]["objective"], 500))
    if v["plan"].get("client_budget_cents"):
        L.append("Projektbudget des Kunden: " + offer.money(v["plan"]["client_budget_cents"]) + (" (%s)" % _line(v["plan"]["client_budget_note"], 300) if v["plan"]["client_budget_note"] else ""))
    if s["packages"]:
        L.append("Fortschritt: %d von %d Arbeitspaketen fertig, %d %% des geplanten Aufwands" % (s["done"], s["packages"], s["share"]))
    for m in v["milestones"]:
        L.append("Meilenstein „%s“: %s" % (m["name"], "erreicht am " + _day(m["reached_on"]) if m["reached_on"] else ("geplant am %s" % _day(m["due_on"]) + (", überfällig" if m["due_on"] < _today() else "") if m["due_on"] else "ohne Termin")
                                             ) + (" (ursprünglich %s)" % _day(m["original_due_on"]) if m["original_due_on"] else ""))
    for a in v["packages"]:
        facts = [STATUS[a["status"]] + (" seit " + _day(a["done_on"]) if a["done_on"] else ""), "optional" if a["optional"] else "", not a["done_on"] and a["ends_on"] and ("war fällig am " if a["id"] in s["overdue"] else "geplant bis ") + _day(a["ends_on"]),
                 a["tasks"] and "%d von %d Aufgaben erledigt" % (sum(t["done"] for t in a["tasks"]), len(a["tasks"])), a["result"] and "Ergebnis: " + _line(a["result"], 300),
                 a["client_input"] and not a["done_on"] and "Beitrag des Kunden: " + _line(a["client_input"], 300)]
        L.append("Arbeitspaket %d „%s“: %s" % (a["number"], a["name"], ", ".join(x for x in facts if x)))
    for g in v["goals"]:
        L.append("Ziel (%s): %s" % (LEVELS[g["level"]], g["text"]))
        for i in g["indicators"]:
            u = " " + i["unit"] if i["unit"] else ""
            facts = [i["baseline"] is not None and "Ausgangswert %s%s" % (_num(i["baseline"]), u), i["target"] is not None and "Zielwert %s%s" % (_num(i["target"]), u),
                     "letzter Wert %s%s am %s" % (_num(i["values"][-1]["value"]), u, _day(i["values"][-1]["measured_on"])) if i["values"] else "noch kein Messwert"]
            L.append("  Messgröße „%s“: %s" % (i["name"], ", ".join(x for x in facts if x)))
    for x in v["log"]:                      # risks and unconfirmed changes stay inside the project
        if x["kind"] == "decision" or (x["kind"] == "question" and x["status"] != "closed") or (x["kind"] == "change" and x["status"] == "closed"):
            L.append("%s: %s%s" % ({"decision": "Entscheidung" if x["status"] == "closed" else "Anstehende Entscheidung", "question": "Offene Frage", "change": "Vereinbarte Änderung"}[x["kind"]], _line(x["text"], 400),
                                   " (%s)" % ("bis " + _day(x["due_on"]) if x["status"] != "closed" else _day(x["recorded_on"])) if x["due_on"] or x["status"] == "closed" else ""))
    ev = next((x for x in v["evaluations"] if x["kind"] != "interim"), None) or next(iter(v["evaluations"]), {})
    for f, q in project_reports.QUESTIONS:
        if ev.get(f):
            L.append("%s %s" % (q, _line(ev[f], 1000)))
    return "\n".join("- " + x if not x.startswith("  ") else "  - " + x.strip() for x in L)


def journey(k):
    """Every plan for the journey through the work (time travel, project trail, telescope, game), {project name: {"text", "goals", "milestones", "packages", "share", "done", "count"}}."""
    out = {}
    for r in _rows(k, "SELECT p.id FROM projekt p WHERE p.geloescht IS NULL AND (p.id IN (SELECT projekt_id FROM goal WHERE deleted IS NULL) "
                      "OR p.id IN (SELECT projekt_id FROM milestone WHERE deleted IS NULL) OR p.id IN (SELECT projekt_id FROM work_package WHERE deleted IS NULL))"):
        v = view(k, r["id"])
        s, finished = v["summary"], {a["id"] for a in v["packages"] if a["status"] in ("done", "approved")}
        goals = []
        for g in v["goals"]:
            I = [i for i in g["indicators"] if i["target"] is not None]
            done = bool(I) and all(reached(i) for i in I)
            last = next((i for i in I if i["values"]), None)
            goals.append({"id": g["id"], "t": g["text"], "done": done, "on": max(_reached_on(i) for i in I) if done else "",
                          "packages": [len(finished & set(g["packages"])), len(g["packages"])],
                          "value": {"now": last["values"][-1]["value"], "target": last["target"], "unit": last["unit"], "name": last["name"]} if last else None})
        out[v["project"]["name"]] = {
            "text": v["plan"].get("objective") or "", "goals": goals, "share": s["share"], "done": s["done"], "count": s["packages"],
            "milestones": [{"id": m["id"], "t": m["name"], "due": m["due_on"] or "", "on": m["reached_on"] or "", "first": m["original_due_on"] or ""} for m in v["milestones"]],
            "packages": [{"id": a["id"], "nr": a["number"], "t": a["name"], "status": a["status"], "start": a["starts_on"] or "", "end": a["ends_on"] or "", "on": a["done_on"] or a["approved_on"] or "",
                          "tasks": [sum(t["done"] for t in a["tasks"]), len(a["tasks"])], "result": _line(a["result"], 200), "who": a["responsible"] or "",
                          "goals": [i for i, g in enumerate(v["goals"]) if a["id"] in g["packages"]]} for a in v["packages"]]}
    return out


def _reached_on(i):
    """The day since which an indicator has been at its target."""
    day = ""
    for n, x in enumerate(i["values"]):
        day = (day or x["measured_on"]) if reached(dict(i, values=i["values"][:n + 1])) else ""
    return day


def reached(i):
    """Has an indicator reached its target? The baseline tells whether the value should rise or fall."""
    if i["target"] is None or not i["values"]:
        return False
    last = i["values"][-1]["value"]
    return last <= i["target"] if i["baseline"] is not None and i["baseline"] > i["target"] else last >= i["target"]


# ------------------------------------------------------------------ Markdown export
def _day(iso):
    return "%s.%s.%s" % (iso[8:10], iso[5:7], iso[:4]) if iso else ""


def _num(n):
    return "" if n is None else ("%.12g" % round(n, 2)).replace(".", ",")


def _cell(s):
    return re.sub(r"\s+", " ", str(s or "")).replace("|", "/").strip() or "–"


NOTE = "> Diese Datei schreibt work/place nach jeder Änderung aus der Datenbank. Bitte nur im Fenster „Projektmanagement“ ändern: Was hier von Hand geändert wird, ersetzt der nächste Abgleich, die geänderte Version liegt dann im Papierkorb."


INTERNAL = "Angebot, Honorar und Aufwand (intern)"


def _markdown_costs(v):
    c, ef, L = v["costs"], v["effort"], []
    offers = [r for r in v["versions"] if r["kind"] == "offer"]
    if not (c["rate"] or offers or v["entries"] or v["contracts"]):
        return []
    L += ["", "## " + INTERNAL, "", "> Nur für Angebote und die eigene Steuerung. Diese Angaben gehören nicht in Präsentationen, Berichte oder andere Unterlagen."]
    if v["contracts"]:
        L += [""] + contracts.markdown(v)
    if c["rate"]:
        L += ["", "| Arbeitspaket | Personentage | Betrag netto |", "|---|---|---|"]
        L += ["| %s |" % " | ".join(_cell(x) for x in ("%d. %s%s" % (r["number"], r["name"], " (optional, nicht in der Summe)" if r["optional"] else ""), _num(r["days"]), offer.money(r["sum"]))) for r in c["rows"]]
        L += ["| Nebenkosten | – | %s |" % offer.money(c["side"])] if c["side"] else []
        L += ["| Summe netto | %s | %s |" % (_num(c["days"]), offer.money(c["net"])), "", "- Tagessatz: %s netto" % offer.money(c["rate"]), "- Umsatzsteuer %s %%: %s, Gesamt: %s" % (_num(c["vat_percent"]), offer.money(c["vat"]), offer.money(c["gross"])),
              "- Abrechnung: %s, %s" % (CHOICES[v["plan"].get("billing_type") or "effort"], CHOICES[v["plan"].get("contract_type") or "service"])]
        L += ["- Obergrenze: %s netto" % offer.money(c["cap"])] if c["cap"] is not None else []
    if offers:
        L += ["", "| Angebot | Datum | Gültig bis | Stand | Betrag netto |", "|---|---|---|---|---|"]
        L += ["| %s |" % " | ".join(_cell(x) for x in (_title("document_version", r), _day(r["issued_on"]), _day(r["valid_until"]), offer.STATUS[r["status"]], offer.money(r["total_cents"]))) for r in offers]
    if v["entries"]:
        L += ["", "Aufwand: %s geleistet, davon %s abrechenbar. Vereinbart: %s. Voraussichtlich insgesamt: %s." % (offer.days(ef["spent"]), _num(ef["billable"]), offer.days(ef["agreed"]), offer.days(ef["forecast"])), "",
              "| Monat | Tage | davon abrechenbar |", "|---|---|---|"]
        months = sorted({t["worked_on"][:7] for t in v["entries"]}, reverse=True)
        L += ["| %s.%s | %s | %s |" % (m[5:], m[:4], _num(offer.total(t["days"] for t in v["entries"] if t["worked_on"][:7] == m)), _num(offer.total(t["days"] for t in v["entries"] if t["worked_on"][:7] == m and t["billable"])) or "0") for m in months]
        L += ["", "| Datum | Arbeitspaket | Person | Zeit | Tage | Tätigkeit | Rechnung |", "|---|---|---|---|---|---|---|"]
        L += ["| %s |" % " | ".join(_cell(x) for x in (_day(t["worked_on"]), t["package"], t["person"], time_booking.hours(t["minutes"]), _num(t["days"]) + ("" if t["billable"] else " (nicht abrechenbar)"), t["activity"], t["invoice_number"])) for t in v["entries"][:200]]
    if v["changes"]:
        L += ["", "| Änderungsantrag | Stand | Unterschied netto | Entschieden am |", "|---|---|---|---|"]
        L += ["| %s |" % " | ".join(_cell(x) for x in ("%d. %s" % (r["number"], r["title"]), {"draft": "in Vorbereitung", "sent": "beim Kunden", "accepted": "vereinbart", "rejected": "abgelehnt"}[r["status"]], offer.money(r["after"]["net_cents"] - r["before"]["net_cents"]), _day(r["decided_on"]))) for r in v["changes"]]
    bills = [r for r in v["invoices"] if r["status"] != "draft"]
    if bills:
        L += ["", "| Rechnung | Datum | Fällig am | Stand | Betrag netto |", "|---|---|---|---|---|"]
        L += ["| %s |" % " | ".join(_cell(x) for x in (r["number"], _day(r["issued_on"]), _day(r["due_on"]), {"open": "offen", "part": "teilweise bezahlt", "late": "überfällig", "paid": "bezahlt", "refund": "zu erstatten", "cancelled": "storniert", "cancellation": "Stornorechnung", "settled": "in der Schlussrechnung"}[r["state"]], offer.money(r["net_cents"]))) for r in bills]
    return L


def markdown(k, pid, project_link):
    """The plan as a note. Tasks appear without a check box, so that every task keeps exactly one place."""
    v = view(k, pid)
    link = lambda n: "[[%s]]" % n if n else "–"
    p, s = v["plan"], v["summary"]
    L = ["---", "typ: projektplan", "projekt: " + json.dumps(project_link, ensure_ascii=False), "projekt_nr: " + v["project"]["nr"], "phase: " + v["project"]["status"],
         "fortschritt: %d" % s["share"], "quelle: datenbank", "---", "", "# Projektplan " + v["project"]["name"], "", NOTE, ""]
    L += ["Kunde: %s" % link(v["project"]["kunde"])] + (["Ansprechperson: %s" % link(p["contact"])] if p.get("contact") else [])
    L += ["Fortschritt: %d von %d Arbeitspaketen fertig, das sind %d %% des geplanten Aufwands." % (s["done"], s["packages"], s["share"])] if s["packages"] else []
    if s["next"]:
        L.append("Nächster Meilenstein: %s%s" % (s["next"]["name"], " am " + _day(s["next"]["due_on"]) if s["next"]["due_on"] else ""))
    for f, t in (("objective", "Ziel des Projekts"), ("background", "Ausgangslage"), ("client_input", "Beitrag des Kunden"), ("out_of_scope", "Gehört nicht dazu"), ("assumptions", "Annahmen")):
        if p.get(f):
            L += ["", "## " + t, "", p[f]]
    if v["facts_now"]:
        L += ["", "## Was jetzt gilt", ""] + ["- %s: %s%s" % (LOG_KINDS[x["kind"]], x["text"], " (%s)" % x["source"] if x["source"] else "") for x in v["facts_now"]]
    if v["strands"]:
        L += ["", "## Stränge", "", "| Strang | Meine Rolle | Stand | Offene Punkte | Fertig |", "|---|---|---|---|---|"]
        L += ["| %s |" % " | ".join(_cell(x) for x in (z["name"], strands.ROLES.get(z["role"]), strands.STATUS[z["status"]], str(z["open"]), "%d %%" % z["share"] if z["packages"] else "")) for z in v["strands"]]
    if v["goals"]:
        L += ["", "## Ziele", "", "| Ziel | Art | Messgröße | Ausgangswert | Zielwert | Letzter Wert | Bis |", "|---|---|---|---|---|---|---|"]
        for g in v["goals"]:
            for i in g["indicators"] or [{}]:
                last = (i.get("values") or [None])[-1]
                u = " " + i["unit"] if i.get("unit") else ""
                L.append("| %s |" % " | ".join(_cell(x) for x in (g["text"], LEVELS[g["level"]], i.get("name"), _num(i.get("baseline")) and _num(i.get("baseline")) + u, _num(i.get("target")) and _num(i.get("target")) + u,
                                                                  last and "%s%s (%s)" % (_num(last["value"]), u, _day(last["measured_on"])), _day(g["due_on"]))))
    if p.get("client_budget_cents"):
        L += ["", "## Projektbudget des Kunden", "", offer.money(p["client_budget_cents"]) + (" (%s)" % _line(p["client_budget_note"]) if p["client_budget_note"] else "")]
    if v["milestones"]:
        L += ["", "## Meilensteine", "", "| Meilenstein | Termin | Ursprünglich | Erreicht am |", "|---|---|---|---|"]
        L += ["| %s |" % " | ".join(_cell(x) for x in (m["name"], _day(m["due_on"]), _day(m["original_due_on"]), _day(m["reached_on"]))) for m in v["milestones"]]
    if v["packages"]:
        L += ["", "## Board", ""] + board.markdown(v["board"])
        L += ["", "## Arbeitspakete"]
        nr, mn = {a["id"]: a["number"] for a in v["packages"]}, {m["id"]: m["name"] for m in v["milestones"]}
        for a in v["packages"]:
            facts = [("Strang", a["strand"]), ("Status", STATUS[a["status"]] + (" auf " + a["waiting_for"] if a["waiting_for"] else "") + (" seit " + _day(a["done_on"]) if a["done_on"] and a["status"] == "done" else " am " + _day(a["approved_on"]) if a["approved_on"] else "") + (", optional" if a["optional"] else "")),
                     ("Verantwortlich", link(a["responsible"]) if a["responsible"] else ""), ("Mitwirkend", ", ".join(link(n) for n in a["members"])), ("Meilenstein", mn.get(a["milestone_id"])),
                     ("Zeitraum", " bis ".join(_day(x) for x in (a["starts_on"], a["ends_on"]) if x)), ("Personentage", _num(a["planned_days"])),
                     ("Beginnt nach", ", ".join("Paket %d" % nr[x] for x in a["after"])), ("Beschreibung", a["description"]), ("Ergebnis", a["result"]), ("Fertig, wenn", a["done_when"]),
                     ("Beitrag des Kunden", a["client_input"]), ("Gehört nicht dazu", a["out_of_scope"])]
            L += ["", "### %d. %s" % (a["number"], a["name"]), ""] + ["- %s: %s" % (t, re.sub(r"\s*\n\s*", " ", str(x))) for t, x in facts if x]
            L += ["- Termin %s: %s" % (_day(m["start"]) + (", " + m["start"][11:16] + " Uhr" if len(m["start"]) > 10 else ""), _line(m["title"], 300)) for m in a["meetings"]]
            L += [("  - Unteraufgabe" if t["parent"] else "- Aufgabe") + " %s (%s): %s" % (t["tid"], "erledigt" if t["done"] else "offen" + (", bis " + _day(t["due"]) if t["due"] else ""), _line(t["text"], 300)) for t in a["tasks"]]
    if v["log"]:
        L += ["", "## Logbuch", "", "| Nr. | Art | Eintrag | Zuständig | Bis | Maßnahme | Stand |", "|---|---|---|---|---|---|---|"]
        for x in sorted(v["log"], key=lambda x: x["number"]):
            st = "gilt" + (" bis " + _day(x["ended_on"]) if x["ended_on"] else "") if x["kind"] == "frame" else {"open": "offen", "active": "in Arbeit", "closed": "erledigt"}[x["status"]]
            more = "".join(", %s %s" % (t, RATING[x[f]]) for f, t in (("probability", "Wahrscheinlichkeit"), ("impact", "Auswirkung")) if x[f]) if x["kind"] == "risk" else ""
            L.append("| %s |" % " | ".join(_cell(y) for y in (x["number"], LOG_KINDS[x["kind"]] + more, x["text"], link(x["owner"]) if x["owner"] else "", _day(x["due_on"]), x["action"], st)))
    for ev in v["evaluations"]:
        L += ["", "## %s vom %s" % ({"interim": "Zwischenbericht", "final": "Auswertung zum Abschluss", "follow_up": "Nachbetrachtung"}[ev["kind"]], _day(ev["evaluated_on"]))]
        for f, q in project_reports.QUESTIONS + (("lessons_answer", "Erfahrungen (intern)"),):
            L += ["", "### " + q, "", ev[f]] if ev[f] else []
    L += _markdown_costs(v)
    if v["people"]:
        L += ["", "## Team", "", "| Person | Rolle | Organisation | Verplante Tage | Verfügbare Tage |", "|---|---|---|---|---|"]
        L += ["| %s |" % " | ".join(_cell(x) for x in (link(x["name"]), x["role"] or x["position"], x["organisation"], _num(x["planned_days"]) if x["planned_days"] else "", _num(x["available_days"]))) for x in v["people"]]
    return "\n".join(L) + "\n"
