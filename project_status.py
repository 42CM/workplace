"""The one status of a project (from 2.4.0): Idee, Gespräch, Angebot, Beauftragt, In Arbeit, Abgenommen, Abgeschlossen.

It stands in projekt.phase and nowhere else. "Pausiert" is a switch next to it (projekt.paused), so a paused project keeps its status.
Until 2.3.0 a second value, contract.step of the main contract, said nearly the same. It is no longer read or written; where both
said something different when the database was converted, the case is kept in meta and people decide on the page „Prüfen“.
Every place that shows, changes, imports or compares a status comes here.
"""
import json

STATES = ("Idee", "Gespräch", "Angebot", "Beauftragt", "In Arbeit", "Abgenommen", "Abgeschlossen")
PAUSED = "Pausiert"
CHOICES = STATES + (PAUSED,)                                    # what people choose from
LEGACY = ("pausiert", "abgeschlossen", "aktiv")                 # words of older versions, the database still accepts them for the way back
RUNNING = ("Beauftragt", "In Arbeit", "Abgenommen")             # ordered and not finished
BEFORE_ORDER = ("Idee", "Gespräch", "Angebot")
DONE = "Abgeschlossen"
CASES = "status_cases"                                          # meta: {project id: {"phase", "step"}}
# What contract.step of the main contract meant
OF_STEP = {"tender": "Angebot", "offer": "Angebot", "order": "Beauftragt", "delivery": "In Arbeit", "acceptance": "Abgenommen", "invoice": "Abgenommen", "closed": "Abgeschlossen"}
# Both fields said the same, or the second one was only the start value
AGREE = {"Idee": ("tender", "offer"), "Gespräch": ("tender", "offer"), "Angebot": ("tender", "offer"), "Beauftragt": ("order", "delivery"), "aktiv": ("order", "delivery"), "In Arbeit": ("order", "delivery"),
         "Abgenommen": ("acceptance", "invoice"), "abgeschlossen": ("closed",), "Abgeschlossen": ("closed",)}
WORDS = {"aktiv": "In Arbeit", "laufend": "In Arbeit", "läuft": "In Arbeit", "done": DONE, "archiviert": DONE}


def read(word):
    """(status or None, paused True/False/None) of a word, whatever its case and age. Unknown words give (None, None)."""
    w = str(word or "").strip().casefold()
    if w == PAUSED.casefold():
        return None, True
    s = WORDS.get(w) or next((x for x in STATES if x.casefold() == w), None)
    return s, False if s else None


def label(row):
    """What people read: the status, or „Pausiert“."""
    row = row or {}
    s, p = read(row.get("phase"))
    return PAUSED if row.get("paused") or p else s or STATES[0]


def same(a, b):
    """Do two words mean the same status? The upgrade never rewrites a note only because of its spelling."""
    return read(a) == read(b) and read(a) != (None, None)


def values(word, now=None):
    """Columns for a chosen word. now: the record so far, a paused project keeps the status it has."""
    s, p = read(word)
    if p:
        return {"phase": read((now or {}).get("phase"))[0] or "Beauftragt", "paused": 1}
    return {"phase": s, "paused": 0} if s else None


def normal(row, now=None):
    """A record from the log of an older version in today's words."""
    if not row or "phase" not in row or (row["phase"] in STATES and "paused" in row):
        return row
    if row["phase"] in STATES:
        return dict(row, paused=0)
    return dict(row, **(values(row["phase"], now) or {"phase": STATES[0], "paused": 0}))


def group(word):
    """Where a project stands in the lists: running, open (not ordered yet), paused, done."""
    s, p = read(word)
    return "paused" if p else "done" if s == DONE else "running" if s in RUNNING else "open"


def forward(now, to):
    """The later one of two states. What the app concludes on its own never leads back."""
    a = read(now)[0] or STATES[0]
    return to if STATES.index(to) > STATES.index(a) else a


# ------------------------------------------------------------------ conversion
def table_is_old(db):
    r = db.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'projekt'").fetchone()
    return bool(r) and "'In Arbeit'" not in r[0]


def check_sql():
    return "phase IN (%s)" % ",".join("'%s'" % x for x in STATES + LEGACY)


def rebuild(db):
    """SQLite cannot change a CHECK, so the table is built anew with the same columns and rows, in the way the documentation of SQLite
    describes (https://www.sqlite.org/lang_altertable.html). With an error nothing changes."""
    old = db.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'projekt'").fetchone()[0]
    a = old.index("CHECK (phase IN (") + len("CHECK (")
    b = old.index(")", a) + 1
    sql = old[:a] + check_sql() + old[b:]
    head = sql.index("(")
    index = [r[0] for r in db.execute("SELECT sql FROM sqlite_master WHERE tbl_name = 'projekt' AND type IN ('index','trigger') AND sql IS NOT NULL")]
    cols = ", ".join(r[1] for r in db.execute("PRAGMA table_info(projekt)"))
    db.execute("PRAGMA foreign_keys = OFF")
    try:
        db.execute("BEGIN IMMEDIATE")
        try:
            db.execute("CREATE TABLE projekt_new " + sql[head:])
            db.execute("INSERT INTO projekt_new (%s) SELECT %s FROM projekt" % (cols, cols))
            db.execute("DROP TABLE projekt")
            db.execute("ALTER TABLE projekt_new RENAME TO projekt")
            for x in index:
                db.execute(x)
            if db.execute("PRAGMA foreign_key_check(projekt)").fetchone():
                raise ValueError("Verweise der Projekte")
            db.execute("COMMIT")
        except Exception:
            db.execute("ROLLBACK")
            raise
    finally:
        db.execute("PRAGMA foreign_keys = ON")


def before_pause(db, rid):
    """The status a project had before somebody paused or finished it, from the log. "" when the log does not know it."""
    for v, n in db.execute("SELECT vorher, nachher FROM protokoll WHERE ref_id = ? AND typ = 'projekt' AND vorher IS NOT NULL AND nachher IS NOT NULL ORDER BY nr DESC", (rid,)):
        try:
            a, b = json.loads(v), json.loads(n)
            a, b = read(a.get("phase"))[0], b
        except (ValueError, AttributeError):
            continue
        if a and a != DONE and (b.get("paused") or read(b.get("phase"))[1] or read(b.get("phase"))[0] == DONE):
            return a
    return ""


def migrate(k):
    """Old words become the new status. Runs whenever a database is opened, so it also picks up what 2.3.0 wrote in between."""
    db = k.db
    first = db.execute("SELECT 1 FROM meta WHERE k = ?", (CASES,)).fetchone() is None
    if not first and not db.execute("SELECT 1 FROM projekt WHERE phase IN (%s) LIMIT 1" % ",".join("?" * len(LEGACY)), LEGACY).fetchone():
        return
    db.execute("BEGIN IMMEDIATE")
    try:
        cases = {}
        main = {}
        for r in db.execute("SELECT projekt_id, step FROM contract WHERE deleted IS NULL AND parent_id IS NULL ORDER BY position DESC, created DESC, id DESC"):
            main[r["projekt_id"]] = r["step"]                   # the first one is the main contract and is read last
        for r in db.execute("SELECT id, name, phase, geloescht FROM projekt").fetchall():
            step, v = main.get(r["id"]), {}
            if r["phase"] in LEGACY:
                v = values(r["phase"])
                if v["paused"]:
                    known = before_pause(db, r["id"]) or OF_STEP.get(step)
                    v["phase"] = known or "Beauftragt"
                    if first and not known and not r["geloescht"]:
                        cases[r["id"]] = {"phase": v["phase"], "step": ""}
                db.execute("UPDATE projekt SET phase = ?, paused = ? WHERE id = ?", (v["phase"], v["paused"], r["id"]))
            if first and step and not r["geloescht"] and step not in AGREE.get(v.get("phase", r["phase"]), ()) and OF_STEP[step] != v.get("phase", r["phase"]):
                cases[r["id"]] = {"phase": v.get("phase", r["phase"]), "step": step}
        if first:
            db.execute("INSERT INTO meta (k, v) VALUES (?, ?)", (CASES, json.dumps(cases, ensure_ascii=False)))
        db.execute("COMMIT")
    except Exception:
        db.execute("ROLLBACK")
        raise


def cases(k):
    """Projects whose two old values did not match, for the page „Prüfen“. A case ends when somebody decides or changes the status."""
    r = k.db.execute("SELECT v FROM meta WHERE k = ?", (CASES,)).fetchone()
    out = []
    for pid, x in (json.loads(r[0]) if r else {}).items():
        p = k.get("projekt", pid)
        if p and not p["geloescht"] and p["phase"] == x["phase"]:
            out.append({"id": pid, "name": p["name"], "phase": x["phase"], "other": OF_STEP.get(x["step"], "")})
    return out


def settle(k, pid):
    """Somebody decided: the case is closed."""
    r = k.db.execute("SELECT v FROM meta WHERE k = ?", (CASES,)).fetchone()
    x = json.loads(r[0]) if r else {}
    if x.pop(pid, None):
        k.db.execute("UPDATE meta SET v = ? WHERE k = ?", (json.dumps(x, ensure_ascii=False), CASES))
