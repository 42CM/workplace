"""Reads once what stood in files until 2.6 and writes it to the database (2.7.0). Afterwards nothing reads these files for facts any more.

  Zusagen.md            promises become tasks with people (task_person)
  notes with tasks      a last look: what was ticked while the app was closed is done
  Veranstaltungen.md, Speaking-Tracker.md    table event
  Workplace Beiträge.md tables post and post_image
  hints.json            what to bring and to expect, at the meeting
  aliases.json          words that recognize a project
  columns of the board  a column of one's own with a role sets the state; "Diese Woche" becomes a planned day

No file is changed or deleted. What is not certain is not decided here: two tasks that may be the same become a suggestion, and what has no
place comes back in report["left"]. Everything happens in one transaction and only once for each database.
"""
import datetime as dt
import json
import re

import project_basics
import upgrade_tasks

DONE = "files_taken_over"               # meta: the report
LINE = re.compile(r"^\s*[-*]\s+(?:\[( |x|X)\]\s+)?\*\*(.+?)\s*(?:→|->)\s*(.+?):\*\*\s*(.+)$")
LINK = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\|([^\]]*))?\]\]")
DAY = r"(\d{1,2}\.\d{1,2}\.(?:\d{4}|\d{2})?)"
MONTHS = "januar februar märz april mai juni juli august september oktober november dezember".split()
STOP = set("und oder der die das den dem des ein eine einen einer für mit von vom zur zum auf aus bei bis nach über unter dazu danach noch wieder sowie seit sich ist sind wird nicht "
           "termin schicken senden klären prüfen vorbereiten erstellen machen fragen".split())
LIKE, COMMON = .5, 3                    # share and number of common words from which two tasks are shown as possibly the same


def plain(s):
    s = LINK.sub(lambda m: m.group(2) or m.group(1).rsplit("/", 1)[-1], str(s or ""))
    return re.sub(r"\s+", " ", re.sub(r"[*_`]{1,3}(?=\S)|(?<=\S)[*_`]{1,3}", "", s)).strip(" ·")


def words(text):
    return {w[:7] for w in re.findall(r"[a-zäöüß0-9]{3,}", plain(text).casefold()) if w not in STOP and not w.isdigit()}


def fold(s):
    return re.sub(r"\W+", " ", plain(s)).strip().casefold()


def date_of(s, today):
    """A day as the files write it: 2026-12-30, 2026-12, 30.12.2026, 30.12. (closest to today) or „März 2027“. "" when it is none."""
    s = str(s or "").strip()
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
            return dt.date.fromisoformat(s).isoformat()
        if re.fullmatch(r"\d{4}-\d{2}", s):
            return dt.date.fromisoformat(s + "-01").isoformat()[:7]
        m = re.match(r"(\d{1,2})\.(\d{1,2})\.(\d{4}|\d{2})?(?!\d)", s)
        if m:
            d, mo, y = int(m.group(1)), int(m.group(2)), m.group(3)
            if y:
                return dt.date(int(y) + (2000 if len(y) == 2 else 0), mo, d).isoformat()
            return min((dt.date(today.year + n, mo, d) for n in (-1, 0, 1)), key=lambda x: abs((x - today).days)).isoformat()
    except ValueError:
        return ""
    m = re.match(r"([a-zä]+)\s+(\d{4})", s.casefold())
    return "%s-%02d" % (m.group(2), MONTHS.index(m.group(1)) + 1) if m and m.group(1) in MONTHS else ""


def cells(line):
    return [c.replace("\\|", "|").strip() for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def table(text, heading):
    """Rows below "## heading" as {column: cell}, every column by the first word of its title."""
    m = re.search(r"^##\s+%s[^\n]*\n(.*?)(?=^##\s|\Z)" % heading, text, re.M | re.S)
    head, out = None, []
    for line in (m.group(1).splitlines() if m else []):
        if not line.strip().startswith("|") or re.match(r"^\s*\|\s*:?-", line):
            continue
        if head is None:
            head = [c.casefold().split(" ")[0] for c in cells(line)]
        else:
            out.append(dict(zip(head, cells(line))))
    return out


# ---------------------------------------------------------------- the files
def promises(text, me, today):
    """Every promise of Zusagen.md, also those on hold and the finished ones."""
    out, part = [], ""
    for line in (text or "").splitlines():
        if line.startswith("## "):
            part = line[3:].strip().casefold()
        m = LINE.match(line)
        if not m:
            continue
        box, a, b, rest = m.group(1), m.group(2).strip(), m.group(3).strip(), m.group(4)
        mine = a.casefold() in me
        if not mine and b.casefold() not in me:
            continue
        due, since = (re.search(r"(?:%s)\s+%s" % (w, DAY), rest) for w in ("bis|fällig", "seit"))
        src = LINK.findall(rest)
        body = re.sub(r"\s*·\s*(?:seit|bis|fällig)\s+" + DAY, "", rest)
        body = re.sub(r"\s*·\s*\[\[[^\]]+\]\]\s*$", "", body)
        hint = re.search(r"\s*·\s*Hinweis:\s*(.+?)\s*$", body)
        body = body[:hint.start()] + " (%s)" % hint.group(1) if hint else body
        out.append({"mine": mine, "names": [x.strip() for x in re.split(r",\s*|\s+und\s+", b if mine else a) if x.strip()], "text": plain(body), "due": date_of(due and due.group(1), today),
                    "since": date_of(since and since.group(1), today), "done": (box or " ") != " " or part.startswith("erledigt"), "hold": part.startswith("zurückgestellt"),
                    "source": src[-1][0].strip() if src else "", "raw": line.strip()})
    return out


def events(text, talks, today):
    """Rows of Veranstaltungen.md and of Speaking-Tracker.md. A talk is an event with the status "vortrag"."""
    out = []
    for r in table(text or "", "Veranstaltungen"):
        if plain(r.get("veranstaltung")):
            status = r.get("status", "").casefold()
            out.append({"title": plain(r["veranstaltung"]), "when": r.get("von", ""), "until": r.get("bis", ""), "place": plain(r.get("ort")), "organizer": plain(r.get("veranstalter")), "relation": r.get("bezug", ""),
                        "kind": plain(r.get("art")), "status": status if status in ("vortrag", "dabei", "geplant", "interessant", "nein") else "", "link": r.get("link", ""), "note": r.get("notiz", "")})
    part = year = ""
    for line in (talks or "").splitlines():
        if line.startswith("## "):
            part, year = line[3:].strip(), ""
        elif line.startswith("### "):
            year = (re.match(r"###\s+(\d{4})", line) or ["", ""])[1]
        elif line.startswith("|") and not re.match(r"^\|\s*:?-", line) and "Datum" not in line and (part.startswith("Geplant") or year):
            c = cells(line) + ["", "", ""]
            if plain(c[1]):
                when = c[0] + year if re.fullmatch(r"\d{1,2}\.\d{1,2}\.", c[0].strip()) else c[0]
                out.append({"title": plain(c[1]), "when": when, "until": "", "place": plain(c[2]), "organizer": "", "relation": "", "kind": "", "status": "vortrag", "link": "", "note": " · ".join(x for x in c[3:] if x)})
    for e in out:
        e["starts_on"], e["ends_on"] = date_of(e["when"], today), date_of(e.pop("until"), today)
        if not e["starts_on"] and plain(e["when"]):
            e["note"] = " · ".join(x for x in ("Zeitpunkt: " + plain(e["when"]), e["note"]) if x)
    return out


def posts(text):
    """Ideas for posts, as the job "beitraege" wrote them."""
    m, out = re.search(r"^Stand:\s*(\d{4}-\d{2}-\d{2})", text or "", re.M), []
    names = {"anlass": "occasion", "thema": "topic", "format": "format", "warum": "reason", "pruefen": "check_first"}
    for block in re.split(r"^## ", text or "", flags=re.M)[1:]:
        lines = block.split("\n")
        p, n = {"title": lines[0].strip(), "images": [], "status": "offen", "created": m.group(1) if m else ""}, 1
        while n < len(lines) and (not lines[n].strip() or lines[n].startswith("- ")):
            f = re.match(r"^- (id|status|anlass|thema|format|warum|pruefen|bild):\s*(.*)$", lines[n])
            if lines[n].strip() and not f:
                break
            if f and f.group(1) == "bild":
                b = [x.strip() for x in f.group(2).split("|")] + ["", ""]
                if b[0]:
                    p["images"].append({"path": b[0], "alt": b[1], "by_ai": int(b[2] == "ki")})
            elif f:
                p[names.get(f.group(1), f.group(1))] = f.group(2).strip()
            n += 1
        p["text"] = "\n".join(lines[n:]).strip()
        if p["title"]:
            p["status"] = p["status"] if p["status"] in ("offen", "gemerkt", "verworfen", "gepostet") else "offen"
            out.append(p)
    return out


# ---------------------------------------------------------------- into the database
class Taker:
    def __init__(self, db, find, today, now):
        self.db, self.find, self.today, self.now = db, find, today, now
        self.rep = {"new": {}, "joined": 0, "left": []}

    def rows(self, sql, *a):
        return [dict(r) for r in self.db.execute(sql, a)]

    def put(self, table, **v):
        upgrade_tasks._put(self.db, table, **v)

    def count(self, what, n=1):
        self.rep["new"][what] = self.rep["new"].get(what, 0) + n

    def lost(self, what, of, value=""):
        self.rep["left"].append({"what": what, "of": str(of)[:120], "value": value})

    def person(self, nr, name, role):
        name = plain(re.sub(r"\s*\([^)]*\)", "", name))
        r = self.find(name, "person")
        if r:
            self.db.execute("INSERT OR IGNORE INTO task_person VALUES (?, ?, ?)", (nr, r["id"], role))
            self.db.execute("DELETE FROM task_person WHERE aufgabe_nr = ? AND person_id = ? AND role = 'about'", (nr, r["id"]))
        return bool(r)

    def last_look(self, lines):
        """lines: [{tid, open, text}] of all notes. Until 2.6 a tick in a note counted, so one set while the app was closed still does."""
        seen = {}
        for x in lines:
            if x.get("tid"):
                seen.setdefault(x["tid"], []).append(x)
        for r in self.rows("SELECT nr, text FROM aufgabe WHERE geloescht IS NULL AND status IN ('offen','in Arbeit','wartet')"):
            L = seen.get("A-%d" % r["nr"]) or []
            if L and not any(x["open"] for x in L):
                self.db.execute("UPDATE aufgabe SET status = 'erledigt', spalte = '', erledigt = ?, geaendert = ? WHERE nr = ?", (self.now, self.now, r["nr"]))
                self.count("ticked")

    def columns(self, cols):
        """cols: [{id, role}] of the board. The planned day for "Diese Woche" is the last working day of the week, unless the task has a date."""
        for c in cols:
            state = {"arbeit": "in Arbeit", "wartet": "wartet"}.get(c.get("role"))
            if state:
                self.db.execute("UPDATE aufgabe SET status = ? WHERE spalte = ? AND status = 'offen'", (state, c["id"]))
        d = self.today
        friday = d + dt.timedelta(days=(4 - d.weekday()) % 7)
        n = self.db.execute("UPDATE aufgabe SET geplant = ? WHERE spalte = 'woche' AND frist = '' AND geplant = '' AND status = 'offen' AND geloescht IS NULL", (friday.isoformat(),)).rowcount
        self.db.execute("UPDATE aufgabe SET spalte = '' WHERE spalte IN ('woche','backlog','hold','arbeit','wartet')")
        if n:
            self.count("planned", n)

    def take_promises(self, L):
        pool = [(r, words(r["text"])) for r in self.rows("SELECT nr, text, status, projekt_id, frist FROM aufgabe WHERE geloescht IS NULL AND status <> 'entfallen'")]
        for z in L:
            w = words(z["text"])
            same = next((r for r, _ in pool if fold(r["text"]) == fold(z["text"]) and (r["status"] in upgrade_tasks.CLOSED) == z["done"]), None)
            if same:
                nr = same["nr"]
                self.db.execute("UPDATE aufgabe SET frist = CASE WHEN frist = '' THEN ? ELSE frist END WHERE nr = ?", (z["due"], nr))
                self.rep["joined"] += 1
                if z["due"] and same["frist"] not in ("", z["due"]):
                    self.lost("Die Zusage nannte ein anderes Datum, es gilt das der Aufgabe", "A-%d %s" % (nr, z["text"]), z["due"])
            else:
                state = "erledigt" if z["done"] else "offen" if z["mine"] else "wartet"
                nr = upgrade_tasks.add_task(self.db, self.now, text=z["text"], status=state, frist=z["due"], erstellt=z["since"] or self.now, erledigt=self.now if z["done"] else None,
                                            document_id=upgrade_tasks.document(self.db, z["source"] and re.sub(r"(\.md)?$", ".md", z["source"], count=1), self.now))
                self.count("promise")
                if z["source"]:                 # the note says where it came from, the task never had a line of its own there
                    self.rep.setdefault("no_line", []).append(nr)
            unknown = [n for n in z["names"] if not self.person(nr, n, "gets" if z["mine"] else "does")]
            if unknown and not same:            # the name must not get lost
                self.db.execute("UPDATE aufgabe SET text = ? WHERE nr = ?", ("%s %s: %s" % ("Für" if z["mine"] else "Von", ", ".join(unknown), z["text"]), nr))
            if unknown:
                self.lost("Person einer Zusage steht nicht in den Kontakten", ", ".join(unknown), "A-%d %s" % (nr, z["text"]))
            if z["hold"]:
                self.lost("Zusage war zurückgestellt und ist jetzt eine offene Aufgabe ohne Termin", "A-%d" % nr, z["text"])
            if same or z["done"]:
                continue
            near = sorted(((len(w & x) / min(len(w), len(x)), r) for r, x in pool if len(w & x) >= COMMON), key=lambda t: (-t[0], t[1]["nr"]))
            for share, r in near[:3]:
                if share >= LIKE:
                    self.put("suggestion", id=project_basics.new_id("sug"), projekt_id=r["projekt_id"], target_table="aufgabe", target_id="A-%d" % nr, payload=json.dumps({"same_as": r["nr"]}),
                             text="Dieselbe Aufgabe? „%s“ und „%s“%s" % (z["text"][:160], r["text"][:160], " (dort schon erledigt)" if r["status"] in upgrade_tasks.CLOSED else ""), created=self.now, changed=self.now)
                    self.count("same")

    def take_events(self, L):
        seen = {}
        for e in L:
            key = (fold(e["title"]), e["starts_on"])
            if key in seen:                      # stood in both files
                if e["status"] == "vortrag":
                    self.db.execute("UPDATE event SET status = 'vortrag' WHERE id = ?", (seen[key],))
                self.rep["joined"] += 1
                continue
            seen[key] = rid = project_basics.new_id("evt")
            self.put("event", id=rid, **{f: e[f] for f in ("title", "place", "organizer", "relation", "kind", "status", "link", "note")}, starts_on=e["starts_on"] or None, ends_on=e["ends_on"] or None, created=self.now, changed=self.now)
            self.count("event")
            if not e["starts_on"]:
                self.lost("Veranstaltung ohne lesbares Datum", e["title"], plain(e["when"]))

    def take_posts(self, L):
        used = set()
        for n, p in enumerate(L):
            rid = p.get("id") if re.fullmatch(r"[0-9A-Za-z-]{1,30}", p.get("id") or "") and p["id"] not in used else project_basics.new_id("pst")
            used.add(rid)
            self.put("post", id=rid, created=p["created"] or self.now, changed=self.now, **{f: p.get(f, "") for f in ("title", "status", "occasion", "topic", "format", "reason", "check_first", "text")})
            for i, b in enumerate(p["images"], 1):
                self.put("post_image", post_id=rid, position=i, document_id=upgrade_tasks.document(self.db, b["path"], self.now), alt=b["alt"], by_ai=b["by_ai"])
            self.count("post")

    def take_hints(self, hints, keys):
        """keys: {key of a meeting, also a former one: id}. Up to 2.6 both places were compared all the time, so only gaps are filled here."""
        for key, L in (hints or {}).items():
            L = [x for x in L or [] if str(x.get("text") or "").strip()]
            if not L:
                continue
            if key not in keys:
                self.lost("Hinweis zu einem Termin, den es nicht mehr gibt", key.split("|", 1)[-1], " / ".join(x["text"] for x in L))
                continue
            of = lambda kind: "\n".join(x["text"].strip() for x in L if x.get("kind") == kind)
            for f, v in (("mitbringen", of("bring")), ("erwarten", of("expect")), ("hinweise", of(None))):
                if v and self.db.execute("UPDATE termin SET %s = ? WHERE id = ? AND trim(%s) = ''" % (f, f), (v, keys[key])).rowcount:
                    self.count("hint")

    def take_words(self, pairs):
        for x in pairs or []:
            if not (isinstance(x, (list, tuple)) and len(x) == 2 and all(str(y).strip() for y in x)):
                continue
            p = self.find(x[1], "projekt")
            if not p:
                self.lost("Stichwort für ein Projekt, das es nicht gibt", x[1], x[0])
            elif self.db.execute("INSERT OR IGNORE INTO alias (name, typ, ref_id, kind) VALUES (?, 'projekt', ?, 'keyword')", (str(x[0]).strip(), p["id"])).rowcount:
                self.count("keyword")


def run(db, find, sources, today=None, now=None):
    """sources: {"promises", "events", "talks", "posts": text; "lines": tasks in notes; "columns", "places": the board, {number: column};
    "hints"; "keys"; "words"; "me": own names}.
    find(name, type) gives the row of a person or project or None. The caller holds the transaction. None when it was done before."""
    if db.execute("SELECT 1 FROM meta WHERE k = ?", (DONE,)).fetchone():
        return None
    today, now, s = today or dt.date.today(), now or dt.datetime.now().isoformat(timespec="seconds"), sources
    t = Taker(db, find, today, now)
    t.last_look(s.get("lines") or [])
    for nr, col in (s.get("places") or {}).items():
        db.execute("UPDATE aufgabe SET spalte = ? WHERE nr = ? AND status IN ('offen','in Arbeit','wartet')", (col, nr))
    t.columns(s.get("columns") or [])
    found = promises(s.get("promises"), {"ich"} | {n.casefold() for n in s.get("me") or ()}, today)
    t.take_promises(found)
    read = {x["raw"] for x in found}
    for line in (s.get("promises") or "").splitlines():
        if re.match(r"\s*[-*]\s+\[.\]\s+\S", line) and line.strip() not in read:
            t.lost("Zeile in Zusagen.md, die sich keiner Zusage von dir oder an dich zuordnen lässt", line.strip())
    t.take_events(events(s.get("events"), s.get("talks"), today))
    t.take_posts(posts(s.get("posts")))
    t.take_hints(s.get("hints"), s.get("keys") or {})
    t.take_words(s.get("words"))
    db.execute("INSERT INTO meta (k, v) VALUES (?, ?)", (DONE, json.dumps(t.rep, ensure_ascii=False)))
    return t.rep
