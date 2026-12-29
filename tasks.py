"""Tasks (from 2.7.0). The database is the only source: text, state, dates, project and people of a task stand there and nowhere else.

A promise is a task with people: "gets" is waiting for it, "does" will do it, "about" is only mentioned in the text. When nobody "does" it, the
user does it. A line in a note is where a task was written first, and work/place keeps this line up to date. A new line in a note is read once
and gets a number, afterwards the note is not asked again (tasks_note.py). Every change passes save() and can be taken back with undo().
"""
import datetime as dt
import json
import re

OPEN, CLOSED = ("offen", "in Arbeit", "wartet"), ("erledigt", "freigegeben")
STATES = OPEN + CLOSED + ("entfallen",)
ROLES = ("does", "gets", "about")
COMPUTED = ("backlog", "woche", "next_week")          # columns of the board that follow from the dates and are never stored with a task
ME = []                              # names of the user (setting "self_names", filled by cockpit.load_config). Who does a task alone waits for nobody.
FIELDS = ("text", "status", "projekt_id", "package_id", "strand_id", "parent_nr", "log_id", "document_id", "frist", "geplant", "spalte", "board_position", "priority", "erledigt", "geloescht")
QUIET = ("board_position", "document_id", "geaendert", "spalte")          # a change of these alone is no news
ABOUT_EXISTING = "(target_table IN ('aufgabe','termin') AND target_id IS NOT NULL)"        # suggestions that do not create anything: the same task, a project for a task or meeting
LIVE = "geloescht IS NULL AND status IN ('offen','in Arbeit','wartet')"
SELECT = "SELECT a.*, l.text AS entry, d.path AS pfad, p.name AS projekt FROM aufgabe a LEFT JOIN log_entry l ON l.id = a.log_id LEFT JOIN document d ON d.id = a.document_id LEFT JOIN projekt p ON p.id = a.projekt_id AND p.geloescht IS NULL"
NUMBER = re.compile(r"\s*A-(\d+)\s*")


def now():
    return dt.datetime.now().isoformat(timespec="seconds")


def number(tid):
    """12 out of 12 or „A-12“, otherwise None."""
    m = NUMBER.fullmatch(str(tid or ""))
    return int(m.group(1)) if m else tid if isinstance(tid, int) else None


def full(r, folk):
    """A row of SELECT as the app uses it. A task that only says until when an entry of the log has to be cleared has no text of its own."""
    r = dict(r)
    entry = r.pop("entry") or ""
    return dict(r, text=r["text"] or entry, own_text=bool(r["text"]), pfad=r["pfad"] or "", projekt=r["projekt"] or "", people=folk)


def get(k, tid):
    """One task with its note ("pfad"), its project ("projekt") and its people ("people": [{person_id, name, role}])."""
    nr = number(tid)
    r = k.db.execute(SELECT + " WHERE a.nr = ?", (nr,)).fetchone() if nr else None
    return full(r, people(k, nr)) if r else None


def people(k, nr=None):
    """People of one task, without a number of all tasks as {number: [...]}. The user is left out as "does" and "gets": nobody named means the user."""
    out, me = {}, {n.casefold() for n in ME}
    for r in k.db.execute("SELECT t.aufgabe_nr, t.person_id, t.role, p.name FROM task_person t JOIN person p ON p.id = t.person_id AND p.geloescht IS NULL %s ORDER BY t.role, p.name" % ("WHERE t.aufgabe_nr = ?" if nr else ""), (nr,) if nr else ()):
        if r["role"] == "about" or r["name"].casefold() not in me:
            out.setdefault(r["aufgabe_nr"], []).append({"person_id": r["person_id"], "name": r["name"], "role": r["role"]})
    return out.get(nr, []) if nr else out


def rows(k, closed=False, where="", args=(), bin=False):
    """Tasks by due date. bin=True brings the deleted ones as well. closed=True brings the finished ones as well. Tasks of a deleted project are left out until it comes back."""
    P = people(k)
    sql = SELECT + " WHERE %s(a.projekt_id IS NULL OR p.id IS NOT NULL)%s%s ORDER BY a.status IN ('erledigt','freigegeben','entfallen'), a.frist = '', a.frist, a.nr DESC" % (
        "" if bin else "a.geloescht IS NULL AND ",
        "" if closed else " AND a.status IN ('offen','in Arbeit','wartet')", " AND " + where if where else "")
    return [full(r, P.get(r["nr"], [])) for r in k.db.execute(sql, args)]


def names(task, role):
    return [p["name"] for p in task["people"] if p["role"] == role]


def is_mine(task):
    """Does the user do it? Nobody named means yes."""
    return not names(task, "does")


def is_promise(task):
    return bool(names(task, "does") or names(task, "gets"))


def week_end(day):
    """Friday of the week that is planned: at the weekend it is the coming one."""
    return day + dt.timedelta(days=(4 - day.weekday()) % 7)


def periods(today):
    """The periods after today, each beginning where the one before ends: this week, next week, the rest of the month, the rest of the year.
    Board, "Heute" and the cards read them from here. At the weekend "this week" is the coming one."""
    day, out = today, []
    for name in ("week", "next", "month", "year"):
        first = day + dt.timedelta(days=1)
        if name in ("week", "next"):
            last = week_end(today) + dt.timedelta(days=2 if name == "week" else 9)
        else:
            last = dt.date(first.year + (name == "year" or first.month == 12), 1 if name == "year" else first.month % 12 + 1, 1) - dt.timedelta(days=1)
        out.append({"id": name, "from": first.isoformat(), "to": last.isoformat()})
        day = last
    return out


def period(day, today):
    """Period of a day (ISO): "today" (also what is past), one of periods() or "later"."""
    return "today" if day <= today.isoformat() else next((p["id"] for p in periods(today) if day <= p["to"]), "later")


def day(t):
    """The day a task is on: the planned day, otherwise the due date. The same rule as taskDay in the interface."""
    return t.get("sched") or t.get("due") or ""


def late(t, today):
    """Overdue: the due date has passed and no planned day from today on is set. The same rule as taskLate in the interface."""
    return bool(t.get("due")) and t["due"] < today and (t.get("sched") or "") < today


def due_now(t, today):
    """The due date is today and the task was not moved to a later day."""
    return t.get("due") == today and (t.get("sched") or "") <= today


def column(task, cols, today):
    """Column of the board with all tasks. It follows from the state and the dates; only a column of one's own is kept in "spalte"."""
    ids = {c["id"]: c for c in cols}
    of_role = lambda role: next((c["id"] for c in cols if c.get("role") == role), None)
    own = ids.get(task["spalte"])
    role = {"in Arbeit": "arbeit", "wartet": "wartet"}.get(task["status"], "")
    if own and (own.get("role") or "") == role:
        return own["id"]
    if role and of_role(role):
        return of_role(role)
    day = task["geplant"] or task["frist"]
    near = period(day, today) if day else ""
    if near in ("today", "week") and "woche" in ids:
        return "woche"
    if near == "next" and "next_week" in ids:
        return "next_week"
    return "backlog" if "backlog" in ids else cols[0]["id"]


def to_column(task, col, cols, today):
    """What dragging a task to a column changes, for save()."""
    c = next((x for x in cols if x["id"] == col), None)
    if not c:
        return {}
    out = {"status": {"arbeit": "in Arbeit", "wartet": "wartet"}.get(c.get("role"), "offen"), "spalte": "" if col in COMPUTED else col}
    day = task["geplant"] or task["frist"]
    near = period(day, today) if day else ""
    if col == "woche" and near not in ("today", "week"):
        out["geplant"] = week_end(today).isoformat()
    elif col == "next_week" and near != "next":
        out["geplant"] = (week_end(today) + dt.timedelta(days=7)).isoformat()
    elif col == "backlog" and task["geplant"]:
        out["geplant"] = ""                     # a due date stays: it is a fact, the planned day is a decision
    return out


# ------------------------------------------------------------------ writing
def _day(k, v, label):
    v = str(v or "").strip()
    try:
        return dt.date.fromisoformat(v).isoformat() if v else ""
    except ValueError:
        raise k.Error("%s bitte als JJJJ-MM-TT" % label)


def _check(k, data, old):
    out = {}
    for f, v in data.items():
        if f in ("frist", "geplant"):
            v = _day(k, v, "Frist" if f == "frist" else "Geplanter Tag")
        elif f == "text":
            v = re.sub(r"\s+", " ", str(v or "")).strip()[:500]
            if len(v) < 2:
                raise k.Error("Bitte einen Text eintragen")
        elif f == "status" and v not in STATES:
            raise k.Error("Unbekannter Stand: %s" % v)
        elif f == "priority" and v not in ("", "low", "medium", "high"):
            raise k.Error("Unbekannte Priorität.")
        elif f == "strand_id" and v:
            was = old or {}
            home = data.get("projekt_id") or was.get("projekt_id")
            if not k.db.execute("SELECT 1 FROM strand WHERE id = ? AND projekt_id = ? AND deleted IS NULL", (v, home)).fetchone():
                raise k.Error("Diesen Strang gibt es in dem Projekt nicht. Bitte neu laden.")
            if was.get("package_id") and home == was["projekt_id"]:
                raise k.Error("Die Aufgabe steht in einem Arbeitspaket und gehört zu dessen Strang.")
        elif f == "projekt_id":
            v = v or None
            if v and not k.name_of("projekt", v):
                raise k.Error("Projekt nicht gefunden")
        elif f not in FIELDS:
            raise k.Error("Unbekanntes Feld: %s" % f)
        out[f] = v
    if "projekt_id" in out and old and out["projekt_id"] != old["projekt_id"]:         # package, strand and entry belong to the project before
        out.update({f: None for f in ("package_id", "strand_id", "parent_nr", "log_id") if f not in out})
    if "status" in out:
        if out["status"] in CLOSED:
            out.setdefault("erledigt", (old or {}).get("erledigt") or now())
            out["spalte"] = ""
        elif out["status"] != "entfallen":
            out["erledigt"] = None
    return out


def new_numbers(k, n):
    """n numbers nobody had before, also no deleted task."""
    r = k.db.execute("SELECT v FROM meta WHERE k = 'nr_aufgabe'").fetchone()
    first = max(int(r[0]) if r and str(r[0]).isdigit() else 0, k.db.execute("SELECT max(nr) FROM aufgabe").fetchone()[0] or 0) + 1
    k.db.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('nr_aufgabe', ?)", (str(first + n - 1),))
    return list(range(first, first + n))


def snapshot(k, nr):
    r = k.db.execute("SELECT * FROM aufgabe WHERE nr = ?", (nr,)).fetchone()
    return dict(r, _people=sorted([x["person_id"], x["role"]] for x in k.db.execute("SELECT person_id, role FROM task_person WHERE aufgabe_nr = ?", (nr,)))) if r else None


def _write(k, nr, cols, folk=None):
    if cols:
        k.db.execute("UPDATE aufgabe SET %s, geaendert = ? WHERE nr = ?" % ", ".join("%s = ?" % f for f in cols), list(cols.values()) + [now(), nr])
    if "package_id" in cols or "geloescht" in cols:             # a subtask always stands in the package of its task
        k.db.execute("UPDATE aufgabe SET parent_nr = NULL WHERE parent_nr = ? AND (package_id IS NOT (SELECT package_id FROM aufgabe WHERE nr = ?) OR (SELECT geloescht FROM aufgabe WHERE nr = ?) IS NOT NULL)", (nr, nr, nr))
    if folk is not None:
        k.db.execute("DELETE FROM task_person WHERE aufgabe_nr = ?", (nr,))
        for person, role in folk:
            if k.get("person", person):
                k.db.execute("INSERT OR IGNORE INTO task_person VALUES (?, ?, ?)", (nr, person, role))


def from_names(k, data):
    """What people type, with names for the project and the people, as save() needs it. Used by the form and the command line."""
    s = lambda f: re.sub(r"\s+", " ", str(data.get(f) or "")).strip()
    out = {f: s(f) for f in ("text", "frist", "geplant", "status", "priority") if f in data}
    if "strand" in data:
        out["strand_id"] = s("strand") or None
    if "projekt" in data:
        p = k.find(s("projekt"), "projekt")[1] if s("projekt") else None
        if s("projekt") and not p:
            raise k.Error("Projekt nicht gefunden: " + s("projekt"))
        out["projekt_id"] = p and p["id"]
    folk = {}
    for f, role in (("macht", "does"), ("bekommt", "gets"), ("betrifft", "about")):
        if f in data:
            folk[role] = []
            for n in data[f] if isinstance(data[f], list) else re.split(r"\s*;\s*", s(f)):
                p = k.find(str(n), "person")[1] if str(n).strip() else None
                if str(n).strip() and not p:
                    raise k.Error("Person nicht gefunden: %s. Lege sie zuerst an." % n)
                folk[role] += [p["id"]] if p else []
    if folk:
        out["people"] = folk
    return out


def open_state(k, does):
    """State of an open task by who does it (ids of people): somebody else means waiting."""
    me = {"", *(n.casefold() for n in ME)}
    return "wartet" if any(k.name_of("person", p).casefold() not in me for p in does if p) else "offen"


def save(k, data, tid=None, say=""):
    """Create (tid=None) or change a task, in one transaction with its entry in the change log. data: FIELDS, "pfad" (path of the note) and
    "people" {role: [ids]}, where a role that is missing stays. Without a state in data an open task that somebody else does from now on is
    waited for, and one that comes back to the user is open again. Returns „A-12“."""
    data = dict(data)
    folk = data.pop("people", None)
    nr = number(tid)
    with k.lock, k._tx():
        if "pfad" in data:
            data["document_id"] = k.document(data.pop("pfad"))
        old = snapshot(k, nr) if nr else None
        if tid is not None and not old:
            raise k.Error("Aufgabe nicht gefunden: %s" % tid)
        cols = _check(k, data, old)
        if old is None:
            nr = nr or new_numbers(k, 1)[0]
            cols.setdefault("status", "offen")
            if not cols.get("text"):
                raise k.Error("Bitte einen Text eintragen")
            k.db.execute("INSERT INTO aufgabe (nr, text, erstellt) VALUES (?, ?, ?)", (nr, cols["text"], now()))
        if folk is not None:
            have = [x for x in (old or {}).get("_people") or [] if x[1] not in folk]
            folk = have + [[p, r] for r in ROLES for p in dict.fromkeys(folk.get(r) or ())]
            if "status" not in data:
                was, new = (open_state(k, [p for p, role in L if role == "does"]) for L in ((old or {}).get("_people") or [], folk))
                if was != new and (old or {}).get("status", "offen") == was:
                    cols.update(status=new, spalte="")
        _write(k, nr, {f: v for f, v in cols.items() if old is None or old[f] != v}, folk)
        log(k, nr, old, snapshot(k, nr), say)
    return "A-%d" % nr


def delete(k, tid):
    """Into the bin of the database. The tasks below move up, like in a note."""
    nr = number(tid)
    with k.lock, k._tx():
        old = snapshot(k, nr) if nr else None
        if not old:
            raise k.Error("Aufgabe nicht gefunden: %s" % tid)
        _write(k, nr, {"geloescht": now()})
        log(k, nr, old, snapshot(k, nr))


def restore(k, tid):
    with k.lock, k._tx():
        nr = number(tid)
        old = snapshot(k, nr)
        if not old or not old["geloescht"]:
            return
        _write(k, nr, {"geloescht": None})
        log(k, nr, old, snapshot(k, nr))


def log(k, nr, old, new, say=""):
    """What happened to a task, for the change log and the log of its project. old=None: new."""
    seen = lambda x: {f: v for f, v in (x or {}).items() if f not in QUIET}
    if old and seen(old) == seen(new):
        return
    home, a = new["projekt_id"], old or {}
    if old is None:
        action, text = "angelegt", "Aufgabe angelegt: "
    elif bool(old["geloescht"]) != bool(new["geloescht"]):
        action, text = ("gelöscht", "Aufgabe gelöscht: ") if new["geloescht"] else ("wiederhergestellt", "Aufgabe wiederhergestellt: ")
    elif a["projekt_id"] != home:
        action, text = "geändert", "Aufgabe gehört jetzt zu „%s“: " % k.name_of("projekt", home) if home else "Aufgabe gehört zu keinem Projekt mehr: "
    elif a["status"] != new["status"] and "erledigt" in (a["status"], new["status"]) and new["status"] != "freigegeben":
        action, text = "geändert", "Aufgabe erledigt: " if new["status"] == "erledigt" else "Aufgabe wieder geöffnet: "
    else:
        action, text = "geändert", "Aufgabe geändert: "
    k._log("aufgabe", "A-%d" % nr, action, (say or text + get(k, nr)["text"])[:300], old, new)


def undo(k, entry):
    """Take back one entry of the change log about a task."""
    nr, before, after = number(entry["ref_id"]), json.loads(entry["vorher"] or "null"), json.loads(entry["nachher"] or "null")
    cur = snapshot(k, nr) if nr else None
    if not after or not cur or "_people" not in after:
        raise k.Error("Dieser Eintrag lässt sich hier nicht zurücknehmen")
    seen = lambda x: {f: v for f, v in x.items() if f not in QUIET}
    if seen(cur) != seen(after):
        raise k.Error("Seitdem hat sich die Aufgabe wieder geändert. Nimm zuerst die späteren Änderungen zurück.")
    with k._tx():
        if before is None:
            _write(k, nr, {"geloescht": now()})
        else:
            back = {f: before[f] for f in FIELDS if f in before and f not in QUIET}
            for f, table, gone in (("projekt_id", "projekt", "geloescht"), ("package_id", "work_package", "deleted"), ("strand_id", "strand", "deleted"), ("log_id", "log_entry", "deleted")):
                if back.get(f) and not k.db.execute("SELECT 1 FROM %s WHERE id = ? AND %s IS NULL" % (table, gone), (back[f],)).fetchone():
                    back[f] = None              # was deleted meanwhile
            if back.get("parent_nr") and not k.db.execute("SELECT 1 FROM aufgabe WHERE nr = ? AND package_id = ? AND geloescht IS NULL", (back["parent_nr"], back.get("package_id"))).fetchone():
                back["parent_nr"] = None
            _write(k, nr, back, before["_people"])
        k.db.execute("UPDATE protokoll SET zurueck = ? WHERE nr = ?", (now(), entry["nr"]))
        k._log("aufgabe", entry["ref_id"], "zurückgenommen", "Zurückgenommen: " + entry["text"], cur, snapshot(k, nr))


def finished(k, days=14, n=15):
    """Finished lately, newest first (column „Erledigt“ of the board)."""
    since = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    L = rows(k, True, "a.status IN ('erledigt','freigegeben') AND a.erledigt >= ?", (since,))
    return [{"nr": "A-%d" % r["nr"], "text": r["text"], "erledigt": r["erledigt"], "projekt": r["projekt"]} for r in sorted(L, key=lambda r: (r["erledigt"], r["nr"]), reverse=True)[:n]]


def board_numbers(k, today):
    """Finished this week and the week before, and the days from „in Arbeit“ to finished of the last 90 days. Computed from the tasks and the change log."""
    monday = today - dt.timedelta(days=today.weekday())
    count = lambda a, b: k.db.execute("SELECT count(*) FROM aufgabe WHERE geloescht IS NULL AND status IN ('erledigt','freigegeben') AND erledigt >= ? AND erledigt < ?", (a.isoformat(), b.isoformat())).fetchone()[0]
    began, days = {}, []
    for r in k.db.execute("SELECT ref_id, min(zeit) FROM protokoll WHERE typ = 'aufgabe' AND zurueck IS NULL AND nachher LIKE '%\"in Arbeit\"%' GROUP BY ref_id"):
        began[number(r[0])] = r[1]
    for r in k.db.execute("SELECT nr, erledigt FROM aufgabe WHERE geloescht IS NULL AND status IN ('erledigt','freigegeben') AND erledigt >= ?", ((today - dt.timedelta(days=90)).isoformat(),)):
        if began.get(r["nr"]) and began[r["nr"]] <= r["erledigt"]:
            days.append((dt.datetime.fromisoformat(r["erledigt"][:19]) - dt.datetime.fromisoformat(began[r["nr"]][:19])).total_seconds() / 86400)
    return {"week": count(monday, monday + dt.timedelta(days=7)), "before": count(monday - dt.timedelta(days=7), monday), "days": round(sum(days) / len(days), 1) if days else None}


# ------------------------------------------------------------------ people: merge
def move_person(k, old, new):
    """Two contacts are the same person. Returns what is needed to take it back."""
    L = [[r["aufgabe_nr"], r["role"], bool(k.db.execute("SELECT 1 FROM task_person WHERE aufgabe_nr = ? AND person_id = ? AND role = ?", (r["aufgabe_nr"], new, r["role"])).fetchone())]
         for r in k.db.execute("SELECT aufgabe_nr, role FROM task_person WHERE person_id = ?", (old,)).fetchall()]
    for nr, role, _ in L:
        k.db.execute("INSERT OR IGNORE INTO task_person VALUES (?, ?, ?)", (nr, new, role))
    k.db.execute("DELETE FROM task_person WHERE person_id = ?", (old,))
    return L


def move_person_back(k, L, old, new):
    for nr, role, both in L:
        if k.db.execute("SELECT 1 FROM task_person WHERE aufgabe_nr = ? AND person_id = ? AND role = ?", (nr, new, role)).fetchone():
            k.db.execute("INSERT OR IGNORE INTO task_person VALUES (?, ?, ?)", (nr, old, role))
            if not both:
                k.db.execute("DELETE FROM task_person WHERE aufgabe_nr = ? AND person_id = ? AND role = ?", (nr, new, role))
