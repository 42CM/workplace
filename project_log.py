"""The log of one project (from 2.5.0): what people wrote into it and every change work/place made, in one list, newest first.

Nothing is copied. The entries of people stand in log_entry, the changes in the change log of the database (protokoll). This module only
reads both and turns old and new values into words. A figure or a date on the page always comes from its own field, never from here.
"""
import json
import re

import offer
import project_plan as P

NOTE_TYPE = "projektnotiz"          # change log: the goal and other lines of the project note that have no field of their own in the database
SKIP = ("id", "projekt_id", "created", "changed", "position", "board_position", "objective_note", "deleted", "geaendert", "erstellt", "geloescht", "notiz_pfad", "kal_key", "kalender_id", "frueher", "nr", "quelle",
        "snapshot", "xml", "document_id", "spalte", "log_id", "parent_nr", "erledigt", "source_path", "source_place", "payload", "invoice_line_id")
WORDS = {"own": "Eigene", "partner": "Partner", "client": "Kunde", "waiting": "wartet", "paused": "Pause", "none": "wird nicht berechnet", "time": "nach Stunden", "lead": "Verantwortung", "contribute": "Mitarbeit",
         "advise": "Beratung", "observe": "Beobachtung", "draft": "Entwurf", "sent": "verschickt", "accepted": "angenommen", "rejected": "abgelehnt", "issued": "gestellt", "paid": "bezahlt", "cancelled": "storniert",
         "closed": "erledigt", "offen": "offen", "erledigt": "erledigt", "hour": "Stunde", "day": "Tag", **P.CHOICES, **P.STATUS, **P.RATING, **P.LOG_KINDS}
# Where a word means something else in one field, the pages say this
VALUES = {("strand", "status"): {"active": "läuft", "waiting": "wartet", "paused": "Pause", "done": "fertig"},
          ("team_member", "level"): {"board": "Gremium", "lead": "Leitung", "team": "Projektteam", "unit": "Fachbereich", "outside": "Außerhalb"},
          ("goal", "level"): {"output": "Ergebnis", "outcome": "Nutzen", "impact": "Langfristiger Nutzen"}, ("evaluation", "kind"): {"interim": "Zwischenbericht", "final": "Abschluss", "follow_up": "Nachbetrachtung"},
          ("work_package", "kind"): {"package": "Arbeitspaket", "category": "Kategorie"}, ("contract", "kind"): {"fixed": "Festpreis", "packages": "Nach Paketen", "time": "Nach Aufwand", "framework": "Rahmenvertrag"},
          ("contract", "step"): {"offer": "Angebot", "order": "Beauftragt", "delivery": "In Arbeit", "acceptance": "Abgenommen", "closed": "Abgeschlossen"},
          ("contract", "tender_kind"): {"direct": "Direktauftrag", "negotiated": "Verhandlungsvergabe", "restricted": "Beschränkte Ausschreibung", "open": "Öffentliche Ausschreibung", "eu": "EU-weites Verfahren", "framework": "Abruf aus Rahmenvertrag"}}
HIDDEN = {"prices": "Betrag je Paket", "schedule": "Zeitplan", "optional": "Optionale Pakete", "team": "Team"}       # parts of the offer, SHOW in project-window.js
FIELDS = {"phase": "Status", "kunde_id": "Kunde", "erkennung": "Termin-Stichwörter", "titel": "Titel", "beginn": "Beginn", "ende": "Ende", "ort": "Ort", "paused": "Pausiert", "frist": "Frist", "mitbringen": "Ich bringe ein",
          "erwarten": "Ich erwarte", "notiz": "Notiz", "waiting": "Wartet", "progress_percent": "Fortschritt in %", "price_cents": "Preis", "done_on": "Fertig am", "reached_on": "Erreicht am", "original_due_on": "Ursprünglicher Termin",
          "ended_on": "Gilt bis", "issued_on": "Datum", "state": "Spalte", "person_id": "Person", "result": "Ergebnis", "unit": "Einheit", "baseline": "Ausgangswert", "target": "Zielwert", "target_group": "Für wen",
          "decided_by_id": "Abnahme durch", "accepted_by_id": "Abnahme durch", "approved_by_id": "Freigegeben von", "approved_on": "Freigegeben am", "collected_by": "Erhoben von", "source": "Quelle", "rhythm": "Rhythmus",
          "funding_code": "Förderkennzeichen", "offer_hide": "Im Angebot ausgeblendet", "offer_template": "Gestaltung des Angebots", "internal_rate_cents": "Interner Satz", "rolle": "Rolle", "legal_form": "Vertragsart",
          "vat_note": "Grund ohne Umsatzsteuer", "bill_vat_id": "Umsatzsteuer-ID", "bill_unit": "Abteilung oder Amt", "due_time": "Uhrzeit", "period_from": "Zeitraum von", "period_to": "Zeitraum bis",
          "show_lessons": "Erfahrungen aufnehmen", "shown": "In der Präsentation zeigen", "ordered_on": "Beauftragt am", "client_id": "Kunde", "folder": "Ordner", "billable": "Abrechenbar", "signed_on": "Unterschrieben am",
          "accepted_on": "Abgenommen am", "termin_id": "Termin", "geplant": "Geplant für", "priority": "Priorität", "recorded_on": "Datum", "organisation_id": "Organisation", "amount_cents": "Betrag", "file_path": "Datei", "planned_is_estimate": "Geschätzt",
          "hidden": "Ausgeblendet", "minutes_per_day": "Stunden je Tag", "minutes": "Stunden",
          "extra_days": "Zusätzliche Tage", "extra_cents": "Zusätzlicher Preis", "confirmed_on": "Bestätigt am"}          # the last three, "waiting" and "rolle": only in lines written before 2.6.0
OWN = {("contract", "kind"): "Abgerechnet wird", ("rate", "cents"): "Satz", ("termin", "projekt_id"): "Projekt"}       # these need another word than the same field elsewhere
REFS = {"milestone_id": "milestone", "strand_id": "strand", "package_id": "work_package", "parent_id": "work_package", "contract_id": "contract", "goal_id": "goal", "indicator_id": "indicator", "rate_id": "rate"}
# Rows that only connect two records: what a new or removed connection is called, and the field with the other end
LINKS = {"package_dependency": ("Beginnt nach", "predecessor_id"), "package_member": ("Mitarbeit", "person_id"), "goal_package": ("Arbeitspaket", "package_id"), "task_strand": ("Strang", "strand_id"),
         "beteiligt": ("Am Projekt beteiligt", "person_id")}           # the last two: lines written before 2.7.0 and 2.6.0
NAMES = ("name", "text", "titel")


def _show(k, table, field, x):
    """A stored value in the words of the pages, and whether it is a word, a number or a day of the app: then the English pages translate it."""
    if x in (None, ""):
        return "", True
    if field in REFS or field == "predecessor_id":
        r = P._row(k, "contract" if (table, field) == ("contract", "parent_id") else REFS.get(field, "work_package"), {"id": x}) or {}
        return P._line(r.get("name") or r.get("text") or r.get("label"), 80), False
    if field == "termin_id":
        return k.name_of("termin", x), False
    if field in ("kunde_id", "client_id", "organisation_id"):
        return k.name_of("organisation", x), False
    if field == "projekt_id":
        return k.name_of("projekt", x), False
    if field.endswith("_id") and field != "bill_vat_id" or field == "collected_by":
        return k.name_of("person", x, deleted=True), False
    if field == "phase":
        return x, True
    if field.endswith("_cents") or field == "cents":
        return offer.money(x), True
    if field in ("minutes", "minutes_per_day"):
        return P._num(round(x / 60, 2)), True
    if field in ("optional", "waiting", "paused", "shown", "billable", "hidden", "show_lessons", "planned_is_estimate"):
        return "ja" if x else "nein", True
    if isinstance(x, (int, float)):
        return P._num(x), True
    x = str(x)
    if len(x) >= 10 and x[4:5] == "-" and x[7:8] == "-" and x[:4].isdigit() and field not in NAMES:
        return P._day(x) + (", %s Uhr" % x[11:16] if len(x) >= 16 else ""), True
    if field == "offer_hide":
        return ", ".join(HIDDEN.get(y, y) for y in x.split(",") if y), False
    if field == "offer_template":
        return x.rsplit("/", 1)[-1], False
    kind = P.TABLES.get(table, {}).get(field)
    word = (VALUES.get((table, field)) or WORDS).get(x) if (kind or "choice:").startswith("choice:") and field not in NAMES else None
    return (word, True) if word else (P._line(x, 160), False)


def _title(k, table, row):
    return P._line(k.name_of("person", row["person_id"], deleted=True) if table in ("team_member", "beteiligt") else row.get("name") or row.get("text"), 80)


def _changes(k, table, old, new):
    """[label, old value, new value, word of the app?] of the fields people know."""
    out = []
    for f, x in new.items():
        label = OWN.get((table, f)) or FIELDS.get(f) or P.FIELD_LABELS.get(f)
        if (f in SKIP and (table, f) not in OWN) or f.startswith("_") or not label or f not in old or (old[f] or "") == (x or "") or (table == "time_entry" and f == "days"):
            continue
        (a, w), (b, v) = _show(k, table, f, old[f]), _show(k, table, f, x)
        if a != b:
            out.append([label, a, b, w and v])
    for f, label, name in (("_alias", "Weitere Namen", str), ("_links", "Teilnehmende", lambda x: k.name_of("person", x))):
        a, b = (", ".join(name(y) for y in d.get(f) or [] if not isinstance(y, dict)) for d in (old, new))
        if f in old and f in new and a != b:
            out.append([label, P._line(a, 160), P._line(b, 160), False])
    return out


def _empty(k, table):
    """What a new row holds before anybody enters something."""
    return {**{c[1]: (c[4] or "").strip("'") for c in k.db.execute("PRAGMA table_info(%s)" % table)}, **({"vat_percent": "19"} if table in ("contract", "project_plan") else {})}


def _row_changes(k, text, table, key, old, new):
    """One row of a step of the project plan, None stands for a row that was not there."""
    if table in LINKS and not (old and new):
        label, f = LINKS[table]
        x = _show(k, table, f, (new or old or {}).get(f))[0]
        mine = [[label, x if old else "", x if new else "", False]] if x and x not in text else []
        role = (new or {}).get("rolle") if table == "beteiligt" else ""
        return mine + ([["Rolle", "", role, False]] if role else [])
    if table not in P.TABLES or table == "log_entry" and not old or not new:
        return _changes(k, table, old, new) if old and new else []
    if old and not old.get("deleted") and new.get("deleted"):
        name = _title(k, table, new)
        return [[P.LABELS[table], name, "", False]] if name and name not in text else []
    if old:
        return _changes(k, table, old, new)
    base, name, day = _empty(k, table), _title(k, table, new), (new.get("created") or "")[:10]
    if new.get("contract_id") and not (P._row(k, "contract", {"id": new["contract_id"]}) or {}).get("parent_id") and table != "work_package":
        base["contract_id"] = new["contract_id"]          # nothing to tell where a project has only its main contract
    first = [[P.LABELS[table], "", name, False]] if name and name not in text and table != "contract" else []
    return first + _changes(k, table, {f: "" for f, x in new.items() if x not in (None, "") and (P._num(x) if isinstance(x, (int, float)) else str(x)) not in (base.get(f), text.split(": ", 1)[-1]) and f not in NAMES and f not in key and not (day and x == day)},
                            new)


def _words(k, r, old, new):
    """One line of the change log as (text, changes). A change is [label, old, new, word of the app?, record it belongs to]."""
    typ, text = r["typ"], re.sub(r"\s*#zusage\b", "", r["text"])
    if typ == P.LOG_TYPE:
        before = {(t, json.dumps(key, sort_keys=True)): x for t, key, x in old.get("rows") or []}
        L = [(t, x or b, _row_changes(k, text, t, key, b, x)) for t, key, x, b in ((t, key, x, before.get((t, json.dumps(key, sort_keys=True)))) for t, key, x in new.get("rows") or [])]
        L = [x for x in L if x[2]]
        several = len(L) > 1
        out = []
        for t, row, C in L:
            name = _title(k, t, row) if several and t not in LINKS and t != "projekt" else ""
            out += [c + ["" if name in text or c[2 if c[2] else 1] == name else name] for c in C]
        return text, [c for i, c in enumerate(out) if c not in out[:i]]
    if typ == NOTE_TYPE:
        return text, [[f, P._line(old.get(f), 160), P._line(x, 160), False, ""] for f, x in new.items()]
    if typ in ("projekt", "termin"):
        word = "Projekt" if typ == "projekt" else "Termin"
        name = new.get("name") or new.get("titel") or old.get("name") or old.get("titel") or ""
        if text.startswith((word + " ", "Übernahme aus ")) or r["aktion"] in ("gelöscht", "wiederhergestellt"):
            text = "%s %s%s" % (word, r["aktion"], ": " + name if typ == "termin" and name else "")
        if typ == "termin" and not old:
            old = {"beginn": ""}
        return text, [c + [""] for c in _changes(k, typ, old, new)] if old and r["aktion"] not in ("gelöscht", "wiederhergestellt") else []
    return text, [c + [""] for c in _changes(k, typ, old, new)] if old.get("text") else []


def _own(rows):
    """Creating an entry of the log is no news of its own, the entry stands in the list itself."""
    rows = [(t, x) for t, _, x in rows if t != "project_plan"]           # the first entry of a project creates its plan as well
    return bool(rows) and all(t == "log_entry" and x and not x.get("deleted") for t, x in rows)


def _linked(r, old, new):
    """(Number, field) of the task this step only puts into a package or a strand, for a new task that is part of creating it."""
    L, was = new.get("rows") or [], {t: x for t, _, x in old.get("rows") or []}
    if r["typ"] != P.LOG_TYPE or len(L) != 1 or L[0][0] != "aufgabe" or not L[0][2] or not was.get("aufgabe"):
        return "", ""
    f = next((f for f in ("package_id", "strand_id") if L[0][2].get(f) and L[0][2][f] != was["aufgabe"].get(f)), "")
    return ("A-%s" % L[0][1]["nr"], f) if f else ("", "")


def _states(k, pid):
    """The state people wrote („Wo stehen wir?“) with its day. Every wording is kept in current_state."""
    out, was, ends = [], "", []
    for x in P._rows(k, "SELECT text, stated_on, created, deleted FROM current_state WHERE projekt_id = ? ORDER BY stated_on, created, rowid", pid):
        day, at = x["stated_on"], x["created"] or ""
        out.append({"id": "", "nr": 0, "at": at[:16] if at[:10] == day else day, "kind": "auto", "text": "Stand geändert" if was else "Stand festgehalten",
                    "changes": [["Stand", P._line(was, 160), P._line(x["text"], 160), False, ""]], "undone": False})
        was, gone = x["text"], x["deleted"]
        if gone and gone not in ends:
            ends.append(gone)
            out.append({"id": "", "nr": 0, "at": gone[:16], "kind": "auto", "text": "Stand entfernt", "changes": [], "undone": False})
    return out


def rows(k, project, limit=2000):
    """Newest first: {"id", "nr", "at", "kind", "text", "changes", "undone"}. kind "auto" is a change work/place noted by itself."""
    pid = P.project_id(k, project)
    out, mark, link = [], '"%s"' % pid, None
    for r in k.db.execute("SELECT * FROM protokoll WHERE aktion <> 'zurückgenommen' AND ((typ IN (?, ?, 'projekt') AND ref_id = ?) OR (typ = 'termin' AND ref_id <> '' AND (instr(vorher, ?) OR instr(nachher, ?)))"
                          " OR (typ = 'aufgabe' AND nachher IS NOT NULL AND (instr(vorher, ?) OR instr(nachher, ?)))) ORDER BY nr DESC LIMIT ?", (P.LOG_TYPE, NOTE_TYPE, pid, mark, mark, mark, mark, limit)):
        r = dict(r)
        old, new = json.loads(r["vorher"] or "{}") or {}, json.loads(r["nachher"] or "{}") or {}
        if r["typ"] == P.LOG_TYPE and r["aktion"] == "angelegt" and _own(new.get("rows")):
            continue
        text, changes = _words(k, r, old, new)
        if r["typ"] in ("projekt", "termin") and text.startswith(("Projekt geändert", "Termin geändert")) and not changes:
            continue                        # saved without a change people can see
        if r["typ"] == "aufgabe" and r["aktion"] == "angelegt" and link and link[0] == r["ref_id"] and link[1][:16] >= r["zeit"][:16] and not out[-1]["undone"] and out[-1]["nr"] == link[2]:
            out.pop()                       # a new task and its package or strand are one step for people
            changes = [link[3]]
        task, f = _linked(r, old, new) if not r["zurueck"] else ("", "")
        if task:
            link = (task, r["zeit"], r["nr"], ["Arbeitspaket" if f == "package_id" else "Strang", "", _show(k, "aufgabe", f, new["rows"][0][2][f])[0], False, ""])
        elif r["typ"] != "aufgabe":
            link = None
        out.append({"id": "", "nr": r["nr"], "at": r["zeit"][:16], "kind": "auto", "text": text, "changes": changes[:30], "undone": bool(r["zurueck"])})
    out += _states(k, pid)
    for x in P._rows(k, "SELECT id, number, kind, text, recorded_on, created FROM log_entry WHERE projekt_id = ? AND deleted IS NULL", pid):
        day = x["recorded_on"] or (x["created"] or "")[:10]
        out.append({"id": x["id"], "nr": x["number"], "at": x["created"][:16] if (x["created"] or "")[:10] == day else day, "kind": x["kind"], "text": x["text"], "changes": [], "undone": False})
    return sorted(out, key=lambda x: (x["at"], x["nr"]), reverse=True)         # limit cuts changes only, never what people wrote


def latest(k, project, n=3):
    """The last news for the overview of the project."""
    return [x for x in rows(k, project, n + 12) if not x["undone"]][:n]


def as_text(k, project, days=30, today=None):
    """The log of the last days as lines, material for a summary by the AI."""
    import datetime as dt
    since = ((dt.date.fromisoformat(today) if today else dt.date.today()) - dt.timedelta(days=days)).isoformat()
    out = []
    for x in rows(k, project, 300):
        if x["at"][:10] < since or x["undone"]:
            continue
        more = "; ".join("%s%s: %s → %s" % (of and of + ", ", a, b or "leer", c or "leer") for a, b, c, _, of in x["changes"])
        out.append("- %s, %s: %s%s" % (P._day(x["at"]), P.LOG_KINDS.get(x["kind"], "Änderung am Projekt"), x["text"], " (%s)" % more if more else ""))
    return "\n".join(out)
