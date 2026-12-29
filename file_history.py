"""The page „Dateien“ (from 2.20.0): which files of the vault changed lately, what happened to them and where they lie.

Nothing is stored for this. The vault itself is the only source: names, places and times are read from the disk. What happened is taken from the
log work/place writes anyway and from the orders given to the AI. Without such an entry the page says „Geändert“ and nothing more.
The list of files is kept in memory only, is read again in the background and is gone when the program ends.
"""
import datetime as dt
import os
import re
import threading
import time
import unicodedata
from pathlib import Path

import cockpit as c
import filing
import neu

FRESH = 15                          # seconds a list counts as current
BULK, BULK_GAP = 25, 10             # so many files, each within so many seconds of the one before: one transfer, not single changes
HOLD = 0.8                          # seconds
LATE = 150                          # the log is exact to the minute and written after the file
LOG_TAIL = 800_000                  # bytes, some thousand lines
SHOW, SHOW_BULK = 300, 200
LOG = "Protokoll Routinen.md"

CHANGED, MOVED, RENAMED = "Geändert", "Verschoben", "Umbenannt"
LINES = [(re.compile(p), what) for p, what in (
    (r"Dokument fertig: (?P<rel>.+)$", "Von der KI erstellt"),
    (r"KI-Änderung fertig: (?P<rel>.+?\.\w{2,5})(?: \(.*\))?$", "Von der KI geändert"),
    (r"KI-Änderung zurückgenommen: (?P<rel>.+)$", "KI-Änderung zurückgenommen"),
    (r"Übersetzung angelegt: (?P<rel>.+) \(Kopie von .+\)$", "Übersetzung angelegt"),
    (r"Früherer Stand wiederhergestellt: (?P<rel>.+)$", "Früherer Stand wiederhergestellt"),
    (r"PDF erstellt: (?P<rel>.+)$", "Als PDF gespeichert"),
    (r"Leserbericht abgelegt: (?P<rel>.+)$", "Leserbericht der KI"),
    (r"Folien geordnet: (?P<rel>.+?\.\w{2,5}) \(.*\)$", "Folien geordnet"),
    (r"Umbenannt: (?P<old>.+) → (?P<rel>.+)$", RENAMED),
    (r"Verschoben: (?P<old>.+) → (?P<rel>.+)$", MOVED))]
FOLDER_RENAMED = re.compile(r"Ordner umbenannt: (?P<old>.+) → (?P<rel>.+)$")
FILED = re.compile(r"„(?P<name>[^“]+)“ abgelegt in (?P<rel>[^;]+)")
STAMP = re.compile(r"^- (\d{4}-\d{2}-\d{2} \d{2}:\d{2}) · (.+)$")

KINDS = {"pres": ("pptx", "ppt", "odp", "key"), "text": ("docx", "doc", "odt", "rtf"), "pdf": ("pdf",), "table": ("xlsx", "xls", "csv", "ods"),
         "note": ("md", "txt"), "image": ("png", "jpg", "jpeg", "gif", "webp", "svg", "heic")}
KIND_WORDS = (("pres", r"präsentation(?:en)?|powerpoint|pptx?|folien|foliensatz|slides?|presentations?|decks?"), ("text", r"word-?dokumente?|word-?dateien?|textdokumente?|word|docx?"), ("pdf", r"pdfs?"),
              ("table", r"excel|xlsx?|tabellen?|spreadsheets?"), ("note", r"notiz(?:en)?|notes?"), ("image", r"bild(?:er)?|fotos?|images?|pictures?"))
FILLER = set("""der die das den dem des ein eine einen einem einer eines und oder von vom zu zur zum in im an am auf aus bei mit für über nach unter wo ist sind war liegt liegen finde find
zeig zeige mir bitte ich wir meine meinen meiner mein unsere such suche öffne datei dateien dokument dokumente letzte letzten letzter gerade eben noch mal wurde habe hast gemacht erstellt
geändert the a an of for from to on where is my me show find open file files document documents please about""".split())
DAYS = ("montag", "dienstag", "mittwoch", "donnerstag", "freitag", "samstag", "sonntag")
DAYS_EN = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")

_nfc = lambda s: unicodedata.normalize("NFC", s)


# ------------------------------------------------------------------ the files, in memory
def skipped(vault, cfg):
    """Folders that hold copies: the bin and its archive, and a backup folder inside the vault."""
    trash = neu.trash_rel(cfg)
    out = {trash, (trash.rsplit("/", 1)[0] + "/" if "/" in trash else "") + "Papierkorb-Archiv"}
    for d in ((cfg.get("app") or {}).get("backup_dir"), (cfg.get("app") or {}).get("mobil_dir")):
        if d and c.inside(vault, Path(d)) and Path(d).resolve() != vault.resolve():
            out.add(Path(d).resolve().relative_to(vault.resolve()).as_posix())
    return out


def scan(vault, skip=()):
    """[(path, time of the last change)] of every file somebody can see in the vault."""
    out, todo = [], [("", str(vault))]
    while todo:
        rel, d = todo.pop()
        try:
            with os.scandir(d) as entries:
                for e in entries:
                    n = e.name
                    if n.startswith((".", "~$")) or n in filing.HIDDEN or n.endswith(".cockpit-tmp") or n.lower() in c.SYSTEMDATEIEN:
                        continue
                    r = rel + "/" + n if rel else n
                    try:
                        if e.is_dir(follow_symlinks=False):
                            if r not in skip:
                                todo.append((r, e.path))
                        elif e.is_file():
                            out.append((r, e.stat().st_mtime))
                    except OSError:
                        continue
        except OSError:
            continue
    return out


class Files:
    """The list of files. It is read in the background. Whoever asks right after a change waits a moment for the new list, never longer than HOLD."""
    def __init__(self):
        self.done = threading.Event()
        self.lock, self.key, self.items, self.at, self.busy, self.old, self.took = threading.Lock(), None, None, 0.0, False, False, 0.0

    def stale(self):
        self.old = True

    def get(self, vault, cfg):
        skip = skipped(vault, cfg)
        key = (str(vault), tuple(sorted(skip)))
        soon = False
        with self.lock:
            if key != self.key:
                self.key, self.items, self.at, self.busy = key, None, 0.0, False
            if not self.busy and (self.items is None or self.old or time.time() - self.at > max(FRESH, 10 * self.took)):
                soon = self.old or self.items is None
                self.busy, self.old = True, False
                self.done.clear()
                threading.Thread(target=self._read, args=(key, vault, skip), daemon=True).start()
        if soon:
            self.done.wait(HOLD)
        with self.lock:
            return self.items, self.busy, self.at

    def _read(self, key, vault, skip):
        t, L = time.time(), None
        try:
            L = scan(vault, skip)
        finally:
            with self.lock:
                if key == self.key:
                    self.busy, self.at, self.took = False, time.time(), time.time() - t
                    if L is not None:
                        self.items = L
                    self.done.set()


FILES = Files()


def own(rel):
    """True for files work/place writes itself all the time: the pages of contacts and meetings, its log, its lists and the promises. They are no news."""
    parts = rel.split("/")
    if parts[0] in ("Personen", "Organisationen", "Termine") or parts[-1] in c.SPECIAL:
        return True
    top = c.PATHS["cockpit"] + "/"
    return rel.startswith(top) and not rel.startswith((filing.loose() + "/", top + "Vorlagen/", top + "Briefings/"))


# ------------------------------------------------------------------ what happened
def log_tail(vault):
    f = vault / c.PATHS["cockpit"] / "Briefings" / LOG
    try:
        with open(f, "rb") as h:
            h.seek(max(0, f.stat().st_size - LOG_TAIL))
            return h.read().decode("utf-8", "ignore")
    except OSError:
        return ""


def _time(s):
    try:
        return dt.datetime.fromisoformat(s).timestamp()
    except (TypeError, ValueError):
        return 0.0


def events(text, chat=None):
    """{path: [{at, what, note}]}, oldest first, read from the log. A moved file takes its earlier events along."""
    out = {}
    put = lambda rel, at, what, note="": out.setdefault(_nfc(rel.strip()), []).append({"at": at, "what": what, "note": note})
    for l in text.splitlines():
        m = STAMP.match(l.strip())
        if not m:
            continue
        at, said = _time(m.group(1)), m.group(2).strip()
        if said.startswith("Inbox Upload:"):
            for x in FILED.finditer(said):
                put(x.group("rel"), at, "Aus der Inbox abgelegt")
            continue
        x = FOLDER_RENAMED.match(said)
        if x:                                       # every file in it takes its events along
            a, b = _nfc(x.group("old").strip()) + "/", _nfc(x.group("rel").strip()) + "/"
            for rel in [r for r in out if r.startswith(a)]:
                out[b + rel[len(a):]] = out.pop(rel)
            continue
        for find, what in LINES:
            x = find.match(said)
            if not x:
                continue
            if what in (MOVED, RENAMED):
                a, b = _nfc(x.group("old").strip()), _nfc(x.group("rel").strip())
                before = out.pop(a, [])
                out[b] = before
                same = a.rsplit("/", 1)[-1] == b.rsplit("/", 1)[-1]
                put(b, at, what, "aus " + a.rsplit("/", 1)[0].replace("/", " › ") if "/" in a and same else a.rsplit("/", 1)[-1])
            else:
                put(x.group("rel"), at, what)
            break
    for rel, L in (chat or {}).items():             # what the AI was asked to do stands with the order
        for o in L if isinstance(L, list) else ():
            if o.get("modus") != "aendern" or o.get("status") != "fertig":
                continue
            at, mine = _time(o.get("ended") or o.get("at")), out.setdefault(_nfc(rel), [])
            hit = next((e for e in mine if e["what"] == "Von der KI geändert" and not e["note"] and abs(e["at"] - at) < LATE), None)
            if hit:
                hit["note"] = str(o.get("text") or "")
            else:
                mine.append({"at": at, "what": "Von der KI geändert", "note": str(o.get("text") or "")})
    for L in out.values():
        L.sort(key=lambda e: e["at"])
    return out


def former(text, rel):
    """[(earlier path, until)] of a file that was moved or renamed, the newest first. Its copies lie under the earlier path."""
    out, now = [], _nfc(rel)
    for l in reversed(text.splitlines()):
        m = STAMP.match(l.strip())
        x = m and re.match(r"(?:(?P<dir>Ordner umbenannt)|Umbenannt|Verschoben): (?P<old>.+) → (?P<rel>.+)$", m.group(2).strip())
        if not x:
            continue
        a, b = _nfc(x.group("old").strip()), _nfc(x.group("rel").strip())
        if x.group("dir") and now.startswith(b + "/"):
            now = a + now[len(b):]
        elif not x.group("dir") and now == b:
            now = a
        else:
            continue
        out.append((now, _time(m.group(1)) + 60))
    return out


def last(rel, mtime, known):
    """The newest event of a file: (time, what). A change nobody noted down is „Geändert“."""
    L = known.get(_nfc(rel)) or ()
    if L and L[-1]["at"] + LATE >= mtime:
        return max(L[-1]["at"], min(mtime, L[-1]["at"] + 59)), L[-1]["what"]
    return mtime, CHANGED


def bulks(rows):
    """Many files at once are a transfer, for example of a cloud folder. rows: [(time, what, path)], newest first. Returns (single rows, [rows of one transfer])."""
    single, out, run = [], [], []

    def close():
        (out.append(list(run)) if len(run) >= BULK else single.extend(run))
        run.clear()
    for r in rows:
        if r[1] != CHANGED:
            single.append(r)
            continue
        if run and run[-1][0] - r[0] > BULK_GAP:
            close()
        run.append(r)
    close()
    single.sort(key=lambda r: -r[0])
    return single, out


# ------------------------------------------------------------------ asking for a file in one's own words
def understand(q, today=None):
    """„die Präsentation von gestern zur Datenplattform“ → {"kind", "since", "until", "words"}. Days as datetime.date, until is included."""
    today, t = today or dt.date.today(), " " + _nfc(str(q or "")).lower() + " "
    out = {"kind": "", "since": None, "until": None, "words": []}

    def take(pattern):
        nonlocal t
        m = re.search(r"(?<!\w)(?:%s)(?!\w)" % pattern, t)
        if m:
            t = t[:m.start()] + " " + t[m.end():]
        return m
    week = today - dt.timedelta(days=today.weekday())
    for pattern, a, b in ((r"vorgestern|day before yesterday", 2, 2), (r"seit gestern|since yesterday", 1, 0), (r"gestern|yesterday", 1, 1), (r"heute|today", 0, 0)):
        if take(pattern):
            out.update(since=today - dt.timedelta(days=a), until=today - dt.timedelta(days=b))
            break
    else:
        if take(r"(?:von |aus |in )?(?:der )?(?:letzten?|vorigen?|vergangenen?) woche|last week"):
            out.update(since=week - dt.timedelta(days=7), until=week - dt.timedelta(days=1))
        elif take(r"(?:von |aus |in )?(?:dieser?) woche|this week"):
            out.update(since=week, until=today)
        elif take(r"(?:von |aus |in )?(?:dem |im )?(?:letzten|vorigen|vergangenen) monat|last month"):
            end = today.replace(day=1) - dt.timedelta(days=1)
            out.update(since=end.replace(day=1), until=end)
        elif take(r"(?:von |aus |in )?(?:diesem|diesen) monat|this month"):
            out.update(since=today.replace(day=1), until=today)
        else:
            for i, names in enumerate(zip(DAYS, DAYS_EN)):
                if take(r"(?:vom |am |von |on |from )(?:letzten |last )?(?:%s)" % "|".join(names)):
                    day = today - dt.timedelta(days=(today.weekday() - i) % 7 or 7)
                    out.update(since=day, until=day)
                    break
    for kind, pattern in KIND_WORDS:
        if take(pattern):
            out["kind"] = kind
            break
    out["words"] = [w for w in re.findall(r"\w(?:[\w.&+-]*\w)?", t) if w not in FILLER and (len(w) > 1 or w.isdigit())]
    return out


def _plain(s):
    s = _nfc(s).lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        s = s.replace(a, b)
    return re.sub(r"[\s_\-.,/]+", " ", s)


def _hits(words, text):
    """How many words stand in the text. Speech bends words: „Datenplattformen“ finds „Datenplattform“."""
    return sum(1 for w in words if w in text or len(w) > 6 and w[:-2] in text)


def _under(rel, folder):
    return not folder or rel.startswith(folder + "/")


def _row(at, what, rel):
    name = rel.rsplit("/", 1)[-1]
    return {"rel": rel, "name": name, "ext": name.rsplit(".", 1)[-1].lower() if "." in name else "", "at": dt.datetime.fromtimestamp(at).isoformat(timespec="seconds"), "what": what}


GROUPS = {"f": ("pptx", "ppt", "odp", "key"), "t": ("docx", "doc", "odt", "rtf", "pdf", "txt"), "n": ("md",)}         # the filter of the project page: slides, texts, notes


def recent(files, known, days=1, folder="", q="", today=None, group="", news=None):
    """The list in the middle and the numbers at the folders. files: from scan(), known: from events(). days 0: everything.
    news: the numbers count so many days, without it as many as the list shows, and since yesterday when it shows everything."""
    today, folder = today or dt.date.today(), filing._tidy(folder)
    midnight = lambda d: dt.datetime.combine(d, dt.time()).timestamp()
    since, fresh = midnight(today - dt.timedelta(days=days)) if days else 0, midnight(today - dt.timedelta(days=news or days or 1))
    inside_own = bool(folder) and own(folder + "/x")

    if group in GROUPS:
        files = [f for f in files if f[0].rsplit(".", 1)[-1].lower() in GROUPS[group]]
    rows, every = [], []
    want = understand(q, today) if str(q or "").strip() else None
    for rel, mtime in files:
        at, what = last(rel, mtime, known)
        mine = own(rel)
        if want:
            every.append((at, what, rel))
        if at >= min(since, fresh) and not mine:
            rows.append((at, what, rel))
    rows.sort(key=lambda r: -r[0])
    new = bulks([r for r in rows if r[0] >= fresh])[0]
    rows = [r for r in rows if r[0] >= since]
    counts = {}
    for _, _, rel in new:
        d = rel
        while "/" in d:
            d = d.rsplit("/", 1)[0]
            counts[d] = counts.get(d, 0) + 1
    out = {"counts": counts, "all": len(new), "new": [r[2] for r in new], "asked": None, "elsewhere": 0, "bulk": []}

    if want:
        a, b = want["since"] and midnight(want["since"]), want["until"] and midnight(want["until"] + dt.timedelta(days=1))
        words, ends, found = [_plain(w) for w in want["words"]], KINDS.get(want["kind"]), []
        for r in every:
            if a and not a <= r[0] < b or ends and r[2].rsplit(".", 1)[-1].lower() not in ends or own(r[2]) and not (inside_own and _under(r[2], folder)):
                continue
            n = _hits(words, _plain(r[2])) if words else 1
            if n:
                found.append((n, r))
        best = max((n for n, _ in found), default=0)
        rows = sorted((r for n, r in found if n == best), key=lambda r: -r[0])
        here = [r for r in rows if _under(r[2], folder)]
        out.update(asked={"kind": want["kind"], "words": want["words"], "since": want["since"] and want["since"].isoformat(), "until": want["until"] and want["until"].isoformat(),
                          "part": bool(words) and 0 < best < len(words)}, elsewhere=len(rows) - len(here))
    elif inside_own or folder and not days:         # a folder of work/place itself, or everything a folder holds: then nothing is left out
        here = sorted((x for x in ((*last(rel, m, known), rel) for rel, m in files if _under(rel, folder)) if x[0] >= since), key=lambda r: -r[0])
    elif not days:
        here = rows
    else:
        single, many = bulks(rows)
        here = [r for r in single if _under(r[2], folder)]
        for run in many:
            run = [r for r in run if _under(r[2], folder)]
            if run:
                top = os.path.commonpath([r[2].rsplit("/", 1)[0] if "/" in r[2] else "" for r in run]).replace("\\", "/")
                out["bulk"].append({"n": len(run), "from": _row(*run[-1])["at"], "at": _row(*run[0])["at"], "dir": top, "items": [_row(*r) for r in run[:SHOW_BULK]]})
    out.update(total=len(here), items=[_row(*r) for r in here[:SHOW]])
    return out


def story(rel, mtime, known, versions=()):
    """The history of one file, newest first: noted events, copies made before a change and the last change if nobody noted it down."""
    L = [dict(e) for e in known.get(_nfc(rel)) or ()]
    for v in versions:
        at = _time(v.get("when"))
        if at and not any(abs(e["at"] - at) < LATE * (4 if v.get("ai") else 1) for e in L):
            L.append({"at": at, "what": "Von der KI geändert" if v.get("ai") else CHANGED, "note": v.get("label") or ""})
    if not any(e["at"] + LATE >= mtime for e in L):
        L.append({"at": mtime, "what": CHANGED, "note": ""})
    return [dict(e, at=dt.datetime.fromtimestamp(e["at"]).isoformat(timespec="minutes")) for e in sorted(L, key=lambda e: -e["at"])][:40]
