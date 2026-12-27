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
RUNNING = ("Beauftragt", "In Arbeit", "Abgenommen")             # ordered and not finished
DONE = "Abgeschlossen"
CASES = "status_cases"                                          # meta: {project id: {"phase", "step"}}
# What contract.step of the main contract meant
OF_STEP = {"tender": "Angebot", "offer": "Angebot", "order": "Beauftragt", "delivery": "In Arbeit", "acceptance": "Abgenommen", "invoice": "Abgenommen", "closed": "Abgeschlossen"}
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


def group(word):
    """Where a project stands in the lists: running, open (not ordered yet), paused, done."""
    s, p = read(word)
    return "paused" if p else "done" if s == DONE else "running" if s in RUNNING else "open"


def forward(now, to):
    """The later one of two states. What the app concludes on its own never leads back."""
    a = read(now)[0] or STATES[0]
    return to if STATES.index(to) > STATES.index(a) else a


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
