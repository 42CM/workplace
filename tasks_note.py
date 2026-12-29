"""Tasks and notes (from 2.7.0). The database holds the task, its line in a note is what work/place writes out of it.

  read()          new lines without a number are taken over once and get one, if they were entered in work/place (OWN). After that the note is not asked again.
                  Every other new line changes nothing. It comes back as a question („asks“) and the user decides.
  write()         brings the line of a task up to date: words, dates, tick. Links and formatting in the line stay when the words did not change.
  differences()   lines somebody changed in the note. They change nothing by themselves, a click decides which side counts.
  cards()         the tasks as the pages show them.
"""
import datetime as dt
import json
import re
import time
import unicodedata

import aufgaben
import cockpit as c
import neu
import tasks

QUIET = 30              # seconds a note must rest before new lines in it get a number: nobody is typing there any more
PROMISE = re.compile(r"(?<!\S)#zusage\b(?:\s+(an|von)\s+(\[\[[^\]]+\]\](?:\s*,\s*\[\[[^\]]+\]\])*))?\s*[:,]?\s*")
LINK = re.compile(r"\[\[([^\]|]+)(?:\|([^\]]*))?\]\]")
SIGNS = re.compile(r"\s*(?:⏳|📅|✅|❌)\s*\d{4}-\d{2}-\d{2}|\s*(?<!\S)#(?:hold|archiv)\b|\s*🆔\s*[A-Za-z0-9_-]+")
BOX = {"erledigt": "x", "freigegeben": "x", "entfallen": "-"}
same = lambda s: re.sub(r"\s+", " ", unicodedata.normalize("NFC", str(s or ""))).strip().casefold()


# ------------------------------------------------------------------ a line
def _promise(task):
    """How the line names a promise: „#zusage an [[Kim Muster]]“."""
    for role, word in (("gets", "an"), ("does", "von")):
        L = tasks.names(task, role)
        if L:
            return "#zusage %s %s" % (word, ", ".join("[[%s]]" % n for n in L))
    return ""


def words_of(raw):
    """The words of a line as the task holds them: without signs, links and „#zusage an …“."""
    m = c.TASK_RE.match(raw)
    return re.sub(r"\s+", " ", c.clean_md(PROMISE.sub(" ", c.MARK_RE.sub("", m.group(4) if m else raw)))).strip()


def line_of(task, old=""):
    """The line of a task. old: the line as it stands in the note, its indent and wording stay as far as they still are true."""
    import workplace
    m = c.TASK_RE.match(old)
    head, body, tail = (m.group(1), m.group(4), m.group(3)) if m else ("- [", "", "] ")
    p, want = PROMISE.search(body), _promise(task)
    said = "" if not p or not p.group(1) else "#zusage %s %s" % (p.group(1), ", ".join("[[%s]]" % x[0].rsplit("/", 1)[-1] for x in LINK.findall(p.group(2))))
    keep = SIGNS.sub("", body).strip()
    if not m or same(words_of(old)) != same(task["text"]):
        plain = re.sub(r"\s+", " ", PROMISE.sub(" ", keep)).strip()
        keep = " ".join(x for x in (want, workplace.with_links(plain, task["text"]) if m else task["text"]) if x)
    elif want != said and (want or p):
        keep = " ".join(x for x in (want, re.sub(r"\s+", " ", PROMISE.sub(" ", keep)).strip()) if x)
    status, day = task["status"], (task["erledigt"] or "")[:10]
    marks = (" #hold" if status == "wartet" else "") + (" ⏳ " + task["geplant"] if task["geplant"] and status in tasks.OPEN else "") + (" 📅 " + task["frist"] if task["frist"] else "")
    if status in tasks.CLOSED and day:
        marks += " ✅ " + day
    elif status == "entfallen":
        marks += (re.search(r"\s*❌\s*\d{4}-\d{2}-\d{2}", body) or [" ❌ " + dt.date.today().isoformat()])[0]
    return head + BOX.get(status, " ") + tail + keep + marks + " 🆔 A-%d" % task["nr"]


def find_line(lines, nr):
    """Index of the line of a task, never of a reference to it (↪)."""
    sign = re.compile(r"🆔\s*A-%d(?!\d)" % nr)
    return next((i for i, l in enumerate(lines) if sign.search(l) and c.TASK_RE.match(l.rstrip("\r"))), None)


def write(vault, cfg, k, tids, add=False, wording="", below=()):
    """Bring the lines of these tasks up to date, note by note. add=True puts a missing line back (below „Aufgaben“), wording: how it was said, with links, below: remarks that belong under it.
    A note that cannot be written leaves the task as it is: the database counts, and differences() shows the line."""
    import workplace
    by_note, left = {}, []
    for t in filter(None, (tasks.get(k, x) for x in tids)):
        if t["pfad"].endswith(".md") and (not t["geloescht"] or add):
            by_note.setdefault(t["pfad"], []).append(t)
    for rel, L in by_note.items():
        try:
            p = c.safe_path(vault, rel)
            if not p.is_file():
                continue
            with c._write_lock:
                lines, bom = neu._read_lines(p)
                crlf, new = any(l.endswith("\r") for l in lines), [l.rstrip("\r") for l in lines]
                old = list(new)
                for t in L:
                    i = find_line(new, t["nr"])
                    if i is not None:
                        new[i] = line_of(t, new[i])
                    elif add:
                        new = workplace.put_task(new, [line_of(t, "- [ ] " + wording if wording else "")] + list(below))
                if new != old:
                    c.backup(p, vault)
                    c.write_text(p, ("\r\n" if crlf else "\n").join(new), bom)
        except (OSError, UnicodeDecodeError, c.Conflict) as ex:
            left.append("%s: %s" % (rel, ex))
    return left


def _depth(line):
    return len(re.match(r"\s*", line.expandtabs(4)).group(0))


def remarks(lines, i):
    """Lines that belong to the task in line i: everything deeper right below it, except sub-tasks and what stands under those."""
    out, own, n = [], None, i + 1
    while n < len(lines) and lines[n].strip() and _depth(lines[n]) > _depth(lines[i]):
        if own is None or _depth(lines[n]) <= own:
            own = _depth(lines[n]) if c.TASK_RE.match(lines[n].rstrip("\r")) else None
        if own is None:
            out.append(n)
        n += 1
    return out


def remove(vault, cfg, k, tid, taken=False):
    """The line of a deleted task leaves its note, with a copy of the note in the bin. What stood below it stays, unless its remarks are taken along."""
    import workplace
    t = tasks.get(k, tid)
    if not t or not t["pfad"]:
        return
    try:
        lines, _ = neu._read_lines(c.safe_path(vault, t["pfad"]))
    except (OSError, UnicodeDecodeError, c.Conflict):
        return
    i = find_line(lines, t["nr"])
    if i is not None:
        workplace.task_delete(vault, cfg, t["pfad"], i + 1, lines[i].rstrip("\r"), {n - i for n in remarks(lines, i)} if taken else ())


# ------------------------------------------------------------------ what was entered in work/place
OWN = set()             # {(note, words)} lines written in the editor of work/place or by a job the user has started there, until they get their number


def line_key(rel, raw):
    return rel, same(words_of(raw))


def new_lines(rel, text):
    """The open task lines of a note that have no number yet."""
    return {line_key(rel, t["raw"]) for t in aufgaben.zeilen(text, rel) if t["open"] and not t["tid"]}


def entered(rel, old, new):
    """Somebody saved this note in work/place: the lines that were not there before are an input of the user."""
    if rel.endswith(".md"):
        OWN.update(new_lines(rel, new) - new_lines(rel, old))


# ------------------------------------------------------------------ out of the notes
class Places:
    """Which project and which people a line in a note belongs to."""
    def __init__(self, k):
        self.folder, self.name, self.person = {}, {}, {}
        for p in k.rows("projekt"):
            rel = p["notiz_pfad"] or ""
            if "/" in rel:
                self.folder[rel.rsplit("/", 1)[0]] = p["id"]
            for n in [p["name"], re.sub(r"^!\s*", "", rel.rsplit("/", 1)[-1][:-3])] + k.aliases(p["id"]):
                if n:
                    self.name.setdefault(same(n), p["id"])
        for p in k.rows("person"):
            for n in [p["name"]] + k.aliases(p["id"]):
                self.person.setdefault(same(n), p["id"])

    def project(self, t):
        """By the folder of the note. In a daily note by the heading the line stands under, or by the one project it links to."""
        if t["pdir"]:
            return self.folder.get(t["pdir"])
        over = next((self.name[same(b)] for b in t.get("bezug") or [] if same(b) in self.name), None)
        linked = {self.name[same(n)] for z, _ in LINK.findall(t["raw"]) for n in [re.sub(r"^!\s*", "", z.split("#")[0].rsplit("/", 1)[-1])] if same(n) in self.name}
        return over or (linked.pop() if len(linked) == 1 else None)

    def people(self, raw):
        """{role: [ids]} out of the links of a line."""
        m, out = PROMISE.search(raw), {r: [] for r in tasks.ROLES}
        ids = lambda s: list(dict.fromkeys(filter(None, (self.person.get(same(z.rsplit("/", 1)[-1])) or self.person.get(same(n)) for z, n in LINK.findall(s)))))
        if m and m.group(1):
            out["gets" if m.group(1) == "an" else "does"] = ids(m.group(2))
        out["about"] = [x for x in ids(PROMISE.sub(" ", raw)) if x not in out["gets"] + out["does"]]
        return out


def _day(sign, raw):
    m = re.search(sign + r"\s*(\d{4}-\d{2}-\d{2})", raw)
    return c.valid_iso(m.group(1)) or "" if m else ""


def said(raw):
    """What a line says about its task."""
    box = c.TASK_RE.match(raw).group(2)
    return {"text": words_of(raw)[:500], "frist": _day("📅", raw), "geplant": _day("⏳", raw), "status": "entfallen" if box == "-" or re.search(r"(?<!\S)#archiv\b", raw) else "erledigt" if box != " " else "wartet" if re.search(r"(?<!\S)#hold\b", raw) else "offen"}


def read(vault, cfg, k, rows=None, columns=None, quiet=QUIET, own=None):
    """Take over new lines that were entered in work/place. own(line): was it? Without own nothing new is taken over. The same task in several notes becomes one task and references to it (aufgaben.plan). columns: {„path|text“: column} from before 2.7.
    Returns {"new": numbers, "changed": lines, "files": notes, "trash": folder of the copies, "asks": lines the user has to decide about}."""
    rows = rows if rows is not None else aufgaben.scan(vault, cfg)
    db = {r["nr"]: dict(r) for r in k.db.execute("SELECT nr, text, status, frist, geplant, geloescht, document_id FROM aufgabe")}
    known = lambda t: tasks.number(t["tid"]) in db if t["tid"] else False
    for t in rows:                      # a number of another program, or of a task this database never had, is no number here
        if t["tid"] and not known(t):
            t["foreign"], t["tid"] = t["tid"], None
    at = {}
    for t in rows:
        if t["tid"]:
            at.setdefault(tasks.number(t["tid"]), []).append(t)
    moved = [(k.document(L[0]["path"]), nr) for nr, L in at.items() if len({t["path"] for t in L}) == 1 and k.path_of(db[nr]["document_id"]) != L[0]["path"]]
    if moved:                           # the line stands in another note now, or the note was moved
        with k.lock, k._tx():
            k.db.executemany("UPDATE aufgabe SET document_id = ? WHERE nr = ?", moved)
    now, hot = time.time(), {}

    def rests(t):
        if t["path"] not in hot:
            try:
                hot[t["path"]] = now - c.safe_path(vault, t["path"]).stat().st_mtime >= quiet
            except (OSError, c.Conflict):
                hot[t["path"]] = False
        return hot[t["path"]]
    places, new = None, []

    def lost(t):
        """Number of the task this line belonged to before somebody took its number away."""
        doc, text = k.document(t["path"]), same(words_of(t["raw"])[:500])
        return next((n for n, x in db.items() if x["document_id"] == doc and not x["geloescht"] and x["status"] in tasks.OPEN and n not in at and same(x["text"]) == text), None)

    def create(t, raw):
        """Number for a line. A task that lost its number in this note gets it back."""
        nonlocal places
        places = places or Places(k)
        v, nr = said(raw), lost(t)
        if nr:
            at[nr] = [t]
            return "A-%d" % nr
        folk = places.people(raw)
        if folk["does"] and v["status"] == "offen":
            v["status"] = "wartet"
        col = (columns or {}).get(t["path"] + "|" + t["text"])
        if len(v["text"]) < 2:
            v["text"] = t["text"][:500] + " …"
        tid = tasks.save(k, dict(v, pfad=t["path"], projekt_id=places.project(t), people=folk, spalte=col if col not in (None, "arbeit", "wartet", "hold") + tasks.COMPUTED else ""), say="Aufgabe aus einer Notiz übernommen: " + v["text"])
        nr = tasks.number(tid)
        db[nr] = dict(tasks.snapshot(k, nr))
        at[nr] = [t]
        new.append(tid)
        return tid

    def fill(tid, raw):
        """A copy knew a date the task did not have."""
        x, v = db.get(tasks.number(tid)), said(raw)
        gain = {f: v[f] for f in ("frist", "geplant") if v[f] and x and not x[f]}
        if gain:
            tasks.save(k, gain, tid)
    r = aufgaben.apply(vault, cfg, create, fill, rests, rows, lambda t: bool(own and own(t)) or bool(lost(t)))
    return dict(r, new=new)


def differences(k, rows, vault=None):
    """Lines that say something else than their task: {tid, text, path, line, raw, note: {field: value}}. An open task without a line in any
    note has {"gone": "line"}, or {"gone": "note"} when its note is not there any more either."""
    at, out, there = {}, [], {}
    for t in rows:
        if t["tid"]:
            at.setdefault(tasks.number(t["tid"]), []).append(t)
    taken = k.db.execute("SELECT v FROM meta WHERE k = 'files_taken_over'").fetchone()
    never = set(json.loads(taken["v"]).get("no_line") or []) if taken else set()          # promises of Zusagen.md know their note but have no line in it
    for r in tasks.rows(k, True, "a.status <> 'entfallen'"):
        L = at.get(r["nr"]) or []
        if not L:
            rel = r["pfad"]
            if vault and r["status"] in tasks.OPEN and rel.endswith(".md") and r["nr"] not in never:
                if rel not in there:
                    try:
                        there[rel] = neu._read_lines(c.safe_path(vault, rel))[0]
                    except FileNotFoundError:
                        there[rel] = []
                    except (OSError, UnicodeDecodeError, c.Conflict):
                        there[rel] = None                     # not readable right now: nobody can say
                if there[rel] is not None and find_line(there[rel], r["nr"]) is None:
                    out.append({"tid": "A-%d" % r["nr"], "text": r["text"], "path": rel, "line": None, "raw": "", "note": {"gone": "line" if there[rel] else "note"}})
            continue
        t = next((x for x in L if x["path"] == r["pfad"]), L[0])
        v, closed = said(t["raw"]), r["status"] in tasks.CLOSED
        d = {}
        if (v["status"] in ("erledigt", "entfallen")) != closed:
            d["status"] = v["status"]
        if not closed and "status" not in d:
            if v["text"] and same(v["text"]) != same(r["text"]):
                d["text"] = v["text"]
            d.update({f: v[f] for f in ("frist", "geplant") if v[f] != r[f]})
        if d:
            out.append({"tid": "A-%d" % r["nr"], "text": r["text"], "path": t["path"], "line": t["line"], "raw": t["raw"], "note": d})
    return out


def settle(vault, cfg, k, tid, keep):
    """One of these lines: keep="note" takes over what it says (a line that is gone deletes the task), keep="task" writes the task into the note.
    Without its note a task goes on in the note of its project, or only in the database."""
    t = tasks.get(k, tid)
    if not t or not t["pfad"]:
        raise c.Conflict("Aufgabe nicht gefunden. Bitte neu laden.")
    try:
        lines, _ = neu._read_lines(c.safe_path(vault, t["pfad"]))
    except FileNotFoundError:
        lines = None
        if keep != "note":
            tasks.save(k, {"pfad": ""}, tid)
            home(vault, cfg, k, [tid])
            return None
    lines = lines or []
    i = find_line(lines, t["nr"])
    if i is None:
        if keep == "note":
            return tasks.delete(k, tid)
        write(vault, cfg, k, [tid], add=True)
        return None
    if keep == "note":
        v = said(lines[i].rstrip("\r"))
        if t["status"] in tasks.OPEN and v["status"] in tasks.OPEN:
            v.pop("status")                       # „in Arbeit“ is not written in a note
        tasks.save(k, {f: x for f, x in v.items() if x or f != "text"}, tid)
    write(vault, cfg, k, [tid])


# ------------------------------------------------------------------ for the pages
def card(t, today):
    """One task as every page shows it. raw is the line work/place writes, with its number every action finds the task again."""
    sched, due = t["geplant"] or None, t["frist"] or None
    hint = None if sched or due else c.date_hint(t["text"], today)
    stale = bool(hint and hint < today - dt.timedelta(days=1))
    ref = sched or due
    if t["status"] == "wartet":
        col = "hold"
    elif ref:
        col = {"month": "later", "year": "later"}.get(tasks.period(ref, today), tasks.period(ref, today))
    else:
        col = "cleanup" if stale else "inbox"
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})\.md$", t["pfad"]) if t["pfad"].startswith(c.PATHS["daily"] + "/") else None
    day = "Daily %s.%s." % (m.group(3), m.group(2)) if m else ""
    kind = aufgaben._kind(t["pfad"])[0] if t["pfad"] else "sonst"
    return {"id": "A-%d" % t["nr"], "tid": "A-%d" % t["nr"], "text": t["text"], "raw": line_of(t), "path": t["pfad"], "line": 0, "project": t["projekt"] or day, "project_id": t["projekt_id"], "day": m.group(0)[:-3] if m else "",
            "source": "Hauptnotiz" if kind == "haupt" else "Gespräch " + t["pfad"].rsplit("/", 1)[-1][:10] if kind == "gespraech" else "Daily Note" if m else "Logbuch" if t["log_id"] else "", "sched": sched, "due": due,
            "hint": hint.isoformat() if hint else None, "hold": t["status"] == "wartet", "stale": stale, "col": col, "status": t["status"], "column": t["spalte"], "done": t["status"] in tasks.CLOSED, "erledigt": t["erledigt"], "since": (t["erstellt"] or "")[:10],
            "mine": tasks.is_mine(t), "person_ids": [p["person_id"] for p in t["people"]], "promise": tasks.is_promise(t), "gets": tasks.names(t, "gets"), "does": tasks.names(t, "does"), "about": tasks.names(t, "about"), "log_id": t["log_id"]}


def cards(k, today, closed=False):
    return [card(t, today) for t in tasks.rows(k, closed)]


# ------------------------------------------------------------------ actions
def plan_days(today):
    """The day each button „Verschieben nach“ plans."""
    end = c.plan_week_end(today)
    return {"today": today, "tomorrow": today + dt.timedelta(days={4: 3, 5: 2}.get(today.weekday(), 1)), "week": max(end - dt.timedelta(days=2), today), "next": end + dt.timedelta(days=5), "later": end + dt.timedelta(days=12), "inbox": None}


def target(task, to, today, due=False):
    """What a button does to a task (done, today, week …), as data for tasks.save()."""
    if to == "done":
        return {"status": "erledigt"}
    if to in ("cancel", "archiv"):
        return {"status": "entfallen"}
    if to == "hold":
        return {"status": "wartet", "geplant": "", "spalte": ""}
    if due and to in ("tomorrow", "week", "plus7"):
        friday = today + dt.timedelta(days=(4 - today.weekday()) % 7 or 7)
        day = c.next_workday(today) if to == "tomorrow" else friday if to == "week" else today + dt.timedelta(days=7)
        return {"frist": day.isoformat(), "geplant": ""}
    days = plan_days(today)
    if to not in days:
        raise c.Conflict("Unbekanntes Ziel")
    out = {"geplant": days[to].isoformat() if days[to] else ""}
    return dict(out, status="offen", spalte="") if task["status"] == "wartet" and not tasks.names(task, "does") else out


def look(k):
    """Everything about the tasks that shows in a line of a note, for catch_up()."""
    who = {}
    for r in k.db.execute("SELECT aufgabe_nr, person_id, role FROM task_person WHERE role <> 'about' ORDER BY person_id, role"):
        who.setdefault(r[0], []).append((r[1], r[2]))
    return {r["nr"]: (r["geloescht"], r["projekt_id"], (r["text"], r["status"], r["frist"], r["geplant"], r["erledigt"], who.get(r["nr"]))) for r in k.db.execute("SELECT nr, text, status, frist, geplant, erledigt, projekt_id, geloescht FROM aufgabe")}


def catch_up(vault, cfg, k, before):
    """Brings the notes up to date after any change in the database. before: look() ahead of it."""
    now = look(k)
    home(vault, cfg, k, [n for n, x in now.items() if n not in before and not x[0]])
    for n, x in now.items():
        old = before.get(n)
        if old and x[0] and not old[0]:
            remove(vault, cfg, k, n)
        elif old and not x[0] and x[1] != old[1]:
            move(vault, cfg, k, n)
    write(vault, cfg, k, [n for n, x in now.items() if n in before and before[n][0] and not x[0]], add=True)
    write(vault, cfg, k, [n for n, x in now.items() if n in before and not before[n][0] and not x[0] and x[2] != before[n][2]])


def recorded(vault, cfg, k, run):
    """run() changes tasks in one step, then the notes follow. Returns the entries of the change log, for undo()."""
    first, before = k.db.execute("SELECT coalesce(max(nr), 0) FROM protokoll").fetchone()[0], look(k)
    with k.lock, k._tx():
        run()
        nrs = [r[0] for r in k.db.execute("SELECT nr FROM protokoll WHERE nr > ? AND typ = 'aufgabe' ORDER BY nr", (first,))]
    catch_up(vault, cfg, k, before)
    return nrs


def change(vault, cfg, k, items):
    """items: [(number, data for tasks.save())]"""
    return recorded(vault, cfg, k, lambda: [tasks.save(k, data, tid) for tid, data in items])


def delete(vault, cfg, k, tids):
    return recorded(vault, cfg, k, lambda: [tasks.delete(k, x) for x in tids])


def restore(vault, cfg, k, tids):
    return recorded(vault, cfg, k, lambda: [tasks.restore(k, x) for x in tids])


def standing(vault, cfg, k):
    """Deleted tasks whose line stands in a note."""
    gone = {r[0] for r in k.db.execute("SELECT nr FROM aufgabe WHERE geloescht IS NOT NULL")}
    return {t["tid"] for t in aufgaben.scan(vault, cfg) if t["tid"] and tasks.number(t["tid"]) in gone}


def undo(vault, cfg, k, nrs):
    """Take back what one of these did, newest first."""
    def back():
        for nr in sorted({int(n) for n in nrs}, reverse=True):
            if not k.db.execute("SELECT 1 FROM protokoll WHERE nr = ? AND typ = 'aufgabe'", (nr,)).fetchone():
                raise k.Error("Eintrag nicht gefunden")
            k.undo(nr)
    recorded(vault, cfg, k, back)


def add(vault, cfg, k, data, rel="", wording=""):
    """A new task. With rel its line is written into this note."""
    tid = tasks.save(k, dict(data, pfad=rel))
    write(vault, cfg, k, [tid], True, wording)
    return tid


def add_line(vault, cfg, k, rel, wording, **more):
    """A new task out of words that may hold links and signs, as somebody would type them into the note rel."""
    raw, places, (_, pdir) = "- [ ] " + wording, Places(k), aufgaben._kind(rel)
    data = dict(said(raw), people=places.people(raw), projekt_id=places.folder.get(pdir or ""))
    data.update({f: v for f, v in more.items() if v})
    if data["people"]["does"] and data["status"] == "offen":
        data["status"] = "wartet"
    return add(vault, cfg, k, data, rel, wording)


def add_after(vault, cfg, k, tid, tids):
    """New tasks get their lines right below the one of tid. Remarks and sub-tasks below it stay with it."""
    import workplace
    t = tasks.get(k, tid)
    if not t or not t["pfad"]:
        return
    lines, bom = neu._read_lines(c.safe_path(vault, t["pfad"]))
    i = find_line(lines, t["nr"])
    if i is None:
        return write(vault, cfg, k, tids, add=True)
    new = [l.rstrip("\r") for l in lines]
    end, first = i + 1, c.TASK_RE.match(new[i])
    while end < len(new) and new[end].strip() and _depth(new[end]) > _depth(new[i]):
        end += 1
    body = PROMISE.sub(" ", SIGNS.sub("", first.group(4)))
    rows = [line_of(x, "%s %s%s" % (first.group(1), first.group(3), workplace.with_links(body, x["text"]))) for x in (tasks.get(k, n) for n in tids)]
    with c._write_lock:
        p = c.safe_path(vault, t["pfad"])
        c.backup(p, vault)
        c.write_text(p, ("\r\n" if any(l.endswith("\r") for l in lines) else "\n").join(new[:end] + rows + new[end:]), bom)


def home(vault, cfg, k, tids):
    """New tasks of a project get their line in its note. What the log wants done stays there."""
    L = [t for t in (tasks.get(k, x) for x in tids) if t and not t["pfad"] and not t["log_id"] and t["projekt_id"]]
    for t in L:
        rel = k.path_of(k.get("projekt", t["projekt_id"])["document_id"])
        if rel:
            tasks.save(k, {"pfad": rel}, t["nr"])
    write(vault, cfg, k, [t["nr"] for t in L], add=True)


def move(vault, cfg, k, tid):
    """The task belongs to another project now: a line in the folder of the project before moves to the note of the new one. In a daily note it stays."""
    t, places = tasks.get(k, tid), Places(k)
    here = places.folder.get(aufgaben._kind(t["pfad"])[1] or "")
    rel = k.path_of(k.get("projekt", t["projekt_id"])["document_id"]) if t["projekt_id"] else ""
    if not rel or here == t["projekt_id"] or t["pfad"] and not here:
        return
    try:
        lines, _ = neu._read_lines(c.safe_path(vault, t["pfad"])) if t["pfad"] else ([], None)
    except (OSError, UnicodeDecodeError, c.Conflict):
        lines = []
    i = find_line(lines, t["nr"])
    wording = c.TASK_RE.match(lines[i].rstrip("\r")).group(4) if i is not None else ""
    below = [" " * (_depth(lines[n]) - _depth(lines[i])) + lines[n].strip() for n in remarks(lines, i)] if i is not None else []
    remove(vault, cfg, k, tid, taken=True)
    tasks.save(k, {"pfad": rel}, tid)
    write(vault, cfg, k, [tid], True, wording, below)


def tid_of(x):
    """Number of the task a page means: x is a card or its line."""
    m = re.search(r"🆔\s*(A-\d+)(?!\w)", str((x.get("raw") if isinstance(x, dict) else x) or ""))
    tid = m.group(1) if m else str(x.get("tid") or "") if isinstance(x, dict) else ""
    if not tasks.number(tid):
        raise c.Conflict("Diese Aufgabe hat noch keine Nummer. Bitte neu laden.")
    return tid


def act(vault, cfg, k, items, to, today, due=False):
    """A button for one or more tasks. due=True moves the day it was promised for, not the day it is planned."""
    L = []
    for tid in dict.fromkeys(tid_of(x) for x in items):
        t = tasks.get(k, tid)
        if not t or t["geloescht"]:
            raise c.Conflict("Die Aufgabe %s gibt es nicht mehr. Bitte neu laden." % tid)
        if to == "done" and t["status"] in tasks.CLOSED:
            continue
        L.append((tid, target(t, to, today, due)))
    return change(vault, cfg, k, L)


def table(k, deleted=False):
    """Rows for „Einstellungen › Datenbank“ and the CSV file."""
    out = []
    for t in tasks.rows(k, deleted, bin=deleted):
        out.append({"id": "A-%d" % t["nr"], "nr": "A-%d" % t["nr"], "text": t["text"], "projekt": t["projekt"], "macht": tasks.names(t, "does"), "bekommt": tasks.names(t, "gets"), "betrifft": tasks.names(t, "about"), "frist": t["frist"], "geplant": t["geplant"],
                    "spalte": t["spalte"], "geloescht": t["geloescht"], "status": "gelöscht" if t["geloescht"] else t["status"], "erledigt": (t["erledigt"] or "")[:10], "pfad": t["pfad"],
                    "priority": t["priority"] or "", "strand": t["strand_id"] or "", "package": k.db.execute("SELECT name FROM work_package WHERE id = ?", (t["package_id"],)).fetchone()[0] if t["package_id"] else ""})
    return out
