"""Import assistant (from 2.10.0): reads the notes of an existing vault once and proposes what belongs in the database.

    look(vault, cfg)                        reads only: every proposal with its source, uncertain ones as a question
    apply(vault, cfg, take, no, answers)    writes what was confirmed, nothing else

The same tool serves three cases: a new installation with an existing vault, a vault that has a database already, and every later run. A later
run only shows what the database does not know yet. What was turned down is remembered (task_match.refuse_import) and stays out of the way.
Where the database and a note say something different, the database holds: only empty fields are proposed for existing entries.

Nothing is guessed. Folder, head of the note (frontmatter) and Institutionen.md decide, free text does not. No AI is used here. Tasks, promises,
events and posts are taken over by the steps that exist for them (tasks_note, take_over) as soon as there is a database.
"""
import datetime as dt
import functools
import os
import re
from pathlib import Path

import aufgaben
import cockpit as c
import daten
import kern as K
import neu
import project_status
import take_over
import task_match

KINDS = ("organisation", "projekt", "person")
# Words for a type in the head of a note (typ, type, tags)
TYPE_WORDS = {"organisation": "organisation organization organisationen kunde kunden client customer firma company unternehmen partner verein behörde institution".split(),
              "person": "person personen kontakt contact people mensch".split(), "projekt": "projekt project".split()}
FOLDERS = {"organisation": "organisationen organisations organizations kunden clients customers firmen companies unternehmen partner institutionen".split(),
           "person": "personen people persons kontakte contacts menschen".split()}
RELATION = {"kunde": "kunde", "kunden": "kunde", "client": "kunde", "clients": "kunde", "customer": "kunde", "customers": "kunde", "partner": "partner", "interessent": "interessent", "lead": "interessent",
            "netzwerk": "netzwerk", "network": "netzwerk", "verein": "netzwerk", "verband": "netzwerk", "kontakt": "kontakt", "intern": "intern", "internal": "intern",
            # types of Institutionen.md
            "kommune": "kunde", "kreis": "kunde", "land": "kunde", "bund": "kunde", "firma": "partner", "unternehmen": "partner", "team": "intern"}
FIELDS = {"person": {"organisation": "organisation organization firma company unternehmen arbeitgeber employer kunde client", "funktion": "funktion rolle role position title jobtitle job",
                     "email": "email e-mail mail", "telefon": "telefon phone tel mobil mobile handy"},
          "organisation": {"kurz": "kurz kürzel short", "region": "region", "ort": "ort stadt city", "adresse": "adresse address anschrift", "website": "website webseite web homepage url",
                           "email": "email e-mail mail", "telefon": "telefon phone tel"}}
CLIENT = "kunde client customer auftraggeber".split()
STATUS = {"beauftragt": "Beauftragt", "ruht": "Pausiert", "on hold": "Pausiert", "on-hold": "Pausiert", "paused": "Pausiert", "erledigt": "Abgeschlossen", "archiv": "Abgeschlossen", "archived": "Abgeschlossen",
          "fertig": "Abgeschlossen", "finished": "Abgeschlossen", "completed": "Abgeschlossen", "complete": "Abgeschlossen", "closed": "Abgeschlossen", "active": "In Arbeit", "ongoing": "In Arbeit",
          "in progress": "In Arbeit", "in-progress": "In Arbeit", "running": "In Arbeit", "proposal": "Angebot", "offer": "Angebot", "idea": "Idee", "planned": "Idee", "geplant": "Idee"}
SKIP = {"papierkorb", "trash", "_archiv", "archiv", "archive", "vorlagen", "vorlage", "templates", "template", "node_modules", "system"}
OWN_WORK = re.compile(r"^(eigene|ehrenamt|privat|sonstige|allgemein|own|personal|private|misc)", re.I)          # a folder for work without a client
INTERNAL = re.compile(r"\bintern(al)?\b", re.I)
PLACE_WORDS = ("Landeshauptstadt", "Landkreis", "Stadt", "Gemeinde", "Region", "Kreis", "Samtgemeinde", "Hansestadt")
PERSON = re.compile(r"^((Prof|Dr)\.\s+)*[A-ZÄÖÜ][\w.'’-]+(\s+(von|van|de|der|den|zu|zur|vom|[A-ZÄÖÜ][\w.'’-]*))*\s+[A-ZÄÖÜ][\w'’-]+$")
ORG_WORD = re.compile(r"\b(gmbh|ag|kg|ohg|mbh|ug|e\.?\s?v|ltd|inc|llc|se|stadt|stadtwerke|landkreis|gemeinde|region|kreis|universität|hochschule|institut|verband|ministerium|amt|bank|stiftung|verein|agentur|netzwerk|team|gruppe)\b", re.I)
INDEX = re.compile(r"^(readme|index|übersicht|overview|_.*|!.*|liste|template.*|vorlage.*)$", re.I)
LINK = re.compile(r"Bisherige Notiz: \[\[(.+?)\]\]")
OWN = "@own"                                    # answer „für mich selbst, ohne Kunden“


def _clean(name):
    return K.clean(K.link_name(name), 120)


def _word(v):
    return K.link_name(v).strip("#").rsplit("/", 1)[-1].strip().casefold()


def _values(fm, words):
    """Values of the first key that is filled, whatever its case."""
    low = {k.casefold(): v for k, v in fm.items()}
    for w in words.split() if isinstance(words, str) else words:
        L = [str(x).strip() for x in c.as_list(low.get(w)) if str(x).strip()]
        if L:
            return L
    return []


def _place_names(folder):
    """„Musterstadt (Stadt)“ gives „Stadt Musterstadt“, „Musterstadt“ and the name of the folder itself."""
    m = re.match(r"^(.+?)\s*\(([^)]+)\)\s*$", folder)
    if not m:
        return [folder]
    name, kind = m.group(1).strip(), m.group(2).strip()
    return ["%s %s" % (w, name) for w in PLACE_WORDS if w.casefold() == kind.casefold()] + [name, folder]


@functools.lru_cache(maxsize=5000)
def _core(name):
    """The words that make a name: without legal form and kind of place."""
    drop = {"stadt", "landkreis", "kreis", "gemeinde", "region", "landeshauptstadt", "samtgemeinde", "hansestadt", "gmbh", "ag", "kg", "mbh", "co", "ev", "ltd", "inc", "der", "die", "das", "und", "für", "von", "intern"}
    return frozenset(w for w in re.findall(r"[a-zäöüß0-9]+", K.fold(name).replace("e.v.", "ev")) if w not in drop)


def _kind_word(name):
    """The kind of place in a name, so that „Stadt Beispiel“ and „Landkreis Beispiel“ stay two organisations."""
    low = {"landeshauptstadt": "stadt", "hansestadt": "stadt", "landkreis": "kreis"}
    return next((low.get(w, w) for w in re.findall(r"[a-zäöü]+", K.fold(name)) if w in {x.casefold() for x in PLACE_WORDS}), "")


def status_of(word):
    """The status of work/place for a word in a note, „“ when it is unclear."""
    w = str(word or "").strip().strip("–- ").casefold()
    if w in STATUS:
        return STATUS[w]
    return project_status.label({"phase": w}) if project_status.read(w) != (None, None) else ""


# ---------------------------------------------------------------- reading
class Look:
    """Collects the proposals. Every name leads to one entry, however often and wherever it is written."""

    def __init__(self, vault, cfg, k):
        self.vault, self.k = Path(vault), k
        self.items, self.notes, self.by_name = {}, [], {}
        app = cfg.get("app") or {}
        self.me = {K.fold(n) for n in list(c.SELF_NAMES) + [app.get("user_name") or ""] if K.fold(n)}
        self.company = _clean(app.get("company") or "")
        self.known = {t: k.rows(t) if k else [] for t in KINDS}
        self.gone = {(t, K.fold(r["name"])) for t in KINDS for r in (k.rows(t, True) if k else []) if r["geloescht"]}      # deleted in the app: not proposed as if it were new
        self.back = not k and own_format(self.vault)        # files of the app without their database: they are entries already, nobody has to say so again
        self.first = {}
        for r in self.known["person"]:
            self.first.setdefault(K.name_parts(r["name"])[0], []).append(r["name"])
        self.no = task_match.refused_imports(k) if k else set()
        self.linked = {(t, m.group(1)): r["name"] for t in ("organisation", "person") for r in self.known[t] for m in [LINK.search(r["notiz"] or "")] if m}      # note of an entry that got another name

    def in_db(self, name, kind=None):
        return self.k.find(name, kind) if self.k and name else (None, None)

    def item(self, kind, name, source, sure=True, file=False, **fields):
        """The entry with this name, new or completed. None when the name cannot be used."""
        name = _clean(K.trenn(name) if kind == "projekt" else name)
        if len(name) < 2 or K.fold(name) in self.me and not (file and self.back):
            return None
        it = self.by_name.get((kind, K.fold(name)))
        if not it:
            it = {"key": "%s:%s" % (kind, K.fold(name)), "kind": kind, "name": name, "fields": {}, "alias": [], "sources": [], "ask": [], "sure": False, "why": ""}
            self.items[it["key"]] = self.by_name[(kind, K.fold(name))] = it
        it["sure"] = it["sure"] or sure
        if source and source not in it["sources"]:
            it["sources"].append(source)
        for f, v in fields.items():
            if v and not it["fields"].get(f):
                it["fields"][f] = v
        return it

    def alias(self, it, name):
        name = _clean(name)
        if name and K.fold(name) != K.fold(it["name"]) and K.fold(name) not in {K.fold(a) for a in it["alias"]}:
            it["alias"].append(name)
            self.by_name.setdefault((it["kind"], K.fold(name)), it)

    def named(self, kind, name):
        """Name under which this entry is already collected or stands in the database."""
        it = self.by_name.get((kind, K.fold(_clean(name))))
        if it:
            return it["name"]
        r = self.in_db(_clean(name), kind)[1]
        return r["name"] if r else ""

    # -------- the notes
    def files(self):
        trash = neu.trash_rel({"paths": {}}).casefold()
        aside = {c.PATHS[x].casefold() for x in ("cockpit", "inbox", "daily", "projects")}
        for dp, dns, fns in os.walk(self.vault):
            rel = Path(dp).relative_to(self.vault).as_posix()
            rel = "" if rel == "." else rel + "/"
            dns[:] = sorted(d for d in dns if not d.startswith(".") and d.casefold() not in SKIP and re.sub(r"^\d+[ ._-]*", "", d).casefold() not in SKIP
                            and (rel + d).casefold() not in aside and (rel + d).casefold() != trash)
            for fn in sorted(fns):
                if fn.endswith(".md"):
                    yield rel + fn

    def kind_of(self, rel, fm):
        """(kind, sure): the head of the note decides, then the folder, a tag alone is only a hint."""
        said = {_word(x) for x in _values(fm, "typ type kind")}
        for kind, words in TYPE_WORDS.items():
            if said & set(words):
                return kind, True
        if said:                                # it says what it is, and that is something else
            return "", False
        parts, stem = rel.split("/"), Path(rel).stem
        folder = lambda x: re.sub(r"^\d+[ ._-]*", "", x).casefold()
        for kind, words in FOLDERS.items():
            if len(parts) > 1 and not INDEX.match(stem) and (folder(parts[-2]) in words and folder(stem) not in words or len(parts) > 2 and folder(parts[-3]) in words and stem == parts[-2]):
                return kind, True
        tags = {_word(x) for x in _values(fm, "tags tag")}
        return next(((kind, False) for kind, words in TYPE_WORDS.items() if kind != "projekt" and tags & set(words)), ("", False))

    def read_notes(self):
        for rel in self.files():
            text = c.read(self.vault / rel)
            if self.k and K.MARK in text.split("\n---", 1)[0]:             # written by the app itself out of the database; without one it is the source
                continue
            fm, body = c.frontmatter(text)
            kind, sure = self.kind_of(rel, fm)
            stem = Path(rel).stem
            if kind == "projekt":
                self.notes.append({"text": "Projektnotiz liegt außerhalb des Projektordners „%s“ und wird nicht übernommen" % c.PATHS["projects"], "path": rel})
                continue
            if not kind:
                continue
            m = re.match(r"^([^,]+),\s*([^,]+)$", stem)
            name = "%s %s" % (m.group(2), m.group(1)) if m and kind == "person" else stem
            name = self.linked.get((kind, rel[:-3]), name)
            if kind == "person" and not PERSON.match(name) and ORG_WORD.search(name):
                kind, sure = "organisation", False
            fields = {f: K.clean_line((_values(fm, words) or [""])[0]) for f, words in FIELDS[kind].items()}
            if fields["email"] and not K.EMAIL_RE.match(fields["email"]):
                self.notes.append({"text": "E-Mail-Adresse ist nicht lesbar und wird nicht übernommen: %s" % fields["email"], "path": rel})
                fields["email"] = ""
            if kind == "organisation":
                words = [_word(x) for x in _values(fm, "art beziehung relation typ type") + _values(fm, "tags")] + [re.sub(r"^\d+[ ._-]*", "", p).casefold() for p in rel.split("/")[:-1]]
                fields["art"] = next((RELATION[w] for w in words if w in RELATION), "")
            it = self.item(kind, name, rel, sure, True, **fields)
            if not it:
                continue
            for a in _values(fm, "aliases alias"):
                self.alias(it, a)
            it.setdefault("note", rel)
            if rel.split("/")[0] in ("Personen", "Organisationen") and rel.count("/") == 1:      # the app writes its own file to this place, so the text has to come along
                it["body"] = re.sub(r"^#\s+.*$", "", body, count=1, flags=re.M).strip()

    def read_list(self):
        """Institutionen.md, the list of organisations and people until 2.5."""
        L = c.read_institutions(self.vault)
        if not L["path"]:
            return
        short = {}
        for key, o in L["inst"].items():
            it = self.item("organisation", o["name"] or key, L["path"], True, kurz=key if o["name"] else "", art=RELATION.get(o["typ"], ""))
            if it:
                short[key] = it["name"]
        for name, p in L["people"].items():
            self.item("person", name, L["path"], True, organisation=short.get(p.get("k") or "", ""), funktion=K.clean_line(p.get("funktion")))

    def client_of_folder(self, folder):
        """Organisation for a client folder. Same name first, then the same words with the same kind of place."""
        for n in _place_names(folder):
            hit = self.named("organisation", n)
            if hit:
                return hit
        m = re.search(r"\(([^)]+)\)", folder)
        short = {K.fold(o["fields"].get("kurz")): o["name"] for o in self.items.values() if o["kind"] == "organisation" and o["fields"].get("kurz")}
        short.update({K.fold(r["kurz"]): r["name"] for r in self.known["organisation"] if r["kurz"]})
        for x in [folder] + ([m.group(1)] if m else []):
            if K.fold(x) in short:
                return short[K.fold(x)]
        base = INTERNAL.sub("", folder).strip(" -()")
        return self.named("organisation", base) if base and base != folder else ""

    def read_projects(self):
        docs = {r["notiz_pfad"]: r for r in self.known["projekt"] if r["notiz_pfad"]}
        ids = {r["id"] for r in self.known["projekt"]}
        nobody = {str(x).casefold() for x in c.NO_CLIENT_FOLDERS}
        found, root = c.load_projects(self.vault, dt.date.today()), self.vault / c.PATHS["projects"]
        for d in sorted(root.iterdir()) if root.is_dir() else ():       # say so instead of leaving them out silently
            rel = d.relative_to(self.vault).as_posix()
            if d.is_dir() and not d.name.startswith((".", "_")) and any(d.glob("*.md")) and not any(p["path"].startswith(rel + "/") for p in found):
                self.notes.append({"text": "In diesem Ordner liegen Notizen, aber kein Projekt. work/place erkennt ein Projekt, wenn seine Notiz in einem eigenen Ordner liegt und so heißt wie der Ordner", "path": rel})
        for p in found:
            if p["path"] in docs or p.get("id") in ids:
                continue
            fm = c.frontmatter(c.read(self.vault / p["path"]))[0]
            folder, said = p.get("ordner") or "", _clean((_values(fm, CLIENT) or [""])[0])
            it = self.item("projekt", p["name"], p["path"], True)
            if not it:
                continue
            if it.get("path"):
                self.notes.append({"text": "Zwei Projekte heißen „%s“. Übernommen wird das erste, bitte das zweite umbenennen" % it["name"], "path": p["path"]})
                it["sources"].remove(p["path"])
                continue
            it.update(path=p["path"], people=[_clean(x) for x in p.get("kontakte") or []], folder=p["name"])
            ask = lambda what, text, options: it["ask"].append({"what": what, "text": text, "options": options})
            client = ""
            if folder:
                client = self.client_of_folder(folder)
                if not client:
                    inner = bool(OWN_WORK.search(folder) or INTERNAL.search(folder) or folder.casefold() in nobody)
                    client = self.item("organisation", _place_names(folder)[0], c.PATHS["projects"] + "/" + folder, True, art="intern" if inner else "kunde")["name"]
                org = self.by_name.get(("organisation", K.fold(client)))
                if org:
                    org["fields"].setdefault("art", "")
                    org["fields"]["art"] = org["fields"]["art"] or "kunde"
                    self.alias(org, folder)                     # new projects in the same folder find their client
                other = said and (self.named("organisation", said) or said)
                if other and K.fold(other) != K.fold(client) and K.fold(said) != K.fold(folder):
                    self.item("organisation", other, p["path"], True, art="kunde")
                    ask("client", "Der Ordner sagt „%s“, die Notiz sagt „%s“." % (client, other), [client, other])
                    client = ""
            elif said:
                client = self.named("organisation", said) or self.item("organisation", said, p["path"], True, art="kunde")["name"]
            if not client and not it["ask"]:
                ask("client", "Zu diesem Projekt ist kein Kunde angegeben.", [])
            it["fields"]["kunde"] = client
            st = status_of(p.get("status"))
            it["fields"]["phase"] = st
            if not st:
                word = str(p.get("status") or "").strip(" –-")
                ask("status", "Der Status „%s“ ist nicht bekannt." % word if word else "Zu diesem Projekt ist kein Status angegeben.", list(project_status.CHOICES))

    def read_people_of_projects(self):
        """Full names in the head of a project become people, single names stay where they are."""
        for it in [x for x in self.items.values() if x["kind"] == "projekt"]:
            for n in it["people"]:
                if self.named("person", n) or K.fold(n) in self.me or self.named("organisation", n) or not PERSON.match(n):
                    continue
                last = n.split()[-1]
                short = next((x for x in self.items.values() if x["kind"] == "person" and re.match(r"^(Frau|Herrn?|Ms|Mrs|Mr)\.?\s+%s$" % re.escape(last), x["name"])), None)
                if short:                       # „Frau Musterfrau“ in one place, the full name in the other
                    del self.items[short["key"]]
                    old = short["name"]
                    short.update(name=n, key="person:" + K.fold(n))
                    self.items[short["key"]] = self.by_name[("person", K.fold(n))] = short
                    self.alias(short, old)
                    short["sources"].append(it["path"])
                    continue
                self.item("person", n, it["path"], True)

    def read_employers(self):
        """An organisation that only stands at a person is an entry of its own."""
        for it in [x for x in self.items.values() if x["kind"] == "person" and x["fields"].get("organisation")]:
            o = _clean(it["fields"]["organisation"])
            if K.fold(o) == K.fold(self.company) or len(o) > 1:
                it["fields"]["organisation"] = self.named("organisation", o) or (self.item("organisation", o, it["sources"][0], True) or {}).get("name", "")

    # -------- what is new, what is a question
    def settle(self):
        out, same, orgs = [], [], [r["name"] for r in self.known["organisation"]]
        for it in self.items.values():
            kind, name = it["kind"], it["name"]
            t, r = self.in_db(name, kind)
            for a in it["alias"] if not r else ():
                t, r = self.in_db(a, kind)
                if r:
                    break
            if r:
                have = dict(r)
                if kind == "person":
                    have["organisation"] = r["organisation_id"]
                more = {f: v for f, v in it["fields"].items() if v and f in ("organisation", "funktion", "email", "telefon", "kurz", "region", "ort", "adresse", "website") and not have.get(f)} if kind != "projekt" else {}
                same.append(kind)
                if more:
                    out.append(dict(it, id=r["id"], name=r["name"], fields=more, alias=[], ask=[], sure=True, more=True))
                continue
            other = self.k._name_owner(name)[0] if self.k else None
            other = other or next((x["kind"] for x in self.items.values() if x is not it and K.fold(x["name"]) == K.fold(name) and KINDS.index(x["kind"]) < KINDS.index(kind)), None)
            if other and kind == "projekt":     # names are unique across all types, so that [[Name]] always means one entry
                it["name"] = _clean("%s (Projekt)" % name)
            elif other:
                it["ask"].append({"what": "name", "text": "Den Namen gibt es schon (als %s). Bitte ergänzen oder weglassen." % K.TYPE_LABELS[other], "options": []})
            if kind == "person" and not PERSON.match(name) and not it["ask"]:
                it["ask"].append({"what": "name", "text": "Vor- und Nachname sind nötig." if len(name.split()) < 2 or re.match(r"^(Frau|Herrn?|Ms|Mrs|Mr)\b", name) else "Ist das eine Person? Bitte Vor- und Nachnamen prüfen.", "options": []})
            if not it["ask"] and kind != "projekt" and not self.back:
                twin = self.twin(it, orgs)
                if twin:
                    it["ask"].append({"what": "same", "text": "Klingt wie „%s“. Ist das derselbe Eintrag?" % twin, "options": [twin]})
            if not it["sure"]:
                it["why"] = "Nur am Schlagwort erkannt" if kind == "person" or "note" in it and "/" in it["note"] else "Bitte prüfen"
            if kind == "person":
                self.first.setdefault(K.name_parts(name)[0], []).append(name)
            elif kind == "organisation":
                orgs.append(name)
            out.append(it)
        return out, same

    def twin(self, it, orgs):
        """A name that very likely means the same: in the database, or collected before this one."""
        if it["kind"] == "person":              # only people with the same first name can be meant
            return next((n for n in self.first.get(K.name_parts(it["name"])[0], []) if K.namen_aehnlich(n, it["name"])), "")
        mine = _core(it["name"])
        return next((n for n in orgs if mine and _core(n) == mine and (not _kind_word(n) or not _kind_word(it["name"]) or _kind_word(n) == _kind_word(it["name"]))), "")


def _rest(vault, cfg, k):
    """What follows on its own once there is a database: open tasks in notes, and the lists of older versions."""
    if k and k.db.execute("SELECT 1 FROM meta WHERE k = ?", (take_over.DONE,)).fetchone():
        return {}
    text = lambda n: c.read(Path(vault) / c.PATHS["cockpit"] / n)
    today, me = dt.date.today(), {"ich"} | {n.casefold() for n in c.SELF_NAMES}
    out = {"tasks": sum(1 for t in aufgaben.scan(Path(vault), cfg) if t["open"]), "promises": len(take_over.promises(text("Briefings/Zusagen.md"), me, today)),
           "events": len(take_over.events(text("Veranstaltungen.md"), text("Speaking-Tracker.md"), today))}
    return {f: n for f, n in out.items() if n}


def look(vault, cfg):
    """{"items", "same", "notes", "rest", "orgs", "exists", "files"}. Reads only."""
    vault = Path(vault)
    k = K.Kern.probe(vault, K.db_path(vault)) if K.exists(vault) else None      # a copy in memory
    try:
        L = Look(vault, cfg, k)
        L.read_list()
        L.read_notes()
        L.read_projects()
        L.read_people_of_projects()
        L.read_employers()
        items, same = L.settle()
        for it in items:
            it["no"] = it["key"] + ("+" if it.get("more") else "") in L.no or not it.get("more") and (it["kind"], K.fold(it["name"])) in L.gone
            it["take"] = it["sure"] and not it["ask"] and not it["no"]
        orgs = {r["name"] for r in L.known["organisation"]} | {it["name"] for it in items if it["kind"] == "organisation"}
        return {"items": sorted(items, key=lambda x: (KINDS.index(x["kind"]), K.fold(x["name"]))), "same": {t: same.count(t) for t in KINDS}, "notes": L.notes, "rest": _rest(vault, cfg, k),
                "orgs": sorted(orgs, key=K.fold), "own": L.company or "Eigene Projekte", "states": list(project_status.CHOICES), "exists": bool(k)}
    finally:
        if k:
            k.close()


def own_format(vault):
    """Is this a folder that work/place wrote itself? Only then the database may be built without asking (backup played back, second computer)."""
    for top in ("Organisationen", "Personen"):
        for p in (Path(vault) / top).glob("*.md"):
            if str(c.frontmatter(c.read(p))[0].get("typ") or "").strip().casefold() not in ("organisation", "person"):
                return False
    projects = [p for p in c.load_projects(Path(vault), dt.date.today())]
    return all(str(c.frontmatter(c.read(Path(vault) / p["path"]))[0].get("typ") or "").strip().casefold() == "projekt" for p in projects)


# ---------------------------------------------------------------- writing
class _Writer:
    def __init__(self, k, items, take, answers, own):
        self.k, self.take, self.answers, self.own = k, set(take), answers or {}, own
        self.items, self.new, self.left, self.renamed = items, {t: [] for t in KINDS}, [], {}
        self.more, self.done = [], []           # done: named differently by the user, the old name must not come back

    def leave(self, it, text):
        self.left.append({"key": it["key"], "name": it["name"], "text": text, "path": (it["sources"] or [""])[0]})

    def answer(self, it, what):
        return str((self.answers.get(it["key"]) or {}).get(what) or "").strip()

    def save(self, it, data, rid=None):
        try:
            rid = self.k.save(it["kind"], data, rid, "Übernahme aus %s" % (it["sources"] or ["Notizen"])[0])
        except K.KernFehler as ex:
            return self.leave(it, str(ex))
        (self.more if it.get("more") else self.new[it["kind"]]).append({"name": data.get("name") or it["name"], "path": (it["sources"] or [""])[0]})
        return rid

    def org(self, name):
        """Name of an organisation that exists by now, „“ otherwise."""
        r = self.k.find(self.renamed.get(K.fold(name), name), "organisation")[1] if name else None
        return r["name"] if r else ""

    def alias(self, names, rid=None):
        """A further name that belongs to somebody else already is left out."""
        return [a for a in dict.fromkeys(names) if not self.k._name_owner(a, rid)[0]]

    def contact(self, it):
        for a in it["ask"]:
            v = self.answer(it, a["what"])
            if not v:
                return self.leave(it, a["text"])
            if a["what"] == "same" and v != "new":
                t, r = self.k.find(v, it["kind"])
                if v not in a["options"] or not r:
                    return self.leave(it, "„%s“ ist nicht übernommen" % v)
                self.renamed[K.fold(it["name"])] = r["name"]
                have = {f: r.get(f) for f in it["fields"]}
                if it["kind"] == "person":
                    have["organisation"] = r["organisation_id"]
                data = {f: v_ for f, v_ in self.fields(it).items() if v_ and not have.get(f) and f != "art"}
                data["alias"] = self.k.aliases(r["id"]) + self.alias([it["name"]] + it["alias"], r["id"])
                return self.save(dict(it, more=True), data, r["id"])
            if a["what"] == "name":
                self.renamed[K.fold(it["name"])] = _clean(v)
                it = dict(it, name=_clean(v), was=it)
        data = self.fields(it)
        if it.get("more"):
            return self.save(it, data, it["id"])
        note = it.get("body") or ("Bisherige Notiz: [[%s]]" % it["note"][:-3] if it.get("note") else "")
        data.update(name=it["name"], alias=self.alias(it["alias"]), notiz=note)
        if self.save(it, data) and it.get("was"):
            self.done.append(it["was"])

    def fields(self, it):
        data = {f: v for f, v in it["fields"].items() if v}
        if it["kind"] == "organisation" and not it.get("more"):
            data["art"] = data.get("art") or "kontakt"
        if data.get("organisation"):
            data["organisation"] = self.org(data["organisation"])
            if not data["organisation"]:
                del data["organisation"]
        return data

    def project(self, it):
        client, state = it["fields"].get("kunde"), it["fields"].get("phase")
        for a in it["ask"]:
            v = self.answer(it, a["what"])
            if not v:
                return self.leave(it, a["text"])
            client, state = (v, state) if a["what"] == "client" else (client, v)
        if client == OWN:
            client = self.org(self.own)
            if not client:
                self.k.save("organisation", {"name": self.own, "art": "intern"}, None, "Für Projekte ohne Kunden angelegt")
                client = self.own
                self.new["organisation"].append({"name": client, "path": "Projekte ohne Kunden"})
        name = client
        client = self.org(client)
        if not client:
            return self.leave(it, "Der Kunde „%s“ ist nicht übernommen, deshalb fehlt auch das Projekt" % name)
        people = [r["name"] for r in (self.k.find(self.renamed.get(K.fold(n), n), "person")[1] for n in it["people"]) if r]
        self.save(it, {"name": it["name"], "kunde": client, "phase": state, "notiz_pfad": it["path"], "beteiligte": list(dict.fromkeys(people)), "erkennung": [it["folder"]],
                       "alias": self.alias([it["folder"]]) if it["folder"] != it["name"] else []})

    def run(self):
        """Organisations first, then people, then projects, because each needs the ones before it."""
        for kind in ("organisation", "person", "projekt"):
            L = [it for it in self.items if it["kind"] == kind and it["key"] in self.take]
            for it in sorted(L, key=lambda x: any(a["what"] == "same" for a in x["ask"])):     # an entry that joins another one comes after it
                self.project(it) if kind == "projekt" else self.contact(it)


def apply(vault, cfg, take, no=(), answers=None):
    """Writes the confirmed proposals. take, no: keys from look(); what is in neither list stays open. Without a database one is built in a file of its
    own that only becomes kern.db when everything worked. Returns {"new", "more", "left", "built"}."""
    vault = Path(vault)
    seen = look(vault, cfg)
    built = not seen["exists"]
    tmp = K.db_path(vault).with_name("kern.db.aufbau")
    if built:
        tmp.parent.mkdir(parents=True, exist_ok=True)
        if tmp.exists():
            tmp.unlink()                        # rest of an interrupted build, written by the app
    k = K.Kern(vault, create=built, path=str(tmp) if built else None)
    try:
        ready = {}
        if built and own_format(vault):         # files of the app hold more than the assistant reads (further organisations, team), so they are read as such
            ready = {it.get("path") or it.get("note"): it for it in seen["items"] if it["key"] in set(take) and not it["ask"] and (it.get("path") or it.get("note"))}
            k.import_files(c.frontmatter, types=KINDS, pick=lambda typ, rel: rel in ready)
            ready = {rel: it for rel, it in ready.items() if k.find(it["name"], it["kind"])[1]}
        k.quelle = "übernahme"
        with k.lock, k._tx():
            w = _Writer(k, [it for it in seen["items"] if it not in ready.values()], take, answers, seen["own"])
            for rel, it in ready.items():
                w.new[it["kind"]].append({"name": it["name"], "path": rel})
            w.run()
            key = lambda it: it["key"] + ("+" if it.get("more") else "")
            task_match.refuse_imports(k, [(key(it), it["kind"], it["name"]) for it in [x for x in seen["items"] if x["key"] in set(no)] + w.done], [key(it) for it in seen["items"] if it["key"] in set(take) and it not in w.done])
        if built:                               # meetings only exist as files in a folder of the app
            k.import_files(c.frontmatter, types=("termin",))
    except Exception:
        k.close()
        if built and tmp.exists():
            tmp.unlink()
        raise
    k.close()
    if built:
        os.replace(str(tmp), str(K.db_path(vault)))
        for d in ("Organisationen", "Personen", "Termine"):
            (vault / d).mkdir(exist_ok=True)
    return {"new": w.new, "more": w.more, "left": w.left, "built": built}


def report(res, backup, notes=()):
    """What was taken over, as a note under System/. A record with a date, nothing reads it."""
    now = dt.datetime.now()
    L = ["---", "typ: protokoll", "aktion: Notizen übernommen", "datum: " + now.strftime("%Y-%m-%d %H:%M"), "---", "", "# Notizen übernommen", "",
         "Sicherung vor der Übernahme: `%s`" % backup, ""]
    for kind, title in (("organisation", "Organisationen"), ("projekt", "Projekte"), ("person", "Personen")):
        if res["new"][kind]:
            L += ["## %s (%d)" % (title, len(res["new"][kind])), ""] + ["- %s (Quelle: %s)" % (x["name"], x["path"]) for x in res["new"][kind]] + [""]
    for part, title in (("more", "Ergänzt"), ("left", "Nicht übernommen")):
        if res[part]:
            L += ["## %s (%d)" % (title, len(res[part])), ""] + ["- %s: %s (Quelle: %s)" % (x["name"], x["text"], x["path"]) if x.get("text") else "- %s (Quelle: %s)" % (x["name"], x["path"]) for x in res[part]] + [""]
    if notes:
        L += ["## Hinweise", ""] + ["- %s: %s" % (x["path"], x["text"]) for x in notes] + [""]
    return "\n".join(L) + "\n"
