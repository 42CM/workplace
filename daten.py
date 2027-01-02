"""Datenschicht ab 2.0: liest einen Workplace-Ordner (eine Markdown-Datei je Ding) in ein Verzeichnis
aller Dinge und Beziehungen.

Grundregeln (siehe CLAUDE.md im Workplace-Ordner):
- Jede Datei hat `typ:` im Frontmatter.
- Beziehungen stehen nur als Verweis [[Name]] und nur in eine Richtung. Die Gegenrichtung rechnet dieses Modul aus.
- Aus Fließtext wird nichts erraten. Namen ohne Verweis meldet die Datenprüfung.

Das Modul liest nur. Es schreibt nichts.
"""
import datetime as dt
import functools
import json
import os
import re
import sqlite3
import time
import unicodedata
from pathlib import Path

import project_status

TYPES = ("organisation", "person", "projekt", "termin", "notiz", "gespraech", "daily", "klaeren", "inbox", "projektplan")
SKIP_DIRS = {".git", ".obsidian", ".trash", ".claude", "node_modules", "Papierkorb"}
FM_RE = re.compile(r"^---\s*\n(.*?)\n---\s*(?:\n|$)", re.S)
LINK_RE = re.compile(r"\[\[([^\]|#]+?)\\?(?:#[^\]|]*)?(?:\|([^\]]+))?\]\]")
TASK_RE = re.compile(r"^(\s*)[-*]\s+\[(.)\]\s+(.*)$")
DUE_RE = re.compile(r"📅\s*(\d{4}-\d{2}-\d{2})")
SCHED_RE = re.compile(r"⏳\s*(\d{4}-\d{2}-\d{2})")
# A heading that names a conversation („Telefonat mit …“, „Krisengespräch“). Plans for one do not count: „Terminanfrage“, „Gesprächsvorbereitung“, „Termin vorbereiten“
_TALK = re.compile(r"(?<!\w)(?:[\w-]*(?:gespräche?|telefonate?|telefontermin|besprechung|abstimmung|austausch|treffen|sitzung|termin|workshop|meeting|videokonferenz|interview)|telko|call|jour[ -]fixe|runde|anruf|kick-?off)(?!\w)|\(\d{1,2}[:.]\d\d", re.I)
_TALK_PLAN = re.compile(r"vorbereit|vereinbaren|anfragen?\b|planen\b|einladung|nächste schritte|^zusagen", re.I)
_SPOKEN = re.compile(r"(?<!\w)(?:besprochen|gesprochen|telefoniert)(?!\w)", re.I)
_BOLD_LINE = re.compile(r"^\*\*([^*]+)\*\*:?$")
_CANCELLED = re.compile(r"\b(?:abgesagt|ausgefallen|entfällt|cancell?ed)\b", re.I)
MARK_RE = re.compile(r"\s*🆔\s*[A-Za-z0-9_-]+|\s*(?:⏳|📅|✅|🛫)\s*\d{4}-\d{2}-\d{2}|\s*#zusage\b|\s+(?:an|von)\s+\[\[[^\]]+\]\]")
DECIDE_RE = re.compile(r"^\s*[-*]\s+Entschieden\s+(\d{1,2}\.\d{1,2}\.(?:\d{2,4})?)\s*:\s*(.+)$", re.I)


# ======================================================================= Lesen
PROJ = "Projekte"       # Projektordner; im Vault mit nummerierten Ordnern „03 Projekte“ (setzt cockpit.load_config)
DAILY = "Tage"          # Ordner der Daily Notes („01 Daily Notes“ im bisherigen Vault)


def vault_layout():
    return PROJ != "Projekte"


def project_records(root):
    """Projects as the database holds them, {id: {"name", "status", "phase", "paused", "kunde", "beteiligte", "goal"}}. The head of a project note is only
    an output of these values, so every page that lists projects takes them from here. {} without a database."""
    f = Path(root) / "System" / "kern.db"
    if not f.is_file():
        return {}
    try:
        db = sqlite3.connect(f.as_uri() + "?mode=ro", uri=True, timeout=5)
        try:
            db.row_factory = sqlite3.Row
            org = {r["id"]: r["name"] for r in db.execute("SELECT id, name FROM organisation WHERE geloescht IS NULL")}
            who = {}
            for r in db.execute("SELECT b.projekt_id, p.name FROM team_member b JOIN person p ON p.id = b.person_id WHERE p.geloescht IS NULL AND (b.ends_on IS NULL OR b.ends_on >= date('now', 'localtime')) ORDER BY b.rowid"):
                who.setdefault(r["projekt_id"], []).append(r["name"])
            goals = {r["projekt_id"]: " ".join(r["objective"].split()) for r in db.execute("SELECT projekt_id, objective FROM project_plan")}
            return {r["id"]: {"goal": goals.get(r["id"], ""), "name": r["name"], "status": project_status.label(dict(r)), "phase": project_status.read(r["phase"])[0] or r["phase"], "paused": project_status.label(dict(r)) == project_status.PAUSED,
                              "kunde": org.get(r["kunde_id"], ""), "beteiligte": who.get(r["id"], [])} for r in db.execute("SELECT * FROM projekt WHERE geloescht IS NULL")}
        finally:
            db.close()
    except (sqlite3.Error, ValueError):
        return {}


def organisation_tags(root):
    """{id of an organisation: {"set": [...], "refused": [...]}} as the database holds them. The line in the file is only an output."""
    f, out = Path(root) / "System" / "kern.db", {}
    if not f.is_file():
        return out
    try:
        db = sqlite3.connect(f.as_uri() + "?mode=ro", uri=True, timeout=5)
        try:
            for org, t, refused in db.execute("SELECT organisation_id, tag, refused FROM organisation_tag ORDER BY tag"):
                out.setdefault(org, {"set": [], "refused": []})["refused" if refused else "set"].append(t)
        finally:
            db.close()
    except (sqlite3.Error, ValueError):
        return {}
    return out


def _infer_typ(rel, stem):
    """Bisheriger Vault: Notizen haben meist kein typ-Feld. Aus dem Ort ableiten, damit Dailies und Gespräche zählen."""
    if rel.startswith(DAILY + "/") and re.match(r"^\d{4}-\d{2}-\d{2}$", stem):
        return "daily"
    if rel.startswith(PROJ + "/"):
        if "/Gespräche/" in rel:
            return "gespraech"
        if "/Artefakte/" in rel:
            return "notiz"
    return ""


def is_workplace(root):
    """Ein Workplace-Ordner hat Organisationen/ und Personen/ (Struktur ab 2.0)."""
    root = Path(root)
    return (root / "Organisationen").is_dir() and (root / "Personen").is_dir()


def frontmatter(text):
    m = FM_RE.match(text)
    if not m:
        return {}, text, 0
    fm, key = {}, None
    for line in m.group(1).splitlines():
        km = re.match(r"^([A-Za-zÄÖÜäöüß_][\wÄÖÜäöüß-]*):\s*(.*)$", line)
        if km:
            key, val = km.group(1), km.group(2).strip()
            if val.startswith("[") and val.endswith("]"):
                fm[key] = _split_list(val[1:-1])
            elif val == "":
                fm[key] = []
            else:
                fm[key] = _unq(val)
        elif key and re.match(r"^\s*-\s+", line):
            if not isinstance(fm.get(key), list):
                fm[key] = [fm[key]] if fm.get(key) else []
            fm[key].append(_unq(re.sub(r"^\s*-\s+", "", line)))
    return fm, text[m.end():], m.group(0).count("\n")


def _unq(s):
    s = s.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in "'\"":
        if s[0] == '"' and "\\" in s:      # \" und \\ stehen für die Zeichen selbst
            try:
                return str(json.loads(s)).strip()
            except ValueError:
                pass
        s = s[1:-1]
    return s.strip()


def _split_list(s):
    if "\\" in s:
        try:
            L = json.loads("[" + s + "]")
            if all(isinstance(x, (str, int, float)) for x in L):
                return [str(x) for x in L if str(x).strip()]
        except ValueError:
            pass
    out, cur, q, depth = [], "", None, 0
    for ch in s:
        if q:
            cur += ch
            if ch == q:
                q = None
        elif ch in "'\"":
            q = ch
            cur += ch
        elif ch == "[":
            depth += 1
            cur += ch
        elif ch == "]":
            depth -= 1
            cur += ch
        elif ch == "," and depth == 0:
            out.append(_unq(cur))
            cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(_unq(cur))
    return [x for x in out if x]


def as_list(v):
    if v is None or v == "":
        return []
    return [x for x in v if x] if isinstance(v, list) else [v]


def link_target(v):
    """'[[Name|Anzeige]]' oder 'Name' → 'Name' (ohne Pfad)."""
    v = str(v or "").strip()
    m = LINK_RE.search(v)
    if m:
        v = m.group(1)
    return Path(v.strip()).name.removesuffix(".md").strip()


def key(name):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", str(name or ""))).strip().casefold()      # a Mac may write ö as o and dots


# Gelesene Dateien bleiben zwischen zwei Durchläufen im Speicher; neu gelesen wird nur, was sich geändert hat.
_CACHE = {}


def _walk(root):
    if vault_layout():
        # Im bisherigen Vault nur die Bereiche, die Workplace braucht (nicht Bücher, Ressourcen, Profil …)
        tops = [x for x in dict.fromkeys(["Organisationen", "Personen", "Termine", PROJ, DAILY]) if (Path(root) / x).is_dir()]
        roots = [Path(root) / x for x in tops]
    else:
        roots = [Path(root)]
    for r in roots:
        yield from _walk1(r)


def _walk1(root):
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in SKIP_DIRS and not d.startswith(".")]
        for fn in fns:
            if fn.lower().endswith(".md"):
                yield Path(dp) / fn


# ======================================================================= Verzeichnis
class Index:
    def __init__(self, root, today=None):
        self.root = Path(root)
        self.today = today or dt.date.today().isoformat()
        self.items = {}       # rel → Eintrag
        self.names = {}       # key(Name/Alias) → [rel]
        self.tasks = []       # mit Datenbank aus ihr (_tasks_from_db), ohne sie aus den Notizen
        self.cards = None     # Aufgaben der Datenbank in der Form der Seiten (tasks_note.card), None ohne Datenbank
        self.decisions = []
        self.sections = []    # Abschnitte aus Daily Notes
        self.issues = []
        self.stems = None     # Dateinamen ohne Endung, erst beim ersten Verweis im Text
        self.kal = []         # Kalendertermine mit Zuordnung aus der Datenbank (haben keine eigene Datei)
        self.tags = organisation_tags(self.root)
        self._load()
        self._resolve()
        self.kal_laden()
        self._tasks_from_db()
        self._derive()
        self._check()

    # ------------------------------------------------------------------ Laden
    def _load(self):
        records = project_records(self.root)
        for p in _walk(self.root):
            rel = p.relative_to(self.root).as_posix()
            if rel.startswith("System/") or rel == "CLAUDE.md":
                continue
            try:
                st = p.stat()
                ck = (st.st_mtime_ns, st.st_size)
                hit = _CACHE.get(str(p))
                if hit and hit[0] == ck:
                    fm, body, off = hit[1]
                else:
                    text = p.read_text(encoding="utf-8", errors="replace").lstrip("\ufeff")
                    fm, body, off = frontmatter(text)
                    if abs(time.time() - st.st_mtime) > 0.1:      # gerade erst geschrieben: noch nicht merken (siehe cockpit.read)
                        _CACHE[str(p)] = (ck, (fm, body, off))
            except OSError:
                continue
            fm = dict(fm)
            typ = str(fm.get("typ") or "").strip().lower() or (_infer_typ(rel, p.stem) if vault_layout() else "")
            nm = p.stem[2:] if p.stem.startswith("! ") else p.stem      # Projektnotiz im Vault: „! Projekt.md“
            datei = nm
            if typ == "projekt" and fm.get("id") and str(fm.get("projektname") or "").strip():      # in der Datenbank umbenannt
                nm = str(fm["projektname"]).strip()
            r = records.get(str(fm.get("id"))) if typ == "projekt" else None
            if r:
                nm = r["name"]
                fm.update(phase=r["status"], kunde="[[%s]]" % r["kunde"] if r["kunde"] else "", beteiligte=["[[%s]]" % x for x in r["beteiligte"]])
            it = {"rel": rel, "name": nm, "typ": typ, "fm": fm, "body": body, "off": off,
                  "mtime": dt.datetime.fromtimestamp(st.st_mtime).isoformat(timespec="minutes"),
                  "alias": list(dict.fromkeys(str(a) for a in as_list(fm.get("aliases")) + as_list(fm.get("alias"))))}
            self.items[rel] = it
            if typ in ("organisation", "person", "projekt"):
                for n in [it["name"], datei] + it["alias"]:
                    L = self.names.setdefault(key(n), [])
                    if rel not in L:      # nach dem Umbenennen steht der bisherige Name auch als weiterer Name da: kein Doppel
                        L.append(rel)

    def find(self, name, typ=None):
        """Eindeutiger Treffer für einen Namen oder Alias, sonst None."""
        n = link_target(name)
        L = [r for r in self.names.get(key(n), []) if not typ or self.items[r]["typ"] == typ]
        if not L and n.startswith("!"):   # Projekt-Hauptnotiz „! Name“ (Vault-Aufbau): Verweis auf die Datei meint das Projekt
            L = [r for r in self.names.get(key(n.lstrip("! ")), []) if not typ or self.items[r]["typ"] == typ]
        return self.items[L[0]] if len(L) == 1 else None

    def _known(self, link, name):
        """Führt ein Verweis im Text zu einem Eintrag, einer Notiz oder einer anderen Datei (Bild, PDF)?"""
        if self.stems is None:
            self.stems = {key(Path(r).stem) for r in self.items}
        return key(name) in self.names or key(name.lstrip("! ")) in self.names or key(name) in self.stems or bool(re.search(r"\.[A-Za-z][A-Za-z0-9]{1,4}$", name)) or len(link) < 200 and any((self.root / (link.strip() + x)).exists() for x in ("", ".md"))

    def _ref(self, it, field, typ):
        """Liest einen Verweis aus dem Frontmatter; meldet leere oder unbekannte Ziele."""
        out = []
        for v in as_list(it["fm"].get(field)):
            t = self.find(v, typ)
            if t:
                out.append(t["rel"])
            elif link_target(v):
                self._issue("leer", "Verweis ins Leere: %s → %s" % (field, link_target(v)), it["rel"], target=link_target(v))
        return out

    # ------------------------------------------------------------------ Beziehungen (gespeicherte Richtung)
    def _resolve(self):
        for it in list(self.items.values()):
            t = it["typ"]
            if t == "person":
                orgs = self._ref(it, "organisation", "organisation")
                it["org"] = orgs[0] if orgs else None
                wo, wf = as_list(it["fm"].get("weitere_organisationen")), as_list(it["fm"].get("weitere_funktionen"))
                it["weitere"] = []       # [(Organisation, Funktion dort)]
                for i, v in enumerate(wo):
                    o = self.find(v, "organisation")
                    if o and o["rel"] != it["org"]:
                        it["weitere"].append((o["rel"], str(wf[i]) if len(wf) == len(wo) and str(wf[i]) != "–" else ""))
                    elif not o and link_target(v):
                        self._issue("leer", "Verweis ins Leere: weitere_organisationen → %s" % link_target(v), it["rel"], target=link_target(v))
            elif t == "projekt":
                k = self._ref(it, "kunde", "organisation")
                it["kunde"] = k[0] if k else None
                it["beteiligte"] = self._ref(it, "beteiligte", "person")
                it["phase"] = str(it["fm"].get("phase") or "")
                it["erkennung"] = [str(x) for x in as_list(it["fm"].get("termin_erkennung"))]
                it["dir"] = str(Path(it["rel"]).parent.as_posix())
            elif t in ("termin", "notiz", "gespraech"):
                p = self._ref(it, "projekt", "projekt")
                it["projekt"] = p[0] if p else self._project_of_path(it["rel"], t == "gespraech")
                it["personen"] = self._ref(it, "teilnehmende" if t == "termin" else "personen", "person")
                it["datum"] = str(it["fm"].get("datum") or "")[:16]
                if t == "gespraech" and not it["datum"]:      # ältere Gesprächsnotizen: Datum am Anfang des Dateinamens, sonst Feld „date“
                    m = re.match(r"\d{4}-\d{2}-\d{2}", it["name"]) or re.match(r"\d{4}-\d{2}-\d{2}", str(it["fm"].get("date") or ""))
                    it["datum"] = m.group() if m else ""
            elif t == "daily":
                it["datum"] = str(it["fm"].get("datum") or it["name"])[:10]
        # Erst wenn alle Verweise im Frontmatter aufgelöst sind, die Texte lesen (Kunde eines Projekts muss bekannt sein)
        for it in list(self.items.values()):
            self._scan_body(it)

    def termine(self):
        """Termin-Notizen als Kalendereinträge (für Heute, Woche, Workplace). Datum ohne Uhrzeit = ganztägig."""
        out = []
        for it in self.items.values():
            if it["typ"] != "termin" or not it.get("datum"):
                continue
            d = it["datum"].replace(" ", "T")
            m = re.search(r"^#\s+(.+)$", it["body"], re.M)
            title = m.group(1).strip() if m else re.sub(r"^\d{4}-\d{2}-\d{2}( \d{4})? ", "", it["name"])
            try:
                if len(d) >= 16:
                    st = dt.datetime.fromisoformat(d[:16])
                    du = re.match(r"\d+", str(it["fm"].get("dauer") or ""))   # dauer: 90 (Minuten)
                    mins = int(du.group()) if du else 60
                    en = str(it["fm"].get("ende") or "")
                    end = dt.datetime.fromisoformat(en[:16].replace(" ", "T")) if len(en) >= 16 else st + dt.timedelta(minutes=mins)
                    allday = False
                else:
                    st = dt.datetime.fromisoformat(d[:10]); end = st + dt.timedelta(days=1); allday = True
            except ValueError:
                self._issue("datum", "Termin mit unlesbarem Datum: %s" % it["datum"], it["rel"])
                continue
            pr = it.get("projekt")
            out.append({"start": st.isoformat(timespec="minutes"), "end": end.isoformat(timespec="minutes"), "allday": allday,
                        "title": title, "loc": str(it["fm"].get("ort") or ""), "kid": str(it["fm"].get("kalender_id") or ""),
                        "project": self.items[pr]["name"] if pr in self.items else None,
                        "project_path": self.items[pr]["dir"] if pr in self.items else None,
                        "persons": [self.items[x]["name"] for x in it.get("personen") or [] if x in self.items],
                        "note": it["rel"], "tnr": str(it["fm"].get("nr") or "") if it["fm"].get("id") else ""})
        return sorted(out, key=lambda x: x["start"])

    def _project_of_path(self, rel, vault_main=False):
        """Projekt, in dessen Ordner eine Datei liegt. vault_main: auch Ordner mit der Hauptnotiz „! Name.md“ (bisheriger Vault)."""
        parts = Path(rel).parts
        for i in range(len(parts) - 1, 0, -1):
            cand = "/".join(parts[:i]) + "/" + parts[i - 1] + ".md"
            for main in [cand] + (["/".join(parts[:i]) + "/! " + parts[i - 1] + ".md"] if vault_main else []):
                if main in self.items and self.items[main]["typ"] == "projekt":
                    return main
        return None

    def _ctx_of(self, it, heading_link):
        """Projekt und Organisation für eine Zeile: Ort der Datei, sonst Abschnittsverweis der Daily Note."""
        if it["typ"] == "projekt":
            return it["rel"], it.get("kunde")
        if it["typ"] in ("termin", "notiz", "gespraech") and it.get("projekt"):
            p = self.items[it["projekt"]]
            return p["rel"], p.get("kunde")
        if heading_link:
            t = self.find(heading_link)
            if t and t["typ"] == "projekt":
                return t["rel"], t.get("kunde")
            if t and t["typ"] == "organisation":
                return None, t["rel"]
        return None, None

    def _scan_body(self, it):
        # Schnellprüfungen vor den regulären Ausdrücken: die meisten Zeilen sind Fließtext (Neuaufbau schneller)
        lines = it["body"].split("\n")
        head, head_link, section = "", None, None
        in_log, seen, code = False, set(), False

        def new_section(head, link, no, proj=None, org=None):
            s = {"daily": it["rel"], "datum": it.get("datum", ""), "h": link or head, "line": no, "projekt": proj, "org": org, "personen": [], "mentions": [], "text": [],
                 "heads": [head], "linked": bool(link), "target": link}      # heads: as written, with the deeper headings
            self.sections.append(s)
            return s
        for i, line in enumerate(lines):
            no = i + it["off"]
            if line.startswith("```"):
                code = not code
            if "[[" in line and not code and not line.startswith("#") and it["typ"] in ("projekt", "daily", "notiz", "gespraech", "termin") and not vault_layout():
                for m in LINK_RE.finditer(line):
                    n = link_target(m.group(1))
                    if n and key(n) not in seen and not self._known(m.group(1), n):
                        seen.add(key(n))
                        self._issue("leer", "Verweis ins Leere: %s" % n, it["rel"], line=no, target=n)
            hm = _HEAD_RE.match(line) if line.startswith("#") else None
            if hm:
                head = hm.group(2).strip()
                lm = LINK_RE.search(head) if len(hm.group(1)) == 2 else None
                head_link = link_target(lm.group(0)) if lm else None
                if not head_link and it["typ"] == "daily" and len(hm.group(1)) == 2:
                    # Überschrift ohne Verweis, aber genau der Name eines Projekts oder einer Organisation (so schreibt es auch das Diktat)
                    t = self.find(head, "projekt") or self.find(head, "organisation")
                    if t:
                        head_link = t["name"]
                in_log = head.lower().startswith("logbuch")
                if it["typ"] == "daily" and len(hm.group(1)) == 2:
                    proj, org = self._ctx_of(it, head_link)
                    ziel = self.find(head_link) if head_link else None      # nach einer Umbenennung: aktueller Name, nicht der Wortlaut des Verweises
                    section = new_section(head, head_link, no, proj, org)
                    if ziel and ziel["typ"] in ("projekt", "organisation"):
                        section["h"] = ziel["name"]
                    code = False           # a code block nobody closed ends with its section
                    if head_link and not self.find(head_link):
                        self._issue("leer", "Abschnitt verweist ins Leere: %s" % head_link, it["rel"], line=no, target=head_link)
                elif it["typ"] == "daily" and len(hm.group(1)) > 2:
                    if section is None:
                        section = new_section("", None, no)
                    section["heads"].append(head)
                continue
            if section is None and it["typ"] == "daily" and line.strip():       # text before the first heading
                section = new_section("", None, no)
            if section is not None and not section["linked"] and section["projekt"] is None:
                pm = _PROJ_RE.match(line) if "Projekt" in line else None
                if pm:   # „Projekt: [[…]]“ direkt unter der Überschrift (Diktat zum Projekt) ordnet den Abschnitt zu
                    lk = pm.group(1)[2:-2].split("|")
                    t = self.find(lk[0], "projekt") or self.find(link_target(lk[0]).lstrip("! "), "projekt") or (self.find(lk[1], "projekt") if len(lk) > 1 else None)
                    if t:
                        head_link = t["name"]
                        section.update(projekt=t["rel"], org=t.get("kunde"), linked=True, target=t["name"])
            if section is not None and not section["linked"] and section["org"] is None and "Kontakt" in line:
                km = _KONT_RE.match(line)
                t = self.find(link_target(km.group(1)), "organisation") if km else None
                if t:        # „Kontakt: [[…]]“ (Diktat zu einer Organisation); bei Personen reicht der Verweis selbst
                    section["org"] = t["rel"]
            if section is not None and line.strip():
                section["text"].append(line.strip())
                for m in (LINK_RE.finditer(line) if "[[" in line and not code else ()):
                    t = self.find(m.group(1), "person")
                    if t and t["rel"] not in section["personen"]:
                        section["personen"].append(t["rel"])
                    t = None if t else self.find(m.group(1), "projekt")      # nur erwähnt: Aufgaben und Zuordnung des Abschnitts ändern sich dadurch nicht
                    if t and t["rel"] not in section["mentions"]:
                        section["mentions"].append(t["rel"])
            tm = TASK_RE.match(line) if "[" in line else None
            if tm and it["typ"] in ("projekt", "daily", "notiz", "gespraech", "termin"):
                raw = tm.group(3)
                proj, org = self._ctx_of(it, head_link if it["typ"] == "daily" else None)
                z = "#zusage" in raw
                who = _WHO_RE.search(raw)
                person = self.find(who.group(2), "person") if who else None
                # Zeilennummer wie in cockpit.parse_todos (ab 1 gezählt), damit Erledigen/Ändern dieselbe Zeile trifft
                self.tasks.append({"id": "%s:%d" % (it["rel"], no + 1), "path": it["rel"], "line": no + 1, "raw": line,
                                   "text": _clean(MARK_RE.sub("", raw)), "done": tm.group(2).lower() == "x",
                                   "due": _m(DUE_RE, raw), "sched": _m(SCHED_RE, raw), "projekt": proj, "org": org,
                                   "zusage": z, "mine": bool(who and who.group(1) == "an"),
                                   "person": person["rel"] if person else None, "people": [person["rel"]] if person else []})
                continue
            dm = DECIDE_RE.match(line) if in_log else None
            if dm:
                self.decisions.append({"path": it["rel"], "line": no, "datum": dm.group(1), "text": _clean(dm.group(2)),
                                       "projekt": it["rel"] if it["typ"] == "projekt" else None})

    # ------------------------------------------------------------------ Gegenrichtung
    def kal_laden(self):
        """Kalendertermine, denen in der Datenbank ein Projekt oder Teilnehmende zugeordnet sind."""
        self.kal, self.frueher = [], {}      # frueher: Nummer eines selbst angelegten Termins → frühere Schlüssel „Beginn|Titel“
        f = self.root / "System" / "kern.db"
        if not f.is_file():
            return
        ids = {str(it["fm"].get("id")): it["rel"] for it in self.items.values() if it["typ"] in ("person", "projekt") and it["fm"].get("id")}
        try:
            db = sqlite3.connect(f.as_uri() + "?mode=ro", uri=True, timeout=5)
            try:
                tn = {}
                for nr, fr in db.execute("SELECT nr, frueher FROM termin WHERE quelle NOT IN ('kalender', 'block') AND geloescht IS NULL AND frueher NOT IN ('', '[]')"):
                    self.frueher["T-%s" % nr] = json.loads(fr)
                for t, p in db.execute("SELECT termin_id, person_id FROM teilnahme"):
                    if p in ids:
                        tn.setdefault(t, []).append(ids[p])
                for i, nr, titel, beginn, pid in db.execute("SELECT t.id, t.nr, t.titel, t.beginn, m.projekt_id FROM termin t LEFT JOIN meeting_project m ON m.termin_id = t.id AND m.main = 1 "
                                                            "WHERE t.quelle IN ('kalender', 'block') AND t.geloescht IS NULL AND t.entfallen IS NULL ORDER BY t.beginn"):
                    if pid in ids or i in tn:
                        self.kal.append({"rel": "", "nr": "T-%s" % nr, "name": titel, "datum": beginn, "projekt": ids.get(pid), "personen": tn.get(i, [])})
            finally:
                db.close()
        except (sqlite3.Error, ValueError):       # alte oder beschädigte Datenbank: Kontakte und Projekte gehen auch ohne Kalendertermine
            self.kal = []

    def _tasks_from_db(self):
        """With a database the tasks come from there. The notes only add where a line stands, under which organisation, and lines ticked without a number."""
        import kern as K
        if not K.exists(self.root):
            return
        import tasks_note
        sign, at, old = re.compile(r"🆔\s*A-(\d+)(?!\w)"), {}, []
        for t in self.tasks:
            m = sign.search(t["raw"])
            if m:
                at.setdefault("A-" + m.group(1), t)
            elif t["done"]:
                old.append(t)
        with K.Kern(self.root) as k:
            cards = tasks_note.cards(k, dt.date.fromisoformat(self.today), True)
        rel = {str(it["fm"].get("id")): it["rel"] for it in self.items.values() if it["typ"] in ("person", "projekt") and it["fm"].get("id")}
        self.cards, self.tasks = [], old
        for x in cards:
            t = at.pop(x["tid"], None)
            if t:
                x["line"] = t["line"]
            if x["status"] == "entfallen":
                continue
            who, pr = [rel[i] for i in x.pop("person_ids") if i in rel], rel.get(x["project_id"])
            first = next((n for n in x["gets"] + x["does"]), "")
            self.tasks.append(dict(x, projekt=pr, org=self.items[pr].get("kunde") if pr else t["org"] if t else None, zusage=x["promise"], people=who,
                                   person=next((r for r in who if self.items[r]["name"] == first), None)))
            if not x["done"]:
                self.cards.append(x)
        self.tasks += [t for t in at.values() if t["done"]]          # a number this database does not know: finished long ago

    def promise_people(self, t):
        """Everybody a promise is about: who does it, otherwise who gets it. One place for the board, "Heute" and the page of the project."""
        if "does" in t:
            return list(t["does"] or t["gets"])
        return [self.items[t["person"]]["name"]] if t.get("person") in self.items else []

    def _listed(self, it):
        """Personen aus der Liste „kontakte“ im Kopf einer Notiz. Wer dort steht, war an dem Tag dabei; eine bloße Erwähnung im Text zählt nicht."""
        found = (self.find(n, "person") or self.find(re.sub(r"\s*\([^)]*\)\s*$", "", n), "person") for n in map(str, as_list(it["fm"].get("kontakte"))))      # also „Name (Firma)“
        return list(dict.fromkeys(p["rel"] for p in found if p))

    def _attribute(self, listed):
        """What each section of a daily note is about, for the pages of clients, projects and people alike: "about" holds the entries, "there" the people
        who took part. A section is about what it belongs to, points to (also to a file in the folder of a project) or names. Who is only named took part
        when the head of the note lists the person. Nothing here changes to whom a section or its tasks belong."""
        folders, names, twice, common = [], {}, set(), set()

        def name(n, rel):
            n = re.sub(r"\s+", " ", unicodedata.normalize("NFC", n)).strip()
            if len(n) >= 2 and names.setdefault(n, rel) != rel:
                twice.add(n)
        for it in self.items.values():
            if it["typ"] == "organisation":
                for n in [it["name"]] + it["alias"] + re.split(r"[,;/]", str(it["fm"].get("kurz") or "")):
                    name(n, it["rel"])
            elif it["typ"] == "person":
                for n in [it["name"]] + it["alias"]:
                    if " " in n.strip():
                        name(n, it["rel"])
            elif it["typ"] == "projekt":
                for n in [it["name"]] + it["alias"] + re.findall(r"\(([A-ZÄÖÜ][A-ZÄÖÜ0-9]{2,})\)", it["name"]):      # „Landesplattform (LOP)“ heißt in Notizen oft nur „LOP“
                    name(n, it["rel"])
                    if re.fullmatch(r"[A-ZÄÖÜ]?[a-zäöüß-]+", n.strip()):      # ein einzelnes Wort wie „Digitalstrategie“ kann auch nur das Thema meinen
                        common.add(unicodedata.normalize("NFC", n.strip()))
                parts = it["dir"].split("/")
                if key(Path(it["rel"]).stem.lstrip("! ")) == key(parts[-1]):      # Projekt mit eigenem Ordner
                    folders.append((key(it["dir"]), it["rel"]))
                    if len(parts) > 2 and it.get("kunde"):
                        folders.append((key("/".join(parts[:-1])), it["kunde"]))
        folders.sort(key=lambda x: -len(x[0]))
        words = {n: rel for n, rel in names.items() if n not in twice}
        rx = re.compile(r"(?<!\w)(?:%s)(?!\w)" % "|".join(re.escape(n) for n in sorted(words, key=len, reverse=True))) if words else None

        def of_link(link):
            t = key(link.strip().lstrip("/").removesuffix(".md"))
            hit = next((rel for d, rel in folders if t == d or t.startswith(d + "/")), None)
            return hit or (self.find(link) or {}).get("rel")

        def subjects(text):
            """Entries a text points to or names for sure, and projects whose name is a common word."""
            plain = [m.group() for m in rx.finditer(LINK_RE.sub(lambda m: m.group(2) or "", text))] if rx else []
            return ({of_link(m.group(1)) for m in LINK_RE.finditer(text)} if "[[" in text else set()) | {words[n] for n in plain if n not in common}, {words[n] for n in plain if n in common}

        def clients(rels):
            """Organisations behind entries: the client of a project, the organisations of a person."""
            out = {r for r in rels if self.items[r]["typ"] == "organisation"} | {self.items[r].get("kunde") for r in rels if self.items[r]["typ"] == "projekt"}
            return (out | {o for r in rels if self.items[r]["typ"] == "person" for o in [self.items[r].get("org")] + [x for x, _ in self.items[r].get("weitere") or []]}) - {None}
        own = {r for r, it in self.items.items() if it["typ"] == "organisation" and str(it["fm"].get("art")) == "intern"}
        customers = {r for r, it in self.items.items() if it["typ"] == "organisation" and str(it["fm"].get("art") or "").lower() in self.KUNDE_ARTEN}
        mine = self._mine()
        self.words = words
        for s in self.sections:
            text, code = list(s["heads"]), False
            for line in s["text"]:
                if line.startswith("```"):
                    code = not code
                elif not code:
                    text.append(line)
            text = unicodedata.normalize("NFC", "\n".join(text))
            about = {s["projekt"], s["org"], *s["personen"], *s["mentions"]}
            sure, maybe = subjects(text)
            about = (about | sure) - {None}
            titled = subjects(unicodedata.normalize("NFC", "\n".join(s["heads"])))[1]
            near = clients(about)
            about |= {p for p in maybe if self.items[p].get("kunde") in near or p in titled and self.items[p].get("kunde") in own}      # the common word counts where its client occurs as well, for an own project in a heading
            people = [x for x in about if self.items[x]["typ"] == "person"]
            s["there"] = list(dict.fromkeys(s["personen"] + [x for x in listed.get(s["daily"]) or [] if x in people]))
            head, perhaps = subjects(unicodedata.normalize("NFC", s["heads"][0]))
            named = [x for x in head - {None} if self.items[x]["typ"] == "person"]
            things = clients([x for x in about if self.items[x]["typ"] != "person"])
            # an event of another client stays there, even if somebody of this client is named among the guests
            guests = (clients(people) - things - clients(named)) & customers if things & customers else set()
            s["about"] = sorted((about | clients(about)) - guests)
            head = [x for x in head - {None} if self.items[x]["typ"] != "person"]
            head += [p for p in perhaps if self.items[p].get("kunde") in clients(head) | own]
            # whose meeting it was: the one it belongs to, otherwise who stands in the heading. A cancelled one was none
            s["contact"] = [] if _CANCELLED.search(s["heads"][0]) else sorted({s["org"]} - {None} or clients(head))
            s["clients"] = [x for x in s["about"] if x in customers]
            s["talk"] = dict.fromkeys(self._talk_with(s, named, listed.get(s["daily"]) or [], mine))          # organisation -> title, if it is not the heading of the section
            # „### Gespräch mit …“ or a line in bold, „**Gespräch mit …**“, inside of a section is a conversation of its own, whatever the section is about
            for title in s["heads"][1:] + [m.group(1) for m in map(_BOLD_LINE.match, s["text"]) if m]:
                if _TALK.search(title) and not _TALK_PLAN.search(title) and not _CANCELLED.search(title):
                    for o in clients([x for x in subjects(unicodedata.normalize("NFC", title))[0] - {None} if x in s["there"]]):
                        s["talk"].setdefault(o, title)

    def _mine(self):
        """The user and the own team: always there, so they do not say with whom."""
        return {r for r, it in self.items.items() if it["typ"] == "person" and it.get("org") and str(self.items[it["org"]]["fm"].get("art")) == "intern"}

    def _talk_with(self, s, named, listed, mine):
        """Organisations a section of a daily note reports a conversation with. The heading names it as one, or the text says that they spoke, or one of their
        people took part. Whoever stands in the heading is who it was with, also with the first or last name alone if the head of the note lists the person.
        Like for the last contact, a section with only people of other organisations is none."""
        top = unicodedata.normalize("NFC", s["heads"][0])
        if _CANCELLED.search(top) or _TALK_PLAN.search(top):
            return []
        word, there = bool(_TALK.search(top)), [x for x in s["there"] if x not in mine]
        staff = lambda people: {o for o, it in self.items.items() if it["typ"] == "organisation" and any(x in it["personen"] for x in people)}
        said, short = set(re.findall(r"\w[\w-]+", top)), {}
        for x in {*listed, *mine}:
            for n in {self.items[x]["name"].split()[0], self.items[x]["name"].split()[-1]}:
                short.setdefault(n, []).append(x)
        who = set(named) | {L[0] for n, L in short.items() if len(L) == 1 and n in said}
        if who:
            return sorted(staff([x for x in who - mine if word and x in listed or x in there]))
        spoken = word or any(_SPOKEN.search(x) for x in s["text"] if not TASK_RE.match(x))
        near = staff(there)
        return sorted({o for o in s["contact"] if o in near or spoken and not there} | (near if word and not s["contact"] else set()))

    def _derive(self):
        met = []          # Einträge zu einer Organisation oder ihren Projekten: (Organisation, Datum, Personen). Ob sie als Kontakt zählen, steht erst fest, wenn alle Personen zugeordnet sind
        for it in self.items.values():
            if it["typ"] == "organisation":
                it.update(personen=[], projekte=[], eintrag="")
            elif it["typ"] == "person":
                it.update(projekte=[], kontakte=[], letzter=None)
            elif it["typ"] == "projekt":
                it.update(notizen=[], termine=[], erwaehnt=[], letzter=None)
        for it in self.items.values():
            if it["typ"] == "person":
                for o in ([it["org"]] if it.get("org") else []) + [x for x, _ in it.get("weitere") or []]:
                    if it["rel"] not in self.items[o]["personen"]:
                        self.items[o]["personen"].append(it["rel"])
            elif it["typ"] == "projekt":
                if it.get("kunde"):
                    self.items[it["kunde"]]["projekte"].append(it["rel"])
                for b in it["beteiligte"]:
                    self.items[b]["projekte"].append(it["rel"])
            elif it["typ"] in ("termin", "notiz", "gespraech"):
                d = it.get("datum", "")
                if it.get("projekt"):
                    p = self.items[it["projekt"]]
                    p["termine" if it["typ"] == "termin" else "notizen"].append(it["rel"])
                    for pr in it["personen"]:
                        if pr not in p["beteiligte"] and pr not in p["erwaehnt"]:
                            p["erwaehnt"].append(pr)
                    if d[:10] <= self.today:
                        p["letzter"] = max(p["letzter"] or "", d[:10])
                    who = it["personen"] + self._listed(it)
                    if who or it["typ"] != "notiz":          # ein Arbeitspapier im Projekt ist noch kein Kontakt
                        met.append((p.get("kunde"), d[:10], who))
                for pr in dict.fromkeys(it["personen"] + self._listed(it)):
                    self._contact(pr, d[:10], it["rel"], it.get("projekt"))
        for t in self.kal:
            if t["projekt"] and t["datum"][:10] <= self.today:
                p = self.items[t["projekt"]]
                p["letzter"] = max(p["letzter"] or "", t["datum"][:10])
                met.append((p.get("kunde"), t["datum"][:10], t["personen"]))
            for pr in t["personen"]:
                self._contact(pr, t["datum"][:10], "", t["projekt"])
        listed = {it["rel"]: self._listed(it) for it in self.items.values() if it["typ"] == "daily"}
        self._attribute(listed)
        for s in self.sections:
            met += [(org, s["datum"], s["there"]) for org in s["contact"]]
            if s["projekt"]:
                p = self.items[s["projekt"]]
                p["letzter"] = max(p["letzter"] or "", s["datum"])
                for pr in s["personen"]:
                    if pr not in p["beteiligte"] and pr not in p["erwaehnt"]:
                        p["erwaehnt"].append(pr)
            for pr in s["personen"]:
                self._contact(pr, s["datum"], s["daily"], s["projekt"])
        for rel, people in listed.items():
            for pr in people:
                if not any(x["rel"] == rel for x in self.items[pr]["kontakte"]):
                    self._contact(pr, self.items[rel].get("datum", "")[:10], rel, None)
        mine = self._mine()      # der Nutzer und sein Team sind immer dabei und sagen nichts darüber, mit wem
        for org, d, people in met:
            o, people = self.items[org] if org else None, [x for x in people if x not in mine]
            if o and d and d <= self.today and (not people or any(x in o["personen"] for x in people)):
                o["eintrag"] = max(o["eintrag"], d)

    def _contact(self, person, datum, rel, projekt):
        if not person or not datum or datum > self.today:
            return
        p = self.items[person]
        p["kontakte"].append({"datum": datum, "rel": rel, "projekt": projekt})
        p["letzter"] = max(p["letzter"] or "", datum)

    # ------------------------------------------------------------------ Datenprüfung
    def _issue(self, art, text, rel, line=None, target=None):
        self.issues.append({"art": art, "text": text, "rel": rel, "line": line, "target": target})

    def _check(self):
        # Doppelte Namen und Aliasse
        for k, L in self.names.items():
            if len(L) > 1:
                self._issue("doppelt", "Name oder Alias mehrfach vergeben: %s (%s)" % (
                    self.items[L[0]]["name"] if key(self.items[L[0]]["name"]) == k else k, ", ".join(self.items[r]["name"] for r in L)), L[0])
        # Sehr ähnliche Personennamen (Tippfehler, andere Schreibweise)
        pers = sorted((it for it in self.items.values() if it["typ"] == "person"), key=lambda x: x["name"])
        for a, b in _similar_pairs([p["name"] for p in pers]):
            self._issue("aehnlich", "Ähnliche Namen, vielleicht dieselbe Person: %s / %s" % (pers[a]["name"], pers[b]["name"]),
                        pers[b]["rel"], target=pers[a]["name"])
        for it in self.items.values():
            t = it["typ"]
            if not t:
                if not vault_layout() and not it["rel"].startswith(("System/", "Inbox/")) and it["rel"] != "CLAUDE.md":
                    self._issue("typ", "Datei ohne typ im Frontmatter", it["rel"])
            elif t not in TYPES and not vault_layout():
                self._issue("typ", "Unbekannter typ: %s" % t, it["rel"])
            elif t == "person" and not it.get("org"):
                self._issue("ohne", "Person ohne Organisation: %s" % it["name"], it["rel"])
            elif t == "projekt":
                if not it.get("kunde"):
                    self._issue("ohne", "Projekt ohne Kunde: %s" % it["name"], it["rel"])
                else:
                    folder = Path(it["rel"]).parts[1] if it["rel"].startswith(PROJ + "/") and len(Path(it["rel"]).parts) > 2 else None
                    ko = self.items[it["kunde"]]
                    if folder and key(folder.strip(" .")) not in {key(str(n).strip(" .")) for n in [ko["name"]] + ko.get("alias", [])}:   # Ordner ohne Punkt am Ende (Windows)
                        self._issue("ort", "Projekt liegt im Ordner %s, Kunde ist aber %s" % (folder, self.items[it["kunde"]]["name"]), it["rel"])
                if it["phase"] and project_status.read(it["phase"]) == (None, None):
                    self._issue("phase", "Unbekannte Phase „%s“ bei %s" % (it["phase"], it["name"]), it["rel"])
        for s in ([] if vault_layout() else self.sections):    # im bisherigen Vault wären das Hunderte Hinweise
            if not s["linked"] and s["text"] and s["h"] and s["h"].lower() not in ("notizen", "privat", "allgemein"):
                self._issue("abschnitt", "Abschnitt ohne Verweis: %s" % s["h"], s["daily"], line=s["line"])
        # Bekannte Namen im Fließtext ohne Verweis
        known = {}
        for it in self.items.values():
            if it["typ"] == "person":
                for n in [it["name"]] + it["alias"]:
                    if " " in n.strip():
                        known[n.strip()] = it["name"]
        if known and not vault_layout():
            rx = re.compile(r"(?<![\[\w])(" + "|".join(re.escape(n) for n in sorted(known, key=len, reverse=True)) + r")(?![\w\]])")
            for it in self.items.values():
                if it["typ"] in ("daily", "notiz", "gespraech", "termin", "projekt"):
                    for i, line in enumerate(it["body"].split("\n")):
                        if line.startswith("## Diktat "):       # Überschrift schreibt work/place selbst, der Verweis steht darunter
                            continue
                        plain = LINK_RE.sub("", line)
                        for m in rx.finditer(plain):
                            self._issue("name", "Name ohne Verweis: %s" % m.group(1), it["rel"], line=i + it["off"], target=known[m.group(1)])

    # ------------------------------------------------------------------ Ausgabe
    def sections_about(self, rel):
        """Abschnitte der Daily Notes, in denen es um einen Kunden, ein Projekt oder eine Person geht, neueste zuerst. Nur zum Nachlesen: Was als Kontakt zählt, sagt org_letzter."""
        return sorted((s for s in self.sections if rel in s["about"]), key=lambda s: s["datum"], reverse=True)

    def talks_with(self, rel):
        """Conversations with an organisation, newest first: conversation notes of its projects or with one of its people, and sections of the daily notes that
        report one. A section that points to a conversation note of the list, or has the same day and subject, is the same conversation."""
        o, files, out = self.items[rel], {}, []
        for it in self.items.values():
            if it["typ"] == "gespraech" and ((self.items.get(it.get("projekt")) or {}).get("kunde") == rel or any(x in o["personen"] for x in it["personen"] + self._listed(it))):
                files[it["rel"]] = {"date": (it.get("datum") or "")[:10], "title": re.sub(r"^\d{4}-\d{2}-\d{2}\s*[–-]?\s*", "", Path(it["rel"]).stem), "path": it["rel"], "project": (self.items.get(it.get("projekt")) or {}).get("name", "")}
        for p in [p for p, t in files.items() if re.search(r"\btranskript$", t["title"], re.I)]:          # the transcript beside its note is no second conversation
            base = re.sub(r"[\s–-]*transkript$", "", files[p]["title"], flags=re.I)
            if any(t["title"] == base and t["date"] == files[p]["date"] for q, t in files.items() if q != p):
                del files[p]
        plain = {key(x) for n in [o["name"]] + o["alias"] for x in re.findall(r"\w+", n)} | {"termin", "gespräch", "meeting"}
        words = lambda title: {key(x) for x in re.findall(r"\w{5,}", title)} - plain
        noted = [(t["date"], words(t["title"])) for t in files.values()]
        seen = set()
        for s in self.sections:
            if rel not in s["talk"] or not s["datum"] or s["datum"][:10] > self.today or (s["daily"], s["h"]) in seen:
                continue
            if any((self.find(m.group(1)) or {}).get("rel") in files for x in s["text"] for m in LINK_RE.finditer(x)):
                continue
            if any(d == s["datum"][:10] and w & words(s["talk"][rel] or s["h"]) for d, w in noted):
                continue
            seen.add((s["daily"], s["h"]))
            out.append({"date": s["datum"][:10], "title": _clean(s["talk"][rel] or s["h"]) or "Notiz", "path": s["daily"], "project": (self.items.get(s["projekt"]) or {}).get("name", ""), "daily": True})
        return sorted(list(files.values()) + out, key=lambda t: t["date"], reverse=True)

    def names_rx(self, rel):
        """Every name an organisation, its projects and its people are known by in the notes."""
        o = self.items[rel]
        mine = {rel, *o["personen"], *(p for p in o["projekte"] if self.items[p].get("kunde") == rel)}
        names = [n for n, r in self.words.items() if r in mine] + [self.items[p]["dir"] + "/" for p in mine if self.items[p]["typ"] == "projekt" and self.items[p]["dir"]]
        return re.compile(r"(?<!\w)(?:%s)" % "|".join(re.escape(n) + (r"(?!\w)" if not n.endswith("/") else "") for n in sorted(names, key=len, reverse=True))) if names else None

    def org_view(self, rel):
        o = self.items[rel]
        ppl = [self.person_row(p, rel) for p in o["personen"]]
        extra = {}
        for prj in o["projekte"]:
            p = self.items[prj]
            for pr in p["beteiligte"] + p["erwaehnt"]:
                if pr not in o["personen"]:
                    extra.setdefault(pr, set()).add(p["name"])
        body = re.sub(r"^#\s+.*$", "", o["body"], count=1, flags=re.M)
        body = re.sub(r"^> Diese Datei erzeugt Workplace.*$", "", body, flags=re.M).strip()   # Hinweis der Spiegel-Datei
        return dict(self.org_fields(rel), notiz=body[:200000], letzter=self.org_letzter(rel), **{
                "personen": sorted(ppl, key=lambda x: (x["letzter"] or "") , reverse=True),
                "extern": [dict(self.person_row(pr), via=sorted(v)) for pr, v in extra.items()],
                "projekte": [self.project_row(p) for p in o["projekte"]],
                "aufgaben": [t for t in self.tasks if not t["done"] and t["org"] == rel],
                "abschnitte": self.sections_about(rel)[:30],
                "gespraeche": self.talks_with(rel),
                "entscheidungen": [d for d in self.decisions if d["projekt"] in o["projekte"]]})

    ORG_FIELDS = ("art", "kurz", "region", "ort", "adresse", "website", "telefon", "email")
    KUNDE_ARTEN = ("kunde", "interessent")

    def org_fields(self, rel):
        o = self.items[rel]
        return dict({k: str(o["fm"].get(k) or "") for k in self.ORG_FIELDS}, rel=rel, name=o["name"], alias=o["alias"])

    def person_row(self, rel, bei=None):
        """Eine Person als Zeile. bei = Organisation, deren Seite gerade gezeigt wird: dann gilt die Funktion dort."""
        p = self.items[rel]
        f = str(p["fm"].get("funktion") or "")
        orgs = ([{"name": self.items[p["org"]]["name"], "funktion": f, "haupt": True}] if p.get("org") else []) + \
               [{"name": self.items[o]["name"], "funktion": x, "haupt": False} for o, x in p.get("weitere") or []]
        dort = next((x for o, x in p.get("weitere") or [] if o == bei), None) if bei else None
        o = self.items[p["org"]] if p.get("org") else None
        return {"rel": rel, "name": p["name"], "funktion": f if dort is None else dort,
                "org": o["name"] if o else "", "orgs": orgs, "region": str(o["fm"].get("region") or "") if o else "",
                "status": str(p["fm"].get("status") or "aktiv"), "email": str(p["fm"].get("email") or ""), "telefon": str(p["fm"].get("telefon") or ""), "letzter": p.get("letzter"),
                "projekte": [self.items[x]["name"] for x in p.get("projekte", [])], "alias": p["alias"]}

    def person_view(self, rel):
        """Kontaktkarte: Stammdaten aus der Personendatei, alles andere aus Verweisen auf diese Person."""
        p = self.items[rel]
        row = self.person_row(rel)
        names = {key(n) for n in [p["name"]] + p["alias"]}
        linked = lambda raw: any(self.find(m.group(1), "person") is p for m in LINK_RE.finditer(raw))
        tasks = [t for t in self.tasks if not t["done"] and (rel in t["people"] or linked(t["raw"]))]
        pn = lambda r: self.items[r]["name"] if r and r in self.items else ""
        body = re.sub(r"^#\s+.*$", "", p["body"], count=1, flags=re.M)
        body = re.sub(r"^> Diese Datei erzeugt Workplace.*$", "", body, flags=re.M).strip()   # Hinweis der Spiegel-Datei
        row.update(
            email=str(p["fm"].get("email") or ""), telefon=str(p["fm"].get("telefon") or ""),
            notiz=body[:200000],
            org_rel=p.get("org"),
            zusagen=[dict(t, projekt_name=pn(t["projekt"])) for t in tasks if t["zusage"]],
            aufgaben=[dict(t, projekt_name=pn(t["projekt"])) for t in tasks if not t["zusage"]],
            termine=sorted([{"rel": it["rel"], "name": it["name"], "datum": it["datum"], "projekt": pn(it.get("projekt"))}
                            for it in self.items.values() if it["typ"] == "termin" and rel in (it.get("personen") or [])] +
                           [{"rel": "", "nr": t["nr"], "name": t["name"], "datum": t["datum"], "projekt": pn(t["projekt"])} for t in self.kal if rel in t["personen"]],
                           key=lambda x: x["datum"], reverse=True),
            notizen=sorted(({"rel": it["rel"], "name": it["name"], "datum": it["datum"], "projekt": pn(it.get("projekt"))}
                            for it in self.items.values() if it["typ"] in ("notiz", "gespraech") and rel in (it.get("personen") or []) + self._listed(it)),
                           key=lambda x: x["datum"], reverse=True),
            abschnitte=[{"daily": s["daily"], "datum": s["datum"], "h": s["h"], "projekt": pn(s["projekt"]), "text": (" ".join(s["text"]) if isinstance(s["text"], list) else s["text"])[:600]}
                        for s in self.sections_about(rel) if rel in s["there"]][:20],
            projekte_info=[self.project_row(x) for x in p.get("projekte", [])],
            probleme=[i for i in self.issues if i["rel"] == rel or (i.get("target") and key(i["target"]) in names)])
        return row

    def project_row(self, rel):
        p = self.items[rel]
        nxt = sorted((self.items[t]["datum"], self.items[t]["name"]) for t in p["termine"] if self.items[t]["datum"][:10] >= self.today)
        nxt = sorted(nxt + [(t["datum"], t["name"]) for t in self.kal if t["projekt"] == rel and t["datum"][:10] >= self.today])
        return {"rel": rel, "name": p["name"], "phase": p["phase"], "kunde": self.items[p["kunde"]]["name"] if p.get("kunde") else "",
                "dir": p["dir"], "letzter": p.get("letzter"),
                "naechster": {"datum": nxt[0][0], "titel": nxt[0][1]} if nxt else None}

    def project_view(self, rel):
        p = self.items[rel]
        row = self.project_row(rel)
        row.update(beteiligte=[self.person_row(x) for x in p["beteiligte"]], erwaehnt=[self.person_row(x) for x in p["erwaehnt"]],
                   aufgaben=[t for t in self.tasks if t["projekt"] == rel and not t["done"] and not t["zusage"]],
                   zusagen=[t for t in self.tasks if t["projekt"] == rel and not t["done"] and t["zusage"]],
                   entscheidungen=[d for d in self.decisions if d["projekt"] == rel],
                   notizen=sorted([{"rel": n, "name": self.items[n]["name"], "datum": self.items[n]["datum"], "typ": self.items[n]["typ"]}
                                   for n in p["notizen"]], key=lambda x: x["datum"], reverse=True),
                   termine=sorted([{"rel": n, "name": self.items[n]["name"], "datum": self.items[n]["datum"]} for n in p["termine"]],
                                  key=lambda x: x["datum"]),
                   abschnitte=sorted([s for s in self.sections if s["projekt"] == rel], key=lambda s: s["datum"], reverse=True))
        return row

    def summary(self):
        cnt = {}
        for it in self.items.values():
            cnt[it["typ"] or "ohne typ"] = cnt.get(it["typ"] or "ohne typ", 0) + 1
        arts = {}
        for i in self.issues:
            arts[i["art"]] = arts.get(i["art"], 0) + 1
        return {"anzahl": cnt, "aufgaben": sum(1 for t in self.tasks if not t["done"]),
                "zusagen": sum(1 for t in self.tasks if not t["done"] and t["zusage"]), "probleme": arts}

    def org_letzter(self, rel):
        """Letzter Kontakt mit einer Organisation, die einzige Berechnung dafür: jüngster Daily-Abschnitt zu ihr, jüngster Kontakt mit einer ihrer Personen
        oder jüngster Eintrag in ihren Projekten. Nennt ein Eintrag nur Personen anderer Organisationen, zählt er nicht."""
        o = self.items[rel]
        return max((d for d in [self.items[x].get("letzter") for x in o["personen"]] + [o["eintrag"]] if d), default="")

    def orgs(self):
        return sorted((dict(self.org_fields(o["rel"]), personen=len(o["personen"]), projekte=len(o["projekte"]), letzter=self.org_letzter(o["rel"]), tags=(self.tags.get(str(o["fm"].get("id") or "")) or {}).get("set") or [])
                       for o in self.items.values() if o["typ"] == "organisation"),
                      key=lambda x: x["name"].casefold())

    def people(self):
        return sorted((self.person_row(p["rel"]) for p in self.items.values() if p["typ"] == "person"), key=lambda x: x["name"].casefold())


# ======================================================================= Helfer
def _m(rx, s):
    m = rx.search(s)
    return m.group(1) if m else None


def _clean(s):
    s = LINK_RE.sub(lambda m: m.group(2) or Path(m.group(1)).name, s)
    return re.sub(r"\s+", " ", s).strip()


_HEAD_RE = re.compile(r"^(#{1,6})\s+(.*)$")
_PROJ_RE = re.compile(r"^\s*(?:\*\*)?Projekt(?:\*\*)?\s*:\s*(?:\*\*)?\s*(\[\[[^\]]+\]\])")
_KONT_RE = re.compile(r"^\s*(?:\*\*)?Kontakt(?:\*\*)?\s*:\s*(\[\[[^\]]+\]\])")
_WHO_RE = re.compile(r"\b(an|von)\s+(\[\[[^\]]+\]\])")


@functools.lru_cache(maxsize=50000)
def _similar(a, b):
    a, b = key(a), key(b)
    if a == b or abs(len(a) - len(b)) > 2:
        return a == b
    # Levenshtein-Abstand höchstens 2 bei Namen ab 8 Zeichen
    if min(len(a), len(b)) < 8:
        return False
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1] <= 2


def _similar_pairs(names):
    """Alle Paare (a, b) ähnlicher Namen. Jeden mit jedem zu vergleichen dauert bei 1.500 Kontakten 20 Sekunden, und das nach
    jeder Änderung. Zwei Namen mit Abstand höchstens 2 werden gleich, wenn man in beiden höchstens zwei Zeichen weglässt:
    Nur was so zusammenfällt, wird genau verglichen."""
    same = {}
    for i, n in enumerate(names):
        k = key(n)
        short = {k}
        if len(k) >= 8:
            one = {k[:x] + k[x + 1:] for x in range(len(k))}
            short |= one | {s[:x] + s[x + 1:] for s in one for x in range(len(s))}
        for s in short:
            same.setdefault(s, []).append(i)
    pairs = {(a, b) for L in same.values() if len(L) > 1 for n, a in enumerate(L) for b in L[n + 1:]}
    return sorted(p for p in pairs if _similar(names[p[0]], names[p[1]]))


def load(root, today=None):
    return Index(root, today)


if __name__ == "__main__":
    import sys
    ix = Index(sys.argv[1])
    print(json.dumps(ix.summary(), ensure_ascii=False, indent=1))
    for i in ix.issues:
        print("-", i["art"], "|", i["text"], "|", i["rel"], i["line"] or "")
