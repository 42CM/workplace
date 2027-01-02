"""The second count for linktest.py: a small reader that works out from the notes what belongs to whom, without any code of the app.

It uses only the raw files and a read-only look at the names in System/kern.db. Nothing here may import a module of work/place: a test that
counts with the code under test finds nothing. Rules, on purpose few and strict:

- A section of a daily note (or the text before the first "##") belongs to a project when it points to the project, its folder or a file in the folder,
  or writes its full name or the abbreviation given in brackets in the name.
- It belongs to an organisation when it belongs to one of its projects, points to the organisation or its folder, or writes its name, another name or
  the short name.
- It is about a person when it points to the person or writes the full name.
- Somebody was there on a day when the head of the note lists the person ("kontakte", "personen"), or a section points to the person.
"""
import re
import sqlite3
import unicodedata
from pathlib import Path

LINK = re.compile(r"\[\[([^\[\]]+?)\]\]")
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
TAG = re.compile(r"(?:^|(?<=[\s(,;]))#([A-Za-zÄÖÜäöüß][\wÄÖÜäöüß/-]{1,40})")
CANCELLED = re.compile(r"\b(?:abgesagt|ausgefallen|entfällt|cancell?ed)\b", re.I)
ASSIGN = re.compile(r"(?m)^\**(?:Projekt|Kontakt):?\**:?[ \t]*(\[\[[^\]]+\]\])[ \t]*$")
PEOPLE_FIELDS = ("kontakte", "personen", "teilnehmende")


def flat(s):
    """One spelling for comparing: composed letters, one space, no upper case."""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", str(s or ""))).strip().casefold()


def head_of(text):
    """Head of a note as {field: [values]}, and the text below it."""
    text = unicodedata.normalize("NFC", text.lstrip("\ufeff").replace("\r\n", "\n"))
    m = re.match(r"---[ \t]*\n(.*?)\n---[ \t]*(?:\n|$)", text, re.S)
    if not m:
        return {}, text
    out, field = {}, None
    for line in m.group(1).split("\n"):
        k = re.match(r"([\wÄÖÜäöüß-]+):\s*(.*)$", line)
        if k:
            field, v = k.group(1).casefold(), k.group(2).strip()
            if v.startswith("[") and v.endswith("]") and not v.startswith("[["):
                out[field] = [x.strip().strip("\"'") for x in re.split(r",(?![^\[]*\]\])", v[1:-1]) if x.strip()]
            else:
                out[field] = [v.strip("\"'")] if v else []
        elif field and re.match(r"\s*-\s+", line):
            out.setdefault(field, []).append(re.sub(r"^\s*-\s+", "", line).strip().strip("\"'"))
    return out, text[m.end():]


def target(link):
    """Where [[a/b.md#c|d]] points to: "a/b"."""
    return re.sub(r"\.md$", "", link.split("|")[0].rstrip("\\").split("#")[0].strip().lstrip("/"), flags=re.I)


class Names:
    """Who exists: organisations, people and projects with their names, straight from the database."""

    def __init__(self, vault):
        db = sqlite3.connect((Path(vault) / "System" / "kern.db").as_uri() + "?mode=ro", uri=True)
        db.row_factory = sqlite3.Row
        rows = lambda sql: [dict(r) for r in db.execute(sql)]
        also = {}
        for r in rows("SELECT name, ref_id FROM alias WHERE kind != 'keyword'"):
            also.setdefault(r["ref_id"], []).append(r["name"])
        doc = {r["id"]: r["path"] for r in rows("SELECT id, path FROM document")}
        self.orgs = {r["id"]: dict(r, also=also.get(r["id"], [])) for r in rows("SELECT * FROM organisation WHERE geloescht IS NULL")}
        self.people = {r["id"]: dict(r, also=also.get(r["id"], [])) for r in rows("SELECT * FROM person WHERE geloescht IS NULL")}
        self.projects = {r["id"]: dict(r, also=also.get(r["id"], []), note=doc.get(r["document_id"]) or "") for r in rows("SELECT * FROM projekt WHERE geloescht IS NULL")
                         if not doc.get(r["document_id"]) or (Path(vault) / doc[r["document_id"]]).is_file()}        # a folder left out of the copy is left out here as well
        for p in self.projects.values():          # finished projects too: their tags still belong to the client
            f = Path(vault) / p["note"]
            p["tags"] = head_of(f.read_text(encoding="utf-8", errors="replace"))[0].get("tags") or [] if p["note"] and f.is_file() else []
        self.staff, self.team = {o: set() for o in self.orgs}, {p: set() for p in self.projects}
        for r in rows("SELECT * FROM zugehoerig WHERE ends_on IS NULL OR ends_on >= date('now', 'localtime')"):
            if r["organisation_id"] in self.staff and r["person_id"] in self.people:
                self.staff[r["organisation_id"]].add(r["person_id"])
        for r in rows("SELECT projekt_id, person_id FROM team_member WHERE ends_on IS NULL OR ends_on >= date('now', 'localtime')"):
            if r["projekt_id"] in self.team and r["person_id"] in self.people:
                self.team[r["projekt_id"]].add(r["person_id"])
        self.tasks = {p: [] for p in self.projects}          # texts of the open tasks
        for r in rows("SELECT a.projekt_id, coalesce(nullif(a.text, ''), l.text) AS text FROM aufgabe a LEFT JOIN log_entry l ON l.id = a.log_id "
                      "WHERE a.geloescht IS NULL AND a.status IN ('offen', 'in Arbeit', 'wartet')"):
            if r["projekt_id"] in self.tasks:
                self.tasks[r["projekt_id"]].append(r["text"])
        self.jobs, self.teams = rows("SELECT * FROM zugehoerig"), rows("SELECT * FROM team_member")
        self.meetings = rows("SELECT t.*, m.projekt_id FROM termin t LEFT JOIN meeting_project m ON m.termin_id = t.id AND m.main = 1 WHERE t.geloescht IS NULL AND t.entfallen IS NULL")
        open_ = rows("SELECT a.nr, a.projekt_id, a.frist, a.geplant, coalesce(nullif(a.text, ''), l.text) AS text FROM aufgabe a LEFT JOIN log_entry l ON l.id = a.log_id "
                     "WHERE a.geloescht IS NULL AND a.status IN ('offen', 'in Arbeit', 'wartet')")
        self.task_home, self.open_tasks = {r["nr"]: r["projekt_id"] for r in open_}, open_
        self.unknown, self.firms, self.dates = {}, {}, []      # read() fills them: names without a record, companies behind a name, dates that disagree
        db.close()
        self.link, self.folder, words = {}, [], {}
        twice = set()

        def say(kind, i, name, text=True):
            n = flat(name)
            if len(n) < 2:
                return
            if self.link.setdefault(n, (kind, i)) != (kind, i):
                twice.add(n)
            if text:
                words.setdefault(re.sub(r"\s+", " ", unicodedata.normalize("NFC", name)).strip(), (kind, i))
        for i, o in self.orgs.items():
            for n in [o["name"]] + o["also"]:
                say("org", i, n)
            for n in re.split(r"[,;/]", o.get("kurz") or ""):
                say("org", i, n.strip())
        for i, p in self.people.items():
            for n in [p["name"]] + p["also"]:
                say("person", i, n, " " in n.strip())
        for i, p in self.projects.items():
            for n in [p["name"]] + p["also"]:
                say("project", i, n)
            for n in re.findall(r"\(([A-ZÄÖÜ][A-ZÄÖÜ0-9]{2,})\)", p["name"]):
                say("project", i, n)
            parts = Path(unicodedata.normalize("NFC", p["note"])).parts
            if len(parts) >= 4:          # Projekte/Kunde/Projekt/Notiz.md
                self.folder.append((flat("/".join(parts[:-1])), "project", i))
                say("project", i, parts[-2], False)
                if p.get("kunde_id") in self.orgs:
                    self.folder.append((flat("/".join(parts[:-2])), "org", p["kunde_id"]))
        for n in twice:                  # a name for two entries says nothing for sure
            self.link.pop(n, None)
        words = {w: x for w, x in words.items() if flat(w) not in twice}
        self.folder.sort(key=lambda x: -len(x[0]))
        self.words = words
        self.topic = {w for w in words if words[w][0] == "project" and w.isalpha() and w[1:].islower()}      # one ordinary word: may be the subject and not the project
        self.rx = re.compile(r"(?<!\w)(%s)(?!\w)" % "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True))) if words else None

    def of_link(self, link):
        t = flat(target(link))
        for d, kind, i in self.folder:
            if t == d or t.startswith(d + "/"):
                return kind, i
        return self.link.get(re.sub(r"^!\s*", "", t.rsplit("/", 1)[-1]))

    def of_text(self, text, head=""):
        """Everything a text is about, and the people it points to with a link."""
        hits, linked = set(), set()
        for m in LINK.finditer(text):
            x = self.of_link(m.group(1))
            if x:
                hits.add(x)
                if x[0] == "person":
                    linked.add(x[1])
        plain = LINK.sub(lambda m: m.group(1).split("|")[1] if "|" in m.group(1) else "", text)
        found = {m.group(1) for m in self.rx.finditer(plain)} if self.rx else set()
        hits |= {self.words[w] for w in found - self.topic}
        around = {i for k, i in hits if k == "org"} | {self.projects[i]["kunde_id"] for k, i in hits if k == "project"} | {o for o, staff in self.staff.items() for k, i in hits if k == "person" and i in staff}
        hits |= {self.words[w] for w in found & self.topic if self.projects[self.words[w][1]]["kunde_id"] in around}
        # a project of the own firm: nobody writes the own firm next to it, its name in a heading is enough
        top = " ".join(re.findall(r"(?m)^#{3,6}[ \t]+(.*)$", text)) + " " + head
        hits |= {self.words[w] for w in found & self.topic if (self.orgs.get(self.projects[self.words[w][1]]["kunde_id"]) or {}).get("art") == "intern" and re.search(r"(?<!\w)%s(?!\w)" % re.escape(w), LINK.sub(" ", top))}
        return hits, linked

    def listed(self, fm, path=""):
        """People named in the head of a note: "Name", "[[Name]]" or "Name (Firma)"."""
        out = set()
        for v in (x for f in PEOPLE_FIELDS for x in fm.get(f) or []):
            m, hit = LINK.search(v), None
            firm = re.search(r"\(([^)]*)\)\s*$", v)
            name = target(m.group(1)).rsplit("/", 1)[-1] if m else re.sub(r"\s*\([^)]*\)\s*$", "", v)
            for n in (name, v):
                x = self.link.get(flat(n))
                if x and x[0] == "person":
                    hit = x[1]
                    out.add(hit)
            if hit and firm:
                self.firms.setdefault(hit, []).append((firm.group(1), path))
            elif not hit and len(name.split()) > 1 and flat(name) not in self.link:
                self.unknown.setdefault(name.strip(), []).append(path)
        return out

    def check_date(self, fm, day, path):
        """A note whose head says another day than its file name."""
        said = DAY.match((fm.get("datum") or fm.get("date") or [""])[0])
        if said and said.group() != day:
            self.dates.append((path, day, said.group()))


class Entry:
    """A section of a daily note or a conversation note, and what it is about."""

    def __init__(self, names, kind, path, date, head, text, listed, project=None):
        self.kind, self.path, self.date, self.head, self.text, self.home = kind, path, date, head, text, project
        hits, self.linked = names.of_text(head + "\n" + text, head)
        self.projects = {i for k, i in hits if k == "project"} | ({project} if project else set())
        self.people = {i for k, i in hits if k == "person"}
        self.orgs = {i for k, i in hits if k == "org"} | {names.projects[p]["kunde_id"] for p in self.projects if names.projects[p]["kunde_id"] in names.orgs}
        # somebody of a client among the guests does not make the event of another client its own, unless the heading names the person
        top = {i for k, i in names.of_text(head, head)[0] if k == "person"}
        taken = any(names.orgs[o]["art"] in ("kunde", "interessent") for o in self.orgs)
        self.orgs |= {o for o, staff in names.staff.items() if staff & (top if taken and names.orgs[o]["art"] in ("kunde", "interessent") else self.people)}
        self.there = self.linked | (listed if kind == "talk" else listed & self.people)      # of the people named here, who took part
        first = LINK.search(head)
        own = names.of_text((first.group() if first else "") + " " + " ".join(ASSIGN.findall(text)))[0]
        if not own and flat(head) in names.link:
            own = {names.link[flat(head)]}
        own = {x for x in own if x[0] != "person"} or {x for x in names.of_text(head, head)[0] if x[0] != "person"}
        own = set() if CANCELLED.search(head) else own
        # whose section it is, which is more than a mention
        self.belongs = {i for k, i in own if k == "project"} | ({project} if project else set())
        self.assigned = {i for k, i in own if k == "org"} | {names.projects[i]["kunde_id"] for k, i in own if k == "project"}
        self.tags = {t.casefold() for t in TAG.findall(LINK.sub(" ", text))}


def read(vault, daily):
    """All entries of a vault. daily: name of the folder with the daily notes."""
    vault, names = Path(vault), Names(vault)
    entries, met = [], {}                      # met: person -> days
    for f in sorted((vault / daily).rglob("*.md")):
        if not DAY.fullmatch(f.stem):
            continue
        fm, body = head_of(f.read_text(encoding="utf-8", errors="replace"))
        rel = f.relative_to(vault).as_posix()
        listed = names.listed(fm, rel)
        names.check_date(fm, f.stem, rel)
        for p in listed:
            met.setdefault(p, set()).add(f.stem)
        parts = re.split(r"(?m)^##[ \t]+(.*)$", re.sub(r"(?ms)^```.*?^```[ \t]*$", "", body))
        blocks = [("", re.sub(r"(?m)^#[ \t].*$", "", parts[0]))] + list(zip(parts[1::2], parts[2::2]))
        for head, text in blocks:
            if text.strip() or head.strip():
                entries.append(Entry(names, "daily", rel, f.stem, head.strip(), text.strip(), listed))
    for d, kind, i in names.folder:
        if kind != "project":
            continue
        base = vault / Path(names.projects[i]["note"]).parent / "Gespräche"
        for f in sorted(base.glob("*.md")) if base.is_dir() else ():
            fm, body = head_of(f.read_text(encoding="utf-8", errors="replace"))
            m = DAY.match(f.name) or DAY.match((fm.get("datum") or fm.get("date") or [""])[0])
            rel = f.relative_to(vault).as_posix()
            if DAY.match(f.name):
                names.check_date(fm, m.group(), rel)
            if m:
                entries.append(Entry(names, "talk", rel, m.group(), f.stem, body, names.listed(fm, rel), i))
    for e in entries:
        for p in e.there:
            met.setdefault(p, set()).add(e.date)
    return names, entries, met


def last_contact(names, entries, met, org, today):
    """Latest day with one of the organisation's own people, or with a conversation or a section that belongs to it or to one of its projects.
    An entry that names only people of other organisations does not count. The user is in every entry and therefore says nothing."""
    days = {d for p in names.staff[org] for d in met.get(p, ())}
    own = {p for o, x in names.orgs.items() if x["art"] == "intern" for p in names.staff[o]}
    for e in entries:
        who = (e.there or e.people) - own
        if (org in e.assigned or e.home and names.projects[e.home]["kunde_id"] == org) and (not who or who & names.staff[org]):
            days.add(e.date)
    return max((d for d in days if d <= today), default="")
