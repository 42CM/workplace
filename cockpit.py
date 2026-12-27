#!/usr/bin/env python3
"""
Workplace, Datenteil: liest einen Obsidian-Vault.

Liest den Vault bei jedem Aufruf live. Schreibt nur in eng begrenzten Faellen
(Todo abhaken/verschieben, Brain Dump, neue Gespraechsnotiz) – mit Zeilenpruefung
und Sicherungskopie. Laeuft nur lokal auf http://127.0.0.1:<port>.

Benötigt nur Python 3.9+ (keine Zusatzpakete).
"""
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path

import certificates
import daten
import project_status
import topics

certificates.use_system()

APP_DIR = Path(__file__).resolve().parent                       # Programmcode
DATA_DIR = Path(os.environ.get("BRIEFING_DATA") or APP_DIR)     # Einstellungen, Daten, Sicherungen, Protokolle
CONFIG_PATH = DATA_DIR / "config.json"
ALIAS_PATH = DATA_DIR / "aliases.json"
WEB_DIR = APP_DIR / "web"
BACKUP_DIR = DATA_DIR / "backup"

# Ordner im Vault; abweichende Namen stehen in config.json unter "paths"
PATHS = {"cockpit": "00 Cockpit", "daily": "01 Daily Notes", "inbox": "02 Inbox", "projects": "03 Projekte"}
DEFAULT_PATHS = dict(PATHS)
# Workplace-Ordner ab 2.0 (eine Datei je Ding, siehe daten.py): feste Ordnernamen
WP_PATHS = {"cockpit": "System", "daily": "Tage", "inbox": "Inbox", "projects": "Projekte"}
WORKPLACE = False
EV_FILE = NEWS_FILE = NEWS_EXPORT = ""
NO_CLIENT_FOLDERS = ["eigene projekte", "intern", "privat"]    # erste Projektebene, die kein Kunde ist (Einstellungen)
SELF_NAMES = []                                                # eigener Name in Notizen (Einstellungen)


def apply_paths(cfg, base=None):
    """Ordnerpfade setzen. Erst ein neues Dict bauen, dann in einem Schritt übernehmen: parallel laufende Anfragen
    sehen so nie einen halb umgestellten Stand (früher kurz die Standardnamen, dann fehlten z. B. alle Daily Notes)."""
    global EV_FILE, NEWS_FILE, NEWS_EXPORT
    new = dict(base if base is not None else PATHS)
    for k, v in (cfg.get("paths") or {}).items():
        if k in new and str(v).strip():
            new[k] = str(v).strip().strip("/\\").replace("\\", "/")
    if new != PATHS:
        PATHS.update(new)
    EV_FILE = PATHS["cockpit"] + "/Veranstaltungen.md"
    NEWS_FILE = PATHS["cockpit"] + "/Quellen.md"
    NEWS_EXPORT = PATHS["cockpit"] + "/Nachrichten.md"


apply_paths({})

DEFAULT_CONFIG = {
    "vault_path": "",
    "vault_name": "",
    "port": 8765,
    "calendar_html_url": "",
    "calendar_folder_id": "",
    "calendar_file": "",
    "calendar_url": "",
    "calendar_stale_days": 3,
    "workday_start": 8,
    "workday_end": 18,
    "contact_overdue_days": 30,
    "daily_todo_days": 21,
    "self_names": [],
    "calendar_export": True,
}

MONTHS = ["januar", "februar", "märz", "april", "mai", "juni", "juli", "august",
          "september", "oktober", "november", "dezember"]


def wp_paths(root):
    """Ordner im Workplace-Modus: eigener Workplace-Ordner (System, Tage, Inbox, Projekte) oder ein bisheriger Vault
    mit nummerierten Ordnern (00 Cockpit, 01 Daily Notes, 02 Inbox, 03 Projekte), der eine Datenbank bekommen hat.
    Je Bereich gilt der Ordner, den es gibt; gibt es keinen, der neue Name."""
    root = Path(root)
    out = {}
    # Bisheriger Vault (es gibt „03 Projekte“, aber kein „Projekte“): alle Bereiche behalten ihre alten Namen.
    # Sonst landete „Cockpit“ in System/, nur weil dort die Datenbank liegt, und Kalender, Briefings, Zusagen fehlten.
    newp, oldp = root / WP_PATHS["projects"], root / DEFAULT_PATHS["projects"]
    # Ein leerer Ordner „Projekte“ (z. B. versehentlich angelegt) schaltet einen bisherigen Vault nicht um
    if oldp.is_dir() and (not newp.is_dir() or not any(newp.rglob("*.md"))):
        return dict(DEFAULT_PATHS)
    for k, new in WP_PATHS.items():
        old = DEFAULT_PATHS[k]
        out[k] = old if not (root / new).is_dir() and (root / old).is_dir() else new
    return out


def vault_layout():
    """True, wenn der Workplace in einem bisherigen Vault mit nummerierten Ordnern läuft."""
    return WORKPLACE and PATHS["projects"] != WP_PATHS["projects"]


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_PATH.exists():
        try:
            cfg.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig")))
        except Exception as e:
            print("config.json konnte nicht gelesen werden:", e)
    global WORKPLACE
    wp = bool(cfg.get("vault_path")) and daten.is_workplace(cfg["vault_path"])
    apply_paths({"paths": wp_paths(cfg["vault_path"])} if wp else cfg, base=DEFAULT_PATHS)
    daten.PROJ, daten.DAILY = PATHS["projects"], PATHS["daily"]
    WORKPLACE = wp
    SELF_NAMES[:] = [n for n in cfg.get("self_names", []) if str(n).strip()]
    ncf = (cfg.get("app") or {}).get("no_client_folders")
    if isinstance(ncf, list):
        NO_CLIENT_FOLDERS[:] = [str(x).lower() for x in ncf]
    if not cfg.get("calendar_file"):
        cfg["calendar_file"] = PATHS["cockpit"] + "/calendar.ics"
    cfg["beispiel"] = wp and (Path(cfg["vault_path"]) / "System" / "beispiel.json").is_file()
    if cfg["beispiel"]:      # Beispiel mit erfundenen Daten (beispiel.py): nie den eigenen Kalender hineinmischen
        cfg.update(calendar_url="", calendar_html_url="", calendar_folder_id="", calendar_file="System/calendar.ics")
    if not cfg.get("vault_name"):
        cfg["vault_name"] = Path(cfg["vault_path"]).name if cfg.get("vault_path") else ""
    return cfg


def load_optional():
    try:
        j = json.loads(ALIAS_PATH.read_text(encoding="utf-8-sig"))
        return [x.lower() for x in j.get("optionale_termine", []) if x.strip()]
    except Exception:
        return []


def load_aliases():
    try:
        j = json.loads(ALIAS_PATH.read_text(encoding="utf-8-sig"))
        return j.get("zuordnung", []), set(t.lower() for t in j.get("themen_ausblenden", []))
    except Exception:
        return [], {"daily"}


# ======================================================================= Helfer
_read_cache = {}


def read(p: Path) -> str:
    """Datei lesen, mit Zwischenspeicher je Aenderungszeit (schnell bei grossen Vaults)."""
    try:
        st = p.stat()
        key = str(p)
        hit = _read_cache.get(key)
        if hit and hit[0] == (st.st_mtime_ns, st.st_size):
            return hit[1]
        raw = p.read_bytes()
        try:
            txt = raw.decode("utf-8")
        except UnicodeDecodeError:     # ältere Windows-Dateien: Umlaute nicht stillschweigend verlieren
            txt = raw.decode("cp1252", errors="replace")
        txt = txt.lstrip("\ufeff")
        if abs(time.time() - st.st_mtime) > 0.1:      # gerade erst geschrieben: eine zweite Änderung im selben Augenblick wäre nicht erkennbar
            _read_cache[key] = ((st.st_mtime_ns, st.st_size), txt)
        return txt
    except Exception:
        return ""


FM_RE = re.compile(r"^---\s*\n(.*?)\n---\s*(?:\n|$)", re.S)


def _fm_wert(s):
    """Wert aus dem Kopf einer Notiz. In doppelten Anführungszeichen stehen \\" und \\\\ für die Zeichen selbst:
    auflösen, sonst wächst der Text bei jedem Speichern um Rückstriche."""
    s = s.strip()
    if len(s) > 1 and s[0] == s[-1] == '"':
        try:
            return str(json.loads(s))
        except ValueError:
            return s[1:-1]
    if len(s) > 1 and s[0] == s[-1] == "'":
        return s[1:-1].replace("''", "'")
    return s.strip("'\"")


def _fm_liste(val):
    try:
        L = json.loads(val)
        if isinstance(L, list) and all(isinstance(x, str) for x in L):
            return [str(x) for x in L if str(x).strip()]
    except ValueError:
        pass
    return [v.strip().strip("'\"") for v in val[1:-1].split(",") if v.strip()]


def frontmatter(text):
    m = FM_RE.match(text)
    if not m:
        return {}, text
    fm, key = {}, None
    for line in m.group(1).splitlines():
        km = re.match(r"^([A-Za-zÄÖÜäöüß_][\wÄÖÜäöüß-]*):\s*(.*)$", line)
        if km:
            key, val = km.group(1), km.group(2).strip()
            if val.startswith("[") and val.endswith("]"):
                fm[key] = _fm_liste(val)
            elif val == "":
                fm[key] = []
            else:
                fm[key] = _fm_wert(val)
        elif key and re.match(r"^\s*-\s+", line) and isinstance(fm.get(key), list):   # YAML erlaubt Listen ohne Einrückung
            fm[key].append(_fm_wert(re.sub(r"^\s*-\s+", "", line)))
    return fm, text[m.end():]


# Schlagwörter, die etwas steuern oder nur die Art der Notiz nennen, sind keine Themen
CONTROL_TAGS = {"daily", "archiv", "meeting", "todo", "task", "notiz", "projekt", "gespraech", "gespräch", "zusage", "hold"}
_NO_TAGS = re.compile(r"^\s*(```|~~~).*?(?:^\s*\1|\Z)|`[^`\n]*`|<!--.*?-->|\[\[.*?\]\]|\]\([^)\n]*\)|\b(?:https?|webcal|mailto|obsidian):\S+|^\s{0,3}#{1,6}\s.*?$", re.M | re.S)
_TEXT_TAG = re.compile(r"(?:^|(?<=[\s(,;„\"]))#([A-Za-zÄÖÜäöüß][\wÄÖÜäöüß/-]{1,40})")


def text_tags(body):
    """Schlagwörter mit Raute aus dem Fließtext, je Schreibweise einmal. Überschriften, Code, Links und steuernde Schlagwörter zählen nicht."""
    found = {}
    for t in _TEXT_TAG.findall(_NO_TAGS.sub(" ", body)) if "#" in body else []:
        t = t.rstrip("-/_")
        if t.lower() not in CONTROL_TAGS and not t.lower().startswith("status/"):
            found.setdefault(t.lower(), t)
    return list(found.values())


def fm_offset(text):
    m = FM_RE.match(text)
    return m.group(0).count("\n") if m else 0


def as_list(v):
    if v is None:
        return []
    if isinstance(v, list):
        return [x for x in v if x]
    return [v] if v else []


WIKI_RE = re.compile(r"\[\[([^\]|#]+)(?:#[^\]|]*)?(?:\\?\|([^\]]+))?\]\]")
MARK_RE = re.compile(r"\s*(?:⏳|📅|✅|❌|🛫|➕)\s*\d{4}-\d{2}-\d{2}|\s*(?<!\S)#hold\b|\s*🆔\s*[A-Za-z0-9_-]+")
TID_RE = re.compile(r"🆔\s*([A-Za-z0-9_-]+)")


def new_tid():
    """Feste Kennung einer Aufgabe, steht am Zeilenende als „🆔 t7k2m“ (Format des Obsidian-Tasks-Plugins)."""
    import secrets
    return "t" + "".join(secrets.choice("abcdefghijkmnpqrstuvwxyz23456789") for _ in range(5))


def clean_md(s):
    s = WIKI_RE.sub(lambda m: m.group(2) or Path(m.group(1)).name, s)
    s = re.sub(r"\*\*(.+?)\*\*", r"\1", s)
    s = re.sub(r"`([^`]+)`", r"\1", s)
    return s.strip()


def h1(body, fallback):
    m = re.search(r"^#\s+(.+)$", body, re.M)
    return clean_md(m.group(1)) if m else fallback


def mdate(p):
    return dt.datetime.fromtimestamp(p.stat().st_mtime)


DATE_IN_NAME = re.compile(r"(\d{4}-\d{2}-\d{2})")


def week_end(d):
    return d + dt.timedelta(days=6 - d.weekday())


def plan_week_end(d):
    """Ende der Planungswoche: am Wochenende ist 'diese Woche' die kommende Woche."""
    return week_end(d) + (dt.timedelta(days=7) if d.weekday() >= 5 else dt.timedelta())


# ======================================================================= Todos
TASK_RE = re.compile(r"^(\s*[-*]\s+\[)( |x|X|-)(\]\s+)(.*)$")
REF_WORDS = re.compile(r"(stand|vom|seit|aus|versendet|gesendet|erhalten|protokoll)\s*\(?\s*$", re.I)


def date_hint(text, today):
    """Spaeteste Terminangabe im Todo-Text (dd.mm.[yyyy], KW nn, Ende <Monat>). Bezugsdaten werden ignoriert."""
    found = []
    for m in re.finditer(r"(\d{1,2})\.(\d{1,2})\.(\d{4}|\d{2}(?!\d))?", text):
        if REF_WORDS.search(text[max(0, m.start() - 14):m.start()]):
            continue
        d_, mo, y = int(m.group(1)), int(m.group(2)), m.group(3)
        if not (1 <= d_ <= 31 and 1 <= mo <= 12):
            continue
        yr = int(y) + (2000 if y and len(y) == 2 else 0) if y else today.year
        try:
            d = dt.date(yr, mo, d_)
        except ValueError:
            continue
        if not y:
            d = _nearest_year(lambda yy: dt.date(yy, mo, d_), today)
            if d is None:
                continue
        found.append(d)
    for m in re.finditer(r"\bKW\s?(\d{1,2})\b", text):
        kw = int(m.group(1))
        d = _nearest_year(lambda yy: dt.date.fromisocalendar(yy, kw, 5), today)
        if d:
            found.append(d)
    for m in re.finditer(r"\bEnde\s+(" + "|".join(MONTHS) + r")\b", text, re.I):
        mo = MONTHS.index(m.group(1).lower()) + 1
        d = _nearest_year(lambda yy: dt.date(yy + (mo == 12), mo % 12 + 1, 1) - dt.timedelta(days=1), today)
        if d:
            found.append(d)
    return max(found) if found else None


def _nearest_year(make, today):
    """Angabe ohne Jahr (15.01., KW 2, Ende Januar) dem Jahr zuordnen, das am besten passt:
    bis 200 Tage voraus oder bis 165 Tage zurück. Im Dezember wird „15.01.“ so zum Januar des Folgejahres."""
    best = None
    for yy in (today.year - 1, today.year, today.year + 1):
        try:
            d = make(yy)
        except ValueError:
            continue
        if today - dt.timedelta(days=165) <= d <= today + dt.timedelta(days=200):
            if best is None or abs((d - today).days) < abs((best - today).days):
                best = d
    return best


def owed_to_me(raw):
    """Zusage eines anderen („#zusage von …“). Sie ist keine eigene Aufgabe."""
    return bool(re.search(r"(?<!\S)#zusage\b", raw or "")) and not re.search(r"\ban\s+\[\[", raw)


def todo_in_project(t, p):
    """Gehört die Aufgabe zu diesem Projekt? Bei Projektordnern über den Pfad, damit gleich benannte
    Projekte verschiedener Kunden (z. B. zweimal „Website“) nicht vermischt werden."""
    path = t.get("project_path") or t.get("path") or ""        # project_path: Daily Note, Abschnitt eines Projekts
    if p.get("is_dir") and p.get("dir"):
        return path.startswith(p["dir"].rstrip("/") + "/")
    return t.get("project") == p["name"] and path == p.get("path")


def open_tasks(todos, p):
    """Offene Aufgaben eines Projekts aus Projektnotiz, Gesprächen und Daily Notes. Eigene Zusagen zählen mit, Zusagen anderer nicht.
    Jede Seite, die eine Zahl offener Aufgaben zu einem Projekt zeigt, benutzt diese Funktion."""
    return [t for t in todos if todo_in_project(t, p) and not owed_to_me(t.get("raw"))]


def parse_todos(text, rel, project, source, today, include_unmarked=True):
    body_off = fm_offset(text)
    _, body = frontmatter(text)
    out, done, fence, seen_raw = [], 0, False, {}
    for i, line in enumerate(body.split("\n")):
        line = line[:-1] if line.endswith("\r") else line
        if line.strip().startswith(("```", "~~~")):
            fence = not fence
            continue
        if fence:
            continue
        m = TASK_RE.match(line)
        if not m:
            continue
        if m.group(2) != " ":
            done += 1
            continue
        raw = line
        content = m.group(4)
        sched = re.search(r"⏳\s*(\d{4}-\d{2}-\d{2})", content)
        due = re.search(r"📅\s*(\d{4}-\d{2}-\d{2})", content)
        hold = bool(re.search(r"(?<!\S)#hold\b", content))
        if re.search(r"(?<!\S)#archiv\b", content):   # vom Cockpit beiseitegelegt (nicht gelöscht), nicht mehr anzeigen
            continue
        txt = clean_md(MARK_RE.sub("", content))
        if not txt:
            continue
        if not include_unmarked and not (sched or hold or due):
            continue
        sched_d = dt.date.fromisoformat(valid_iso(sched.group(1))) if sched and valid_iso(sched.group(1)) else None
        due_d = dt.date.fromisoformat(valid_iso(due.group(1))) if due and valid_iso(due.group(1)) else None
        hint = None if (sched or due) else date_hint(txt, today)
        stale = bool(hint and hint < today - dt.timedelta(days=1))
        ref = sched_d or due_d
        if hold:
            col = "hold"
        elif ref:
            col = "today" if ref <= today else "week" if ref <= plan_week_end(today) else \
                "next" if ref <= plan_week_end(today) + dt.timedelta(days=7) else "later"
        elif stale:
            col = "cleanup"
        else:
            col = "inbox"
        seen_raw[raw] = seen_raw.get(raw, 0) + 1     # gleiche Zeilen in einer Notiz brauchen verschiedene IDs
        key = rel + "\n" + raw + ("" if seen_raw[raw] == 1 else "\n#%d" % seen_raw[raw])
        out.append({
            "id": hashlib.sha1(key.encode("utf-8")).hexdigest()[:12],
            "text": txt, "raw": raw, "path": rel, "line": i + 1 + body_off, "tid": (TID_RE.search(content) or [None, None])[1],
            "project": project, "source": source,
            "sched": sched_d.isoformat() if sched_d else None,
            "due": due_d.isoformat() if due_d else None,
            "hint": hint.isoformat() if hint else None,
            "hold": hold, "stale": stale, "col": col,
        })
    return out, done


# ======================================================================= Projekte
_pfiles = {}
PRUNE = {"App-Paket", "node_modules", ".git", "_Archiv", ".venv", "venv", "dist", "build", "__pycache__", ".obsidian"}


def project_files(folder: Path):
    """Dateien eines Projektordners (fuer Aenderungsdatum und Folien): ohne Archiv- und Code-Ordner, 10 Min. zwischengespeichert."""
    key = str(folder)
    hit = _pfiles.get(key)
    if hit and time.time() - hit[0] < 600:
        return hit[1]
    out = []
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames[:] = [d for d in dirnames if d not in PRUNE and not d.startswith(".")]
        depth = len(Path(dirpath).relative_to(folder).parts)
        if depth >= 4:
            dirnames[:] = []
        for fn in filenames:
            if fn.startswith(".") or len(out) > 2000:
                continue
            f = Path(dirpath) / fn
            try:
                out.append((f, f.stat().st_mtime))
            except OSError:
                pass
    _pfiles[key] = (time.time(), out)
    return out


def main_note(folder: Path):
    """Hauptnotiz eines Projektordners: „! Name.md“, sonst eine Ordnernotiz „<Ordner>.md“, „index.md“ oder „README.md“."""
    mds = [f for f in folder.glob("*.md")]
    hit = next((f for f in mds if f.name.startswith("! ")), None)
    if hit:
        return hit
    for n in (folder.name + ".md", "_" + folder.name + ".md", "index.md", "Index.md", "README.md"):
        f = folder / n
        if f.is_file():
            return f
    # Ordner umbenannt, die Notiz heißt noch wie vorher: die einzige Notiz, die sich im Kopf als Projekt ausweist
    hit = [f for f in mds if str(frontmatter(read(f))[0].get("typ") or "") == "projekt"]
    return hit[0] if len(hit) == 1 else None


# Meine Rolle im Projekt: steht als „meine_rolle“ im Projektkopf und entscheidet, wie viel work/place dort erinnert
ROLLEN = {"leitung": "Projektleitung", "mitarbeit": "Mitarbeit", "experte": "Expertise auf Abruf"}


def projekt_rolle(fm):
    v = str((fm or {}).get("meine_rolle") or "").strip().lower()
    return next((k for k, t in ROLLEN.items() if v in (k, t.lower())), "")


def load_projects(vault: Path, today):
    root = vault / PATHS["projects"]
    projects = []
    if not root.exists():
        return projects
    # Ablage seit 11/2026: 03 Projekte/<Kunde>/<Projekt>/! Projekt.md (zwei Ebenen); alte flache Ablage geht weiter
    entries = []
    SKIP = ("Dokumente", "Gespräche", "Artefakte", "_Archiv", "Gemeinsam")
    for top in sorted(root.iterdir(), key=lambda p: p.name.lower()):
        if top.name.startswith(".") or top.name in SKIP:
            continue
        if top.is_file():
            if top.suffix == ".md":
                entries.append((top, None))
            continue
        if any(f.name.startswith("! ") for f in top.glob("*.md")):
            entries.append((top, None))                      # Projektordner direkt auf Ebene 1
            continue
        subs = [sub for sub in sorted(top.iterdir(), key=lambda p: p.name.lower())
                if sub.is_dir() and not sub.name.startswith(".") and sub.name not in SKIP and main_note(sub)]
        if subs:
            entries += [(sub, top.name) for sub in subs]     # Ebene 1 Kunde, Ebene 2 Projekt
        elif main_note(top):
            entries.append((top, None))                      # Ordnernotiz statt „! “-Notiz
    records = daten.project_records(vault) if WORKPLACE else {}
    for entry, kunde in entries:
        try:
            if entry.is_dir():
                direct = list(entry.glob("*.md"))
                main = main_note(entry) or (direct[0] if direct else None)
                if main is None:
                    continue
                all_files = project_files(entry)
                talks = sorted((entry / "Gespräche").glob("*.md")) if (entry / "Gespräche").is_dir() else []
                todo_files = [main] + talks
                name, is_dir = entry.name, True
            else:
                main, all_files, talks, todo_files, name, is_dir = entry, [entry], [], [entry], entry.stem, False
            text = read(main)
            fm, body = frontmatter(text)
            if WORKPLACE and fm.get("id") and str(fm.get("projektname") or "").strip():     # in der Datenbank umbenannt, Ordner heißt noch wie vorher
                name = str(fm["projektname"]).strip()
            rec = records.get(str(fm.get("id") or ""))      # mit Datenbank gelten Name, Status, Kunde und Beteiligte von dort
            name = rec["name"] if rec else name
            tags = as_list(fm.get("tags"))
            status = rec["status"] if rec else str(fm.get("phase") or fm.get("status") or "–").strip() or "–"
            if WORKPLACE and not rec and project_status.read(status) != (None, None):
                status = project_status.label({"phase": status})
            group = {"done": "done", "paused": "paused"}.get(project_status.group(status)) or ("occasional" if "gelegentlich" in tags else "active")
            todos, done = [], 0
            for f in todo_files:
                o, d = parse_todos(read(f), f.relative_to(vault).as_posix(), name,
                                   "Hauptnotiz" if f == main else "Gespräch " + f.stem[:10], today)
                todos += o
                done += d
            last_talk = None
            for f in talks:
                m = DATE_IN_NAME.match(f.name)
                if m and (last_talk is None or m.group(1) > last_talk["date"] or
                          (m.group(1) == last_talk["date"] and "Transkript" in last_talk["title"])):
                    last_talk = {"date": m.group(1), "title": f.stem, "path": f.relative_to(vault).as_posix()}
            if not is_dir:
                all_files = [(main, main.stat().st_mtime)]
            slides = [p for p, _ in all_files if p.suffix.lower() in (".pptx", ".key") or
                      (p.suffix == ".md" and re.search(r"folie|gliederung|präsentation|praesentation", p.name, re.I))]
            slides.sort(key=lambda p: p.stat().st_mtime, reverse=True)
            projects.append({
                "name": name, "title": h1(body, name), "path": main.relative_to(vault).as_posix(),
                # im Workplace gilt der Kunde aus dem Projektkopf (Datenbank), nicht der Ordnername („Musterstadt (Stadt)“)
                "kunde": (rec["kunde"] if rec else daten.link_target(str(fm.get("kunde"))) if WORKPLACE and fm.get("kunde") else kunde) or kunde,
                "ordner": kunde, "dir": (entry if is_dir else entry.parent).relative_to(vault).as_posix(),
                "status": status, "phase": rec["phase"] if rec else status, "paused": group == "paused", "group": group, "is_dir": is_dir,
                "label": next((x for x in ("intern", "privat") if str(fm.get("kennzeichen") or "").strip().lower() == x), ""),
                "rolle": projekt_rolle(fm),
                "tags": [t for t in tags if t != "projekt"],
                "kontakte": list(rec["beteiligte"]) if rec else [daten.link_target(x) for x in as_list(fm.get("beteiligte"))] if WORKPLACE else as_list(fm.get("kontakte")),
                "todos": todos, "done": done, "last_talk": last_talk, "talks": len(talks),
                "mtime": dt.datetime.fromtimestamp(max((m for _, m in all_files), default=main.stat().st_mtime)).date().isoformat(),
                "slides": [{"name": p.name, "path": p.relative_to(vault).as_posix(),
                            "mtime": mdate(p).date().isoformat()} for p in slides[:5]],
            })
        except OSError:          # Ordner während des Lesens verschoben oder gelöscht
            continue
    return projects


# ======================================================================= Daily Notes
def load_daily(vault: Path, today, cfg):
    root = vault / PATHS["daily"]
    days = []
    cut = (today - dt.timedelta(days=cfg["daily_todo_days"])).isoformat()
    if not root.exists():
        return days
    for f in root.rglob("*.md"):
        m = re.fullmatch(r"(\d{4}-\d{2}-\d{2})", f.stem)
        if not m or not valid_iso(m.group(1)):
            continue
        rel = f.relative_to(vault).as_posix()
        text = read(f)
        fm, body = frontmatter(text)
        tags = as_list(fm.get("tags"))
        todos, _ = parse_todos(text, rel, "Daily " + m.group(1)[8:10] + "." + m.group(1)[5:7] + ".",
                               "Daily Note", today)
        alt = []
        if m.group(1) < cut:      # ältere Tage: ohne Datum, „Wartet“ oder Projekt nicht auf dem Board, aber gezählt
            sichtbar = [t for t in todos if t["sched"] or t["due"] or t["hold"]]
            alt = [t for t in todos if t not in sichtbar]
            todos = sichtbar
        links = set(re.findall(r"\[\[(" + re.escape(PATHS["projects"]) + r"/[^\]|#]+)", body))
        days.append({
            "date": m.group(1), "title": h1(body, f.stem), "path": rel,
            "tags": [t for t in tags if t != "daily"] + [t for t in text_tags(body) if t.lower() not in {x.lower() for x in tags}],
            "kontakte": as_list(fm.get("kontakte")),
            "vortrag": "vortrag" in tags,
            "veranstaltung": fm.get("veranstaltung", "") if isinstance(fm.get("veranstaltung"), str) else "",
            "ort": fm.get("ort", "") if isinstance(fm.get("ort"), str) else "",
            "projects": sorted(links), "todos": todos, "alt": alt, "_body": body,
        })
    days.sort(key=lambda x: x["date"])
    return days


# ======================================================================= Kontakte
def aktueller_name(name, typ, ix=None):
    """Alter Name (weitere Schreibweise in der Datenbank) wird zum heutigen; Unbekanntes bleibt, wie es ist."""
    ix = ix or (LAST.get("ix") if WORKPLACE else None)
    hit = ix.find(str(name), typ) if ix and str(name).strip() else None
    return hit["name"] if hit else str(name).strip()


def ordner_kunde(folder):
    """Kundenordner unter „Projekte“: Name der Organisation, wie er heute in der Datenbank steht (der Ordner behält seinen alten Namen)."""
    if not WORKPLACE or not folder:
        return folder
    p = next((p for p in LAST.get("projects") or [] if p.get("ordner") == folder and p.get("kunde")), None)
    return aktueller_name(p["kunde"] if p and p["kunde"] != folder else folder, "organisation")


def load_contacts(vault: Path, days, projects, self_names=(), ix=None):
    people = {}
    me = {n.lower() for n in self_names}
    days = [dict(d, kontakte=list(dict.fromkeys(aktueller_name(k, "person", ix) for k in d["kontakte"]))) for d in days] if ix else days
    projects = [dict(p, kontakte=list(dict.fromkeys(aktueller_name(k, "person", ix) for k in p["kontakte"]))) for p in projects] if ix else projects

    def add(name, date, title, path, kind, project=None):
        name = aktueller_name(name, "person", ix) if ix else name.strip()
        if not name or name.lower() in me:
            return
        p = people.setdefault(name, {"name": name, "entries": [], "projects": {}, "solid": set()})
        p["entries"].append({"date": date, "title": title, "path": path, "kind": kind})
        if project:
            p["projects"][project] = p["projects"].get(project, 0) + 1
            p["solid"].add(project)

    for d in days:
        for k in d["kontakte"]:
            add(k, d["date"], d["title"], d["path"], "Daily")
            if k.strip().lower() in me:
                continue
            for pr in d["projects"]:
                people[k.strip()]["projects"][pr] = people[k.strip()]["projects"].get(pr, 0) + 1
    for proj in projects:
        for k in proj["kontakte"]:
            if not k.strip() or k.strip().lower() in me:
                continue
            p = people.setdefault(k.strip(), {"name": k.strip(), "entries": [], "projects": {}, "solid": set()})
            p["projects"][proj["name"]] = p["projects"].get(proj["name"], 0) + 2
            p["solid"].add(proj["name"])
        g = vault / proj.get("dir", PATHS["projects"] + "/" + proj["name"]) / "Gespräche"
        if g.is_dir():
            for f in g.glob("*.md"):
                fm, body = frontmatter(read(f))
                m = DATE_IN_NAME.match(f.name)
                date = valid_iso(m.group(1) if m else str(fm.get("date") or "")) \
                    or dt.date.fromtimestamp(f.stat().st_mtime).isoformat()
                for k in [daten.link_target(x) for x in as_list(fm.get("personen"))] if WORKPLACE else as_list(fm.get("kontakte")):
                    add(k, date, h1(body, f.stem), f.relative_to(vault).as_posix(), "Gespräch", proj["name"])
    out = []
    for p in people.values():
        seen, entries = set(), []
        for e in sorted(p["entries"], key=lambda e: e["date"], reverse=True):
            if e["path"] not in seen:
                seen.add(e["path"])
                entries.append(e)
        projs = sorted(p["projects"].items(), key=lambda x: -x[1])
        out.append({"name": p["name"], "count": len(entries), "last": entries[0]["date"] if entries else None,
                    "projects": [x[0] for x in projs], "solid_projects": sorted(p.get("solid", ())), "entries": entries[:40]})
    out.sort(key=lambda p: (p["last"] or ""), reverse=True)
    # eindeutige Nachnamen fuer die Erkennung in Terminen und Todos
    last_names = {}
    for p in out:
        parts = p["name"].replace("(", " ").split()
        if len(parts) >= 2 and len(parts[-1]) >= 4 and parts[-1][0].isupper():
            last_names.setdefault(parts[-1], []).append(p["name"])
    for p in out:
        parts = p["name"].split()
        p["keys"] = [p["name"]]
        if len(parts) >= 2 and len(last_names.get(parts[-1], [])) == 1:
            p["keys"].append(parts[-1])
    return out


def mentions(text, keys):
    t = text.lower()
    for k in keys:
        if re.search(r"(?<![\wäöüß])" + re.escape(k.lower()) + r"(?![\wäöüß])", t):
            return True
    return False


# ======================================================================= Kalender
_pub_cache = {"t": 0, "key": None, "events": None, "err": None}
CAL_CACHE = DATA_DIR / "data" / "calendar_cache.json"   # letzter erfolgreicher Outlook-Abruf


def fetch_published_calendar(cfg, win_start, win_end):
    html_url = cfg.get("calendar_html_url", "").strip()
    folder = cfg.get("calendar_folder_id", "").strip()
    if not html_url or not folder:
        return None, None
    key = (html_url, win_start.date(), win_end.date())
    ttl = 600 if _pub_cache["events"] is not None else 90   # Fehler nur kurz merken, dann neu versuchen
    if _pub_cache["key"] == key and time.time() - _pub_cache["t"] < ttl:
        return _pub_cache["events"], _pub_cache["err"]
    m = re.match(r"(https://[^/]+)/owa/calendar/([^/]+)/([^/]+)/calendar\.html", html_url)
    if not m:
        return None, "calendar_html_url hat ein unerwartetes Format"
    endpoint = "%s/owa/published/%s/%s/service.svc?action=FindItem&app=PublishedCalendar" % m.groups()
    req_body = {
        "__type": "FindItemJsonRequest:#Exchange",
        "Header": {"__type": "JsonRequestHeaders:#Exchange", "RequestServerVersion": "V2018_01_08",
                   "TimeZoneContext": {"__type": "TimeZoneContext:#Exchange",
                                       "TimeZoneDefinition": {"__type": "TimeZoneDefinitionType:#Exchange",
                                                              "Id": "W. Europe Standard Time"}}},
        "Body": {"__type": "FindItemRequest:#Exchange",
                 "ParentFolderIds": [{"__type": "FolderId:#Exchange", "Id": folder}],
                 "ItemShape": {"__type": "ItemResponseShape:#Exchange", "BaseShape": "IdOnly",
                               "AdditionalProperties": [{"__type": "PropertyUri:#Exchange", "FieldURI": "item:Categories"}]},
                 "Traversal": "Shallow",
                 "Paging": {"__type": "CalendarPageView:#Exchange",
                            "StartDate": win_start.strftime("%Y-%m-%dT00:00:00.000"),
                            "EndDate": win_end.strftime("%Y-%m-%dT23:59:59.999")}}}
    from urllib.parse import quote
    if _pub_cache.get("nocats"):   # Outlook hat die Kategorien-Abfrage einmal abgelehnt: ohne fragen
        req_body["Body"]["ItemShape"].pop("AdditionalProperties", None)

    def mkreq():
        return urllib.request.Request(endpoint, data=b"", method="POST", headers={
            "action": "FindItem", "content-type": "application/json; charset=utf-8",
            "x-owa-urlpostdata": quote(json.dumps(req_body, separators=(",", ":"))),
            "x-req-source": "PublishedCalendar", "User-Agent": "Mozilla/5.0 Workplace"})
    try:
        for attempt in (1, 2, 3):   # Outlook antwortet gelegentlich mit Zeitueberschreitung oder 5xx: neu versuchen
            try:
                with urllib.request.urlopen(mkreq(), timeout=25) as r:
                    j = json.loads(r.read().decode("utf-8"))
                if "AdditionalProperties" in req_body["Body"]["ItemShape"] and \
                        j["Body"]["ResponseMessages"]["Items"][0].get("ResponseClass") == "Error":
                    raise ValueError("Kategorien abgelehnt")
                break
            except Exception:
                if "AdditionalProperties" in req_body["Body"]["ItemShape"]:
                    req_body["Body"]["ItemShape"].pop("AdditionalProperties")
                    _pub_cache["nocats"] = True
                    continue
                if attempt == 3:
                    raise
                time.sleep(2)
        items = j["Body"]["ResponseMessages"]["Items"][0]["RootFolder"]["Items"]
        events = []
        for it in items:
            s = dt.datetime.fromisoformat(it["Start"][:19])
            e = dt.datetime.fromisoformat(it["End"][:19])
            title = it.get("Subject") or "(ohne Titel)"
            allday = s.time() == dt.time() and e.time() == dt.time() and e - s >= dt.timedelta(days=1)
            base = {"allday": allday, "title": title,
                    "loc": ((it.get("Location") or {}).get("DisplayName") or "").strip(),
                    "recurring": it.get("CalendarItemType") in ("Occurrence", "Exception"),
                    "busy": (it.get("FreeBusyType") or "").upper(),
                    "private": it.get("Sensitivity") == "Private",
                    "follow": title.startswith("Sie folgen"),
                    "cats": [str(x) for x in (it.get("Categories") or []) if x][:6]}
            iid = (it.get("ItemId") or {}).get("Id") if isinstance(it.get("ItemId"), dict) else None
            if iid:         # feste Kennung des Termins, bleibt beim Verschieben gleich
                base["kid"] = "o:" + str(iid)
            if allday:
                d = s
                while d < e:
                    if win_start <= d <= win_end:
                        events.append(dict(base, start=d.isoformat(timespec="minutes"),
                                           end=(d + dt.timedelta(days=1)).isoformat(timespec="minutes")))
                    d += dt.timedelta(days=1)
            else:
                events.append(dict(base, start=s.isoformat(timespec="minutes"), end=e.isoformat(timespec="minutes")))
        events.sort(key=lambda x: (x["start"], not x["allday"]))
        _pub_cache.update(t=time.time(), key=key, events=events, err=None)
        try:
            CAL_CACHE.parent.mkdir(exist_ok=True)
            CAL_CACHE.write_text(json.dumps({"saved": dt.datetime.now().isoformat(timespec="minutes"), "events": events},
                                            ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass
    except Exception as ex:
        msg = str(getattr(ex, "reason", "") or ex)
        _pub_cache.update(t=time.time(), key=key, events=None, err=msg[:160])
    return _pub_cache["events"], _pub_cache["err"]


def last_sunday(year, month):
    d = dt.date(year, month + 1, 1) - dt.timedelta(days=1) if month < 12 else dt.date(year, 12, 31)
    return d - dt.timedelta(days=(d.weekday() + 1) % 7)


def utc_to_berlin(t):
    start = dt.datetime.combine(last_sunday(t.year, 3), dt.time(1))
    end = dt.datetime.combine(last_sunday(t.year, 10), dt.time(1))
    return t + dt.timedelta(hours=2 if start <= t < end else 1)


def parse_dt(value, params):
    value = value.strip()
    if re.fullmatch(r"\d{8}", value) or ("VALUE=DATE" in params and "DATE-TIME" not in params):
        return dt.datetime.strptime(value[:8], "%Y%m%d"), True
    m = re.fullmatch(r"(\d{8}T\d{6})(Z?)", value)
    if not m:
        return None, False
    t = dt.datetime.strptime(m.group(1), "%Y%m%dT%H%M%S")
    tz = re.search(r"TZID=([^;:]+)", params)
    tzn = tz.group(1).strip('"') if tz else ""
    if m.group(2) == "Z" or tzn in ("UTC", "GMT Standard Time", "Greenwich Standard Time", "Etc/UTC"):
        t = utc_to_berlin(t)
    elif "/" in tzn and tzn not in ("Europe/Berlin", "Europe/Vienna", "Europe/Zurich", "Europe/Amsterdam",
                                     "Europe/Brussels", "Europe/Paris", "Europe/Rome", "Europe/Madrid"):
        try:   # andere Zeitzone (z. B. Einladung aus New York): in Berliner Zeit umrechnen
            from zoneinfo import ZoneInfo
            t = t.replace(tzinfo=ZoneInfo(tzn)).astimezone(ZoneInfo("Europe/Berlin")).replace(tzinfo=None)
        except Exception:
            pass      # ohne Zeitzonendaten (tzdata) bleibt es bei der bisherigen Annahme
    return t, False


def parse_duration(v):
    """ICS-DURATION wie PT1H30M, P1D, P1W -> timedelta (oder None)."""
    m = re.fullmatch(r"([+-]?)P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", (v or "").strip())
    if not m or not any(m.groups()[1:]):
        return None
    w, d, h, mi, se = (int(x or 0) for x in m.groups()[1:])
    td = dt.timedelta(weeks=w, days=d, hours=h, minutes=mi, seconds=se)
    return -td if m.group(1) == "-" else td


WD = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}


def expand(ev, win_start, win_end):
    start, rule = ev["start"], ev.get("rrule")
    if not rule:
        return [start] if win_start <= start <= win_end else []
    r = dict(p.split("=", 1) for p in rule.split(";") if "=" in p)
    freq, interval = r.get("FREQ"), int(r.get("INTERVAL", "1"))
    count = int(r["COUNT"]) if "COUNT" in r else None
    until = None
    if "UNTIL" in r:
        until, _ = parse_dt(r["UNTIL"], "")
        if until and len(r["UNTIL"]) == 8:
            until = until.replace(hour=23, minute=59)
    hard_end = min(win_end, until) if until else win_end
    out, n = [], 0
    tod = start.time()

    def emit(t):
        nonlocal n
        if t < start:
            return True
        n += 1
        if (count and n > count) or (until and t > until) or t > win_end:
            return False
        if t >= win_start:
            out.append(t)
        return True

    if freq == "DAILY":
        t = start
        while t <= hard_end and emit(t):
            t += dt.timedelta(days=interval)
    elif freq == "WEEKLY":
        days = sorted(WD[d[-2:]] for d in r.get("BYDAY", "").split(",") if d[-2:] in WD) or [start.weekday()]
        week0 = start.date() - dt.timedelta(days=start.weekday())
        for w in range(2000):
            wk = week0 + dt.timedelta(weeks=w * interval)
            if dt.datetime.combine(wk, dt.time()) > hard_end:
                break
            if not all(emit(dt.datetime.combine(wk + dt.timedelta(days=d), tod)) for d in days):
                break
    elif freq in ("MONTHLY", "YEARLY"):
        step = interval if freq == "MONTHLY" else 12 * interval
        y, mo = start.year, start.month
        for _ in range(600):
            cand = []
            if "BYDAY" in r:
                for spec in r["BYDAY"].split(","):
                    mm = re.fullmatch(r"([+-]?\d)?(MO|TU|WE|TH|FR|SA|SU)", spec)
                    if not mm:
                        continue
                    nth, wd = int(mm.group(1) or "1"), WD[mm.group(2)]
                    if "BYSETPOS" in r:
                        nth = int(r["BYSETPOS"])
                    first = dt.date(y, mo, 1)
                    nxt = dt.date(y + (mo == 12), mo % 12 + 1, 1)
                    all_d = [first + dt.timedelta(days=i) for i in range((nxt - first).days)
                             if (first + dt.timedelta(days=i)).weekday() == wd]
                    try:
                        cand.append(all_d[nth - 1] if nth > 0 else all_d[nth])
                    except IndexError:
                        pass
            else:
                try:
                    cand.append(dt.date(y, mo, int(r.get("BYMONTHDAY", start.day))))
                except ValueError:
                    pass
            if not all(emit(dt.datetime.combine(c, tod)) for c in sorted(cand)) or dt.datetime(y, mo, 1) > hard_end:
                break
            mo += step
            while mo > 12:
                mo -= 12
                y += 1
    else:
        return [start] if win_start <= start <= win_end else []
    ex = set(ev.get("exdates", []))
    return [t for t in out if t not in ex]


def unesc(s):
    return s.replace("\\n", " ").replace("\\N", " ").replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\").strip()


def parse_ics(text, win_start, win_end):
    text = re.sub(r"\r?\n[ \t]", "", text)
    raw = []
    for blk in re.findall(r"BEGIN:VEVENT\r?\n(.*?)END:VEVENT", text, re.S):
        props, exdates = {}, []
        for line in blk.splitlines():
            if ":" not in line:
                continue
            head, val = line.split(":", 1)
            name, _, params = head.partition(";")
            if name == "EXDATE":
                for v in val.split(","):
                    t, _ = parse_dt(v, params)
                    if t:
                        exdates.append(t)
            elif name not in props:
                props[name] = (params, val)
        if "DTSTART" not in props or props.get("STATUS", ("", ""))[1].strip().upper() == "CANCELLED":
            continue
        start, allday = parse_dt(props["DTSTART"][1], props["DTSTART"][0])
        if not start:
            continue
        end = parse_dt(props["DTEND"][1], props["DTEND"][0])[0] if "DTEND" in props else None
        if end is None and "DURATION" in props:
            du = parse_duration(props["DURATION"][1])
            end = start + du if du else None
        rid = parse_dt(props["RECURRENCE-ID"][1], props["RECURRENCE-ID"][0])[0] if "RECURRENCE-ID" in props else None
        raw.append({"uid": props.get("UID", ("", ""))[1].strip(), "start": start, "end": end, "allday": allday,
                    "title": unesc(props.get("SUMMARY", ("", ""))[1]) or "(ohne Titel)",
                    "loc": unesc(props.get("LOCATION", ("", ""))[1]), "rrule": props.get("RRULE", ("", ""))[1].strip(),
                    "exdates": exdates, "rid": rid,
                    "busy": props.get("X-MICROSOFT-CDO-BUSYSTATUS", ("", ""))[1].strip(),
                    "private": props.get("CLASS", ("", ""))[1].strip().upper() == "PRIVATE"})
    overrides = {}
    for e in raw:
        if e["rid"]:
            overrides.setdefault(e["uid"], set()).add(e["rid"])
    events = []
    for e in raw:
        dur = (e["end"] - e["start"]) if e["end"] else dt.timedelta(hours=0 if e["allday"] else 1)
        # mehrtägige Ganztagstermine, die vor dem Fenster beginnen (z. B. Urlaub seit Wochen), trotzdem aufspannen
        w0 = win_start - dur if e["allday"] and dur.days > 1 else win_start
        occ = ([e["start"]] if w0 <= e["start"] <= win_end else []) if e["rid"] else expand(e, w0, win_end)
        span = [(t + dt.timedelta(days=k)) for t in occ for k in range(max(1, dur.days))] if e["allday"] else occ
        if e["allday"] and w0 != win_start:
            span = [t for t in span if t + dt.timedelta(days=1) > win_start]
        if e["allday"]:
            dur = dt.timedelta(days=1)
        for t in span:
            if not e["rid"] and t in overrides.get(e["uid"], ()):
                continue
            events.append({"start": t.isoformat(timespec="minutes"), "end": (t + dur).isoformat(timespec="minutes"),
                           "allday": e["allday"], "title": e["title"], "loc": e["loc"],
                           "recurring": bool(e["rrule"]) or bool(e["rid"]), "busy": e["busy"].upper(),
                           "private": e["private"], "follow": e["title"].startswith("Sie folgen"),
                           "kid": ("i:" + e["uid"] + ("|" + (e["rid"] or t).isoformat(timespec="minutes") if e["rrule"] or e["rid"] else "")) if e["uid"] else ""})
    events.sort(key=lambda x: (x["start"], not x["allday"]))
    return events




# ----------------------------------------------------------------- Outlook auf dem PC: Kategorien (Farben)
# Der veröffentlichte Kalender liefert keine Kategorien. Das klassische Outlook auf diesem Rechner kennt sie.
# Gelesen wird nur, wenn Outlook schon läuft (es wird nie gestartet), und nur lesend.
OL_COLORS = {1: "#e74856", 2: "#f7630c", 3: "#f4a673", 4: "#f2c94c", 5: "#4caf50", 6: "#14b8a6", 7: "#8a9a3b",
             8: "#3b82f6", 9: "#9b59d0", 10: "#b0427a", 11: "#7f8ea3", 12: "#4b5b70", 13: "#a0a0a0", 14: "#5f5f5f",
             15: "#222222", 16: "#a4262c", 17: "#ca5010", 18: "#c47a3d", 19: "#c19c00", 20: "#2e7d32", 21: "#0e7c7b",
             22: "#5b6b1f", 23: "#1e4fa3", 24: "#6b3fa0", 25: "#7a1f4f"}
_olk = {"t": 0, "running": False, "map": {}, "cats": {}, "status": "noch nicht geprüft"}
OL_PS = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
try { $o = [Runtime.InteropServices.Marshal]::GetActiveObject('Outlook.Application') } catch { '{"err":"offline"}'; exit }
$ns = $o.GetNamespace('MAPI')
$cats = @(); foreach ($c in $ns.Categories) { $cats += @{ n = $c.Name; c = [int]$c.Color } }
$it = $ns.GetDefaultFolder(9).Items; $it.Sort('[Start]'); $it.IncludeRecurrences = $true
$s = (Get-Date).Date.AddDays(-21).ToString('g'); $e = (Get-Date).Date.AddDays(93).ToString('g')
$out = @(); $n = 0
foreach ($a in $it.Restrict("[Start] >= '$s' AND [Start] <= '$e'")) {
  $n++; if ($n -gt 3000) { break }
  if ($a.Categories) { $out += @{ s = $a.Start.ToString('yyyy-MM-ddTHH:mm'); t = [string]$a.Subject; k = [string]$a.Categories } }
}
@{ cats = $cats; items = $out } | ConvertTo-Json -Depth 4 -Compress
"""


def _olk_run():
    try:
        p = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", OL_PS],
                           capture_output=True, timeout=60, creationflags=0x08000000 if os.name == "nt" else 0)
        txt = p.stdout.decode("utf-8", "ignore").strip()
        j = json.loads(txt[txt.find("{"):]) if "{" in txt else {"err": (p.stderr.decode("utf-8", "ignore") or "keine Antwort")[:120]}
        if j.get("err") == "offline":
            _olk["status"] = "Outlook auf dem PC ist gerade nicht geöffnet (oder es ist das neue Outlook)"
        elif j.get("err"):
            _olk["status"] = "Outlook-Abfrage fehlgeschlagen: " + j["err"]
        else:
            cats = j.get("cats") or []
            cats = [cats] if isinstance(cats, dict) else cats
            items = j.get("items") or []
            items = [items] if isinstance(items, dict) else items
            _olk["cats"] = {c["n"]: OL_COLORS.get(int(c.get("c") or 0), "#94a3b8") for c in cats if c.get("n")}
            m = {}
            for x in items:
                ks = [k.strip() for k in str(x.get("k") or "").replace(";", ",").split(",") if k.strip()]
                if ks:
                    m[(x.get("s", "")[:16], (x.get("t") or "").strip())] = ks
                    m.setdefault((x.get("s", "")[:16], None), ks)
            _olk["map"] = m
            _olk["status"] = "ok"
    except Exception as ex:
        _olk["status"] = "Outlook-Abfrage nicht möglich: %s" % str(ex)[:100]
    finally:
        _olk["t"] = time.time()
        _olk["running"] = False


def outlook_categories():
    """Startet die Abfrage höchstens alle 10 Minuten im Hintergrund; liefert den letzten Stand."""
    if os.name == "nt" and not _olk["running"] and time.time() - _olk["t"] > 600:
        _olk["running"] = True
        threading.Thread(target=_olk_run, daemon=True).start()
    return _olk


def apply_categories(events):
    o = _olk
    if not o["map"]:
        return
    for e in events:
        ks = o["map"].get((e["start"][:16], (e.get("title") or "").strip())) or o["map"].get((e["start"][:16], None))
        if ks:
            e["cats"] = ks


_ics_cache = {"url": None, "t": 0, "text": ""}


def load_calendar(vault: Path, cfg, today):
    win_start = dt.datetime.combine(today - dt.timedelta(days=21), dt.time())
    win_end = dt.datetime.combine(today + dt.timedelta(days=92), dt.time(23, 59))   # drei Monate voraus
    info = {"source": None, "warning": None, "exported": None}
    ics_url = (cfg.get("calendar_url") or "").strip()
    owa = bool((cfg.get("calendar_html_url") or "").strip() and (cfg.get("calendar_folder_id") or "").strip())
    if ics_url.startswith(("https://", "http://", "webcal://")) and not owa:
        # Kalender-Abo als ICS-Link (Google, iCloud, Outlook, Nextcloud …)
        try:
            if _ics_cache["url"] != ics_url or time.time() - _ics_cache["t"] > 600:
                req = urllib.request.Request(ics_url.replace("webcal://", "https://", 1), headers={"User-Agent": "Workplace"})
                with urllib.request.urlopen(req, timeout=20) as r:
                    _ics_cache.update(url=ics_url, t=time.time(), text=r.read(8_000_000).decode("utf-8", "ignore"))
            info["source"] = "Kalender-Abo live"
            info["fetched"] = dt.datetime.fromtimestamp(_ics_cache["t"]).isoformat(timespec="minutes")
            return parse_ics(_ics_cache["text"], win_start, win_end), info
        except Exception as ex:
            info["warning"] = "Kalender-Abo nicht erreichbar (%s)." % ex
            if _ics_cache["text"]:
                info["source"] = "Kalender-Abo zwischengespeichert"
                return parse_ics(_ics_cache["text"], win_start, win_end), info
    live, err = fetch_published_calendar(cfg, win_start, win_end)
    if live is not None:
        info["source"] = "Outlook live"
        outlook_categories()
        apply_categories(live)
        cc = {}
        for e in live:
            for k in e.get("cats") or []:
                cc[k] = cc.get(k, 0) + 1
        info["categories"] = sorted(cc.items(), key=lambda x: -x[1])
        info["categories_blocked"] = bool(_pub_cache.get("nocats"))
        info["cat_colors"] = dict(_olk["cats"])
        info["outlook_pc"] = _olk["status"]
        info["fetched"] = dt.datetime.fromtimestamp(_pub_cache["t"] or time.time()).isoformat(timespec="minutes")
        info["next"] = dt.datetime.fromtimestamp((_pub_cache["t"] or time.time()) + 600).isoformat(timespec="minutes")
        return live, info
    if err:
        # Erst den letzten erfolgreichen Outlook-Abruf nehmen (meist nur Minuten alt), dann erst die alte ICS-Datei
        try:
            cached = json.loads(CAL_CACHE.read_text(encoding="utf-8"))
            saved = dt.datetime.fromisoformat(cached["saved"])
            if dt.datetime.now() - saved < dt.timedelta(hours=48):
                info.update(source="Outlook zwischengespeichert", exported=cached["saved"],
                            warning="Outlook gerade nicht erreichbar (%s). Zeige den Abruf von %s Uhr, work/place versucht es alle 90 Sekunden neu."
                            % (err, saved.strftime("%d.%m. %H:%M")))
                return cached["events"], info
        except Exception:
            pass
        info["warning"] = "Outlook-Kalender gerade nicht erreichbar (%s). Nutze die exportierte calendar.ics." % err
    f = vault / cfg["calendar_file"]
    if f.exists():
        exported = mdate(f)
        info.update(source="Exportierte calendar.ics", exported=exported.isoformat(timespec="minutes"))
        age = (dt.datetime.now() - exported).days
        if age >= cfg["calendar_stale_days"]:
            info["warning"] = (info["warning"] + " " if info["warning"] else "") + \
                "Kalender-Export ist %d Tage alt." % age
        return parse_ics(read(f), win_start, win_end), info
    info["warning"] = "Noch keine Kalenderquelle eingerichtet (Einstellungen › Kalender)."
    info["none"] = True     # kein Fehler, nur noch nicht eingerichtet: nicht rot anzeigen
    return [], info


# ======================================================================= Auswertungen
NOISE = re.compile(r"(mittagspause|^privat|blocker|^fahrt|^rückfahrt|anreise|abreise|urlaub|feiertag|^frei$|^abgesagt)", re.I)
TALK = re.compile(r"vortrag|keynote|präsenzschulung|online modul|seminar|fachtagung|moderation|"
                  r"podium|webinar|informationsveranstaltung|workshop", re.I)


def _title_near(a, b):
    """Gleicher Termin mit leicht anderem Titel? (mindestens ein gemeinsames Wort ab 4 Buchstaben)"""
    w = lambda t: {x for x in re.findall(r"\w{4,}", t.casefold())}
    return bool(w(a) & w(b))


def is_meeting(e):
    return not e["allday"] and not e["follow"] and not e["private"] and not NOISE.search(e["title"]) \
        and e["busy"] != "FREE"


def match_project(title, aliases, names):
    t = title.lower()
    for kw, proj in aliases:
        k = kw.lower()
        pat = (r"(?<![\wäöüß])" if k[:1].isalnum() else "") + re.escape(k) + \
              (r"(?![\wäöüß])" if len(k) <= 4 and k[-1:].isalnum() else "")
        if proj in names and re.search(pat, t):
            return proj
    return None


def auto_keywords(projects):
    """Stichworte aus Projekt- und Kundennamen, damit Termine auch ohne Eintrag in aliases.json ein Projekt finden."""
    active = [p for p in projects if p["group"] != "done"]
    out = []
    for p in active:
        core = re.split(r"\s+[–—-]\s+", p["name"])[0].strip()
        for k in {p["name"], core}:
            if len(k) >= 6:
                out.append([k, p["name"]])
    by_kunde = {}
    for p in active:
        if p.get("kunde"):
            by_kunde.setdefault(p["kunde"], []).append(p["name"])
    for kunde, names in by_kunde.items():
        base = re.sub(r"\s*\(.*?\)\s*", "", kunde).strip()
        if len(names) == 1 and len(base) >= 4 and base.lower() not in NO_CLIENT_FOLDERS:
            out.append([base, names[0]])
    out.sort(key=lambda x: -len(x[0]))
    return out


def snippets(days, keys, link_name, limit=6, since=None):
    """Aktuelle Saetze aus Daily Notes, die eine Person oder ein Projekt erwaehnen."""
    out = []
    for d in reversed(days):
        if since and d["date"] < since:
            break
        for line in d["_body"].splitlines():
            s = line.strip()
            if not s or s.startswith("#") or s.startswith("→") or len(s) < 25:
                continue
            hit = (keys and mentions(s, keys)) or (link_name and "[[" + PATHS["projects"] + "/" in s and
                                                   (("[[" + PATHS["projects"] + "/" + link_name) in s or ("/" + link_name + "/") in s))
            if hit:
                txt = clean_md(re.sub(r"^[-*]\s+(\[.\]\s+)?", "", s))
                txt = re.sub(r"\s+", " ", txt)
                out.append({"date": d["date"], "text": txt[:320], "path": d["path"],
                            "todo": bool(re.match(r"^[-*]\s+\[ \]", s))})
                if len(out) >= limit:
                    return out
    return out


def build_graph(projects, contacts, insts):
    """Knoten und Kanten fuer die Netzwerk-Ansicht: Projekte, Institutionen, Personen."""
    live = {p["name"]: p for p in projects if p["group"] in ("active", "occasional")}
    nodes, edges, seen = [], [], set()

    def node(nid, **kw):
        if nid not in seen:
            seen.add(nid)
            nodes.append(dict(id=nid, **kw))
    for k, i in insts["inst"].items():
        node("i:" + k, kind="inst", label=k, name=i["name"], typ=i["typ"])
        for pr in i["projects"]:
            if pr in live:
                edges.append({"a": "i:" + k, "b": "p:" + pr, "kind": "pi"})
    for name, p in live.items():
        node("p:" + name, kind="project", label=name, health=p.get("health", "g"), path=p["path"], inst=p.get("inst", []))
    for c in contacts:
        in_table = c["name"] in insts["people"]
        if not in_table and not (len(c["name"].split()) >= 2 and c["count"] >= 3):
            continue
        # nur belastbare Verbindungen: Rollen aus der Tabelle, Gespraechsnotizen, kontakte der Projektnotiz
        prs = [r["project"] for r in c.get("roles", []) if r["project"] in live] + \
              [x for x in c.get("solid_projects", []) if x in live]
        if not prs and not in_table:
            prs = [x for x in c["projects"] if x in live][:1]
        if not prs and not c.get("inst"):
            continue
        node("c:" + c["name"], kind="person", label=c["name"], inst=c.get("inst"), funktion=c.get("funktion", ""),
             roles=c.get("roles", []), last=c.get("last"), count=c["count"],
             bridge=len(set(r["project"] for r in c.get("roles", []) if r["project"] in live) |
                        set(x for x in c.get("solid_projects", []) if x in live)) >= 2)
        if c.get("inst"):
            edges.append({"a": "c:" + c["name"], "b": "i:" + c["inst"], "kind": "ci"})
        for pr in dict.fromkeys(prs):
            edges.append({"a": "c:" + c["name"], "b": "p:" + pr, "kind": "cp"})
    ids = {n["id"] for n in nodes}
    edges = [e for e in edges if e["a"] in ids and e["b"] in ids]
    # Projekte ohne jede Verbindung weglassen
    linked = {e["a"] for e in edges} | {e["b"] for e in edges}
    nodes = [n for n in nodes if n["id"] in linked]
    return {"nodes": nodes, "edges": edges}


def build_ahead(events, projects, proj_inst, today):
    """Termine je Projekt fuer die naechsten 8 Wochen (Themen-Ausblick)."""
    start = today - dt.timedelta(days=today.weekday()) + (dt.timedelta(days=7) if today.weekday() >= 5 else dt.timedelta())
    weeks = [start + dt.timedelta(weeks=i) for i in range(8)]
    rows = {}
    for e in events:
        pr = e.get("project")
        if not pr or e["follow"] or not (e.get("meeting") or e.get("talk")):
            continue
        d = dt.date.fromisoformat(e["start"][:10])
        if d < today:
            continue
        i = (d - start).days // 7
        if 0 <= i < 8:
            r = rows.setdefault(pr, {"project": pr, "inst": proj_inst.get(pr, []), "v": [0] * 8, "talks": 0, "events": []})
            r["v"][i] += 1
            r["talks"] += 1 if e.get("talk") else 0
            if len(r["events"]) < 12:
                r["events"].append({"start": e["start"], "title": e["title"]})
    items = sorted(rows.values(), key=lambda r: (-sum(r["v"][:4]), -sum(r["v"])))
    return {"weeks": [w.isocalendar()[1] for w in weeks], "items": items}


def _norm_tag(t):
    return t.lower().replace("ö", "oe").replace("ä", "ae").replace("ü", "ue").replace("ß", "ss").strip()


def _slug(t):
    return re.sub(r"[^a-z0-9]+", "-", _norm_tag(t)).strip("-")


def build_ahead_themes(events, projects, insts, contacts, hide_tags, today, n_weeks=8):
    """Themen der naechsten Wochen: Tags der Projekte, zu denen die Termine gehoeren.
    Kunden-, Orts- und Personennamen werden ausgeblendet (die stehen als Siegel/Projekte daneben)."""
    stop = {"der", "die", "das", "und", "fuer", "fur", "von", "des", "im", "in", "the"}
    client = set()
    for k, i in insts["inst"].items():
        client.add(_slug(k))
        client.add(_slug(i["name"]))
        client.update(w for w in re.split(r"[^a-z0-9-]+", _norm_tag(i["name"])) if len(w) >= 3 and w not in stop)
    for p in projects:
        client.add(_slug(p["name"]))
        client.add(_slug(p["name"].split(" – ")[0]))
    for c in contacts:
        parts = c["name"].split()
        if len(parts) >= 2:
            client.add(_norm_tag(parts[-1]))
    hide = {_norm_tag(t) for t in hide_tags} | {"veranstaltung", "speaking", "angebot", "kommunen", "city-and-bits-intern",
                                                 "ablaufplan", "vergabe", "kontext", "dashboard", "cockpit"}
    ptags = {p["name"]: [t for t in dict.fromkeys(_norm_tag(x) for x in p["tags"]) if t not in hide and t not in client]
             for p in projects}
    start = today - dt.timedelta(days=today.weekday()) + (dt.timedelta(days=7) if today.weekday() >= 5 else dt.timedelta())
    weeks = [(start + dt.timedelta(weeks=i)) for i in range(n_weeks)]
    rows = {}
    for e in events:
        pr = e.get("project")
        if not pr or e["follow"] or not (e.get("meeting") or e.get("talk")):
            continue
        d = dt.date.fromisoformat(e["start"][:10])
        i = (d - start).days // 7
        if d < today or not 0 <= i < n_weeks:
            continue
        for t in ptags.get(pr, []):
            r = rows.setdefault(t, {"tag": t, "v": [0] * n_weeks, "projects": [], "events": [[] for _ in range(n_weeks)]})
            r["v"][i] += 1
            if pr not in r["projects"]:
                r["projects"].append(pr)
            if len(r["events"][i]) < 8:
                r["events"][i].append({"start": e["start"], "title": e["title"], "project": pr})
    items = sorted(rows.values(), key=lambda r: (-sum(r["v"][:4]), -sum(r["v"])))
    return {"weeks": [w.isocalendar()[1] for w in weeks], "items": items[:14]}


def proj_name_of(e, projects):
    return e.get("project") if e.get("project") in {p["name"] for p in projects} else None


def project_resolver(projects):
    """Ordnet alte Projektnamen und Pfade (vor der Umstellung auf Kunde/Projekt) den heutigen Projekten zu."""
    names = {p["name"] for p in projects}
    dirs = sorted(((p["dir"], p["name"]) for p in projects if p["is_dir"]), key=lambda x: -len(x[0]))
    norm = lambda s: re.sub(r"\s+", " ", re.sub(r"[–—-]", " ", s.lower())).strip()
    cache = {}

    def by_name(n):
        n = (n or "").strip()
        if not n or n in names:
            return n or None
        if n in cache:
            return cache[n]
        nn, best = norm(n), None
        for p in projects:
            pn = norm(p["name"])
            full = norm((p.get("kunde") or "") + " " + p["name"])
            if len(pn) >= 5 and (pn in nn or nn in pn or nn == full) and (best is None or len(p["name"]) > len(best)):
                best = p["name"]
        cache[n] = best
        return best

    def by_path(path):
        path = path.rstrip("/")
        for d, n in dirs:
            if path == d or path.startswith(d + "/"):
                return n
        seg = path.split("/")
        return by_name(seg[1]) if len(seg) > 1 else None
    return by_name, by_path


LAST = {}


def build_data(cfg):
    if not cfg.get("vault_path"):
        return {"error": "Noch kein Vault eingerichtet. Bitte in den Einstellungen den Vault-Ordner eintragen oder die Einrichtung mit der KI durchführen."}
    vault = Path(cfg["vault_path"])
    if not vault.is_dir():
        return {"error": "Vault nicht gefunden: %s (Einstellungen prüfen)" % vault}
    t0 = time.time()
    today = dt.date.today()
    now = dt.datetime.now()
    aliases, hide_tags = load_aliases()
    projects = load_projects(vault, today)
    pnames = {p["name"] for p in projects if p["group"] != "done"}
    res_name, res_path = project_resolver(projects)
    aliases = [[kw, res_name(t) or t] for kw, t in aliases]
    auto_kw = auto_keywords(projects)
    days = load_daily(vault, today, cfg)
    double = LAST.get("task_refs") or set()         # steht wortgleich an ihrer Heimat: dort zählt sie, hier nicht noch einmal
    for x in projects + days:
        x["todos"] = [t for t in x["todos"] if (t["path"], t["line"]) not in double]
    for d in days:
        d["alt"] = [t for t in d["alt"] if (t["path"], t["line"]) not in double]
        d["projects"] = sorted({x for x in (res_path(l) for l in d["projects"]) if x})
    if not WORKPLACE:
        LAST["ix"] = None          # im work/place bleibt das bisherige Verzeichnis gültig, bis das neue fertig ist
    if WORKPLACE:
        # Workplace ab 2.0: Personen und Projekte einer Daily Note nur aus Verweisen, nicht aus dem Fließtext
        ix = daten.Index(vault, today.isoformat())
        LAST["ix"], LAST["vault"] = ix, str(vault)
        by = {}
        for sc in ix.sections:
            by.setdefault(sc["daily"], []).append(sc)
        for d in days:
            S_ = by.get(d["path"], [])
            d["kontakte"] = list(dict.fromkeys(ix.items[p]["name"] for sc in S_ for p in sc["personen"]))
            d["projects"] = sorted({ix.items[sc["projekt"]]["dir"] for sc in S_ if sc["projekt"]})
        # Aufgaben in Daily Notes gehören zum Projekt ihres Abschnitts
        tmap = {(t["path"], t["line"]): t["projekt"] for t in ix.tasks if t["projekt"]}
        for d in days:
            for td in d["todos"] + d["alt"]:
                pr = tmap.get((td["path"], td["line"]))
                if pr:
                    td["project"], td["project_path"] = ix.items[pr]["name"], pr
            d["todos"] += [td for td in d["alt"] if td.get("project_path")]
            d["alt"] = [td for td in d["alt"] if not td.get("project_path")]
    contacts = load_contacts(vault, days, projects, cfg.get("self_names", []), LAST.get("ix") if WORKPLACE else None)
    insts = load_institutions(vault)
    for i in insts["inst"].values():
        i["projects"] = list(dict.fromkeys(res_name(x) or x for x in i["projects"]))
    for info in insts["people"].values():
        for r in info["roles"]:
            r["project"] = res_name(r["project"]) or r["project"]
    by_name = {c["name"]: c for c in contacts}
    for name, info in insts["people"].items():
        c = by_name.get(name)
        if not c:  # Person aus der Tabelle, die in Notizen noch nicht als Kontakt auftaucht
            c = {"name": name, "count": 0, "last": None, "projects": [], "solid_projects": [], "entries": [], "keys": [name]}
            parts = name.split()
            if len(parts) >= 2 and len(parts[-1]) >= 4:
                c["keys"].append(parts[-1])
            contacts.append(c)
            by_name[name] = c
        c["inst"], c["funktion"], c["roles"] = info["k"], info["funktion"], info["roles"]
        for r in info["roles"]:
            if r["project"] and r["project"] not in c["projects"]:
                c["projects"].insert(0, r["project"])
    for c in contacts:
        c.setdefault("inst", None)
        c.setdefault("funktion", "")
        c.setdefault("roles", [])
    proj_inst = {}
    for k, i in insts["inst"].items():
        for pr in i["projects"]:
            proj_inst.setdefault(pr, []).append(k)
    for p in projects:
        p["inst"] = proj_inst.get(p["name"], [])
    events, cal = load_calendar(vault, cfg, today)
    # Kopie: load_calendar liefert bei Outlook den zwischengespeicherten Abruf. Ohne Kopie würden die Termin-Notizen
    # unten bei jedem Neuaufbau erneut angehängt (Termine doppelt und mehrfach, bis der Abruf nach 10 Minuten neu kommt).
    events = [dict(e) for e in events]
    optional = load_optional()
    for e in events:
        e["optional"] = any(o in e["title"].lower() for o in optional)
        e["meeting"] = is_meeting(e) and not e["optional"]
        e["talk"] = bool(TALK.search(e["title"])) and not e["optional"] and \
            not re.search(r"vorbereit|^blocker|planungstermin|abstimmung|^abgesagt", e["title"], re.I)

    # ---- Kalendertermine in der Datenbank: feste Nummer, eigene Angaben bleiben auch nach dem Verschieben am Termin
    LAST["kal_moves"] = []
    if WORKPLACE:
        import kern as K
        if K.exists(vault):
            try:
                with K.Kern(vault, "kalender") as k:
                    kmap_, rep = k.kalender_sync(events, (today - dt.timedelta(days=21)).isoformat(), (today + dt.timedelta(days=92)).isoformat(),
                                                 frisch=not cal.get("warning") and not cal.get("none"))
                LAST["kal_moves"] = rep["verschoben"]
                if LAST.get("ix") and (rep["verschoben"] or rep["entfallen"] or rep["wieder"]):
                    LAST["ix"].kal_laden()
                for e in events:
                    x = kmap_.get(e["start"][:16] + "|" + e["title"])
                    if x:
                        e["tnr"], e["frueher"], e["db"] = x["nr"], x["frueher"], x
            except Exception as ex:      # Kalender anzeigen geht auch ohne Datenbank
                print("Kalender in die Datenbank:", ex)

    # ---- Workplace: Termin-Notizen sind die feste Zuordnung (Projekt, Teilnehmende). Gleicher Beginn im Kalender =
    # derselbe Termin; ohne Kalendereintrag erscheint die Notiz selbst als Termin.
    if WORKPLACE and LAST.get("ix"):
        lo, hi = (today - dt.timedelta(days=21)).isoformat(), (today + dt.timedelta(days=92)).isoformat()
        for n in (x for x in LAST["ix"].termine() if lo <= x["start"][:10] <= hi):
            same = [e for e in events if e["start"] == n["start"] and e["allday"] == n["allday"] and not e.get("note")]
            if K.exists(vault):      # mit Datenbank hat jeder Termin seine Nummer: nur derselbe Termin wird zusammengelegt
                hit = next((e for e in same if not e.get("tnr") and K.titel_gleich(e["title"], n["title"])), None)
            else:
                hit = next((e for e in same if _title_near(e["title"], n["title"])), same[0] if len(same) == 1 else None)
            if hit is None:
                hit = {"start": n["start"], "end": n["end"], "allday": n["allday"], "title": n["title"], "loc": n["loc"],
                       "recurring": False, "busy": "BUSY", "private": False, "follow": False, "optional": False,
                       "talk": False, "from_note": True}
                events.append(hit)
            hit.update(note=n["note"], fixed=True, wp_project=n["project"], wp_persons=n["persons"],
                       wp_project_path=n["project_path"], meeting=not n["allday"])
            if n.get("tnr"):        # selbst angelegter Termin: seine Nummer aus der Datenbank
                hit["tnr"], hit["frueher"] = n["tnr"], LAST["ix"].frueher.get(n["tnr"]) or []
        events.sort(key=lambda x: (x["start"], not x["allday"]))

    # ---- Erwaehnungen der Projekte in Daily Notes -> echtes Momentum
    last_mention = {}
    for d in days:
        for pr in d["projects"]:
            last_mention[pr] = d["date"]
    # ---- Termine zuordnen
    if WORKPLACE and LAST.get("ix"):      # im Kalender steht oft noch der frühere Name eines Projekts oder einer Person
        frueher = {}
        for it in LAST["ix"].items.values():
            for a in it.get("alias") or []:
                if len(a) >= 6:
                    frueher.setdefault((it["typ"], it["name"]), []).append(a)
        auto_kw = auto_kw + [[a, n] for (typ, n), al in frueher.items() if typ == "projekt" for a in al]
        for c in contacts:
            c["keys"] = c["keys"] + [a for a in frueher.get(("person", c["name"]), []) if a not in c["keys"]]
    contact_by_name = {c["name"]: c for c in contacts}
    multi = [c for c in contacts if len(c["name"].split()) >= 2]
    for e in events:
        if e.get("fixed"):
            e["project"], e["persons"] = e["wp_project"], e["wp_persons"]
            e["project_path"] = next((p["path"] for p in projects if p["name"] == e["project"]), e["wp_project_path"]) if e["project"] else None
            e["inst"] = proj_inst.get(e["project"], [])[:3]
            continue
        db = e.get("db") or {}
        fest = db.get("projekt") if db.get("projekt") in pnames or db.get("projekt") in {p["name"] for p in projects} else None
        if not e["meeting"] and not e["talk"] and not fest and not db.get("personen"):
            continue
        persons = db.get("personen") or [c["name"] for c in multi if mentions(e["title"], c["keys"])]
        proj = fest or match_project(e["title"], aliases, pnames) or match_project(e["title"], auto_kw, pnames)
        if not proj and persons:
            pr = contact_by_name[persons[0]]["projects"]
            proj = next((x for x in pr if x in pnames), None)
        e["project"], e["persons"] = proj, persons
        e["project_path"] = next((p["path"] for p in projects if p["name"] == proj), None) if proj else None
        e["inst"] = list(dict.fromkeys([by_name[n]["inst"] for n in persons if by_name.get(n) and by_name[n].get("inst")]
                                       + proj_inst.get(proj, [])))[:3]
    LAST["termin_vermutet"] = {e["db"]["id"]: {"projekt": e.get("project") or "", "personen": e.get("persons") or []}
                               for e in events if e.get("db") and not e.get("fixed")}
    next_event = {}
    for e in events:
        if e.get("project") and e["start"] >= now.isoformat(timespec="minutes") and e["project"] not in next_event:
            next_event[e["project"]] = {"start": e["start"], "title": e["title"]}

    # ---- Todos
    todos = []
    for p in projects:
        if p["group"] in ("active", "occasional"):
            todos += p["todos"]
    for d in days:
        todos += d["todos"]
    for t in todos:
        t["persons"] = [c["name"] for c in multi if mentions(t["text"], c["keys"])]

    # ---- Projekt-Gesundheit
    for p in projects:
        acts = [x for x in [(p["last_talk"] or {}).get("date"), last_mention.get(p["name"])] if x]
        p["last_activity"] = max(acts) if acts else None
        p["activity_source"] = "Gespräch/Daily Note" if acts else "Dateidatum"
        ref = p["last_activity"] or p["mtime"]
        age = (today - dt.date.fromisoformat(ref)).days
        p["age"] = age
        p["health"] = "g" if age <= 14 else "y" if age <= 35 else "r"
        if next_event.get(p["name"]) and p["health"] == "r":
            p["health"] = "y"
        p["next_event"] = next_event.get(p["name"])
        p["open"] = len(open_tasks(p["todos"] + [t for d in days for t in d["todos"]], p))
        p["stale"] = sum(1 for t in p["todos"] if t["col"] == "cleanup")
        p["undated"] = sum(1 for t in p["todos"] if t["col"] == "inbox")
        del p["todos"]

    # ---- Terminvorbereitung (ohne KI)
    prep_from = dt.datetime.combine(today - dt.timedelta(days=7), dt.time())   # Rueckschau eine Woche
    prep_to = dt.datetime.combine(today + dt.timedelta(days=14), dt.time())    # Vorschau zwei Wochen
    key_from = now - dt.timedelta(hours=1)
    since = (today - dt.timedelta(days=90)).isoformat()
    preps = []
    find_followups(vault, events, projects, prep_from.isoformat()[:10], now.isoformat())
    for e in events:
        st = dt.datetime.fromisoformat(e["start"])
        if not (prep_from <= st <= prep_to) or not (e.get("project") or e.get("persons")):
            continue
        # Personen aus der Datenbank, die (noch) kein Kontakt sind, bekommen einen schlichten Eintrag statt eines Absturzes
        for n in e["persons"]:
            if n not in contact_by_name:
                contact_by_name[n] = {"name": n, "keys": [n], "inst": "", "funktion": "", "roles": [], "count": 0, "last": None, "entries": [], "projects": []}
        keys = [k for n in e["persons"] for k in contact_by_name[n]["keys"]]
        snips = snippets(days, keys, proj_name_of(e, projects), 6, since)
        ppl = []
        for n in e["persons"]:
            c = contact_by_name[n]
            ment = next((s["date"] for s in snippets(days, c["keys"], None, 1, since)), None)
            ppl.append({"name": n, "inst": c.get("inst"), "funktion": c.get("funktion", ""), "roles": c.get("roles", []),
                        "count": c["count"], "last": max([x for x in [c["last"], ment] if x], default=None),
                        "last_entry": (c["entries"] or [None])[0], "projects": c["projects"][:3]})
        proj = next((p for p in projects if p["name"] == e.get("project")), None)
        rel_todos = [t for t in todos if (keys and mentions(t["text"], keys))]
        rel_todos += [t for t in todos if proj and t["project"] == proj["name"] and t not in rel_todos
                      and t["col"] != "cleanup"]
        # Nachbereitung schon da? Gespraechsnotiz zu diesem Termin (find_followups) oder Daily Note, die Person/Projekt nennt
        followup = None
        if st < now:
            dstr = e["start"][:10]
            followup = e.get("followup")
            if not followup:
                dn = next((d for d in days if d["date"] == dstr), None)
                if dn and ((keys and mentions(dn.get("_body", ""), keys)) or (proj and proj["name"] in dn.get("projects", []))):
                    followup = {"path": dn["path"], "label": "Daily Note"}
        preps.append({
            "id": hashlib.sha1((e["start"] + e["title"]).encode()).hexdigest()[:10],
            "start": e["start"], "end": e["end"], "title": e["title"], "loc": e["loc"],
            "recurring": e["recurring"], "talk": e["talk"],
            "project": {"name": proj["name"], "path": proj["path"], "last_talk": proj["last_talk"],
                        "is_dir": proj["is_dir"], "inst": proj.get("inst", [])} if proj else None,
            "inst": e.get("inst", []),
            "persons": ppl,
            "todos": [{k: t[k] for k in ("id", "text", "path", "line", "raw", "project", "col", "persons")}
                      for t in rel_todos[:8]],
            "snippets": snips,
            "docs": (proj["slides"][:3] if proj else []),
            "past": st < key_from, "followup": followup,
        })
    # wichtigster Termin: zuerst Einzeltermine mit Person, dann Einzeltermine mit Projekt
    noise = re.compile(r"vorbereit|blocker|^fahrt|arbeitsblock|fokuszeit|erstellen|überarbeiten", re.I)
    upcoming = [p for p in preps if not p["past"] and (p["talk"] or not noise.search(p["title"]))]
    key_prep = next((p for p in upcoming if p["persons"] and not p["recurring"]), None) or \
        next((p for p in upcoming if p["project"] and not p["recurring"]), None)
    for p in preps:
        p["key"] = bool(key_prep and p["id"] == key_prep["id"])

    # ---- Kontakt-Radar
    for c in contacts:
        c["todos"] = [t["text"] for t in todos if c["name"] in t["persons"]][:5]
        nm = next((e for e in events if e["start"] >= now.isoformat(timespec="minutes")
                   and c["name"] in (e.get("persons") or [])), None)
        c["next_meeting"] = {"start": nm["start"], "title": nm["title"]} if nm else None
        c["days"] = (today - dt.date.fromisoformat(c["last"])).days if c["last"] else None
        c["overdue"] = bool(len(c["name"].split()) >= 2 and c["count"] >= 3 and c["days"] is not None and c["days"] > cfg["contact_overdue_days"]
                            and not c["next_meeting"])

    # ---- Themen-Trends aus Tags
    weeks = []
    for i in range(8, -1, -1):
        d = today - dt.timedelta(weeks=i)
        weeks.append(d.isocalendar()[:2])
    wkey = {w: i for i, w in enumerate(weeks)}
    series, notes_by_tag = {}, {}
    for d in days:
        w = tuple(dt.date.fromisoformat(d["date"]).isocalendar()[:2])
        if w not in wkey:
            continue
        for t in d["tags"]:
            tl = t.lower()
            if tl in hide_tags:
                continue
            series.setdefault(t, [0] * len(weeks))[wkey[w]] += 1
            notes_by_tag.setdefault(t, []).append({"date": d["date"], "title": d["title"], "path": d["path"]})
    trends = []
    for t, v in series.items():
        tot = sum(v)
        if tot < 2:
            continue
        recent, before = sum(v[-3:]), sum(v[-6:-3])
        trends.append({"tag": t, "v": v, "total": tot, "recent": recent,
                       "dir": "up" if recent > before else "down" if recent < before else "flat",
                       "new": before == 0 and sum(v[:-3]) == 0 and recent > 0,
                       "notes": sorted(notes_by_tag[t], key=lambda x: x["date"], reverse=True)[:30]})
    trends.sort(key=lambda x: (-x["recent"], -x["total"]))

    # ---- Speaking
    speaking = load_speaking(vault, days, today)
    seen_talk = set()
    for e in events:
        if e["talk"] and e["start"][:10] >= today.isoformat() and not e["follow"]:
            k = (e["start"][:10], e.get("project") or e["title"])
            if k in seen_talk:
                continue
            seen_talk.add(k)
            proj = next((p for p in projects if p["name"] == e.get("project")), None)
            speaking["upcoming"].append({"start": e["start"], "title": e["title"], "loc": e["loc"],
                                         "project": e.get("project"),
                                         "slides": proj["slides"][:3] if proj else []})

    # ---- Kalender als Markdown fuer Routinen und iPhone (nur bei Live-Daten)
    if cal["source"] == "Outlook live" and cfg.get("calendar_export", True):
        export_calendar(vault, events, today)

    # ---- Woche / Kapazitaet / Nachbereitung
    cap = capacity(events, today, cfg)
    followups = missing_followups(events, days, today)

    veranstaltungen = load_events(vault, events, today, (today + dt.timedelta(days=60)).isoformat())

    # ---- News: Feeds aus Quellen.md, bewertet nach Kunden, Personen, Themen
    news = build_news(vault, insts["inst"], insts["people"], proj_inst, today)
    try:
        export_news(vault, news, today)
    except Exception as ex:
        print("News-Export:", ex)
    for p in preps:
        ks = set(p["inst"]) | set((p["project"] or {}).get("inst", []))
        names = {x["name"] for x in p["persons"]}
        hits = [i for i in news["items"] if i["level"] == "kunde"
                and (set(i["kunden"]) & ks or set(i["personen"]) & names)]
        recent = (today - dt.timedelta(days=60)).isoformat()
        hits.sort(key=lambda i: (bool(set(i["personen"]) & names), (i["date"] or "") >= recent,
                                 i["score"] if (i["date"] or "") < recent else 0, i["date"] or ""), reverse=True)
        p["news"] = [{k: i.get(k) for k in ("id", "title", "link", "source", "via", "date", "level", "kunden", "personen", "themen")}
                     for i in hits[:5]]
    month_ago = (today - dt.timedelta(days=45)).isoformat()
    news["items"] = [i for i in news["items"] if (i.get("date") or "")[:10] >= month_ago or i["level"] == "kunde"][:900]

    graph = build_graph(projects, contacts, insts)
    ahead = build_ahead(events, projects, proj_inst, today)
    ahead_themes = build_ahead_themes(events, projects, insts, contacts, hide_tags, today)

    LAST["days"] = [dict(x) for x in days]          # fuer die Desktop-App: Daily Notes mit Text und Tags
    LAST["hide_tags"] = hide_tags
    LAST["projects"] = projects                     # Workplace: alle Projekte mit Ordner, Aufgaben, Kontakten
    LAST["contacts"] = contacts
    for d in days:
        d.pop("_body", None)
        d.pop("todos", None)
    return {
        "institutions": insts["inst"], "institutions_path": insts["path"], "graph": graph, "ahead": ahead, "ahead_themes": ahead_themes,
        "generated": now.isoformat(timespec="seconds"), "today": today.isoformat(),
        "vault_name": cfg["vault_name"], "calendar": cal,
        "plan_week": {"end": plan_week_end(today).isoformat(), "kw": (plan_week_end(today)).isocalendar()[1]}, "events": events,
        "projects": projects, "todos": todos, "contacts": contacts, "preps": preps,
        "trends": {"weeks": [w[1] for w in weeks], "items": trends[:14]},
        "speaking": speaking, "inbox": load_inbox(vault),
        "briefings": load_claude_briefings(vault, today), "capacity": cap, "followups_missing": followups,
        "zusagen": load_zusagen(vault), "protocol": load_protocol(vault), "veranstaltungen": veranstaltungen, "news": news,
        "aeltere": sum(len(d["alt"]) for d in days), "daily_tage": cfg["daily_todo_days"],
        "daily": [{k: d[k] for k in ("date", "title", "path", "kontakte", "vortrag")} for d in days[-60:]],
        "build_ms": int((time.time() - t0) * 1000),
    }


def load_speaking(vault: Path, days, today):
    text = read(vault / PATHS["cockpit"] / "Speaking-Tracker.md")
    planned, per_year = [], {}
    section, year = None, None
    for line in text.splitlines():
        if line.startswith("## "):
            section, year = line[3:].strip(), None
            continue
        ym = re.match(r"^###\s+(\d{4})", line)
        if ym:
            year = ym.group(1)
            continue
        if not line.startswith("|") or re.match(r"^\|\s*-", line) or "Datum" in line:
            continue
        cells = [clean_md(c.replace("\\|", "|")) for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
        if section and section.startswith("Geplant") and len(cells) >= 2:
            planned.append({"date": cells[0], "title": cells[1], "ort": cells[2] if len(cells) > 2 else ""})
        elif year:
            per_year[year] = per_year.get(year, 0) + 1

    def ahead(s):
        m = re.match(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", s)
        if m:
            return dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1))) >= today
        m = re.match(r"([A-Za-zäÄ]+)\s+(\d{4})", s)
        if m and m.group(1).lower() in MONTHS:
            return (int(m.group(2)), MONTHS.index(m.group(1).lower()) + 1) >= (today.year, today.month)
        return True
    talks = [{"date": d["date"], "title": d["veranstaltung"] or d["title"], "ort": d["ort"], "path": d["path"]}
             for d in days if d["vortrag"]]
    return {"planned": [p for p in planned if ahead(p["date"])], "per_year": per_year,
            "talks": talks[::-1][:20], "upcoming": []}


def strip_comments(s):
    return re.sub(r"<!--.*?-->", "", s, flags=re.S).strip()


SYSTEMDATEIEN = ("desktop.ini", "thumbs.db", ".ds_store")


def load_inbox(vault: Path):
    inbox = vault / PATHS["inbox"]
    res = {"braindump": [], "upload": [], "voice_pending": "", "voice_path": PATHS["inbox"] + "/Sprachnotizen.md",
           "braindump_path": PATHS["inbox"] + "/Brain Dump.md"}
    bd = read(inbox / "Brain Dump.md")
    if bd:
        _, body = frontmatter(bd)
        part = strip_comments(body.split("## ✅", 1)[0])
        out, offen = [], False
        for roh in part.splitlines():
            l = roh.strip()
            if offen and not l:             # Leerzeile: gehört dazu, wenn danach eingerückt weitergeht
                continue
            if offen and l and re.match(r"^(?:\t| {2,})", roh):      # eingerückte Zeilen gehören zum Eintrag darüber
                out[-1] += "\n" + l
                continue
            offen = False
            if l and l != "---" and not l.startswith("# ") and not l.startswith(("Wirf hier alles rein", "Schnell festgehaltene Gedanken")):
                out.append(l)
                offen = True
        res["braindump"] = out[:500]
    up = inbox / "Inbox Upload"
    if up.exists():
        # oberste Ebene: Dateien und Ordner (mit Anzahl Dateien darin), statt einer gekappten Liste aller Dateien
        top = []
        for p in sorted(up.iterdir(), key=lambda x: x.name.lower()):
            if p.name.startswith(".") or p.name == "_to_delete" or p.name.lower() in SYSTEMDATEIEN:
                continue
            n = sum(1 for f in p.rglob("*") if f.is_file() and f.name.lower() not in SYSTEMDATEIEN) if p.is_dir() else 1
            if p.is_dir() and not n:      # leerer Ordner (nach dem Einsortieren): zählt nicht als offener Eintrag
                continue
            top.append({"name": p.name, "dir": p.is_dir(), "n": n})
        res["upload_top"] = top
        # Übersicht aller Dateien, auch in Unterordnern (bisher wirkten Dateien in Ordnern verschwunden)
        alle = []
        for p in sorted(up.rglob("*"), key=lambda x: str(x).lower()):
            rel = p.relative_to(up)
            if not p.is_file() or p.name.lower() in SYSTEMDATEIEN or any(x.startswith(".") or x == "_to_delete" for x in rel.parts):
                continue
            alle.append({"rel": rel.as_posix(), "top": rel.parts[0], "kb": max(1, p.stat().st_size // 1024)})
            if len(alle) >= 400:
                break
        res["upload_all"] = alle
        res["upload"] = [t["name"] for t in top]
        res["upload_files"] = sum(t["n"] for t in top)
    sv = read(inbox / "Sprachnotizen.md")
    m = re.search(r"##\s*📥[^\n]*\n(.*?)(?:\n---|\n##\s*✅|$)", sv, re.S)
    if m:
        res["voice_pending"] = strip_comments(m.group(1))[:2000]
    res["klaeren_path"] = PATHS["inbox"] + "/Klären.md"       # Namen und Hinweise, die noch niemandem zugeordnet sind (schreibt meist die KI)
    lines = [l.strip() for l in strip_comments(frontmatter(read(inbox / "Klären.md"))[1]).splitlines()]
    res["klaeren"] = [clean_md(l) for l in lines if l and not re.match(r"#|-{3,}$|[-*]\s+\[[xX]\]|Namen und Hinweise, die noch niemandem", l)][:100]
    return res


SPECIAL = ("Zusagen.md", "Protokoll Routinen.md")


def load_claude_briefings(vault: Path, today):
    d = vault / PATHS["cockpit"] / "Briefings"
    files = [f for f in d.rglob("*.md") if f.name not in SPECIAL] if d.is_dir() else []
    files += list((vault / PATHS["daily"]).glob("*Wochenbriefing*.md"))
    cut = (today - dt.timedelta(days=21)).isoformat()
    out = []
    for f in files:
        m = DATE_IN_NAME.search(f.name)
        fm, body = frontmatter(read(f))
        date = str(fm.get("date", "")) or (m.group(1) if m else mdate(f).date().isoformat())
        typ = str(fm.get("typ", "")) or ("wochenbriefing" if "Wochenbriefing" in f.name else "")
        if date < cut and typ != "wochenbriefing":
            continue
        out.append({"name": f.stem, "path": f.relative_to(vault).as_posix(), "typ": typ.lower(),
                    "date": date, "termin": str(fm.get("termin", "")).replace(" ", "T"),
                    "event": str(fm.get("event", "")), "von": str(fm.get("von", "")), "bis": str(fm.get("bis", "")),
                    "schlagzeile": str(fm.get("schlagzeile", "")),
                    "mtime": mdate(f).isoformat(timespec="minutes"), "body": body[:30000]})
    out.sort(key=lambda x: (x["date"], x["mtime"]), reverse=True)
    return out[:40]


ZUSAGE_RE = re.compile(r"^\s*[-*]\s+\[( |x|X)\]\s+\*\*(.+?)\s*(?:→|->)\s*(.+?):\*\*\s*(.+)$")


def load_zusagen(vault: Path):
    """Zusagen.md, gepflegt von der Morgen-Routine: '- [ ] **Ich → Name:** Text · seit dd.mm. · [[Quelle]]'."""
    f = vault / PATHS["cockpit"] / "Briefings" / "Zusagen.md"
    text = read(f)
    if not text:
        return {"path": None, "items": [], "stand": None}
    fm, body = frontmatter(text)
    off = fm_offset(text)
    items = []
    for i, line in enumerate(body.splitlines()):
        m = ZUSAGE_RE.match(line)
        if not m:
            continue
        a, b, rest = m.group(2).strip(), m.group(3).strip(), m.group(4)
        mine = a.lower() in {"ich"} | {n.lower() for n in SELF_NAMES}
        src = WIKI_RE.search(rest)
        since = re.search(r"seit\s+(\d{1,2}\.\d{1,2}\.(?:\d{2,4})?)", rest)
        due = re.search(r"(?:bis|fällig)\s+(\d{1,2}\.\d{1,2}\.(?:\d{2,4})?)", rest)
        txt = clean_md(re.sub(r"\s*·\s*(seit|bis|fällig)\s+[\d.]+", "", WIKI_RE.sub("", rest))).strip(" ·")
        txt, _, note = (x.strip() for x in re.sub(r"\s*·\s*Hinweis:\s*", "\0", txt, count=1).partition("\0"))
        items.append({"done": m.group(1) != " ", "mine": mine, "person": b if mine else a, "text": txt, "note": note,
                      "since": since.group(1) if since else None, "due": due.group(1) if due else None,
                      "src": src.group(1) if src else None, "path": f.relative_to(vault).as_posix(),
                      "line": i + 1 + off, "raw": line,
                      "id": hashlib.sha1(("z" + line).encode("utf-8")).hexdigest()[:12]})
    return {"path": f.relative_to(vault).as_posix(), "items": items, "stand": str(fm.get("stand", ""))}


TYPES = ("land", "kommune", "verband", "firma", "forschung", "team")


def md_table(body, heading):
    """Zeilen einer Markdown-Tabelle unter '## <heading>' als Zellenlisten."""
    m = re.search(r"^##\s+" + re.escape(heading) + r"\s*$(.*?)(?=^##\s|\Z)", body, re.M | re.S)
    if not m:
        return []
    rows = []
    for line in m.group(1).splitlines():
        line = line.strip()
        if not line.startswith("|") or re.match(r"^\|\s*:?-", line):
            continue
        cells = [clean_md(c.replace("\\|", "|")).strip() for c in re.split(r"(?<!\\)\|", line.strip("|"))]
        rows.append(cells)
    return rows[1:] if rows else []


def load_institutions(vault: Path):
    """Institutions and people of an older folder without a database. With a database they stand there and nowhere else."""
    if WORKPLACE and (vault / "System" / "kern.db").is_file():
        return {"path": None, "inst": {}, "people": {}}
    text = read(vault / PATHS["cockpit"] / "Institutionen.md")
    if not text:
        return {"path": None, "inst": {}, "people": {}}
    _, body = frontmatter(text)
    inst, people = {}, {}
    for c in md_table(body, "Institutionen"):
        if len(c) < 3 or not c[0]:
            continue
        typ = c[2].lower().strip()
        inst[c[0]] = {"k": c[0], "name": c[1], "typ": typ if typ in TYPES else "sonstige",
                      "projects": [x.strip() for x in (c[3] if len(c) > 3 else "").split(",") if x.strip()]}
    for c in md_table(body, "Personen"):
        if len(c) < 2 or not c[0]:
            continue
        roles = []
        for part in (c[3] if len(c) > 3 else "").split(";"):
            part = part.strip()
            if not part:
                continue
            pr, _, role = part.partition(":")
            roles.append({"project": pr.strip(), "role": role.strip()})
        people[c[0]] = {"k": c[1] if c[1] in inst else None, "funktion": c[2] if len(c) > 2 else "", "roles": roles}
    return {"path": PATHS["cockpit"] + "/Institutionen.md", "inst": inst, "people": people}


def load_protocol(vault: Path):
    text = read(vault / PATHS["cockpit"] / "Briefings" / "Protokoll Routinen.md")
    _, body = frontmatter(text)
    lines = [l for l in body.splitlines() if l.strip().startswith("- ")]
    return lines[-25:][::-1]


# ======================================================================= Veranstaltungen
EV_STATUS = ("vortrag", "dabei", "geplant", "interessant", "nein")
EV_FEED_TTL = 6 * 3600
_feeds = {}            # url -> {"t": zeit, "items": [...], "err": text, "busy": bool}
_feeds_lock = threading.Lock()
EV_STOP = set("der die das und für fur von mit ohne im in am an auf aus zum zur des den dem ein eine einer "
              "live online konferenz kongress messe forum tag tage 2025 2026 2027 2028 berlin sccon26".split())
EV_STATES = {"bayern", "berlin", "hamburg", "bremen", "hessen", "sachsen", "thüringen", "brandenburg", "saarland",
             "niedersachsen", "schleswig-holstein", "rheinland-pfalz", "nordrhein-westfalen", "baden-württemberg",
             "mecklenburg-vorpommern", "sachsen-anhalt", "deutschland"}
# Rückfallwert ohne eigene Themen: nur Netzwerktreffen, alles andere richtet sich nach den Themen des Nutzers
EV_THEMES = [("Netzwerk", r"barcamp|netzwerk|friends|community|stammtisch")]


# Art einer Veranstaltung: zuerst aus den Kategorien des Feeds, sonst aus dem Titel. „Aktionstag“ zählt als Konferenz.
EV_ARTS = [("Wahlen", r"\b(wahlen|wahltag|wahlabend|wahlkampf|\w*(tags|kommunal|europa|meister|landrats|bezirks|rats)wahl(en)?)\b"),
           ("Messe", r"messe\b|\bexpo\b|ausstellung|\bfair\b"),
           ("Workshop", r"workshop|werkstatt|hackathon|\blab\b|schulung|training|bootcamp"),
           ("Konferenz", r"\b(?!(diens|mon|sams|sonn|frei|donners|mitt|feier|geburts|wochen|all|land|bundes|kreis|reichs|nachmit|vormit)tag)\w+tag\b|aktionstag|konferenz|kongress|convention|summit|gipfel|tagung|symposium|fachtag|forum|conference"),
           ("Vortrag", r"vortrag|webinar|live.?stream|keynote|vorlesung|\btalk\b|seminar|lesung|impuls|podcast"),
           ("Infoveranstaltung", r"info(rmations)?(veranstaltung|abend|tag|termin)|sprechstunde|vorstellung"),
           ("Netzwerk", r"netzwerk|barcamp|stammtisch|meetup|friends|community|empfang|politischer abend|treffen")]


def ev_art(cats, title, desc=""):
    for txt in [" ".join(cats or []), title or "", desc or ""]:
        for name, rx in EV_ARTS:
            if txt and re.search(rx, txt, re.I):
                return name
    return ""


def ev_format(ort, cats, title):
    txt = " ".join([ort or "", " ".join(cats or []), title or ""])
    if re.search(r"hybrid", txt, re.I):
        return "hybrid"
    if re.search(r"\bonline\b|virtuell|webinar|livestream|digital(es)? (event|format)|zoom|teams", txt, re.I):
        return "online"
    return "vorort" if (ort or "").strip() else ""


def ev_tokens(s):
    s = re.sub(r"\[\[[^\]]*\]\]|https?://\S+", " ", (s or "").lower())
    return {w for w in re.findall(r"[a-zäöüß0-9][a-zäöüß0-9\-]{3,}", s) if w not in EV_STOP}


def ev_sim(a, b):
    ta, tb = ev_tokens(a), ev_tokens(b)
    if not ta or not tb:
        return 0, 0
    n = len(ta & tb)
    return n, n / min(len(ta), len(tb))


def ev_short_loc(loc):
    loc = unesc(loc or "")
    if re.search(r"internet|online", loc, re.I):
        return "online"
    parts = [p.strip() for p in loc.split(",") if p.strip()]
    keep = [p for p in parts if not re.search(r"\d", p) and p.lower() not in EV_STATES]
    if not keep:
        return parts[0] if parts else ""
    first, last = keep[0], keep[-1]
    return first if last.lower() in first.lower() else first + ", " + last


def parse_event_feed(text):
    from urllib.parse import unquote
    text = re.sub(r"\r?\n[ \t]", "", text)
    out = []
    for blk in re.findall(r"BEGIN:VEVENT\r?\n(.*?)END:VEVENT", text, re.S):
        props = {}
        for line in blk.splitlines():
            if ":" not in line:
                continue
            head, val = line.split(":", 1)
            name, _, params = head.partition(";")
            props.setdefault(name, (params, val))
        if "DTSTART" not in props or props.get("STATUS", ("", ""))[1].strip().upper() == "CANCELLED":
            continue
        s, allday = parse_dt(props["DTSTART"][1], props["DTSTART"][0])
        if not s:
            continue
        e = parse_dt(props["DTEND"][1], props["DTEND"][0])[0] if "DTEND" in props else None
        e = e or s
        end_d = (e - dt.timedelta(days=1)).date() if allday and e > s else e.date()
        org = re.search(r'CN="?([^":;]+)', props.get("ORGANIZER", ("", ""))[0])
        cats = [unesc(c) for c in re.split(r"(?<!\\),", props.get("CATEGORIES", ("", ""))[1]) if c.strip()]
        out.append({"von": s.date().isoformat(), "bis": max(end_d, s.date()).isoformat(),
                    "zeit": None if allday else s.strftime("%H:%M") + ("–" + e.strftime("%H:%M") if e > s else ""),
                    "title": unesc(props.get("SUMMARY", ("", ""))[1]) or "(ohne Titel)",
                    "ort": ev_short_loc(props.get("LOCATION", ("", ""))[1]),
                    "veranstalter": unquote(org.group(1)).strip() if org else "",
                    "link": props.get("URL", ("", ""))[1].strip(), "cats": cats,
                    "desc": unesc(props.get("DESCRIPTION", ("", ""))[1])[:420]})
    return out


def _fetch_feed(url):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 Workplace"})
        with urllib.request.urlopen(req, timeout=20) as r:
            items = parse_event_feed(r.read().decode("utf-8", errors="ignore"))
        with _feeds_lock:
            _feeds[url].update(t=time.time(), items=items, err=None, busy=False)
    except Exception as ex:
        with _feeds_lock:
            _feeds[url].update(t=time.time(), err=str(ex)[:200], busy=False)


def feed_items(urls):
    """Liefert den Zwischenstand der Feeds sofort und holt veraltete im Hintergrund neu."""
    out, info = [], []
    for url in urls:
        with _feeds_lock:
            f = _feeds.setdefault(url, {"t": 0, "items": [], "err": None, "busy": False})
            stale = time.time() - f["t"] > EV_FEED_TTL
            if stale and not f["busy"]:
                f["busy"] = True
                threading.Thread(target=_fetch_feed, args=(url,), daemon=True).start()
            out += [dict(x, feed=url) for x in f["items"]]
            info.append({"url": url, "count": len(f["items"]), "err": f["err"], "loading": f["busy"] and not f["items"],
                         "stand": dt.datetime.fromtimestamp(f["t"]).isoformat(timespec="minutes") if f["t"] else None})
    return out, info


def split_row(line):
    return [c.strip() for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def ev_table(text):
    """Findet die Tabelle unter '## Veranstaltungen': Kopfzeile, Zeilen mit Zeilennummer."""
    lines = text.split("\n")
    start = next((i for i, l in enumerate(lines) if re.match(r"^##\s+Veranstaltungen\s*$", l.strip())), None)
    if start is None:
        return None, [], start, lines
    header, rows = None, []
    for i in range(start + 1, len(lines)):
        l = lines[i].rstrip("\r")
        if l.startswith("## "):
            break
        if not l.strip().startswith("|"):
            if header and rows and l.strip():
                break
            continue
        if re.match(r"^\|\s*:?-", l.strip()):
            continue
        cells = split_row(l)
        if header is None:
            header = [c.lower() for c in cells]
            continue
        rows.append((i, l, cells))
    return header, rows, start, lines


def valid_iso(s):
    """'JJJJ-MM-TT' zurück, wenn es ein echtes Datum ist, sonst None (z. B. 2026-02-30, 2026-12-32)."""
    try:
        return dt.date.fromisoformat(str(s or "").strip()[:10]).isoformat()
    except ValueError:
        return None


def ev_date(s):
    s = (s or "").strip()
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return valid_iso(s), False
    m = re.fullmatch(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", s)
    if m:
        return valid_iso("%s-%02d-%02d" % (m.group(3), int(m.group(2)), int(m.group(1)))), False
    m = re.fullmatch(r"(\d{4})-(\d{2})", s)
    if m:
        return valid_iso(s + "-01"), True
    return None, False


def region_and_themes(vault: Path):
    """Region (Filter) und Event-Themen aus Quellen.md › Suchbegriffe. Ohne Angaben: allgemeine Themen, keine Region."""
    try:
        t = load_news_terms(vault, {})
    except Exception:
        t = {"region": [], "themen": []}
    reg = topics.Region(t["region"], lambda w: re.compile(re.escape(w), re.I), loose=True)
    th = [(x["name"], "|".join(term_pattern(w) for w in x["terms"])) for x in t["themen"] if x["terms"]]
    return reg.name, reg or None, th + EV_THEMES


def load_events(vault: Path, cal_events, today, cal_until):
    region_name, ev_region, ev_themes = region_and_themes(vault)
    text = read(vault / EV_FILE)
    if not text:
        return {"path": None, "items": [], "feeds": [], "region": region_name}
    header, rows, _, _ = ev_table(text)
    col = lambda name: next((i for i, h in enumerate(header or []) if h.startswith(name)), None)
    ix = {k: col(k) for k in ("von", "bis", "veranstaltung", "ort", "veranstalter", "bezug", "status", "link", "notiz", "art")}
    get = lambda cells, k: cells[ix[k]].replace("\\|", "|").strip() if ix[k] is not None and ix[k] < len(cells) else ""
    items = []
    for i, raw, cells in rows:
        von, open_ = ev_date(get(cells, "von"))
        title = clean_md(get(cells, "veranstaltung"))
        if not von or not title:
            continue
        bis = ev_date(get(cells, "bis"))[0] or von
        if open_:
            bis = von
        bezug_raw = get(cells, "bezug")
        links = [{"path": m.group(1).strip() + ".md", "label": (m.group(2) or Path(m.group(1)).name).strip()}
                 for m in WIKI_RE.finditer(bezug_raw)]
        notiz_raw = get(cells, "notiz")
        links += [{"path": m.group(1).strip() + ".md", "label": (m.group(2) or Path(m.group(1)).name).strip()}
                  for m in WIKI_RE.finditer(notiz_raw)]
        status = get(cells, "status").lower()
        items.append({"src": "liste", "line": i + 1, "raw": raw, "von": von, "bis": max(bis, von), "open": open_,
                      "title": title, "ort": clean_md(get(cells, "ort")), "veranstalter": clean_md(get(cells, "veranstalter")),
                      "bezug": clean_md(bezug_raw), "links": links, "status": status if status in EV_STATUS else "",
                      "link": get(cells, "link"), "notiz": clean_md(notiz_raw), "zeit": None, "cats": [], "desc": "",
                      "art_set": clean_md(get(cells, "art"))})
    # Feeds aus dem Abschnitt '## Feeds'
    fm = re.search(r"^##\s+Feeds\s*$(.*?)(?=^##\s|\Z)", text, re.M | re.S)
    urls = re.findall(r"https?://[^\s)>\]]+", fm.group(1)) if fm else []
    fitems, finfo = feed_items(urls)
    seen = []
    for f in sorted(fitems, key=lambda x: x["von"]):
        if f["bis"] < today.isoformat() or any(c.lower() == "fun" for c in f["cats"]):
            continue
        dup = None
        for it in items + seen:
            if f["link"] and it.get("link") and f["link"].rstrip("/") == it["link"].rstrip("/"):
                dup = it
                break
            n, r = ev_sim(f["title"], it["title"])
            overlap = it["open"] and f["von"][:7] == it["von"][:7] or (f["von"] <= it["bis"] and it["von"] <= f["bis"])
            if overlap and n >= 2 and r >= 0.5:
                dup = it
                break
        if dup:
            if not dup.get("zeit") and f["zeit"] and dup["von"] == f["von"]:
                dup["zeit"] = f["zeit"]
            if not dup.get("desc"):
                dup["desc"] = f["desc"]
            continue
        seen.append(dict(f, src="feed", status="", line=None, raw=None, open=False, bezug="", links=[], notiz=""))
    items += seen
    # Abgleich mit dem Kalender
    cal_by_day = {}
    for e in cal_events:
        cal_by_day.setdefault(e["start"][:10], []).append(e)
    t_iso = today.isoformat()
    for it in items:
        txt = " ".join([it["title"], it["bezug"], it["notiz"], it["veranstalter"], it["ort"], " ".join(it["cats"]), it["desc"]])
        it["themes"] = [n for n, rx in ev_themes if re.search(rx, txt, re.I)][:4]
        it["art"] = it.pop("art_set", "") or ev_art(it["cats"], it["title"], it["desc"][:200])
        it["format"] = ev_format(it["ort"], it["cats"], it["title"])
        it["nds"] = bool(ev_region and ev_region.search(" ".join([it["title"], it["ort"], it["veranstalter"]])))
        it["past"] = it["bis"] < t_iso
        it["in_cal"], it["conflicts"] = None, []
        if it["open"] or it["von"] > cal_until or it["past"]:
            continue
        d = dt.date.fromisoformat(it["von"])
        hit, confl = False, []
        while d.isoformat() <= it["bis"]:
            for e in cal_by_day.get(d.isoformat(), []):
                n, r = ev_sim(it["title"], e["title"])
                if n >= 2 or (n >= 1 and r >= 0.5 and len(ev_tokens(it["title"])) <= 2):
                    hit = True
                elif (e.get("meeting") or e.get("talk")) and not e.get("follow") and not e.get("recurring"):
                    if it["zeit"]:
                        a, b = it["zeit"][:5], (it["zeit"][6:11] or "23:59")
                        if not (e["start"][11:16] < b and e["end"][11:16] > a):
                            continue
                    confl.append({"day": d.isoformat(), "time": "" if e["allday"] else e["start"][11:16],
                                  "title": e["title"]})
            d += dt.timedelta(days=1)
        it["in_cal"] = hit
        it["conflicts"] = [] if hit else confl[:4]
    # Programmpunkte am Rande eines Events, bei dem du ohnehin bist (z. B. ein Community-Treffen auf einer Fachmesse)
    attended = [x for x in items if x["status"] in ("dabei", "vortrag") and not x["open"]]
    for it in items:
        it["during"] = None
        if it["status"] in ("dabei", "vortrag") or it["past"]:
            continue
        for a in attended:
            if a["von"] <= it["von"] <= a["bis"] and ev_sim(it["ort"], a["ort"])[0] >= 1:
                it["during"] = a["title"]
                it["conflicts"] = [c for c in it["conflicts"] if c["time"]
                                   if not any(e["title"] == c["title"] and e["start"][11:16] == c["time"] and
                                              (dt.datetime.fromisoformat(e["end"]) - dt.datetime.fromisoformat(e["start"])).seconds >= 6 * 3600
                                              for e in cal_by_day.get(c["day"], []))]
                break
    items.sort(key=lambda x: (x["von"], x["src"] != "liste", x["title"]))
    return {"path": EV_FILE, "items": [x for x in items if not x["past"] or x["bis"] >= (today - dt.timedelta(days=14)).isoformat()],
            "feeds": finfo, "status_values": list(EV_STATUS), "region": region_name}


# ======================================================================= News
NEWS_DB = DATA_DIR / "data" / "news.json"
NEWS_TTL = 3 * 3600            # Feeds alle 3 Stunden
NEWS_DISCOVER_TTL = 7 * 86400  # Webseiten ohne Feed einmal pro Woche neu pruefen
NEWS_KEEP_DAYS = 200
NEWS_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36 Workplace"
_news = {"loaded": False, "items": {}, "src": {}, "busy": False, "force": False}
_news_lock = threading.Lock()


def news_db_load():
    if _news["loaded"]:
        return
    try:
        j = json.loads(NEWS_DB.read_text(encoding="utf-8"))
        _news["items"], _news["src"] = j.get("items", {}), j.get("src", {})
    except Exception:
        pass
    _news["loaded"] = True


def news_db_save():
    NEWS_DB.parent.mkdir(exist_ok=True)
    cutoff = (dt.date.today() - dt.timedelta(days=NEWS_KEEP_DAYS)).isoformat()
    with _news_lock:
        _news["items"] = {k: v for k, v in _news["items"].items() if v.get("date", "")[:10] >= cutoff}
        data = json.dumps({"items": _news["items"], "src": _news["src"]}, ensure_ascii=False)
    tmp = NEWS_DB.with_suffix(".tmp")
    tmp.write_text(data, encoding="utf-8")
    safe_replace(tmp, NEWS_DB)


def load_news_sources(vault: Path):
    """Alle Tabellen in Quellen.md mit den Spalten Quelle/Art/Adresse."""
    text = read(vault / NEWS_FILE)
    out, section = [], ""
    header = None
    for line in text.split("\n"):
        l = line.strip()
        if l.startswith("## "):
            section, header = l[3:].strip(), None
            continue
        if not l.startswith("|") or re.match(r"^\|\s*:?-", l):
            if not l.startswith("|"):
                header = None
            continue
        cells = split_row(l)
        if header is None:
            header = [c.lower() for c in cells]
            continue
        g = lambda k: next((cells[i] for i, h in enumerate(header) if h.startswith(k) and i < len(cells)), "").strip()
        url = re.search(r"https?://\S+", g("adresse") or "")
        if not g("quelle") or not url or g("status").strip().lower() in ("aus", "pausiert"):
            continue
        out.append({"name": clean_md(g("quelle").replace("\\|", "|")), "art": g("art").lower(), "url": url.group(0).rstrip("|").strip(),
                    "bezug": clean_md(g("bezug").replace("\\|", "|")), "section": section, "status": g("status")})
    return out


def load_news_terms(vault: Path, insts):
    """Suchbegriffe aus Quellen.md: Kunden (mit Kuerzel), Themen, Region, Politik, Ausblenden, Suche."""
    text = read(vault / NEWS_FILE)
    m = re.search(r"^##\s+Suchbegriffe\s*$(.*?)(?=^##\s|\Z)", text, re.M | re.S)
    out = {"kunden": [], "themen": [], "region": [], "politik": [], "ausblenden": [], "suche": []}
    sub = ""
    split = lambda x: [t.strip() for t in x.split(",") if t.strip()]
    for line in (m.group(1) if m else "").split("\n"):
        l = line.strip()
        if l.startswith("### "):
            sub = l[4:].strip().lower()
            continue
        mm = re.match(r"^[-*]\s+\*\*(.+?)\*\*\s*(.*)$", l)
        if not mm or not sub:   # Erklärtext über den ### Abschnitten ist keine Begriffsliste
            continue
        head, rest = mm.group(1).strip().rstrip(":"), mm.group(2).strip()
        if sub.startswith("kunde"):
            label, _, terms = rest.partition(":")
            name = label.strip() or (insts.get(head, {}).get("name") or head)
            out["kunden"].append({"k": head, "name": name, "terms": split(terms)})
        else:
            key = "region" if sub.startswith("region") else "politik" if sub.startswith("politik") else \
                "ausblenden" if sub.startswith("ausblend") else "suche" if sub.startswith("suche") else "themen"
            out[key].append({"name": head, "terms": split(rest.lstrip(":"))})
    return out


def term_exact(t):
    # Abkuerzungen in Grossbuchstaben (OZG, KRITIS, NIS2) nur in genau dieser Schreibweise und als ganzes Wort
    return bool(len(t) <= 8 and t.upper() == t and re.search(r"[A-ZÄÖÜ]", t))


def term_rx(term):
    parts = [t.strip() for t in re.split(r"\s\+\s", term.strip()) if t.strip()]
    if len(parts) > 1:         # „Kita + Inklusion“: beide Wörter kommen vor, egal wo
        return re.compile(r"\A" + "".join(r"(?=[\s\S]*(?%si:%s))" % ("-" if term_exact(t) else "", _word_pattern(t)) for t in parts), re.I)
    t = parts[0] if parts else ""
    return re.compile(_word_pattern(t), 0 if term_exact(t) else re.I)


def _word_pattern(t):
    return r"(?<![\wÄÖÜäöüß])" + re.escape(t) + (r"(?![\wÄÖÜäöüß])" if len(t) <= 5 or term_exact(t) else "")


def term_pattern(term):
    """Suchbegriff als Muster für Veranstaltungen (ohne Wortgrenzen)."""
    parts = [t.strip() for t in re.split(r"\s\+\s", term) if t.strip()]
    return re.escape(term) if len(parts) < 2 else r"\A" + "".join(r"(?=[\s\S]*%s)" % re.escape(t) for t in parts)


def strip_html(s):
    import html as _h
    s = re.sub(r"<!\[CDATA\[(.*?)\]\]>", r"\1", s or "", flags=re.S)
    s = _h.unescape(s)
    s = re.sub(r"<script.*?</script>|<style.*?</style>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", _h.unescape(s)).strip()


def parse_feed_date(s):
    s = strip_html(s)
    if not s:
        return None
    try:
        from email.utils import parsedate_to_datetime
        d = parsedate_to_datetime(s)
        if d.tzinfo:
            d = d.astimezone().replace(tzinfo=None)
        return d.isoformat(timespec="minutes")
    except Exception:
        pass
    try:
        d = dt.datetime.fromisoformat(s.replace("Z", "+00:00")[:25])
        if d.tzinfo:
            d = d.astimezone().replace(tzinfo=None)
        return d.isoformat(timespec="minutes")
    except Exception:
        m = re.match(r"(\d{4}-\d{2}-\d{2})", s)
        return m.group(1) + "T00:00" if m else None


def parse_news_feed(text):
    """RSS 2.0, RDF und Atom, tolerant gegen kaputtes XML (per regulaerer Ausdruecke)."""
    def tag(blk, *names):
        for n in names:
            m = re.search(r"<%s(?:\s[^>]*)?>(.*?)</%s>" % (n, n), blk, re.S | re.I)
            if m:
                return m.group(1)
        return ""
    items = []
    blocks = re.findall(r"<item\b[^>]*>(.*?)</item>", text, re.S | re.I)
    atom = not blocks
    if atom:
        blocks = re.findall(r"<entry\b[^>]*>(.*?)</entry>", text, re.S | re.I)
    for b in blocks[:60]:
        title = strip_html(tag(b, "title"))
        if atom:
            lm = re.search(r"<link[^>]*rel=[\"']alternate[\"'][^>]*href=[\"']([^\"']+)", b) or \
                re.search(r"<link[^>]*href=[\"']([^\"']+)", b)
            link = lm.group(1) if lm else ""
        else:
            link = strip_html(tag(b, "link")) or strip_html(tag(b, "guid"))
        summary = strip_html(tag(b, "description", "summary", "content:encoded", "content", "itunes:summary"))
        date = parse_feed_date(tag(b, "pubDate", "dc:date", "published", "updated"))
        via = strip_html(tag(b, "source"))
        if via and title.endswith(" - " + via):
            title = title[: -len(via) - 3].strip()
        if title:
            items.append({"title": title[:300], "link": link.strip(), "summary": summary[:600], "date": date, "via": via})
    return items


def http_get(url, limit=3_000_000):
    req = urllib.request.Request(url, headers={"User-Agent": NEWS_UA, "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, text/html;q=0.8, */*;q=0.5",
                                               "Accept-Language": "de-DE,de;q=0.9"})
    with urllib.request.urlopen(req, timeout=20) as r:
        raw = r.read(limit)
        ctype = r.headers.get("Content-Type", "")
        final = r.geturl()
    m = re.search(r"charset=([\w-]+)", ctype)
    enc = m.group(1) if m else "utf-8"
    try:
        return raw.decode(enc, errors="ignore"), ctype, final
    except LookupError:
        return raw.decode("utf-8", errors="ignore"), ctype, final


def is_feed(text, ctype):
    head = text[:600].lower()
    return "xml" in ctype and ("<rss" in text[:3000].lower() or "<feed" in text[:3000].lower() or "<rdf" in text[:3000].lower()) \
        or head.lstrip().startswith(("<?xml", "<rss", "<feed"))


def discover_feed(page_url, html_text):
    from urllib.parse import urljoin
    for m in re.finditer(r"<link\b[^>]*>", html_text[:200000], re.I):
        t = m.group(0)
        if re.search(r"rel=[\"']?alternate", t, re.I) and re.search(r"type=[\"']?application/(rss|atom)\+xml", t, re.I):
            h = re.search(r"href=[\"']([^\"']+)", t)
            if h and not re.search(r"comments", h.group(1), re.I):
                return urljoin(page_url, h.group(1))
    return None


def refresh_source(s):
    """Holt eine Quelle. Merkt sich bei Webseiten den gefundenen Feed."""
    url = s["url"]
    st = _news["src"].setdefault(url, {})
    now = time.time()
    feed_url = st.get("feed") or (url if s["art"] in ("rss", "podcast") else None)
    try:
        if not feed_url:
            if st.get("mode") == "web" and now - st.get("checked", 0) < NEWS_DISCOVER_TTL:
                return
            text, ctype, final = http_get(url)
            if is_feed(text, ctype):
                feed_url, items_text = url, text
            else:
                feed_url = discover_feed(final, text)
                if not feed_url:
                    st.update(mode="web", checked=now, t=now, err=None, count=0)
                    return
                items_text = http_get(feed_url)[0]
        else:
            text, ctype, final = http_get(feed_url)
            if not is_feed(text, ctype):
                found = discover_feed(final, text)
                if not found:
                    st.update(mode="web", checked=now, t=now, err=None, count=0, feed=None)
                    return
                feed_url = found
                text = http_get(feed_url)[0]
            items_text = text
        items = parse_news_feed(items_text)
        fetched = dt.datetime.now().isoformat(timespec="minutes")
        with _news_lock:
            for it in items:
                key = hashlib.sha1((it["link"] or it["title"]).encode("utf-8")).hexdigest()[:14]
                old = _news["items"].get(key)
                if old and not old.get("bg") and s.get("bg"):
                    continue  # schon aus einer normalen Quelle bekannt
                _news["items"][key] = dict(it, id=key, source=s["name"], source_url=url, bezug=s["bezug"], art=s["art"], bg=bool(s.get("bg")),
                                           date=it["date"] or (old or {}).get("date") or fetched,
                                           first_seen=(old or {}).get("first_seen") or fetched)
        st.update(mode="feed", feed=feed_url, t=now, checked=now, err=None, count=len(items),
                  newest=max([i["date"] or "" for i in items], default=None))
    except Exception as ex:
        st.update(t=now, checked=now, err=str(ex)[:160])


def news_worker(sources):
    try:
        news_db_load()
        for s in sources:
            st = _news["src"].get(s["url"], {})
            if _news["force"] or time.time() - st.get("t", 0) > s.get("ttl", NEWS_TTL):
                refresh_source(s)
        news_db_save()
    finally:
        _news["busy"] = False
        _news["force"] = False


def news_trigger(sources, force=False):
    news_db_load()
    if force:
        _news["force"] = True
    stale = force or any(time.time() - _news["src"].get(s["url"], {}).get("t", 0) > s.get("ttl", NEWS_TTL) for s in sources)
    if stale and not _news["busy"]:
        _news["busy"] = True
        threading.Thread(target=news_worker, args=(sources,), daemon=True).start()


BG_TERMS = []           # Rückfallwert ohne eigene Themen: nur nach dem Namen suchen
BG_TTL = 24 * 3600


def bg_sources(kunden, themen=None):
    """Je Kunde eine Google-News-Suche 'Kunde + deine Themen' fuer den Rueckblick auf sechs Monate."""
    words = []
    for t in themen or []:
        for w in t["terms"][:2]:
            w = topics.quoted(w)
            if w not in words:
                words.append(w)
    words = words[:12] or BG_TERMS
    out = []
    for k in kunden:
        if not k["terms"]:
            continue
        q = '"%s"' % k["terms"][0] + (" (%s)" % " OR ".join(words) if words else "")
        out.append({"name": "Hintergrund: " + k["name"], "art": "rss", "bezug": k["k"], "section": "Hintergrund",
                    "status": "", "bg": True, "ttl": BG_TTL,
                    "url": topics.google_url(q)})
    return out


def build_news(vault: Path, insts, people, proj_inst, today):
    terms = load_news_terms(vault, insts)
    kunden, themen = terms["kunden"], terms["themen"]
    region = topics.Region(terms["region"], term_rx)
    sources = load_news_sources(vault) + topics.search_sources(terms, region)
    background = bg_sources(kunden, themen)
    news_trigger(sources + background)
    krx = [(k, [term_rx(t) for t in k["terms"]]) for k in kunden if k["terms"]]
    trx = [(t, [term_rx(x) for x in t["terms"]]) for t in themen if t["terms"]]
    polrx = [term_rx(x) for g in terms["politik"] for x in g["terms"]]
    exrx = [term_rx(x) for g in terms["ausblenden"] for x in g["terms"]]
    prx = []
    for name, info in people.items():
        parts = name.split()
        if len(parts) >= 2 and parts[0] not in ("Frau", "Herr", "Dr.") or len(parts) >= 3:
            prx.append((name, info.get("k"), term_rx(re.sub(r"^Dr\.\s+", "", name))))
    inst_projects = {}
    for pr, ks in proj_inst.items():
        for k in ks:
            inst_projects.setdefault(k, []).append(pr)
    cutoff = (today - dt.timedelta(days=183)).isoformat()
    # Quellen, die schon dem Namen oder Abschnitt nach zur Region gehören („Niedersachsen“ auch in „Niedersächsisch“ ohne Endung)
    stems = [re.sub(r"en$", "", w.lower()) for w in [r["name"] for r in terms["region"]] + [a[1] for a in region.areas if a[0] == "state"] if len(w) > 4]
    regional = {s["name"] for s in sources if s.get("regional") or any(w in (s["section"] + " " + s["name"]).lower() for w in stems)}
    any_topic = bool(trx or polrx)
    with _news_lock:
        raw = [dict(v) for v in _news["items"].values() if (v.get("date") or "")[:10] >= cutoff]
    seen_titles, items = set(), []
    for it in sorted(raw, key=lambda x: (not x.get("bg"), x.get("date") or ""), reverse=True):
        tkey = re.sub(r"\W+", "", it["title"].lower())[:80]
        if tkey in seen_titles:
            continue
        seen_titles.add(tkey)
        title = it["title"]
        txt = title + " " + it.get("summary", "")
        ks = [k["k"] for k, rx in krx if any(r.search(txt) for r in rx)]
        ps = [n for n, k, r in prx if r.search(txt)]
        for n, k, r in prx:
            if n in ps and k and k not in ks:
                ks.append(k)
        th = [t["name"] for t, rx in trx if any(r.search(txt) for r in rx)]
        th_title = [t["name"] for t, rx in trx if any(r.search(title) for r in rx)]
        pol = any(r.search(txt) for r in polrx)
        reg = region.search(txt) or it.get("source") in regional
        # Kunde nur aus der Quelle (Lokalpresse, Google-News-Suche zum Kunden): zaehlt nur mit Thema
        ks_src = [k for k in (x.strip() for x in re.split(r"[,;]", it.get("bezug", ""))) if k in insts and k not in ks]
        excluded = any(r.search(title) for r in exrx) and not th_title
        if excluded:
            level = ""
        elif ps or (ks and (th or pol or not any_topic)) or (ks_src and th_title):   # nur Lokalpresse: Thema muss in der Ueberschrift stehen
            level = "kunde"
        elif th and not (ks_src and not th_title):   # Lokalpresse ohne Thema in der Ueberschrift: raus
            level = "thema"
        elif (reg or region.everywhere) and pol:
            level = "thema"
        else:
            level = ""
        tags = th + (["Politik"] if pol else [])
        score = 4 * len(ps) + 3 * len(ks) + len(ks_src) + len(th) + len(th_title) + (1 if pol else 0) + (1 if reg and (th or pol) else 0)
        kk = ks + (ks_src if th_title else [])
        it.update(kunden=kk if level else [], personen=ps, themen=tags, score=score, level=level, nds=bool(reg),
                  projekte=sorted({p for k in kk for p in inst_projects.get(k, [])}))
        it["summary"] = it.get("summary", "")[:280]
        if level:
            items.append(it)
    items.sort(key=lambda x: x.get("date") or "", reverse=True)
    src_info = []
    for s in sources + background:
        st = _news["src"].get(s["url"], {})
        src_info.append({"name": s["name"], "url": s["url"], "art": s["art"], "section": s["section"], "bezug": s["bezug"],
                         "mode": st.get("mode") or ("" if not st else "fehler"), "err": st.get("err"), "count": st.get("count", 0),
                         "bg": bool(s.get("bg")), "search": s["section"] == "Nachrichtensuche", "newest": st.get("newest"), "stand": dt.datetime.fromtimestamp(st["t"]).isoformat(timespec="minutes") if st.get("t") else None})
    return {"items": items, "sources": src_info, "kunden": [{"k": k["k"], "name": k["name"]} for k in kunden],
            "themen": [t["name"] for t in themen] + (["Politik"] if polrx else []), "busy": _news["busy"], "path": NEWS_FILE,
            "region": region.name}


def export_news(vault: Path, news, today):
    """Schreibt die relevanten Meldungen als Markdown fuer die Claude-Routinen (und das iPhone)."""
    since = (today - dt.timedelta(days=21)).isoformat()
    rel = [i for i in news["items"] if i["level"] and (i.get("date") or "")[:10] >= since]
    line = lambda i: "- %s · **%s** · %s%s · %s" % ((i.get("date") or "")[:10], i["title"].replace("\n", " "),
                                                    i["source"], (" (" + i["via"] + ")") if i.get("via") else "", i["link"])
    out = ["# Nachrichten", "",
           "> Automatisch erzeugt von Workplace aus den Feeds in [[" + PATHS["cockpit"] + "/Quellen|Quellen]]: Meldungen der letzten 21 Tage mit Bezug zu Kunden oder Themen. Nicht von Hand bearbeiten, die Datei wird überschrieben.", "",
           "## Kunden", ""]
    for k in news["kunden"]:
        its = [i for i in rel if k["k"] in i["kunden"] and i["level"] == "kunde"][:12]
        if its:
            out += ["### %s (%s)" % (k["name"], k["k"]), ""] + [line(i) for i in its] + [""]
        else:
            bg = sorted([i for i in news["items"] if k["k"] in i["kunden"] and i["level"] == "kunde"],
                        key=lambda i: (i["score"], i.get("date") or ""), reverse=True)[:5]
            if bg:
                out += ["### %s (%s): keine aktuellen Meldungen, die wichtigsten der letzten sechs Monate" % (k["name"], k["k"]), ""] + \
                       [line(i) for i in sorted(bg, key=lambda i: i.get("date") or "", reverse=True)] + [""]
    out += ["## Themen", ""]
    for t in news["themen"]:
        its = [i for i in rel if t in i["themen"] and not i["kunden"]][:10]
        if its:
            out += ["### " + t, ""] + [line(i) for i in its] + [""]
    web = [s for s in news["sources"] if s["mode"] != "feed" and not s.get("bg")]
    err = [s for s in news["sources"] if s["err"]]
    out += ["## Quellen ohne Feed", "", "Diese Seiten liest das Cockpit nicht automatisch (kein Feed gefunden oder nicht erreichbar). Im Lage-Briefing per Websuche prüfen.", ""]
    out += ["- %s (%s): %s" % (s["name"], s["bezug"] or s["section"], s["url"]) for s in web] + [""]
    if err:
        out += ["## Quellen mit Fehler beim letzten Abruf", ""] + ["- %s: %s" % (s["name"], s["err"]) for s in err] + [""]
    body = "\n".join(out)
    p = vault / NEWS_EXPORT
    old = read(p)
    if old and frontmatter(old)[0].get("typ") != "nachrichten-export":
        return  # fremde Datei gleichen Namens: nie ueberschreiben
    if frontmatter(old)[1].strip() == body.strip():
        return
    head = "---\ntyp: nachrichten-export\nquelle: Workplace\nstand: %s\n---\n\n" % dt.datetime.now().isoformat(timespec="minutes")
    try:
        write_text(p, head + body + "\n", False)
    except Exception as ex:
        print("Nachrichten.md konnte nicht geschrieben werden:", ex)


def export_calendar(vault: Path, events, today):
    """Schreibt die Termine als Markdown in den Vault: fuer die Claude-Routinen und zum Lesen auf dem iPhone.
    Ueberschreibt nur eine Datei, die es selbst erzeugt hat (typ: kalender-export)."""
    f = vault / PATHS["cockpit"] / "Kalender.md"
    old = read(f)
    if old and "typ: kalender-export" not in old[:300]:
        return
    rows, cur = [], None
    first = today - dt.timedelta(days=7)
    last = today + dt.timedelta(days=21)
    for e in events:
        d = dt.date.fromisoformat(e["start"][:10])
        if not (first <= d <= last) or e["follow"] or re.search(r"mittagspause", e["title"], re.I):
            continue
        if d != cur:
            cur = d
            label = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"][d.weekday()]
            if d == today:
                rows.append("\n## Heute: %s, %s" % (label, d.strftime("%d.%m.%Y")))
            else:
                rows.append("\n## %s, %s" % (label, d.strftime("%d.%m.%Y")))
        t = "ganztägig" if e["allday"] else "%s–%s" % (e["start"][11:16], e["end"][11:16])
        extra = []
        if e.get("loc"):
            extra.append(e["loc"])
        if e.get("project_path"):
            extra.append("Projekt: [[%s|%s]]" % (e["project_path"][:-3], e["project"]))
        if e.get("persons"):
            extra.append("Personen: " + ", ".join(e["persons"]))
        if e.get("recurring"):
            extra.append("Serie")
        if e.get("optional"):
            extra.append("optional (meist keine Teilnahme: nur nennen, nicht vorbereiten)")
        if e["busy"] in ("FREE", "TENTATIVE"):
            extra.append("frei" if e["busy"] == "FREE" else "vorläufig")
        rows.append("- %s **%s**%s · `termin: %s`" % (t, e["title"].replace("*", ""), (" · " + " · ".join(extra)) if extra else "",
                                                     e["start"]))
    body = "\n".join(["# Kalender", "",
                      "> Automatisch aus Outlook erzeugt von Workplace (letzte 7 und nächste 21 Tage). "
                      "Nicht von Hand bearbeiten, die Datei wird überschrieben.", ""] + rows) + "\n"
    if old and frontmatter(old)[1].strip() == body.strip():
        return
    head = "---\ntyp: kalender-export\nquelle: Workplace\nstand: %s\n---\n\n" % dt.datetime.now().isoformat(timespec="minutes")
    try:
        write_text(f, head + body, False)
    except Exception as ex:
        print("Kalender-Export fehlgeschlagen:", ex)


def missing_followups(events, days, today):
    have = {d["date"] for d in days}
    out = []
    for i in range(1, 8):          # so weit sucht find_followups zurück
        day = today - dt.timedelta(days=i)
        if day.weekday() >= 5:
            continue
        iso = day.isoformat()
        mts = [e for e in events if e["start"][:10] == iso and e["meeting"] and not e["recurring"] and not e.get("followup")]
        if mts and iso not in have:
            out.append({"date": iso, "meetings": mts[:8]})
    return out


def lunch_block(d, cfg):
    """Mittagspause aus den Einstellungen (app.lunch = "12:00-13:00") als (Beginn, Ende) oder None."""
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})\s*", str((cfg.get("app") or {}).get("lunch") or ""))
    if not m:
        return None
    a = dt.datetime.combine(d, dt.time(int(m[1]), int(m[2])))
    b = dt.datetime.combine(d, dt.time(int(m[3]), int(m[4])))
    return (a, b) if b > a else None


def feiertag(d):
    """Bundesweiter Feiertag an diesem Tag, sonst ""."""
    y = d.year
    a, b, e = y % 19, y // 100, y % 100
    h = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    l = (32 + 2 * (b % 4) + 2 * (e // 4) - h - e % 4) % 7
    m = (a + 11 * h + 22 * l) // 451
    n = h + l - 7 * m + 114
    ostern = dt.date(y, n // 31, n % 31 + 1)
    fest = {(1, 1): "Neujahr", (5, 1): "Tag der Arbeit", (10, 3): "Tag der Deutschen Einheit", (12, 25): "1. Weihnachtstag", (12, 26): "2. Weihnachtstag"}
    beweglich = {-2: "Karfreitag", 1: "Ostermontag", 39: "Christi Himmelfahrt", 50: "Pfingstmontag"}
    return fest.get((d.month, d.day)) or beweglich.get((d - ostern).days, "")


def capacity(events, today, cfg):
    try:   # alte config.json mit ungültiger Arbeitszeit darf die Ansicht nicht lahmlegen
        s_h, e_h = int(cfg["workday_start"]), int(cfg["workday_end"])
        if not (0 <= s_h < e_h <= 23):
            raise ValueError
    except (KeyError, TypeError, ValueError):
        s_h, e_h = 8, 18
    out, d = [], today
    while len(out) < 5:
        if d.weekday() < 5:
            ws = dt.datetime.combine(d, dt.time(s_h))
            we = dt.datetime.combine(d, dt.time(e_h))
            if d == today:
                ws = max(ws, dt.datetime.now().replace(second=0, microsecond=0))
            fei = feiertag(d)
            blocks, allday_busy, tag = [], bool(fei), fei or None
            for e in events:
                if e["start"][:10] != d.isoformat() or e["follow"] or e.get("optional") or e["busy"] == "FREE" and not e["allday"]:
                    continue
                if e["allday"]:
                    if e["busy"] == "OOF" or re.search(r"urlaub|krank", e["title"], re.I) or \
                            (e["busy"] not in ("FREE", "TENTATIVE") and re.search(r"convention|messe|kongress|dienstreise", e["title"], re.I)):
                        allday_busy, tag = True, e["title"]
                    continue
                if e["busy"] == "FREE":
                    continue
                a, b = max(dt.datetime.fromisoformat(e["start"]), ws), min(dt.datetime.fromisoformat(e["end"]), we)
                if b > a:
                    blocks.append((a, b))
                if (dt.datetime.fromisoformat(e["end"]) - dt.datetime.fromisoformat(e["start"])) >= dt.timedelta(hours=7):
                    tag = tag or e["title"]
            lb = lunch_block(d, cfg)
            if lb and min(lb[1], we) > max(lb[0], ws):
                blocks.append((max(lb[0], ws), min(lb[1], we)))
            blocks.sort()
            busy, cur = dt.timedelta(), None
            for a, b in blocks:
                if cur and a <= cur[1]:
                    cur = (cur[0], max(cur[1], b))
                else:
                    if cur:
                        busy += cur[1] - cur[0]
                    cur = (a, b)
            if cur:
                busy += cur[1] - cur[0]
            total = max(we - ws, dt.timedelta())
            free = dt.timedelta() if allday_busy else max(total - busy, dt.timedelta())
            out.append({"date": d.isoformat(), "free_h": round(free.total_seconds() / 3600, 1),
                        "busy_h": round(busy.total_seconds() / 3600, 1), "allday_busy": allday_busy, "tag": tag, "feiertag": fei})
        d += dt.timedelta(days=1)
    return out


# ======================================================================= Schreiben (eng begrenzt)
class Conflict(Exception):
    pass


_write_lock = threading.Lock()


def inside(base: Path, p: Path) -> bool:
    """True, wenn p (aufgelöst) in base liegt. Vergleicht Pfadteile, nicht Textanfänge:
    ein Nachbarordner wie "Vault2" neben "Vault" gilt damit nicht als innen."""
    try:
        Path(p).resolve().relative_to(Path(base).resolve())
        return True
    except (ValueError, OSError):
        return False


def safe_path(vault: Path, rel: str) -> Path:
    if not isinstance(rel, str) or not rel:
        raise Conflict("Pfad nicht erlaubt")
    p = (vault / rel).resolve()
    if not inside(vault, p) or p.suffix.lower() != ".md":
        raise Conflict("Pfad nicht erlaubt")
    return p


_BACKUP_NAME = re.compile(r"^(\d{8})-\d{6}(?:-\d+)?_.+")


def backup(p: Path, vault: Path):
    """Legt vor einer Einzeländerung eine Kopie in DATA_DIR/backup an.
    Aufgeräumt werden nur eigene Einzelkopien (Name beginnt mit Zeitstempel), und zwar
    nach dem Datum im Namen, nicht nach dem Änderungsdatum der Datei: copy2 übernimmt das
    alte Änderungsdatum der Notiz, sonst würde die frische Kopie sofort wieder gelöscht.
    Ordner (Programmsicherungen), Profilbilder und alles andere bleiben unangetastet."""
    BACKUP_DIR.mkdir(exist_ok=True)
    rel = p.relative_to(vault.resolve()).as_posix().replace("/", "__")
    if len(rel) > 120:   # Windows-Pfadlänge: lange Namen kürzen, Endung behalten
        rel = rel[:80] + "~" + hashlib.sha1(rel.encode("utf-8")).hexdigest()[:8] + "~" + rel[-30:]
    stamp = time.strftime("%Y%m%d-%H%M%S")
    dst = BACKUP_DIR / (stamp + "_" + rel)
    n = 2
    while dst.exists():
        dst = BACKUP_DIR / ("%s-%d_%s" % (stamp, n, rel))
        n += 1
    shutil.copy2(p, dst)
    cutoff = (dt.date.today() - dt.timedelta(days=30)).strftime("%Y%m%d")
    try:
        for f in BACKUP_DIR.iterdir():
            m = _BACKUP_NAME.match(f.name)
            if m and m.group(1) < cutoff and f.is_file():
                try:
                    f.unlink()
                except OSError:
                    pass
    except OSError:
        pass


def safe_replace(tmp, dst):
    """os.replace mit Wiederholung: Unter Windows blockiert ein gleichzeitiges Lesen kurz das Ersetzen."""
    for i in range(40):
        try:
            os.replace(tmp, dst)
            return
        except PermissionError:
            if i == 39:
                raise
            time.sleep(0.05)


def write_text(p: Path, text: str, bom: bool):
    tmp = p.with_name(p.name + ".cockpit-tmp")
    data = text.encode("utf-8")
    tmp.write_bytes((b"\xef\xbb\xbf" if bom else b"") + data)
    safe_replace(tmp, p)


def modify_line(vault: Path, rel: str, line_no: int, raw_expected: str, fn):
    with _write_lock:
        p = safe_path(vault, rel)
        if not p.is_file():
            raise Conflict("Die Notiz liegt nicht mehr an dieser Stelle (verschoben oder umbenannt). Die Ansicht wird gerade neu geladen.")
        b = p.read_bytes()
        bom = b.startswith(b"\xef\xbb\xbf")
        text = b[3:].decode("utf-8") if bom else b.decode("utf-8")
        lines = text.split("\n")
        idx = line_no - 1
        strip = lambda s: s[:-1] if s.endswith("\r") else s
        if not (0 <= idx < len(lines)) or strip(lines[idx]) != raw_expected:
            hits = [i for i, l in enumerate(lines) if strip(l) == raw_expected]
            if len(hits) != 1:
                raise Conflict("Die Zeile wurde inzwischen an anderer Stelle geändert. Bitte neu laden.")
            idx = hits[0]
        old = lines[idx]
        cr = "\r" if old.endswith("\r") else ""
        new = fn(strip(old))
        if new == strip(old):
            return new
        backup(p, vault)
        lines[idx] = new + cr
        write_text(p, "\n".join(lines), bom)
        return new


def set_marker(line, target, today):
    m = TASK_RE.match(line)
    if not m:
        raise Conflict("Keine Todo-Zeile")
    head, content = m.group(1) + m.group(2) + m.group(3), m.group(4)
    if target in ("done", "cancel") and m.group(2) != " ":
        return line                      # schon erledigt/abgesagt (Doppelklick, veraltete Ansicht): unverändert lassen
    content = re.sub(r"\s*⏳\s*\d{4}-\d{2}-\d{2}", "", content)
    content = re.sub(r"\s*(?<!\S)#hold\b", "", content).rstrip()
    tid = TID_RE.search(content)
    if tid and target in ("done", "cancel"):     # die Aufgaben-ID bleibt am Zeilenende
        content = (content[:tid.start()].rstrip() + content[tid.end():]).rstrip()
    tail = (" 🆔 " + tid.group(1)) if tid and target in ("done", "cancel") else ""
    if target == "done":
        return m.group(1) + "x" + m.group(3) + content + " ✅ " + today.isoformat() + tail
    if target == "cancel":
        return m.group(1) + "-" + m.group(3) + content + " ❌ " + today.isoformat() + tail
    if target == "today":
        content += " ⏳ " + today.isoformat()
    elif target == "tomorrow":
        nxt = today + dt.timedelta(days=1)
        while nxt.weekday() >= 5:
            nxt += dt.timedelta(days=1)
        content += " ⏳ " + nxt.isoformat()
    elif target == "week":
        fri = plan_week_end(today) - dt.timedelta(days=2)
        content += " ⏳ " + max(fri, today).isoformat()
    elif target == "next":
        content += " ⏳ " + (plan_week_end(today) + dt.timedelta(days=5)).isoformat()
    elif target == "later":
        content += " ⏳ " + (plan_week_end(today) + dt.timedelta(days=12)).isoformat()
    elif target == "hold":
        content += " #hold"
    elif target != "inbox":
        raise Conflict("Unbekanntes Ziel")
    return head + content


def capture(vault: Path, text: str):
    text = text.strip()
    if not text:
        raise Conflict("Leerer Text")
    with _write_lock:
        p = safe_path(vault, PATHS["inbox"] + "/Brain Dump.md")
        if not p.exists():      # neuer Ordner: Brain Dump mit Kopf anlegen statt zu scheitern
            p.parent.mkdir(parents=True, exist_ok=True)
            write_text(p, "---\ntyp: inbox\n---\n\n# Brain Dump\n\nSchnell festgehaltene Gedanken. Die App sortiert sie mit dir in der Inbox.\n", False)
        b = p.read_bytes()
        bom = b.startswith(b"\xef\xbb\xbf")
        content = b[3:].decode("utf-8") if bom else b.decode("utf-8")
        nl = "\r\n" if "\r\n" in content else "\n"
        lines = content.replace("\r\n", "\n").split("\n")
        stamp = time.strftime("%Y-%m-%d %H:%M")
        parts = text.splitlines()
        entry = ["- **%s** · %s" % (stamp, parts[0])] + ["  " + x for x in parts[1:]]
        idx = next((i for i, l in enumerate(lines) if l.startswith("## ✅")), None)
        if idx is None:
            lines += [""] + entry
        else:
            j = idx
            while j > 0 and lines[j - 1].strip() == "":
                j -= 1
            prev = lines[j - 1] if j > 0 else ""
            lines[j:j] = entry if prev.startswith("- **") or prev.startswith("  ") else [""] + entry
        backup(p, vault)
        write_text(p, nl.join(lines), bom)


def followup_title(title):
    title = re.sub(r"(?<=\S)[\\/:](?=\S)", "-", title)
    return re.sub(r'[\\/:*?"<>|#^\[\]]', "", title).strip()[:90] or "Gespräch"


def find_followups(vault: Path, events, projects, first, until):
    """Gesprächsnotiz zu jedem Termin seit first, der vor until begonnen hat: e["followup"]. Es zählt der Dateiname „<Datum> – <Titel>.md“. Heißen mehrere
    Termine eines Tages gleich, trägt der spätere seine Uhrzeit im Namen (LAST["followup_names"], create_followup nimmt denselben). Eine anders benannte
    Notiz des Tages gilt nur, wenn sie zu genau einem Termin des Projekts gehören kann."""
    inbox, dirs, days = vault / PATHS["inbox"], {p["name"]: (vault / p["path"]).parent / "Gespräche" for p in projects if p["is_dir"]}, {}
    LAST["followup_names"] = names = {}
    for e in sorted(events, key=lambda x: x["start"]):
        if first <= e["start"][:10] <= until[:10] and not e.get("follow"):
            days.setdefault(e["start"][:10], []).append(e)
    file = lambda day, title: "%s – %s.md" % (day, title)
    for day, L in days.items():
        folder, own = {id(e): dirs.get(e.get("project"), inbox) for e in L}, {}
        for e in L:
            t = followup_title(e["title"])
            if (folder[id(e)], t.casefold()) in own:
                t += " " + e["start"][11:16].replace(":", "")
            own[(folder[id(e)], t.casefold())] = e
            names[(e["start"][:16], e["title"])] = t
        name = lambda e: names[(e["start"][:16], e["title"])]
        taken, found = {n for _, n in own}, {}
        for e in L:
            tries = [folder[id(e)] / file(day, name(e))]
            if sum(followup_title(x["title"]).casefold() == name(e).casefold() for x in L) == 1:      # Projekt erst nach der Notiz zugeordnet: sie liegt noch in der Inbox
                tries.append(inbox / file(day, name(e)))
            for old in e.get("frueher") or []:          # im Kalender umbenannt oder verschoben
                t = followup_title(old.partition("|")[2])
                if old[:10] != day or t.casefold() not in taken:
                    tries.append(folder[id(e)] / file(old[:10], t))
            found[id(e)] = next((p for p in tries if p.is_file()), None)
        used = {p for p in found.values() if p}
        for d in {folder[id(e)] for e in L} - {inbox}:
            here = [e for e in L if folder[id(e)] == d]
            for p in sorted(d.glob(day + "*.md")) if d.is_dir() else []:
                t = re.sub(r"^[\s–-]+", "", p.stem[10:]).casefold()
                if p in used or t in taken:
                    continue
                like = lambda a, b: " " in a and a in b      # nur mehrere Wörter, „Gespräch“ allein sagt nichts
                fit = [e for e in here if like(t, name(e).casefold()) or like(name(e).casefold(), t)] or [e for e in here if e.get("meeting") or e.get("talk")] or here
                if len(fit) == 1 and not found[id(fit[0])]:
                    found[id(fit[0])] = p
        for e in L:
            if e["start"] < until and found[id(e)]:
                e["followup"] = {"path": found[id(e)].relative_to(vault).as_posix(), "label": "Gesprächsnotiz"}


def create_followup(vault: Path, project_name: str, title: str, date: str, persons, meta: str, start: str = ""):
    title = LAST.get("followup_names", {}).get((start[:16], title)) or followup_title(title)
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        raise Conflict("Datum ungültig")
    proj_dir = None
    if project_name:
        hit = next((p for p in load_projects(vault, dt.date.today()) if p["name"] == project_name and p["is_dir"]), None)
        proj_dir = (vault / hit["dir"]) if hit else vault / PATHS["projects"] / project_name
        if not inside(vault / PATHS["projects"], proj_dir):
            raise Conflict("Pfad nicht erlaubt")
    if proj_dir and proj_dir.is_dir():
        folder = proj_dir / "Gespräche"
        main = next((f for f in proj_dir.glob("! *.md")), None)
        link = "[[%s|%s]]" % (main.relative_to(vault).as_posix()[:-3], project_name) if main else project_name
    elif project_name and (vault / PATHS["projects"] / (project_name + ".md")).exists():
        folder = vault / PATHS["inbox"]
        link = "[[%s/%s|%s]]" % (PATHS["projects"], project_name, project_name)
    else:
        folder, link = vault / PATHS["inbox"], ""
    p = folder / ("%s – %s.md" % (date, title))
    safe_path(vault, p.relative_to(vault).as_posix())   # vor dem Anlegen prüfen
    folder.mkdir(exist_ok=True)
    if p.exists():
        return p.relative_to(vault).as_posix(), False
    ppl = ", ".join(persons or [])
    body = ["---"] + (["typ: gespraech", "datum: " + date] if WORKPLACE else []) + ["date: " + date, "tags: [gespräch]", "status: aktiv", "kontakte: [%s]" % ppl, "---", "",
            "# %s – %s" % (date, title), "", meta, ("Projekt: " + link) if link else "", "",
            "## Kernpunkte", "", "", "## Vereinbarungen", "", "", "## Nächste Schritte", "", "- [ ] ", ""]
    write_text(p, "\n".join(body), False)
    return p.relative_to(vault).as_posix(), True


def ev_cell(s):
    return re.sub(r"\s+", " ", str(s or "")).replace("|", "\\|").strip()


def event_set_status(vault: Path, line_no: int, raw: str, status: str):
    if status not in EV_STATUS and status != "":
        raise Conflict("Unbekannter Status")
    header, _, _, _ = ev_table(read(safe_path(vault, EV_FILE)))
    si = next((i for i, h in enumerate(header or []) if h.startswith("status")), None)
    if si is None:
        raise Conflict("Spalte 'Status' fehlt in Veranstaltungen.md")

    def fn(line):
        cells = split_row(line)
        while len(cells) < len(header):
            cells.append("")
        cells[si] = status
        return "| " + " | ".join(cells) + " |"
    return modify_line(vault, EV_FILE, line_no, raw, fn)


def event_add(vault: Path, ev: dict, status: str):
    """Haengt ein Event aus einem Feed als neue Zeile an die Tabelle an."""
    if status not in EV_STATUS and status != "":
        raise Conflict("Unbekannter Status")
    link = (ev.get("link") or "").strip()
    if link and (vault / EV_FILE).is_file():        # schon eingetragen (Status gerade erst gesetzt): nur den Status ändern
        for i, raw, rc in ev_table(read(safe_path(vault, EV_FILE)))[1]:
            if any(link == x.strip().strip("<>") or "(" + link + ")" in x for x in rc):
                return event_set_status(vault, i + 1, raw, status)
    if not link and (vault / EV_FILE).is_file():    # ohne Link: gleicher Beginn und gleicher Titel
        header, rows, _, _ = ev_table(read(safe_path(vault, EV_FILE)))
        vi, ti = (next((n for n, h in enumerate(header or []) if h.startswith(k)), None) for k in ("von", "veranstaltung"))
        for i, raw, rc in rows if None not in (vi, ti) else []:
            if max(vi, ti) < len(rc) and ev_date(rc[vi])[0] == ev.get("von") and clean_md(rc[ti]).strip() == clean_md(ev_cell(ev.get("title") or "")).strip():
                return event_set_status(vault, i + 1, raw, status)
    if not status:
        raise Conflict("Unbekannter Status")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", ev.get("von", "")) or not (ev.get("title") or "").strip():
        raise Conflict("Event unvollständig")
    with _write_lock:
        p = safe_path(vault, EV_FILE)
        b = p.read_bytes()
        bom = b.startswith(b"\xef\xbb\xbf")
        content = b[3:].decode("utf-8") if bom else b.decode("utf-8")
        nl = "\r\n" if "\r\n" in content else "\n"
        header, rows, start, lines = ev_table(content.replace("\r\n", "\n"))
        if not header:
            raise Conflict("Tabelle '## Veranstaltungen' nicht gefunden")
        if link and link in content:
            raise Conflict("Steht schon in Veranstaltungen.md")
        vals = {"von": ev["von"], "bis": ev.get("bis") or ev["von"], "veranstaltung": ev["title"], "ort": ev.get("ort", ""),
                "veranstalter": ev.get("veranstalter", ""), "bezug": ", ".join(ev.get("themes") or []), "status": status,
                "link": link, "notiz": ("%s Uhr" % ev["zeit"]) if ev.get("zeit") else ""}
        cells = [ev_cell(next((v for k, v in vals.items() if h.startswith(k)), "")) for h in header]
        new = "| " + " | ".join(cells) + " |"
        # chronologisch einsortieren, sonst ans Ende der Tabelle
        vi = next((i for i, h in enumerate(header) if h.startswith("von")), None)
        pos = None
        for i, raw, rc in rows:
            v = ev_date(rc[vi] if vi is not None and vi < len(rc) else "")[0]
            if v and v > ev["von"]:
                pos = i
                break
        if pos is None:
            table_lines = [i for i in range(start + 1, len(lines)) if lines[i].strip().startswith("|")
                           and not any(lines[j].startswith("## ") for j in range(start + 1, i))]
            pos = (rows[-1][0] + 1) if rows else (table_lines[-1] + 1 if table_lines else start + 1)
        lines.insert(pos, new)
        backup(p, vault)
        write_text(p, nl.join(lines), bom)
        return new


# ======================================================================= Claude Code im Hintergrund
JOBS = {}
_jobs_lock = threading.Lock()


def find_claude():
    import shutil
    p = shutil.which("claude")
    if p:
        return p
    home = Path(os.environ.get("USERPROFILE", str(Path.home())))
    for c in [home / ".local" / "bin" / "claude.exe", Path(os.environ.get("APPDATA", "")) / "npm" / "claude.cmd",
              Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "claude" / "claude.exe", home / ".local" / "bin" / "claude",
              home / ".claude" / "local" / "claude", Path("/opt/homebrew/bin/claude"), Path("/usr/local/bin/claude"),
              home / ".npm-global" / "bin" / "claude"]:     # die letzten: macOS (Programme aus dem Finder sehen den PATH des Terminals nicht)
        if c.exists():
            return str(c)
    return None


PROMPT_HOOK = None     # server setzt hier die gelernten Regeln ein (lernen.prompt_block)
CLAUDE_ENV = {}        # z. B. CLAUDE_CODE_OAUTH_TOKEN aus der dauerhaften Anmeldung (server.ki_token_apply)


def start_claude_job(vault: Path, key: str, label: str, prompt: str, extra_args=()):
    """Startet Claude Code (Sonnet) im Vault, ohne Fenster. Ergebnis landet ueber den Auftrag im Vault."""
    with _jobs_lock:
        j = JOBS.get(key)
        if j and j["status"] == "running":
            return j
        claude = find_claude()
        if not claude:
            raise Conflict("Das KI-Programm wurde nicht gefunden (Befehl 'claude').")
        logdir = DATA_DIR / "logs"
        logdir.mkdir(parents=True, exist_ok=True)
        log = logdir / (time.strftime("%Y-%m-%d_%H%M%S_") + re.sub(r"[^\w-]+", "_", key)[:40] + ".log")
        _n = dt.datetime.now()
        now = "%s, %s" % (WOCHENTAGE[_n.weekday()], _n.strftime("%d.%m.%Y, %H:%M"))
        extra = ""
        if PROMPT_HOOK:
            try:
                extra = PROMPT_HOOK(vault) or ""
            except Exception:
                extra = ""
        full = "Heute ist %s (Ortszeit Deutschland).\n\n%s%s" % (now, extra, prompt)
        lf = open(log, "wb")
        flags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
        proc = subprocess.Popen([claude, "-p", "Fuehre den Auftrag aus, den du ueber die Standardeingabe bekommst.",
                                 "--permission-mode", "acceptEdits",
                                 *([] if "--model" in extra_args else ["--model", "sonnet"]), *extra_args],
                                cwd=str(vault), stdin=subprocess.PIPE, stdout=lf, stderr=subprocess.STDOUT,
                                creationflags=flags, env=claude_env())
        j = {"key": key, "label": label, "status": "running", "started": dt.datetime.now().isoformat(timespec="seconds"),
             "log": str(log), "message": ""}
        JOBS[key] = j

    def run():
        try:
            proc.stdin.write(full.encode("utf-8"))
            proc.stdin.close()
            code = proc.wait(timeout=1800)
        except subprocess.TimeoutExpired:
            kill_tree(proc)        # sonst läuft Claude weiter und der nächste Auftrag startet parallel im Vault
            code = -1
            j["timeout"] = True
        except Exception as ex:
            code = -1
            j["message"] = str(ex)
        lf.close()
        out = Path(j["log"]).read_text(encoding="utf-8", errors="ignore")
        j["status"] = "done" if code == 0 else "failed"
        j["ended"] = dt.datetime.now().isoformat(timespec="seconds")
        if j.get("timeout"):
            j["message"] = "Abgebrochen nach 30 Minuten ohne Ende (Zeitüberschreitung)."
        elif code != 0:
            j["message"] = ("Das KI-Programm ist nicht angemeldet: einmal 'claude' im Terminal starten und /login ausführen."
                            if re.search(r"401|authenticat|login", out, re.I) else (out.strip().splitlines() or ["Fehler"])[-1][:300])
        else:
            j["message"] = out.strip()[-600:]
    threading.Thread(target=run, daemon=True).start()
    return j


def claude_env():
    """Umgebung für Aufrufe des KI-Programms: mit dauerhaftem Zugangsschlüssel, falls eingerichtet."""
    return dict(os.environ, **CLAUDE_ENV) if CLAUDE_ENV else None


WOCHENTAGE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]


def kill_tree(proc):
    """Beendet einen Prozess samt Kindprozessen (unter Windows startet claude.cmd weitere Prozesse)."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, timeout=30,
                           creationflags=0x08000000)
        else:
            proc.kill()
    except Exception:
        pass
    try:
        proc.wait(timeout=10)
    except Exception:
        pass


CLAUDE_ROUTINES = {"lagebriefing": ("Lage-Briefing", True), "umfeldradar": ("Umfeld-Radar", True)}


def prep_prompt(req):
    tpl = read(APP_DIR / "routinen" / "vorbereitung-einzeln.md")
    if not tpl:
        raise Conflict("Auftrag routinen/vorbereitung-einzeln.md fehlt.")
    vals = {"TITEL": req.get("title", ""), "TERMIN": req.get("start", "")[:16], "ENDE": req.get("end", "")[11:16],
            "ORT": req.get("loc", "") or "–", "PROJEKT": req.get("project", "") or "–",
            "PERSONEN": ", ".join(req.get("persons") or []) or "–"}
    for k, v in vals.items():
        tpl = tpl.replace("{{" + k + "}}", v)
    return tpl


# ======================================================================= Webserver
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            pass   # Fenster wurde geschlossen oder neu geladen, bevor die Antwort ankam

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            return self.send(200, (WEB_DIR / "index.html").read_bytes(), "text/html; charset=utf-8")
        if path == "/api/jobs":
            return self.send(200, json.dumps(list(JOBS.values()), ensure_ascii=False))
        if path == "/api/data":
            try:
                return self.send(200, json.dumps(build_data(load_config()), ensure_ascii=False))
            except Exception as e:
                import traceback
                traceback.print_exc()
                return self.send(500, json.dumps({"error": str(e)}))
        return self.send(404, "nicht gefunden", "text/plain; charset=utf-8")

    def do_POST(self):
        # Nur Anfragen von der eigenen Seite zulassen (Schutz gegen fremde Webseiten)
        origin = self.headers.get("Origin", "")
        if self.headers.get("X-Cockpit") != "1" or (origin and not re.match(r"^http://(127\.0\.0\.1|localhost):\d+$", origin)):
            return self.send(403, json.dumps({"error": "nicht erlaubt"}))
        try:
            n = int(self.headers.get("Content-Length", "0"))
            req = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
            cfg = load_config()
            vault = Path(cfg["vault_path"])
            today = dt.date.today()
            path = self.path.split("?", 1)[0]
            if path == "/api/todo":
                new = modify_line(vault, req["path"], int(req["line"]), req["raw"],
                                  lambda l: set_marker(l, req["target"], today))
                return self.send(200, json.dumps({"ok": True, "raw": new}, ensure_ascii=False))
            if path == "/api/capture":
                capture(vault, req.get("text", ""))
                return self.send(200, json.dumps({"ok": True}))
            if path == "/api/followup":
                rel, created = create_followup(vault, req.get("project") or "", req.get("title", ""),
                                               req.get("date", ""), req.get("persons") or [], req.get("meta", ""))
                return self.send(200, json.dumps({"ok": True, "path": rel, "created": created}, ensure_ascii=False))
            if path == "/api/event":
                if req.get("line"):
                    new = event_set_status(vault, int(req["line"]), req.get("raw", ""), (req.get("status") or "").lower())
                else:
                    new = event_add(vault, req.get("event") or {}, (req.get("status") or "").lower())
                return self.send(200, json.dumps({"ok": True, "raw": new}, ensure_ascii=False))
            if path == "/api/claude/prep":
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", (req.get("start") or "")[:16]):
                    raise Conflict("Termin ungültig")
                j = start_claude_job(vault, "prep:" + req["start"][:16], "Vorbereitung " + req.get("title", "")[:60],
                                     prep_prompt(req), ("--allowedTools", "WebSearch,WebFetch"))
                return self.send(200, json.dumps(j, ensure_ascii=False))
            if path == "/api/claude/routine":
                name = req.get("name", "")
                if name not in CLAUDE_ROUTINES:
                    raise Conflict("Unbekannte Routine")
                tpl = read(APP_DIR / "routinen" / (name + ".md"))
                if not tpl:
                    raise Conflict("Auftrag routinen/%s.md fehlt." % name)
                label, web = CLAUDE_ROUTINES[name]
                j = start_claude_job(vault, "routine:" + name, label, tpl, ("--allowedTools", "WebSearch,WebFetch") if web else ())
                return self.send(200, json.dumps(j, ensure_ascii=False))
            if path == "/api/news/refresh":
                news_trigger(load_news_sources(vault), force=True)
                return self.send(200, json.dumps({"ok": True}))
            if path == "/api/news/merken":
                t = (req.get("title") or "").strip()[:300]
                if not t:
                    raise Conflict("Leere Meldung")
                capture(vault, "News: %s (%s%s) %s" % (t, req.get("source", ""), ", " + req["date"][:10] if req.get("date") else "",
                                                       req.get("link", "")))
                return self.send(200, json.dumps({"ok": True}))
            return self.send(404, json.dumps({"error": "unbekannt"}))
        except Conflict as c:
            return self.send(409, json.dumps({"error": str(c)}, ensure_ascii=False))
        except Exception as e:
            import traceback
            traceback.print_exc()
            return self.send(500, json.dumps({"error": str(e)}, ensure_ascii=False))


def main():
    cfg = load_config()
    if "--dump" in sys.argv:
        print(json.dumps(build_data(cfg), ensure_ascii=False, indent=1))
        return
    port = int(cfg["port"])
    url = "http://127.0.0.1:%d" % port
    import webbrowser
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    except OSError:
        print("Cockpit läuft schon auf", url)
        if "--open" in sys.argv:
            webbrowser.open(url)
        return
    print("Workplace läuft auf %s  (Beenden mit Strg+C)" % url)
    if "--open" in sys.argv:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    srv.serve_forever()


if __name__ == "__main__":
    main()
