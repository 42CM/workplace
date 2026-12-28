"""Third step of the upgrade (2.7.0): tasks, meetings and files. Called by upgrade.py inside its transaction.

  documents()    every path of a note or file stands once in document
  meetings()     the project of a meeting goes to meeting_project
  tasks()        three fields for the state become one, package and strand stand at the task, people with their part in task_person
  measures()     what the log wants done becomes a task that points to its entry

What stood in files next to the database (Zusagen.md, Veranstaltungen.md …) is read once by take_over.py after the start.
The text of the new tables is frozen here. upgradetest.py compares it with schema.py.
"""
import json
import re

import project_basics

STATES = "'offen','in Arbeit','wartet','erledigt','freigegeben','entfallen'"
CLOSED = ("erledigt", "freigegeben")
NEW = """
CREATE TABLE document (
  id TEXT PRIMARY KEY, path TEXT NOT NULL UNIQUE CHECK (length(trim(path)) > 0), created TEXT);
CREATE TABLE meeting_project (
  termin_id TEXT NOT NULL REFERENCES termin(id), projekt_id TEXT NOT NULL REFERENCES projekt(id), main INTEGER NOT NULL DEFAULT 1 CHECK (main IN (0,1)),
  PRIMARY KEY (termin_id, projekt_id));
CREATE TABLE aufgabe_new (
  nr INTEGER PRIMARY KEY, text TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'offen' CHECK (status IN (%s)),
  projekt_id TEXT REFERENCES projekt(id), package_id TEXT REFERENCES work_package(id), strand_id TEXT REFERENCES strand(id), parent_nr INTEGER REFERENCES aufgabe(nr),
  log_id TEXT REFERENCES log_entry(id), document_id TEXT REFERENCES document(id), frist TEXT NOT NULL DEFAULT '', geplant TEXT NOT NULL DEFAULT '',
  spalte TEXT NOT NULL DEFAULT '', board_position INTEGER NOT NULL DEFAULT 0, priority TEXT NOT NULL DEFAULT '', erstellt TEXT, erledigt TEXT, geaendert TEXT, geloescht TEXT,
  CHECK (package_id IS NULL OR strand_id IS NULL), CHECK (parent_nr IS NULL OR (parent_nr <> nr AND package_id IS NOT NULL)),
  CHECK (status = 'entfallen' OR (status IN ('erledigt','freigegeben')) = (erledigt IS NOT NULL)));
CREATE TABLE task_person (
  aufgabe_nr INTEGER NOT NULL REFERENCES aufgabe(nr), person_id TEXT NOT NULL REFERENCES person(id), role TEXT NOT NULL CHECK (role IN ('does','gets','about')),
  PRIMARY KEY (aufgabe_nr, person_id, role));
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
""" % STATES
GONE = {"ersetzt": "", "gelöscht": ""}                       # the same task stands elsewhere, or was deleted: to the bin
ENDED = {"archiviert": "entfallen", "abgesagt": "entfallen"}
OF_COLUMN = {"arbeit": "in Arbeit", "wartet": "wartet", "hold": "wartet"}         # columns the board starts with; columns of one's own: take_over.py
OF_BOARD = {"open": "offen", "active": "in Arbeit", "waiting": "wartet"}


def _rows(db, sql, *a):
    return [dict(r) for r in db.execute(sql, a)]


def _put(db, table, **v):
    db.execute("INSERT INTO %s (%s) VALUES (%s)" % (table, ", ".join(v), ", ".join("?" * len(v))), list(v.values()))


def document(db, path, now):
    """Id of a path, written down when it is new. None without a path."""
    path = (path or "").strip()
    if not path:
        return None
    r = db.execute("SELECT id FROM document WHERE path = ?", (path,)).fetchone()
    if r:
        return r[0]
    rid = project_basics.new_id("doc")
    _put(db, "document", id=rid, path=path, created=now)
    return rid


def documents(db, U, now):
    link = "document_id TEXT REFERENCES document(id)"
    for table, field in (("projekt", "notiz_pfad"), ("evidence", "file_path")):
        paths = {r["id"]: document(db, r[field], now) for r in _rows(db, "SELECT id, %s FROM %s ORDER BY id" % (field, table))}
        U.rebuild(db, table, (field,), add=(link,))
        for rid, d in paths.items():
            db.execute("UPDATE %s SET document_id = ? WHERE id = ?" % table, (d, rid))


def meetings(db, U, rep):
    here = {r["id"] for r in _rows(db, "SELECT id FROM projekt")}
    for r in _rows(db, "SELECT id, titel, projekt_id FROM termin WHERE projekt_id IS NOT NULL"):
        if r["projekt_id"] in here:
            _put(db, "meeting_project", termin_id=r["id"], projekt_id=r["projekt_id"], main=1)
        else:
            rep["left"].append({"what": "Projekt eines Termins, das es nicht mehr gibt", "of": r["titel"], "value": r["projekt_id"]})
    U.rebuild(db, "termin", ("projekt_id",))


def state_of(r):
    """(status, in the bin) out of status, state and spalte. The board of the project was the more exact one, then the column of all tasks."""
    if r["status"] in GONE:
        return "offen", True
    if r["status"] in ENDED:
        return ENDED[r["status"]], False
    if r["status"] == "erledigt":
        return ("freigegeben" if r["state"] == "approved" else "erledigt"), False
    return OF_BOARD.get(r["state"]) or OF_COLUMN.get(r["spalte"], "offen"), False          # „fehlt“ stays open: only people know


def promise(text, names):
    """„#zusage an Kim Muster: Bericht“ is ("Bericht", "gets"), with „von“ it is "does". names: how this person is written. No promise: (text, "about")."""
    m = re.search(r"(?<!\S)#zusage\b\s*(?:(an|von)\s+)?", text)
    if not m:
        return text, "about"
    rest = text[m.end():]
    name = next((n for n in sorted(names, key=len, reverse=True) if rest.casefold().startswith(n.casefold())), "")
    if not m.group(1) or not name:                   # nobody to assign it to: only the sign goes, the words stay
        return re.sub(r"\s+", " ", text[:m.start()] + re.sub(r"^#zusage\s*", "", text[m.start():])).strip() or text, "about"
    left = re.sub(r"\s+", " ", text[:m.start()] + " " + re.sub(r"^\s*[:,–-]\s*", "", rest[len(name):])).strip()
    return left or text, "gets" if m.group(1) == "an" else "does"


def tasks(db, U, rep, now):
    pack = {r["aufgabe_nr"]: r for r in _rows(db, "SELECT t.*, w.projekt_id, w.deleted FROM package_task t JOIN work_package w ON w.id = t.package_id")}
    strand = {r["aufgabe_nr"]: r["strand_id"] for r in _rows(db, "SELECT * FROM task_strand")}
    have = {t: {r["id"] for r in _rows(db, "SELECT id FROM " + t)} for t in ("projekt", "person", "strand")}
    called = {r["id"]: [r["name"]] for r in _rows(db, "SELECT id, name FROM person")}
    for r in _rows(db, "SELECT name, ref_id FROM alias WHERE typ = 'person'"):
        called.get(r["ref_id"], []).append(r["name"])
    people = []
    for r in _rows(db, "SELECT * FROM aufgabe ORDER BY nr"):
        lost = lambda what, value: rep["left"].append({"what": what, "of": "A-%d %s" % (r["nr"], r["text"][:80]), "value": value})
        status, binned = state_of(r)
        p, pid = pack.get(r["nr"]), r["projekt_id"]
        if pid and pid not in have["projekt"]:
            lost("Projekt einer Aufgabe, das es nicht mehr gibt", pid)
            pid = None
        if p and pid != p["projekt_id"]:
            if pid:
                lost("Aufgabe stand in einem Projekt und im Paket eines anderen, es gilt das Paket", pid)
            pid = p["projekt_id"]
        s = strand.get(r["nr"])
        if s and (p or s not in have["strand"]):
            s = None
        if r["conflict"] and not binned:
            lost("Notiz und Datenbank sagten Verschiedenes, es gilt die Datenbank", json.loads(r["conflict"]))
        if r["status"] == "fehlt":
            lost("Aufgabe steht in keiner Notiz mehr und bleibt offen", "bitte abhaken oder löschen, wenn sie nicht mehr gebraucht wird")
        text, role = promise(r["text"], called.get(r["person_id"], ()))
        if role == "does" and status == "offen":
            status = "wartet"
        done = (r["erledigt"] or r["gesehen"] or r["erstellt"] or now) if status in CLOSED else None
        parent = p["parent_nr"] if p and (pack.get(p["parent_nr"]) or {}).get("package_id") == p["package_id"] else None
        _put(db, "aufgabe_new", nr=r["nr"], text=text, status=status, projekt_id=pid, package_id=p["package_id"] if p else None, strand_id=s, parent_nr=parent,
             document_id=document(db, r["pfad"], now), frist=r["frist"], geplant=r["geplant"], spalte=r["spalte"] if status not in CLOSED else "",
             board_position=r["board_position"] or (p["position"] if p else 0), priority=r["priority"], erstellt=r["erstellt"], erledigt=done, geaendert=r["gesehen"],
             geloescht=(r["gesehen"] or now) if binned else None)
        if r["person_id"] in have["person"]:
            people.append((r["nr"], r["person_id"], role))
        elif r["person_id"]:
            lost("Person einer Aufgabe, die es nicht mehr gibt", r["person_id"])
    db.execute("DROP TABLE package_task")
    db.execute("DROP TABLE task_strand")
    U.swap(db, "aufgabe")
    for nr, per, role in people:              # a link in the text without „#zusage“: who is meant to do it was never said
        _put(db, "task_person", aufgabe_nr=nr, person_id=per, role=role)


def add_task(db, now, person=None, role="does", **v):
    n = max(int((db.execute("SELECT v FROM meta WHERE k = 'nr_aufgabe'").fetchone() or ["0"])[0] or 0), db.execute("SELECT max(nr) FROM aufgabe").fetchone()[0] or 0) + 1
    _put(db, "aufgabe", nr=n, erstellt=v.pop("erstellt", None) or now, geaendert=now, **v)
    db.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('nr_aufgabe', ?)", (str(n),))
    if person:
        _put(db, "task_person", aufgabe_nr=n, person_id=person, role=role)
    return n


def measures(db, U, rep, now):
    """An entry with a measure or a date gets a task. Without a measure the entry itself is what has to be
    cleared until then: the text stays empty and is read from the entry (tasks.py)."""
    n = 0
    for x in _rows(db, "SELECT * FROM log_entry WHERE trim(action) <> '' OR coalesce(due_on, '') <> '' ORDER BY projekt_id, number"):
        done = (x["ended_on"] or x["changed"] or x["recorded_on"]) if x["status"] == "closed" else None
        add_task(db, now, x["owner_id"], text=x["action"].strip(), status="erledigt" if done else "in Arbeit" if x["status"] == "active" else "offen", projekt_id=x["projekt_id"],
                 strand_id=x["strand_id"], log_id=x["id"], frist=x["due_on"] or "", erstellt=x["created"], erledigt=done, geloescht=x["deleted"])
        n += 1
    rep["new"]["log_task"] = n
    for d in rep.pop("duties", []):
        add_task(db, now, d["owner_id"], text=d["text"], status="erledigt" if d["done_on"] else "offen", projekt_id=d["projekt_id"], frist=d["due_on"] or "", erstellt=d["created"], erledigt=d["done_on"])
        rep["new"]["duty_task"] = rep["new"].get("duty_task", 0) + 1
    U.rebuild(db, "log_entry", ("action", "due_on"))


def move(db, U, rep, now):
    """U: the module upgrade with its helpers. Counts before and after must agree, otherwise the whole upgrade is taken back."""
    count = lambda sql: db.execute("SELECT count(*) FROM " + sql).fetchone()[0]
    dead = "('ersetzt','gelöscht','archiviert','abgesagt')"
    before = [count("aufgabe"), count("aufgabe WHERE status NOT IN %s AND status <> 'erledigt'" % dead), count("aufgabe WHERE status = 'erledigt'"), count("aufgabe WHERE frist <> ''"), count("aufgabe WHERE geplant <> ''"),
              count("aufgabe WHERE pfad <> ''"), count("package_task"), count("projekt WHERE coalesce(notiz_pfad, '') <> ''"), count("evidence WHERE file_path <> ''"), count("termin")]
    linked = [count("termin WHERE projekt_id IN (SELECT id FROM projekt)"), count("aufgabe WHERE person_id IN (SELECT id FROM person)")]
    for sql in U.statements(NEW):
        db.execute(sql)
    documents(db, U, now)
    meetings(db, U, rep)
    tasks(db, U, rep, now)
    db.execute("UPDATE suggestion SET target_table = 'aufgabe' WHERE target_table = 'package_task'")
    U.rebuild(db, "suggestion", change={"projekt_id": "projekt_id TEXT REFERENCES projekt(id)"})
    after = [count("aufgabe"), count("aufgabe WHERE geloescht IS NULL AND status IN ('offen','in Arbeit','wartet')"), count("aufgabe WHERE status IN ('erledigt','freigegeben')"), count("aufgabe WHERE frist <> ''"),
             count("aufgabe WHERE geplant <> ''"), count("aufgabe WHERE document_id IS NOT NULL"), count("aufgabe WHERE package_id IS NOT NULL"), count("projekt WHERE document_id IS NOT NULL"),
             count("evidence WHERE document_id IS NOT NULL"), count("termin")]
    if before != after or linked != [count("meeting_project"), count("task_person")]:
        raise U.Failed("Der Vergleich vorher und nachher stimmt nicht (Aufgaben und Termine: %s, %s)." % (before + linked, after + [count("meeting_project"), count("task_person")]))
    measures(db, U, rep, now)
    rep["tasks"] = dict(zip(("all", "open", "done"), after))
