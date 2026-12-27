"""Check of the project data (from 2.2.0). It reads and reports, and changes nothing until somebody clicks.

The database already forbids references to rows that never existed. This looks for what it cannot forbid: references to deleted records,
sums that do not match, names that probably mean the same, and tasks that differ between note and database.
Every finding is {"art", "text", "id", "tun"}; "tun" says what a click may repair, None when only a person can decide.
"""
import json

import contracts
import invoices
import kern as K
import project_plan
import project_schema as schema
import project_status
import strands
import time_booking

# (table, column, target, may be cleared with a click, name of the record)
REFERENCES = (
    ("work_package", "milestone_id", "milestone", True, "name"), ("work_package", "strand_id", "strand", True, "name"), ("work_package", "contract_id", "contract", True, "name"),
    ("work_package", "parent_id", "work_package", True, "name"), ("work_package", "approved_by_id", "person", True, "name"), ("milestone", "decided_by_id", "person", True, "name"),
    ("contract", "contact_id", "person", True, "name"), ("contract", "client_id", "organisation", True, "name"), ("contract", "parent_id", "contract", True, "name"), ("rate", "person_id", "person", True, "label"),
    ("log_entry", "owner_id", "person", True, "text"), ("goal", "accepted_by_id", "person", True, "text"), ("indicator", "collected_by", "person", True, "name"), ("project_plan", "contact_id", "person", True, ""),
    ("change_request", "decided_by_id", "person", False, "title"), ("valid_fact", "strand_id", "strand", True, "text"),
    ("time_entry", "person_id", "person", False, "activity"))
LINKS = (("package_dependency", "package_id", "work_package"), ("package_dependency", "predecessor_id", "work_package"), ("package_task", "package_id", "work_package"),
         ("task_strand", "strand_id", "strand"), ("package_member", "package_id", "work_package"), ("goal_package", "package_id", "work_package"), ("goal_package", "goal_id", "goal"),
         ("evidence_use", "evidence_id", "evidence"), ("evidence_use", "contract_id", "contract"), ("team_member", "person_id", "person"), ("package_member", "person_id", "person"))
WHAT = {"milestone": "Der Meilenstein", "strand": "Der Strang", "contract": "Der Auftrag", "work_package": "Das Arbeitspaket", "person": "Die Person", "organisation": "Die Organisation", "goal": "Das Ziel", "evidence": "Der Nachweis"}


def _rows(k, sql, *args):
    return [dict(r) for r in k.db.execute(sql, args)]


def _gone(table):
    return "geloescht" if table in ("person", "organisation", "projekt") else "deleted"


def run(k):
    out = []
    add = lambda art, text, rid="", tun=None: out.append({"art": art, "text": text, "id": rid, "tun": tun})
    names = {r["id"]: r["name"] for r in _rows(k, "SELECT id, name FROM projekt")}
    live = {r["id"] for r in _rows(k, "SELECT id FROM projekt WHERE geloescht IS NULL")}
    for t, col, target, clear, title in REFERENCES:
        for r in _rows(k, "SELECT a.* FROM %s a JOIN %s b ON b.id = a.%s WHERE %sb.%s IS NOT NULL" % (t, target, col, "" if t == "project_plan" else "a.deleted IS NULL AND ", _gone(target))):
            pid = project_plan._owner(k, t, r)
            if pid in live:
                add("verweis", "%s „%s“ (%s): %s dazu ist gelöscht." % (project_plan.LABELS[t], str(r[title] if title else "Ansprechperson")[:80] or project_plan.LABELS[t], names[pid], WHAT[target]), r.get("id") or pid,
                    {"op": "release", "project": pid, "table": t, "id": r.get("id") or pid, "field": col} if clear else None)
    for r in _rows(k, "SELECT e.id, e.name FROM evidence e JOIN organisation o ON o.id = e.organisation_id WHERE e.deleted IS NULL AND o.geloescht IS NOT NULL"):
        add("verweis", "Nachweis „%s“: Die Organisation dazu ist gelöscht." % r["name"], r["id"])          # belongs to no project
    for t, col, target in LINKS:
        n = k.db.execute("SELECT count(*) FROM %s a JOIN %s b ON b.id = a.%s WHERE b.%s IS NOT NULL" % (t, target, col, _gone(target))).fetchone()[0]
        if n:
            add("verweis", "%d Verknüpfung%s auf Gelöschtes (%s)" % (n, "" if n == 1 else "en", WHAT[target].split(" ", 1)[1]), "", {"op": "clear_links"})
    for r in _rows(k, "SELECT a.*, p.projekt_id AS other, p.name AS up FROM work_package a JOIN work_package p ON p.id = a.parent_id WHERE a.deleted IS NULL AND (p.parent_id IS NOT NULL OR p.projekt_id <> a.projekt_id)"):
        add("verweis", "Arbeitspaket „%s“ gehört zu „%s“, das kein übergeordnetes Paket sein kann." % (r["name"], r["up"]), r["id"], {"op": "release", "project": r["projekt_id"], "table": "work_package", "id": r["id"], "field": "parent_id"})
    for t, title in (("work_package", "strand"), ("work_package", "contract"), ("work_package", "milestone")):
        for r in _rows(k, "SELECT a.id, a.name, a.projekt_id FROM work_package a JOIN %s b ON b.id = a.%s_id WHERE a.deleted IS NULL AND b.deleted IS NULL AND b.projekt_id <> a.projekt_id" % (title, title)):
            add("verweis", "Arbeitspaket „%s“ (%s): %s gehört zu einem anderen Projekt." % (r["name"], names[r["projekt_id"]], WHAT[title]), r["id"],
                {"op": "release", "project": r["projekt_id"], "table": "work_package", "id": r["id"], "field": title + "_id"})
    # people who are probably one person, inside the same team
    team = {}
    for r in _rows(k, "SELECT b.projekt_id, p.id, p.name FROM beteiligt b JOIN person p ON p.id = b.person_id WHERE p.geloescht IS NULL ORDER BY p.name"):
        team.setdefault(r["projekt_id"], []).append(r)
    for pid, L in team.items():
        for i, a in enumerate(L):
            for b in L[i + 1:]:
                if pid in live and K.namen_aehnlich(a["name"], b["name"]):
                    add("team", "%s: „%s“ und „%s“ sind vermutlich dieselbe Person." % (names[pid], a["name"], b["name"]), a["id"], {"op": "eintrag", "typ": "person", "id": a["id"]})
    for project, a, b in strands.similar(k):
        add("strang", "%s: „%s“ und „%s“ sind vermutlich derselbe Strang." % (project, a["name"], b["name"]), a["id"], {"op": "strand", "project": a["projekt_id"], "id": b["id"], "into": a["id"], "name": a["name"]})
    out += _bookings(k, names, live) + _invoices(k, names, live) + _states(k, names, live)
    for r in _rows(k, "SELECT * FROM aufgabe WHERE conflict IS NOT NULL AND status IN ('offen','erledigt') ORDER BY nr"):
        note = json.loads(r["conflict"])
        show = {"text": "Text", "frist": "Frist", "status": "Stand"}
        add("uneins", "A-%d: %s" % (r["nr"], "; ".join("%s in der Notiz „%s“, in der Datenbank „%s“" % (show[f], v or "leer", r[f] or "leer") for f, v in note.items())), "A-%d" % r["nr"],
            {"op": "task_conflict", "id": "A-%d" % r["nr"], "project": r["projekt_id"]})
    if k.plans_stale():
        add("export", "Ein Projektplan im Ordner ist nicht auf dem Stand der Datenbank.", "", {"op": "export"})
    return out


def _bookings(k, names, live):
    out = []
    without = {}
    for r in _rows(k, "SELECT t.*, w.projekt_id, w.name, w.contract_id FROM time_entry t JOIN work_package w ON w.id = t.package_id WHERE t.deleted IS NULL ORDER BY t.worked_on"):
        if r["projekt_id"] not in live:
            continue
        day = contracts.minutes_per_day(k, r["package_id"])
        if not r["minutes"] or abs(r["days"] * day - r["minutes"]) > 1:
            out.append({"art": "buchung", "text": "%s, „%s“ am %s: Tage und Minuten passen nicht zusammen." % (names[r["projekt_id"]], r["name"], project_plan._day(r["worked_on"])), "id": r["id"], "tun": {"op": "minutes", "id": r["id"], "project": r["projekt_id"]}})
        c = contracts.of_package(k, r["package_id"])
        if r["billable"] and c and c["kind"] in ("time", "framework") and not (contracts.pick_rate(contracts.rates_of(k, c["id"]), r["person_id"], r["worked_on"], r["rate_id"]) or {}).get("cents"):
            without[r["projekt_id"]] = without.get(r["projekt_id"], 0) + 1
    for pid, n in without.items():
        out.append({"art": "buchung", "text": "%s: %d abrechenbare %s ohne Satz. Trag unter „Auftrag“ einen Stunden- oder Tagessatz ein." % (names[pid], n, "Buchung" if n == 1 else "Buchungen"), "id": pid, "tun": {"op": "project", "id": pid, "name": names[pid], "page": "contract"}})
    for r in _rows(k, "SELECT DISTINCT w.name, w.projekt_id, w.id FROM time_entry t JOIN work_package w ON w.id = t.package_id JOIN work_package c ON c.parent_id = w.id WHERE t.deleted IS NULL AND w.deleted IS NULL AND c.deleted IS NULL"):
        out.append({"art": "buchung", "text": "%s, „%s“: Aufwand ist auf ein Paket mit Unterpaketen gebucht." % (names[r["projekt_id"]], r["name"]), "id": r["id"], "tun": None})
    for r in _rows(k, "SELECT DISTINCT w.name, w.projekt_id, w.id FROM time_entry t JOIN work_package w ON w.id = t.package_id WHERE t.deleted IS NULL AND w.deleted IS NOT NULL"):
        out.append({"art": "buchung", "text": "%s: Auf das gelöschte Paket „%s“ ist noch Aufwand gebucht." % (names[r["projekt_id"]], r["name"]), "id": r["id"], "tun": None})
    return out


def _invoices(k, names, live):
    """Lines and the bookings behind them, frozen content and lines, and nothing billed twice."""
    out = []
    add = lambda r, text: out.append({"art": "rechnung", "text": "%s, Rechnung %s: %s" % (names[r["projekt_id"]], r["number"] or "im Entwurf", text), "id": r["invoice_id"], "tun": None})
    for r in _rows(k, "SELECT l.*, i.number, i.status, c.projekt_id, c.minutes_per_day, (SELECT sum(t.minutes) FROM time_entry t WHERE t.invoice_line_id = l.id AND t.deleted IS NULL) AS booked "
                      "FROM invoice_line l JOIN invoice i ON i.id = l.invoice_id JOIN contract c ON c.id = i.contract_id WHERE l.source = 'time' AND l.deleted IS NULL AND i.deleted IS NULL AND i.status <> 'cancelled' AND i.cancels_id IS NULL"):
        if r["projekt_id"] in live and r["quantity"] != time_booking.quantity(r["booked"] or 0, r["unit"], r["minutes_per_day"]):
            add(r, "Die Position „%s“ weicht von den Buchungen dahinter ab." % r["text"])
    for r in _rows(k, "SELECT i.id AS invoice_id, i.number, i.snapshot, c.projekt_id FROM invoice i JOIN contract c ON c.id = i.contract_id WHERE i.deleted IS NULL AND i.status <> 'draft'"):
        total = sum(invoices.line_cents(l["quantity"], l["price_cents"]) for l in _rows(k, "SELECT * FROM invoice_line WHERE invoice_id = ? AND deleted IS NULL", r["invoice_id"]))
        if r["projekt_id"] in live and (not r["snapshot"] or invoices.own_net(json.loads(r["snapshot"])) != total):
            add(r, "Die Summe der Positionen passt nicht zum festgehaltenen Inhalt.")
    try:
        invoices.no_double(k)
    except k.Error as x:
        out.append({"art": "rechnung", "text": str(x), "id": "", "tun": None})
    return out


def _states(k, names, live):
    out = []
    for x in project_status.cases(k):
        text = "%s: Oben im Projekt stand „%s“, beim Auftrag „%s“. Seit 2.4.0 gibt es nur noch einen Status." % (x["name"], x["phase"], x["other"]) if x["other"] else \
            "%s ist pausiert. Welchen Status das Projekt davor hatte, ist nicht mehr bekannt. Angenommen ist „%s“." % (x["name"], x["phase"])
        out.append({"art": "status", "text": text, "id": x["id"], "tun": {"op": "status", "id": x["id"], "states": [x["phase"]] + ([x["other"]] if x["other"] else [])}})
    for m in _rows(k, "SELECT m.* FROM milestone m WHERE m.deleted IS NULL AND m.reached_on IS NOT NULL AND EXISTS (SELECT 1 FROM work_package w WHERE w.milestone_id = m.id AND w.deleted IS NULL AND w.optional = 0 AND w.status IN ('open','active'))"):
        if m["projekt_id"] in live:
            out.append({"art": "stand", "text": "%s: Der Meilenstein „%s“ gilt als erreicht, hat aber offene Pakete." % (names[m["projekt_id"]], m["name"]), "id": m["id"], "tun": {"op": "project", "id": m["projekt_id"], "name": names[m["projekt_id"]], "page": "packages"}})
    for a in _rows(k, "SELECT a.* FROM work_package a WHERE a.deleted IS NULL AND a.status IN ('done','approved') AND EXISTS (SELECT 1 FROM work_package c WHERE c.parent_id = a.id AND c.deleted IS NULL AND c.status IN ('open','active'))"):
        if a["projekt_id"] in live:
            out.append({"art": "stand", "text": "%s: „%s“ gilt als fertig, hat aber offene Unterpakete." % (names[a["projekt_id"]], a["name"]), "id": a["id"], "tun": {"op": "project", "id": a["projekt_id"], "name": names[a["projekt_id"]], "page": "packages"}})
    return out


def choose_status(k, pid, status):
    """The two old values differed: one of them counts from now on."""
    p = k.get("projekt", pid)
    if not p or status not in project_status.STATES:
        raise k.Error("Projekt nicht gefunden. Bitte neu laden.")
    with k.lock, k._tx():
        if status != p["phase"]:
            e = project_plan._Edit(k)
            e.put("projekt", {"id": pid}, {"phase": status, "geaendert": project_plan._now()})
            e.log(pid, "geändert", "Status: " + status)
        project_status.settle(k, pid)


# ------------------------------------------------------------------ repairs, one click each, all in the log with undo
def release(k, project, table, rid, field):
    """Clear a reference to something deleted."""
    if (table, field) not in {(t, c) for t, c, _, clear, _ in REFERENCES if clear}:
        raise k.Error("Das lässt sich hier nicht ändern.")
    pid = project_plan.project_id(k, project)
    with k.lock, k._tx():
        key = {"projekt_id" if table == "project_plan" else "id": rid}
        e, r = project_plan._Edit(k), project_plan._row(k, table, key)
        if not r or project_plan._owner(k, table, r) != pid:
            raise k.Error("Eintrag nicht gefunden. Bitte neu laden.")
        e.put(table, key, dict({field: None}, **({"strand": ""} if (table, field) == ("work_package", "strand_id") else {})))
        e.log(pid, "geändert", "Verweis auf Gelöschtes entfernt: %s" % project_plan._title(table, r))


def clear_links(k):
    """Links to deleted records have no meaning any more. Undo brings a deleted record back together with its own links."""
    with k.lock, k._tx():
        for t, col, target in LINKS:
            k.db.execute("DELETE FROM %s WHERE %s IN (SELECT id FROM %s WHERE %s IS NOT NULL)" % (t, col, target, _gone(target)))


def fix_minutes(k, project, rid):
    pid = project_plan.project_id(k, project)
    with k.lock, k._tx():
        e, r = project_plan._Edit(k), project_plan._row(k, "time_entry", {"id": rid})
        if not r or project_plan._owner(k, "time_entry", r) != pid:
            raise k.Error("Eintrag nicht gefunden. Bitte neu laden.")
        day = contracts.minutes_per_day(k, r["package_id"])
        e.put("time_entry", {"id": rid}, {"days": schema.days_of(r["minutes"], day)} if r["minutes"] else {"minutes": schema.minutes_of(r["days"], day)})
        e.log(pid, "geändert", "Buchung berichtigt: " + (r["activity"] or project_plan._day(r["worked_on"])))
