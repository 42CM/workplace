"""Einrichtungsassistent und Export-Paket.

- Vaults finden (Obsidian merkt sich seine Vaults in %APPDATA%/obsidian/obsidian.json)
- Struktur eines Vaults erkennen (Daily Notes, Projekte, Inbox, Cockpit)
- Grundstruktur anlegen: nur fehlende Ordner und Dateien, nie etwas überschreiben
- Kalender-Link testen
- Export-Paket ohne persönliche Daten bauen
"""
import datetime as dt
import json
import os
import re
import shutil
import time
import urllib.request
import zipfile
from pathlib import Path

import calendar_feed
import cockpit as c

DAILY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}.*\.md$")
GUESS = {"daily": re.compile(r"daily|tages|journal|^tage$", re.I), "projects": re.compile(r"projekt|project", re.I),
         "inbox": re.compile(r"inbox|eingang", re.I), "cockpit": re.compile(r"cockpit|dashboard", re.I)}
DEFAULT_NAMES = {"cockpit": "00 Cockpit", "daily": "01 Daily Notes", "inbox": "02 Inbox", "projects": "03 Projekte"}


def find_vaults():
    out = []
    appdata = os.environ.get("APPDATA")
    cands = [Path(appdata) / "obsidian" / "obsidian.json"] if appdata else []
    cands += [Path.home() / ".config" / "obsidian" / "obsidian.json", Path.home() / "Library/Application Support/obsidian/obsidian.json"]
    for f in cands:
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        for v in (data.get("vaults") or {}).values():
            p = Path(v.get("path", ""))
            if p.is_dir():
                out.append({"path": str(p), "name": p.name, "open": bool(v.get("open")), "ts": v.get("ts", 0),
                            "notes": _count_md(p, 2000)})
    out.sort(key=lambda x: (-x["open"], -x["ts"]))
    return out


def _count_md(p: Path, cap):
    n = 0
    for _r, ds, fs in os.walk(p):
        ds[:] = [d for d in ds if not d.startswith(".")]
        n += sum(1 for f in fs if f.endswith(".md"))
        if n >= cap:
            break
    return n


WP_FEST = {"daily": "Tage", "projects": "Projekte", "inbox": "Inbox", "cockpit": "System"}


def ist_wp(v: Path):
    import daten
    return daten.is_workplace(v) and all((v / d).is_dir() for d in ("Projekte", "Tage"))


def ist_neu(v: Path):
    """Noch nicht vorhanden (übergeordneter Ordner schon) oder ohne eigene Unterordner und mit höchstens einer Notiz (frischer Obsidian-Vault)."""
    if not v.is_absolute() or not v.name:
        return False
    if not v.exists():
        return v.parent.is_dir()
    if not v.is_dir():
        return False
    L = [x for x in v.iterdir() if not x.name.startswith(".")]
    return not any(x.is_dir() for x in L) and len(L) <= 1 and all(x.suffix.lower() == ".md" for x in L)


def scan(vault: str):
    v = Path(vault)
    if ist_neu(v):     # neuer oder leerer Ordner: bekommt den heutigen Aufbau
        return {"vault": str(v), "is_obsidian": (v / ".obsidian").is_dir(), "folders": [], "guess": {}, "workplace": True, "neu": True,
                "defaults": dict(WP_FEST), "claude_md": True, "daily_subfolders": True, "notes": _count_md(v, 5000) if v.is_dir() else 0}
    if not v.is_dir():
        raise c.Conflict("Diesen Ordner gibt es nicht. Bitte den vollständigen Pfad angeben, der übergeordnete Ordner muss vorhanden sein.")
    tops = sorted([d.name for d in v.iterdir() if d.is_dir() and not d.name.startswith(".")])
    if ist_wp(v):      # work/place-Aufbau: die Ordner stehen fest, nichts umstellen
        return {"vault": str(v), "is_obsidian": (v / ".obsidian").is_dir(), "folders": tops, "guess": dict(WP_FEST), "workplace": True,
                "defaults": dict(WP_FEST), "claude_md": True, "daily_subfolders": True, "notes": _count_md(v, 5000)}
    guess = {}
    for key, rx in GUESS.items():
        hit = [t for t in tops if rx.search(t)]
        if key == "daily" and not hit:    # Ordner mit Dateien im Muster JJJJ-MM-TT
            for t in tops:
                if any(DAILY_RE.match(f) for _r, _d, fs in os.walk(v / t) for f in fs[:50]):
                    hit = [t]
                    break
        guess[key] = hit[0] if hit else ""
    daily_sub = False
    if guess["daily"]:
        daily_sub = any(re.fullmatch(r"\d{4}", d.name) for d in (v / guess["daily"]).iterdir() if d.is_dir())
    return {"vault": str(v), "is_obsidian": (v / ".obsidian").is_dir(), "folders": tops, "guess": guess,
            "defaults": DEFAULT_NAMES, "claude_md": (v / "CLAUDE.md").exists(), "daily_subfolders": daily_sub,
            "notes": _count_md(v, 5000)}


def apply(vault: str, paths: dict, app_dir: Path, with_claude_md=True):
    """Legt nur an, was fehlt. Bestehende Dateien bleiben unberührt."""
    vault = str(vault or "").strip()
    v = Path(vault)
    if not vault or vault in (".", "None") or not v.is_absolute():
        raise ValueError("Bitte den Vault-Ordner mit vollständigem Pfad angeben (z. B. C:\\Users\\<Name>\\Documents\\<Vault>).")
    if v.resolve() == Path(app_dir).resolve() or Path(app_dir).resolve() in v.resolve().parents:
        raise ValueError("Der Vault darf nicht im Programmordner liegen.")
    v.mkdir(parents=True, exist_ok=True)
    made = []
    paths = {k: (str((paths or {}).get(k) or "").strip().strip("/\\").replace("\\", "/") or DEFAULT_NAMES[k]) for k in DEFAULT_NAMES}
    for k, rel in paths.items():
        if Path(rel).is_absolute() or ":" in rel or ".." in Path(rel).parts:
            raise ValueError("Ordner bitte relativ zum Vault angeben: " + rel)
    for k, rel in paths.items():
        d = v / rel
        if not d.exists():
            d.mkdir(parents=True)
            made.append(rel + "/")
    for base, sub in (("cockpit", "Briefings"), ("inbox", "Inbox Upload")):
        d = v / paths[base] / sub
        if not d.exists():
            d.mkdir(parents=True)
            made.append("%s/%s/" % (paths[base], sub))
    tpl = app_dir / "vorlagen" / "Vault"
    remap = {"00 Cockpit": paths["cockpit"], "02 Inbox": paths["inbox"], "01 Daily Notes": paths["daily"], "03 Projekte": paths["projects"]}
    if tpl.is_dir():
        for r, _ds, fs in os.walk(tpl):
            for f in fs:
                src = Path(r) / f
                rel = src.relative_to(tpl).as_posix()
                first, _, rest = rel.partition("/")
                rel = (remap.get(first, first) + ("/" + rest if rest else ""))
                dst = v / rel
                if not dst.exists():
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dst)
                    made.append(rel)
    if with_claude_md and not (v / "CLAUDE.md").exists():
        t = (app_dir / "vorlagen" / "CLAUDE-Vorlage.md")
        if t.exists():
            txt = t.read_text(encoding="utf-8")
            for k, rel in paths.items():
                txt = txt.replace("{{%s}}" % k.upper(), rel)
            (v / "CLAUDE.md").write_text(txt, encoding="utf-8")
            made.append("CLAUDE.md")
    return {"made": made, "paths": paths}


def suggest_folder(lang="de"):
    """Vorschlag für einen neuen Notizordner. Angelegt wird er erst mit „Übernehmen“."""
    home = Path.home()
    docs = home / "Documents"
    return str((docs if docs.is_dir() else home) / ("My Notes" if lang == "en" else "Meine Notizen"))


def calendar_link(url: str):
    """Macht aus einem Link, den man leicht verwechselt, den Kalender-Link. Unbekannte Links bleiben, wie sie sind."""
    url = (url or "").strip().strip("<>\"'")
    if re.match(r"https?://[^/]*\boutlook\.[^/]+/.*calendar\.html$", url, re.I):       # Outlook nennt beide Links untereinander, sie unterscheiden sich nur im Ende
        return url[:-4] + "ics"
    m = re.match(r"(https?://.+?)(?:/index\.php)?/apps/calendar/p/([A-Za-z0-9]+)(?:/.*)?$", url)      # Nextcloud: öffentliche Ansicht statt Abo-Link
    if m:
        return "%s/remote.php/dav/public-calendars/%s?export" % m.groups()
    return url


def caltest(url: str):
    url = calendar_link(url)
    if not url.startswith(("https://", "http://", "webcal://")):
        raise c.Conflict("Der Link muss mit https:// oder webcal:// beginnen.")
    if re.match(r"https?://calendar\.google\.com/calendar/(?!ical/)", url):
        raise c.Conflict("Das ist die Ansicht von Google Kalender. Nimm dort „Privatadresse im iCal-Format“, sie endet auf .ics.")
    if url.endswith(".html"):
        raise c.Conflict("Das ist der HTML-Link. Nimm aus Outlook den ICS-Link (endet auf .ics).")
    req = urllib.request.Request(url.replace("webcal://", "https://", 1), headers={"User-Agent": "Workplace"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            text = r.read(8_000_000).decode("utf-8", "ignore")
    except Exception as ex:
        raise c.Conflict("Kalender nicht erreichbar (%s)." % ex)
    if "BEGIN:VCALENDAR" not in text:
        raise c.Conflict("Unter dem Link liegt kein Kalender.")
    now = dt.datetime.now()
    try:
        evs = calendar_feed.events(text, now - dt.timedelta(hours=1), now + dt.timedelta(days=30))
    except calendar_feed.Missing as ex:
        raise c.Conflict("%s." % ex)
    evs = [e for e in evs if e["start"] >= now.isoformat(timespec="minutes")]
    evs.sort(key=lambda e: e["start"])
    return {"url": url, "count": len(evs), "next": [{"start": e["start"], "title": e["title"]} for e in evs[:3]]}


EXCLUDE_DIRS = {".venv", "__pycache__", "_Archiv", ".git", "data", "logs", "models", "backup"}
EXCLUDE_FILES = {"UMZUG.txt", "config.json", "state.json", "aliases.json", "profilbild.jpg", "firmenlogo.png", "hints.json", "gesicht.png", "gesicht.ico"}
EXPORT_TOP_EXT = (".py", ".cmd", ".ps1")
EXPORT_TOP_FILES = {"version.txt", "requirements.txt", "LIESMICH.md", "README.md", "config.beispiel.json"}


def export(app_dir: Path, data_dir: Path, version: str):
    out_dir = data_dir / "export"
    out_dir.mkdir(parents=True, exist_ok=True)
    zp = out_dir / ("Workplace %s.zip" % version)
    if zp.exists():
        zp = out_dir / ("Workplace %s (%s).zip" % (version, time.strftime("%Y-%m-%d %H-%M")))
    n = 0
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for r, ds, fs in os.walk(app_dir):
            ds[:] = [d for d in ds if d not in EXCLUDE_DIRS]
            for f in fs:
                p = Path(r) / f
                rel = p.relative_to(app_dir).as_posix()
                if (f in EXCLUDE_FILES and "/" not in rel) or f.endswith((".pyc", ".log", ".tmp")) or f.startswith("."):
                    continue
                # oberste Ebene nur Programmdateien (Positivliste): so geraten hints.json, Bilder,
                # private Wortlisten o. Ä. nicht ins Paket, auch wenn Daten- und Programmordner zusammenfallen
                if "/" not in rel and not (f.endswith(EXPORT_TOP_EXT) or f in EXPORT_TOP_FILES):
                    continue
                if rel.startswith("vorlagen/") or rel in ("werkzeuge/handbuch_demo.py", "werkzeuge/workplace_demo.py") or "/" not in rel \
                        or rel.split("/")[0] in ("web", "assets") or rel.startswith("routinen/"):
                    z.write(p, "Workplace/" + rel)
                    n += 1
    return {"path": str(zp), "files": n}


# ----------------------------------------------------------------------- Ordnerstruktur und Arbeitsbereiche
LABELS = {"cockpit": "Cockpit", "daily": "Daily Notes", "inbox": "Inbox", "projects": "Projekte"}


def status(vault: str, paths: dict):
    """Prüft die Zuordnung: gibt es die Ordner, wie viele Notizen, weicht sie von der Standardstruktur ab."""
    v = Path(vault)
    rows = []
    for k, std in DEFAULT_NAMES.items():
        rel = str(paths.get(k) or std)
        d = v / rel
        rows.append({"key": k, "label": LABELS[k], "rel": rel, "std": std, "is_std": rel == std, "exists": d.is_dir(),
                     "notes": _count_md(d, 20000) if d.is_dir() else 0})
    tops = sorted(x.name for x in v.iterdir() if x.is_dir() and not x.name.startswith(".")) if v.is_dir() else []
    mapped = {r["rel"].split("/")[0] for r in rows}
    files = {name: (v / paths.get("cockpit", DEFAULT_NAMES["cockpit"]) / name).exists()
             for name in ("Institutionen.md", "Quellen.md", "Veranstaltungen.md", "Briefings")}
    return {"vault": str(v), "exists": v.is_dir(), "is_obsidian": (v / ".obsidian").is_dir(), "rows": rows,
            "standard": all(r["is_std"] for r in rows), "other": [t for t in tops if t not in mapped],
            "claude_md": (v / "CLAUDE.md").exists(), "files": files}


WP_DIRS = [("Organisationen", "Organisationen", "eine Datei je Organisation (aus der Datenbank)"), ("Personen", "Personen", "eine Datei je Person"),
           ("Projekte", "Projekte", "Kunde › Projekt › Notizen"), ("Termine", "Termine", "eine Datei je Termin"), ("Tage", "Daily Notes", "Tage/JJJJ/JJJJ-MM"),
           ("Inbox", "Inbox", "Brain Dump, Klären, Uploads"), ("System", "System", "Datenbank, Papierkorb, Vorlagen, Exporte")]


def status_wp(vault: str):
    """Workplace-Ordner: feste Struktur statt frei benannter Ordner."""
    v = Path(vault)
    rows = [{"key": rel, "label": lab, "rel": rel, "std": rel, "is_std": True, "exists": (v / rel).is_dir(), "hint": hint,
             "notes": _count_md(v / rel, 20000) if (v / rel).is_dir() else 0} for rel, lab, hint in WP_DIRS]
    tops = sorted(x.name for x in v.iterdir() if x.is_dir() and not x.name.startswith(".")) if v.is_dir() else []
    files = {"Inbox/Brain Dump.md": (v / "Inbox" / "Brain Dump.md").exists(), "System/kern.db (Datenbank)": (v / "System" / "kern.db").exists()}
    return {"vault": str(v), "exists": v.is_dir(), "is_obsidian": (v / ".obsidian").is_dir(), "rows": rows, "standard": True, "workplace": True,
            "other": [t for t in tops if t not in {r["rel"] for r in rows}], "claude_md": (v / "CLAUDE.md").exists(), "files": files}


def plan_wp(vault: str):
    v = Path(vault)
    out = [rel + "/" for rel, _, _ in WP_DIRS if not (v / rel).exists()]
    if not (v / "Inbox" / "Brain Dump.md").exists():
        out.append("Inbox/Brain Dump.md")
    return out + ["System/" + n for n in WP_VORLAGEN if not (v / "System" / n).exists() and _wp_vorlage(n).is_file()]


WP_VORLAGEN = ("Quellen.md", "Veranstaltungen.md")      # ohne sie bleiben „Quellen“ und „Region & Themen“ leer


def _wp_vorlage(n):
    return Path(__file__).resolve().parent / "vorlagen" / "Vault" / "00 Cockpit" / n


def apply_wp(vault: str):
    v = Path(vault)
    made = []
    for x in plan_wp(vault):
        p = v / x.rstrip("/")
        if x.endswith("/"):
            p.mkdir(parents=True, exist_ok=True)
        elif p.name in WP_VORLAGEN:
            p.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(_wp_vorlage(p.name), p)
        elif not p.exists():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("---\ntyp: inbox\n---\n\n# Brain Dump\n\nSchnell festgehaltene Gedanken. Die App sortiert sie mit dir in der Inbox.\n", encoding="utf-8")
        made.append(x)
    return {"made": made, "paths": {}}


def plan(vault: str, paths: dict, app_dir: Path, with_claude_md=True):
    """Was „Fehlendes anlegen“ tun würde, ohne etwas zu schreiben."""
    v = Path(vault)
    paths = {k: (str(paths.get(k) or "").strip() or DEFAULT_NAMES[k]) for k in DEFAULT_NAMES}
    out = [rel + "/" for rel in paths.values() if not (v / rel).exists()]
    out += ["%s/%s/" % (paths[b], s) for b, s in (("cockpit", "Briefings"), ("inbox", "Inbox Upload")) if not (v / paths[b] / s).exists()]
    tpl = app_dir / "vorlagen" / "Vault"
    remap = {"00 Cockpit": paths["cockpit"], "02 Inbox": paths["inbox"], "01 Daily Notes": paths["daily"], "03 Projekte": paths["projects"]}
    if tpl.is_dir():
        for r, _ds, fs in os.walk(tpl):
            for f in fs:
                rel = (Path(r) / f).relative_to(tpl).as_posix()
                first, _, rest = rel.partition("/")
                rel = remap.get(first, first) + ("/" + rest if rest else "")
                if not (v / rel).exists():
                    out.append(rel)
    if with_claude_md and not (v / "CLAUDE.md").exists():
        out.append("CLAUDE.md")
    return out


def make_demo(target: str, app_dir: Path):
    """Testarbeitsbereich: Standardstruktur plus erfundene Beispielinhalte. Nur in einem leeren oder neuen Ordner."""
    import subprocess, sys
    t = Path(target)
    if t.exists() and any(t.iterdir()):
        raise c.Conflict("Der Ordner %s ist nicht leer. Bitte einen neuen oder leeren Ordner wählen." % t)
    t.mkdir(parents=True, exist_ok=True)
    script = app_dir / "werkzeuge" / "handbuch_demo.py"
    if script.exists():
        r = subprocess.run([sys.executable, str(script), str(t)], capture_output=True, text=True, timeout=60,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode != 0:
            raise c.Conflict("Beispielinhalte konnten nicht angelegt werden: " + (r.stderr or "")[-300:])
    res = apply(str(t), dict(DEFAULT_NAMES), app_dir, True)
    return {"path": str(t), "made": res["made"]}
