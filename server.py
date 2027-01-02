#!/usr/bin/env python3
"""
Workplace – Server der Desktop-App.

Baut auf cockpit.py (Vault lesen, eng begrenzt schreiben) auf und ergänzt:
Daten für die neue Oberfläche, Hinweise je Termin, Einstellungen, Ampel,
Zeitplan der Claude-Routinen, automatische Terminvorbereitung, Erinnerungen
und Sprachaufnahme. Läuft nur lokal auf http://127.0.0.1:<port>.

Ohne Desktop-Hülle startbar zum Testen:  python server.py
"""
import base64
import datetime as dt
import difflib
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import traceback
import urllib.parse
import zlib
from http.server import ThreadingHTTPServer
from pathlib import Path

import cockpit as c
import neu
import board
import note_steps
import beispiel
import einrichtung
import document_peek
import einsortieren
import entries
import analyse
import appearance
import quellen
import quellenvorschlag
import source_list
import study_search
import gap_ideas
import topic_ideas
import topic_words
import vorlagen
import daten
import kern as K
import bilanz
import file_history
import file_versions
import filing
import github_update
import landmarks
import word_file
import vault_import
import workplace
import change_requests
import evidence
import invoices
import time_booking
import mobil
import unterwegs
import hinweis
import vorschlag
import lernen
import aufgaben
import events_posts
import foresight_data
import tasks
import tasks_note
import take_over
import office
import offer
import org_logos
import plan_ai
import project_fill
import project_picture
import release_notes
import consistency
import contacts_import
import contacts_sync
import contracts
import controlling
import conversation
import dictation
import project_finance
import project_log
import project_plan
import upgrade
import project_status
import privacy
import project_reports
import note_findings
import news_summary
import task_match
import task_split
import secret_store
import secrets
import social
import mimetypes

APP_DIR = c.APP_DIR
DATA_DIR = c.DATA_DIR
STATE_PATH = DATA_DIR / "state.json"
VERSION = (APP_DIR / "version.txt").read_text(encoding="utf-8").strip() if (APP_DIR / "version.txt").exists() else "dev"
IS_WIN = os.name == "nt"
IS_MAC = sys.platform == "darwin"
NO_WINDOW = 0x08000000 if IS_WIN else 0
for sub in ("data", "logs", "backup", "models"):
    (DATA_DIR / sub).mkdir(parents=True, exist_ok=True)

# Die Desktop-Hülle (app.py) hängt hier ihre Funktionen ein. Ohne Hülle passiert nichts.
HOOKS = {k: (lambda *a, **kw: None) for k in (
    "show_main", "toggle_float", "show_float", "notify", "float_opacity", "float_flags", "float_size", "float_hover", "float_drag", "quit", "reload",
    "settings_changed", "status_changed", "set_autostart", "apply_update", "icon_changed", "zoom")}
HOOKS["autostart_state"] = lambda: None
HOOKS["hotkeys_state"] = lambda: {}
HOOKS["pick_folder"] = lambda start="": None      # Ordner-Auswahl der Desktop-Hülle
HOOKS["doc_window"] = lambda rel: False             # Dokument in eigenem Fenster (ab 2.0.63); ohne Hülle öffnet der Browser es
HOOKS["doc_window_close"] = lambda rel: False
HOOKS["project_window"] = lambda name, place="": False      # Projektmanagement in eigenem Fenster (ab 2.1.16); ohne Hülle öffnet es der Browser
HOOKS["project_full"] = lambda art: False            # Vollbild für das Projektbild (ab 2.1.17)
HOOKS["doc_full"] = lambda art: False                # Vollbild und Präsentation im Editorfenster (ab 2.1.4); ohne Hülle macht das der Browser

# ======================================================================= Einstellungen
APP_DEFAULTS = {
    "float_on_start": True, "float_opacity": 0.82, "float_hide_share": True, "float_hide_meeting": False,
    "main_hide_share": True,
    "avatar": "", "avatar_anim": "dezent", "avatar_every": 14, "avatar_eyes": True, "avatar_me": {}, "avatar_style": "porcelain", "photo_anim": True, "photo_ring": True,
    "setup_done": False,
    "glass_background": "morning", "glass_strength": 45, "glass_mode": "auto",     # Aussehen (Einstellungen › Darstellung), erlaubte Werte in appearance.py
    "icon_set": "fine",
    "ui_zoom": 100,         # Größe der Oberfläche in Prozent (Strg + / Strg −), gilt für alle Fenster außer dem Spickzettel
    "logo_anim": True,                             # Bewegtes Logo (Einstellungen › Darstellung)
    "stamm_web": True,
    "quellen_auto": False,                         # einmal im Monat selbst nach neuen News- und Event-Quellen suchen
    "landmarks_auto": True,                        # Zeitreise: unklare Zeilen im Hintergrund von der KI einordnen lassen (landmarks.py)
    "lang": "auto",                                # Sprache der Oberfläche: auto (Windows-Sprache), de oder en
    "avatar_icon": True,
    "leser": [],                                   # Leserrollen für „Wie Zielgruppe lesen“ (leer = LESER_START)
    "dev_mode": False,
    "workspaces": [],
    "energy": {},
    "lunch": "",
    "backup_on": False, "backup_dir": "", "backup_every": "täglich", "backup_time": "18:00", "backup_day": 4, "backup_scope": "alles",
    # Alte Sicherungen löschen: erst nach Einschalten; Tage für volle und für reine Notiz-Sicherungen, dazu eine Mindestzahl, die immer bleibt
    "backup_clean": False, "backup_keep_full": 30, "backup_keep_notes": 90, "backup_keep_min": 2,
    "backup_max_gb": 0,             # Obergrenze für alle Sicherungen dieses Vaults zusammen, 0 = keine
    "mobil_on": False, "mobil_dir": "", "mobil_every": 5,
    "unterwegs_on": False, "unterwegs_url": "", "unterwegs_vorbereitung": True, "unterwegs_kontakte": True, "phone_private_projects": False,     # Handy-App über die eigene Webadresse, Ende-zu-Ende verschlüsselt (unterwegs.py)
    "contacts_sync": {},        # verbundenes Adressbuch: {"url", "user"}, leer = nicht verbunden. Das Passwort liegt im Schlüsselspeicher des Betriebssystems (secret_store.py)
    "linkedin_dir": "",      # Ordner mit dem LinkedIn-Datenexport (Connections.csv) für den Abgleich im Radar; nur gelesen     # Status und Eingang fürs Handy über einen Cloud-Ordner (mobil.py)
    "whisper_vocab": True,
    "open_with": "",            # "obsidian" oder "cockpit"; leer = Obsidian, wenn installiert
    "float_clickthrough": False, "float_x": None, "float_y": None, "float_px": None, "float_py": None, "float_compact": False,
    "remind_before_on": True, "remind_before_min": 15, "remind_after_on": True, "remind_zusagen_on": True,
    "remind_warten_on": True, "remind_evening_on": True, "quiet_in_meetings": True,
    "prep_auto": True, "prep_evening": "17:30", "prep_from": "06:30", "prep_until": "21:00",
    "whisper_model": "small", "claude_target": "cowork", "hotkeys_on": True,
    "update_source": "",
    "update_every": "daily",    # wie oft work/place selbst nach einer neuen Version sieht: daily, weekly, monthly oder off. Installiert wird nur auf Klick
    "routines": {},
    # Profil und Gewohnheiten (bei der Einrichtung gesetzt)
    "user_name": "", "user_role": "",
    "doc_hint_pptx": "Nimm Folien und Gestaltung aus meinen Vorlagen im Vault, falls vorhanden.",
    "doc_hint_docx": "Nimm die passende Vorlage aus meinem Vault, falls vorhanden, und schreib in meinem Stil.",
    "style_file": "", "daily_subfolders": True,
    # Vorlagen und Werkstatt
    # Rechnungen (ab 2.3.0): eigene Angaben, Steuernummer und Bankverbindung stehen nur hier in der lokalen config.json
    "talks": {},                # Gespräche aufnehmen: Aufbewahrung, Länge, Spracherkennung, Sprechertrennung. Felder und Startwerte in conversation.py
    "foresight_folders_off": [],  # Bereiche des Vaults (oberster Ordner), die in Foresight nicht mitzählen
    "foresight_next_search": "",                   # Foresight: Tag der nächsten wöchentlichen Suche nach Studien, leer heißt aus (study_search.py)
    "foresight": {},            # Gewichte der Kennzahlen und gewählte Kundengruppen, Felder und Startwerte in foresight_data.py
    "controlling": {},          # Einstellungen › Controlling, Felder und Startwerte in controlling.py
    "invoice_sender": {}, "invoice_format": "JJJJ-NNN", "invoice_start": 1, "invoice_start_year": 0,
    "company": "", "tpl_dir": "", "tpl_roles": {}, "doc_model": "sonnet",
    "no_client_folders": ["Eigene Projekte", "Intern", "Privat"],
    "optional_meetings": [], "hidden_tags": c.HIDDEN_TAGS,      # Teile von Termintiteln, die angezeigt, aber nie vorbereitet werden; Tags, die kein Thema sind
    "internal_series": ["wochenplanung", "jour fixe", "weekly", "^abgesagt", "^sie folgen"],
}
ROUTINES = [
    {"name": "morgenbriefing", "label": "Morgenbriefing", "days": [0, 1, 2, 3, 4], "times": ["06:45"], "web": False},
    {"name": "sprachnotizen", "label": "Sprachnotizen einordnen", "days": [0, 1, 2, 3, 4, 5, 6], "times": ["13:00", "18:00", "21:00"], "web": False},
    {"name": "wochenabschluss", "label": "Wochenabschluss", "days": [4], "times": ["16:00"], "web": False},
    {"name": "lagebriefing", "label": "Lage-Briefing", "days": [0], "times": ["06:15"], "web": True},
    {"name": "umfeldradar", "label": "Umfeld-Radar (alle 4 Wochen)", "days": [0], "times": ["07:30"], "web": True, "every_days": 27},
    {"name": "newssummary", "label": "News zusammenfassen", "days": [0, 1, 2, 3, 4, 5, 6], "times": ["06:30"], "web": False},
    {"name": "beitraege", "label": "Beitrags-Ideen (wöchentlich)", "days": [0], "times": ["08:15"], "web": False},
]
DAYNAMES = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
_cfg_lock = threading.Lock()


def load_cfg():
    cfg = c.load_config()
    app = dict(APP_DEFAULTS)
    app.update(cfg.get("app") or {})
    r = {}
    for R in ROUTINES:
        mine = (app.get("routines") or {}).get(R["name"]) or {}
        r[R["name"]] = {"on": mine.get("on", True), "times": mine.get("times") or R["times"]}
    app["routines"] = r
    cfg["app"] = app
    return cfg


def save_cfg_patch(patch_app=None, patch_root=None, drop_app=()):
    """Schreibt Änderungen in config.json, ohne andere Einträge (z. B. den Kalender-Link) anzufassen."""
    with _cfg_lock:
        raw = {}
        if c.CONFIG_PATH.exists():
            raw = json.loads(c.CONFIG_PATH.read_text(encoding="utf-8-sig") or "{}")
        if patch_root:
            raw.update(patch_root)
        if patch_app or drop_app:
            app = {k: v for k, v in (raw.get("app") or {}).items() if k not in drop_app}
            app.update(patch_app or {})
            raw["app"] = app
        tmp = c.CONFIG_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
        c.safe_replace(tmp, c.CONFIG_PATH)


# ======================================================================= Zustand (klein, als JSON)
_state_lock = threading.Lock()


def load_json_kept(path: Path):
    """JSON-Datei lesen. Ist sie beschädigt, wird sie erst als Kopie im Sicherungsordner abgelegt
    (…-beschaedigt-<Zeit>.json), bevor mit einem leeren Stand weitergearbeitet wird."""
    if not path.exists():
        return {}
    for i in range(40):      # kurz gesperrt (Virenscanner, Sicherung) heißt nicht beschädigt: warten, notfalls Fehler melden
        try:
            roh = path.read_bytes()
            break
        except FileNotFoundError:
            return {}
        except OSError:
            if i == 39:
                raise
            time.sleep(0.05)
    try:
        v = json.loads(roh.decode("utf-8"))
        return v if isinstance(v, dict) else {}
    except Exception:
        try:
            bak = DATA_DIR / "backup"
            bak.mkdir(exist_ok=True)
            dst = bak / ("%s-beschaedigt-%s%s" % (path.stem, time.strftime("%Y%m%d-%H%M%S"), path.suffix))
            if not dst.exists():
                shutil.copy2(path, dst)
                print("Beschädigte Datei gesichert:", dst)
        except Exception as ex:
            print("Sicherung der beschädigten Datei:", ex)
        return {}


def state_get():
    with _state_lock:
        return load_json_kept(STATE_PATH)


def state_update(fn):
    with _state_lock:
        st = load_json_kept(STATE_PATH)
        fn(st)
        tmp = STATE_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
        c.safe_replace(tmp, STATE_PATH)
        return st


KANBAN_COLS = [{"id": "backlog", "name": "Backlog", "role": "", "wip": 0}, {"id": "woche", "name": "Diese Woche", "role": "", "wip": 0}, {"id": "next_week", "name": "Nächste Woche", "role": "", "wip": 0},
               {"id": "arbeit", "name": "In Arbeit", "role": "arbeit", "wip": 3}, {"id": "wartet", "name": "Wartet auf", "role": "wartet", "wip": 0}]
KANBAN_ROLES = ("", "arbeit", "wartet")


def _kb_col(x):
    """Spalte mit fester Rolle (zählt als „in Arbeit“ oder „wartet“, unabhängig vom Namen) und Grenze (nur Warnung)."""
    role = x.get("role") if x.get("role") in KANBAN_ROLES else ("arbeit" if x["id"] == "arbeit" else "wartet" if x["id"] == "wartet" else "")
    try:
        wip = max(0, min(99, int(x.get("wip") or 0)))
    except (TypeError, ValueError):
        wip = 0
    return {"id": x["id"], "name": x["name"], "role": role, "wip": wip}


def kanban_get():
    """Spalten des Boards (im Datenordner). Welche Aufgabe wo steht, rechnet tasks.column, die Kennzahlen tasks.board_numbers."""
    k = state_get().get("kanban") or {}
    kept = [x for x in (k.get("cols") or []) if isinstance(x, dict) and x.get("id") and x.get("name")]
    cols, ids = [_kb_col(x) for x in kept if not x.get("off")] or [dict(x) for x in KANBAN_COLS], [x["id"] for x in kept]
    if "woche" in ids and "next_week" not in ids and len(cols) < 12:        # Boards aus der Zeit vor „Nächste Woche“. Wer die Spalte entfernt, behält sie als „off“.
        cols.insert([x["id"] for x in cols].index("woche") + 1, dict(next(x for x in KANBAN_COLS if x["id"] == "next_week")))
    out, vault = {"cols": cols, "week": 0, "before": 0, "days": None}, Path(load_cfg().get("vault_path") or "")
    if workplace.kern_on(vault):
        out.update(workplace.kern_read(vault, lambda k: tasks.board_numbers(k, dt.date.today())))
    return out


def kanban_set(cfg, req):
    """cols: neue Spalten. move: [{tid, col}] Karten in eine Spalte gezogen."""
    if isinstance(req.get("cols"), list):
        cols, seen = [], set()
        for x in req["cols"][:12]:
            cid = re.sub(r"[^a-z0-9_-]", "", str((x or {}).get("id") or "").lower())[:24]
            nm = str((x or {}).get("name") or "").strip()[:40]
            if cid and nm and cid not in seen:
                seen.add(cid)
                cols.append(_kb_col({"id": cid, "name": nm, "role": (x or {}).get("role"), "wip": (x or {}).get("wip")}))
        if not cols:
            raise c.Conflict("Mindestens eine Spalte nötig")
        if "next_week" not in seen:
            cols.append({"id": "next_week", "name": "Nächste Woche", "off": True})
        state_update(lambda st: st.__setitem__("kanban", {"cols": cols}))
    out, moves = {}, [m for m in (req.get("move") or [])[:500] if isinstance(m, dict)]
    if moves:
        cols, today = kanban_get()["cols"], dt.date.today()

        def move(k):
            L = []
            for m in moves:
                tid = tasks_note.tid_of(m)
                t = tasks.get(k, tid)
                if t and not t["geloescht"]:
                    L.append((tid, tasks.to_column(t, str(m.get("col") or ""), cols, today)))
            return tasks_note.change(Path(cfg["vault_path"]), cfg, k, L)
        out["undo"] = task_db(cfg, move)
    return dict(kanban_get(), **out)


def task_db(cfg, run):
    """Alles, was Aufgaben ändert, läuft hier durch: in der Datenbank ausführen, danach Projektplan und Seiten nachführen."""
    vault = Path(cfg["vault_path"])
    if not workplace.kern_on(vault):
        raise c.Conflict("Aufgaben ändern braucht die Datenbank. Einrichten unter Einstellungen › Datenbank.")
    r = workplace.kern_read(vault, run)
    plan_export_soon(cfg)
    ui_refresh_soon()
    return r


def bin_undo(cfg, rid):
    """„Zurücknehmen“ im Papierkorb. Bringt es die Zeile einer gelöschten Aufgabe zurück, gilt auch die Aufgabe wieder."""
    vault = Path(cfg["vault_path"])
    if not workplace.kern_on(vault):
        return neu.trash_undo(vault, cfg, rid)
    standing = lambda: workplace.kern_read(vault, lambda k: tasks_note.standing(vault, cfg, k))
    before = standing()
    res = neu.trash_undo(vault, cfg, rid)
    back = standing() - before
    if back:
        task_db(cfg, lambda k: tasks_note.restore(vault, cfg, k, sorted(back)))
    return res


def task_act(cfg, items, to, due=False):
    """Knopf an einer oder mehreren Aufgaben. „undo“ sind die Einträge im Änderungsprotokoll, damit nimmt /api/todo/undo alles zurück."""
    vault, today = Path(cfg["vault_path"]), dt.date.today()
    if not workplace.kern_on(vault):        # alter Vault-Modus: die Zeile in der Notiz ist die Aufgabe
        for x in items:
            c.modify_line(vault, x["path"], int(x.get("line") or 0), x["raw"], lambda l: c.set_marker(l, to, today))
        ui_refresh_soon()
        return {"changed": len(items)}
    nrs = task_db(cfg, lambda k: tasks_note.act(vault, cfg, k, items, to, today, due))
    if to in ("done", "cancel", "archiv"):
        ui_task_gone([x["raw"] for x in items])
    return {"undo": nrs, "changed": len(items)}


# Vorschläge von Claude für das Board: eine Datei, die Claude schreibt; erst ein Klick macht daraus eine Aufgabe
SUG_FILE = "System/Board-Vorschläge.md"
SUG_RE = re.compile(r"^\s*[-*]\s+\[ \]\s+(.+?)\s*$")


def board_sug(vault):
    f = vault / SUG_FILE
    if not c.WORKPLACE or not f.is_file():
        return []
    out = []
    lines = (c.read(f) or "").replace("\r", "").split("\n")
    for i, l in enumerate(lines):
        m = SUG_RE.match(l)
        if not m:
            continue
        txt = m.group(1)
        col = ""
        mc = re.search(r"\s*→\s*([^\[\]→]+)$", txt)
        if mc:
            col, txt = mc.group(1).strip(), txt[:mc.start()].strip()
        mp = re.search(r"\[\[([^\]|#]+)(?:\|[^\]]*)?\]\]", txt)
        proj = mp.group(1).strip() if mp else ""
        why = ""
        if i + 1 < len(lines):
            mw = re.match(r"^\s+[-*]\s+(?:Grund|Warum):\s*(.+)$", lines[i + 1])
            if mw:
                why = mw.group(1).strip()
        clean = re.sub(r"\s+", " ", re.sub(r"\[\[([^\]|#]+)(?:\|([^\]]*))?\]\]", lambda m_: m_.group(2) or m_.group(1), txt)).strip()
        out.append({"line": i, "raw": l, "text": clean, "task": re.sub(r"\s+", " ", re.sub(r"\[\[([^\]|#]+)(?:\|([^\]]*))?\]\]", lambda m_: m_.group(2) or m_.group(1),
                                                                   re.sub(r"\s*\[\[[^\]]+\]\]\s*$", "", txt))).strip() or clean,
                    "project": proj, "col": col, "why": why})
    return out[:40]


def board_sug_act(cfg, req):
    vault = Path(cfg["vault_path"])
    op, line, raw = req.get("op"), req.get("line"), str(req.get("raw") or "")
    cur = next((x for x in board_sug(vault) if x["line"] == line and x["raw"] == raw), None)
    if not cur:
        raise c.Conflict("Der Vorschlag hat sich inzwischen geändert. Bitte neu laden.")
    res = {"ok": True}
    if op == "accept":
        rel = ""
        if cur["project"]:
            try:
                rel = workplace.project(cur["project"])["path"]
            except c.Conflict:
                rel = ""
        task = cur["task"]
        if not rel:     # Projekt unbekannt: in die Daily, dann aber mit dem Namen im Text, sonst ginge der Bezug verloren
            rel = daily_today()["path"]
            task = cur["text"]
        r_ = workplace.task_add(vault, cfg, rel, task, str(req.get("due") or ""))
        res["path"] = rel
        if req.get("col") and str(r_.get("tid")).startswith("A-"):
            kanban_set(cfg, {"move": [{"tid": r_["tid"], "col": str(req["col"])}]})
    elif op != "drop":
        raise c.Conflict("Unbekannte Aktion")

    def fn(lines):
        if line < len(lines) and lines[line] == raw:
            nxt = line + 1 if line + 1 < len(lines) and re.match(r"^\s+[-*]\s+(?:Grund|Warum):", lines[line + 1]) else line
            return lines[:line] + lines[nxt + 1:]
        raise c.Conflict("Der Vorschlag hat sich inzwischen geändert. Bitte neu laden.")
    done = quellen._edit(vault, cfg, SUG_FILE, "Board-Vorschlag " + ("angenommen" if op == "accept" else "verworfen"), fn)
    if op == "drop":
        res["trash"] = done.get("trash")
    ui_refresh_soon()
    return res


# ======================================================================= Hinweise je Termin
def ev_key(e):
    return (e.get("start") or "")[:16] + "|" + (e.get("title") or "")


HINT_FIELDS = {"bring": "mitbringen", "expect": "erwarten", "": "hinweise"}


def hints_of(row):
    """Angaben zu einem Termin in der Form der Seiten: „Ich bringe ein“, „Ich erwarte“ und je Zeile ein Hinweis."""
    return [{"kind": x, "text": row[f].strip()} for x, f in HINT_FIELDS.items() if x and (row[f] or "").strip()] + [{"text": z.strip()} for z in (row["hinweise"] or "").split("\n") if z.strip()]


def hints_all():
    """{Schlüssel „Beginn|Titel“: Hinweise} aller Termine, die welche haben. Auch frühere Schlüssel eines verschobenen Termins führen hin."""
    vault, out = Path(load_cfg()["vault_path"]), {}
    if workplace.kern_on(vault):
        for _, key, former, v in workplace.kern_read(vault, lambda k: k.termin_schluessel()):
            L = hints_of(dict(zip(("mitbringen", "erwarten", "hinweise"), v)))
            if L:
                out.update({x: L for x in former if x not in out})
                out[key] = L
    return out


def hint_save(key, change):
    """change(row) gibt die geänderten Felder des Termins zurück."""
    vault = Path(load_cfg()["vault_path"])
    if not workplace.kern_on(vault):
        raise c.Conflict("Hinweise zu Terminen brauchen die Datenbank. Einrichten unter Einstellungen › Datenbank.")

    def run(k):
        T = k.termin_schluessel()
        rid = next((r[0] for r in T if r[1] == key), None) or next((r[0] for r in T if key in r[2]), None)
        if not rid:
            raise c.Conflict("Dieser Termin steht noch nicht in der Datenbank. Bitte den Kalender aktualisieren und noch einmal versuchen.")
        row = k.get("termin", rid)
        data = {f: v for f, v in change(row).items() if v != row[f]}
        if data:
            k.save("termin", data, rid, "Hinweise: %s" % row["titel"])
    workplace.kern_read(vault, run)
    try:
        export_hints(hints_all())
    except Exception as ex:
        print("Hinweise-Export:", ex)


def hint_add(key, text):
    line = re.sub(r"\s*\n\s*", " · ", (text or "").strip())[:4000]
    if not line:
        raise c.Conflict("Hinweis leer")
    hint_save(key, lambda r: {"hinweise": "\n".join(x for x in ((r["hinweise"] or "").strip(), line) if x)})


def blocks_follow(vault, moves):
    """Termin im Kalender verschoben oder umbenannt: Geblockte Vorbereitungszeit gehört weiter zu ihm."""
    if moves and workplace.kern_on(vault):
        workplace.kern_read(vault, lambda k: k.fuer_umziehen(moves))


FIELD_LBL = {"bring": "Ich bringe ein", "expect": "Ich erwarte"}


def hint_set(key, kind, text):
    """Feld „Ich bringe ein“ oder „Ich erwarte“ zu einem Termin, leer entfernt es."""
    if kind not in FIELD_LBL:
        raise c.Conflict("Unbekanntes Feld")
    hint_save(key, lambda r: {HINT_FIELDS[kind]: (text or "").strip()[:4000]})


def hint_line(x):
    return (FIELD_LBL[x["kind"]] + ": " if x.get("kind") in FIELD_LBL else "") + x["text"].replace("\n", " · ")


def hint_del(key, idx):
    """idx: Stelle in hints_of()"""
    def change(r):
        L = hints_of(r)
        if not 0 <= idx < len(L):
            return {}
        x = L.pop(idx)
        return {HINT_FIELDS[x["kind"]]: ""} if x.get("kind") else {"hinweise": "\n".join(y["text"] for y in L if not y.get("kind"))}
    hint_save(key, change)


def export_hints(h):
    """Schreibt die Hinweise kommender Termine in den Vault, damit die Routinen sie lesen."""
    cfg = load_cfg()
    vault = Path(cfg["vault_path"])
    today = dt.date.today().isoformat()
    rows = sorted((k, v) for k, v in h.items() if k[:10] >= today)
    lines = ["---", "typ: hinweise", "stand: " + dt.datetime.now().isoformat(timespec="minutes"), "---", "",
             "# Hinweise für Vorbereitungen", "",
             "Von Workplace erzeugt, nicht von Hand bearbeiten. Hinweise, die zu kommenden Terminen eingesprochen oder notiert wurden.", ""]
    for k, v in rows:
        start, title = k.split("|", 1)
        lines += ["## %s · %s" % (start.replace("T", " "), title), "termin: " + start, ""]
        lines += ["- " + hint_line(x) for x in v] + [""]
    if not rows:
        lines += ["Derzeit keine Hinweise.", ""]
    p = vault / c.PATHS["cockpit"] / "Hinweise für Vorbereitungen.md"
    c.write_text(p, "\n".join(lines), False)


# ======================================================================= Termine einordnen
INTERNAL = re.compile(r"wochenplanung|jour fixe|weekly|^sie folgen|^abgesagt", re.I)


def set_internal(words):
    """Interne Serien (Jour fixe, Weekly …) werden nicht vorbereitet; Liste in den Einstellungen."""
    global INTERNAL
    try:
        INTERNAL = re.compile("|".join(w for w in words if str(w).strip()) or "^$", re.I)
    except re.error:
        INTERNAL = re.compile("|".join(re.escape(w) for w in words if str(w).strip()) or "^$", re.I)
BLOCK = re.compile(r"vorbereit|blocker|fokuszeit|arbeitsblock|^fahrt|^rückfahrt|mittagspause|^anreise|^abreise", re.I)


def ev_kind(e):
    t = e.get("title") or ""
    if re.search(r"privat", t, re.I) or e.get("private"):
        return "priv"
    if e.get("optional") or e.get("recurring"):
        return "ser"
    dur = (dt.datetime.fromisoformat(e["end"]) - dt.datetime.fromisoformat(e["start"])).total_seconds() / 3600
    if BLOCK.search(t) or dur > 5:
        return "blk"
    if (e.get("meeting") or e.get("talk")) and not INTERNAL.search(t):
        return "prep"
    return "blk"


SEC_RE = re.compile(r"^##\s+(.+?)\s*\n(.*?)(?=^##\s|\Z)", re.M | re.S)


def prep_sections(body):
    return {m.group(1).strip(): m.group(2).strip() for m in SEC_RE.finditer(body or "")}


def due_iso(s, today):
    m = re.match(r"(\d{1,2})\.(\d{1,2})\.(\d{2,4})?", s or "")
    if not m:
        return None
    y = int(m.group(3)) if m.group(3) else today.year
    if y < 100:
        y += 2000
    try:
        d = dt.date(y, int(m.group(2)), int(m.group(1)))
    except ValueError:
        return None
    if not m.group(3):
        if (d - today).days > 180:
            d = d.replace(year=y - 1)
        elif (today - d).days > 180:
            d = d.replace(year=y + 1)
    return d.isoformat()


def workdays(today, n=10):
    d = today
    if d.weekday() >= 5:
        d += dt.timedelta(days=7 - d.weekday())
    d -= dt.timedelta(days=d.weekday())        # Montag dieser Woche
    out = []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += dt.timedelta(days=1)
    return out


# ======================================================================= Daten für die Oberfläche
_ui = {"data": None, "built": 0, "building": False, "error": None}
_ui_lock = threading.Lock()


def summ(body):
    out = []
    for l in (body or "").splitlines():
        t = l.strip()
        if not t or t.startswith(("---", "|", "<!--")):
            continue
        if t.startswith("#"):
            h = t.lstrip("#").strip()
            if h and not re.match(r"^\d{4}-\d{2}-\d{2}", h):
                out.append({"h": c.clean_md(h)})
            continue
        t = c.clean_md(re.sub(r"^[-*>]\s+(\[.\]\s+)?", "", t))
        if len(t) > 2:
            out.append({"p": t[:400]})
        if len(out) >= 80:
            break
    return out


_kern_auto = set()


def zugang_schreiben(v_):
    """System/Claude-Zugang.md: wie Claude den Kern über die Kommandozeile ändert, mit den Pfaden dieses Rechners.
    Eigene Datei der App, wird nur neu geschrieben, wenn sich der Inhalt ändert."""
    py = Path(sys.executable)
    if py.name.lower() == "pythonw.exe" and (py.parent / "python.exe").exists():
        py = py.parent / "python.exe"
    f = v_ / "System" / "Claude-Zugang.md"
    txt = K.zugang_text(str(v_), str(py), str(APP_DIR / "kern.py"))
    try:
        if not f.exists() or f.read_text(encoding="utf-8") != txt:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(txt, encoding="utf-8")
    except OSError:
        pass


def build_ui():
    cfg = load_cfg()
    set_internal(cfg["app"]["internal_series"])
    try:   # Workplace mit Datenbank: Spiegel-Dateien und Projektköpfe vor dem Lesen abgleichen
        v_ = Path(cfg.get("vault_path") or "")
        if daten.is_workplace(v_) and c.WORKPLACE and not K.exists(v_) and str(v_) not in _kern_auto:
            _kern_auto.add(str(v_))           # einmal je Ordner und Sitzung versuchen
            if not vault_import.own_format(v_) or workplace.kern_build(v_, cfg).get("fehler"):      # fremde oder unvollständige Notizen: erst fragen, siehe import_look
                push_msg("Vorhandene Notizen übernehmen", "In diesem Ordner liegen Notizen, die work/place noch nicht kennt. Unter Einstellungen › Datenbank siehst du Vorschläge und entscheidest selbst.", "einstellungen")
            else:
                rep = workplace.kern_build(v_, cfg, apply=True)
                log_protocol("Datenbank automatisch aufgebaut: " + ", ".join("%d %s" % (n, t) for t, n in rep["angelegt"].items()))
                push_msg("Datenbank angelegt", "Organisationen, Personen, Projekte und Termine stehen jetzt in der Datenbank.", "einstellungen")
        if daten.is_workplace(v_) and workplace.kern_on(v_):
            workplace.kern_sync(v_, cfg)      # Hinweise merkt sich die Datenbank selbst (Datenprüfung)
            zugang_schreiben(v_)
    except Exception:
        traceback.print_exc()
    if cfg.get("vault_path") and Path(cfg["vault_path"]).is_dir():
        note_tasks(cfg)
        _notes["match"] = workplace.kern_read(Path(cfg["vault_path"]), lambda k: task_match.count(k, _notes["rows"]) + len(note_findings.open_items(Path(cfg["vault_path"]), k, _notes["asks"]))) if workplace.kern_on(Path(cfg["vault_path"])) else 0
        notes_from_db(cfg)
    d = c.build_data(cfg)
    if d.get("error"):
        raise RuntimeError(d["error"])
    today = dt.date.fromisoformat(d["today"])
    now = dt.datetime.now()
    days = c.LAST.get("days", [])
    hide = c.LAST.get("hide_tags", set())
    projects = d["projects"]
    kmap = {p["name"]: p.get("kunde") for p in projects}
    # Institution einer Person (für Termine ohne Projekt und Zusagen)
    cinst = {}
    for cn in d.get("contacts") or []:
        ins = cn.get("inst")
        ins = ins[0] if isinstance(ins, list) and ins else ins
        if ins and isinstance(ins, str) and ins.strip().lower() != str(cfg["app"].get("company") or "").strip().lower():
            cinst[cn["name"].lower()] = ins
    # ---------- Kunden
    ku = {}
    for p in projects:
        if p["group"] == "done" or not p.get("kunde") or p["kunde"].lower() in {x.lower() for x in cfg["app"]["no_client_folders"]}:
            continue
        k = ku.setdefault(p["kunde"], {"name": p["kunde"], "projects": [], "paths": {}, "inst": set()})
        k["projects"].append(p["name"])
        k["paths"][p["name"]] = p["path"]
        k["inst"].update(p.get("inst") or [])
    try:   # frisch angelegte Kundenordner ohne Projekt auch zeigen (nicht im Workplace: dort sind Kunden Organisationen aus der Datenbank)
        for kn in ([] if c.WORKPLACE and c.LAST.get("ix") else workplace.kunden_folders(Path(cfg["vault_path"]), cfg, set(ku))):
            ku[kn] = {"name": kn, "projects": [], "paths": {}, "inst": set()}
    except Exception:
        traceback.print_exc()
    ix = c.LAST.get("ix") if c.WORKPLACE else None
    if ix:   # Workplace: Kunde ist, wer als Kunde/Interessent geführt wird oder ein Projekt hat
        for o in ix.orgs():
            if o["art"].lower() in ix.KUNDE_ARTEN and o["name"] not in ku:
                ku[o["name"]] = {"name": o["name"], "projects": [], "paths": {}, "inst": set()}
            elif o["art"].lower() == "intern":
                ku.pop(o["name"], None)         # eigene Organisation ist kein Kunde (ihre Projekte bleiben im Workplace)
    for k in ku.values():
        k["inst"] = sorted(k["inst"])
    kunden = sorted(ku.values(), key=lambda k: k["name"].lower())
    try:
        kunden = neu.kunden_details(kunden, d, cfg)
    except Exception:
        traceback.print_exc()
    # ---------- Vorbereitungen von Claude
    preps_by_termin = {}
    for b in d["briefings"]:
        if b["typ"] == "terminvorbereitung" and b["termin"]:
            t = b["termin"][:16]
            if t not in preps_by_termin or b["mtime"] > preps_by_termin[t]["mtime"]:
                preps_by_termin[t] = {"path": b["path"], "mtime": b["mtime"], "sec": prep_sections(b["body"])}
    pmap = {(p["start"], p["title"]): p for p in d["preps"]}
    da = {ev_key(e) for e in d["events"]}
    db_tidy(Path(cfg["vault_path"]))
    blocks_follow(Path(cfg["vault_path"]), list(c.LAST.get("kal_moves") or []) + [(alt, ev_key(e)) for e in d["events"] for alt in e.get("frueher") or [] if alt not in da])
    hints = hints_all()

    def prep_zu(e):         # auch nach dem Verschieben: Vorbereitung liegt noch unter dem früheren Beginn
        return next((preps_by_termin[t] for t in [e["start"][:16]] + [x[:16] for x in reversed(e.get("frueher") or [])] if t in preps_by_termin), None)
    # ---------- Termine der Woche (diese und nächste)
    wd = workdays(today, 10)
    news_link = {n["id"]: n.get("link") for n in d["news"]["items"]}

    def evd(e):
        p = pmap.get((e["start"], e["title"]))
        k = ev_kind(e)
        key = ev_key(e)
        return {"key": key, "start": e["start"], "end": e["end"], "title": e["title"], "loc": (e.get("loc") or "")[:80],
                "project": e.get("project"), "kunde": kmap.get(e.get("project")) or next((cinst[n.lower()] for n in (e.get("persons") or []) if n.lower() in cinst), None),
                "project_path": e.get("project_path"), "persons": e.get("persons") or [],
                "optional": e.get("optional", False), "recurring": e["recurring"], "meeting": e["meeting"],
                "talk": e.get("talk", False), "kind": k, "cats": (e.get("cats") or [])[:4],
                "todos": [re.sub(r"\s*#zusage\b", "", t["text"]) for t in (p["todos"] if p else [])][:6],
                "note": e.get("note"),
                "snips": [{"date": s["date"], "text": s["text"]} for s in (p["snippets"] if p else [])][:4],
                "news": [{"title": n["title"], "via": n.get("via") or n["source"], "date": n["date"],
                          "link": n.get("link") or news_link.get(n.get("id"))} for n in ((p.get("news") or []) if p else [])][:4],
                "people": [{"name": x["name"], "inst": x.get("inst"), "funktion": x.get("funktion"), "last": x.get("last")}
                           for x in (p["persons"] if p else [])][:4],
                "followup": p.get("followup") if p else e.get("followup"),
                "prep": prep_zu(e), "tnr": e.get("tnr"),
                "hints": hints.get(key, [])}
    weekev, allday = {}, {}
    for day in wd:
        iso = day.isoformat()
        evs = [x for x in d["events"] if x["start"][:10] == iso and not x.get("follow")]
        weekev[iso] = [evd(x) for x in evs if not x["allday"]]
        allday[iso] = list(dict.fromkeys(x["title"] for x in evs if x["allday"]))      # derselbe Feiertag aus zwei Kalendern nur einmal
    # Kalender über mehrere Wochen (vor und zurück): schlanke Einträge für alle Tage außerhalb der zwei Wochen oben
    calev, calad = {}, {}
    wset = {x.isoformat() for x in wd}
    for x in d["events"]:
        iso = x["start"][:10]
        if iso in wset or x.get("follow"):
            continue
        if x["allday"]:
            if x["title"] not in calad.setdefault(iso, []):
                calad[iso].append(x["title"])
            continue
        calev.setdefault(iso, []).append({"key": ev_key(x), "start": x["start"], "end": x["end"], "title": x["title"], "loc": (x.get("loc") or "")[:80],
                                          "kunde": kmap.get(x.get("project")) or next((cinst[n.lower()] for n in (x.get("persons") or []) if n.lower() in cinst), None),
                                          "project": x.get("project"), "persons": x.get("persons") or [], "kind": ev_kind(x), "talk": x.get("talk", False),
                                          "cats": (x.get("cats") or [])[:4], "todos": [], "lite": True, "tnr": x.get("tnr"),
                                          "project_path": x.get("project_path"), "note": x.get("note"), "hints": hints.get(ev_key(x), []),
                                          "prep": {k: v for k, v in (prep_zu(x) or {}).items() if k != "sec"} or None})
    geplant = neu.slots_als_termine(slots_lesen(Path(cfg["vault_path"])))      # Eingeplantes belegt die Zeit ebenso
    cap = c.capacity(d["events"] + geplant, wd[0] if wd[0] > today else today, cfg)
    cap += c.capacity(d["events"] + geplant, wd[5], cfg)
    # heute (auch am Wochenende) für Schwebefenster und Erinnerungen
    todays = [evd(x) for x in d["events"] if x["start"][:10] == today.isoformat() and not x["allday"] and not x.get("follow")]
    upcoming = [evd(x) for x in d["events"] if today.isoformat() <= x["start"][:10] <= (today + dt.timedelta(days=4)).isoformat()
                and not x["allday"] and not x.get("follow")]
    # Projekttermine für den Schreibtisch: 90 Tage voraus (die 4-Tage-Liste reicht dort nicht)
    upcoming_p = [evd(x) for x in d["events"] if today.isoformat() <= x["start"][:10] <= (today + dt.timedelta(days=90)).isoformat()
                  and not x["allday"] and not x.get("follow") and x.get("project")]
    belegt = {}         # belegte Zeiten der nächsten 90 Tage für „Zeitblock einplanen“ (nur Uhrzeiten; ganztags = True)
    for x in d["events"]:
        if not today.isoformat() <= x["start"][:10] <= (today + dt.timedelta(days=90)).isoformat() or x.get("follow") or x.get("optional") or x.get("busy") == "FREE":
            continue
        if x["allday"]:
            if x.get("busy") == "OOF" or re.search(r"urlaub|krank", x["title"], re.I):
                belegt.setdefault(x["start"][:10], []).append(["00:00", "23:59"])
        else:
            belegt.setdefault(x["start"][:10], []).append([x["start"][11:16], x["end"][11:16] if x["end"][:10] == x["start"][:10] else "23:59"])
    # ---------- Aufgaben
    zus = []
    if c.WORKPLACE and c.LAST.get("ix"):      # Zusagen sind Aufgaben, die jemand bekommt oder jemand anderes erledigt
        ix_ = c.LAST["ix"]
        name = lambda rel: ix_.items[rel]["name"] if rel in ix_.items else None
        for t in ix_.tasks:
            if t["zusage"] and not t["done"] and not re.search(r"(?<!\S)#archiv\b", t["raw"]):
                who = ", ".join(ix_.promise_people(t))
                zus.append({"id": t["id"], "tid": t.get("tid"), "person": who, "text": t["text"], "since": t.get("since"), "mine": t["mine"], "src": t["path"], "path": t["path"], "line": t["line"], "raw": t["raw"],
                            "due": t["due"], "due_raw": t["due"], "sched": t.get("sched") or "", "project": name(t["projekt"]), "kunde": name(t["org"]) or cinst.get(who.lower())})
    for z in zus:
        z.update(task_split.view(z["text"]))
    tf = lambda t: {k: t.get(k) for k in ("id", "text", "path", "line", "raw", "project", "col", "sched", "due", "source")} | \
        {"kunde": neu.kunde_of(t, projects) or ("Daily Notes" if t["project"].startswith("Daily") else "Sonstige")}
    todos = d["todos"]
    follow = []
    for f in d["followups_missing"]:
        follow.append({"date": f["date"], "meetings": [{"title": e["title"], "start": e["start"], "project": e.get("project"), "persons": e.get("persons") or []} for e in f["meetings"]]})
    # ---------- Daily Notes
    dd = sorted(days, key=lambda x: x["date"], reverse=True)[:14]
    dailies = [{"date": x["date"], "title": x["title"], "kontakte": x["kontakte"][:8],
                "tags": [t for t in x["tags"] if t.lower() not in hide][:6], "path": x["path"],
                "todos": len(x.get("todos") or []), "body": summ(x.get("_body"))} for x in dd]
    # ---------- Themenradar: 13 Wochen zurück, 13 voraus
    wk = lambda date: tuple(date.isocalendar()[:2])
    back = [wk(today - dt.timedelta(weeks=i)) for i in range(13, 0, -1)]
    ahead = [wk(today + dt.timedelta(weeks=i)) for i in range(0, 13)]
    bi = {w: i for i, w in enumerate(back)}
    ai = {w: i for i, w in enumerate(ahead)}
    B, A, BN, AE = {}, {}, {}, {}
    for x in days:
        w = wk(dt.date.fromisoformat(x["date"]))
        if w in bi or w == ahead[0]:      # Notizen der laufenden Woche zählen in deren Spalte (vorn bei „voraus“)
            for t in x["tags"]:
                tl = t.lower()
                if tl in hide or tl == "daily":
                    continue
                if w in bi:
                    B.setdefault(tl, [0] * 13)[bi[w]] += 1
                else:
                    A.setdefault(tl, [0] * 13)[0] += 1
                BN.setdefault(tl, []).append(x["date"])
    ptags = {p["name"]: [t.lower() for t in p["tags"] if t.lower() not in hide] for p in projects}
    for e in d["events"]:
        w = wk(dt.date.fromisoformat(e["start"][:10]))
        if w in ai and e.get("project") and e["meeting"] and not e.get("optional"):
            for t in ptags.get(e["project"], []):
                A.setdefault(t, [0] * 13)[ai[w]] += 1
                AE.setdefault(t, [[] for _ in range(13)])[ai[w]].append({"d": e["start"][:16], "t": e["title"][:90], "pr": e["project"]})
    z13 = [0] * 13
    tags = sorted(set(B) | set(A), key=lambda t: -(sum(B.get(t, z13)[-6:]) * 2 + sum(A.get(t, z13)[:6]) * 2 +
                                                   sum(B.get(t, z13)) + sum(A.get(t, z13))))[:14]
    heat = {"back": [w[1] for w in back], "ahead": [w[1] for w in ahead],
            "rows": [{"tag": t, "b": B.get(t, z13), "a": A.get(t, z13), "notes": sorted(set(BN.get(t, [])))[-5:],
                      "ae": AE.get(t, [[] for _ in range(13)])} for t in tags],
            "last_ahead": max((e["start"][:10] for e in d["events"]), default="")}
    # ---------- News und Events
    data = {
        "version": VERSION, "today": today.isoformat(), "generated": now.isoformat(timespec="seconds"),
        "vault_name": cfg["vault_name"], "vault_path": cfg["vault_path"], "calendar": d["calendar"],
        "periods": tasks.periods(today), "plan_days": {k: v.isoformat() for k, v in tasks_note.plan_days(today).items() if v},
        "days": [x.isoformat() for x in wd], "planev": plan_days(Path(cfg["vault_path"])), "weekev": weekev, "allday": allday, "calev": calev, "calad": calad, "cap": cap,
        "todays": todays, "belegt": belegt, "upcoming": upcoming, "upcoming_p": upcoming_p,
        "kunden": kunden,
        "heat": heat, "dailies": dailies, "rollen": {p["name"]: p["rolle"] for p in (c.LAST or {}).get("projects") or [] if p.get("rolle")},
        "zusall": zus, "follow": follow,
        "todayT": [tf(t) for t in todos if t["col"] == "today"],
        "weekT": [tf(t) for t in todos if t["col"] == "week"],
        "inbox": [tf(t) for t in todos if t["col"] in ("inbox", "cleanup")],
        "board": {"counts": {k: sum(1 for t in todos if t["col"] == k) for k in ("inbox", "today", "week", "next", "later", "hold", "cleanup")}},
        "upload": len(d["inbox"]["upload"]), "braindump": len(d["inbox"]["braindump"]),
        "build_ms": d["build_ms"],
    }
    try:   # Zusatzdaten für das große Cockpit (Board, Vorbereitungsblöcke, Eingang, Papierkorb)
        data.update(neu.extra(d, data, cfg, today, dict(state_get(), slots=slots_lesen(Path(cfg["vault_path"]))), Path(cfg["vault_path"])))
        cols = kanban_get()["cols"]
        place = {t["tid"]: tasks.column({"status": t["status"], "spalte": t["column"], "geplant": t["sched"] or "", "frist": t["due"] or ""}, cols, today) for t in todos if t.get("status")}
        for t in data["boardT"]:
            t.update(task_split.view(t["text"]))
        for t in data["boardT"] + zus:
            t["kb"] = place.get(t["tid"], "")
        data["packT"] = open_packages(Path(cfg["vault_path"]), cols, today)
    except Exception:
        traceback.print_exc()
    return data


def open_packages(vault, cols, today):
    """Arbeitspakete ohne offene Aufgabe als Karten für das Board. Die Spalte folgt wie bei Aufgaben aus Stand und Enddatum."""
    if not workplace.kern_on(vault):
        return []
    done = {p["name"] for p in (c.LAST or {}).get("projects") or [] if p.get("group") in ("done", "paused")}
    L = [x for x in workplace.kern_read(vault, lambda k: board.cards(k, c.SELF_NAMES)) if x["project"] not in done]
    for x in L:
        state = "wartet" if x["wait"] else "in Arbeit" if x["status"] == "active" else "offen"
        x["kb"] = tasks.column({"status": state, "spalte": "", "geplant": "", "frist": x["due"]}, cols, today)
    return L


def ui_get(force=False, wait=True):
    """Liefert die zwischengespeicherten Daten; baut neu, wenn sie älter als zwei Minuten sind.
    force mit wait heißt „es hat sich etwas geändert“: Läuft gerade ein Bau, kennt er die Änderung noch nicht, dann folgt ein zweiter."""
    started, want = False, None
    with _ui_lock:
        if force and wait:
            want = _ui["want"] = _ui.get("want", 0) + 1
            _ui["dirty"] = True
        stale = _ui["data"] is None or time.time() - _ui["built"] > 120
        if (force or stale) and not _ui["building"]:
            _ui["building"] = True
            started = True
    if started:
        threading.Thread(target=_ui_build, daemon=True).start()
    if want is not None:
        return ui_fresh(240, want)
    if wait and _ui["data"] is None:
        t0 = time.time()
        while _ui["building"] and time.time() - t0 < 240:
            time.sleep(0.2)
    return _ui["data"]


def _ui_build():
    _ui["building"] = True
    want = _ui.get("want", 0)
    try:
        # Kam während des Bauens eine Änderung (dirty), wird gleich noch einmal gebaut, damit nichts Veraltetes stehen bleibt
        for _ in range(3):
            _ui["dirty"] = False
            want = _ui.get("want", 0)
            t_ = time.time()
            data = build_ui()
            if isinstance(data, dict):
                data["ui_ms"] = int((time.time() - t_) * 1000)   # Bauzeit, sichtbar unter Einstellungen › Entwickler
            with _ui_lock:
                _ui["data"], _ui["built"], _ui["error"] = data, time.time(), None
                _ui["have"] = max(_ui.get("have", 0), want)
            if not _ui.get("dirty"):
                break
    except Exception as ex:
        traceback.print_exc()
        _ui["error"], _ui["fehl"] = str(ex), want
    finally:
        _ui["building"] = False
    try:
        HOOKS["status_changed"](ampel())
    except Exception:
        pass


def ui_refresh_soon():
    file_history.FILES.stale()          # die Seite „Dateien“ liest den Vault beim nächsten Blick neu
    with _ui_lock:
        _ui["built"] = 0
        _ui["dirty"] = True
        _ui["want"] = _ui.get("want", 0) + 1
    threading.Thread(target=lambda: ui_get(force=True, wait=False), daemon=True).start()


def ui_fresh(limit=60, want=None):
    """Wartet, bis die Daten nach der letzten Änderung (oder der Änderung Nummer want) neu gebaut sind (für Ansichten direkt nach einer Aktion)."""
    t0 = time.time()
    while time.time() - t0 < limit:
        stale = _ui.get("have", 0) < (_ui.get("want", 0) if want is None else want) or not _ui["built"]
        if not stale:
            break
        if not _ui["building"]:
            # Ist der Bau für genau diesen Stand gescheitert (z. B. noch kein Vault), hilft Warten nicht: Die Seite soll den Fehler gleich zeigen
            if _ui["error"] and _ui.get("fehl", -1) >= _ui.get("want", 0):
                break
            ui_get(force=True, wait=False)
        time.sleep(0.1)
    return _ui["data"]


_ixn = {"want": -1, "at": 0.0, "ix": None, "vault": ""}
_ixn_lock = threading.Lock()


def ix_now(cfg):
    """Verzeichnis der Organisationen, Personen und Projekte auf aktuellem Stand, ohne auf den Neuaufbau der ganzen
    Oberfläche zu warten. Der dauert in großen Vaults lange, und solange Notizen geschrieben werden, beginnt er von vorn."""
    if not c.WORKPLACE:
        return None
    want, ix = _ui.get("want", 0), c.LAST.get("ix")
    if ix and _ui["built"] and _ui.get("have", 0) >= want:
        return ix
    with _ixn_lock:
        if _ixn["ix"] is None or _ixn["vault"] != cfg["vault_path"] or _ixn["want"] != want or time.time() - _ixn["at"] > 5:
            t0 = dt.date.today().isoformat()
            _ixn.update(ix=daten.Index(Path(cfg["vault_path"]), t0), want=want, vault=cfg["vault_path"], at=time.time())
        return _ixn["ix"]


# ======================================================================= Aufgaben: Wächter und Sofort-Abgleich (ab 2.0.82)
# Ein Haken soll sofort auf allen Seiten stimmen, nicht erst nach dem nächsten großen Neuaufbau.
# Und was Obsidian, die KI oder das Handy in den Notizen ändern, soll work/place von selbst bemerken.
WATCH_SKIP = {"Dokumente", "Artefakte", "_Archiv", "node_modules", ".git"}
_vwatch = {"sig": None, "vault": "", "last": 0.0}


def vault_sig(vault: Path):
    """Fingerabdruck der Notizen mit Aufgaben (Projekte, Daily Notes, Inbox, Cockpit): Anzahl, Größen, Änderungszeiten."""
    n, tot, mx, namen = 0, 0, 0, 0
    wurzeln = [vault / c.PATHS[key] for key in ("projects", "daily", "inbox", "cockpit") if c.PATHS.get(key)]
    if c.WORKPLACE:         # auch Notiztexte und Umbenennungen bei Personen, Organisationen, Terminen
        wurzeln += [vault / d for d in ("Personen", "Organisationen", "Termine")]
    for root in wurzeln:
        if not root.is_dir():
            continue
        stack = [str(root)]
        while stack:
            d = stack.pop()
            try:
                with os.scandir(d) as it:
                    for e in it:
                        if e.name.startswith("."):
                            continue
                        try:
                            if e.is_dir(follow_symlinks=False):
                                if e.name not in WATCH_SKIP:
                                    stack.append(e.path)
                            elif e.name.endswith(".md"):
                                st = e.stat()
                                n += 1
                                # Umbenennen ändert weder Größe noch Zeit; Zeit in Nanosekunden, sonst fallen zwei Änderungen je Millisekunde zusammen
                                namen ^= zlib.crc32(("%s|%d|%d" % (e.path, st.st_mtime_ns, st.st_size)).encode("utf-8", "replace"))
                                tot += st.st_size
                                mx = max(mx, st.st_mtime_ns)
                        except OSError:
                            continue
            except OSError:
                continue
    try:                    # exportierter Kalender: verschobene Termine ohne Klick übernehmen
        k = (vault / (load_cfg().get("calendar_file") or "System/calendar.ics")).stat()
        kal = (k.st_mtime_ns, k.st_size)
    except OSError:
        kal = None
    return (n, tot, mx, namen, kal)


_notes = {"sig": None, "again": 0.0, "diff": [], "rows": [], "asks": [], "match": 0}       # diff: Zeilen, die etwas anderes sagen als ihre Aufgabe, rows: Zeilen mit Nummer, asks: neue Zeilen von außerhalb, über die der Nutzer entscheidet, match: Zahl der Vorschläge (task_match, note_findings)
_notes_lock = threading.Lock()


_job_lines = {}          # Lauf der KI: Aufgabenzeilen ohne Nummer, die schon vor ihm dastanden


def input_job(q):
    """Verarbeitet dieser Lauf eine Eingabe des Nutzers (Diktat, Sprachnotiz, abgelegte Datei, Auftrag an die KI)? Nur dann werden neue
    Zeilen daraus ohne Nachfrage zu Aufgaben. Was die KI von sich aus in Notizen findet, etwa im Morgenbriefing, ist ein Vorschlag."""
    return q["kind"] in ("diktat", "dateien", "officeki") or q["kind"] == "routine" and q["payload"] in workplace.HEAD_JOBS


def numberless(cfg):
    """Alle offenen Aufgabenzeilen, die noch keine Nummer haben."""
    return {tasks_note.line_key(t["path"], t["raw"]) for t in aufgaben.scan(Path(cfg["vault_path"]), cfg) if t["open"] and not t["tid"]}


def entered_here(t):
    """Wurde diese Zeile in work/place eingegeben?"""
    x = tasks_note.line_key(t["path"], t["raw"])
    return x in tasks_note.OWN or any(x not in before for before in list(_job_lines.values()))


def note_tasks(cfg, force=False):
    """Neue Aufgaben, die in work/place eingegeben wurden, aus den Notizen in die Datenbank übernehmen und nachsehen, was Notizen sonst noch sagen.
    Zeilen von außerhalb ändern nichts, sie werden zu Vorschlägen (_notes["asks"], _notes["diff"]).
    Eine Notiz, in der gerade geschrieben wird, kommt nach einer kurzen Pause dran."""
    vault = Path(cfg.get("vault_path") or "")
    if not workplace.kern_on(vault):
        return
    with _notes_lock:
        try:
            sig = (str(vault), vault_sig(vault))
            if _notes["sig"] == sig and not force and not (_notes["again"] and time.time() >= _notes["again"]):
                return
            old = files_once(cfg, vault)
            rows = aufgaben.scan(vault, cfg)
            with workplace.kern_of(vault) as k:
                r = tasks_note.read(vault, cfg, k, rows, old, tasks_note.QUIET if old is None else 0, entered_here if old is None else lambda t: True)     # old: einmalige Übernahme beim Einrichten
                if r["changed"]:
                    rows = aufgaben.scan(vault, cfg)
                _notes["diff"] = tasks_note.differences(k, rows, vault)
            if old is not None:
                state_update(lambda st: st.__setitem__("kanban", {"cols": (st.get("kanban") or {}).get("cols") or []}))
            key = lambda t: tasks_note.line_key(t["path"], t["raw"])
            left = [t for t in rows if t["open"] and not t["tid"]]
            known, seen = {key(t) for t in _notes["asks"]}, {(t["path"], t["line"]) for t in r["asks"]}
            asks = [t for t in rows if t["open"] and (t["path"], t["line"]) in seen] + [t for t in left if key(t) in known and not entered_here(t) and (t["path"], t["line"]) not in seen]      # bekannte Fragen bleiben stehen, auch wenn die Notiz gerade geschrieben wurde
            _notes["rows"], _notes["asks"] = [t for t in rows if t["tid"]], asks
            tasks_note.OWN &= {key(t) for t in left}
            asked = {(t["path"], t["line"]) for t in asks}
            waiting = any((t["path"], t["line"]) not in asked for t in left)
            _notes.update(sig=(str(vault), vault_sig(vault)), again=time.time() + tasks_note.QUIET + 2 if waiting else 0.0)
            if r["new"]:
                log_protocol("%s aus Notizen übernommen (Papierkorb: %s)" % ("1 Aufgabe" if len(r["new"]) == 1 else "%d Aufgaben" % len(r["new"]), r["trash"]))
        except Exception as ex:
            traceback.print_exc()
            akt_log("Aufgaben aus den Notizen: %s" % str(ex)[:120], "fehler")


def task_match_act(cfg, req):
    """Seite „Zu ordnen“ unter Board: Vorschläge ansehen, übernehmen oder ablehnen, auch viele auf einmal.
    Antwort: undo = Einträge für „Rückgängig“ (Aufgaben), said = gemerkte Antworten, die op „again“ wieder zur Frage macht."""
    vault, op = Path(cfg["vault_path"]), str(req.get("op") or "")
    L = lambda f: [x for x in (req.get(f) or [])[:1000]]
    out, tids = {}, [str(x) for x in L("tids")]
    if op == "assign":
        items = [(str(x.get("tid")), str(x.get("project") or "")) for x in L("items") if isinstance(x, dict)]
        out["said"] = []

        def run(k):
            undo = task_match.assign(vault, cfg, k, [x for x in items if x[1]])
            out["said"] = [task_match.refuse(k, tid) for tid, pid in items if not pid]
            return undo
        out["undo"] = task_db(cfg, run)
    elif op == "refuse":                        # dieses Projekt ist es nicht
        out["said"] = task_db(cfg, lambda k: [task_match.refuse(k, str(x.get("tid")), str(x.get("project") or "")) for x in L("items") if isinstance(x, dict)])
    elif op == "merge":
        pairs = [(str(x.get("keep")), str(x.get("drop"))) for x in L("pairs") if isinstance(x, dict)] or [(str(req.get("keep")), str(req.get("drop")))]

        def run(k):
            undo, failed = [], 0
            for keep, drop in pairs:
                try:
                    undo += task_match.merge(vault, cfg, k, keep, drop)
                except k.Error:
                    if len(pairs) == 1:
                        raise
                    failed += 1                 # die übrigen Paare hängen nicht davon ab, das Paar steht danach wieder in der Liste
            return undo, failed
        out["undo"], out["failed"] = task_db(cfg, run)
    elif op == "different":
        pairs = [(str(x.get("keep")), str(x.get("drop"))) for x in L("pairs") if isinstance(x, dict)] or [(str(req.get("keep")), str(req.get("drop")))]
        out["said"] = task_db(cfg, lambda k: [task_match.refuse(k, drop, same_as=keep) for keep, drop in pairs])
    elif op == "delete":
        out["undo"] = task_db(cfg, lambda k: tasks_note.delete(vault, cfg, k, tids))
    elif op == "done":
        out["undo"] = task_db(cfg, lambda k: tasks_note.change(vault, cfg, k, [(tid, {"status": "erledigt"}) for tid in tids]))
    elif op == "again":
        task_db(cfg, lambda k: task_match.ask_again(k, [str(x) for x in L("said")]))
        with _notes_lock:
            _notes["sig"] = None
    elif op == "context":                       # die Zeilen um eine Aufgabe herum, nur zum Lesen
        return note_findings.around(vault, str(req.get("path") or ""), tid=str(req.get("tid") or ""), line=int(req.get("line") or 0))
    elif op in ("take", "leave"):               # was Notizen sagen: übernehmen oder nicht
        want = {str(x) for x in L("keys")}
        chosen = {str(x): str(y or "") for x, y in (req.get("projects") or {}).items()} if isinstance(req.get("projects"), dict) else {}
        out["said"] = []
        with _notes_lock:
            items = [x for x in workplace.kern_read(vault, lambda k: note_findings.open_items(vault, k, _notes["asks"])) if x["key"] in want]
            if len(items) < len(want):
                raise c.Conflict("Die Notiz wurde inzwischen geändert. Bitte neu laden.")
            lines = {tasks_note.line_key(x["path"], "- [ ] " + x["text"]) for x in items if x["kind"] == "task"}

            def run(k):
                if op == "take":
                    if lines:
                        tasks_note.read(vault, cfg, k, quiet=0, own=lambda t: tasks_note.line_key(t["path"], t["raw"]) in lines)
                        other = {x["key"]: chosen[x["key"]] for x in items if x["kind"] == "task" and chosen.get(x["key"], x["projekt_id"]) != x["projekt_id"]}
                        if other:               # auf der Seite wurde ein anderes Projekt gewählt, als die Notiz nahelegt
                            made = {note_findings.key("task", t["pfad"], t["text"]): "A-%d" % t["nr"] for t in tasks.rows(k)}
                            task_match.assign(vault, cfg, k, [(made[x], pid or None) for x, pid in other.items() if x in made])
                    for x in items:
                        if x["kind"] == "value":
                            note_findings.take_value(k, x)
                for x in items:
                    if op == "leave" or x["kind"] == "value":
                        rid = task_match.answer_line(k, x, "accepted" if op == "take" else "rejected")
                        if op == "leave":
                            out["said"].append(rid)
            if op == "take" and any(x["kind"] == "value" for x in items):
                workplace.kern_write(vault, cfg, run)       # auch Projektnotiz und Seiten nachführen
                ui_refresh_soon()
            else:
                task_db(cfg, run)
            _notes["sig"] = None
    if out or op == "again":        # die Liste holt sich die Seite danach selbst, sie braucht in großen Vaults mehrere Sekunden
        return out
    note_tasks(cfg)
    return dict(workplace.kern_read(vault, lambda k: dict(task_match.view(k, _notes["rows"]), notes=note_findings.open_items(vault, k, _notes["asks"]))))


def notes_from_db(cfg):
    """Neue Beitrags-Ideen der KI übernehmen, dann die Listen, die nur Ausgabe sind, auf den Stand der Datenbank bringen."""
    vault = Path(cfg.get("vault_path") or "")
    if not workplace.kern_on(vault):
        return
    sources_once(cfg, vault)
    new = vault / bt_new_rel()
    try:
        if new.is_file() and time.time() - new.stat().st_mtime >= tasks_note.QUIET and (c.JOBS.get("routine:beitraege") or {}).get("status") != "running":
            n = workplace.kern_read(vault, lambda k: events_posts.take_new(k, c.read(new)))
            folder = neu._trash_dir(vault, cfg, "Beitrags-Ideen übernommen")
            shutil.move(str(new), str(folder / "Neue Ideen.txt"))
            log_protocol("Social Media: %d neue Beitrags-Ideen übernommen" % n)
        workplace.kern_read(vault, lambda k: events_posts.publish(vault, k, c.PATHS["cockpit"], bt_rel()))
    except (OSError, c.Conflict) as ex:
        print("Listen aus der Datenbank:", ex)


SOURCES_WAIT = 30 * 60      # seconds the move waits for a missing note, after that the note counts as not there
_sources_wait = {}          # vault -> since when a note is missing


def sources_once(cfg, vault):
    """Einmal je Datenbank: Quellen aus Quellen.md und Kalender aus Veranstaltungen.md in die Tabelle source übernehmen (source_list.py).
    Vorher entstehen eine Kopie der Datenbank und Kopien beider Notizen im Papierkorb."""
    try:
        if workplace.kern_read(vault, source_list.taken):
            return
        texts, rels = [], (c.NEWS_FILE, c.EV_FILE)
        if not all((vault / r).is_file() for r in rels) and c.NEWS_DB.is_file():       # news were read before: the note may not be synced yet
            _sources_wait.setdefault(str(vault), time.monotonic())
            if time.monotonic() - _sources_wait[str(vault)] < SOURCES_WAIT:
                return
        for rel in rels:
            p = vault / rel
            texts.append(K.read_text(p) if p.is_file() else "")
        if None in texts:                       # gerade nicht lesbar (Sync): beim nächsten Mal
            return
        try:
            fields = json.loads((APP_DIR / "web" / "fields.json").read_text(encoding="utf-8"))["fields"]
            catalogue = [(s["url"], s["kind"]) for f in fields for s in f["sources"]]
        except (OSError, ValueError, KeyError):
            catalogue = []
        copy = ""
        if source_list.plan(texts[0], texts[1])[0]:
            copy = upgrade.backup(K.db_path(vault), "kern vor Umzug der Quellen")
            folder = neu._trash_dir(vault, cfg, "Quellen umgezogen")
            for rel, text in zip(rels, texts):
                if text:
                    neu._keep_copy(vault, folder, rel)
        rep = workplace.kern_read(vault, lambda k: source_list.take_over(k, texts[0], texts[1], catalogue, copy))
        if rep and (rep["new"] or rep["left"]):
            log_protocol("Quellen in die Datenbank übernommen: %d, ausgelassen: %d (Kopie: %s)" % (rep["new"], len(rep["left"]), copy))
            akt_log("%d Quellen stehen jetzt unter Einstellungen › Quellen und KI%s" % (rep["new"], ", %d ausgelassen" % len(rep["left"]) if rep["left"] else ""), "ok")
    except Exception as ex:                     # die Notizen sind unverändert, der nächste Lauf versucht es wieder
        traceback.print_exc()
        akt_log("Umzug der Quellen nicht geklappt (%s)" % str(ex)[:80], "fehler")


def files_once(cfg, vault):
    """Einmal je Datenbank (2.7.0): Zusagen, Veranstaltungen, Vorträge, Beiträge, Hinweise und Stichworte aus ihren früheren Dateien übernehmen (take_over.py).
    Gibt die gemerkten Board-Spalten der Aufgaben ohne Nummer zurück, None, wenn es schon erledigt ist."""
    with workplace.kern_of(vault) as k:
        if k.db.execute("SELECT 1 FROM meta WHERE k = ?", (take_over.DONE,)).fetchone():
            return None
        st = state_get()
        board = st.get("kanban") or {}
        text = lambda name: K.read_text(vault / c.PATHS["cockpit"] / name) or ""
        words = load_json_kept(DATA_DIR / "aliases.json")
        words = words if isinstance(words, dict) else {}
        rows = aufgaben.scan(vault, cfg)
        keys = {}
        for rid, key, former, _ in k.termin_schluessel():
            for x in former:
                keys.setdefault(x, rid)
            keys[key] = rid
        for x in st.get("slots") or []:         # bis 2.0.90 nur im Datenordner
            if x.get("status") == "eingeplant" and str(x.get("date")) >= dt.date.today().isoformat() and x.get("start") and x.get("end"):
                k.block_neu(x["date"], x["start"], x["end"], x.get("title") or "Eingeplant", x.get("for_key") or "")
        with k.lock, k._tx():
            rep = take_over.run(k.db, lambda n, t: k.find(n, t)[1], {
                "promises": text("Briefings/Zusagen.md"), "events": text("Veranstaltungen.md"), "talks": text("Speaking-Tracker.md"), "posts": text("Social Media/Texte/" + BT_DATEI) or text(BT_DATEI),
                "lines": [{"tid": t["tid"], "open": t["open"], "text": t["text"]} for t in rows], "columns": kanban_get()["cols"], "hints": load_json_kept(DATA_DIR / "hints.json"),
                "keys": keys, "words": words.get("zuordnung") or [], "me": c.SELF_NAMES,
                "places": {tasks.number(t[3:]): str(col)[:24] for t, col in (board.get("map") or {}).items() if str(t).startswith("id:A-") and tasks.number(t[3:])}})   # zuletzt galt der Datenordner
        if rep["left"]:
            k.hinweise_add([{"art": "umstellung", "text": "Umstellung auf 2.7.0, %s: %s (%s)" % (x["of"], x["what"], str(x["value"])[:200]), "rel": ""} for x in rep["left"]])
    own = (json.loads(c.CONFIG_PATH.read_text(encoding="utf-8-sig") or "{}") if c.CONFIG_PATH.exists() else {}).get("app") or {}
    rules = {new: [str(x) for x in words[old] if str(x).strip()] for new, old in (("optional_meetings", "optionale_termine"), ("hidden_tags", "themen_ausblenden")) if isinstance(words.get(old), list) and new not in own}
    if rules:
        save_cfg_patch(rules)
    state_update(lambda s: [s.pop(f, None) for f in ("slots", "db_neben")])
    return {a: b for a, b in (board.get("map") or {}).items() if "|" in a}


def vault_watch():
    """Alle paar Sekunden: Haben sich Notizen mit Aufgaben geändert, liest work/place neu. Die Oberfläche fragt
    über /api/v2/stand nach und lädt dann selbst (Haken aus Obsidian, von der KI oder vom Handy)."""
    try:                    # Ausgangsstand sofort merken: Was während des ersten Ladens dazukommt, fällt sonst nicht auf
        v = Path(load_cfg().get("vault_path") or "")
        if v.is_dir():
            _vwatch.update(vault=str(v), sig=vault_sig(v))
    except Exception:
        traceback.print_exc()
    time.sleep(2)
    while True:
        try:
            cfg = load_cfg()
            v = Path(cfg.get("vault_path") or "")
            if v.is_dir():
                t0 = time.time()
                sig = vault_sig(v)
                took = time.time() - t0
                if _vwatch["vault"] != str(v):
                    _vwatch.update(vault=str(v), sig=sig)
                elif sig != _vwatch["sig"]:
                    _vwatch["sig"] = sig
                    ui_refresh_soon()       # liest neue Aufgaben zuerst in die Datenbank ein (note_tasks)
                elif _notes["again"] and time.time() >= _notes["again"]:
                    ui_refresh_soon()
                # langsame Laufwerke nicht dauernd durchsuchen: Pause wächst mit der Dauer
                time.sleep(max(4.0, took * 20))
                continue
        except Exception:
            traceback.print_exc()
        time.sleep(10)


def _drop_tasks(o, keys, depth=0):
    if depth > 8:
        return
    if isinstance(o, dict):
        for v in o.values():
            if isinstance(v, (dict, list)):
                _drop_tasks(v, keys, depth + 1)
    elif isinstance(o, list):
        keep = [x for x in o if not (isinstance(x, dict) and x.get("raw") in keys)]
        if len(keep) != len(o):
            o[:] = keep
        for x in o:
            if isinstance(x, (dict, list)):
                _drop_tasks(x, keys, depth + 1)


def ui_task_gone(raws):
    """Erledigte Aufgaben sofort aus den zwischengespeicherten Daten nehmen (Projektseite, Spickzettel, Statusanzeige),
    bevor der Neuaufbau fertig ist. Auf einer Kopie, damit eine gerade laufende Antwort nicht gestört wird."""
    keys = {r for r in raws if r}
    if not keys:
        return
    import copy
    with _ui_lock:
        d = _ui.get("data")
        if not isinstance(d, dict):
            return
        d2 = copy.deepcopy(d)
        _drop_tasks(d2, keys)
        _ui["data"] = d2


# ======================================================================= Claude: Status und Aufträge
_claude = {"status": "unbekannt", "checked": None, "message": "", "checking": False, "phase": "",
           "version": "", "method": "", "ends": "", "auth_cmd": None, "token_bad": False, "waiting": ""}

# Die Prüfung läuft in zwei Schritten (ab 2.0.70):
# 1. „claude auth status“ antwortet in Sekunden und ohne Internet: Ist das Programm da, ist jemand angemeldet?
# 2. Ein kurzer Testlauf fragt die KI wirklich. Erst wenn sie antwortet, steht „bereit“ in der App.
# Ältere Versionen des KI-Programms kennen Schritt 1 nicht, dann zählt nur der Testlauf.
KI_FEHLER = [
    (r"usage limit|rate.?limit|limit reached|quota|weekly limit|hour limit", "fehler",
     "Das Nutzungslimit des Claude-Abos ist gerade erreicht. Später läuft es von selbst weiter."),
    (r"credit balance|billing|payment", "fehler",
     "Das Konto hat kein Guthaben oder kein passendes Abo. Nötig ist Claude Pro oder höher."),
    (r"free plan|does not have access|not have access to claude code|subscription|upgrade your plan", "fehler",
     "Dieses Claude-Konto enthält Claude Code nicht. Nötig ist ein bezahltes Abo (Pro, Max, Team oder Enterprise) oder ein Console-Konto."),
    (r"not available in your (country|region)|unsupported (country|region)", "fehler",
     "Claude ist in diesem Land oder Netz nicht verfügbar."),
    (r"401|authenticat|/login|not logged in|log in|login|expired|credential|invalid api key|oauth", "abgemeldet",
     "Claude ist nicht angemeldet."),
    (r"ENOTFOUND|ECONNREFUSED|ECONNRESET|ETIMEDOUT|getaddrinfo|network|unable to connect|proxy|certificate|self.signed", "fehler",
     "Keine Verbindung zum KI-Dienst. Internetverbindung prüfen. In Firmennetzen kann ein Proxy oder eine Firewall die Verbindung sperren."),
]


def ki_fehler(out):
    for rx, st, msg in KI_FEHLER:
        if re.search(rx, out or "", re.I):
            return st, msg
    last = ((out or "").strip().splitlines() or ["Unbekannter Fehler"])[-1][:200]
    return "fehler", "Die KI meldet: " + last


def _ki_run(args, timeout):
    """Ruft das KI-Programm kurz auf (ohne Fenster, nicht im Vault: dann lädt es keine Vault-Einstellungen und ist schneller)."""
    p = subprocess.Popen(args, cwd=str(DATA_DIR), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         stdin=subprocess.DEVNULL, creationflags=NO_WINDOW, env=c.claude_env())
    try:
        so, _ = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        c.kill_tree(p)      # Kindprozesse mit beenden, sonst hängt communicate an offenen Pipes
        raise
    return p.returncode, (so or b"").decode("utf-8", "ignore")


def ki_auth_status(exe):
    """Schritt 1: Anmeldestand als dict ({loggedIn, authMethod, loginExpiresAt}) oder None, wenn das Programm das nicht kennt."""
    try:
        _, out = _ki_run([exe, "auth", "status", "--json"], 25)
    except Exception:
        return None
    m = re.search(r"\{.*\}", out, re.S)
    if not m:
        return None
    try:
        j = json.loads(m.group(0))
    except ValueError:
        return None
    return j if isinstance(j, dict) and "loggedIn" in j else None


def _ki_ends(v):
    """loginExpiresAt kann Millisekunden oder ein Datumstext sein."""
    try:
        if isinstance(v, (int, float)) and v > 0:
            return dt.datetime.fromtimestamp(v / 1000 if v > 1e11 else v).date().isoformat()
        if isinstance(v, str) and re.match(r"\d{4}-\d{2}-\d{2}", v):
            return v[:10]
    except (ValueError, OSError, OverflowError):
        pass
    return ""


def claude_check(block=False):
    def run():
        _claude.update(checking=True, phase="suche", token_bad=False)
        try:
            exe = c.find_claude()
            if not exe:
                _claude.update(status="fehlt", version="", method="", ends="",
                               message="Claude Code ist auf diesem Rechner nicht installiert.")
                return
            try:
                _, v = _ki_run([exe, "--version"], 20)
                m = re.search(r"\d+\.\d+\.\d+", v)
                _claude["version"] = m.group(0) if m else ""
            except Exception:
                pass
            _claude["phase"] = "anmeldung"
            a = ki_auth_status(exe)
            _claude["auth_cmd"] = a is not None
            if a is not None:
                _claude["method"] = "oauth_token" if key_ends() else a.get("authMethod") or ""
                _claude["ends"] = key_ends() or _ki_ends(a.get("loginExpiresAt"))
                if _claude["ends"] and not key_ends():
                    d = _claude["ends"]
                    state_update(lambda st: st.__setitem__("auth_ends", d) if st.get("auth_ends") != d else None)
                if not a.get("loggedIn"):
                    _claude.update(status="abgemeldet", message="Claude ist nicht angemeldet.")
                    return
            _claude["phase"] = "testlauf"
            rc, out = _ki_run([exe, "-p", "Antworte nur mit dem Wort OK.", "--model", "haiku", "--max-turns", "1"], 120)
            auth_note(out)
            if rc == 0 and "OK" in out.upper() and not re.search(r"authentication error|invalid api key|please run /login", out, re.I):
                _claude.update(status="ok", message="")
            else:
                st, msg = ki_fehler(out)
                if st == "abgemeldet" and c.CLAUDE_ENV.get("CLAUDE_CODE_OAUTH_TOKEN"):
                    _claude["token_bad"] = True
                    msg = "Der dauerhafte Zugangsschlüssel gilt nicht mehr. Entferne ihn und melde dich neu an."
                _claude.update(status=st, message=msg)
        except subprocess.TimeoutExpired:
            _claude.update(status="fehler", message="Die KI antwortet nicht (nach zwei Minuten abgebrochen). Internetverbindung prüfen und erneut prüfen.")
        except Exception as ex:
            _claude.update(status="fehler", message=str(ex)[:200])
        finally:
            _claude["checked"] = dt.datetime.now().isoformat(timespec="minutes")
            _claude.update(checking=False, phase="")
            try:
                HOOKS["status_changed"](ampel())
            except Exception:
                pass
    if _claude["checking"]:
        return
    _claude.update(checking=True, phase="suche")     # sofort, damit die Oberfläche beim nächsten Abruf schon „prüft“ zeigt
    if block:
        run()
    else:
        threading.Thread(target=run, daemon=True).start()


def _ki_wait(kind, done, every, limit):
    """Wartet nach Installieren oder Anmelden im Hintergrund, bis es geklappt hat, und prüft dann vollständig."""
    _claude["waiting"] = kind

    def loop():
        try:
            t0 = time.time()
            while time.time() - t0 < limit:
                time.sleep(every)
                if _claude.get("waiting") != kind:
                    return
                try:
                    if done():
                        break
                except Exception:
                    pass
        finally:
            if _claude.get("waiting") == kind:
                _claude["waiting"] = ""
        claude_check()
    threading.Thread(target=loop, daemon=True).start()


def claude_install():
    """Startet das offizielle Installationsprogramm von Claude Code in einem sichtbaren Fenster."""
    if c.find_claude():
        claude_check()
        return {"already": True}
    if IS_WIN:
        bat = DATA_DIR / "logs" / "claude-installieren.cmd"
        bat.write_bytes(("@echo off\r\nchcp 65001 >nul\r\ntitle Claude Code installieren\r\n"
                         "echo work/place installiert jetzt Claude Code. Darüber arbeitet die KI im Hintergrund.\r\n"
                         "echo Quelle: das offizielle Installationsprogramm von claude.ai. Das dauert ein bis zwei Minuten.\r\n"
                         "echo Während des Herunterladens zeigt das Fenster keinen Fortschritt. Bitte warten.\r\necho.\r\n"
                         "powershell -NoProfile -ExecutionPolicy Bypass -Command \"irm https://claude.ai/install.ps1 | iex\"\r\n"
                         "echo.\r\necho Fertig. work/place erkennt die Installation von selbst. Weiter geht es dort mit „Anmelden“.\r\n"
                         "echo Dieses Fenster kann geschlossen werden.\r\npause\r\n").encode("utf-8"))
        subprocess.Popen(["cmd", "/c", str(bat)], creationflags=0x00000010)   # CREATE_NEW_CONSOLE: sichtbares Fenster
    elif IS_MAC:
        mac_terminal('echo "work/place installiert jetzt Claude Code. Das dauert ein bis zwei Minuten."; '
                     'curl -fsSL https://claude.ai/install.sh | bash; echo; '
                     'echo "Fertig. work/place erkennt die Installation von selbst. Weiter geht es dort mit Anmelden. Dieses Fenster kann geschlossen werden."')
    else:
        raise c.Conflict("Das geht nur unter Windows und macOS über die App.")
    _ki_wait("install", lambda: bool(c.find_claude()), 5, 15 * 60)
    return {"started": True}


def ki_token_remove():
    """Legt einen ungültigen Zugangsschlüssel beiseite (nicht löschen) und prüft neu."""
    if KI_TOKEN_FILE.exists():
        alt = KI_TOKEN_FILE.with_name("ki-zugang.alt.txt")
        try:
            if alt.exists():
                alt.unlink()
        except OSError:
            pass
        KI_TOKEN_FILE.replace(alt)
    state_update(lambda st: st.pop("key_saved", None))
    ki_token_apply()
    akt_log("Dauerhafter KI-Schlüssel beiseitegelegt", "ok")
    claude_check()
    return {"ok": True}


# ---------------------------------------------------------------- Dauerhafte Anmeldung der KI (ab 2.0.56)
# Die normale Anmeldung des KI-Programms läuft nach einigen Wochen ab. Das Programm meldet das selbst
# („this sign-in ends between …“). Workplace liest diese Warnung, zeigt sie rechtzeitig unter „Braucht dich“
# und führt durch „claude setup-token“: Der Schlüssel liegt danach nur im Datenordner (ki-zugang.txt).
KI_TOKEN_FILE = DATA_DIR / "ki-zugang.txt"
KEY_DAYS = 365        # so lange gilt ein Schlüssel aus „claude setup-token“ laut Anleitung des KI-Programms
AUTH_RX = re.compile(r"sign-in ends between (\d{4}-\d{2}-\d{2})")


def ki_token_apply():
    try:
        t = KI_TOKEN_FILE.read_text(encoding="utf-8").strip() if KI_TOKEN_FILE.exists() else ""
    except OSError:
        t = ""
    c.CLAUDE_ENV.clear()
    if t:
        c.CLAUDE_ENV["CLAUDE_CODE_OAUTH_TOKEN"] = t
    return bool(t)


def auth_note(out):
    """Merkt sich das früheste Ablaufdatum der Anmeldung aus einer Ausgabe des KI-Programms."""
    m = AUTH_RX.search(out[:4000] if out else "")
    if not m:
        return
    d = m.group(1)
    state_update(lambda st: st.__setitem__("auth_ends", d) if st.get("auth_ends") != d else None)


def key_ends():
    """Voraussichtliches Ende des dauerhaften Schlüssels, ohne Schlüssel leer. Das KI-Programm nennt für Schlüssel
    kein Datum, deshalb zählt der Tag des Speicherns (vor 2.1.7 nicht vermerkt, dann der Stand der Datei)."""
    if not c.CLAUDE_ENV.get("CLAUDE_CODE_OAUTH_TOKEN"):
        return ""
    try:
        saved = dt.date.fromisoformat(state_get().get("key_saved") or "")
    except ValueError:
        try:
            saved = dt.date.fromtimestamp(KI_TOKEN_FILE.stat().st_mtime)
        except OSError:
            return ""
    return (saved + dt.timedelta(days=KEY_DAYS)).isoformat()


def auth_info():
    key = bool(c.CLAUDE_ENV.get("CLAUDE_CODE_OAUTH_TOKEN"))
    d = key_ends() if key else state_get().get("auth_ends") or ""
    try:
        days = (dt.date.fromisoformat(d) - dt.date.today()).days
    except ValueError:
        return None
    return {"ends": d, "days": days, "key": key} if days <= 14 else None


def sh_quote(s):
    import shlex
    return shlex.quote(str(s))


def mac_terminal(cmd):
    """Öffnet ein Terminal-Fenster auf dem Mac und führt den Befehl aus (für Anmeldungen, die eine Eingabe brauchen)."""
    script = 'tell application "Terminal"\n activate\n do script %s\nend tell' % json.dumps(cmd)
    subprocess.Popen(["osascript", "-e", script])


def claude_setup_token():
    exe = c.find_claude()
    if not exe:
        raise c.Conflict("Das KI-Programm wurde nicht gefunden.")
    if IS_MAC:
        mac_terminal('echo "Gleich öffnet sich der Browser. Bestätige dort die Anmeldung. Danach steht hier ein langer Schlüssel: markieren, mit Cmd+C kopieren und in work/place einfügen."; %s setup-token' % sh_quote(exe))
        return
    if not IS_WIN:
        raise c.Conflict("Das geht nur unter Windows und macOS über die App.")
    bat = DATA_DIR / "logs" / "claude-dauerhaft.cmd"
    bat.write_bytes(("@echo off\r\nchcp 65001 >nul\r\ntitle KI dauerhaft anmelden\r\n"
                     "echo Gleich öffnet sich der Browser. Bestätige dort die Anmeldung.\r\n"
                     "echo Danach steht hier ein langer Schlüssel. Markiere ihn, kopiere ihn mit Strg+C\r\n"
                     "echo und füge ihn in work/place in das Feld ein. Dann dieses Fenster schließen.\r\necho.\r\n"
                     "\"%s\" setup-token\r\n" % exe).encode("utf-8"))
    subprocess.Popen(["cmd", "/k", str(bat)], creationflags=0x00000010)


def claude_token_save(tok):
    tok = re.sub(r"\s+", "", str(tok or ""))
    if not re.fullmatch(r"sk-ant-[A-Za-z0-9_\-]{20,}", tok):
        raise c.Conflict("Das sieht nicht wie ein Schlüssel des KI-Programms aus. Er beginnt mit „sk-ant-“.")
    KI_TOKEN_FILE.write_text(tok, encoding="utf-8")
    ki_token_apply()
    state_update(lambda st: (st.pop("auth_ends", None), st.__setitem__("key_saved", dt.date.today().isoformat())))
    akt_log("KI dauerhaft angemeldet", "ok")
    claude_check()
    return {"ok": True}


def claude_login():
    exe = c.find_claude()
    if not exe:
        raise c.Conflict("Claude Code ist noch nicht installiert. Zuerst unter Einstellungen › KI & Aufnahme „Claude Code installieren“ wählen.")
    vault = load_cfg()["vault_path"]
    if _claude.get("auth_cmd") is None:
        _claude["auth_cmd"] = ki_auth_status(exe) is not None
    neu = bool(_claude.get("auth_cmd"))     # neuere Versionen: „claude auth login“ öffnet direkt den Browser
    if IS_WIN:
        # Eine kleine Befehlsdatei vermeidet Probleme mit Anführungszeichen in Pfaden mit Leerzeichen
        bat = DATA_DIR / "logs" / "claude-anmelden.cmd"
        if neu:
            txt = ("@echo off\r\nchcp 65001 >nul\r\ntitle Claude anmelden\r\n"
                   "echo Gleich öffnet sich der Browser. Melde dich dort mit deinem Claude-Konto an und bestätige.\r\n"
                   "echo Öffnet sich kein Browser, die angezeigte Adresse kopieren und im Browser öffnen.\r\necho.\r\n"
                   "\"%s\" auth login\r\necho.\r\n"
                   "echo Fertig. work/place erkennt die Anmeldung von selbst. Dieses Fenster kann geschlossen werden.\r\npause\r\n" % exe)
            bat.write_bytes(txt.encode("utf-8"))
            subprocess.Popen(["cmd", "/c", str(bat)], cwd=str(DATA_DIR), creationflags=0x00000010)
        else:
            bat.write_bytes(("@echo off\r\nchcp 65001 >nul\r\ntitle Claude anmelden\r\n"
                             "echo Die KI startet gleich. Gib dann /login ein und bestätige im Browser.\r\n"
                             "echo Wenn \"Login successful\" erscheint: /exit eingeben und dieses Fenster schließen.\r\necho.\r\n"
                             "cd /d \"%s\"\r\n\"%s\"\r\n" % (vault, exe)).encode("utf-8"))
            subprocess.Popen(["cmd", "/k", str(bat)], cwd=vault, creationflags=0x00000010)   # CREATE_NEW_CONSOLE: hier soll ein Fenster aufgehen
    elif IS_MAC:
        if neu:
            mac_terminal('echo "Gleich öffnet sich der Browser. Melde dich dort mit deinem Claude-Konto an und bestätige."; %s auth login; echo; '
                         'echo "Fertig. work/place erkennt die Anmeldung von selbst. Dieses Fenster kann geschlossen werden."' % sh_quote(exe))
        else:
            mac_terminal('echo "Die KI startet gleich. Gib dann /login ein und bestätige im Browser. Danach /exit eingeben und das Fenster schließen."; cd %s && %s' % (sh_quote(vault), sh_quote(exe)))
    else:
        raise c.Conflict("Anmelden geht nur unter Windows und macOS über die App.")

    def angemeldet():
        a = ki_auth_status(exe)
        if a is not None:
            return bool(a.get("loggedIn"))
        claude_check(block=True)            # alte Version: nur der Testlauf zeigt die Anmeldung
        return _claude["status"] == "ok"
    _ki_wait("login", angemeldet, 3 if neu else 30, 10 * 60)


_queue = []                 # wartende Claude-Aufträge
_q_lock = threading.Lock()


def job_running():
    return any(j["status"] == "running" for j in c.JOBS.values())


_active = []     # der Auftrag, der die Warteschlange verlassen hat, vom Start bis zum Ende seines KI-Laufs


def docs_open(source=""):
    """Pfade der Dokumente, die bestellt und noch nicht fertig sind: wartend, gerade startend oder in Arbeit. source: nur die, die aus dieser Datei entstehen."""
    with _q_lock:
        L = [q["payload"] for q in _queue + _active if q["kind"] == "doc" and (not q.get("job") or q["job"]["status"] == "running")]
    return [p["out"] for p in L if not source or source in (p.get("sources") or [])]


def enqueue(kind, payload, front=False):
    with _q_lock:
        if any(q["kind"] == kind and q["payload"] == payload for q in _queue):
            return
        (_queue.insert(0, {"kind": kind, "payload": payload}) if front else _queue.append({"kind": kind, "payload": payload}))
    threading.Thread(target=pump, daemon=True).start()


def routine_prompt(name):
    """Eigene Version im Datenordner (routinen/) hat Vorrang vor der mitgelieferten."""
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,60}", str(name)):
        raise c.Conflict("Unbekannte Routine")
    own = DATA_DIR / "routinen" / (name + ".md")
    tpl = c.read(own) if own.exists() else c.read(APP_DIR / "routinen" / (name + ".md"))
    if not tpl:
        raise c.Conflict("Auftrag routinen/%s.md fehlt." % name)
    cfg = load_cfg()
    A = cfg["app"]
    name_ = A.get("user_name") or "die Nutzerin oder den Nutzer"
    vals = {"NAME": name_, "VORNAME": name_.split()[0] if A.get("user_name") else name_,
            "ROLLE": A.get("user_role") or "Wissensarbeit mit Obsidian", "VAULT": cfg["vault_path"],
            "COCKPIT": c.PATHS["cockpit"], "DAILY": c.PATHS["daily"], "INBOX": c.PATHS["inbox"],
            "SOCIAL": bt_new_rel(), "SOCIAL_LISTE": bt_rel(), "SOCIAL_BILDER": bt_bilder_rel(),
            "PROJEKTE": c.PATHS["projects"], "BRIEFINGS": c.PATHS["cockpit"] + "/Briefings",
            "KONTAKTE": "`Organisationen/` und `Personen/`" if c.WORKPLACE else "`%s`" % workplace.INST_FILE(),
            "SCHREIBSTIL": ("die Schreibregeln in `%s`" % A["style_file"]) if A.get("style_file") else "einen klaren, direkten Stil"}
    for k, v in vals.items():
        tpl = tpl.replace("{{" + k + "}}", v)
    if c.WORKPLACE:                     # own versions in the data folder may still name the old file
        tpl = tpl.replace("`%s`" % workplace.INST_FILE(), vals["KONTAKTE"])
    if name in task_split.JOBS:         # hier und nicht in der Datei, damit es auch für eigene Versionen im Datenordner gilt
        tpl = tpl.rstrip() + task_split.RULE + (task_split.RULE_PROMISES % {"dir": vals["BRIEFINGS"]} if name == "morgenbriefing" else task_split.RULE_STATE)
    if name == "beitraege":
        tpl = tpl.rstrip() + BT_RULE % {"new": bt_new_rel(), "list": bt_rel()}
    if name in workplace.HEAD_JOBS and c.WORKPLACE:
        tpl = tpl.rstrip() + workplace.HEAD_RULE
    return tpl


def kunden_kontext(e):
    """Stand des Kunden aus der Kundenseite (Absprachen, Ansprechpartner, offene Aufgaben) für die Terminvorbereitung."""
    try:
        data = _ui.get("data") or {}
        k = next((x for x in data.get("kunden") or [] if x["name"] == e.get("kunde")), None)
        if not k:
            return ""
        out = ["", "", "Stand beim Kunden %s laut Workplace (aus Daily Notes und Kontakten, bitte berücksichtigen, nicht abschreiben):" % k["name"]]
        zs = k.get("zus") or []
        if zs:
            out.append("Offene Zusagen:")
            out += ["- %s: %s%s" % ("Ich an " + z["person"] if z["mine"] else z["person"] + " an mich", z["text"], " (bis %s)" % z["due"] if z.get("due") else "") for z in zs[:6]]
        vb = k.get("vereinbart") or []
        if vb:
            out.append("Vereinbart laut Daily Notes:")
            out += ["- %s: %s" % (v["d"][8:10] + "." + v["d"][5:7] + ".", v["t"]) for v in vb[:6]]
        pp = [p for p in k.get("people") or [] if not p.get("other") and (p.get("funktion") or p.get("roles")) and p.get("src") != "vorschlag"][:8]
        if pp:
            out.append("Ansprechpartner:")
            out += ["- %s (%s)" % (p["name"], ", ".join([p["funktion"]] + p.get("roles", [])).strip(", ")) for p in pp]
        td = [t["text"] for t in data.get("boardT") or [] if t.get("kunde") == k["name"]][:6]
        if td:
            out.append("Offene Aufgaben zu diesem Kunden:")
            out += ["- " + t for t in td]
        return "\n".join(out) if len(out) > 3 else ""
    except Exception:
        return ""


def prep_prompt_for(e, renew=False):
    tpl = routine_prompt("vorbereitung-einzeln")
    hs = hints_all().get(ev_key(e), [])
    vals = {"TITEL": e["title"], "TERMIN": e["start"][:16], "ENDE": e["end"][11:16], "ORT": e.get("loc") or "–",
            "PROJEKT": e.get("project") or "–", "PERSONEN": ", ".join(e.get("persons") or []) or "–",
            "HINWEISE": ("\n".join("- " + hint_line(h) for h in hs) or "Keine.") + kunden_kontext(e),
            "VORHANDEN": ("Liegt in `%s/Briefings/` schon eine Vorbereitung mit `termin: %s`, lies sie und lege eine "
                          "neue, aktualisierte Version an. Die alte Datei bleibt unverändert." % (c.PATHS["cockpit"], e["start"][:16])) if renew else
                         ("Liegt in `%s/Briefings/` (inkl. Unterordner) schon eine Datei mit `termin: %s` im Frontmatter, "
                          "brich ab und antworte „Vorbereitung existiert schon“." % (c.PATHS["cockpit"], e["start"][:16])),
            "ZUSATZ": " (aktualisiert %s)" % dt.datetime.now().strftime("%d.%m. %H%M") if renew else ""}
    for k, v in vals.items():
        tpl = tpl.replace("{{" + k + "}}", v)
    return tpl


def meeting_by_key(key):
    """A meeting from the calendar data of the pages, also weeks ahead (calev)."""
    ui = ui_get()
    lists = [ui.get("todays") or []] + list((ui.get("weekev") or {}).values()) + [ui.get("upcoming_p") or []] + list((ui.get("calev") or {}).values())
    e = next((x for L in lists for x in L if x.get("key") == key), None)
    if not e:
        raise c.Conflict("Dieser Termin steht nicht mehr im Kalender. Bitte die Seite neu laden.")
    return e


def prep_place(req):
    """Project and client of a preparation: what the person chose, else what the meeting has."""
    p = None
    if req.get("project"):
        p = workplace.project(str(req["project"]))
    return p, (p.get("kunde") or "") if p else str(req.get("kunde") or "").strip()


def prep_info(cfg, req):
    """Everything the window „Vorbereitung erstellen“ shows. Project and client come from the meeting."""
    e, known = meeting_by_key(str(req.get("key") or "")), {p["name"] for p in workplace.projects()}
    p, client = prep_place({"project": e["project"] if e.get("project") in known else "", "kunde": e.get("kunde") or ""})
    return {"event": {k: e.get(k) for k in ("key", "start", "end", "title", "loc", "persons", "project")}, "hints": [hint_line(h) for h in hints_all().get(e["key"], [])],
            "prep": (e.get("prep") or {}).get("path") or "", "project": p["name"] if p else "", "kunde": client, "claude": bool(c.find_claude()),
            "projects": [{"name": x["name"], "kunde": x.get("kunde") or "", "dir": x.get("dir") or ""} for x in workplace.projects() if x.get("group") != "done" or (p and x["name"] == p["name"])],
            "clients": [k["name"] for k in ui_get().get("kunden") or []]}


def prep_start(cfg, req):
    """Prepares a meeting on the basis of what the person said: a briefing, a document from a template, or both.
    The spoken text is kept once, as a hint of the meeting. Briefing and document read it from there."""
    vault, e = Path(cfg["vault_path"]), meeting_by_key(str(req.get("key") or ""))
    text, doc = re.sub(r"\s*\n\s*", " · ", str(req.get("text") or "").strip()), req.get("doc") if isinstance(req.get("doc"), dict) else None
    if not req.get("briefing") and not doc:
        raise c.Conflict("Bitte wählen, was entstehen soll.")
    if doc and doc.get("kind") not in vorlagen.KINDS:
        raise c.Conflict("Unbekannte Dokumentart")
    if not c.find_claude():
        raise c.Conflict("Das KI-Programm ist nicht installiert. Einrichten unter Einstellungen › KI & Aufnahme.")
    if len(text) > 4000:
        raise c.Conflict("Der Text ist zu lang (höchstens 4000 Zeichen).")
    hints = [hint_line(h) for h in hints_all().get(e["key"], [])]
    if doc and not text and not hints:
        raise c.Conflict("Bitte kurz einsprechen oder schreiben, worum es in dem Dokument geht.")
    p, client = prep_place(req)
    if text and text not in hints:      # a second try after an error does not write it twice
        hint_add(e["key"], text)
        hints.append(text)
    if p and p["name"] != (e.get("project") or "") and e.get("tnr") and workplace.kern_on(vault):      # chosen here, kept at the meeting like under „Zuordnen“
        row = workplace.kern_read(vault, lambda k: k.find(e["tnr"], "termin")[1])
        if row:
            kern_do(cfg, {"op": "save", "typ": "termin", "id": row["id"], "data": {"projekt": p["name"]}})
    res = {"hints": len(hints)}
    if doc:
        d, folder = dt.datetime.fromisoformat(e["start"][:16]), (p.get("dir") or "") if p else ""
        about = "%s am %s um %s Uhr" % (e["title"], d.strftime("%d.%m.%Y"), d.strftime("%H:%M")) + (", Ort: " + e["loc"] if e.get("loc") else "") + (", mit " + ", ".join(e["persons"]) if e.get("persons") else "")
        briefing = (e.get("prep") or {}).get("path")
        read = [x for x in doc["sources"] if isinstance(x, str)] if isinstance(doc.get("sources"), list) else [x["rel"] for x in werk_sources(cfg, client, folder) if x.get("on")]
        if "project_dir" in doc and not doc["project_dir"]:      # project folder switched off in the window
            folder = ""
        res["out"] = werk_start(cfg, {"kind": doc["kind"], "kunde": client, "project": p["name"] if p else "", "project_dir": folder, "title": "%s %s" % (vorlagen.KINDS[doc["kind"]][0].split(" /")[0], e["title"][:60]),
                                      "brief": "\n".join(hints), "event": about, "scope": str(doc.get("scope") or ""), "template": str(doc.get("template") or ""), "tpl_source": str(doc.get("tpl_source") or "ohne"),
                                      "sources": read + ([briefing] if briefing and briefing not in read else []), "vault_wide": bool(doc.get("vault_wide")), "place": str(doc.get("place") or ""), "mode": "bg", "pdf": True})["out"]
    if req.get("briefing"):
        state_update(lambda st: st.get("prep_fail", {}).pop(e["key"], None))
        enqueue("prep", {"event": dict({k: e.get(k) for k in ("start", "end", "title", "loc", "persons")}, project=p["name"] if p else "", kunde=client), "renew": bool(e.get("prep"))}, front=True)
    ui_refresh_soon()
    return dict(res, queue=len(_queue))


def news_reports():
    """Die Meldungen der Seite „News“, dazu, wann work/place sie zum ersten Mal gelesen hat."""
    seen = c._news["items"]
    return [dict(n, first_seen=(seen.get(n.get("id")) or {}).get("first_seen")) for n in (_ui.get("data") or {}).get("newsAll") or []]


def news_ready():
    """Sind die Meldungen dieses Morgens abgerufen und im Stand der Seiten angekommen?"""
    return bool(_ui.get("data")) and not c._news["busy"] and max([x.get("t") or 0 for x in c._news["src"].values()], default=0) <= _ui["built"]


def news_summary_done(j, q):
    """Antwort der KI lesen und ablegen. Ist sie nicht lesbar, bleibt die vorige Zusammenfassung stehen."""
    topics = news_summary.parse(Path(j["log"]).read_text(encoding="utf-8", errors="ignore"), q["reports"])
    if topics is None:
        return akt_log("News zusammenfassen: Die KI hat keine lesbare Antwort geliefert", "fehler")
    news_summary.save(topics, q["reports"], dt.datetime.fromisoformat(q["asked"]))
    ui_refresh_soon()


def routine_leer(vault, name):
    """Vorprüfung ohne KI: Gibt es für Sprachnotizen, Eingang oder News gar nichts Neues, startet kein KI-Lauf."""
    if name == news_summary.NAME:
        return news_summary.nothing_new(news_reports(), dt.date.today(), news_summary.load())
    if name not in ("sprachnotizen", "eingang"):
        return False
    try:
        ib = c.load_inbox(vault)
    except Exception:
        return False
    if name == "sprachnotizen":
        return not (ib.get("voice_pending") or "").strip()
    return not ib.get("braindump")          # die Dateien im Inbox Upload haben seit 2.0.98 einen eigenen Auftrag


_pump_lock = threading.Lock()


def pump():
    """Startet den nächsten wartenden Auftrag, wenn gerade keiner läuft. Immer nur ein Start zur selben Zeit,
    sonst liefen zwei KI-Aufträge nebeneinander, wenn beide gerade „keiner läuft“ gesehen haben."""
    with _pump_lock:
        _pump()


def _pump():
    with _q_lock:
        if job_running() or not _queue:
            return
        if not c.find_claude():
            n = len(_queue)
            _queue.clear()
            _claude.update(status="fehlt", message="Das KI-Programm wurde nicht gefunden (Befehl 'claude').")
            _qki.update(lauf=False)
            if once("noclaude|" + dt.date.today().isoformat()):
                log_protocol("FEHLER: Das KI-Programm wurde nicht gefunden, %d Aufträge nicht gestartet." % n)
            return
        q = _queue.pop(0)
        _active.append(q)
    try:
        vault = Path(load_cfg()["vault_path"])
        if input_job(q) and workplace.kern_on(vault):
            _job_lines[id(q)] = numberless(load_cfg())
        if q["kind"] == "routine" and routine_leer(vault, q["payload"]):
            # nichts zu tun: kein KI-Lauf, spart Tokens (jeder Start liest Anweisungen und Notizen neu)
            state_update(lambda st: st.setdefault("last_run", {}).__setitem__(q["payload"], dt.datetime.now().isoformat(timespec="minutes")))
            threading.Thread(target=pump, daemon=True).start()
            return
        if q["kind"] == "routine":
            name = q["payload"]
            R = next((r for r in ROUTINES if r["name"] == name), {"label": {"eingang": "Eingang sortieren"}.get(name, name), "web": name in ("lagebriefing", "umfeldradar", "terminvorbereitung")})
            prompt = routine_prompt(name)
            if name in AUFR_NAMEN:
                if name == "eingang":
                    prompt += neu.AUFR_NUR_BD
                prompt += neu.AUFR_PROMPT.replace("{{WEM}}", (load_cfg()["app"].get("user_name") or "").split(" ")[0] or "dir")
                q["von"] = dt.datetime.now().isoformat(timespec="minutes")
            if name == news_summary.NAME:
                q.update(reports=news_summary.select(news_reports(), dt.date.today()), asked=dt.datetime.now().isoformat(timespec="minutes"))
                prompt = prompt.replace("{{MELDUNGEN}}", news_summary.reports_text(q["reports"])) + lang_note()
                j = c.start_claude_job(vault, "routine:" + name, R["label"], prompt, news_summary.TOOLS, alone=True)
            else:
                j = c.start_claude_job(vault, "routine:" + name, R["label"], prompt,
                                       ("--allowedTools", "WebSearch,WebFetch") if R.get("web") else ())
            state_update(lambda st: st.setdefault("last_run", {}).__setitem__(name, dt.datetime.now().isoformat(timespec="minutes")))
        elif q["kind"] == "dateien":
            j = dateien_start(vault, q)
            if not j:
                threading.Thread(target=pump, daemon=True).start()
                return
        elif q["kind"] == "prep":
            e, renew = q["payload"]["event"], q["payload"].get("renew", False)
            j = c.start_claude_job(vault, "prep:" + e["start"][:16], "Vorbereitung " + e["title"][:60],
                                   prep_prompt_for(e, renew), ("--allowedTools", "WebSearch,WebFetch"))
        elif q["kind"] == "diktat":
            p = q["payload"]
            tpl = routine_prompt("diktat")
            for k, v in p.items():
                tpl = tpl.replace("{{" + k.upper() + "}}", v)
            if p.get("termin"):
                tpl += ("\n\n## Terminnotiz\nDie Datei `%s` ist keine Daily Note, sondern die Notiz zu einem Termin. Ordne den Abschnitt dort ein "
                        "wie beschrieben, ändere aber das Frontmatter nicht (Schritt 3 entfällt)." % p["pfad"])
            if p.get("projekt"):
                tpl += ("\n\n## Projekt\nDas Diktat gehört zum Projekt mit der Hauptnotiz `%s`. Trag neue Aufgaben dort unter `## Aufgaben` "
                        "als `- [ ] …` ein (Fristen als 📅 JJJJ-MM-TT), Zusagen und Entscheidungen verdichtet unter `## Logbuch` mit Datum. "
                        "Datei vorher frisch lesen, nur ergänzen. WICHTIG: Jede Aufgabe steht nur EINMAL, nämlich in der Hauptnotiz des Projekts. "
                        "Schreib in den Abschnitt der Daily Note keine `- [ ]`-Zeilen, sondern nur die Zusammenfassung und am Ende "
                        "eine Zeile „Aufgaben: siehe [[…]]“ mit Verweis auf die Hauptnotiz. Das gilt auch, wenn die Diktat-Anleitung oben etwas anderes sagt. "
                        "Bittet das Diktat dich, ein Dokument zu erstellen, gilt der Abschnitt „Aufträge im Diktat“ unten: keine Aufgabe, sondern eine AUFTRAG-Zeile." % p["projekt"])
            if p.get("handy"):
                cfg_ = load_cfg()
                un = (cfg_["app"].get("user_name") or "").strip()
                tpl += mobil.handy_prompt(un.split()[0] if un else "", [x["name"] for x in workplace.projects()], p.get("spoken") or "", workplace.kern_on(vault))
            else:
                tpl += mobil.auftrag_prompt([x["name"] for x in workplace.projects()])
            j = c.start_claude_job(vault, "diktat:" + p["pfad"] + p["zeit"], "Diktat vom Handy einordnen" if p.get("handy") else "Diktat einordnen", tpl)
        elif q["kind"] == "doc":
            p = q["payload"]
            j = c.start_claude_job(vault, "doc:" + p["out"], "Dokument " + Path(p["out"]).name[:60], p["prompt"],
                                   ("--allowedTools", DOC_TOOLS, "--model", p.get("model") or "sonnet"))
        elif q["kind"] == "officeki":
            p = q["payload"]
            j = c.start_claude_job(vault, "officeki:" + p["rel"], ("Frage zu " if p.get("frage") else "Mit KI ändern: ") + Path(p["rel"]).name[:60],
                                   p["prompt"], ("--allowedTools", FRAGE_TOOLS, "--disallowedTools", "Write,Edit,NotebookEdit")
                                   if p.get("frage") else ("--allowedTools", DOC_TOOLS))
            if (_oki.get(p["rel"]) or {}).get("id") == p.get("id"):
                _oki[p["rel"]]["status"] = "läuft"
        elif q["kind"] == "stamm":
            _stamm["lauf"] = _stamm_ids(q["payload"])
            j = c.start_claude_job(vault, "stamm:" + dt.datetime.now().strftime("%H%M%S"), "Kontakte im Internet prüfen (%d)" % len(_stamm_ids(q["payload"])),
                                   vorschlag.stamm_prompt(q["payload"]["orgs"], q["payload"]["people"]), ("--allowedTools", "WebSearch,WebFetch"))
        elif q["kind"] == "gaps":
            _gaps["run"] = {x["id"] for x in q["payload"]["rows"]}
            j = c.start_claude_job(vault, "gaps:" + dt.datetime.now().strftime("%H%M%S"), "Angaben aus deinen Notizen vorschlagen (%d)" % len(q["payload"]["rows"]),
                                   gap_ideas.prompt(q["payload"]["rows"], q["payload"]["known"]), gap_ideas.TOOLS, alone=True)
        elif q["kind"] == "regionen":
            j = c.start_claude_job(vault, "regionen:" + dt.datetime.now().strftime("%H%M%S"), "Regionen per Websuche recherchieren",
                                   vorschlag.region_prompt(q["payload"]["orgs"]), ("--allowedTools", "WebSearch,WebFetch"))
        elif q["kind"] == "quellen":
            j = c.start_claude_job(vault, "quellen:" + dt.datetime.now().strftime("%H%M%S"), q["payload"]["label"], q["payload"]["prompt"], quellenvorschlag.TOOLS)
        elif q["kind"] == "studies":
            j = c.start_claude_job(vault, "studies:" + dt.datetime.now().strftime("%H%M%S"), STUDY_LABEL, study_search.prompt(q["payload"]), study_search.TOOLS)
        elif q["kind"] == "ideas":
            j = c.start_claude_job(vault, "ideas:" + dt.datetime.now().strftime("%H%M%S"), IDEAS_LABEL, topic_ideas.prompt(q["payload"]), topic_ideas.TOOLS)
        elif q["kind"] == "topicwords":
            find, o = q["payload"]["find"], q["payload"]
            j = c.start_claude_job(vault, "topicwords:" + dt.datetime.now().strftime("%H%M%S"), TOPIC_LABELS[find], (topic_words.find_prompt if find else topic_words.complete_prompt)(o), topic_words.TOOLS)
        elif q["kind"] == "plan":
            if q["payload"].get("fill"):            # gelesen wird erst, wenn der Auftrag an der Reihe ist
                q["payload"].update(fill_order(vault, q["payload"]["fill"]))
            j = c.start_claude_job(vault, "plan:" + dt.datetime.now().strftime("%H%M%S"), PLAN_LABELS[bool(q["payload"].get("fill"))], q["payload"]["prompt"], plan_ai.TOOLS)
        elif q["kind"] == "talk":
            j = c.start_claude_job(vault, "talk:" + q["payload"]["id"], "Gespräch auswerten", q["payload"]["prompt"], conversation.TOOLS)
        elif q["kind"] == "dictation":
            j = c.start_claude_job(vault, "dictation:" + q["payload"]["id"], "Diktat sortieren", q["payload"]["prompt"], conversation.TOOLS)
        elif q["kind"] == "otherpath":
            j = c.start_claude_job(vault, "otherpath:" + q["payload"]["key"], "Der andere Weg: Gedankenspiel", landmarks.path_prompt(**q["payload"]["ask"]), landmarks.TOOLS)
        elif q["kind"] == "landmarks":
            j = c.start_claude_job(vault, "landmarks:" + dt.datetime.now().strftime("%H%M%S"), LANDMARK_LABEL, landmarks.prompt(q["payload"]), landmarks.TOOLS)
        else:
            return
        q.update(watched=True, job=j)
        threading.Thread(target=_watch, args=(j, q), daemon=True).start()
    except Exception as ex:
        if q["kind"] == "quellen":
            quellen_ki_ende(fehler="Die Suche ließ sich nicht starten.")
        if q["kind"] == "studies":
            _studies.update(running=False, left=[], error="Die Suche ließ sich nicht starten.")
        if q["kind"] == "topicwords":
            topic_words_end(q["payload"], error="Der Auftrag an die KI ließ sich nicht starten.")
        if q["kind"] == "ideas":
            _ideas[q["payload"]["topic"]] = {"error": "Der Auftrag an die KI ließ sich nicht starten."}
        if q["kind"] == "plan":
            _plan_jobs[q["payload"]["project"]] = {"state": "error", "error": str(ex) if isinstance(ex, c.Conflict) else "Der Auftrag an die KI ließ sich nicht starten.", "text": q["payload"]["text"]}
            threading.Thread(target=pump, daemon=True).start()          # das nächste Projekt wartet nicht darauf
        if q["kind"] == "landmarks":
            _lm["running"] = False
        if q["kind"] == "talk":
            _talk_ai[q["payload"]["id"]] = {"state": "error", "error": "Der Auftrag an die KI ließ sich nicht starten."}
        if q["kind"] == "dictation":
            _dict[q["payload"]["id"]].update(state="error", error="Der Auftrag an die KI ließ sich nicht starten.")
        if q["kind"] == "otherpath":
            _paths[q["payload"]["key"]] = {"error": "Das Gedankenspiel ließ sich nicht starten."}
        log_protocol("FEHLER beim Start (%s): %s" % (q["kind"], ex))
        if q["kind"] == "dateien":
            inbox_merken({"art": "dateien", "ok": False, "fehler": "Der Auftrag ließ sich nicht starten: %s" % str(ex)[:200], "abgelegt": [], "offen": []})
        if q["kind"] == "stamm":
            _stamm["lauf"] = set()
        if q["kind"] == "gaps":
            _gaps["run"] = set()
        threading.Thread(target=pump, daemon=True).start()
    finally:
        if not q.get("watched"):          # nichts gestartet
            with _q_lock:
                _active.remove(q)
            _job_lines.pop(id(q), None)


def job_lines_end(q):
    """Der Lauf ist fertig: Was er neu geschrieben hat, bleibt eine Eingabe des Nutzers, auch wenn die Notiz noch ruhen muss."""
    before = _job_lines.get(id(q))
    if before is not None:
        try:
            tasks_note.OWN |= numberless(load_cfg()) - before
        finally:
            _job_lines.pop(id(q), None)


def _watch(j, q):
    while j["status"] == "running":
        time.sleep(3)
    with _q_lock:
        _active.remove(q)
    if q["kind"] != "dateien":              # dort schreibt work/place die Notizen erst nach dem Lauf
        job_lines_end(q)
    try:
        with open(j["log"], encoding="utf-8", errors="ignore") as fh:
            auth_note(fh.read(4000))
    except (OSError, KeyError):
        pass
    if q["kind"] == "officeki":
        office_ki_done(j, q["payload"])
    if q["kind"] == "stamm":
        try:
            stamm_fertig(j, q["payload"])
        except Exception:
            traceback.print_exc()
    if q["kind"] == "gaps":
        try:
            gaps_done(j, q["payload"])
        except Exception:
            traceback.print_exc()
    if q["kind"] == "quellen":
        threading.Thread(target=quellen_ki_fertig, args=(j,), daemon=True).start()
    if q["kind"] == "studies":
        threading.Thread(target=studies_done, args=(j, q["payload"]), daemon=True).start()
    if q["kind"] == "ideas":
        ideas_done(j, q["payload"])
    if q["kind"] == "topicwords":
        topic_words_done(j, q["payload"])
    if q["kind"] == "plan":
        plan_job_done(j, q["payload"])
    if q["kind"] == "talk":
        talk_ai_done(j, q["payload"])
    if q["kind"] == "dictation":
        dictation_done(j, q["payload"])
    if q["kind"] == "landmarks":
        landmarks_done(j, q["payload"])
    if q["kind"] == "otherpath":
        landmark_path_done(j, q["payload"])
    if q["kind"] == "dateien":
        try:
            dateien_fertig(j, q)
        except Exception as ex:
            traceback.print_exc()
            inbox_merken({"art": "dateien", "ok": False, "fehler": "Beim Ablegen ist etwas schiefgegangen: %s" % str(ex)[:200], "abgelegt": [], "offen": []})
        finally:
            job_lines_end(q)
    if q["kind"] == "routine" and q["payload"] in AUFR_NAMEN:
        try:
            inbox_ergebnis(j, q)
        except Exception:
            traceback.print_exc()
    if q["kind"] == "routine" and q["payload"] == news_summary.NAME and j["status"] != "failed":
        try:
            news_summary_done(j, q)
        except Exception:
            traceback.print_exc()
    if j["status"] == "failed":
        if "nicht angemeldet" in (j.get("message") or ""):
            _claude.update(status="abgemeldet", message="Das KI-Programm ist nicht angemeldet.",
                           checked=dt.datetime.now().isoformat(timespec="minutes"))
        log_protocol("%s: FEHLER %s" % (j["label"], j.get("message", "")[:200]))
        if q["kind"] in ("routine", "doc"):
            fail = {"at": dt.datetime.now().isoformat(timespec="minutes"),
                    "text": "%s (%s)" % (j["label"], (j.get("message") or "")[:100])}
            state_update(lambda st: st.__setitem__("last_fail", fail))
        if q["kind"] == "diktat" and q["payload"].get("handy"):
            mobil_log("Diktat %s konnte nicht eingeordnet werden, es steht als Rohtext in der Daily Note" % q["payload"]["zeit"][:5])
        if q["kind"] == "doc" and q["payload"].get("handy"):
            mobil_log("Dokument nicht erstellt: " + Path(q["payload"]["out"]).name)
    else:
        _claude.update(status="ok", message="", checked=dt.datetime.now().isoformat(timespec="minutes"))
        if q["kind"] == "diktat":
            try:
                handy_auftraege(j, q["payload"])
                phone_meetings(j, q["payload"])
            except Exception as ex:
                traceback.print_exc()
                msg = "Aufträge aus dem Diktat %s nicht gestartet: %s" % (q["payload"]["zeit"][:5], str(ex)[:100])
                mobil_log(msg) if q["payload"].get("handy") else akt_log(msg, "fehler")
        if q["kind"] == "doc" and q["payload"].get("handy"):
            ok_ = (Path(load_cfg()["vault_path"]) / q["payload"]["out"]).exists()
            mobil_log(("Dokument fertig: %s" if ok_ else "Dokument nicht erstellt: %s") % Path(q["payload"]["out"]).name)
        if q["kind"] == "regionen":
            try:
                res = vorschlag.parse_regionen(Path(j["log"]).read_text(encoding="utf-8", errors="ignore"))
                names = {o["name"] for o in q["payload"]["orgs"]}

                def put(st):
                    for r in res:
                        if r["org"] in names:
                            vorschlag.add(st, "region", r["org"], r["org"], "%s%s" % (r["land"], (", " + r["ort"]) if r["ort"] else ""),
                                          {"org": r["org"], "land": r["land"], "ort": r["ort"]}, "Websuche" + (": " + r["beleg"] if r["beleg"] else ""))
                state_update(put)
                nf = len([r for r in res if r["org"] in names])
                akt_log("Im Internet gefunden: %d %s zum Bestätigen" % (nf, "Bundesland" if nf == 1 else "Bundesländer"), "info", "vs:region")
            except Exception:
                traceback.print_exc()
        if q["kind"] == "doc":
            try:
                made = (Path(load_cfg()["vault_path"]) / q["payload"]["out"]).exists()
            except Exception:
                made = False
            if not made:     # Claude ist fertig, aber die Datei fehlt: ehrlich melden statt „fertig“
                log_protocol("Dokument NICHT erstellt: %s" % q["payload"]["out"])
                push_msg("Dokument nicht erstellt", "Die KI hat " + Path(q["payload"]["out"]).name + " nicht angelegt. Bitte noch einmal versuchen.", "werk")
                state_update(lambda st: st.__setitem__("last_fail", {"at": dt.datetime.now().isoformat(timespec="minutes"),
                                                                       "text": "Dokument nicht erstellt: " + Path(q["payload"]["out"]).name}))
            else:
                log_protocol("Dokument fertig: %s" % q["payload"]["out"])
                push_msg("Dokument fertig", Path(q["payload"]["out"]).name + " liegt unter „%s“." % (Path(q["payload"]["out"]).parent.as_posix().replace("/", " › ")), "file:" + q["payload"]["out"])
                try:
                    note_made(Path(load_cfg()["vault_path"]), q["payload"]["out"], "Dokument erstellt")
                except Exception:           # das Dokument ist da, nur der Verweis fehlt
                    traceback.print_exc()
            if made and q["payload"].get("pdf"):
                try:
                    vault = Path(load_cfg()["vault_path"])
                    if (vault / q["payload"]["out"]).exists():
                        log_protocol("PDF erstellt: %s" % vorlagen.pdf_export(vault, q["payload"]["out"]))
                except Exception as ex:
                    log_protocol("PDF-Export: FEHLER %s" % ex)
    try:
        lab = j.get("label") or q["kind"]
        if j["status"] == "failed":
            akt_log("%s: nicht geklappt (%s)" % (lab, (j.get("message") or "")[:90]), "fehler")
        elif q["kind"] not in ("regionen", "stamm", "gaps", "quellen", "dateien", "landmarks", "otherpath", "plan", "studies", "ideas", "topicwords"):          # melden ihr Ergebnis selbst
            akt_log("%s: fertig" % lab, "ok", "file:" + q["payload"]["out"] if q["kind"] == "doc" and q["payload"].get("out") else "werk" if q["kind"] == "doc" else "page:eingang" if q["kind"] == "routine" and q["payload"] in AUFR_NAMEN else "")
    except Exception:
        traceback.print_exc()
    ui_refresh_soon()
    pump()


# ---------------------------------------------------------------- Inbox: Ergebnis vom Aufräumen für die Seite (ab 2.0.90)
AUFR_NAMEN = ("eingang", "sprachnotizen")


def inbox_namen(vault):
    """Einträge der obersten Ebene im Inbox Upload, wie die Seite sie zeigt."""
    try:
        return list(c.load_inbox(vault).get("upload") or [])
    except Exception:
        return []


def inbox_merken(e, weiter=False):
    e = {"at": dt.datetime.now().isoformat(timespec="minutes"), "von": dt.datetime.now().isoformat(timespec="minutes")} | e

    def upd(st):
        L = [x for x in st.get("inbox_log") or [] if isinstance(x, dict)]
        if e.get("leer") and L and L[0].get("leer"):       # mehrmals nichts Neues: nur die Uhrzeit nachziehen
            L = L[1:]
        v = next((x for x in L[:3] if x.get("art") == e["art"]), None)
        jung = v and v.get("ok") and e.get("ok") and (dt.datetime.now() - dt.datetime.fromisoformat(v["at"])).total_seconds() < 1800
        if jung and (weiter or e["art"] == "hand"):      # Folgelauf derselben Aufräumaktion oder mehrere Klicks nacheinander: ein Eintrag
            L.remove(v)
            neu_ = {x["name"] for x in e["abgelegt"] + e["offen"]}
            e.update(von=v.get("von") or e["von"], abgelegt=(v.get("abgelegt") or []) + e["abgelegt"], offen=[x for x in v.get("offen") or [] if x["name"] not in neu_] + e["offen"])
        st["inbox_log"] = ([e] + L)[:12]
    state_update(upd)


def inbox_ergebnis(j, q):
    vault = Path(load_cfg()["vault_path"])
    try:
        text = Path(j["log"]).read_text(encoding="utf-8", errors="replace")
    except OSError:
        text = j.get("message") or ""
    ok_ = j["status"] != "failed"
    inbox_merken({"von": q.get("von") or ""} | neu.aufr_ergebnis(vault, q["payload"], text if ok_ else "", [], [],
                                                                   ok_, "" if ok_ else j.get("message")))


# ---------------------------------------------------------------- Inbox Upload: lesen, vorschlagen, ablegen (ab 2.0.98)
# Eine Quelle für Zähler, Liste und Vorschläge: der Ordner selbst. Vorschläge liegen in state.json unter „inbox_vorschlag“
# und gelten nur, solange die Datei unverändert dort liegt.
_abl_lock = threading.Lock()


def inbox_up(vault):
    return Path(vault) / c.PATHS["inbox"] / "Inbox Upload"


def inbox_projekte(cfg):
    L = workplace.projects()
    if L:
        return L
    return c.load_projects(Path(cfg["vault_path"]), dt.date.today()) or []     # gleich nach dem Start, vor dem ersten Aufbau


def inbox_jetzt(data=None):
    """Inbox so, wie der Ordner gerade aussieht. Der übrige Stand darf zwei Minuten alt sein, die Inbox nicht."""
    try:
        vault = Path(load_cfg()["vault_path"])
        return neu.inbox_teil(vault, c.load_inbox(vault), state_get())
    except Exception:
        traceback.print_exc()
        return (data or {}).get("eingang")


def inbox_neu(vault, st=None):
    """Einträge im Inbox Upload, die noch niemand gelesen hat oder die sich seitdem geändert haben."""
    V = neu.inbox_vorschlaege(vault, st or state_get())
    return [n for n in inbox_namen(vault) if not (V.get(n) or {}).get("gelesen") and not any(k.startswith(n + "/") for k in V)]


def dateien_start(vault, q):
    namen = (inbox_namen(vault) if q["payload"].get("alle") else inbox_neu(vault))[:einsortieren.JE_LAUF]
    if not namen:
        return None
    cfg = load_cfg()
    bilder = DATA_DIR / "inbox-bilder"
    q["namen"], q["von"] = namen, dt.datetime.now().isoformat(timespec="minutes")
    q["stand"] = {n: einsortieren.stand(inbox_up(vault) / n) for n in namen}
    prompt = einsortieren.auftrag(vault, inbox_up(vault), namen, inbox_projekte(cfg), (cfg["app"].get("user_name") or "").split(" ")[0], bilder)
    bilder.mkdir(parents=True, exist_ok=True)
    j = c.start_claude_job(vault, "dateien:" + dt.datetime.now().strftime("%H%M%S"), "Dateien aus der Inbox lesen und einsortieren (%d)" % len(namen),
                           prompt, (*einsortieren.TOOLS, "--add-dir", str(bilder)))
    state_update(lambda st: st.setdefault("last_run", {}).__setitem__("eingang", dt.datetime.now().isoformat(timespec="minutes")))
    return j


def dateien_fertig(j, q):
    """Antwort der KI umsetzen: Sicheres verschiebt work/place selbst und prüft nach, der Rest wird ein Vorschlag auf der Inbox-Seite."""
    cfg = load_cfg()
    vault, up = Path(cfg["vault_path"]), inbox_up(cfg["vault_path"])
    if j["status"] == "failed":
        return inbox_merken({"art": "dateien", "von": q["von"], "ok": False, "fehler": (j.get("message") or "Die KI hat abgebrochen.")[:300], "abgelegt": [], "offen": []})
    for f in (DATA_DIR / "inbox-bilder").glob("seite-*.png"):      # nur Seitenbilder eingescannter PDFs, von work/place für diesen Auftrag erzeugt
        try:
            f.unlink()
        except OSError:
            pass
    A = einsortieren.antwort(Path(j["log"]).read_text(encoding="utf-8", errors="replace"))
    P, ab, of, V = inbox_projekte(cfg), [], [], {}
    for n in q["namen"]:
        if not (up / n).exists() or einsortieren.stand(up / n) != q["stand"].get(n):
            continue            # inzwischen von Hand verschoben oder geändert
        teile = [k for k in A if k.startswith(n + "/") and c.inside(up / n, up / k) and (up / k).is_file()] if n not in A else []
        rest = []
        for k in teile or [n]:
            r = A.get(k)
            v = einsortieren.vorschlag(vault, P, up, k, r)
            if v["sicher"]:
                try:
                    with _abl_lock:
                        ab.append(einsortieren.ablegen(vault, cfg, P, up, k, {"ordner": v["ziel"], "projekt": v["projekt"]}, v, lambda: daily_today()["path"]))
                        plan_from_file(vault, ab[-1], v)
                    continue
                except (c.Conflict, OSError) as ex:
                    v["grund"], v["sicher"] = str(ex), False
            rest.append(k)
            V[k] = v
        if teile and (up / n).is_dir():     # Dateien im Ordner, die die KI nicht genannt hat, bekommen auch eine Zeile
            for f in einsortieren.dateien(up / n):
                k = n + "/" + f.relative_to(up / n).as_posix()
                if k not in V:
                    V[k] = einsortieren.vorschlag(vault, P, up, k, None)
                    rest.append(k)
        of += [{"name": k, "grund": V[k]["grund"]} for k in rest]

    def upd(st):
        alt = st.get("inbox_vorschlag") or {}
        weg = lambda k: any(k == n or k.startswith(n + "/") for n in q["namen"])
        st["inbox_vorschlag"] = {k: x for k, x in alt.items() if not weg(k) and (up / k).exists()} | V
    state_update(upd)
    inbox_leere_ordner(vault, cfg, min_alter=0)
    inbox_merken({"art": "dateien", "von": q["von"], "ok": True, "fehler": "", "text": "", "abgelegt": ab, "offen": of, "liegt": len(inbox_namen(vault))}, bool(q["payload"].get("weiter")))
    log_protocol("Inbox Upload: %d abgelegt%s, %d brauchen deine Entscheidung" % (len(ab), " (" + "; ".join("%s → %s" % (x["name"], x["ziel"].rsplit("/", 1)[0]) for x in ab)[:600] + ")" if ab else "", len(of)))
    akt_log("Inbox: %d abgelegt%s" % (len(ab), ", %d %s deine Entscheidung" % (len(of), "braucht" if len(of) == 1 else "brauchen") if of else ""), "ok" if not of else "info", "page:eingang")
    if inbox_neu(vault) and (ab or any(x["gelesen"] for x in V.values())):
        enqueue("dateien", {"weiter": 1})              # mehr als ein Auftrag fasst: gleich weiter, solange es vorangeht


def eingang_start(req):
    """Knopf „Aufräumen“. Startet nur, was es zu tun gibt, und sagt, was das ist."""
    what, vault = req.get("what", "alles"), Path(load_cfg()["vault_path"])
    ib, los = c.load_inbox(vault), []
    if what in ("alles", "neu", "inbox", "dateien") and ib.get("upload"):
        if what == "neu" or inbox_neu(vault):
            enqueue("dateien", {"alle": 1} if what == "neu" else {}, front=True)
            los.append("dateien")
    if what in ("alles", "inbox") and ib.get("braindump"):
        enqueue("routine", "eingang", front=True)
        los.append("eingang")
    if what in ("alles", "sprachnotizen") and (ib.get("voice_pending") or "").strip():
        enqueue("routine", "sprachnotizen", front=True)
        los.append("sprachnotizen")
    return {"queue": len(_queue), "los": los, "ki": bool(c.find_claude())}


def _inbox_antwort(vault):
    """Stand der Inbox für die Seite, frisch aus dem Ordner, damit Liste und Zähler sofort stimmen."""
    return {"inbox": neu.inbox_teil(vault, c.load_inbox(vault), state_get())}


def eingang_ablegen(cfg, req):
    """Vorschläge übernehmen: {dinge: [{name, projekt?, ziel?, notizen?, hand?}]}. Jede Sache einzeln, ein Fehler hält die anderen nicht auf."""
    vault, up, P = Path(cfg["vault_path"]), inbox_up(cfg["vault_path"]), inbox_projekte(cfg)
    dinge = req.get("dinge") if isinstance(req.get("dinge"), list) else [req]
    ab, fehler = [], []
    with _abl_lock:
        V = neu.inbox_vorschlaege(vault, state_get())
        for d in dinge[:300]:
            name = str((d or {}).get("name") or "").replace("\\", "/").strip("/")
            v = dict(V.get(name) or {})
            if isinstance(d.get("notizen"), list):
                v["notizen"] = [str(x)[:400] for x in d["notizen"] if str(x).strip()][:12]
            try:
                if not name or not c.inside(up, up / name) or not (up / name).exists():
                    raise c.Conflict("„%s“ liegt nicht mehr im Inbox Upload." % (name or "?"))
                gewaehlt = d.get("projekt") or d.get("ziel")
                z = einsortieren.ziel(vault, P, d.get("projekt") or "", d.get("ziel") or "", True) if gewaehlt else \
                    einsortieren.ziel(vault, P, v.get("projekt") or "", v.get("ziel") or "", True)
                if not z:
                    raise c.Conflict("Für „%s“ fehlt ein gültiges Ziel. Bitte ein Projekt oder einen Ordner wählen." % name)
                ab.append(einsortieren.ablegen(vault, cfg, P, up, name, z, v, lambda: daily_today()["path"]))
                plan_from_file(vault, ab[-1], v)
            except (c.Conflict, OSError) as ex:
                fehler.append({"name": name, "fehler": str(ex)[:300]})
    weg = {x["name"] for x in ab}
    if ab:
        def upd(st):
            st["inbox_vorschlag"] = {k: x for k, x in (st.get("inbox_vorschlag") or {}).items() if k not in weg and (up / k).exists()}
        state_update(upd)
        inbox_leere_ordner(vault, cfg, min_alter=0)
        inbox_merken({"art": "hand", "ok": True, "fehler": "", "text": "", "abgelegt": ab, "offen": [], "liegt": len(inbox_namen(vault))})
        log_protocol("Inbox Upload: " + "; ".join("„%s“ abgelegt in %s" % (x["name"], x["ziel"]) for x in ab)[:900])
        ui_refresh_soon()
    return {"abgelegt": ab, "fehler": fehler} | _inbox_antwort(vault)


def eingang_zurueck(cfg, req):
    """„Rückgängig“ bei einer Ablage: Datei zurück in die Inbox, Zeilen in den Notizen wieder heraus."""
    vault = Path(cfg["vault_path"])
    with _abl_lock:
        r = bin_undo(cfg, str(req.get("id") or ""))
        ablage_zurueck(vault, r)
    ui_refresh_soon()
    return r | _inbox_antwort(vault)


# ======================================================================= Projektmanagement (ab 2.1.16): Fenster, Vorschläge, Export
PLAN_LABELS = ("Projektplan aus der Aufnahme vorbereiten", "Projekt aus Notizen und Dokumenten füllen")
_plan_jobs = {}                     # Projekt-ID → {"state": waiting|error|done, "n", "error", "text"}
_plan_read = {}                     # project id → {"at", "read": titles, "missed": [name, reason]} of the last filling, until it is closed or the app restarts
_plan_export = {"timer": None}
_plan_lock = threading.Lock()


def plan_export_soon(cfg, wait=0.6):
    """Nach einer Änderung im Plan: Projektplan als Datei, Projektkopf und Pinnwand nachführen. Mehrere schnelle Änderungen
    ergeben einen Abgleich, das Fenster wartet nicht darauf. Beim Beenden bleibt nichts liegen: Der nächste Start gleicht ab."""
    def run():
        try:
            workplace.kern_sync(Path(cfg["vault_path"]), cfg)
        except Exception:
            traceback.print_exc()
        ui_refresh_soon()
    with _plan_lock:
        if _plan_export["timer"]:
            _plan_export["timer"].cancel()
        t = _plan_export["timer"] = threading.Timer(wait, run)
        t.daemon = True
        t.start()


def plan_days(vault):
    """Meilensteine aller Projekte für den Kalender, {Tag: [{id, name, project, reached}]}."""
    out = {}
    try:
        if workplace.kern_on(vault):
            for name, x in workplace.kern_read(vault, project_plan.overview).items():
                for m in x["milestones"]:
                    out.setdefault(m["due_on"], []).append({"id": m["id"], "name": m["name"], "project": name, "reached": m["reached"]})
    except Exception:                       # der Kalender zeigt sich auch ohne Plan
        traceback.print_exc()
    return out


def plan_suggest(k, name, found, source="", place="", origins=(), fill=False):
    """Antwort der KI als Vorschläge ablegen."""
    return project_plan.suggest(k, name, found, source, place, origins, c.SELF_NAMES, fill)


def plan_from_file(vault, filed, v):
    """Angaben aus einer abgelegten Datei als Vorschläge im Projektplan. Ein Fehler hier hält die Ablage nicht auf."""
    if not v.get("plan") or not filed.get("projekt") or not workplace.kern_on(vault):
        return
    try:
        with workplace.kern_of(vault) as k:
            filed["plan"] = len(plan_suggest(k, filed["projekt"], v["plan"], filed["ziel"], v.get("titel") or ""))
    except Exception:
        traceback.print_exc()


CONTRACT_FOLDERS = ("auftrag", "angebot", "vergabe", "vertrag", "ausschreibung", "contract", "offer", "tender", "order")


def contract_files(vault, v):
    """Dateien im Ordner jedes Auftrags, neueste zuerst. Ohne festgelegten Ordner stehen passende vorhandene Ordner als Vorschlag da."""
    note, out = v["project"]["path"], {}
    if "/" not in note:
        return {"base": "", "of": out, "suggested": []}
    base = note.rsplit("/", 1)[0]

    def files(rel):
        d = vault / rel
        if not c.inside(vault, d) or not d.is_dir():
            return None
        L = [f for f in d.rglob("*") if f.is_file() and not any(x.startswith((".", "~$")) for x in f.relative_to(d).parts)]
        return [{"rel": f.relative_to(vault).as_posix(), "name": f.name, "sub": "/".join(f.relative_to(d).parts[:-1]), "day": dt.date.fromtimestamp(f.stat().st_mtime).isoformat()}
                for f in sorted(L, key=lambda f: -f.stat().st_mtime)[:200]]
    for x in v["contracts"]:
        if x["folder"]:
            out[x["id"]] = {"rel": x["folder"], "files": files(x["folder"])}
    taken, d = {x["folder"] for x in v["contracts"]}, vault / base
    near = [base + "/" + f.name for f in sorted(d.iterdir()) if f.is_dir() and any(w in f.name.lower() for w in CONTRACT_FOLDERS)] if d.is_dir() else []
    return {"base": base, "of": out, "suggested": [] if out else [r for r in near if r not in taken]}


def plan_view(cfg, vault, name, look=None):
    ui, start = ui_get(wait=False) or {}, controlling.apply(cfg)

    def read(k):
        v = project_plan.view(k, name)
        pid = v["project"]["id"]
        # Dieselben Termine wie auf dem Schreibtisch: auch solche, die nur an Stichwort oder Kunde erkannt sind
        keys = {e["key"] for x in ("todays", "upcoming", "upcoming_p") for e in ui.get(x) or [] if e.get("project") == v["project"]["name"]}
        v["meetings"] = sorted(v["meetings"] + project_plan.meetings_of_keys(k, keys), key=lambda m: m["start"])
        v["loose"] = [{"tid": "A-%d" % t["nr"], "text": t["text"], "due": t["frist"], "path": t["pfad"], "owed": not tasks.is_mine(t)} for t in tasks.rows(k, where="a.projekt_id = ? AND a.package_id IS NULL", args=(pid,))[:200]]
        owed = {"A-%d" % t["nr"] for t in tasks.rows(k, where="a.projekt_id = ?", args=(pid,)) if not tasks.is_mine(t)}      # was andere erledigen, steht im Überblick, zählt hier aber nicht
        for L in v["board"]["tasks"].values():
            L[:] = [t for t in L if t["id"] not in owed]
        v["contacts"] = [r["name"] for r in k.rows("person")]
        v["people_near"] = project_plan.people_near(k, pid)
        v["last"] = project_plan.last_change(k, pid)
        at = look if isinstance(look, dict) else {}
        v["look"] = time_booking.look(v, str(at.get("day") or ""), str(at.get("person") or ""))
        v["next_number"] = invoices.next_number(k, invoice_numbers(cfg))
        if not v["contracts"]:                  # nobody has to create a contract first, the pages show an empty one
            v["contracts"], v["main"] = [contracts.blank(k, v)], {"id": contracts.BLANK, "kind": "time", "minutes_per_day": 480, "rounding_minutes": 15}
            v["finance"] = project_finance.view(v)
        return project_plan.review(k, v)
    v = workplace.kern_read(vault, read)
    v["preview"] = offer.blocks(offer.snapshot(v, plan_sender(cfg), v["offer"]["version"]))
    v["report"] = project_reports.final_report(v, next((x for x in v["evaluations"] if x["kind"] != "interim"), None), plan_sender(cfg), project_plan.reached)
    v["interim_reports"] = {x["id"]: {"title": project_reports.interim_title(x), "blocks": project_reports.final_report(v, x, plan_sender(cfg), project_plan.reached)} for x in v["evaluations"] if x["kind"] == "interim"}
    v["templates"] = [{"rel": f["rel"], "name": f["name"]} for f in offer_templates(vault, cfg, v["project"]["kunde"])]
    v["me"] = (cfg["app"].get("user_name") or "").strip()
    v["start"] = {"valid_days": start["valid_days"], "texts": start["texts"]}
    v["internal"] = workplace.label_of(vault, v["project"]["path"]) != ""
    v["folders"] = contract_files(vault, v)
    own = invoice_sender(cfg)
    v["invoice_setup"] = {"missing": [g["text"] for g in invoices.gaps(invoices.EMPTY | {"seller": own}) if g["at"] == "sender"], "small_business": own["small_business"]}
    for x in v["invoices"]:
        x["files"] = {f: x[f + "_path"] for f in ("file", "xml", "pdf", "sheet") if x[f + "_path"] and (vault / x[f + "_path"]).is_file()}
    for x in v["evidence"]:
        x["file"] = bool(x["file_path"]) and (vault / x["file_path"]).is_file()
    for x in v["versions"]:
        x["file"] = bool(x["file_path"]) and (vault / x["file_path"]).is_file()
    v["job"], v["reading"] = _plan_jobs.get(v["project"]["id"]), _plan_read.get(v["project"]["id"])
    v["ai"] = bool(c.find_claude()) and _claude["status"] not in ("abgemeldet", "fehlt")
    v["today"] = dt.date.today().isoformat()
    return v


def picture_get(cfg, name):
    """Stand für das Projektbild. „loading“ heißt: Die Auswertung der Notizen läuft noch, bis dahin steht nur da, was im Plan steht."""
    vault = Path(cfg["vault_path"])
    if not workplace.kern_on(vault):
        raise c.Conflict("Die Ansichten brauchen die Datenbank. Einrichten unter Einstellungen › Datenbank.")
    A, data = plan_sender(cfg), analyse_get(cfg)

    def read(k):
        org = lambda r: k.name_of("organisation", r["organisation_id"])
        return project_plan.view(k, name), project_plan.picture_choice(k, name), {r["name"]: {"position": r["funktion"], "organisation": org(r)} for r in k.rows("person")}
    v, choice, contacts = workplace.kern_read(vault, read)
    B = data.get("bilanz") if not data.get("loading") else None
    return dict(project_picture.build(v, B if B and "items" in B else None, choice, contacts, A["name"], A["company"], dt.date.today().isoformat()),
                loading=bool(data.get("loading") and not data.get("error")), refreshing=bool(data.get("refreshing")), note=(B or {}).get("error") or data.get("error") or "")


def plan_sender(cfg):
    A = cfg.get("app") or {}
    return {"name": str(A.get("user_name") or "").strip(), "company": str(A.get("company") or "").strip()}


def invoice_sender(cfg):
    """Own details for invoices. They stand only in the settings of this computer, name and company come from the profile when they are empty."""
    A = cfg.get("app") or {}
    try:
        s = invoices.clean_sender(A.get("invoice_sender") or {})
    except ValueError:                  # somebody edited the file by hand: the wrong value counts as missing
        s = dict(invoices.clean_sender({}), **{f: x for f, x in (A.get("invoice_sender") or {}).items() if f in invoices.SENDER and f not in ("iban", "vat_id", "email")})
    s["name"], s["company"] = s["name"] or str(A.get("user_name") or "").strip(), s["company"] or str(A.get("company") or "").strip()
    return s


def invoice_numbers(cfg):
    A = cfg.get("app") or {}
    try:
        fmt = invoices.check_format(A.get("invoice_format"))
    except ValueError:
        fmt = invoices.DEFAULT_FORMAT
    return {"format": fmt, "start": A.get("invoice_start") or 1, "start_year": A.get("invoice_start_year") or None}


def offer_templates(vault, cfg, client=""):
    """Word templates for the offer: the own ones first, then those of the client."""
    tpl = vorlagen.status(vault, cfg, client)
    L = [f for part in ("own", "kunde") for f in (tpl.get(part) or {}).get("files") or [] if f["rel"].lower().endswith((".dotx", ".docx"))]
    return sorted(L, key=lambda f: f["role"] != "angebot" and "angebot" not in f["rel"].lower())


def offer_file(vault, cfg, k, name, title, blocks, template="", folder="", text=None):
    """Write a Word file into the folder "Dokumente" of the project, or into the given one. Returns the path in the vault. Never replaces a file.
    text: write this as XML instead."""
    p = k.get("projekt", project_plan.project_id(k, name))
    d = p["notiz_pfad"].rsplit("/", 1)[0] if "/" in (p["notiz_pfad"] or "") else ""
    folder = folder if folder and c.inside(vault, vault / folder) and (vault / folder).is_dir() else vorlagen.out_dir(vault, k.name_of("organisation", p["kunde_id"]), d)
    tpl = None
    if template:
        tpl = vault / template
        if not c.inside(vault, tpl) or not tpl.is_file():
            raise c.Conflict("Die Vorlage „%s“ gibt es nicht mehr. Bitte eine andere wählen." % template.split("/")[-1])
    stem = "%s_%s" % (dt.date.today().strftime("%y-%m-%d"), vorlagen.safe_name(title))
    for n in range(1, 200):
        rel = "%s/%s%s.%s" % (folder, stem, "" if n == 1 else " (%d)" % n, "docx" if text is None else "xml")
        try:
            if text is None:
                word_file.write(vault / rel, blocks, tpl)
            else:
                (vault / rel).parent.mkdir(parents=True, exist_ok=True)
                with open(vault / rel, "x", encoding="utf-8", newline="\n") as f:
                    f.write(text)
            return rel
        except FileExistsError:
            continue
        except word_file.TemplateError as ex:
            raise c.Conflict(str(ex))
        except OSError as ex:
            raise c.Conflict("Die Datei ließ sich nicht schreiben: %s" % (ex.strerror or ex))
    raise c.Conflict("Im Ordner liegen schon zu viele Dateien mit diesem Namen.")


def offer_act(cfg, vault, name, op, s):
    """Fix a version of the offer, write its Word file, change its status, or create a timesheet. Returns what the window reports."""
    def run(k):
        v = project_plan.view(k, name)
        if op == "offer_fix":
            if not [a for a in v["packages"] if not a["optional"]]:
                raise c.Conflict("Ein Angebot braucht mindestens ein Arbeitspaket.")
            o = offer.snapshot(v, plan_sender(cfg), v["offer"]["version"])
            title = "Angebot %s %s Version %d" % (o["project"], o["number"], o["version"])
            rel = offer_file(vault, cfg, k, name, title, offer.blocks(o), v["plan"].get("offer_template") or "")
            try:
                rid = project_plan.add_version(k, name, "offer", o["number"], o, o["costs"]["net"], rel)
            except Exception:       # without the entry the file would belong to nothing
                (vault / rel).unlink(missing_ok=True)
                raise
            return {"id": rid, "file": rel}
        if op == "offer_word":
            x = project_plan.version_content(k, name, s("id"))
            if x["kind"] != "offer":
                raise c.Conflict("Dieses Dokument bitte neu erstellen.")
            o = x["content"]
            rel = offer_file(vault, cfg, k, name, "Angebot %s %s Version %d" % (o["project"], o["number"], o["version"]), offer.blocks(o), v["plan"].get("offer_template") or "")
            project_plan.set_version_file(k, name, s("id"), rel)
            return {"id": s("id"), "file": rel}
        if op == "offer_status":
            return {"id": s("id"), "phase": project_plan.set_version_status(k, name, s("id"), s("status"))}
        if op == "report_word":
            who, tpl = plan_sender(cfg), v["plan"].get("offer_template") or ""
            ev = next((x for x in v["evaluations"] if x["id"] == s("id") or not s("id") and x["kind"] != "interim"), None)
            if s("id") and not ev:
                raise c.Conflict("Bericht nicht gefunden. Bitte neu laden.")
            kind, number = "final", project_reports.interim_title(ev) if ev and ev["kind"] == "interim" else project_reports.KINDS[(ev or {}).get("kind") or "final"]
            title, B = "%s %s" % (number, v["project"]["name"]), project_reports.final_report(v, ev, who, project_plan.reached)
            rel = offer_file(vault, cfg, k, name, title, B, tpl)
            return {"id": project_plan.add_version(k, name, kind, number, {"blocks": B}, None, rel), "file": rel}
        try:
            a, b = [dt.date.fromisoformat(s(x)).isoformat() for x in ("from", "to")]
        except ValueError:
            raise c.Conflict("Bitte Beginn und Ende des Zeitraums eintragen.")
        B, n = offer.timesheet(v, a, b, plan_sender(cfg))
        if not n:
            raise c.Conflict("In diesem Zeitraum ist kein abrechenbarer Aufwand eingetragen.")
        rel = offer_file(vault, cfg, k, name, "Leistungsnachweis %s %s bis %s" % (v["project"]["name"], a, b), B, v["plan"].get("offer_template") or "")
        rid = project_plan.add_version(k, name, "timesheet", "%s bis %s" % (offer.day(a), offer.day(b)), {"date": dt.date.today().isoformat(), "from": a, "to": b, "blocks": B}, None, rel)
        return {"id": rid, "file": rel}
    return workplace.kern_read(vault, run)


BOOKING = ("book", "book_copy")
INVOICING = ("invoice_new", "invoice_edit", "invoice_amounts", "invoice_line", "invoice_drop", "invoice_issue", "invoice_cancel", "invoice_pay", "invoice_sent", "invoice_files", "invoice_pdf")
REQUESTS = ("request_new", "request_edit", "request_drop", "request_status", "request_withdraw", "request_word")
EVIDENCE = ("evidence_save", "evidence_remove", "evidence_use")


def book_act(k, name, op, s, data):
    """One booking: new, changed, or the copy of an earlier one on another day."""
    rid, pid = s("id"), project_plan.project_id(k, name)
    if op == "book_copy":
        t = project_plan._row(k, "time_entry", {"id": rid})
        if not t or t["deleted"] or project_plan._owner(k, "time_entry", t) != pid:
            raise c.Conflict("Eintrag nicht gefunden. Bitte neu laden.")
        d = {f: t[f] for f in ("package_id", "activity", "billable", "rate_id")}
        d.update(person_id=k.name_of("person", t["person_id"]), worked_on=s("day") or dt.date.today().isoformat())
        d.update({"start": t["started_at"][11:16], "end": t["ended_at"][11:16]} if t["started_at"] else {"minutes": t["minutes"]})
        rid = ""
    else:
        d = dict(data)
    package = str(d.pop("package_id", "") or "")
    row = project_plan._row(k, "work_package", {"id": package}) if package else None
    if not row or row["deleted"] or row["projekt_id"] != pid:
        raise c.Conflict("Bitte wählen, worauf gebucht wird.")
    with k.lock, k._tx():
        v, note = time_booking.values(k, package, d)
        new = project_plan.save(k, name, "time_entry", dict(v, package_id=package), rid or None)
    same = time_booking.overlaps(project_plan.view(k, name), new)
    if same:
        note = (note + " Zur selben Zeit steht schon „%s“ im Reporting." % same[0]["package"]).strip()
    return {"id": new, "note": note}


def invoice_template(cfg, vault):
    """The Word file from the folder „Rechnungsvorlagen“ an invoice is written into: the one changed last. "" writes a plain page."""
    d = shared_folder(cfg, vault, "invoice_templates")
    L = [f for f in d.iterdir() if f.is_file() and f.suffix.lower() in (".docx", ".dotx") and not f.name.startswith(("~$", "."))] if d.is_dir() else []
    return max(L, key=lambda f: f.stat().st_mtime).relative_to(vault).as_posix() if L else ""


def invoice_files(vault, cfg, k, name, rid):
    """Word file, electronic invoice and timesheet of an issued invoice, from its frozen content. Existing files stay, missing ones are written again."""
    pid = project_plan.project_id(k, name)
    r = invoices._invoice(k, pid, rid, "issued", "paid", "cancelled")
    o, folder = json.loads(r["snapshot"]), (project_plan._row(k, "contract", {"id": r["contract_id"]}) or {}).get("folder") or ""
    title, sheet = "%s %s" % (o["number"], o["project"]), invoices.sheet(o) if not o.get("cancels") else []
    missing = lambda f: not r[f] or not (vault / r[f]).is_file()
    made = {}
    if missing("file_path"):
        head = ("Stornorechnung" if o.get("cancels") else invoices.KINDS[o["kind"]] if o.get("kind", "single") != "single" else "Rechnung") + " " + title
        try:
            made["file_path"] = offer_file(vault, cfg, k, name, head, invoices.blocks(o), invoice_template(cfg, vault), folder=folder)
        except c.Conflict:              # a template Word cannot use must not stop an issued invoice
            made["file_path"] = offer_file(vault, cfg, k, name, head, invoices.blocks(o), folder=folder)
    if missing("xml_path"):
        made["xml_path"] = offer_file(vault, cfg, k, name, "E-Rechnung " + title, None, folder=folder, text=r["xml"])
    if sheet and missing("sheet_path"):
        made["sheet_path"] = offer_file(vault, cfg, k, name, "Leistungsnachweis zu " + title, sheet, folder=folder)
    if made:
        invoices.set_files(k, name, rid, **made)
    return dict({f: r[f] for f in ("file_path", "xml_path", "sheet_path")}, **made)


def invoice_act(cfg, vault, name, op, s, req, data):
    def run(k):
        rid = s("id")
        if op == "invoice_new":
            keys = [str(x) for x in req["keys"]] if isinstance(req.get("keys"), list) else None
            return {"id": invoices.create(k, name, s("contract"), s("source"), s("from"), s("to"), keys, invoice_sender(cfg)["small_business"], s("kind") or "single",
                                           req.get("shares") if isinstance(req.get("shares"), dict) else None, [str(x) for x in req["entries"]] if isinstance(req.get("entries"), list) else None)}
        if op == "invoice_edit":
            return {"id": invoices.edit(k, name, rid, data) or rid}
        if op == "invoice_amounts":
            return {"id": invoices.take_over(k, name, rid) or rid}
        if op == "invoice_line":
            return {"id": rid, "line": invoices.edit_line(k, name, rid, s("line"), data)}
        if op == "invoice_drop":
            return invoices.drop(k, name, rid, s("line"))
        if op == "invoice_pay":
            return invoices.pay(k, name, rid, s("day"), req.get("cents"))
        if op == "invoice_sent":
            return invoices.sent(k, name, rid, s("day"))
        if op == "invoice_pdf":
            return invoice_files(vault, cfg, k, name, rid)["file_path"]
        if op == "invoice_issue":
            if s("number") and s("number") != invoices.next_number(k, invoice_numbers(cfg)):      # another window was faster: people confirm the number they saw
                raise c.Conflict("Die nächste Rechnungsnummer hat sich geändert. Bitte noch einmal prüfen.")
            invoices.issue(k, name, rid, invoice_sender(cfg), invoice_numbers(cfg))
        elif op == "invoice_cancel":
            rid = invoices.cancel(k, name, rid, s("reason"), invoice_sender(cfg), invoice_numbers(cfg))
        try:                    # the invoice stands in the database by now, a locked folder must not hide that
            return dict(invoice_files(vault, cfg, k, name, rid), id=rid)
        except (c.Conflict, OSError) as ex:
            return {"id": rid, "problem": "Die Rechnung ist gespeichert, aber die Dateien fehlen noch: %s" % ex}
    out = workplace.kern_read(vault, run)
    if op == "invoice_pdf":             # Word needs seconds for it, the database stays free meanwhile
        pdf = vorlagen.pdf_export(vault, out)
        workplace.kern_read(vault, lambda k: invoices.set_files(k, name, s("id"), pdf_path=pdf))
        out = {"id": s("id"), "file": pdf}
    return out


def request_act(cfg, vault, name, op, s, req, data):
    def run(k):
        rid = s("id")
        if op == "request_new":
            return {"id": change_requests.create(k, name, s("title"), s("contract"), s("reason"), s("log"))}
        if op == "request_edit":
            return {"id": rid, "target": change_requests.change(k, name, rid, s("table"), s("target"), data, req.get("head") if isinstance(req.get("head"), dict) else None)}
        if op == "request_drop":
            return change_requests.drop(k, name, rid, s("item"))
        if op == "request_status":
            return change_requests.set_status(k, name, rid, s("status"), s("day"), s("person"))
        if op == "request_withdraw":
            return change_requests.withdraw(k, name, rid) and None
        v = project_plan.view(k, name)
        r = next((x for x in v["changes"] if x["id"] == rid), None)
        if not r or not r["items"]:
            raise c.Conflict("In diesem Antrag steht noch keine Änderung.")
        B, folder = change_requests.blocks(v, r, plan_sender(cfg)), next((x["folder"] for x in v["contracts"] if x["id"] == r["contract_id"]), "")
        rel = offer_file(vault, cfg, k, name, "Änderungsantrag %d %s" % (r["number"], v["project"]["name"]), B, v["plan"].get("offer_template") or "", folder)
        return {"id": rid, "file": rel}
    return workplace.kern_read(vault, run)


def evidence_act(vault, op, s, req, data, name=""):
    def run(k):
        if op == "evidence_save":
            f = str(data.get("file_path") or "")
            if f and (not c.inside(vault, vault / f) or not (vault / f).is_file()):
                raise c.Conflict("Die Datei liegt nicht im Vault.")
            with k.lock, k._tx():
                rid = evidence.save(k, data, s("id"))
                if s("contract") and name:
                    evidence.use(k, name, rid, s("contract"), True)
            return rid
        if op == "evidence_remove":
            return evidence.remove(k, s("id"))
        return evidence.use(k, name, s("id"), s("contract"), bool(req.get("on")))
    return workplace.kern_read(vault, run)


def shared_folder(cfg, vault, key):
    """One of the folders for all projects (controlling.FOLDERS). They lie in one folder of their own (vorlagen.shared_dir)."""
    return vault / vorlagen.shared_dir(vault, cfg) / dict(controlling.FOLDERS)[key]


def evidence_dir(cfg, vault):
    """Files of evidence belong to no project. New ones go to the shared folder as soon as it exists, earlier ones stay where they are."""
    d = shared_folder(cfg, vault, "evidence")
    return d if d.is_dir() else vault / c.PATHS["cockpit"] / ("Evidence" if ui_lang() == "en" else "Nachweise")


def shared_folders(cfg, vault):
    """The folders for all projects with their files. Nothing is created here."""
    def files(d):
        return [{"name": f.name, "path": f.relative_to(vault).as_posix(), "day": dt.date.fromtimestamp(f.stat().st_mtime).isoformat(), "word": f.suffix.lower() in (".docx", ".dotx")}
                for f in sorted(d.iterdir(), key=lambda f: f.name.casefold()) if f.is_file() and not f.name.startswith((".", "~$"))][:200] if d.is_dir() else []
    out = [{"key": x, "name": n, "path": shared_folder(cfg, vault, x).relative_to(vault).as_posix(), "exists": shared_folder(cfg, vault, x).is_dir(), "files": files(shared_folder(cfg, vault, x))} for x, n in controlling.FOLDERS]
    return {"base": vorlagen.shared_dir(vault, cfg), "ready": all(x["exists"] for x in out), "of": out}


def shared_folders_make(cfg, vault):
    """Create the missing folders. Only on a click of the person; existing files are never moved."""
    for x, _ in controlling.FOLDERS:
        d = shared_folder(cfg, vault, x)
        if not c.inside(vault, d):
            raise c.Conflict("Der gemeinsame Ordner liegt nicht im Vault. Bitte unter Einstellungen › Controlling › Ordner prüfen.")
        d.mkdir(parents=True, exist_ok=True)


def ai_ready():
    if not c.find_claude():
        raise c.Conflict("Das KI-Programm ist nicht installiert. Einrichten unter Einstellungen › KI & Aufnahme.")
    if _claude["status"] in ("abgemeldet", "fehlt"):
        raise c.Conflict("Die KI ist nicht angemeldet. Anmelden unter Einstellungen › KI & Aufnahme.")


def plan_voice(cfg, vault, name, text, place="Aufnahme vom ", order=""):
    """Gesprochene Beschreibung → Auftrag an die KI. Das Ergebnis sind Vorschläge, siehe plan_job_done.
    order: Auftrag der App, dann ist text das Material dazu."""
    text = str(text or "").strip()
    if len(text) < 5:
        raise c.Conflict("In der Aufnahme war kein Text zu verstehen. Bitte noch einmal versuchen.")
    ai_ready()
    v = workplace.kern_read(vault, lambda k: project_plan.view(k, name))
    pid = v["project"]["id"]
    if (_plan_jobs.get(pid) or {}).get("state") == "waiting":
        raise c.Conflict("Die KI arbeitet noch an der letzten Aufnahme zu diesem Projekt.")
    _plan_jobs[pid] = {"state": "waiting", "text": text}
    enqueue("plan", {"project": pid, "text": text, "prompt": plan_ai.prompt(v, text, order=order, me=c.SELF_NAMES, limit=60000 if order else 20000), "place": place}, front=True)


def fill_order(vault, name):
    """Alles, was der Vault über ein Projekt weiß, als Auftrag an die KI (project_fill.py)."""
    def read(k):
        v = project_plan.view(k, name)
        return v, project_fill.open_tasks(k, v["project"]["id"]), [r["name"] for r in k.rows("person")]
    v, waiting, people = workplace.kern_read(vault, read)
    L, missed = project_fill.gather(vault, v["project"]["name"], waiting)
    text = project_fill.material(L)
    if sum(len(t) for _, t in L) < 80:
        raise c.Conflict("In Notizen und Dokumenten steht noch zu wenig zu diesem Projekt. Sprich es ein oder leg eine Unterlage in die Inbox.")
    low = text.casefold()
    return {"prompt": plan_ai.prompt(v, text, order=project_fill.ORDER, me=c.SELF_NAMES, limit=len(text), names=[n for n in people if n.casefold() in low][:80]), "origins": [t for t, _ in L], "missed": missed}


def plan_fill(vault, names, front=False):
    """Projekte aus Notizen und Dokumenten füllen lassen, eins nach dem anderen. Gibt zurück, wie viele neu in der Reihe stehen."""
    ai_ready()
    ids = workplace.kern_read(vault, lambda k: [(project_plan.project_id(k, n), n) for n in names])
    n = 0
    for pid, name in ids:
        if (_plan_jobs.get(pid) or {}).get("state") == "waiting":
            if front:
                raise c.Conflict("Die KI arbeitet noch an diesem Projekt.")
            continue
        _plan_jobs[pid] = {"state": "waiting", "text": "", "fill": True}
        enqueue("plan", {"project": pid, "fill": name, "text": "", "place": "Aus Notizen und Dokumenten vom "}, front=front)
        n += 1
    return n


def fill_status(vault):
    """Für die Seite „Alle Projekte“: Welche laufenden Projekte sind noch leer, an wie vielen arbeitet die KI, wo warten Vorschläge?"""
    if not workplace.kern_on(vault):
        return None
    def read(k):
        L = [x for x in project_fill.waiting(vault, k, project_status) if (_plan_jobs.get(x["id"]) or {}).get("state") not in ("waiting", "error")]
        rows = k.db.execute("SELECT p.name, count(*) AS n FROM suggestion s JOIN projekt p ON p.id = s.projekt_id WHERE s.status = 'open' AND s.deleted IS NULL AND p.geloescht IS NULL AND NOT %s "
                            "GROUP BY p.id ORDER BY p.name" % tasks.ABOUT_EXISTING)
        return {"names": [x["name"] for x in L], "working": sum(1 for j in _plan_jobs.values() if j.get("fill") and j["state"] == "waiting"), "open": [{"name": r["name"], "n": r["n"]} for r in rows]}
    return workplace.kern_read(vault, read)


# What the AI can prepare for a page of a project. Every answer only becomes suggestions: (needs, kind of source, order for the AI)
PLAN_DRAFTS = {
    "review_draft": ("plan", "Entwurf der KI vom ", "Schreib aus den folgenden Angaben Entwürfe für alle Felder von „evaluation“, je Feld zwei bis vier sachliche Sätze. Nur belegen, was hier steht. Was offen ist, als offen benennen. Keine anderen Teile ausfüllen."),
    "gaps_draft": ("plan", "Prüfung der KI vom ", "Suche in den folgenden Angaben höchstens fünf Lücken: betroffene Stellen, die nirgends vorkommen, ungeprüfte Annahmen, offene Folgen, Fragen ohne Antwort. Schreib jede als Eintrag in „log“ mit kind question oder risk, einem Satz und einem Vorschlag in action. Nichts nennen, was im Logbuch schon steht. Keine anderen Teile ausfüllen."),
    "packages_draft": ("concept", "Entwurf der KI vom ", "Schlag für dieses Projekt drei bis sieben Arbeitspakete vor, die noch fehlen, jedes mit name, description, result, done_when und zwei bis fünf Aufgaben in tasks. Abweichend von den Regeln darfst du hier aus Ziel, Ausgangslage und Notizen ableiten, was zu tun ist. Tage, Termine, Preise und Personen lässt du weg. Keine anderen Teile ausfüllen."),
    "tasks_draft": ("notes", "Aus Notizen vom ", "Such in den folgenden Notizen Aufgaben, die noch offen sind und unter „Bisheriger Plan“ fehlen. Ordne jede dem Arbeitspaket zu, zu dem sie gehört: in „packages“ nur name (genau wie unter „Bisheriger Plan“) und tasks mit text und, wenn genannt, due. Passt eine Aufgabe zu keinem Paket, gehört sie in „tasks“ ganz außen. Keine anderen Teile ausfüllen."),
    "bottlenecks_draft": ("packages", "Prüfung der KI vom ", "Prüf den folgenden Zeitplan auf höchstens fünf Engpässe: Pakete, die sich bei derselben Person überschneiden, zu wenig Zeit für die geplanten Tage, Übergänge ohne Puffer, Termine ohne Vorlauf. Schreib jeden als Eintrag in „log“ mit kind risk, einem Satz mit Paket und Datum und einem Vorschlag in action. Nichts nennen, was im Logbuch schon steht. Keine anderen Teile ausfüllen."),
    "measures_draft": ("measures", "Messwerte aus dem Text vom ", "Mach die Ziele dieses Projekts messbar. Leite aus Auftrag, Zielsetzung und Arbeitspaketen in „goals“ zwei bis fünf Ziele ab, jedes mit text, level und einem „indicator“ mit name, unit, source und rhythm. Abweichend von den Regeln darfst du Ziel, Messgröße, Quelle und Rhythmus aus dem Text ableiten. Zahlen darfst du nicht ableiten: baseline und target nur, wenn der Text sie nennt, sonst weglassen. Steht ein Ziel schon unter „Bisheriger Plan“, nimm genau denselben Wortlaut. Nennt der Text zu einer schon vorhandenen Messgröße einen gemessenen Wert mit Datum, gehört er in „values“. Keine anderen Teile ausfüllen."),
    "hours_draft": ("meetings", "Aus dem Kalender vom ", "Für die folgenden Termine sind noch keine Stunden gebucht. Schreib für jeden einen Eintrag in „time“ mit date, from, to, person, activity (Titel des Termins) und package. Steht kein Paket dabei, nimm das Paket oder die Kategorie, zu der der Titel passt. Passt keins, lass den Termin weg. Keine anderen Teile ausfüllen."),
}


def project_notes(vault, name):
    """What the vault says about a project as material for a draft, the same sources as for „Aus Notizen füllen“."""
    return [project_fill.material([x]) for x in project_fill.sources(vault, name, total=55000)]


def measure_lines(v):
    """What the project says about its goals: order, packages, goals and indicators as they are. Material for "measures_draft"."""
    P, num = v["plan"], project_plan._num
    L = ["- %s: %s" % (t, P[f]) for t, f in (("Ziel des Projekts", "objective"), ("Ausgangslage", "background"), ("Gehört nicht dazu", "out_of_scope"), ("Annahmen", "assumptions")) if P.get(f)]
    L += ["- Vereinbart im Vertrag: " + x["note"] for x in v["contracts"] if x.get("note")]
    for g in v["goals"]:
        L.append("- Vorhandenes Ziel: " + g["text"] + "".join(". Messgröße: %s%s%s" % (i["name"] or "ohne Namen", ", Ausgangswert " + num(i["baseline"]) if i["baseline"] is not None else "", ", Zielwert " + num(i["target"]) if i["target"] is not None else "") for i in g["indicators"]))
    for a in v["packages"]:
        L.append("- Arbeitspaket „%s“%s" % (a["name"], "".join(". %s: %s" % (t, a[f]) for t, f in (("Inhalt", "description"), ("Ergebnis", "result"), ("Fertig, wenn", "done_when")) if a.get(f))))
    return L


def plan_draft(cfg, vault, name, op):
    """The AI prepares something for one page of the project (PLAN_DRAFTS). It only becomes suggestions."""
    needs, place, order = PLAN_DRAFTS[op]
    v = workplace.kern_read(vault, lambda k: project_plan.review(k, project_plan.view(k, name)))
    facts = workplace.kern_read(vault, lambda k: project_plan.report(k, name))
    if needs == "plan" and not v["packages"] and not v["goals"]:
        raise c.Conflict("Dafür braucht es zuerst Arbeitspakete oder Ziele.")
    if needs in ("packages", "meetings") and not v["packages"] and not v["categories"]:
        raise c.Conflict("Dafür braucht es zuerst Arbeitspakete.")
    P, notes = v["plan"], []
    if op in ("packages_draft", "tasks_draft"):
        notes = project_notes(vault, name)
    if op == "review_draft":
        lines = [facts] + ["- " + x for f in project_plan.ANSWERS[:4] for x in v["facts"][f]] + ["- Nur für lessons_answer, in keinem anderen Feld nennen: " + x for x in v["facts"]["lessons_answer"]]
    elif op == "gaps_draft":
        lines = [facts] + ["- Annahmen: " + P.get("assumptions", "")] + ["- Beteiligt: %s, %s, %s" % (x["name"], x["role"] or x["position"] or "ohne Rolle", x["organisation"] or "ohne Organisation") for x in v["people"]]
    elif op == "packages_draft":
        lines = ["- %s: %s" % (t, x) for t, x in (("Ziel", P.get("objective")), ("Ausgangslage", P.get("background")), ("Gehört nicht dazu", P.get("out_of_scope")), ("Beitrag des Kunden", P.get("client_input"))) if x] + ["- Ziel: " + g["text"] for g in v["goals"]] + notes
        if not lines:
            raise c.Conflict("Dafür braucht es zuerst ein Ziel oder eine Notiz zum Projekt.")
    elif op == "measures_draft":
        lines = measure_lines(v) or project_notes(vault, name)          # without an order yet: what the notes say
        if not lines:
            raise c.Conflict("Dafür braucht es zuerst ein Ziel, ein Arbeitspaket oder eine Notiz zum Projekt.")
    elif op == "tasks_draft":
        lines = notes
        if not lines:
            raise c.Conflict("Zu diesem Projekt gibt es noch keine Notizen.")
    elif op == "bottlenecks_draft":
        lines = ["- Paket „%s“: %s bis %s, %s Tage, zuständig %s%s" % (a["name"], a["starts_on"] or "Beginn offen", a["ends_on"] or "Ende offen", project_plan._num(a["planned_days"]) or "ohne", a["responsible"] or "niemand",
                                                                     "".join(", nach „%s“" % b["name"] for b in v["packages"] if b["id"] in a["after"])) for a in v["packages"] if a["status"] in ("open", "active")]
        lines += ["- Meilenstein „%s“ am %s" % (m["name"], m["due_on"] or "ohne Termin") for m in v["milestones"] if not m["reached_on"]] + ["- Verfügbar: %s, %s Tage" % (x["name"], project_plan._num(x["available_days"])) for x in v["people"] if x["available_days"] is not None]
        if not any(a["status"] in ("open", "active") for a in v["packages"]):
            raise c.Conflict("Es ist kein Arbeitspaket mehr offen.")
    else:
        me, names = (cfg["app"].get("user_name") or "").strip(), {a["id"]: a["name"] for a in v["packages"]}
        # the same list as on the page: appointments that only a word or the client connects with the project count too
        lines = ["- %s, %s bis %s: %s%s%s" % (m["day"], m["start"], m["end"], m["title"], ", Paket „%s“" % names[m["package_id"]] if m["package_id"] in names else "", ", person: " + me if me else "") for m in plan_view(cfg, vault, name)["unbooked"]]
        if not lines:
            raise c.Conflict("In den letzten 14 Tagen gibt es keinen Termin zu diesem Projekt, für den noch Stunden fehlen.")
    plan_voice(cfg, vault, name, "\n".join(lines), place, order)


def plan_job_done(j, p):
    pid, res = p["project"], {"state": "error", "error": "Die KI hat keinen lesbaren Plan geliefert. Bitte noch einmal versuchen.", "text": p["text"]}
    try:
        if j["status"] == "failed":
            res["error"] = (j.get("message") or "Die KI hat nicht geantwortet.")[:200]
        else:
            found = plan_ai.parse(Path(j["log"]).read_text(encoding="utf-8", errors="ignore"))
            if found is not None:
                if p.get("fill"):
                    found.update(time=[], values=[], evaluation={})
                vault = Path(load_cfg()["vault_path"])
                with workplace.kern_of(vault) as k:
                    n = len(plan_suggest(k, pid, found, "", p.get("place", "Aufnahme vom ") + dt.datetime.now().strftime("%d.%m.%Y, %H:%M Uhr"), p.get("origins") or (), bool(p.get("fill"))))
                res = {"state": "done", "n": n}
                if p.get("fill"):
                    _plan_read[pid] = {"at": dt.datetime.now().isoformat(timespec="minutes"), "read": list(p.get("origins") or ()), "missed": list(p.get("missed") or ())}
                if not n:
                    res.update(state="error", error="In der Aufnahme stand nichts Neues für den Plan." if p.get("place", "Aufnahme vom ") == "Aufnahme vom " else "Die KI hat nichts Neues gefunden.", text=p["text"])
    except Exception:
        traceback.print_exc()
    if p.get("place", "Aufnahme vom ") != "Aufnahme vom ":      # an instruction of the app, not a recording somebody would want back
        res.pop("text", None)
    _plan_jobs[pid] = res


def pin_lines(x):
    """So liest die Pinnwand einen Text wieder: ohne Leerzeilen und ohne Leerzeichen am Rand."""
    return [l.strip() for l in str(x or "").splitlines() if l.strip()]


def plan_value(x):
    """Ein Feld zum Vergleichen: 60, 60.0 und „60“ sind derselbe Wert, leer und nicht vorhanden auch."""
    t = str(x if x is not None else "").strip()
    try:
        return "%.12g" % float(offer.typed(t))
    except ValueError:
        return t


def plan_act(cfg, req):
    """Alle Wege des Fensters „Projektmanagement“. Jede Antwort enthält den ganzen neuen Stand, damit das Fenster nichts selbst rechnet."""
    vault = Path(cfg["vault_path"])
    if not workplace.kern_on(vault):
        raise c.Conflict("Das Projektmanagement braucht die Datenbank. Einrichten unter Einstellungen › Datenbank.")
    op, name = str(req.get("op") or "view"), str(req.get("project") or "")
    s = lambda key: str(req.get(key) or "")
    data = req.get("data") if isinstance(req.get("data"), dict) else {}
    ids = [str(x) for x in req.get("ids") or []] if isinstance(req.get("ids"), list) else []
    new, notes = None, False
    controlling.apply(cfg)
    if s("id").startswith(contracts.START_ID):          # a start value for a rate, shown before there is a contract
        def first_rate(k):
            if op == "save":                            # an input that is refused leaves no empty contract behind
                project_plan._check(k, project_plan.project_id(k, name), "rate", {f: x for f, x in data.items() if x != contracts.BLANK})
            L = project_plan._rows(k, "SELECT id FROM rate WHERE contract_id = ? AND deleted IS NULL ORDER BY created, rowid", main_contract(k, name))
            i = int(s("id")[len(contracts.START_ID):] or 0)
            return L[i]["id"] if i < len(L) else ""
        req = dict(req, id=workplace.kern_read(vault, first_rate))
        s = lambda key: str(req.get(key) or "")
    if contracts.BLANK in (s("contract"), data.get("contract_id"), data.get("parent_id")) or s("id") == contracts.BLANK:      # first value for a project without a contract
        if op == "save" and s("table") in project_plan.TABLES:           # an input that is refused leaves no empty contract behind
            workplace.kern_read(vault, lambda k: project_plan._check(k, project_plan.project_id(k, name), s("table"), {f: x for f, x in data.items() if x != contracts.BLANK}))
        first = workplace.kern_read(vault, lambda k: main_contract(k, name))
        req, data = dict(req, **{f: first for f in ("id", "contract") if req.get(f) == contracts.BLANK}), {f: first if f in ("contract_id", "parent_id") and x == contracts.BLANK else x for f, x in data.items()}
        s = lambda key: str(req.get(key) or "")
    if op == "view":
        return plan_view(cfg, vault, name, req.get("look"))
    last = lambda k: (project_plan.last_change(k, project_plan.project_id(k, name)) or {}).get("nr")
    was, seen = workplace.kern_read(vault, lambda k: (last(k), tasks_note.look(k)))
    if op == "time_parse":                      # a spoken or typed sentence fills the form, booking is another click
        def parse(k):
            v = project_plan.view(k, name)
            L = [(p["id"], p["name"], p["top_name"] if p["sub"] else "") for p in v["places"]]
            return {"parsed": time_booking.understand(s("text"), L, sorted({r["name"] for r in k.rows("person")}, key=len, reverse=True))}
        return workplace.kern_read(vault, parse)
    if op == "invoice_propose":
        return workplace.kern_read(vault, lambda k: invoices.propose(k, project_plan.view(k, name), s("contract"), s("source"), s("from"), s("to"), invoice_sender(cfg)["small_business"], s("kind") or "single"))
    if op == "invoice_show":
        return workplace.kern_read(vault, lambda k: invoices.show(k, name, s("id"), invoice_sender(cfg), invoice_numbers(cfg)))
    if op == "request_show":
        def show(k):
            v = project_plan.view(k, name)
            r = next((x for x in v["changes"] if x["id"] == s("id")), None)
            if not r:
                raise c.Conflict("Änderungsantrag nicht gefunden. Bitte neu laden.")
            return {"blocks": change_requests.blocks(v, r, plan_sender(cfg)), "title": r["title"]}
        return workplace.kern_read(vault, show)
    if op == "history":                         # Logbuch: gerechnet aus Einträgen und Änderungsprotokoll, nirgends gespeichert
        return workplace.kern_read(vault, lambda k: {"rows": project_log.rows(k, name)})
    if op == "history_text":
        return {"text": workplace.kern_read(vault, lambda k: project_log.as_text(k, name, max(1, min(int(req.get("days") or 30), 3650))))}
    if op == "voice":
        plan_voice(cfg, vault, name, req.get("text"))
        return plan_view(cfg, vault, name)
    if op == "fill":
        plan_fill(vault, [name], front=True)
        return plan_view(cfg, vault, name)
    if op in PLAN_DRAFTS:
        plan_draft(cfg, vault, name, op)
        return plan_view(cfg, vault, name)
    if op == "reading_seen":
        _plan_read.pop(workplace.kern_read(vault, lambda k: project_plan.project_id(k, name)), None)
        return plan_view(cfg, vault, name)
    if op == "job_seen":
        _plan_jobs.pop(workplace.kern_read(vault, lambda k: project_plan.project_id(k, name)), None)
        return plan_view(cfg, vault, name)
    if op == "task_toggle":
        workplace.kern_read(vault, lambda k: tasks.save(k, {"status": "erledigt" if req.get("done") else "offen"}, s("tid")))
    elif op in ("task_new", "task_add"):        # neue Aufgabe in einem Arbeitspaket oder in einem Strang
        rel = workplace.kern_read(vault, lambda k: k.get("projekt", project_plan.project_id(k, name))["notiz_pfad"])
        new = workplace.task_add(vault, cfg, rel, s("text"), s("due"))["tid"]

        def place(k):
            if s("person"):
                p = k.find(s("person"), "person")[1]
                if not p:
                    raise c.Conflict("Person nicht gefunden: %s. Lege sie zuerst an." % s("person"))
                tasks.save(k, {"people": {"does": [p["id"]]}}, new)
            if op == "task_new":
                project_plan.link_task(k, name, new, s("package"), s("parent"))
            elif s("strand"):
                project_plan.set_task(k, name, new, s("strand"))
        workplace.kern_read(vault, place)
    elif op == "board":                         # Karte im Board des Projekts abgelegt
        new = s("id")
        workplace.kern_read(vault, lambda k: project_plan.put_on_board(k, name, s("kind"), new, s("column"), s("before")))
    elif op == "state":
        workplace.kern_read(vault, lambda k: project_plan.set_state(k, project_plan.project_id(k, name), s("text")))
        notes = True
    elif op == "folder":                        # Ordner mit den Unterlagen zum Auftrag
        new = contract_folder(vault, name, s("id"), s("path"))
        notes = True
    elif op == "offer_show":
        x = workplace.kern_read(vault, lambda k: project_plan.version_content(k, name, s("id")))
        return {"blocks": offer.blocks(x["content"]) if x["kind"] == "offer" else x["content"]["blocks"], "title": x["number"], "version": x["version"]}
    elif op == "status":                        # Status oder „Pausiert“, steht nur beim Projekt
        rel = workplace.kern_read(vault, lambda k: k.get("projekt", project_plan.project_id(k, name))["notiz_pfad"])
        new = workplace.project_status(vault, cfg, rel, s("status"))["phase"]
        notes = True
    elif op in BOOKING:
        now = lambda k: k.get("projekt", project_plan.project_id(k, name))["phase"]
        was = workplace.kern_read(vault, now)
        new = workplace.kern_read(vault, lambda k: book_act(k, name, op, s, data))
        notes = workplace.kern_read(vault, now) != was                  # mit der ersten Buchung steht „In Arbeit“ auch im Kopf der Notiz
    elif op in INVOICING:
        new = invoice_act(cfg, vault, name, op, s, req, data)
        notes = True
    elif op in REQUESTS:
        new = request_act(cfg, vault, name, op, s, req, data)
        notes = True
    elif op in EVIDENCE:
        new = evidence_act(vault, op, s, req, data, name)
    elif op in ("offer_fix", "offer_word", "offer_status", "timesheet", "report_word"):
        new = offer_act(cfg, vault, name, op, s)
        notes = True
    elif op in ("save", "remove", "order", "change_package", "strand", "link", "meeting", "accept", "reject", "undo", "task_set", "merge_strands"):
        tid = {"link": s("tid"), "task_set": s("id")}.get(op, "")
        notes = op in ("accept", "undo")

        def write(k):
            if op == "save":
                if req.get("before"):       # anderes Fenster, die KI oder ein zweiter Klick waren schneller
                    now = project_plan.view(k, name)
                    rows = [x for part in ("packages", "milestones", "goals", "log", "evaluations", "strands", "contracts", "facts_now") for x in now[part]]
                    rows += [x for a in now["packages"] + now["categories"] for x in a["children"]] + [i for g in now["goals"] for i in g["indicators"]] + now["categories"]
                    if s("table") == "project_plan":
                        row = now["plan"]
                    elif s("table") == "team_member":
                        row = next((x for x in now["people"] if x["id"] == data.get("person_id")), {})
                    else:
                        row = next((x for x in rows if x["id"] == s("id")), {})
                    for f, old in req["before"].items():
                        if f in row and f in data and plan_value(row[f]) not in (plan_value(old), plan_value(data[f])):
                            raise c.Conflict("„%s“ wurde inzwischen an anderer Stelle geändert. Der neue Stand ist jetzt geladen." % project_plan.FIELD_LABELS.get(f, f))
                return project_plan.save(k, name, s("table"), data, s("id") or None)
            if op == "remove":
                return project_plan.remove(k, name, s("table"), s("id"))
            if op == "task_set":
                return project_plan.set_task(k, name, tid, req.get("strand"), req.get("priority"))
            if op == "merge_strands":
                return project_plan.merge_strands(k, name, s("id"), s("into"))
            if op == "change_package":
                return project_plan.change_to_package(k, name, s("id"))
            if op == "strand":
                return project_plan.assign_entry(k, name, s("entry"), req.get("strand"), req.get("hidden"))
            if op == "order":
                return project_plan.order(k, name, s("table"), ids)
            if op == "link":
                return project_plan.link_task(k, name, tid, s("package"), s("parent"))
            if op == "meeting":
                return project_plan.link_meeting(k, name, s("id"), s("package"))
            if op == "undo":
                if int(req.get("nr") or 0) != last(k):
                    raise c.Conflict("Seitdem gab es im Projekt eine neuere Änderung. Ältere Schritte nimmst du unter Einstellungen › Datenbank zurück.")
                return k.undo(int(req.get("nr") or 0))
            return project_plan.accept(k, name, ids, data) if op == "accept" else project_plan.reject(k, name, ids)
        new = workplace.kern_read(vault, write)
    else:
        raise c.Conflict("Unbekannte Aktion")
    workplace.kern_read(vault, lambda k: tasks_note.catch_up(vault, cfg, k, seen))
    plan_export_soon(cfg)
    if notes or op in ("task_toggle", "task_new", "task_add", "board", "task_set", "link", "merge_strands", "change_package") or op in ("save", "remove") and s("table") in ("work_package", "log_entry", "strand"):
        ui_refresh_soon()
    v = plan_view(cfg, vault, name, req.get("look"))
    return dict(v, new=new, step=bool(v["last"]) and v["last"]["nr"] != was)          # step: „Rückgängig“ gehört zu genau dieser Eingabe


def main_contract(k, name):
    """The main contract of a project, created without any value when there is none. An empty one says the same as none, so it is no step to undo."""
    with k.lock, k._tx():
        return contracts.ensure(k, project_plan._Edit(k), project_plan.project_id(k, name))["id"]


def contract_folder(vault, name, rid, path):
    """Ordner eines Auftrags festlegen. Ohne Pfad entsteht „Auftrag“ im Projektordner, vorhandene Dateien bleiben, wo sie sind."""
    def run(k):
        pid = project_plan.project_id(k, name)
        note = k.get("projekt", pid)["notiz_pfad"] or ""
        if "/" not in note:
            raise c.Conflict("Das Projekt hat noch keinen eigenen Ordner.")
        base = note.rsplit("/", 1)[0]
        first, own = contracts.main(k, pid), project_plan._row(k, "contract", {"id": rid}) if rid else None
        rel = path.strip("/") or "%s/%s" % (base, "Contract" if ui_lang() == "en" else "Auftrag")
        if not path and own and first and own["id"] != first["id"]:     # weiterer Auftrag: eigener Unterordner
            rel = (first["folder"] or rel) + "/" + workplace.clean_name(own["name"] or "2", 60)
        d = vault / rel
        if not c.inside(vault, d) or not (rel + "/").startswith(base + "/") or rel == base:
            raise c.Conflict("Der Ordner muss im Projektordner liegen.")
        d.mkdir(parents=True, exist_ok=True)
        with k.lock, k._tx():
            e = project_plan._Edit(k)
            row = contracts.ensure(k, e, pid) if not rid else project_plan._row(k, "contract", {"id": rid})
            if not row or row["projekt_id"] != pid or row["deleted"]:
                raise c.Conflict("Auftrag nicht gefunden. Bitte neu laden.")
            e.put("contract", {"id": row["id"]}, {"folder": rel})
            e.log(pid, "geändert", "Ordner zum Auftrag: " + rel.rsplit("/", 1)[-1])
        return rel
    return workplace.kern_read(vault, run)


def internal_projects(vault):
    """Names of the projects marked as internal or private. The mark stands in the note of the project."""
    L = workplace.kern_read(vault, lambda k: [tuple(r) for r in k.db.execute("SELECT p.name, d.path FROM projekt p JOIN document d ON d.id = p.document_id WHERE p.geloescht IS NULL AND d.path <> ''")])
    return {name for name, rel in L if workplace.label_of(vault, rel)}


def contracts_overview(cfg, req=None):
    """Menüpunkt „Controlling“: Kennzahlen, Angebote, Aufträge, Rechnungen und Dokumente aller Projekte."""
    req, start = req or {}, controlling.apply(cfg)
    vault = Path(cfg["vault_path"])
    if not workplace.kern_on(vault):
        raise c.Conflict("Diese Seite braucht die Datenbank. Einrichten unter Einstellungen › Datenbank.")
    skip = internal_projects(vault)
    r = workplace.kern_read(vault, lambda k: contracts.overview(k, project_plan.view, skip=skip))
    r.update(workplace.kern_read(vault, lambda k: {"billing": invoices.overview(k), "proof": evidence.overview(k)}))
    for x in r["offers"] + r["proof"]["evidence"]:
        x["file"] = bool(x["file_path"]) and (vault / x["file_path"]).is_file()
    for x in r["billing"]["invoices"]:
        x["files"] = {f: x[f + "_path"] for f in ("file", "xml", "pdf", "sheet") if x[f + "_path"] and (vault / x[f + "_path"]).is_file()}
        if x["state"] in ("open", "part", "late") and x["due_on"]:
            r["coming"].append({"kind": "invoice", "id": x["id"], "text": x["number"], "due_on": x["due_on"], "late": x["state"] == "late", "project": x["project"]})
    for x in r["proof"]["evidence"]:
        if x["state"] in ("soon", "expired"):
            r["coming"].append({"kind": "evidence", "id": x["id"], "text": x["name"], "due_on": x["valid_until"], "late": x["state"] == "expired", "project": x["uses"][0]["project"] if x["uses"] else ""})
    r["board"] = controlling.dashboard(r, start, dt.date.today().isoformat(), str(req.get("year") or ""), str(req.get("client") or ""), str(req.get("status") or ""))
    r["coming"] = sorted(r["coming"], key=lambda x: x["due_on"])[:40]
    r["documents"], r["folders"] = controlling.documents(r), shared_folders(cfg, vault)
    r["invoice_setup"] = [g["text"] for g in invoices.gaps(invoices.EMPTY | {"seller": invoice_sender(cfg)}) if g["at"] == "sender"]
    return r


def check_fix(cfg, req):
    """Ein Fund der Prüfung wird mit einem Klick behoben. Alles steht im Protokoll und lässt sich zurücknehmen."""
    vault, s = Path(cfg["vault_path"]), lambda key: str(req.get(key) or "")
    op = s("op")
    if op == "task_line":                       # Notiz und Aufgabe sagen Verschiedenes
        task_db(cfg, lambda k: tasks_note.settle(vault, cfg, k, s("id"), "note" if s("keep") == "note" else "task"))
        _notes["sig"] = None
    elif op == "export":
        workplace.kern_sync(vault, cfg)
    else:
        run = {"release": lambda k: consistency.release(k, s("project"), s("table"), s("id"), s("field")), "clear_links": consistency.clear_links,
               "strand": lambda k: project_plan.merge_strands(k, s("project"), s("id"), s("into")),
               "status": lambda k: consistency.choose_status(k, s("id"), s("status"))}.get(op)
        if not run:
            raise c.Conflict("Unbekannte Aktion")
        workplace.kern_read(vault, run)
        plan_export_soon(cfg)
    ui_refresh_soon()
    return {"ok": True}


def ablage_zurueck(vault, r):
    """Nach dem Zurücknehmen (hier oder im Papierkorb) steht der Vorschlag wieder auf der Inbox-Seite."""
    a = r.get("ablage")
    if a:
        v = dict(a["vorschlag"] or {}, stand=einsortieren.stand(inbox_up(vault) / a["name"]), gelesen=True, sicher=False)
        v.setdefault("ziel", "")

        def upd(st):
            st.setdefault("inbox_vorschlag", {})[a["name"]] = v
            for x in st.get("inbox_log") or []:
                x["abgelegt"] = [o for o in x.get("abgelegt") or [] if o.get("id") != a["id"]]
        state_update(upd)
        if workplace.kern_on(vault):
            with workplace.kern_of(vault) as k:
                project_plan.drop_source(k, a["nach"])
        log_protocol("Inbox Upload: Ablage von „%s“ zurückgenommen" % a["name"])


def log_protocol(text):
    try:
        vault = Path(load_cfg()["vault_path"])
        p = vault / c.PATHS["cockpit"] / "Briefings" / "Protokoll Routinen.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        if not p.exists():
            c.write_text(p, "---\ntyp: protokoll\n---\n\n# Protokoll der KI-Routinen\n", False)
        with c._write_lock:
            alt = p.read_bytes()[-1:]
            with open(p, "a", encoding="utf-8") as f:      # mit Umbruch am Ende, sonst hängt die KI ihre Zeile an diese an
                f.write("%s- %s · %s\n" % ("" if alt in (b"\n", b"") else "\n", time.strftime("%Y-%m-%d %H:%M"), text))
    except Exception as ex:
        print("Protokoll:", ex)


# ======================================================================= Ampel
def _ampel_short(t):
    """Kurzer, verständlicher Störgrund für Kopfzeile und Spickzettel."""
    for pre, short in (("Die KI ist abgemeldet", "Die KI ist abgemeldet"), ("Die KI ist nicht installiert", "Die KI fehlt auf diesem Rechner"),
                       ("Die KI meldet einen Fehler", "Die KI meldet einen Fehler"), ("Der Vault konnte nicht gelesen", "Vault nicht lesbar"),
                       ("Ansicht nicht aktuell", "Vault zuletzt nicht lesbar"), ("Kalender nicht aktuell", "Kalender nicht aktuell"),
                       ("Routine gescheitert", "Eine Routine ist gescheitert")):
        if t.startswith(pre):
            return short
    t = t.split(". ")[0].rstrip(".")
    return t if len(t) <= 70 else t[:68].rstrip() + "…"


def ampel():
    data = _ui["data"]
    cfg = load_cfg()
    now = dt.datetime.now()
    today = dt.date.today()
    red, yellow = [], []
    cs = "" if cfg.get("beispiel") else _claude["status"]      # das Beispiel kommt ohne KI aus, dort ist ihr Fehlen keine Störung
    if cs == "abgemeldet":
        red.append({"text": "Claude ist nicht angemeldet. Deshalb laufen keine Vorbereitungen.", "action": "login", "label": "Anmelden"})
    elif cs == "fehlt":
        red.append({"text": "Claude Code ist nicht installiert. Ohne laufen keine Vorbereitungen.", "action": "kisetup", "label": "Einrichten"})
    elif cs == "fehler":
        red.append({"text": "Die KI arbeitet gerade nicht. " + _claude["message"], "action": "kisetup", "label": "Ansehen"})
    if _ui["error"] and not data:
        red.append({"text": "Der Vault konnte nicht gelesen werden: " + _ui["error"][:160], "action": "settings", "label": "Einstellungen"})
    if data:
        for e in data["todays"]:
            if e["kind"] != "prep":
                continue
            st = dt.datetime.fromisoformat(e["start"])
            mins = (st - now).total_seconds() / 60
            if 0 <= mins <= 30 and not e["prep"] and cfg["app"]["prep_auto"]:
                red.append({"text": "In %d Min: %s, noch nicht vorbereitet." % (mins, e["title"][:60]), "action": "event:" + e["key"], "label": "Ansehen"})
            elif 0 <= mins <= 120:
                yellow.append({"text": "In %s: %s%s" % (("%d Min" % mins) if mins < 60 else ("%d:%02d h" % (mins // 60, mins % 60)), e["title"][:60],
                                                         "" if e["prep"] else ", Vorbereitung folgt"), "action": "event:" + e["key"], "label": "Spickzettel"})
        zs = [z for z in data["zusall"] if z["mine"]]
        due_today = [z for z in zs if tasks.due_now(z, today.isoformat())]
        over = [z for z in zs if tasks.late(z, today.isoformat())]
        for z in due_today[:2]:
            yellow.append({"text": "Heute fällig: %s (an %s)" % (z["text"][:70], z["person"]), "action": "task:" + z["id"], "label": "Öffnen"})
        if over:
            old = min(z["due"] for z in over)
            yellow.append({"text": "%d %s mit erreichter Frist, die älteste vom %s.%s." % (len(over), "Zusage" if len(over) == 1 else "Zusagen", old[8:10], old[5:7]),
                           "action": "tasks", "label": "Ansehen"})
        cal = data.get("calendar") or {}
        # rot nur bei echter Störung: Online-Kalender nicht erreichbar oder Export veraltet. Eine frische
        # calendar.ics ohne eingerichteten Online-Kalender ist kein Fehler.
        if cal.get("warning") and cal.get("none"):
            yellow.append({"text": "Kalender noch nicht eingerichtet.", "action": "settings", "label": "Einrichten"})
        elif cal.get("warning"):
            red.append({"text": "Kalender nicht aktuell: " + cal["warning"][:120], "action": "", "label": ""})
    if _ui["error"] and data:
        red.append({"text": "Ansicht nicht aktuell, der Vault konnte zuletzt nicht gelesen werden: " + _ui["error"][:140],
                    "action": "", "label": ""})
    if update_waiting(cfg):
        yellow.append({"text": "Version %s von work/place liegt bereit." % update_waiting(cfg), "action": "update", "label": "Ansehen"})
    st = state_get()
    if st.get("last_fail") and st["last_fail"].get("at", "") >= (now - dt.timedelta(hours=24)).isoformat():
        red.append({"text": "Routine gescheitert: " + st["last_fail"].get("text", "")[:120], "action": "", "label": ""})
    talk = talk_state(cfg) if cfg.get("vault_path") else {"rec": {"state": "idle"}, "work": {"id": "", "queue": 0}, "waiting": []}
    if talk["waiting"]:
        n = len(talk["waiting"])
        yellow.append({"text": "Eine Gesprächsaufnahme ist noch nicht verschriftet." if n == 1 else "%d Gesprächsaufnahmen sind noch nicht verschriftet." % n, "action": "talk:" + talk["waiting"][0]["id"], "label": "Ansehen"})
    level = "ro" if red else "gr"   # ab 1.3.0: kein Gelb mehr, Hinweise des Tages sind grün (Nutzerwunsch)
    title = red[0]["text"].split(".")[0] if red else ("%d Dinge brauchen dich heute" % len(yellow) if len(yellow) > 1 else
                                                    "Eine Sache braucht dich heute" if yellow else "Alles im Griff")
    if red:
        # Statt „Etwas läuft nicht“ den ersten konkreten Grund nennen; Rohtext bleibt in items (Details)
        title = _ampel_short(red[0]["text"]) + (" (+%d)" % (len(red) - 1) if len(red) > 1 else "")
    elif yellow:
        title = "%d %s heute" % (len(yellow), "Hinweis" if len(yellow) == 1 else "Hinweise")
    return {"level": level, "title": title, "items": (red + yellow)[:6], "red": red, "yellow": yellow, "claude": dict(_claude),
            "dnd_until": st.get("dnd_until"), "jobs": [j for j in c.JOBS.values() if j["status"] == "running"],
            "queue": len(_queue), "talk": {"on": talk["rec"]["state"] != "idle", "busy": bool(talk["work"]["id"] or talk["work"]["queue"])}}


# ======================================================================= Schwebefenster
FIELD_SEC = {"bring": ("Ich bringe ein", "Ich schulde"), "expect": ("Ich erwarte", "Ich will vom")}


def fields_of(e, kind, sec):
    """Eigene Angaben zuerst, dann was Claude in der Vorbereitung dazu geschrieben hat."""
    own = [l.strip(" -•") for x in (e.get("hints") or []) if x.get("kind") == kind for l in x["text"].splitlines() if l.strip(" -•")]
    txt = next((v for k, v in (sec or {}).items() if k.lower().startswith(tuple(n.lower() for n in FIELD_SEC[kind]))), "")
    cl = [c.clean_md(re.sub(r"^\s*(\d+\.|[-*])\s+(\[.\]\s+)?", "", l)).strip() for l in txt.splitlines() if re.match(r"^\s*(\d+\.|[-*])\s+", l)]
    return {"own": own[:4], "claude": [x[:140] for x in cl if x][:3]}


def float_data():
    data = _ui["data"]
    a = ampel()
    A = load_cfg()["app"]
    out = {"now": dt.datetime.now().isoformat(timespec="minutes"), "ampel": a, "next": None, "rest": [], "due": None,
           "ui": {"opacity": A["float_opacity"], "compact": A["float_compact"], "hide_share": A["float_hide_share"],
                  "hide_meeting": A["float_hide_meeting"], "clickthrough": A["float_clickthrough"]},
           "calendar": (data or {}).get("calendar"), "version": VERSION,
           "msgs": [m for m in meldungen_aktuell(state_get().get("msgs", [])[-5:], data, dt.datetime.now())
                    if not (m.get("action") == "login" and _claude["status"] != "abgemeldet")][-3:],
           "loading": data is None, "error": _ui.get("error") if data is None else None, "open_with": open_with(load_cfg()), "face": int((DATA_DIR / "gesicht.png").stat().st_mtime) if A.get("avatar_icon", True) and (DATA_DIR / "gesicht.png").exists() else 0}
    if not data:
        return out
    now = dt.datetime.now()
    evs = [e for e in data["upcoming"] if e["kind"] in ("prep", "ser") and dt.datetime.fromisoformat(e["end"]) > now]
    evs.sort(key=lambda e: e["start"])
    main = next((e for e in evs if e["kind"] == "prep"), None)
    if main:
        st, en = dt.datetime.fromisoformat(main["start"]), dt.datetime.fromisoformat(main["end"])
        sec = (main.get("prep") or {}).get("sec", {})
        pts = [re.sub(r"^\s*(\d+\.|[-*])\s+", "", l).strip() for l in (sec.get("Gesprächspunkte") or "").splitlines()
               if re.match(r"^\s*(\d+\.|[-*])\s+", l)][:4]
        running = st <= now < en
        out["next"] = {"key": main["key"], "title": main["title"], "start": main["start"], "end": main["end"], "loc": main["loc"],
                       "kunde": main["kunde"], "project": main["project"], "prepped": bool(main.get("prep")),
                       "prep_path": (main.get("prep") or {}).get("path"),
                       "doc": (main.get("prep") or {}).get("path") or main.get("project_path"),
                       "points": [c.clean_md(p)[:140] for p in pts], "running": running,
                       "mins": int(((en if running else st) - now).total_seconds() // 60),
                       "progress": round((now - st) / (en - st) * 100) if running else 0,
                       "goal": c.clean_md(" ".join(l.strip() for l in next((v for k, v in sec.items() if re.match(r"ziel|worum|kern", k, re.I)), "").splitlines()
                                                   if l.strip() and not l.strip().startswith("#")))[:200],
                       "bring": fields_of(main, "bring", sec), "expect": fields_of(main, "expect", sec),
                       "people": [x["name"] for x in (main.get("people") or [])][:3] or (main.get("persons") or [])[:3],
                       "todo": (main.get("todos") or [None])[0],
                       "prep_plan": next(({"have": p["have_h"], "need": p["need_h"], "status": p["status"]} for p in (data.get("prepplan") or [])
                                          if p["key"] == main["key"]), None)}
    out["rest"] = [{"start": e["start"], "title": e["title"][:60], "kind": e["kind"]} for e in evs if not main or e["key"] != main["key"]][:3]
    zs = [z for z in data["zusall"] if z["mine"] and (tasks.late(z, dt.date.today().isoformat()) or tasks.due_now(z, dt.date.today().isoformat()))]
    zs.sort(key=lambda z: z["due"], reverse=True)
    if zs:
        out["due"] = {"text": zs[0]["text"][:90], "person": zs[0]["person"], "id": zs[0]["id"], "today": zs[0]["due"] == dt.date.today().isoformat(),
                      "more": len(zs) - 1}
    return out


# ======================================================================= Erinnerungen und Zeitplan
def meldung_text(art, data, now):
    """Titel und Text der wiederkehrenden Meldungen, immer aus dem aktuellen Stand. None, wenn es nichts mehr zu melden gibt.
    Der Spickzettel rechnet damit bei jedem Zeigen neu, sonst blieben alte Zahlen und Namen stehen."""
    today = now.date().isoformat()
    if art == "zusagen":
        zs = [z for z in data["zusall"] if z["mine"]]
        dt_ = [z for z in zs if tasks.due_now(z, today)]
        ov = [z for z in zs if tasks.late(z, today)]
        if dt_ or ov:
            return ("Zusagen: %d heute fällig, %d überfällig" % (len(dt_), len(ov)),
                    "\n".join("· %s (an %s)" % (z["text"][:70], z["person"]) for z in (dt_ + ov)[:3]))
    elif art == "warten":
        cut = (now.date() - dt.timedelta(days=7)).isoformat()
        ws = [z for z in data["zusall"] if not z["mine"] and due_iso(z.get("since"), now.date()) and due_iso(z["since"], now.date()) <= cut]
        if ws:
            return ("Du wartest auf %d %s seit über einer Woche" % (len(ws), "Sache" if len(ws) == 1 else "Dinge"),
                    "\n".join("· %s: %s" % (z["person"], z["text"][:60]) for z in ws[:3]))
    elif art == "abend":
        nxt = c.next_workday(now.date()).isoformat()
        evs = [e for e in data["weekev"].get(nxt, []) if e["kind"] == "prep"]
        ok = sum(1 for e in evs if e["prep"])
        cap = next((x for x in data["cap"] if x["date"] == nxt), None)
        return ("Morgen: %d %s, %d vorbereitet" % (len(evs), "Gespräch" if len(evs) == 1 else "Gespräche", ok),
                "%s%s" % (("%s h frei. " % str(cap["free_h"]).replace(".", ",")) if cap else "",
                          ("Wichtig: %s %s" % (evs[0]["start"][11:16], evs[0]["title"][:60])) if evs else "Keine Gespräche."))
    return None


def meldungen_aktuell(msgs, data, now):
    """Gespeicherte Meldungen mit den Zahlen und Namen von jetzt; erledigte fallen weg."""
    out = []
    for m in msgs:
        if m.get("art") and data and str(m.get("at", ""))[:10] == now.date().isoformat():
            x = meldung_text(m["art"], data, now)
            if not x:
                continue
            m = dict(m, title=x[0], body=x[1])
        out.append(m)
    return out


def push_msg(title, body, action="", kind="info", toast=True, art=""):
    st = state_get()
    quiet = bool(st.get("dnd_until") and st["dnd_until"] > dt.datetime.now().isoformat())
    m = {"at": dt.datetime.now().isoformat(timespec="minutes"), "title": title, "body": body, "action": action, "id": hashlib.sha1((title + body).encode()).hexdigest()[:8]} | ({"art": art} if art else {})
    state_update(lambda s: s.__setitem__("msgs", (s.get("msgs", []) + [m])[-20:]))
    if toast and not quiet:
        try:
            if ui_lang() == "en":           # Windows-Meldung in der Sprache der Oberfläche (Seiten übersetzt web/i18n selbst)
                title, body = tr_en(title), "\n".join(tr_en(x) for x in body.split("\n"))
            HOOKS["notify"](title, body, action)
        except Exception as ex:
            print("Meldung:", ex)


_bg = {}     # Hintergrundarbeiten außerhalb von Claude (z. B. Regionen suchen): key -> {"label", "started"}


def akt_log(text, art="ok", action=""):
    """Was Workplace selbstständig erledigt hat, für die Statuszentrale oben rechts (Vertrauen: man sieht, was im Hintergrund passiert)."""
    e = {"at": dt.datetime.now().isoformat(timespec="minutes"), "t": str(text)[:200], "art": art, "action": action}
    try:
        state_update(lambda s: s.__setitem__("akt_log", ([e] + [x for x in s.get("akt_log") or [] if x.get("t") != e["t"] or x.get("at") != e["at"]])[:40]))
    except Exception:
        traceback.print_exc()


def bg_start(key, label):
    _bg[key] = {"label": label, "started": dt.datetime.now().isoformat(timespec="seconds")}


def bg_end(key, text="", art="ok", action=""):
    _bg.pop(key, None)
    if text:
        akt_log(text, art, action)


def _next_routines(cfg, now, n=3):
    out = []
    st = state_get().get("last_run", {})
    for R in ROUTINES:
        conf = cfg["app"]["routines"].get(R["name"], {})
        if not conf.get("on", True):
            continue
        for d in range(0, 8):
            day = now.date() + dt.timedelta(days=d)
            if day.weekday() not in R["days"]:
                continue
            hit = None
            for t in conf.get("times") or R["times"]:
                try:
                    due = dt.datetime.combine(day, hm(t))
                except Exception:
                    continue
                if due > now and st.get(R["name"], "") < due.isoformat(timespec="minutes"):
                    hit = due
                    break
            if hit:
                out.append({"at": hit.isoformat(timespec="minutes"), "t": R["label"]})
                break
    return sorted(out, key=lambda x: x["at"])[:n]


def _regeln_n(cfg):
    try:
        return len(lernen.rules(Path(cfg["vault_path"])))
    except Exception:
        return 0


def aktiv_view(cfg):
    """Statuszentrale: was läuft, was wartet auf dich, was ist zuletzt passiert, was kommt als Nächstes."""
    now = dt.datetime.now()
    run = [{"t": j["label"], "since": j.get("started", ""), "kind": "prep" if str(j.get("key", "")).split(":")[0] in ("prep", "doc") else "claude"}
           for j in c.JOBS.values() if j["status"] == "running"]
    with _q_lock:
        waitq = [{"t": (q["payload"] if q["kind"] == "routine" else (q["payload"].get("event", {}).get("title") or q["payload"].get("label") or q["kind"])) if isinstance(q["payload"], (dict, str)) else q["kind"],
                  "kind": q["kind"]} for q in _queue]
    run += [{"t": b["label"], "since": b["started"], "kind": "bg"} for b in list(_bg.values())]
    if _bk.get("running"):
        run.append({"t": "Sicherung des Vaults", "since": "", "kind": "bg"})
    if _ui.get("building"):
        run.append({"t": "Daten aus dem Vault neu lesen", "since": "", "kind": "build"})
    nxt = []
    A = cfg["app"]
    try:
        data = _ui.get("data") or {}
        if A.get("prep_auto") and _claude["status"] in ("ok", "unbekannt"):
            for e in (data.get("todays") or []):
                if e.get("kind") == "prep" and not e.get("prep") and e.get("start", "") > now.isoformat():
                    nxt.append({"at": e["start"][:16], "t": "Vorbereitung: " + e["title"][:60]})
                    break
        nxt += _next_routines(cfg, now)
        bi = backup_info(cfg)
        if bi.get("next"):
            nxt.append({"at": bi["next"], "t": "Sicherung des Vaults"})
    except Exception:
        traceback.print_exc()
    st = state_get()
    vs = [v for v in st.get("vorschlaege") or [] if v.get("status") == "offen"]
    return {"run": run, "queue": waitq, "log": (st.get("akt_log") or [])[:15], "next": sorted(nxt, key=lambda x: x["at"])[:5],
            "vorschlaege": len(vs), "aha": sum(1 for v in vs if v.get("art") in ("chance", "vorlauf")),   # Logo: Aha-Moment
            "dictation": dictation_open(cfg), "rec": REC.state, "mobil_at": _mob.get("took", ""),
            "regeln": _regeln_n(cfg), "regeln_rel": lernen.rel(), "claude": _claude.get("status"), "auth": auth_info(), "social": social.ablauf(DATA_DIR),
            "contacts": contacts_notice(cfg),
            "now": now.isoformat(timespec="minutes")}


def once(key):
    """True, wenn diese Erinnerung noch nicht gezeigt wurde (merkt sie sich 3 Tage)."""
    hit = {"new": False}
    cut = (dt.datetime.now() - dt.timedelta(days=3)).isoformat()

    def fn(st):
        seen = {k: v for k, v in st.get("seen", {}).items() if v >= cut}
        if key not in seen:
            seen[key] = dt.datetime.now().isoformat(timespec="minutes")
            hit["new"] = True
        st["seen"] = seen
    state_update(fn)
    return hit["new"]


def hm(s, default="0:00"):
    """'HH:MM' -> time. Ungültige Werte (alte config.json) legen den Zeitplaner nicht mehr still."""
    for cand in (s, default):
        try:
            h, m = str(cand or "").split(":")
            return dt.time(int(h), int(m))
        except (ValueError, TypeError):
            continue
    return dt.time(0, 0)


def in_meeting(data, now):
    return any(e["kind"] in ("prep", "ser") and dt.datetime.fromisoformat(e["start"]) <= now < dt.datetime.fromisoformat(e["end"])
               for e in (data or {}).get("todays", []))


def tick_reminders(cfg, data, now):
    A = cfg["app"]
    if not data or cfg.get("beispiel"):      # an erfundene Termine wird nicht erinnert
        return
    today = now.date().isoformat()
    quiet = A["quiet_in_meetings"] and in_meeting(data, now)
    for e in data["todays"]:
        if e["kind"] != "prep":
            continue
        st, en = dt.datetime.fromisoformat(e["start"]), dt.datetime.fromisoformat(e["end"])
        mins = (st - now).total_seconds() / 60
        if A["remind_before_on"] and A["remind_before_min"] - 1 < mins <= A["remind_before_min"] and once("vor|" + e["key"]):
            sec = (e.get("prep") or {}).get("sec", {})
            pts = [re.sub(r"^\s*(\d+\.|[-*])\s+", "", l).strip() for l in (sec.get("Gesprächspunkte") or "").splitlines() if re.match(r"^\s*(\d+\.|[-*])", l)][:3]
            push_msg("In %d Min: %s" % (round(mins), e["title"][:60]),
                     ("%s · %s\n" % (e["start"][11:16], e.get("kunde") or e.get("loc") or "")) + ("\n".join("· " + c.clean_md(p) for p in pts) if pts else
                                                                                               ("Spickzettel liegt bereit." if e.get("prep") else "Noch keine Vorbereitung von der KI.")),
                     "event:" + e["key"], "urgent")
        after = (now - en).total_seconds() / 60
        if A["remind_after_on"] and 10 <= after < 11.5 and not quiet and once("nach|" + e["key"]):
            push_msg("Gespräch vorbei. Kurz einsprechen?", "%s endete um %s. Eine Minute reicht, die KI ordnet es in die Daily Note ein."
                     % (e["title"][:60], e["end"][11:16]), "rec:nach:" + e["key"])
    if quiet:
        return
    wdy = now.weekday() < 5
    if A["remind_zusagen_on"] and wdy and now.time() >= dt.time(8, 30) and now.time() < dt.time(12, 0) and once("zus|" + today):
        x = meldung_text("zusagen", data, now)
        if x:
            push_msg(x[0], x[1], "tasks", art="zusagen")
    if A["remind_warten_on"] and now.weekday() == 0 and now.time() >= dt.time(9, 0) and once("wart|" + today):
        x = meldung_text("warten", data, now)
        if x:
            push_msg(x[0], x[1], "tasks:warten", art="warten")
    ev_t = hm(A["prep_evening"], "17:30")
    if A["remind_evening_on"] and wdy and now.time() >= (dt.datetime.combine(now.date(), ev_t) + dt.timedelta(minutes=20)).time() \
            and now.time() < dt.time(22, 0) and once("abend|" + today):
        x = meldung_text("abend", data, now)
        push_msg(x[0], x[1], "day:" + c.next_workday(now.date()).isoformat(), art="abend")
    if _claude["status"] == "abgemeldet" and once("login|" + today):
        push_msg("Die KI ist abgemeldet", "Deshalb laufen keine Vorbereitungen. Einmal anmelden, dauert eine Minute.", "login", "urgent")





def auto_allowed(cfg):
    """Automatische Claude-Läufe (Routinen, Vorbereitungen) nur im eigenen Arbeitsbereich.
    In einem Beispiel- oder Testordner würden sie mit den eigenen Vorlagen und dem echten Kalender laufen."""
    if cfg.get("beispiel"):
        return False
    L = cfg["app"].get("workspaces") or []
    cur = cfg.get("vault_path")
    for i, w in enumerate(L):
        if w.get("path") == cur:
            return i == 0 or bool((w.get("opts") or {}).get("auto"))
    return True


def tick_routines(cfg, now):
    if not auto_allowed(cfg):
        return
    st = state_get()
    last = st.get("last_run", {})
    for R in ROUTINES:
        conf = cfg["app"]["routines"].get(R["name"], {})
        if not conf.get("on", True):
            continue
        for t in conf.get("times") or R["times"]:
            try:
                due = dt.datetime.combine(now.date(), hm(t))
            except Exception:
                continue
            if now.weekday() not in R["days"] or not (due <= now < due + dt.timedelta(hours=10)):
                continue
            lr = last.get(R["name"], "")
            if lr >= due.isoformat(timespec="minutes"):
                continue
            if R.get("every_days") and lr and (now - dt.datetime.fromisoformat(lr)).days < R["every_days"]:
                continue
            if R["name"] == news_summary.NAME and not news_ready():
                continue                    # die Meldungen von heute sind noch unterwegs
            enqueue("routine", R["name"])
            state_update(lambda s, n=R["name"]: s.setdefault("last_run", {}).__setitem__(n, now.isoformat(timespec="minutes")))
            break


def tick_preps(cfg, data, now):
    A = cfg["app"]
    if not A["prep_auto"] or not data or _claude["status"] not in ("ok", "unbekannt") or not auto_allowed(cfg):
        return
    if not (hm(A["prep_from"], "06:30") <= now.time() <= hm(A["prep_until"], "21:00")):
        return
    days = [now.date().isoformat()]
    if now.time() >= hm(A["prep_evening"], "17:30") or now.weekday() >= 5:
        days.append(c.next_workday(now.date()).isoformat())
    st = state_get()
    days += [d for d in st.get("force_days", []) if d >= now.date().isoformat()]
    fails = st.get("prep_fail", {})
    with _q_lock:
        queued = {q["payload"]["event"]["start"] for q in _queue if q["kind"] == "prep"}
    running = {k[5:] for k, j in c.JOBS.items() if k.startswith("prep:") and j["status"] == "running"}
    for day in sorted(set(days)):
        evs = data["weekev"].get(day) or (data["todays"] if day == now.date().isoformat() else [])
        for e in evs:
            if e["kind"] != "prep" or e["prep"] or fails.get(e["key"], 0) >= 2:
                continue
            if dt.datetime.fromisoformat(e["end"]) < now or e["start"] in queued or e["start"][:16] in running:
                continue
            # Jeder Start zählt als Versuch: Ein Lauf, der ohne Vorbereitung endet (z. B. kein Zugriff), meldet keinen Fehler.
            # Ohne diese Zählung würde derselbe Termin bei jedem Takt neu gestartet. Höchstens zwei Versuche je Termin.
            def count(st, k=e["key"], old=(now.date() - dt.timedelta(days=14)).isoformat()):
                pf = {x: n for x, n in st.get("prep_fail", {}).items() if x[:10] >= old}
                pf[k] = pf.get(k, 0) + 1
                st["prep_fail"] = pf
            state_update(count)
            fails[e["key"]] = fails.get(e["key"], 0) + 1
            enqueue("prep", {"event": {k: e[k] for k in ("start", "end", "title", "loc", "project", "persons", "kunde")}})


# ---------------------------------------------------------------- Sicherung des ganzen Vaults (Zip in einen Ordner)
_bk = {"running": False, "error": "", "file": "", "fail_at": 0.0}
BK_TMP = Path(os.environ.get("TEMP") or os.environ.get("TMP") or "/tmp") / "Workplace Sicherung"   # Zwischendateien nie im Sicherungsordner (Cloud würde halbe Dateien hochladen)
NOTE_EXT = (".md", ".canvas", ".base", ".json", ".txt")


def _walk_files(base):
    """Alle Dateien unter base; gesperrte oder fehlerhafte Ordner werden übersprungen statt abzubrechen."""
    for root, dirs, names in os.walk(base, onerror=lambda e: None):
        dirs[:] = [d for d in dirs if d not in (".trash", ".git")]
        for nm in names:
            yield Path(root) / nm


def backup_anchor(A, now):
    """Letzter geplanter Zeitpunkt, der schon vorbei ist."""
    t0 = hm(A.get("backup_time"), "18:00")
    h, m = t0.hour, t0.minute
    if A.get("backup_every") == "stündlich":
        return now.replace(minute=0, second=0, microsecond=0)
    t = now.replace(hour=h, minute=m, second=0, microsecond=0)
    if A.get("backup_every") == "wöchentlich":
        t -= dt.timedelta(days=(now.weekday() - int(A.get("backup_day", 4))) % 7)
        return t if t <= now else t - dt.timedelta(days=7)
    return t if t <= now else t - dt.timedelta(days=1)


def backup_due(cfg, now):
    A = cfg["app"]
    if not A.get("backup_on") or not A.get("backup_dir") or _bk["running"]:
        return False
    if _bk["fail_at"] and time.time() - _bk["fail_at"] < 3600:
        return False                                    # nach einem Fehler erst in einer Stunde neu versuchen, nicht alle 30 Sekunden
    last = state_get().get("last_backup")
    return not last or dt.datetime.fromisoformat(last) < backup_anchor(A, now)


def backup_start(cfg, manual=False):
    if _bk["running"]:
        raise c.Conflict("Eine Sicherung läuft schon.")
    A = cfg["app"]
    if not A.get("backup_dir"):
        raise c.Conflict("Noch kein Sicherungsordner gespeichert. Bitte unter „Sicherungsordner“ auswählen.")
    if not Path(A["backup_dir"]).is_dir():
        raise c.Conflict("Sicherungsordner nicht erreichbar: %s (Laufwerk angeschlossen?)" % A["backup_dir"])
    _bk.update(running=True, error="")
    threading.Thread(target=_backup_run, args=(Path(cfg["vault_path"]), Path(A["backup_dir"]), A.get("backup_scope", "alles"), manual), daemon=True).start()


# Was außerhalb des Vaults im Datenordner liegt und mit in die Sicherung gehört. Der Name beginnt mit „_“, damit er im Archiv oben steht.
ZUSTAND_DIR = "_work-place-Einstellungen"
GEHEIM_RX = re.compile(r"(?=[A-Za-z_]+$).*(url|token|secret|key$|passw|calendar|folder_id|unterwegs)", re.I)      # nur Feldnamen, keine Aufgabentexte
GEHEIM_WERT = re.compile(r"(?:webcals?|https?)://\S+|\bsk-[\w-]{8,}|\bBearer\s+\S+", re.I)


def ohne_geheimes(v):
    """Kopie ohne Zugangsdaten: Felder für Adressen und Schlüssel bleiben leer, Adressen in Texten fallen heraus."""
    if isinstance(v, dict):
        return {GEHEIM_WERT.sub("[entfernt]", str(k)): type(x)() if isinstance(x, (str, dict, list)) and GEHEIM_RX.match(str(k)) else ohne_geheimes(x)
                for k, x in v.items()}
    if isinstance(v, list):
        return [ohne_geheimes(x) for x in v]
    return GEHEIM_WERT.sub("[entfernt]", v) if isinstance(v, str) else v


def zustand_kopie():
    """Board-Spalten und Einstellungen für die Sicherung, ohne Zugangsdaten und Kalender-Links."""
    out = {}
    for f in (c.CONFIG_PATH, STATE_PATH):
        try:
            if f.is_file():
                out["%s/%s" % (ZUSTAND_DIR, f.name)] = json.dumps(ohne_geheimes(json.loads(f.read_text(encoding="utf-8-sig") or "{}")), ensure_ascii=False, indent=1)
        except Exception as ex:
            print("Einstellungen in die Sicherung:", f.name, ex)
    try:
        for f in sorted((DATA_DIR / "routinen").glob("*.md")):
            out["%s/routinen/%s" % (ZUSTAND_DIR, f.name)] = f.read_text(encoding="utf-8")
    except OSError:
        pass
    out[ZUSTAND_DIR + "/LIESMICH.txt"] = (
        "Kopie der Einstellungen von work/place: Board-Spalten, Wiedervorlagen, Hinweise zu Terminen, eigene KI-Aufträge.\n"
        "Nicht enthalten sind Kalender-Links, Anmeldungen und Schlüssel. Sie gibst du nach dem Zurückspielen neu ein.\n\n"
        "Zurückspielen: work/place beenden, die Dateien in den Datenordner kopieren (Windows: %LOCALAPPDATA%\\Workplace,\n"
        "Mac: Library/Application Support/Workplace), work/place starten. Eine vorhandene config.json vorher umbenennen\n"
        "und Kalender-Link und Handy-Kopplung daraus übernehmen.\n")
    return out


def _backup_run(vault, dest, scope, manual):
    import zipfile
    if scope == "wechsel":      # werktags nur Notizen, sonntags alles; fiel der Sonntag aus (Rechner aus), holt der nächste Lauf die volle Sicherung nach
        lf = state_get().get("last_full_backup")
        if not lf:                                      # noch nicht vermerkt: jüngste volle Sicherung im Ordner zählt
            ts = sorted(m.groups() for f in dest.glob("*Sicherung *.zip") if f.name.startswith(vault.name + " Sicherung ") and " Notizen" not in f.name for m in [_BK_RX.search(f.name)] if m)
            lf = ("%s %s:%s:%s" % ts[-1]) if ts else None
        alt = not lf or dt.datetime.now() - dt.datetime.fromisoformat(lf) > dt.timedelta(days=7)
        scope = "alles" if dt.datetime.now().weekday() == 6 or alt else "notizen"
    name = "%s Sicherung %s%s.zip" % (vault.name, time.strftime("%Y-%m-%d %H-%M-%S"), " Notizen" if scope == "notizen" else "")
    BK_TMP.mkdir(parents=True, exist_ok=True)
    for old in BK_TMP.glob("*.teil"):                  # eigene Reste eines abgebrochenen Laufs (App beendet, Rechner aus)
        try:
            old.unlink()
        except OSError:
            pass
    tmp = BK_TMP / (name + ".teil")
    n = luecken = 0
    letzte = state_get().get("db_check") or {}
    if (dt.datetime.now() - dt.timedelta(minutes=60)).isoformat() < letzte.get("zeit", ""):
        db_heil = not letzte.get("beschaedigt")
    else:
        db_heil = pruefung_taeglich(load_cfg())
    try:
        dres = dest.resolve()
        # strict_timestamps=False: eine Datei mit Datum vor 1980 darf nicht die ganze Sicherung verhindern
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as z:
            for f in _walk_files(vault):
                if f.is_symlink():
                    continue
                try:
                    f.resolve().relative_to(dres)
                    continue                        # Sicherungsordner liegt im Vault: nicht mitsichern
                except ValueError:
                    pass
                if scope == "notizen" and f.suffix.lower() not in NOTE_EXT and f.suffix.lower() != ".db":
                    continue
                if f.name.endswith(("-journal", "-wal", "-shm")) and f.with_name(f.name.rsplit("-", 1)[0]).is_file():
                    continue                        # Begleitdateien einer Datenbank: die konsistente Kopie reicht
                try:
                    if f.suffix.lower() == ".db" and f.name.lower() != "thumbs.db":   # Datenbank: konsistente Kopie im laufenden Betrieb
                        snap = BK_TMP / (name + ".db.teil")
                        try:
                            K.snapshot(f, snap)
                            z.write(snap, f.relative_to(vault).as_posix())
                            n += 1
                            continue
                        except sqlite3.DatabaseError:
                            pass                    # keine SQLite-Datei (anderes Programm): ganz normal mitsichern
                        finally:
                            if snap.exists():
                                snap.unlink()       # eigene Zwischendatei
                    z.write(f, f.relative_to(vault).as_posix())
                    n += 1
                except (PermissionError, OSError):
                    luecken += 1                     # z. B. von OneDrive gerade gesperrt
            for rel, text in zustand_kopie().items():
                z.writestr(rel, text)
        final, k = dest / name, 2
        while final.exists():          # nie eine vorhandene Sicherung ersetzen
            final = dest / name.replace(".zip", " (%d).zip" % k)
            k += 1
        try:
            os.replace(tmp, final)
        except OSError:                                 # anderes Laufwerk: erst vollständig kopieren, dann umbenennen
            part = final.with_name(final.name + ".teil")
            try:
                shutil.copyfile(tmp, part)
                os.replace(part, final)
            except Exception:
                if part.exists():
                    part.unlink()
                raise
            tmp.unlink()
        _bk["file"], _bk["fail_at"] = str(final), 0.0
        now_s = dt.datetime.now().isoformat(timespec="seconds")
        state_update(lambda st: (st.__setitem__("last_backup", now_s), scope == "alles" and st.__setitem__("last_full_backup", now_s)))
        log_protocol("Cockpit: Sicherung des Vaults (%d Dateien) nach %s" % (n, final))
        akt_log("Sicherung des Vaults: %d Dateien gesichert" % n)
        try:                                            # erst wenn die neue Sicherung liegt, alte löschen (nur wenn eingeschaltet)
            cfg = load_cfg()
            if cfg["app"].get("backup_clean") and Path(cfg["vault_path"]) == vault:
                if not db_heil:
                    akt_log("Alte Sicherungen bleiben: Die Datenbank ist beschädigt, eine ältere Sicherung wird gebraucht", "fehler")
                elif luecken or not n:                   # unvollständige Sicherung ersetzt keine ältere
                    akt_log("Alte Sicherungen bleiben: %d Dateien waren gerade nicht lesbar" % luecken, "fehler")
                else:
                    backup_clean(cfg)
        except Exception as ex:                         # Aufräumen darf eine gelungene Sicherung nicht als Fehler melden
            traceback.print_exc()
            akt_log("Alte Sicherungen löschen fehlgeschlagen: %s" % str(ex)[:100], "fehler")
        if manual:
            push_msg("Sicherung fertig", "%d Dateien in %s" % (n, final.name), toast=True)
    except Exception as ex:
        traceback.print_exc()
        _bk["error"], _bk["fail_at"] = str(ex), time.time()
        try:
            if tmp.exists():
                tmp.unlink()                            # halbe Sicherung nicht liegen lassen
        except OSError:
            pass
        push_msg("Sicherung fehlgeschlagen", str(ex), kind="warn", toast=True)
        akt_log("Sicherung fehlgeschlagen: %s" % str(ex)[:100], "fehler")
    finally:
        _bk["running"] = False


def backup_info(cfg):
    A = cfg["app"]
    d = Path(A["backup_dir"]) if A.get("backup_dir") else None
    files = sorted(d.glob("*Sicherung *.zip")) if d and d.is_dir() else []
    last = state_get().get("last_backup")
    nxt = None
    if A.get("backup_on") and d:
        a = backup_anchor(A, dt.datetime.now())
        step = {"stündlich": dt.timedelta(hours=1), "wöchentlich": dt.timedelta(days=7)}.get(A.get("backup_every"), dt.timedelta(days=1))
        nxt = (a + step if last and dt.datetime.fromisoformat(last) >= a else dt.datetime.now()).isoformat(timespec="minutes")
    return {"running": _bk["running"], "error": _bk["error"], "last": last, "next": nxt, "count": len(files),
            "size_mb": round(sum(f.stat().st_size for f in files) / 1e6, 1), "vault": load_cfg()["vault_path"],
            "cloud": next((k for k in ("OneDrive", "Nextcloud", "Dropbox", "iCloud", "Google Drive", "ownCloud") if k.lower() in str(d or "").lower()), ""),
            "clean": bool(A.get("backup_clean")), "aussortieren": len(backup_rotation(cfg)[1])}


_BK_RX = re.compile(r"Sicherung (\d{4}-\d{2}-\d{2}) (\d{2})-(\d{2})-(\d{2})")


def backup_rotation(cfg):
    """Behalten: die letzten 7 Tage (je eine pro Tag), 4 Wochen (je eine pro Woche), 6 Monate (je eine pro Monat).
    Gibt (behalten, aussortieren) als Dateinamen zurück. Es wird nichts gelöscht. Zählt nur Sicherungen dieses Vaults:
    Im selben Ordner können Sicherungen anderer Vaults liegen, die sonst die Plätze belegen oder selbst aussortiert würden."""
    eigen = Path(cfg["vault_path"]).name + " Sicherung "
    d = Path(cfg["app"]["backup_dir"]) if cfg["app"].get("backup_dir") else None
    if not d or not d.is_dir():
        return [], []
    items = []
    for f in d.glob("*Sicherung *.zip"):
        m = _BK_RX.search(f.name) if f.name.startswith(eigen) else None
        if m:
            try:
                items.append((dt.datetime.strptime("%s %s:%s:%s" % m.groups(), "%Y-%m-%d %H:%M:%S"), f.name))
            except ValueError:
                pass
    items.sort(reverse=True)
    keep, seen = set(), {"d": [], "w": [], "m": []}
    for t, n in items:
        if t.date() not in seen["d"] and len(seen["d"]) < 7:
            seen["d"].append(t.date())
            keep.add(n)
    # Für Wochen und Monate zählen zuerst volle Sicherungen, dann reine Notiz-Sicherungen
    for t, n in [x for x in items if " Notizen" not in x[1]] + [x for x in items if " Notizen" in x[1]]:
        for k, key, lim in (("w", t.isocalendar()[:2], 4), ("m", (t.year, t.month), 6)):
            if key not in seen[k] and len(seen[k]) < lim:
                seen[k].append(key)
                keep.add(n)
    if items:
        keep.add(items[0][1])
    rest = [] if _bk["running"] else sorted(f.name for f in d.glob("*Sicherung *.teil") if f.name.startswith(eigen) and time.time() - f.stat().st_mtime > 3600)   # abgebrochene Läufe älterer Versionen
    return sorted(keep), [n for _, n in items if n not in keep] + rest


def backup_clean_plan(cfg, opts=None):
    """Welche alten Sicherungen fallen nach den eingestellten Fristen und der Obergrenze weg? Zählt nur, löscht nichts.
    Betrachtet werden nur Dateien, die die App selbst so benannt hat und die zu diesem Vault gehören, im Sicherungsordner
    und im Unterordner „Aussortiert“. Die jüngsten Sicherungen jeder Art bleiben immer, egal wie alt sie sind."""
    A = dict(cfg["app"])
    for k in ("backup_keep_full", "backup_keep_notes", "backup_keep_min", "backup_max_gb"):
        v = (opts or {}).get(k)
        A[k] = as_num(k, v if v not in (None, "") else A.get(k, APP_DEFAULTS[k]), int)
    res = {"files": [], "mb": 0, "bleiben": 0, "bleiben_mb": 0, "hinweis": ""}
    d = Path(A["backup_dir"]) if A.get("backup_dir") else None
    if not d or not d.is_dir():
        return res
    rx = re.compile(re.escape(Path(cfg["vault_path"]).name) + r" Sicherung (\d{4}-\d{2}-\d{2}) (\d{2})-(\d{2})-(\d{2})( Notizen)?(?: \(\d+\))?\.zip")
    now, arten = dt.datetime.now(), {"voll": [], "notizen": []}
    for sub in ("", "Aussortiert"):
        base = d / sub if sub else d
        for f in (base.iterdir() if base.is_dir() else []):
            m = rx.fullmatch(f.name)
            if not m or f.is_symlink() or not f.is_file():
                continue
            try:
                t = dt.datetime.strptime("%s %s:%s:%s" % m.groups()[:4], "%Y-%m-%d %H:%M:%S")
                arten["notizen" if m.group(5) else "voll"].append((t, (sub + "/" if sub else "") + f.name, f.stat().st_size))
            except (ValueError, OSError):
                continue
    import zipfile
    weg, bleibt, schutz = [], {}, {}
    for art, tage in (("voll", A["backup_keep_full"]), ("notizen", A["backup_keep_notes"])):
        L = sorted(arten[art], reverse=True)
        # Zum Mindestbestand zählen nur brauchbare Sicherungen: lesbar, nicht auffällig klein, kein Datum in der Zukunft
        neueste = sorted(x[2] for x in L[:9])            # üblich ist die mittlere Größe der letzten neun, eine Ausreißerin zählt nicht
        gross, gut = neueste[len(neueste) // 2] if L else 0, []
        for x in L:
            if len(gut) < A["backup_keep_min"] and x[2] >= gross / 2 and x[0] <= now + dt.timedelta(days=1) and zipfile.is_zipfile(d / x[1]):
                gut.append(x)
        schutz[art] = gut + L[:max(1, A["backup_keep_min"] - len(gut))]
        bleibt[art] = [x for x in L if x in schutz[art] or now - x[0] <= dt.timedelta(days=tage)]
        weg += [(art, x) for x in L if x not in bleibt[art]]
    # Obergrenze: älteste zuerst, volle vor Notiz-Sicherungen (die sind klein, und mit ihnen reicht der Rückblick weiter)
    grenze, belegt = A["backup_max_gb"] * 1e9, sum(x[2] for L in bleibt.values() for x in L)
    for art in ("voll", "notizen"):
        if art == "notizen" and grenze and belegt - sum(x[2] for x in bleibt[art] if x not in schutz[art]) > grenze:
            break                                        # die festen Sicherungen sprengen die Grenze schon allein: Notizen zu opfern hilft nicht
        for x in [x for x in reversed(bleibt[art]) if x not in schutz[art]]:
            if not grenze or belegt <= grenze:
                break
            bleibt[art].remove(x)
            belegt -= x[2]
            weg.append((art, x))
    for art in ("voll", "notizen"):                      # Sicherheitsnetz: ist die jüngste Sicherung nicht in Ordnung, bleibt alles liegen
        L = sorted(arten[art], reverse=True)
        if not any(a == art for a, _ in weg):
            continue
        if not zipfile.is_zipfile(d / L[0][1]):          # jüngste Sicherung beschädigt: ältere sind dann die einzige Rettung
            res["hinweis"] = "Die jüngste Sicherung „%s“ lässt sich nicht öffnen. Deshalb wird nichts gelöscht." % L[0][1]
        elif L[0][2] < L[1][2] / 2:                      # Vault fehlt zum Teil (Laufwerk weg, Ordner verschoben): ältere behalten
            res["hinweis"] = "Die jüngste Sicherung „%s“ ist nicht einmal halb so groß wie die davor. Deshalb wird nichts gelöscht." % L[0][1]
        else:
            continue
        weg, bleibt = [], arten
        break
    res["bleiben"] = sum(len(L) for L in bleibt.values())
    belegt = sum(x[2] for L in bleibt.values() for x in L)
    res["bleiben_mb"] = round(belegt / 1e6, 1)
    if grenze and arten["voll"]:                         # wie viele volle Sicherungen passen, gerechnet mit der Größe der jüngsten
        gross = max(arten["voll"])[2]
        res["platz"] = max(0, int((grenze - sum(x[2] for x in bleibt["notizen"])) // gross)) if gross else 0
    res["zuviel"] = bool(grenze and belegt > grenze and not res["hinweis"])
    res["files"] = [{"name": n, "mb": round(s / 1e6, 1), "art": art, "datum": t.isoformat(timespec="minutes")} for art, (t, n, s) in weg]
    res["files"].sort(key=lambda x: x["datum"])
    res["mb"] = round(sum(x["mb"] for x in res["files"]), 1)
    return res


def gb_text(mb):
    return (("%.1f GB" % (mb / 1000)) if mb >= 1000 else "%d MB" % round(mb)).replace(".", ",")


def backup_clean(cfg, nur=None):
    """Löscht alte Sicherungen nach den eingestellten Fristen, endgültig. nur = Auswahl, die in der Vorschau bestätigt wurde."""
    if nur is not None and _bk["running"]:
        raise c.Conflict("Gerade läuft eine Sicherung. Bitte danach aufräumen.")
    d, plan = Path(cfg["app"].get("backup_dir") or ""), backup_clean_plan(cfg)
    n, mb, fehler = 0, 0, []
    for x in plan["files"]:
        if nur is not None and x["name"] not in nur:
            continue
        try:
            (d / x["name"]).unlink()
            n += 1
            mb += x["mb"]
            log_protocol("Cockpit: alte Sicherung gelöscht: %s (%s)" % (x["name"], gb_text(x["mb"])))
        except OSError as ex:
            fehler.append("%s: %s" % (x["name"], ex))
    if n:
        akt_log("%s gelöscht, %s frei" % ("1 alte Sicherung" if n == 1 else "%d alte Sicherungen" % n, gb_text(mb)))
    if fehler:
        print("Alte Sicherungen nicht gelöscht:", "; ".join(fehler))
        akt_log("%s nicht gelöscht (Datei gesperrt?)" % ("1 alte Sicherung" if len(fehler) == 1 else "%d alte Sicherungen" % len(fehler)), "fehler")
    return {"n": n, "mb": round(mb, 1), "fehler": len(fehler), "text": gb_text(mb)}


def backup_vorschlag(cfg):
    if cfg["app"].get("backup_clean"):
        return 0                                        # Fristen übernehmen das Aufräumen, kein zusätzlicher Vorschlag
    keep, out = backup_rotation(cfg)
    if len(out) < 3 and not any(n.endswith(".teil") for n in out):
        return 0
    d = Path(cfg["app"]["backup_dir"])
    mb = round(sum((d / n).stat().st_size for n in out if (d / n).exists()) / 1e6)
    key = "aussortieren:" + out[0]
    added = []
    state_update(lambda st: added.append(vorschlag.add(
        st, "sicherung", key, "%d alte Sicherungen aussortieren (%d MB)" % (len(out), mb),
        "Behalten werden %d: je eine der letzten 7 Tage, 4 Wochen und 6 Monate. Die anderen kommen in den Unterordner „Aussortiert“, "
        "dort kannst du sie selbst löschen." % len(keep) + (" Dabei sind %d unfertige Reste abgebrochener Sicherungen (Endung .teil), die sich nicht öffnen lassen." % sum(1 for n in out if n.endswith(".teil")) if any(n.endswith(".teil") for n in out) else ""),
        {"files": out}, "Regel 7 Tage, 4 Wochen, 6 Monate")))
    return 1 if added and added[0] else 0


def backup_aussortieren(cfg, files):
    """Verschiebt alte Sicherungen in „Aussortiert“ im Sicherungsordner. Löscht nichts."""
    d = Path(cfg["app"].get("backup_dir") or "")
    if not d.is_dir():
        raise c.Conflict("Sicherungsordner nicht erreichbar.")
    _, allowed = backup_rotation(cfg)
    tgt = d / "Aussortiert"
    tgt.mkdir(exist_ok=True)
    n = 0
    for nm in files:
        if nm not in allowed or "/" in nm or "\\" in nm:
            continue                                    # nur, was die Regel gerade vorschlägt
        src, dst = d / nm, tgt / nm
        if src.is_file() and not dst.exists():
            src.rename(dst)
            n += 1
    log_protocol("Cockpit: %d alte Sicherungen nach %s verschoben (nichts gelöscht)" % (n, tgt))
    akt_log("%d alte Sicherungen aussortiert" % n)
    return n


# ---------------------------------------------------------------- Öffnen mit Cockpit oder Obsidian, Notiz lesen und bearbeiten
def obsidian_installed():
    return bool(einrichtung.find_vaults())


def open_with(cfg):
    v = cfg["app"].get("open_with")
    return v if v in ("obsidian", "cockpit") else ("obsidian" if obsidian_installed() else "cockpit")


def _note_path(vault, rel):
    rel = str(rel or "").strip()
    if not (rel and c.inside(vault, vault / rel) and (vault / rel).is_file()):      # Ordner im Papierkorb heißen wie die Aufgabe, auch mit „#“
        rel = re.sub(r"[#|^].*$", "", rel).strip()
    if "/" in rel and c.inside(vault, vault / rel) and not (vault / rel).exists():
        if (vault / (rel + ".md")).is_file():        # Wikilink mit Pfad, wie üblich ohne „.md“
            rel += ".md"
        elif not re.search(r"\.\w{2,6}$", rel):       # verschoben: am Namen wiederfinden
            rel = rel.rstrip("/").rsplit("/", 1)[-1]
    if rel and "/" not in rel and not (vault / rel).is_file():          # Wikilink: [[Name]] im ganzen Vault suchen
        name = rel if rel.lower().endswith((".md", ".pdf", ".docx", ".pptx", ".xlsx", ".png", ".jpg", ".canvas")) else rel + ".md"
        hit = next((p for p in _walk_files(vault) if p.name.lower() == name.lower() and ".obsidian" not in p.parts), None)
        if hit:
            rel = hit.relative_to(vault).as_posix()
    f = (vault / rel).resolve()
    try:
        f.relative_to(vault.resolve())
    except ValueError:
        raise c.Conflict("Diese Datei liegt nicht im Vault.")
    if not f.is_file():
        raise c.Conflict("Datei nicht gefunden: " + rel)
    return f


def note_read(vault, rel):
    f = _note_path(vault, rel)
    if f.suffix.lower() not in (".md", ".txt", ".canvas", ".base"):
        os_open(f)                          # PDF, Word, PowerPoint … mit dem passenden Programm
        return {"external": True, "name": f.name}
    raw = f.read_bytes()
    txt = raw.decode("utf-8-sig", errors="replace").replace("\r\n", "\n")
    rel = f.relative_to(vault.resolve()).as_posix()
    return {"text": txt, "mtime": f.stat().st_mtime, "name": f.stem, "rel": rel, "guard": filing.guard(rel)}


def background_set(data):
    """Eigenes Hintergrundbild ablegen oder entfernen. Das alte kommt in den Sicherungsordner, gelöscht wird nichts."""
    f = DATA_DIR / "background.jpg"
    try:
        raw = appearance.picture_bytes(data) if data else None
    except ValueError as ex:
        raise c.Conflict(str(ex))
    if f.exists():
        f.replace(_backup_name("background-", ".jpg"))
    if raw:
        f.write_bytes(raw)
    save_cfg_patch({"glass_background": "own" if raw else APP_DEFAULTS["glass_background"]})
    ui_refresh_soon()
    return {"picture": appearance.picture_state(DATA_DIR / "background.jpg")}


def firmenlogo_stand():
    """Änderungszeit des Logos als Kennung für die Bildadresse, 0 ohne Logo."""
    f = DATA_DIR / "firmenlogo.png"
    return f.stat().st_mtime_ns // 1_000_000 if f.exists() else 0


def firmenlogo_set(data):
    """Firmenlogo ablegen oder entfernen. Erst prüfen, dann das alte beiseitelegen; gelöscht wird nichts."""
    f, raw = DATA_DIR / "firmenlogo.png", None
    if data:
        raw = org_logos.png_bytes(data)
    if f.exists():
        f.replace(_backup_name("firmenlogo-", ".png"))
    if raw:
        f.write_bytes(raw)
    ui_refresh_soon()
    return {"logo": firmenlogo_stand()}


# ======================================================================= Logos von Kunden und Organisationen (ab 2.26.0, org_logos.py)
def org_logo_names(vault):
    """{Name oder weitere Schreibweise: [Nummer, Kennung, Breite durch Höhe]} für die Oberfläche. Ohne Logos bleibt die Datenbank zu."""
    L = org_logos.stamps(vault) if workplace.kern_on(vault) else {}
    if not L:
        return {}

    def read(k):
        out = {}
        for o in k.rows("organisation"):
            if o["id"] in L:
                for n in k.aliases(o["id"]):
                    out.setdefault(n, [o["id"]] + L[o["id"]])
        out.update({o["name"]: [o["id"]] + L[o["id"]] for o in k.rows("organisation") if o["id"] in L})
        return out
    return workplace.kern_read(vault, read)


def org_logo_act(cfg, req):
    """Fenster „Logos“: list zeigt, was fehlt, find sucht auf einer Website, save legt ein bestätigtes Logo ab, remove nimmt es weg."""
    vault, op = Path(cfg["vault_path"]), str(req.get("op") or "")
    if not workplace.kern_on(vault):
        raise c.Conflict("Keine Datenbank in diesem Arbeitsbereich")
    if op == "find":
        return org_logos.find(str(req.get("website") or ""))
    orgs = {o["id"]: o for o in workplace.kern_read(vault, lambda k: k.rows("organisation"))}
    if op == "list":
        guess = {v["daten"].get("id"): v["daten"].get("wert") for v in state_get().get("vorschlaege") or []
                 if v.get("art") == "angabe" and v.get("status") == "offen" and v["daten"].get("feld") == "website"}
        have, name = org_logos.stamps(vault), str(req.get("name") or "")
        if name:
            one = workplace.kern_read(vault, lambda k: k.find(name, "organisation")[1])
            orgs = {one["id"]: orgs[one["id"]]} if one and one["id"] in orgs else {}
            if not orgs:
                raise c.Conflict("„%s“ steht nicht als Organisation in deinen Kontakten." % name)
        return {"rows": [{"id": i, "name": o["name"], "website": o["website"], "guess": "" if o["website"] else guess.get(i) or "", "logo": have.get(i)}
                         for i, o in orgs.items() if name or i not in have],
                "waiting": sorted(set(orgs) & (_stamm_wartend() | _stamm["lauf"]))}
    oid = str(req.get("id") or "")
    if op not in ("save", "remove") or oid not in orgs:
        raise c.Conflict("Ungültige Angabe")
    f, raw = org_logos.path(vault, oid), org_logos.png_bytes(req.get("data")) if op == "save" else None
    out = {"ok": True}
    if f.exists():
        out["trash"] = workplace.trash_move(vault, cfg, f.relative_to(vault).as_posix(), "Logo: " + orgs[oid]["name"])["trash"]
    if raw:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(raw)
        site = str(req.get("website") or "").strip()
        if org_logos.address(site) and not orgs[oid]["website"]:
            workplace.wp_org_save(vault, cfg, orgs[oid]["name"], {"website": site, "vorher": {"website": ""}}, False)
    ui_refresh_soon()
    return dict(out, names=org_logo_names(vault))


def _backup_name(prefix, ext):
    """Freier Name in DATA_DIR/backup: zwei Änderungen in derselben Sekunde überschreiben sich nicht."""
    d = DATA_DIR / "backup"
    d.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    p, n = d / (prefix + stamp + ext), 2
    while p.exists():
        p, n = d / ("%s%s-%d%s" % (prefix, stamp, n, ext)), n + 1
    return p


def file_guard(vault, f, sure):
    """Eine geschützte Datei (filing.guard) ändert die Oberfläche nur mit ausdrücklicher Zustimmung. Die KI und work/place selbst schreiben auf anderen Wegen."""
    why = filing.guard(f.resolve().relative_to(vault.resolve()).as_posix())
    if why and sure is not True:
        raise c.Conflict("Geschützte Datei, nichts gespeichert. %s Zum Ändern in der Datei auf „Bearbeiten“ klicken und zustimmen." % why)


def file_stays(vault, rel):
    """Warum eine einzelne Datei Namen und Ort behält, sonst leer."""
    why = file_hold(vault, rel)
    return why or ("Geschützte Datei, Name und Ort bleiben. " + filing.guard(rel) if filing.guard(rel) else "")


def note_save(vault, cfg, rel, text, mtime, sure=False):
    """sure: Der Nutzer hat der Änderung einer geschützten Datei zugestimmt."""
    f = _note_path(vault, rel)
    file_guard(vault, f, sure)
    if not isinstance(text, str):
        raise c.Conflict("Text fehlt")
    if f.suffix.lower() != ".md":
        raise c.Conflict("Nur Notizen (.md) lassen sich in work/place bearbeiten")
    try:
        mtime = float(mtime or 0)
    except (TypeError, ValueError):
        raise c.Conflict("Bitte die Notiz neu laden")
    mine, saved = str(text).replace("\r\n", "\n").split("\n"), []

    def current():
        """Der Text aus dem Editor mit den Nummern, die work/place inzwischen selbst in die Notiz geschrieben hat. Jede fremde Änderung ist ein Konflikt."""
        lines = note_steps.carry(f.resolve(), mtime, f.stat().st_mtime, mine)
        if lines is None:
            raise c.Conflict("Die Notiz wurde inzwischen geändert (z. B. von der KI oder auf einem anderen Gerät). Bitte neu laden und dann noch einmal ändern.")
        return lines
    current()

    def put(lines):
        saved[:] = current()     # noch einmal unter der Schreibsperre: zwei gleichzeitige Speicherungen dürfen sich nicht still überschreiben
        return list(saved)

    def done(r):
        """Stand für das nächste Speichern. Kamen Nummern dazu, kennt der Editor sie nicht: Er bekommt einen eigenen Stand, von dem aus sie wieder ergänzt werden."""
        now = f.stat().st_mtime
        if saved == mine:
            return dict(r, mtime=now)
        note_steps.remember(f.resolve(), now + 1e9, mine, saved, now)
        return dict(r, mtime=now + 1e9)
    cur = K.read_text(f) or ""
    if K.MARK in cur.split("\n---", 1)[0] and workplace.kern_on(vault):
        # Spiegel-Datei: nur der Notiztext unter dem Hinweis darf sich ändern (er wird in die Datenbank übernommen)
        cut_old, cut_new = cur.find(K.HINT), str(text).replace("\r\n", "\n").find(K.HINT)
        if cut_old < 0 or cut_new < 0 or cur[:cut_old].replace("\r\n", "\n") != str(text).replace("\r\n", "\n")[:cut_new]:
            raise c.Conflict("Diese Datei erzeugt work/place aus der Datenbank. Name, Organisation, Funktion und die anderen Felder "
                             "bitte unter Kontakte ändern (Bearbeiten). Hier lässt sich nur der Notiztext unter dem Hinweis ändern.")
        r = quellen._edit(vault, cfg, f.relative_to(vault.resolve()).as_posix(), "Notiz bearbeitet: " + f.stem,
                          put, trash=False)
        workplace.kern_sync(vault, cfg)
        ui_refresh_soon()
        return done(r)
    r = quellen._edit(vault, cfg, f.relative_to(vault.resolve()).as_posix(), "Notiz bearbeitet: " + f.stem,
                      put)
    ui_refresh_soon()
    return done(r)


# ---------------------------------------------------------------- Analyse (Radar, Wissensnetz): im Hintergrund rechnen
_an = {"running": False, "error": "", "data": None, "at": 0}


def analyse_get(cfg, force=False):
    def run():
        try:
            ui_fresh(60)            # erst der neue Stand der Notizen und Namen, dann die Auswertung
            landmarks_rules()
            _an["data"] = analyse.build(Path(cfg["vault_path"]), cfg, want)
            _an["want"] = want
            _an["error"] = ""
        except Exception as ex:
            traceback.print_exc()
            _an["error"] = str(ex)
        _an["running"], _an["at"] = False, time.time()
    want = _ui.get("want", 0)       # zählt mit jeder Änderung hoch, auch bei Änderungen nur in der Datenbank
    stale = force or _an["data"] is None or time.time() - _an["at"] > 600 or _an.get("want") != want
    if stale and not _an["running"]:
        _an["running"] = True
        threading.Thread(target=run, daemon=True).start()
    if _an["data"] is None:
        return {"loading": True, "error": _an["error"]}
    return dict(_an["data"], age=round(time.time() - _an["data"]["begun"], 3), loading=False, refreshing=_an["running"], stand=_an.get("want", 0))



# ---------------------------------------------------------------- Radar: kleine Änderungen per Klick (Rolle, Region, Aufgabe), LinkedIn-Abgleich
# ---------------------------------------------------------------- Radar: Analyse auf Zuruf (App zählt, KI wählt das Bild)
_rq = {"q": ""}
RADAR_PROMPT = """Du bist das Radar von Workplace. Beantworte eine Frage zu Kunden, Projekten, Menschen, Markt und Themen.
Die App hat die Zahlen schon gezählt (JSON unten). Rechne nur mit diesen Zahlen. Du darfst Notizen im Ordner lesen, um Namen
oder Zusammenhänge zu prüfen, aber du änderst und schreibst NICHTS. Erfinde keine Zahlen, Namen oder Quellen.

Frage: {q}
{vor}
Wähle das Bild, das die Frage am klarsten beantwortet:
- "radar": Vergleich weniger Einträge über 3 bis 8 Merkmale. Die Merkmale wählst du passend zur Frage. Werte 0 bis 1.
- "matrix": zwei Größen gegeneinander (x und y 0 bis 1), z. B. Bedeutung gegen Nähe.
- "balken": Rangfolge oder Mengen.
- "karte": Verteilung nach Bundesland.
- "zeitlinie": Abfolge nach Datum.
- "netz": wer mit wem verbunden ist.
- "heatmap": Einträge mal Merkmale als Raster (Werte 0 bis 1).
- "tabelle": wenn kein Bild hilft.

Antworte NUR mit einem Block in genau dieser Form, ohne Text davor oder danach:
<<<RADAR
{{"titel": "kurz, sachlich", "antwort": "2 bis 3 sachliche Sätze, die die Frage beantworten",
 "bild": {{"art": "radar|matrix|balken|karte|zeitlinie|netz|heatmap|tabelle",
   "achsen": ["nur radar: Merkmal 1", "..."], "reihen": [{{"name": "...", "ampel": "r|y|g|b", "werte": [0.8, 0.3]}}],
   "x_achse": "nur matrix", "y_achse": "nur matrix", "punkte": [{{"name": "...", "x": 0.5, "y": 0.5, "ampel": "r|y|g|b", "land": "nur karte: Bundesland", "wert": 3}}],
   "balken": [{{"name": "...", "wert": 3, "ampel": "r|y|g|b", "notiz": "kurz"}}],
   "ereignisse": [{{"datum": "JJJJ-MM-TT", "titel": "...", "ampel": "r|y|g|b"}}],
   "knoten": [{{"name": "...", "gruppe": "kunde|person|projekt|thema"}}], "kanten": [["Name A", "Name B"]],
   "zeilen": ["nur heatmap/tabelle"], "spalten": ["..."], "werte": [[0.1, 0.9]]}},
 "bloecke": [{{"ampel": "r|y|g", "titel": "kurze Aussage", "text": "ein bis zwei Sätze mit Zahlen", "quellen": "worauf es beruht, z. B. 3 News, Datenbank"}}],
 "folgefragen": ["drei kurze Anschlussfragen"]}}
RADAR>>>
Nur die Felder der gewählten Bildart füllen. Höchstens 4 Blöcke, Rot = handeln, Gelb = im Blick behalten, Grün = läuft gut.
Höchstens 5 Reihen im Radar, 15 Balken, 20 Punkte. Sachlich und neutral formulieren.

Zahlen der App (JSON):
{facts}
"""


def radar_frage(cfg, req):
    q = re.sub(r"\s+", " ", str(req.get("q") or "")).strip()[:500]
    if not q:
        raise c.Conflict("Bitte eine Frage stellen.")
    j = c.JOBS.get("radar-frage")
    if j and j["status"] == "running":
        raise c.Conflict("Das Radar wertet gerade noch die letzte Frage aus.")
    vor = ""
    if req.get("vorher"):
        vor = "Vorherige Frage und Antwort (Anschlussfrage): " + str(req.get("vorher"))[:800] + "\n"
    facts = json.dumps(req.get("facts") or {}, ensure_ascii=False)[:60000]
    prompt = RADAR_PROMPT.format(q=q, vor=vor, facts=facts)
    _rq["q"] = q
    c.start_claude_job(Path(cfg["vault_path"]), "radar-frage", "Radar: " + q[:60], prompt,
                       extra_args=("--disallowedTools", "Write,Edit,MultiEdit,NotebookEdit,Bash"))
    akt_log("Radar-Frage an die KI: " + q[:80], "info", "werk")
    return {"ok": True, "q": q}


def radar_frage_status():
    j = c.JOBS.get("radar-frage")
    if not j:
        return {"status": "none"}
    out = {"status": j["status"], "q": _rq.get("q", ""), "started": j.get("started")}
    if j["status"] == "done":
        txt = Path(j["log"]).read_text(encoding="utf-8", errors="ignore")
        m = re.findall(r"<<<RADAR\s*(\{.*?\})\s*RADAR>>>", txt, re.S)
        try:
            out["spec"] = json.loads(m[-1])
        except (IndexError, ValueError):
            out["status"], out["message"] = "failed", "Die KI hat keine auswertbare Antwort geliefert. Bitte die Frage anders stellen."
    elif j["status"] == "failed":
        out["message"] = j.get("message") or "Die Auswertung ist fehlgeschlagen."
    return out


def _an_stale():
    """Nach einer Änderung aus dem Radar: nächste Auswertung neu rechnen (Rollen stehen nicht in den Dateien)."""
    with analyse._lock:
        analyse._cache["key"] = None
    _an["at"] = 0


def radar_rolle(cfg, req):
    vault = Path(cfg["vault_path"])
    if not workplace.kern_on(vault):
        raise c.Conflict("Keine Datenbank in diesem Arbeitsbereich")
    rolle = str(req.get("rolle") or "").strip()
    if len(rolle) > 60:
        raise c.Conflict("Rolle zu lang")
    r = workplace.kern_write(vault, cfg, lambda k: {"ok": True, "id": k.rolle(str(req.get("project") or ""), str(req.get("person") or ""), rolle)})
    _an_stale()
    ui_refresh_soon()
    return r


def radar_region(cfg, req):
    vault = Path(cfg["vault_path"])
    if not workplace.kern_on(vault):
        raise c.Conflict("Keine Datenbank in diesem Arbeitsbereich")
    items = [x for x in (req.get("items") or []) if isinstance(x, dict)][:300]

    def act(k):
        n = 0
        for x in items:
            reg = re.sub(r"\s+", " ", str(x.get("region") or "")).strip()[:60]
            _, hit = k.find(str(x.get("org") or ""), "organisation")
            if hit and reg:
                k.save("organisation", {"region": reg}, hit["id"], "Region aus dem Radar")
                n += 1
        return {"ok": True, "n": n}
    r = workplace.kern_write(vault, cfg, act)
    _an_stale()
    ui_refresh_soon()      # sonst zeigt die Landkarte noch einmal den Stand davor
    return r


def li_redirect(cfg):
    return "http://localhost:%d/api/v2/social/linkedin/callback" % int(cfg["port"])


def social_route(cfg, op, req):
    """Social Media: Kanäle verbinden, posten (nur auf ausdrücklichen Klick), eigene Zahlen lesen."""
    try:
        if op == "status":
            return {"kanaele": social.status(DATA_DIR), "redirect": li_redirect(cfg)}
        if op == "einrichten":
            r = social.einrichten(DATA_DIR, str(req.get("typ") or ""), req.get("felder") or {})
            log_protocol("Social Media: %s eingerichtet" % req.get("typ"))
            return {"kanaele": r}
        if op == "trennen":
            r = social.trennen(DATA_DIR, str(req.get("typ") or ""), str(req.get("teil") or ""))
            log_protocol("Social Media: %s getrennt" % req.get("typ"))
            return {"kanaele": r}
        if op == "linkedin":
            url = social.li_start(DATA_DIR, li_redirect(cfg), dma=bool(req.get("dma")))
            open_url(url)
            return {"url": url}
        if op == "posten":
            kan = [k for k in (req.get("kanaele") or []) if k in social.verbunden(DATA_DIR)]
            if not kan:
                raise social.Fehler("Kein verbundener Kanal ausgewählt.")
            vault_ = Path(cfg["vault_path"])
            bl = []
            for b in (req.get("bilder") or [])[:social.MAX_BILDER]:
                if isinstance(b, dict):
                    bl.append((_bt_bild_ok(vault_, str(b.get("rel") or "")).read_bytes(), str(b.get("alt") or "")))
            res = social.posten(DATA_DIR, req.get("text"), kan, bilder=bl)
            okn = [r["typ"] for r in res if r.get("ok")]
            log_protocol("Social Media: Beitrag%s gepostet auf %s%s" % (" mit %d Bild%s" % (len(bl), "ern" if len(bl) > 1 else "") if bl else "", ", ".join(okn) or "keinem Kanal", "; Fehler: " + "; ".join(r["fehler"] for r in res if not r.get("ok")) if len(okn) < len(res) else ""))
            if okn and req.get("id"):
                try:
                    beitraege_set(cfg, {"id": req["id"], "status": "gepostet"})
                except c.Conflict:
                    pass
            try:                                     # Zahlen beim nächsten Blick neu lesen, alte bleiben als Rückfall
                zp = DATA_DIR / "social-zahlen.json"
                zj = json.loads(zp.read_text(encoding="utf-8"))
                zj["at"] = 0
                zp.write_text(json.dumps(zj, ensure_ascii=False), encoding="utf-8")
            except (OSError, ValueError):
                pass
            return {"ergebnis": res}
        if op == "zahlen":
            ib = Path(cfg["vault_path"]) / c.PATHS.get("inbox", "02 Inbox")
            return social.zahlen(DATA_DIR, fresh=bool(req.get("neu")), li_dir=cfg["app"].get("linkedin_dir") or "", inbox_dir=str(ib))
    except social.Fehler as e:
        raise c.Conflict(str(e))
    raise c.Conflict("Unbekannte Aktion")


KUNDE_STATUS = {"aktiv": "Aktiv", "nebenprojekt": "Nebenprojekt", "ruht": "Ruht", "ehemalig": "Ehemalig"}


def radar_task(cfg, req):
    vault = Path(cfg["vault_path"])
    text, proj = str(req.get("text") or "").strip(), str(req.get("project") or "").strip()
    rel, where = "", ""
    if proj:
        try:
            rel, where = workplace.project(proj)["path"], proj
        except c.Conflict:
            rel = ""
    if not rel:
        rel, where = daily_today()["path"], "der heutigen Daily Note"
    r = workplace.task_add(vault, cfg, rel, text)
    ui_refresh_soon()
    return dict(r if isinstance(r, dict) else {}, ok=True, where=where)


def hint_get(cfg):
    """Tageshinweis „Daran hast du noch nicht gedacht“ (hinweis.py). Bleibt den Tag über gleich."""
    data = ui_get()
    today = dt.date.today()
    st = state_get()
    h = st.get("hint") or {}
    if not data:                    # Vault noch nicht gelesen: nichts festlegen, was den ganzen Tag gilt
        return {"hint": h if h.get("date") == today.isoformat() else {"date": today.isoformat(), "none": True, "wartet": True}}
    if h.get("date") == today.isoformat() and h.get("done"):
        return {"hint": h}
    alt = h if h.get("date") == today.isoformat() and h.get("v") == hinweis.V and not h.get("none") else None
    try:
        try:
            bk = dict(backup_info(cfg), dir=cfg["app"].get("backup_dir") or "") if not alt or alt.get("art") == "Sicherung" else None
        except Exception:
            bk = None
        cands = hinweis.kandidaten(data, today, bk)
        if hinweis.FEHLER:
            print("Tageshinweis, Regel mit Fehler:", "; ".join(hinweis.FEHLER))
            if alt:
                return {"hint": alt}
        neu_ = hinweis.auffrischen(alt, cands) if alt else None
        if neu_ == alt and alt:
            return {"hint": alt}
        h = neu_ or dict(hinweis.pick(cands, dict(st, hint={}), today), v=hinweis.V)
    except Exception as e:  # ein Fehler in einer Regel darf die Heute-Seite nicht leer lassen
        print("Tageshinweis:", e); traceback.print_exc()
        return {"hint": {"date": today.isoformat(), "none": True, "err": "%s: %s" % (type(e).__name__, e)}}

    if h == st.get("hint"):         # weiter kein Hinweis: nichts zu speichern
        return {"hint": h}

    def put(x):
        x["hint"] = h
        if not h.get("none"):
            x["hint_hist"] = ([{"date": h["date"], "k": h["k"], "art": h.get("art", "")}] + [y for y in x.get("hint_hist") or [] if y.get("date") != h["date"]])[:30]
    state_update(put)
    if not h.get("none") and not neu_:
        akt_log("Tageshinweis ausgewählt: " + h.get("t", ""), "info", "page:heute")
    return {"hint": h}


def tageshinweis_set(req):
    k, mode = str(req.get("k") or ""), str(req.get("mode") or "")
    if mode not in ("ok", "later", "task") or not k:
        raise c.Conflict("Ungültige Angabe")
    today = dt.date.today()

    def put(x):
        if mode == "ok":
            x["hint_ok"] = sorted(set(x.get("hint_ok") or []) | {k})
        elif mode == "later":
            lt = x.get("hint_later") or {}
            lt[k] = (today + dt.timedelta(days=7)).isoformat()
            x["hint_later"] = lt
            art = (x.get("hint") or {}).get("art") if (x.get("hint") or {}).get("k") == k else ""
            if art:      # zweimal „Später“ für dieselbe Art in 30 Tagen: fragen, ob Workplace sich das merken soll
                cut = (today - dt.timedelta(days=30)).isoformat()
                L = [y for y in x.get("hint_later_log") or [] if y.get("date", "") >= cut] + [{"art": art, "date": today.isoformat()}]
                x["hint_later_log"] = L[-40:]
                if sum(1 for y in L if y["art"] == art) >= 2 and art not in (x.get("hint_mute") or []):
                    regel = "Tageshinweise der Art „%s“ nur noch zeigen, wenn nichts anderes ansteht" % art
                    vorschlag.add(x, "regel", "hint-art:" + art, "Soll ich mir merken: Hinweise „%s“ seltener?" % art,
                                  "Du hast solche Hinweise zweimal auf später gelegt.", {"regel": regel, "mute": art}, "deine Entscheidungen")
        else:
            x["hint_ok"] = sorted(set(x.get("hint_ok") or []) | {k})   # Aufgabe angelegt: Hinweis hat seinen Zweck erfüllt
        h = x.get("hint") or {}
        if hinweis._stamm(h.get("k")) == hinweis._stamm(k):     # „inbox:3“ kann inzwischen „inbox:2“ heißen
            h["done"] = mode
            if mode == "task" and re.fullmatch(r"[\w-]{3,60}", str(req.get("tid") or "")):
                h["tid"] = str(req["tid"])      # nur der Verweis: Text und Stand der Aufgabe stehen in der Aufgabe selbst
            x["hint"] = h
    st = state_update(put)
    return {"hint": st.get("hint") or {}}


def _li_norm(s):
    return re.sub(r"[^a-z0-9äöüß]+", " ", re.sub(r"\s*\(.*?\)", "", str(s or "").lower())).strip()


def radar_linkedin(cfg, req):
    """Connections.csv aus dem LinkedIn-Datenexport lesen und mit der Datenbank abgleichen. Nichts wird gespeichert außer dem Ordner."""
    import csv as _csv
    d = str(req.get("dir") or cfg["app"].get("linkedin_dir") or "").strip()
    if not d:
        return {"ok": False}
    base = Path(d)
    if not base.is_dir():
        return {"ok": False, "error": "Ordner nicht gefunden: " + d}
    files = sorted(base.glob("Connections.csv")) or sorted(base.glob("*/Connections.csv")) or sorted(base.glob("*/*/Connections.csv"))
    if not files:
        return {"ok": False, "error": "In diesem Ordner liegt keine Connections.csv. Wähle den entpackten LinkedIn-Export."}
    if req.get("dir") and d != cfg["app"].get("linkedin_dir"):
        save_cfg_patch({"linkedin_dir": d})
    lines = files[0].read_text(encoding="utf-8-sig", errors="replace").splitlines()
    start = next((i for i, l in enumerate(lines) if l.lower().startswith("first name")), 0)
    rows = list(_csv.DictReader(lines[start:]))
    vault = Path(cfg["vault_path"])
    orgs, people = [], set()
    if workplace.kern_on(vault):
        def rd(k):
            return ([(o["name"], o["kurz"] or "") for o in k.rows("organisation") if o["art"] != "intern"],
                    {_li_norm(p["name"]) for p in k.rows("person")})
        orgs, people = workplace.kern_read(vault, rd)
    keys = []
    for name, kurz in orgs:
        for v in {_li_norm(name), _li_norm(kurz)}:
            if len(v) >= 4:
                keys.append((v, name))
    matched, missing = [], []
    for r in rows:
        nm = re.sub(r"\s+", " ", "%s %s" % (r.get("First Name") or "", r.get("Last Name") or "")).strip()
        if not nm:
            continue
        comp = _li_norm(r.get("Company"))
        if _li_norm(nm) in people:
            matched.append(nm)
            continue
        if len(comp) < 4:
            continue
        org = next((o for v, o in keys if v == comp or (len(v) >= 6 and (v in comp or comp in v))), None)
        if org:
            missing.append({"name": nm, "org": org, "pos": str(r.get("Position") or "")[:80]})
    age = max(0, int((time.time() - files[0].stat().st_mtime) // 86400))     # Radar › Social Media erinnert nach 30 Tagen an einen neuen Export
    return {"ok": True, "n": len(rows), "file": files[0].name, "matched": sorted(set(matched)), "missing": missing[:200], "age": age}


# ---------------------------------------------------------------- Vorschläge: Workplace bereitet vor, du bestätigst
def vs_list(art=""):
    L = [v for v in state_get().get("vorschlaege") or [] if v.get("status") == "offen" and (not art or v["art"] == art)]
    return {"items": L, "arten": sorted({v["art"] for v in L})}


def _li_rows(cfg):
    import csv as _csv
    d = str(cfg["app"].get("linkedin_dir") or "").strip()
    if not d or not Path(d).is_dir():
        return []
    base = Path(d)
    files = sorted(base.glob("Connections.csv")) or sorted(base.glob("*/Connections.csv")) or sorted(base.glob("*/*/Connections.csv"))
    if not files:
        return []
    lines = files[0].read_text(encoding="utf-8-sig", errors="replace").splitlines()
    start = next((i for i, l in enumerate(lines) if l.lower().startswith("first name")), 0)
    return list(_csv.DictReader(lines[start:]))


def vs_linkedin(cfg):
    """Personen ohne Funktion/Organisation aus dem LinkedIn-Export ergänzen (als Vorschläge, nichts wird gespeichert)."""
    vault = Path(cfg["vault_path"])
    rows = _li_rows(cfg)
    if not rows or not workplace.kern_on(vault):
        return 0

    def rd(k):
        org = {o["id"]: o["name"] for o in k.rows("organisation")}
        return ([{"name": p["name"], "funktion": p["funktion"] or "", "org": org.get(p["organisation_id"], "")} for p in k.rows("person")],
                [o for o in org.values()])
    people, orgs = workplace.kern_read(vault, rd)
    n = 0

    def put(st):
        nonlocal n
        for d in vorschlag.linkedin_vorschlaege(people, orgs, rows):
            parts = []
            if d["funktion"]:
                parts.append("Funktion: " + d["funktion"])
            if d["org"]:
                parts.append("Organisation: " + d["org"])
            if vorschlag.add(st, "kontakt", d["person"], d["person"], "; ".join(parts), d,
                             "LinkedIn-Export" + (" (Firma laut LinkedIn: %s)" % d["firma"] if d["firma"] and not d["org"] else "")):
                n += 1
    state_update(put)
    return n


_reg = {"last": 0.0}


def vs_regionen(cfg, web=True):
    """Organisationen ohne Region: erst im Namen erkennen, dann OpenStreetMap (Kommunen), zuletzt Websuche mit Claude.
    Läuft im Hintergrund und zeigt sich in der Statuszentrale."""
    vault = Path(cfg["vault_path"])
    if not workplace.kern_on(vault) or "regionen" in _bg:
        return {"ok": True, "running": True}
    orgs = workplace.kern_read(vault, lambda k: [{"name": o["name"], "ort": o["ort"] or "", "art": o["art"]}
                                                 for o in k.rows("organisation") if not (o["region"] or "").strip() and o["art"] != "intern"])
    st0 = state_get()
    known = {v["key"] for v in st0.get("vorschlaege") or [] if v["art"] == "region"}
    cut = (dt.date.today() - dt.timedelta(days=14)).isoformat()
    tried = {k for k, d in (st0.get("region_tried") or {}).items() if d >= cut}     # erfolglos gesucht: 14 Tage Ruhe
    todo = [o for o in orgs if o["name"] not in known and (web is False or o["name"] not in tried)]
    if not todo:
        return {"ok": True, "n": 0}
    bg_start("regionen", "Bundesländer nachschlagen (%d Organisationen)" % len(todo))

    def run():
        found, rest = [], []
        try:
            for o in todo:
                land = vorschlag.land_im_text(o["name"] + " " + o["ort"])
                if land:
                    found.append((o["name"], {"org": o["name"], "land": land, "ort": o["ort"]}, "steht im Namen oder Ort"))
                    continue
                hit = None
                if vorschlag.KOMMUNE.search(o["name"]):
                    try:
                        _reg["last"] = vorschlag.wait_polite(_reg["last"])
                        hit = vorschlag.nominatim(o["name"])
                    except Exception as ex:
                        print("Nominatim:", ex)
                if hit:
                    found.append((o["name"], {"org": o["name"], "land": hit["land"], "ort": hit["ort"]}, "OpenStreetMap"))
                else:
                    rest.append(o)

            # eindeutig (Bundesland steht im Namen, oder OpenStreetMap findet genau den Ort aus dem Namen): direkt eintragen
            sure = [f for f in found if f[2] == "steht im Namen oder Ort" or
                    (f[2] == "OpenStreetMap" and f[1].get("ort") and vorschlag._norm(f[1]["ort"]) in vorschlag._norm(f[0]))]
            direct = stamm_fill(cfg, [{"org": key, "land": d["land"], "ort": d.get("ort", ""), "beleg": q} for key, d, q in sure], []) if sure else 0
            found = [f for f in found if f not in sure]

            def put(st):
                for key, d, q in found:
                    vorschlag.add(st, "region", key, key, "%s%s" % (d["land"], (", " + d["ort"]) if d.get("ort") else ""), d, q)
            state_update(put)
            web_ok = bool(rest and web and _claude["status"] in ("ok", "unbekannt") and c.find_claude())
            if web_ok:
                enqueue("regionen", {"orgs": rest[:40]})
                today = dt.date.today().isoformat()

                def mark(st):
                    T = {k: d for k, d in (st.get("region_tried") or {}).items() if d >= cut}
                    T.update({o["name"]: today for o in rest[:40]})
                    st["region_tried"] = T
                state_update(mark)
            extra = (", %d sucht die KI im Internet" % len(rest[:40])) if web_ok else \
                    (", %d noch offen (dafür braucht es die KI)" % len(rest)) if rest and web else ""
            bg_end("regionen", "Bundesländer deiner Organisationen: %d eingetragen, %d zum Bestätigen%s" % (direct, len(found), extra), "info", "vs:region")
        except Exception as ex:
            traceback.print_exc()
            bg_end("regionen", "Bundesländer nachschlagen: nicht geklappt (%s)" % str(ex)[:80], "fehler")
    threading.Thread(target=run, daemon=True).start()
    return {"ok": True, "running": True, "n": len(todo)}


def _web_mark(st, key, felder, beleg):
    W = st.setdefault("web_filled", {})
    e = W.setdefault(key, {})
    for f in felder:
        e[f] = beleg or "Internet"
    if len(W) > 800:
        for k in list(W)[:len(W) - 800]:
            W.pop(k, None)


def stamm_fill(cfg, orgs, people, quelle="aus dem Internet"):
    """Füllt NUR leere Felder. orgs: [{org, ort, adresse, website, telefon, email, land, beleg}], people: [{person, funktion, beleg}].
    Gibt die Zahl der geänderten Datensätze. Jede Änderung steht im Datenbank-Protokoll und lässt sich dort zurücknehmen."""
    vault = Path(cfg["vault_path"])
    marks = []

    def act(k):
        n = 0
        for d in orgs:
            _, hit = k.find(d["org"], "organisation")
            if not hit:
                continue
            ch = {f: d[f] for f in vorschlag.ORG_FELDER if d.get(f) and not str(hit.get(f) or "").strip()}
            if d.get("land") and not str(hit.get("region") or "").strip():
                ch["region"] = d["land"]
            if ch:
                k.save("organisation", ch, hit["id"], "Ergänzt %s (%s)" % (quelle, (d.get("beleg") or "")[:120]))
                marks.append(("org:" + hit["id"], list(ch), d.get("beleg", "")))
                n += 1
        for d in people:
            _, hit = k.find(d["person"], "person")
            if not hit:
                continue
            ch = {}
            if d.get("funktion") and not str(hit.get("funktion") or "").strip():
                ch["funktion"] = d["funktion"][:120]
            if d.get("org") and not hit.get("organisation_id") and k.find(d["org"], "organisation")[1]:
                ch["organisation"] = d["org"]
            if ch:
                k.save("person", ch, hit["id"], "Ergänzt %s (%s)" % (quelle, (d.get("beleg") or "")[:120]))
                marks.append(("person:" + hit["id"], list(ch), d.get("beleg", "")))
                n += 1
        return n
    n = workplace.kern_write(vault, cfg, act) if (orgs or people) else 0
    if marks:
        state_update(lambda st: [_web_mark(st, *m) for m in marks])
        log_protocol("Workplace: %d Datensätze %s ergänzt (nur leere Felder)" % (n, quelle))
        _an_stale()
        ui_refresh_soon()
    return n or 0


# ---- Kontakte im Internet prüfen (seit 2.0.96): je Angabe ein Vorschlag mit Quelle, gespeichert wird erst nach deinem Ja
_stamm = {"lauf": set()}      # lauf: Kennungen des Pakets, das die KI gerade prüft
STAMM_PAKET = 8                           # so viele Einträge je KI-Auftrag, damit zu jedem gründlich gesucht wird
STAMM_RUHE = 90                           # Tage, bis ein geprüfter Eintrag von selbst wieder drankommt
STAMM_PAUSE = 7                           # Tage, bis der Knopf einen gerade geprüften Eintrag wieder mitnimmt


def _stamm_ids(payload):
    return {x["id"] for k in ("orgs", "people") for x in (payload or {}).get(k) or []}


def _stamm_wartend():
    with _q_lock:
        return set().union(*[_stamm_ids(q["payload"]) for q in _queue if q["kind"] == "stamm"])


GAP_FIELDS = {"person": ("organisation", "funktion", "email"), "organisation": ("art", "kurz", "ort", "tags"), "projekt": ("beteiligte",)}


def gaps_open(typ, view):
    """Leere Felder eines Eintrags auf „Zu ergänzen“. Die Beziehung „Kontakt“ ist nur der Platzhalter und zählt als leer."""
    return [f for f in GAP_FIELDS[typ] if (view.get(f) == "kontakt" if f == "art" else not (view.get(f) if isinstance(view.get(f), list) else str(view.get(f) or "").strip()))]


def gaps_accepted(st, typ, view):
    """Unverändert oder nach dem Speichern bestätigt: {on, fields} mit den Feldern, die leer bleiben dürfen und noch leer sind, sonst None."""
    a = (st.get("gaps_accepted") or {}).get(view["id"]) or {}
    fields = [f for f in gaps_open(typ, view) if f in (a.get("fields") or [])]
    return {"on": a.get("on") or "", "fields": fields} if fields else None


def _stamm_stand(k, accepted=None):
    """Alle Einträge, die sich prüfen lassen, mit heutigem Stand: [(typ, {id, name, stand, umfeld, lücken})].
    accepted: bestätigte Einträge. Sie zählen nur dann als lückenhaft, wenn danach ein weiteres Feld leer wurde."""
    accepted = accepted or {}

    def missing(typ, row, st):
        ok = (accepted.get(row["id"]) or {}).get("fields")
        return len([f for f in gaps_open(typ, dict(row, **st)) if f not in ok and f != "tags"]) if ok else sum(not str(v or "").strip() for v in st.values())
    on = {o["id"]: o for o in k.rows("organisation")}
    umfeld = {}
    for x in k.db.execute("SELECT b.person_id, p.name, p.kunde_id FROM team_member b JOIN projekt p ON p.id = b.projekt_id WHERE p.geloescht IS NULL AND (b.ends_on IS NULL OR b.ends_on >= date('now', 'localtime'))").fetchall():
        kd = on.get(x["kunde_id"])
        umfeld.setdefault(x["person_id"], []).append("Projekt %s%s" % (x["name"], " (%s)" % kd["name"] if kd else ""))
    out = []
    for p in k.rows("person"):
        o = on.get(p["organisation_id"])
        if p["status"] != "aktiv" or (o and o["art"] == "intern"):
            continue
        st = {"organisation": o["name"] if o else "", "funktion": p["funktion"], "email": p["email"]}
        u = list(umfeld.get(p["id"], [])[:3]) + (["Website des Arbeitgebers: " + o["website"]] if o and o["website"] else [])
        out.append(("person", {"id": p["id"], "name": p["name"], "stand": st, "umfeld": "; ".join(u)[:300], "fehlt": missing("person", p, st)}))
    for o in on.values():
        if o["art"] != "intern":
            st = {f: o[f] for f in vorschlag.FELDER["organisation"]}
            out.append(("organisation", {"id": o["id"], "name": o["name"], "stand": st, "fehlt": missing("organisation", o, st)}))
    return out


def stamm_plan(cfg, notes_too=False):
    """Zahlen für den Dialog „KI prüft im Internet“: wie viele Einträge haben Lücken, wie viele gibt es, was läuft."""
    vault = Path(cfg["vault_path"])
    st0 = state_get()
    alle = workplace.kern_read(vault, lambda k: _stamm_stand(k, st0.get("gaps_accepted")))
    warten = _stamm_wartend() | _stamm["lauf"]
    notes = {x["id"] for x in gaps_waiting()} | _gaps["run"]
    cut = (dt.date.today() - dt.timedelta(days=STAMM_PAUSE)).isoformat()
    T = st0.get("stamm_geprueft") or {}
    frei = [x for _, x in alle if x["id"] not in warten and (T.get(x["id"]) or {}).get("am", "") < cut]
    return {"luecken": sum(1 for x in frei if x["fehlt"]), "alle": len(frei), "gesamt": len(alle), "paket": STAMM_PAKET, "pause": STAMM_PAUSE,
            "notes": len(gaps_rows(cfg, cut)) if notes_too else 0, "notes_pack": GAPS_PACK,
            "wartet": len(warten | notes), "ids": sorted(warten | notes), "laeuft": len(_stamm["lauf"] | _gaps["run"]), "an": bool(cfg["app"].get("stamm_web", True)),
            "ki": _claude["status"] in ("ok", "unbekannt") and bool(c.find_claude())}


def vs_stamm(cfg, nur=None, modus="auto"):
    """Kontakte und Organisationen im Internet prüfen lassen (KI mit Websuche).
    nur: Namen oder Kennungen (gerade angelegt oder per Knopf). modus: „auto“ (täglich ein kleines Paket, Lücken zuerst, danach
    lange nicht geprüfte), „luecken“ oder „alle“ (per Knopf). Als geprüft gilt ein Eintrag erst, wenn eine Antwort da ist."""
    vault = Path(cfg["vault_path"])
    if not workplace.kern_on(vault):
        return {"ok": True, "n": 0}
    if modus == "auto" and not cfg["app"].get("stamm_web", True):
        return {"ok": True, "n": 0}
    if _claude["status"] not in ("ok", "unbekannt") or not c.find_claude():
        return {"ok": True, "n": 0, "claude": False}
    st0, heute = state_get(), dt.date.today()
    T = st0.get("stamm_geprueft") or {}
    warten = _stamm_wartend() | _stamm["lauf"]
    L = [(t, x) for t, x in workplace.kern_read(vault, lambda k: _stamm_stand(k, st0.get("gaps_accepted"))) if x["id"] not in warten]
    am = lambda x: (T.get(x["id"]) or {}).get("am", "")
    nur = {str(x) for x in nur or []}
    if nur:
        L = [(t, x) for t, x in L if x["name"] in nur or x["id"] in nur]
    else:
        cut = (heute - dt.timedelta(days=STAMM_RUHE if modus == "auto" else STAMM_PAUSE)).isoformat()
        L = [(t, x) for t, x in L if am(x) < cut and (modus != "luecken" or x["fehlt"])]
        L.sort(key=lambda z: (not z[1]["fehlt"], am(z[1]), z[0] != "person"))
        if modus == "auto":
            L = L[:STAMM_PAKET]
    for i in range(0, len(L), STAMM_PAKET):
        teil = L[i:i + STAMM_PAKET]
        enqueue("stamm", {"orgs": [x for t, x in teil if t == "organisation"], "people": [x for t, x in teil if t == "person"]})
    if L:
        akt_log("Die KI prüft %d %s im Internet (nur öffentliche Seiten)" % (len(L), "Kontakt" if len(L) == 1 else "Kontakte"), "info", "kt:l")
    return {"ok": True, "n": len(L)}


def stamm_stop():
    """Wartende Pakete streichen. Das laufende Paket endet normal, seine Funde bleiben Vorschläge."""
    with _q_lock:
        n = len(set().union(*[_stamm_ids(q["payload"]) for q in _queue if q["kind"] == "stamm"], *[{x["id"] for x in q["payload"]["rows"]} for q in _queue if q["kind"] == "gaps"]))
        _queue[:] = [q for q in _queue if q["kind"] not in ("stamm", "gaps")]
    return {"ok": True, "n": n}


def stamm_fertig(j, payload):
    """Ein Paket ist zurück: Funde einordnen. Bei Fehlern gelten die Einträge weiter als nicht geprüft."""
    _stamm["lauf"] = set()
    if j["status"] == "failed":
        akt_log("Kontakte im Internet prüfen: nicht geklappt (%s)" % (j.get("message") or "")[:80], "fehler", "kt:l")
        return
    res = vorschlag.parse_stamm(Path(j["log"]).read_text(encoding="utf-8", errors="ignore"))
    if res is None:
        akt_log("Kontakte im Internet prüfen: Die Antwort der KI war nicht lesbar. Nichts geändert, der nächste Lauf versucht es wieder.", "fehler", "kt:l")
        return
    n, leer = stamm_einordnen(load_cfg(), res, payload)
    akt_log("Kontakte im Internet geprüft: %d %s zum Bestätigen%s" % (n, "Vorschlag" if n == 1 else "Vorschläge",
            ", zu %d nichts Neues gefunden" % leer if leer else ""), "info", "kt:l")


def stamm_einordnen(cfg, res, payload):
    """Antwort der KI in Vorschläge umsetzen, je Feld einen. Geschrieben wird nichts. Gibt (Vorschläge, Einträge ohne neue Angabe)."""
    vault = Path(cfg["vault_path"])
    ids = _stamm_ids(payload)
    jetzt = workplace.kern_read(vault, lambda k: {x["id"]: (t, x, k.aliases(x["id"])) for t, x in _stamm_stand(k) if x["id"] in ids})
    orgs = workplace.kern_read(vault, lambda k: {o["name"]: k.find(o["name"], "organisation")[1]["id"] for o in k.rows("organisation")})
    n_neu, leer, am = 0, 0, dt.date.today().isoformat()

    def org_heisst(w):         # die Schreibweise aus der Datenbank, wenn es die Organisation schon gibt
        t = workplace.kern_read(vault, lambda k: (k.find(w, "organisation")[1] or {}).get("name") or next(iter(k.like_org(w)), None))
        return t or next((o for o in orgs if vorschlag._norm(o) == vorschlag._norm(w)), w)
    fertig = []
    for rid, (typ, x, alias) in jetzt.items():
        funde, bestaetigt = [], 0
        for feld, a in (res.get(rid) or {}).items():
            if feld not in vorschlag.FELDER[typ]:
                continue
            w = vorschlag.wert_ok(typ, feld, a["wert"], (res[rid].get("name") or {}).get("wert") or x["name"])
            if w and feld == "organisation":
                found, w = w, org_heisst(w)
                if K.fold(found) != K.fold(w):
                    a = dict(a, hinweis=" · ".join(x for x in (a["hinweis"], "Name auf der Internetseite: " + found) if x))
            alt = x["name"] if feld == "name" else str(x["stand"].get(feld) or "").strip()
            if not w:
                continue
            if alt and vorschlag.gleich(feld, w, alt) or feld == "name" and w in alias:
                bestaetigt += 1
                continue
            funde.append((feld, w, alt, a["quelle"], a["hinweis"]))
        fertig.append((rid, typ, x["name"], funde, bestaetigt))

    def put(st):
        nonlocal n_neu, leer
        T = st.setdefault("stamm_geprueft", {})
        for rid, typ, name, funde, best in fertig:
            neu_ = sum(bool(vorschlag.angabe(st, typ, rid, name, f, w, alt, q, h)) for f, w, alt, q, h in funde)
            n_neu += neu_
            leer += not neu_
            T[rid] = dict({"am": am, "n": len(funde), "ok": best}, **{k: v for k, v in (T.get(rid) or {}).items() if k == "notes"})
        st.pop("stamm_tried", None)          # Merkliste bis 2.0.95: zählte auch Läufe, von denen nie eine Antwort kam
    state_update(put)
    return n_neu, leer


# ---- „Zu ergänzen“: Vorschläge aus eigenen Notizen (ab 2.42.0), je Angabe einer, gespeichert wird erst nach dem Ja
_gaps = {"run": set()}        # ids of the order the AI is working on
GAPS_PACK = 10                # entries per order


def gaps_waiting():
    with _q_lock:
        return [x for q in _queue if q["kind"] == "gaps" for x in q["payload"]["rows"]]


def gaps_rows(cfg, cut, only=()):
    """Entries with an open field whose notes the AI has not read since cut, those with the most to read first. only: ids, whenever they were read."""
    vault, st, ix = Path(cfg["vault_path"]), state_get(), c.LAST.get("ix")
    if ix is None:
        return []
    T = st.get("stamm_geprueft") or {}
    busy = {x["id"] for x in gaps_waiting()} | _gaps["run"]
    wait = {(v["daten"].get("id"), v["daten"].get("feld")) for v in st.get("vorschlaege") or [] if v.get("art") == "angabe" and v.get("status") == "offen"}
    closed = set(conversation.closed_to_ai(vault))

    def rd(k):
        def want(typ, row):
            if row["id"] in busy or (row["id"] not in only if only else (T.get(row["id"]) or {}).get("notes", "") >= cut):
                return []
            view = k.view(typ, row)
            if typ == "projekt" and view["phase"] in (project_status.CHOICES[-1], project_status.PAUSED):
                return []
            ok = (gaps_accepted(st, typ, view) or {}).get("fields") or []
            return [f for f in gaps_open(typ, view) if f not in ok]
        L = gap_ideas.rows(k, ix, want, wait, closed)
        if any(x["typ"] == "projekt" for x in L):
            kand = beteiligte_vorschlag(k, [dict(k.view("person", r), id=r["id"]) for r in k.rows("person")], [dict(k.view("projekt", r), id=r["id"]) for r in k.rows("projekt")])
            for x in L:
                if x["typ"] == "projekt":
                    x["people"] = [p["name"] for p in kand[x["id"]][:gap_ideas.PEOPLE]]
        return [x for x in L if x["typ"] != "projekt" or x["people"]]
    return sorted(workplace.kern_read(vault, rd), key=lambda x: ({"organisation": 0, "person": 1, "projekt": 2}[x["typ"]], -len(x["text"])))


def vs_gaps(cfg, only=(), auto=False):
    """Let the AI read the notes about entries with gaps. auto: one small order a day, otherwise all of them."""
    vault = Path(cfg["vault_path"])
    if not workplace.kern_on(vault) or auto and not cfg["app"].get("stamm_web", True):
        return {"ok": True, "n": 0}
    if _claude["status"] not in ("ok", "unbekannt") or not c.find_claude():
        return {"ok": True, "n": 0, "claude": False}
    L = gaps_rows(cfg, (dt.date.today() - dt.timedelta(days=STAMM_RUHE if auto else STAMM_PAUSE)).isoformat(), set(only))
    if auto:
        L = L[:GAPS_PACK]
    if L:
        known = workplace.kern_read(vault, lambda k: {"tags": [r[0] for r in k.db.execute("SELECT tag FROM organisation_tag WHERE refused = 0 GROUP BY tag ORDER BY count(*) DESC, tag LIMIT 120")],
                                                      "orgs": [o["name"] for o in k.rows("organisation")][:400]})
        for i in range(0, len(L), GAPS_PACK):
            enqueue("gaps", {"rows": L[i:i + GAPS_PACK], "known": known})
        akt_log("Die KI liest deine Notizen zu %d %s" % (len(L), "Eintrag" if len(L) == 1 else "Einträgen"), "info", "kt:l")
    return {"ok": True, "n": len(L)}


def gaps_done(j, payload):
    """An order is back. After a failure its entries count as not read."""
    _gaps["run"] = set()
    if j["status"] == "failed":
        return akt_log("Angaben aus deinen Notizen: nicht geklappt (%s)" % (j.get("message") or "")[:80], "fehler", "kt:l")
    n = gaps_store(load_cfg(), Path(j["log"]).read_text(encoding="utf-8", errors="ignore"), payload)
    if n is None:
        return akt_log("Angaben aus deinen Notizen: Die Antwort der KI war nicht lesbar. Nichts geändert, der nächste Lauf versucht es wieder.", "fehler", "kt:l")
    akt_log("Deine Notizen gelesen: %d %s zum Bestätigen" % (n, "Vorschlag" if n == 1 else "Vorschläge"), "info", "kt:l")


def gaps_store(cfg, text, payload):
    """Turn the answer into suggestions, one per field that is still empty. Writes nothing to the database. Returns their number, None if the answer is not readable."""
    found = gap_ideas.parse(text, payload["rows"], payload["known"]["orgs"])
    if found is None:
        return None
    ids = {x["id"]: x for x in payload["rows"]}

    def rd(k):
        return {i: gaps_open(x["typ"], k.view(x["typ"], r)) for i, x in ids.items() for r in [k.get(x["typ"], i)] if r and not r["geloescht"]}
    still = workplace.kern_read(Path(cfg["vault_path"]), rd)
    n = 0

    def put(st):
        nonlocal n
        V = st.get("vorschlaege") or []
        no, wait = {}, set()
        for v in V:
            d = v.get("daten") or {}
            if v.get("art") == "angabe" and v["status"] == "abgelehnt" and d.get("feld") in ("tags", "beteiligte"):
                no.setdefault((d["id"], d["feld"]), set()).update(K.as_list(d["wert"]))          # refused words do not come back in another mix
            elif v.get("art") == "angabe" and v["status"] == "offen":
                wait.add((d.get("id"), d.get("feld")))
        T = st.setdefault("stamm_geprueft", {})
        for i, got in found.items():
            if i not in still:
                continue
            for f, (w, proof) in got.items():
                if (i, f) in no:
                    w = "; ".join(x for x in K.as_list(w) if x not in no[(i, f)])
                if w and f in still[i] and (i, f) not in wait:
                    n += bool(vorschlag.angabe(st, ids[i]["typ"], i, ids[i]["name"], f, w, "", "", proof))
            T[i] = dict(T.get(i) or {}, notes=dt.date.today().isoformat())
    state_update(put)
    return n


def angaben_setzen(k, typ, rid, d, text, neu_ok=()):
    """Bestätigte oder von Hand eingetragene Angaben speichern. Neue Organisationen entstehen nur, wenn sie aus einem bestätigten
    Vorschlag stammen (neu_ok) oder keine ähnlich geschriebene existiert. Gibt (Kennung, Meldungen)."""
    row = k.get(typ, rid)
    if not row or row["geloescht"]:
        raise K.KernFehler("Diesen Eintrag gibt es nicht mehr.")
    d, info = dict(d), []
    on = str(d.get("organisation") or "").strip()
    like = k.like_org(on) if typ == "person" and on else []
    if len(like) == 1 and on in neu_ok:             # der Vorschlag nennt eine vorhandene Organisation anders: keine zweite anlegen
        info.append("„%s“ ist vermutlich %s, dort zugeordnet" % (on, like[0]))
        d["organisation"] = like[0]
    elif typ == "person" and on and not k.find(on, "organisation")[1]:
        if like:
            raise K.KernFehler("„%s“ gibt es nicht. Gemeint ist vielleicht „%s“." % (on, "“ oder „".join(like[:3])))
        if on not in neu_ok:
            nah = difflib.get_close_matches(vorschlag._norm(on), [vorschlag._norm(o["name"]) for o in k.rows("organisation")], 1, .82)
            if nah:
                raise K.KernFehler("„%s“ gibt es nicht. Gemeint ist vielleicht „%s“." % (on, next(o["name"] for o in k.rows("organisation") if vorschlag._norm(o["name"]) == nah[0])))
        k.save("organisation", {"name": on, "art": "kontakt"}, None, "Organisation %s angelegt" % on)
        info.append("%s als Organisation angelegt" % on)
    name = str(d.pop("name", "") or "").strip()
    if d:
        k.save(typ, d, rid, text)
    if typ == "person" and name and name != row["name"]:
        _, da = k.find(name, "person")
        if da and da["id"] != rid:
            rid = k.zusammenfuehren(rid, da["id"])
            info.append("%s mit %s zusammengeführt" % (row["name"], da["name"]))
        else:
            k.save("person", {"name": name}, rid, "Name berichtigt: %s heißt %s" % (row["name"], name))
    return rid, info


def personen_anlegen(k, namen):
    """Namen aus der Personenauswahl, die es noch nicht gibt, als Person anlegen. Bekannte Namen bleiben, wie sie sind."""
    neu_ = []
    for n in namen if isinstance(namen, list) else []:
        n = K.clean(n, 120)
        if n and not k.find(n, "person")[1]:
            k.save("person", {"name": n})
            neu_.append(n)
    return neu_


def beteiligte_vorschlag(k, P, J):
    """Wer könnte zu welchem Projekt gehören? Nur aus eigenen Daten, ohne KI: Teilnehmende der Termine, in Notizen des Projekts
    genannte Personen und Personen des Kunden. Je Projekt eine Liste {name, grund}, die naheliegendsten zuerst."""
    aktiv = {p["id"]: p for p in P if p.get("status") != "ehemalig"}
    term = {}
    for pr, pe, n in k.db.execute("SELECT m.projekt_id, x.person_id, count(*) FROM teilnahme x JOIN termin t ON t.id = x.termin_id JOIN meeting_project m ON m.termin_id = t.id "
                                  "WHERE t.geloescht IS NULL AND t.entfallen IS NULL GROUP BY 1, 2"):
        term.setdefault(pr, {})[pe] = n
    org = {}
    for p in aktiv.values():
        for o in [p.get("organisation") or ""] + [str(x).partition(":")[0].strip() for x in p.get("weitere") or []]:
            if o:
                org.setdefault(o, []).append(p["id"])
    nach_name = {K.fold(p["name"]): p["id"] for p in aktiv.values()}
    ix = c.LAST.get("ix")
    out = {}
    for j in J:
        pi = ix.find(j["name"], "projekt") if ix else None
        notiz = [nach_name.get(K.fold((ix.items.get(r) or {}).get("name") or "")) for r in (pi or {}).get("erwaehnt") or []]
        da, L = {K.fold(x) for x in j.get("beteiligte") or []}, []
        for pid, n in sorted(term.get(j["id"], {}).items(), key=lambda x: -x[1]):
            L.append((pid, "in 1 Termin" if n == 1 else "in %d Terminen" % n))
        L += [(pid, "in Notizen genannt") for pid in notiz] + [(pid, "beim Kunden") for pid in org.get(j.get("kunde") or "", [])]
        gr = {}
        for pid, g in L:
            if pid in aktiv and pid not in gr and K.fold(aktiv[pid]["name"]) not in da:
                gr[pid] = g
        out[j["id"]] = [{"name": aktiv[i]["name"], "grund": g} for i, g in list(gr.items())[:60]]
    return out


def luecken(cfg):
    """Seite „Zu ergänzen“: Personen und Organisationen mit heutigem Stand, offenen Vorschlägen und möglichen Doppelten, dazu
    die Projekte mit ihren Beteiligten und Vorschlägen, wer noch dazugehört. Welche Zeilen zu sehen sind, entscheidet die Oberfläche."""
    vault = Path(cfg["vault_path"])
    if not workplace.kern_on(vault):
        raise c.Conflict("Keine Datenbank in diesem Arbeitsbereich")
    st = state_get()
    weg = {tuple(sorted(x)) for x in st.get("nicht_doppelt") or [] if isinstance(x, list)}

    def rd(k):
        P = [dict(k.view("person", r), id=r["id"]) for r in k.rows("person")]
        O = [dict(k.view("organisation", r), id=r["id"]) for r in k.rows("organisation")]
        J = [dict(k.view("projekt", r), id=r["id"]) for r in k.rows("projekt")]
        kand = beteiligte_vorschlag(k, P, J)
        for j in J:
            j["kand"] = kand[j["id"]]
        on = {o["id"]: o["name"] for o in O}
        zeig = lambda p: {"id": p["id"], "name": p["name"], "organisation": on.get(p["organisation_id"], ""), "funktion": p["funktion"], "email": p["email"]}
        D = [{"weg": zeig(a), "bleibt": zeig(b)} for a, b in k.doppelte() if tuple(sorted((a["id"], b["id"]))) not in weg]
        count = lambda sql, o: k.db.execute(sql, (o["id"],)).fetchone()[0]
        show = lambda o: {"id": o["id"], "name": o["name"], "art": o["art"], "ort": o["ort"], "kurz": o["kurz"],
                          "projects": count("SELECT count(*) FROM projekt WHERE kunde_id = ? AND geloescht IS NULL", o),
                          "people": count("SELECT count(*) FROM zugehoerig z JOIN person p ON p.id = z.person_id WHERE z.organisation_id = ? AND z.ends_on IS NULL AND p.geloescht IS NULL", o)}
        DO = [{"drop": show(a), "keep": show(b), "why": why} for a, b, why in k.duplicate_orgs() if tuple(sorted((a["id"], b["id"]))) not in weg]
        return P, O, J, D, DO
    P, O, J, D, DO = workplace.kern_read(vault, rd)
    ix = {x["id"]: ("person", x) for x in P}
    ix.update({x["id"]: ("organisation", x) for x in O})
    ix.update({x["id"]: ("projekt", x) for x in J})
    pn = {x["name"]: x["id"] for x in P}
    vs, alt_ = {}, []
    for v in st.get("vorschlaege") or []:
        if v.get("status") != "offen":
            continue
        d = v.get("daten") or {}
        if v["art"] == "angabe":
            t, x = ix.get(d.get("id"), ("", None))
            heute = (x or {}).get(d.get("feld"))
            heute = "; ".join(heute) if isinstance(heute, list) else "" if d.get("feld") == "art" and heute == "kontakt" else str(heute or "").strip()
            if not x or heute != str(d.get("alt") or "").strip():
                alt_.append(v["id"])          # inzwischen von Hand geändert oder gelöscht
                continue
            web = "" if t == "person" else x.get("website")
            if t == "person":
                web = next((o["website"] for o in O if o["name"] == (x.get("organisation") or "")), "")
            vs.setdefault(d["id"], []).append({"vs": v["id"], "feld": d["feld"], "wert": d["wert"], "alt": d.get("alt") or "", "quelle": d["quelle"],
                                               "hinweis": d.get("hinweis") or "", "notes": not d["quelle"], "eigen": bool(d["quelle"]) and vorschlag.same_site(d["quelle"], web or "-")})
        elif v["art"] == "kontakt" and d.get("person") in pn:          # dein eigener LinkedIn-Export
            i = pn[d["person"]]
            for f, w in (("funktion", d.get("funktion")), ("organisation", d.get("org"))):
                if w and not str(ix[i][1].get(f) or "").strip():
                    vs.setdefault(i, []).append({"vs": v["id"], "feld": f, "wert": w, "alt": "", "quelle": "", "hinweis": "aus deinem LinkedIn-Export", "eigen": False})
    if alt_:
        def tun(s):
            for v in s.get("vorschlaege") or []:
                if v["id"] in alt_ and v["status"] == "offen":
                    v["status"] = "überholt"
        state_update(tun)
    kz = [o.get("kurz") for o in O if o.get("kurz")]
    for o in O:
        if not o.get("kurz"):
            o["kurz_v"] = vorschlag.kurz_vorschlag(o["name"], kz)
    T = st.get("stamm_geprueft") or {}
    for typ, rows in (("person", P), ("organisation", O), ("projekt", J)):
        for x in rows:
            x["accepted"] = gaps_accepted(st, typ, x)
    for x in P + O + J:
        x["vs"], x["geprueft"] = vs.get(x["id"], []), T.get(x["id"])
        x.pop("notiz", None)
    return {"person": P, "organisation": O, "projekt": J, "doppelt": D, "duplicate_orgs": DO, "ki": stamm_plan(cfg)}


def luecken_save(cfg, req):
    """Eine oder mehrere Zeilen aus „Zu ergänzen“ in einem Rutsch speichern. rows: [{typ, id, data, vorher, vs, neu}]. Jede Zeile
    gelingt oder scheitert für sich. neu: Namen unter den Beteiligten eines Projekts, die dabei als Person angelegt werden. Die Vorschläge der Zeile gelten danach als erledigt.
    accept: true merkt sich, dass die danach noch leeren Felder leer bleiben dürfen (Speichern ohne Änderung), false nimmt das zurück."""
    vault = Path(cfg["vault_path"])
    rows = [x for x in req.get("rows") or [] if isinstance(x, dict) and x.get("typ") in K.TYPES][:500]
    if not workplace.kern_on(vault):
        raise c.Conflict("Keine Datenbank in diesem Arbeitsbereich")
    L = {v["id"]: v for v in state_get().get("vorschlaege") or []}
    ok_, errs, info, fertig, marks, angelegt = [], [], [], [], [], []
    accept, declined, changed = {}, [], 0

    def act(k):
        nonlocal changed
        for x in rows:
            typ, rid = x["typ"], str(x.get("id") or "")
            data = {f: v for f, v in (x.get("data") or {}).items() if f in {z[0] for z in K.FIELDS[typ]} and f != "id"}
            vs_ = [L[i] for i in x.get("vs") or [] if i in L]
            try:
                with K._lock, k._tx():      # eine Zeile ganz oder gar nicht
                    row = k.get(typ, rid)
                    name = (row or {}).get("name") or ""
                    if row and x.get("vorher"):
                        nicht_ueberholt(k.view(typ, row), x["vorher"], data)
                    neu_ok = {v["daten"].get("wert") for v in vs_ if v["art"] == "angabe" and v["daten"].get("feld") == "organisation"}
                    q = next((v["daten"].get("quelle") for v in vs_ if v["art"] == "angabe"), "")
                    if not row or row["geloescht"]:
                        raise K.KernFehler("Diesen Eintrag gibt es nicht mehr.")
                    if not data:
                        dazu, neu_id, msg = [], rid, []
                    elif typ == "projekt":
                        dazu = personen_anlegen(k, x.get("neu"))
                        k.save(typ, data, rid)
                        neu_id, msg = rid, ["Neu angelegt: " + ", ".join(dazu)] if dazu else []
                    else:
                        drop = [t for v in vs_ if v["art"] == "angabe" and v["daten"]["feld"] == "tags" and "tags" in data for t in K.as_list(v["daten"]["wert"])
                                if t not in {K.tag(y) for y in K.as_list(data["tags"])}]
                        if drop:                # taken out of the suggestion: do not offer them again
                            k.change_tags(rid, (), drop)
                        neu_id, msg = angaben_setzen(k, typ, rid, data, "Ergänzt: %s%s" % (name, " (bestätigt, Quelle %s)" % q[:160] if q else ""), neu_ok)
                info.extend(msg)
                if typ == "projekt":
                    angelegt.extend(dazu)
                now = k.get(typ, neu_id)
                ok_.append({"id": rid, "neu": neu_id, "name": (now or {}).get("name") or name})
                changed += bool(data)
                if isinstance(x.get("accept"), bool):
                    fields = gaps_open(typ, k.view(typ, now)) if x["accept"] else []
                    accept[neu_id] = {"on": dt.date.today().isoformat(), "fields": fields} if fields else None
                    ok_[-1]["accepted"] = accept[neu_id]
                (fertig if data else declined).extend(v["id"] for v in vs_)
                von_ki = [v["daten"] for v in vs_ if v["art"] == "angabe" and v["daten"]["quelle"] and str(data.get(v["daten"]["feld"]) or "") == v["daten"]["wert"]]
                for d in von_ki:
                    marks.append((("person:" if typ == "person" else "org:") + entry_key(vault, ok_[-1]["name"], typ), [d["feld"]], d["quelle"]))
            except (K.KernFehler, c.Conflict) as ex:
                errs.append({"id": rid, "name": (k.get(typ, rid) or {}).get("name") or "", "text": str(ex)[:200]})
        return {}
    r = workplace.kern_write(vault, cfg, act) if rows else {}

    def tun(st):
        for v in st.get("vorschlaege") or []:
            if v["id"] in fertig and v["status"] == "offen":
                v.update(status="angenommen", done=dt.datetime.now().isoformat(timespec="minutes"))
            elif v["id"] in declined and v["status"] == "offen":      # gespeichert mit den alten Angaben: der Vorschlag ist abgelehnt
                v.update(status="abgelehnt", done=dt.datetime.now().isoformat(timespec="minutes"))
        for m in marks:
            _web_mark(st, *m)
        for i, a in accept.items():
            if a:
                st.setdefault("gaps_accepted", {})[i] = a
            elif i in (st.get("gaps_accepted") or {}):
                del st["gaps_accepted"][i]
    if fertig or marks or declined or accept:
        state_update(tun)
    if changed:
        db_tidy(vault)
        _an_stale()
        log_protocol("Workplace: %d %s ergänzt" % (changed, "Eintrag" if changed == 1 else "Einträge"))
        ui_refresh_soon()
    for n in angelegt:
        stamm_bald(cfg, n)
    return {"ok": True, "fertig": ok_, "errors": errs, "info": info, "abgleich": (r or {}).get("abgleich")}


def person_merge(cfg, weg, bleibt):
    vault = Path(cfg["vault_path"])
    if not workplace.kern_on(vault):
        raise c.Conflict("Zusammenführen geht nur mit Datenbank (Einstellungen › Datenbank)")

    def act(k):
        rid = k.zusammenfuehren(weg, bleibt)
        return {"ok": True, "id": rid, "name": k.get("person", rid)["name"], "nr": k.db.execute("SELECT max(nr) FROM protokoll").fetchone()[0]}
    gone = workplace.kern_read(vault, lambda k: (k.find(weg, "person")[1] or {}).get("name")) or weg
    r = workplace.kern_write(vault, cfg, act, "Zusammengeführt: %s" % gone)
    db_tidy(vault)
    _an_stale()
    log_protocol("Workplace: Kontakte zusammengeführt")
    ui_refresh_soon()
    return r


def org_merge(cfg, one, other, name):
    """Merge two entries of the same organisation. name: which of the two names holds from now on."""
    vault = Path(cfg["vault_path"])
    if not workplace.kern_on(vault):
        raise c.Conflict("Zusammenführen geht nur mit Datenbank (Einstellungen › Datenbank)")
    names = workplace.kern_read(vault, lambda k: [(k.find(x, "organisation")[1] or {}).get("name") or x for x in (one, other)])
    base = vault / c.PATHS["projects"]

    def act(k):
        rid = k.merge_orgs(one, other, name)
        return {"ok": True, "id": rid, "name": k.get("organisation", rid)["name"], "nr": k.db.execute("SELECT max(nr) FROM protokoll").fetchone()[0]}
    r = workplace.kern_write(vault, cfg, act, "Zusammengeführt: %s" % " und ".join(names))
    used = workplace.kunde_dir(vault, r["name"])           # templates are read from one folder only
    r["templates_left"] = next((d for d in dict.fromkeys(workplace.clean_name(n) for n in names) if d != used and (base / d / "Vorlagen").is_dir() and any((base / d / "Vorlagen").iterdir())), "")
    db_tidy(vault)
    _an_stale()
    log_protocol("Workplace: Organisationen zusammengeführt")
    ui_refresh_soon()
    return r


def stamm_bald(cfg, name):
    """Nach dem Anlegen eines Eintrags: kurz warten (weitere Eingaben), dann nachschlagen."""
    if not name or not cfg["app"].get("stamm_web", True):
        return
    _stamm_neu.add(name)

    def go():
        time.sleep(25)
        names = set(_stamm_neu)
        _stamm_neu.clear()
        try:
            vs_stamm(load_cfg(), nur=names)
        except Exception:
            traceback.print_exc()
    if len(_stamm_neu) == 1:
        threading.Thread(target=go, daemon=True).start()


_stamm_neu = set()


def vs_apply(cfg, v, daten):
    vault = Path(cfg["vault_path"])
    d = dict(v.get("daten") or {})
    d.update({k: val for k, val in (daten or {}).items() if isinstance(val, str) or k == "uses" and isinstance(val, list)})
    art = v["art"]
    if art == "region":
        land = vorschlag.land_norm(d.get("land"))
        if not land:
            raise c.Conflict("Kein Bundesland gewählt: " + v["titel"])

        def act(k):
            _, hit = k.find(d["org"], "organisation")
            if not hit:
                raise c.Conflict("Organisation nicht gefunden: " + d["org"])
            ch = {"region": land}
            if d.get("ort") and not (hit.get("ort") or "").strip():
                ch["ort"] = d["ort"][:80]
            k.save("organisation", ch, hit["id"], "Region bestätigt (" + v.get("quelle", "") + ")")
            return True
        workplace.kern_write(vault, cfg, act)
        _an_stale()
    elif art == "angabe":
        dat = v["daten"]          # geändert werden darf nur der Wert
        w = str(d.get("wert") or "").strip()
        if not w:
            raise c.Conflict("Kein Wert angegeben: " + v["titel"])
        r = luecken_save(cfg, {"rows": [{"typ": dat["typ"], "id": dat["id"], "data": {dat["feld"]: w}, "vorher": {dat["feld"]: dat.get("alt") or ("kontakt" if dat["feld"] == "art" else "")}, "vs": [v["id"]]}]})
        if r["errors"]:
            raise c.Conflict(r["errors"][0]["text"])
    elif art == "stamm":          # bis 2.0.95: mehrere Felder in einem Vorschlag
        if d.get("typ") == "person":
            stamm_fill(cfg, [], [{"person": d.get("name", ""), "funktion": d.get("funktion", ""), "beleg": v.get("quelle", "")}], "aus der Websuche (bestätigt)")
        else:
            stamm_fill(cfg, [dict({f: d.get(f, "") for f in vorschlag.ORG_FELDER}, org=d.get("name", ""), land=vorschlag.land_norm(d.get("land")),
                                  beleg=v.get("quelle", ""))], [], "aus der Websuche (bestätigt)")
    elif art == "kontakt":
        def act(k):
            _, hit = k.find(d["person"], "person")
            if not hit:
                raise c.Conflict("Person nicht gefunden: " + d["person"])
            ch = {}
            if d.get("funktion") and not (hit.get("funktion") or "").strip():
                ch["funktion"] = d["funktion"][:120]
            if d.get("org") and not hit.get("organisation_id"):
                ch["organisation"] = d["org"]
            if ch:
                k.save("person", ch, hit["id"], "Ergänzt aus LinkedIn")
            return True
        workplace.kern_write(vault, cfg, act)
        _an_stale()
    elif art in ("aufgabe", "chance", "vorlauf"):
        radar_task(cfg, {"text": d.get("text") or v["titel"], "project": d.get("project") or ""})
    elif art == "regel":
        lernen.add(vault, d.get("regel") or v["titel"], "bestätigt")
        if d.get("mute"):
            state_update(lambda st: st.__setitem__("hint_mute", sorted(set(st.get("hint_mute") or []) | {d["mute"]})))
        akt_log("Gelernt: " + (d.get("regel") or v["titel"])[:90], "ok", "lernen")
    elif art == "sicherung":
        backup_aussortieren(cfg, d.get("files") or [])
    elif art == "kapazitaet":
        kern_do(cfg, {"op": "save", "typ": "termin", "data": {"titel": "Schreibzeit (geblockt)", "beginn": d.get("beginn", ""),
                                                             "ende": d.get("ende", ""), "ort": "", "teilnehmende": "", "notiz": d.get("notiz", "")}})
        log_protocol("Workplace: Schreibzeit geblockt %s" % d.get("beginn", ""))
        ui_refresh_soon()
    elif art == "quelle":
        quelle_uebernehmen(vault, cfg, d)
        log_protocol("Cockpit: Quelle aus Vorschlag übernommen: %s" % str(d.get("name") or "")[:80])
    else:
        raise c.Conflict("Unbekannte Art: " + art)


# ---------------------------------------------------------------- KI-Vorschläge für News-Quellen und Event-Kalender (ab 2.0.94)
_qki = {"lauf": False}
_qki_lock = threading.Lock()


def quellen_ki_stand(cfg):
    """Für die Karte unter Einstellungen › Quellen: läuft gerade eine Suche, wie viele Vorschläge warten, wann war die letzte."""
    st = state_get()
    offen = [v for v in st.get("vorschlaege") or [] if v["art"] == "quelle" and v["status"] == "offen"]
    return {"lauf": _qki["lauf"], "offen": len(offen), "letzte": st.get("quellen_ki") or {}, "auto": bool(cfg["app"].get("quellen_auto")),
            "claude": _claude["status"]}


def quellen_ki_start(cfg, wunsch="", auto=False):
    """Lässt die KI nach passenden Quellen suchen. Grundlage ist eine Zusammenfassung aus dem Vault, die work/place selbst erstellt."""
    with _qki_lock:             # Doppelklick oder zwei Fenster: nur eine Suche
        if _qki["lauf"]:
            return quellen_ki_stand(cfg)
        _qki["lauf"] = True
    try:
        _quellen_ki_los(cfg, wunsch, auto)
    except Exception:
        _qki["lauf"] = False
        raise
    return quellen_ki_stand(cfg)


def _quellen_ki_los(cfg, wunsch, auto):
    if not c.find_claude():
        raise c.Conflict("Das KI-Programm ist nicht installiert. Einrichten unter Einstellungen › KI & Aufnahme.")
    if _claude["status"] in ("abgemeldet", "fehlt"):
        raise c.Conflict("Die KI ist nicht angemeldet. Anmelden unter Einstellungen › KI & Aufnahme.")
    vault, st = Path(cfg["vault_path"]), state_get()
    wunsch = re.sub(r"\s+", " ", str(wunsch or "")).strip()[:400]
    ruht = [n for n, s in (named_state(vault).get("kunde_status") or {}).items() if s in ("ruht", "ehemalig")]
    L = workplace.kern_read(vault, source_list.listing)
    p = quellenvorschlag.profil(ui_get() or {}, L, quellen.terms(vault), cfg["app"], ruht)
    if quellenvorschlag.leer(p) and not wunsch:
        raise c.Conflict("Im Vault stehen noch keine Kunden, Projekte oder Themen. Sag oder schreib kurz, wozu du Quellen suchst.")
    weg = ["%s%s" % (v["titel"], (": " + v["daten"]["url"]) if v["daten"].get("url") else "")
           for v in reversed(st.get("vorschlaege") or []) if v["art"] == "quelle" and v["status"] in ("abgelehnt", "offen")]
    state_update(lambda s: s.__setitem__("quellen_ki", {"at": dt.datetime.now().isoformat(timespec="minutes"), "wunsch": wunsch, "auto": auto,
                                                         "grundlage": quellenvorschlag.grundlage(p)}))
    enqueue("quellen", {"label": "Passende News- und Event-Quellen suchen", "prompt": quellenvorschlag.prompt(p, wunsch, weg)}, front=not auto)


def quellen_ki_ende(n=0, raus=0, fehler=""):
    def put(st):
        st["quellen_ki"] = dict(st.get("quellen_ki") or {}, fertig=dt.datetime.now().isoformat(timespec="minutes"), n=n, raus=raus, fehler=fehler)
    state_update(put)
    _qki["lauf"] = False


def quellen_ki_fertig(j):
    """Antwort der KI lesen, jede Quelle selbst abrufen und nur die brauchbaren als Vorschlag ablegen."""
    try:
        if j["status"] == "failed":
            return quellen_ki_ende(fehler=(j.get("message") or "Die KI hat nicht geantwortet.")[:200])
        roh = quellenvorschlag.parse(Path(j["log"]).read_text(encoding="utf-8", errors="ignore"))
        if roh is None:
            akt_log("Quellensuche: Die KI hat keine lesbare Liste geliefert", "fehler")
            return quellen_ki_ende(fehler="Die KI hat keine lesbare Liste geliefert. Bitte noch einmal versuchen.")
        bg_start("quellen", "Vorgeschlagene Quellen testen (%d)" % len(roh))
        cfg = load_cfg()
        vault = Path(cfg["vault_path"])
        da = {quellenvorschlag.schluessel(x[f]) for x in workplace.kern_read(vault, source_list.listing) for f in ("website", "news_url", "calendar_url") if x[f]}
        da |= {"thema:" + t["name"].lower() for t in quellen.terms(vault)["themen"]}
        da |= {v["key"] for v in state_get().get("vorschlaege") or [] if v["art"] == "quelle" and v["status"] == "abgelehnt"}
        gut, raus = quellenvorschlag.pruefen(roh, da)
        neu_ = []

        def put(st):
            # Was du übernommen und später wieder entfernt hast, darf auf deinen Wunsch erneut vorgeschlagen werden
            keys = {x["key"] for x in gut}
            st["vorschlaege"] = [v for v in st.get("vorschlaege") or [] if not (v["art"] == "quelle" and v["status"] == "angenommen" and v["key"] in keys)]
            for x in gut:
                beleg = " · ".join(t for t in (quellenvorschlag.TYP[x["typ"]], x.get("test") or ", ".join(x.get("begriffe") or []), x["grund"]) if t)
                if vorschlag.add(st, "quelle", x["key"], x["name"], beleg, {k: v for k, v in x.items() if k != "key"}, "Websuche"):
                    neu_.append(x)
        state_update(put)
        n = len(neu_)
        akt_log("Quellensuche: %d %s zum Bestätigen%s" % (n, "Vorschlag" if n == 1 else "Vorschläge", (", %d nicht erreichbar oder veraltet" % raus) if raus else ""),
                "info", "vs:quelle" if n else "")
        quellen_ki_ende(n, raus)
    except Exception as ex:
        traceback.print_exc()
        akt_log("Quellensuche: nicht geklappt (%s)" % str(ex)[:80], "fehler")
        quellen_ki_ende(fehler="Die Vorschläge ließen sich nicht auswerten.")
    finally:
        bg_end("quellen")


def quelle_uebernehmen(vault, cfg, d):
    """Trägt einen bestätigten Vorschlag ein. uses: wofür der Nutzer die Quelle gewählt hat, sonst das, was vorgeschlagen war."""
    typ, name = d.get("typ"), str(d.get("name") or "")
    if typ in quellenvorschlag.TYP and typ != "thema":
        uses = d["uses"] if isinstance(d.get("uses"), list) else quellenvorschlag.uses_of(d)
        data = {"name": name, "origin": quellenvorschlag.origin_of(d), "about": str(d.get("grund") or ""), "relation": str(d.get("bezug") or "")}
        if typ == "event":
            data["calendar_url"] = str(d["url"])
        elif typ == "haus":
            data.update({f: str(d.get(f) or "") for f in ("calendar_url", "news_url", "news_kind")}, website=str(d["url"]), sells=bool(d.get("sells")))
        else:
            data.update(news_url=str(d["url"]), news_kind=d.get("art") or "web")
        rid, new = source_write(vault, lambda k: source_list.put(k, data, uses))
        if not new:
            raise c.Conflict("Diese Quelle gibt es schon: " + name)
        return {"changed": True, "id": rid}
    if typ == "thema":
        alt = quellen.terms(vault)["themen"]
        if any(t["name"].lower() == name.lower() for t in alt):
            raise c.Conflict("Dieses Thema gibt es schon: " + name)
        return quellen.terms_save(vault, cfg, {"themen": [t for t in alt if not quellenvorschlag.PLATZHALTER.match(t["name"])] + [{"name": name, "terms": d.get("begriffe") or []}]})
    raise c.Conflict("Unbekannter Vorschlag")


def source_write(vault, fn):
    if not workplace.kern_on(vault):
        raise c.Conflict("Quellen brauchen die Datenbank. Einrichten unter Einstellungen › Datenbank.")
    if not workplace.kern_read(vault, source_list.taken):       # sonst stünde eine Quelle schon da, bevor die alten kommen
        raise c.Conflict("Deine Quellen werden gerade in die Datenbank übernommen. Bitte gleich noch einmal versuchen.")
    return workplace.kern_read(vault, fn)


def source_view(cfg, vault):
    """Alles für Einstellungen › Quellen und KI: Quellen, offene Vorschläge, Suchbegriffe, Stand der Suche."""
    have = workplace.kern_on(vault)
    if have:
        sources_once(cfg, vault)
    L = workplace.kern_read(vault, source_list.listing) if have else []
    sug = [{"id": v["id"], "uses": quellenvorschlag.uses_of(v["daten"]), "origin": quellenvorschlag.origin_of(v["daten"]), "name": v["titel"], "why": v["daten"].get("grund") or "",
            "test": v["daten"].get("test") or "", "url": v["daten"].get("url") or "", "typ": v["daten"].get("typ"), "words": v["daten"].get("begriffe") or []}
           for v in state_get().get("vorschlaege") or [] if v["art"] == "quelle" and v["status"] == "offen"]
    return {"store": have, "sources": [s for s in L if not s["waiting"]], "waiting": sum(s["waiting"] for s in L), "suggestions": sug,
            "terms": quellen.terms_view(vault), "path": c.NEWS_FILE, "ki": quellen_ki_stand(cfg)}


def source_find(vault, rid, use):
    """Sucht auf der Website einer Quelle den Kalender oder den Feed und trägt ihn ein. found: False, wenn es keinen gibt."""
    s = next((x for x in workplace.kern_read(vault, source_list.listing) if x["id"] == rid), None)
    if not s:
        raise c.Conflict("Diese Quelle gibt es nicht mehr. Bitte neu laden.")
    field = "calendar_url" if use == "for_events" else "news_url"
    if s[field]:
        return {"found": True}
    got = quellenvorschlag.find(s, use)
    if not got:
        return {"found": False}
    try:
        source_write(vault, lambda k: foresight_data.save(k, "source", got, rid))
    except c.Conflict:                          # dieselbe Adresse steht schon bei einer anderen Quelle
        return {"found": False}
    return {"found": True, "changed": True}


def source_act(cfg, vault, op, req):
    """Quellen anlegen, ändern, löschen und je Nutzung ein- oder ausschalten."""
    rid, data = str(req.get("id") or ""), req.get("data") if isinstance(req.get("data"), dict) else {}
    last = lambda k: k.db.execute("SELECT max(nr) FROM protokoll").fetchone()[0]

    def run(k):
        if op == "use":
            if req.get("use") not in foresight_data.USES:
                raise c.Conflict("Unbekannte Angabe")
            return {"id": foresight_data.save(k, "source", {req["use"]: as_bool(req.get("on"))}, rid)}
        if op == "remove":
            foresight_data.delete(k, "source", rid)
            return {"id": rid, "undo": last(k)}
        return {"id": foresight_data.save(k, "source", dict(data, calendar_url=re.sub(r"^webcal:", "https:", str(data["calendar_url"]).strip())) if "calendar_url" in data else data, rid or None)}
    return dict(source_write(vault, run), changed=True)


def sources_add(vault, L):
    """Ausgewählte Fachquellen aus dem Katalog. Was es schon gibt, bleibt, wie es ist. Gibt die Zahl der neuen zurück."""
    for x in L:
        if not str(x.get("name") or "").strip() or not re.match(r"^https?://\S+$", str(x.get("url") or "")):
            raise c.Conflict("Bitte Name und eine Adresse mit https:// angeben")
        if x.get("art") not in foresight_data.NEWS_KINDS[1:]:
            raise c.Conflict("Art bitte rss, web oder podcast")

    def run(k):
        n, have = 0, [s["news_url"] for s in foresight_data.rows(k, "source")]
        with k.lock, k._tx():
            for x in L:
                if not any(source_list.same_url(u, x["url"]) for u in have if u):
                    n += source_list.put(k, {"name": x["name"], "news_url": x["url"], "news_kind": x["art"], "relation": x.get("bezug") or "", "origin": source_list.BY_KIND.get(x.get("kind"), "news")}, ("for_news", "for_overview"))[1]
        return n
    return source_write(vault, run) if L else 0


# ---------------------------------------------------------------- Zeitreise: Momente aus den Notizen, von der KI geprüft (landmarks.py)
LANDMARK_LABEL = "Wichtige Momente für die Zeitreise einordnen"
_lm = {"running": False, "error": ""}
_lm_lock = threading.Lock()


def landmarks_rules():
    """Since 2.37.0 a title has to be a sentence that a stranger understands. The first start with these rules is remembered: older titles are read once more, a few per run."""
    st = state_get().get("landmarks") or {}
    if not st.get("since"):
        st = dict(st, since=dt.datetime.now().isoformat(timespec="minutes"))
        state_update(lambda s: s.__setitem__("landmarks", st))
    landmarks.RECHECK_BEFORE = st["since"]


def landmarks_state(cfg):
    """For the legend of the time travel: how many lines still wait for the AI, and whether it is at work."""
    vault = str(Path(cfg["vault_path"]))
    return {"open": len(bilanz.CANDIDATES.get(vault) or []), "running": _lm["running"], "error": _lm["error"], "auto": bool(cfg["app"].get("landmarks_auto")),
            "store": K.exists(vault), "claude": _claude["status"]}


def landmarks_open(cfg):
    """The time travel was opened: whatever the AI has not seen yet is sent now, instead of waiting for the daily run of the next morning."""
    if cfg["app"].get("landmarks_auto") and not cfg.get("beispiel") and not _lm["running"]:
        try:
            return landmarks_start(cfg)
        except c.Conflict as ex:
            return dict(landmarks_state(cfg), error=str(ex))
    return landmarks_state(cfg)


def landmarks_start(cfg, wanted=False):
    """Sends the next lines to the AI, those on display first, then the newest. wanted: by button, then without the daily limit of the automation."""
    vault = str(_landmark_ready(cfg))
    today, st = dt.date.today().isoformat(), state_get().get("landmarks") or {}
    runs = st.get("runs", 0) if st.get("day") == today else 0
    with _lm_lock:
        known = landmarks.stored(vault)
        rows = [r for r in bilanz.CANDIDATES.get(vault) or [] if r.get("again") or not (known.get(r["key"]) or {}).get("checked")][:landmarks.BATCH]
        if _lm["running"] or not rows or (runs >= landmarks.RUNS_PER_DAY and not wanted):
            return landmarks_state(cfg)
        _lm.update(running=True, error="", vault=vault)
    state_update(lambda s: s.__setitem__("landmarks", {"day": today, "runs": runs + 1, "since": st.get("since") or ""}))
    enqueue("landmarks", rows)
    return landmarks_state(cfg)


def landmarks_done(j, rows):
    """Saves the verdicts and goes on with the next lines until none is left or the daily limit is reached."""
    left = 0
    try:
        res = None if j["status"] == "failed" else landmarks.parse(Path(j["log"]).read_text(encoding="utf-8", errors="ignore"), rows)
        cfg = load_cfg()
        vault = str(Path(cfg["vault_path"]))
        if res is None or vault != _lm.get("vault"):        # no answer, unreadable answer, or another folder was opened meanwhile
            _lm["error"] = "" if res else (j.get("message") or "Die KI hat keine lesbare Antwort geliefert.")[:200]
            return
        landmarks.store(vault, res)
        done = {r["key"] for r in rows}
        bilanz.CANDIDATES[vault] = [r for r in bilanz.CANDIDATES.get(vault) or [] if r["key"] not in done]
        left = len(bilanz.CANDIDATES[vault])
        _an["at"] = 0                # next request calculates the time travel anew
        if not left:
            akt_log("Zeitreise: Alle Momente sind eingeordnet", "ok")
    except Exception as ex:
        traceback.print_exc()
        _lm["error"] = "Die Antwort der KI ließ sich nicht speichern: %s" % str(ex)[:120]
    finally:
        _lm["running"] = False
    if left:
        landmarks_auto(cfg)


_paths = {}                # "The road not taken": {key: {"running": True} or {"error": text}}, the answer itself is in the database


def _landmark_ready(cfg):
    vault = Path(cfg["vault_path"])
    if not K.exists(vault):
        raise c.Conflict("Dieser Ordner hat noch keine Datenbank (Einstellungen › Datenbank › Aufbauen)")
    if not c.find_claude():
        raise c.Conflict("Das KI-Programm ist nicht installiert. Einrichten unter Einstellungen › KI & Aufnahme.")
    if _claude["status"] in ("abgemeldet", "fehlt"):
        raise c.Conflict("Die KI ist nicht angemeldet. Anmelden unter Einstellungen › KI & Aufnahme.")
    return vault


def landmark_path(cfg, req):
    """Only on request by button: the AI imagines the option that was dropped. Asked again, the saved text comes back."""
    key, title = str(req.get("key") or ""), str(req.get("title") or "").strip()
    if not re.fullmatch(r"[0-9a-f]{14}", key) or not title:
        raise c.Conflict("Unbekannte Angabe")
    text = landmarks.path_get(cfg["vault_path"], key)
    if text:
        return {"text": text}
    with _lm_lock:
        state = _paths.get(key)
        if state:
            if state.get("error"):
                _paths.pop(key)
            return state
        vault = _landmark_ready(cfg)
        _paths[key] = {"running": True}
    enqueue("otherpath", {"key": key, "vault": str(vault), "ask": {"title": title, "project": str(req.get("project") or ""), "day": str(req.get("date") or "")}})
    return {"running": True}


def landmark_path_done(j, p):
    try:
        text = "" if j["status"] == "failed" else Path(j["log"]).read_text(encoding="utf-8", errors="ignore").strip()
        if text:
            landmarks.path_store(p["vault"], p["key"], text[:1200])
            _paths.pop(p["key"], None)
        else:
            _paths[p["key"]] = {"error": (j.get("message") or "Die KI hat keine Antwort geliefert.")[:200]}
    except Exception:
        traceback.print_exc()
        _paths[p["key"]] = {"error": "Das Gedankenspiel ließ sich nicht speichern."}


def landmark_document(vault, req):
    """A short look into a document at the trail: its heading and its first sentences. Nothing is stored."""
    rel = str(req.get("rel") or "")
    f = Path(vault) / rel
    if not rel or ".." in Path(rel).parts or not c.inside(vault, f) or f.suffix.lower().lstrip(".") not in bilanz.DOCS or not f.is_file():
        raise c.Conflict("Datei nicht verfügbar")
    return document_peek.peek(f)


def landmark_thought(req):
    """A thought from the time travel goes into today's daily note, with a link to the note it is about."""
    text = str(req.get("text") or "").strip()[:4000]
    if not text:
        raise c.Conflict("Bitte erst etwas sagen oder schreiben.")
    flat = lambda k, n: re.sub(r"[\s\[\]|]+", " ", str(req.get(k) or "")).strip()[:n]
    note, about = re.sub(r"[\r\n\[\]|]", "", str(req.get("note") or "")), flat("title", 160)
    lines = [flat("question", 200)]
    if about:
        lines.append("Anlass: " + (("[[%s|%s]]" % (note[:-3], about)) if note.endswith(".md") else about))
    lines.append(text)
    return {"path": append_daily("\n\n".join(x for x in lines if x), "## Gedanke aus der Zeitreise %s" % dt.datetime.now().strftime("%H:%M"))}


def landmarks_auto(cfg):
    if not cfg["app"].get("landmarks_auto") or cfg.get("beispiel"):
        return 0
    if str(Path(cfg["vault_path"])) not in bilanz.CANDIDATES:      # nobody has opened a page that needs the analysis yet
        analyse_get(cfg)
        for _ in range(120):
            if not _an["running"]:
                break
            time.sleep(1)
    try:
        landmarks_start(cfg)
    except c.Conflict as ex:
        print("Zeitreise:", ex)
        return 0
    return 1


def vs_landmarks(cfg):
    threading.Thread(target=landmarks_auto, args=(cfg,), daemon=True).start()


def vs_quellen_auto(cfg):
    """Nur wenn eingeschaltet: höchstens alle 28 Tage und nicht, solange noch Vorschläge auf dich warten."""
    s = quellen_ki_stand(cfg)
    if not s["auto"] or s["offen"] or s["lauf"] or str(s["letzte"].get("at") or "")[:10] > (dt.date.today() - dt.timedelta(days=28)).isoformat():
        return 0
    try:
        quellen_ki_start(cfg, auto=True)
    except c.Conflict as ex:
        print("Quellensuche:", ex)
        return 0
    return 1


_vs_lock = threading.Lock()      # Doppelklick oder zwei Fenster: ein Vorschlag wird nur einmal übernommen


def vs_set(cfg, req):
    with _vs_lock:
        return _vs_set(cfg, req)


def vs_task_text(v):
    """Wortlaut der Aufgabe, wenn ein Vorschlag erst einmal nur als Aufgabe gespeichert wird."""
    d = v.get("daten") or {}
    if v["art"] in ("aufgabe", "chance", "vorlauf"):
        return d.get("text") or v["titel"]
    return "Vorschlag prüfen: %s%s%s" % (v["titel"], " (%s)" % v["beleg"][:160] if v.get("beleg") else "", " " + d["url"] if d.get("url") else "")


def _vs_set(cfg, req):
    ids = [str(x) for x in req.get("ids") or []][:400]
    mode = str(req.get("mode") or "")
    daten = req.get("daten") if isinstance(req.get("daten"), dict) else {}
    if mode not in ("ok", "no", "task"):
        raise c.Conflict("Ungültige Angabe")
    L = {v["id"]: v for v in state_get().get("vorschlaege") or []}
    done, errs = [], []
    for i in ids:
        v = L.get(i)
        if not v or v["status"] != "offen":
            errs.append("Diesen Vorschlag gibt es nicht mehr." if not v else "Dieser Vorschlag ist schon erledigt.")
            continue
        if mode == "ok":
            try:
                vs_apply(cfg, v, daten.get(i) or {})
            except Exception as ex:
                errs.append(str(ex)[:120])
                continue
        if mode == "task":          # nicht übernehmen, sondern zum Prüfen vormerken
            try:
                radar_task(cfg, {"text": vs_task_text(v), "project": (v.get("daten") or {}).get("project") or ""})
            except Exception as ex:
                errs.append(str(ex)[:120])
                continue
        done.append(i)
    stat = "abgelehnt" if mode == "no" else "angenommen"

    def put(st):
        for v in st.get("vorschlaege") or []:
            if v["id"] in done:
                v["status"] = stat
                v["done"] = dt.datetime.now().isoformat(timespec="minutes")
    state_update(put)
    if done and mode != "no":
        akt_log("%d %s %s" % (len(done), "Vorschlag" if len(done) == 1 else "Vorschläge", "übernommen" if mode == "ok" else "als Aufgabe gespeichert"))
        ui_refresh_soon()
    return {"ok": True, "n": len(done), "errors": errs}


# ---------------------------------------------------------------- Werkstatt: Dokumente mit Claude
DOC_TOOLS = "Read,Write,Edit,Glob,Grep,Skill,Bash(python:*),Bash(python3:*),Bash(py:*),Bash(pip:*),Bash(soffice:*),Bash(node:*),Bash(npm:*),Bash(npx:*),Bash(mkdir:*),Bash(cp:*),Bash(copy:*),Bash(ls:*),Bash(dir:*)"


def werk_sources(cfg, kunde="", project_dir=""):
    """Vorschlag, welche Vault-Dateien Claude lesen soll: Projektnotiz, letzte Gespräche, Dailies mit dem Kunden."""
    vault = Path(cfg["vault_path"])
    out = []
    def add(rel, t, typ, on=True):
        if rel and not any(o["rel"] == rel for o in out) and not conversation.is_closed(vault / rel):
            out.append({"rel": rel, "t": t, "typ": typ, "on": on})
    pd = vault / project_dir if project_dir else None
    if pd and pd.is_dir():
        for h in sorted(pd.glob("!*.md")):
            add(h.relative_to(vault).as_posix(), h.stem.lstrip("! "), "Projekt")
        g = pd / "Gespräche"
        if g.is_dir():
            for f in sorted(g.glob("*.md"), key=lambda x: x.name, reverse=True)[:4]:
                add(f.relative_to(vault).as_posix(), f.stem, "Gespräch")
        a = pd / "Artefakte"
        if a.is_dir():
            for f in sorted(a.glob("*.md"), key=lambda x: x.stat().st_mtime, reverse=True)[:3]:
                add(f.relative_to(vault).as_posix(), f.stem, "Artefakt", False)
    if kunde:
        kd = vault / vorlagen.client_folder(vault, kunde)
        for h in sorted(kd.glob("!*.md")) if kd.is_dir() else []:
            add(h.relative_to(vault).as_posix(), h.stem.lstrip("! "), "Kunde")
        data = _ui.get("data") or {}
        k = next((x for x in data.get("kunden") or [] if x["name"] == kunde), None)
        for dn in sorted((k or {}).get("notes") or [], key=lambda x: x.get("date") or "", reverse=True)[:4]:
            if dn.get("path"):
                d = dn.get("date") or ""
                add(dn["path"], "Daily " + (d[8:10] + "." + d[5:7] + "." if len(d) >= 10 else d), "Daily")
    return out[:14]


def werk_prompt(cfg, req):
    kontext = ""
    if req.get("place"):
        req = dict(req, place=filing.check(Path(cfg["vault_path"]), req["place"]))
    if req.get("kunde"):
        kontext = kunden_kontext({"kunde": req["kunde"]}).strip()
    srcs = [s for s in (req.get("sources") or []) if isinstance(s, str)]
    vault = Path(cfg["vault_path"])
    for s in srcs + [v for v in (req.get("vorbilder") or []) if isinstance(v, str)]:
        f = (vault / s).resolve()
        try:
            f.relative_to(vault.resolve())
        except ValueError:
            raise c.Conflict("Quelle liegt nicht im Vault: " + s)
        if conversation.is_closed(f):
            raise c.Conflict("Dieses Gespräch ist für die KI gesperrt.")
    facts = offered = ""
    if req.get("project") and workplace.kern_on(vault):
        try:
            if req.get("kind") == "angebot":
                v = workplace.kern_read(vault, lambda k: project_plan.view(k, str(req["project"])))
                if v["packages"]:
                    offered = offer.plain(offer.blocks(offer.snapshot(v, plan_sender(cfg), v["offer"]["version"])))
            facts = workplace.kern_read(vault, lambda k: project_plan.report(k, str(req["project"])))
        except Exception:                   # das Dokument entsteht auch ohne die Angaben aus dem Plan
            traceback.print_exc()
    return vorlagen.build_prompt(vault, cfg, dict(req, sources=srcs, plan_facts=facts, offer_facts=offered), kontext)


# ---------------------------------------------------------------- Dokumente mit KI ändern (ab 2.0.62), Chat und Fragen (ab 2.0.63)
_oki = {}      # rel -> laufender oder letzter Auftrag dieser Sitzung
FRAGE_TOOLS = "Read,Glob,Grep,Bash(python:*),Bash(python3:*),Bash(py:*),Bash(pip:*)"


def _chat_put(rel, entry):
    """Verlauf je Datei im Zustand (höchstens 30 Einträge), damit der Chat einen Neustart übersteht."""
    def put(st):
        allc = st.setdefault("office_chat", {})
        L = [e for e in allc.get(rel) or [] if e.get("id") != entry["id"]]
        L.append(dict(entry))
        allc[rel] = L[-30:]
        if len(allc) > 200:                    # alte Dateien vergessen
            for k in sorted(allc, key=lambda k: (allc[k][-1:] or [{}])[0].get("at", ""))[:len(allc) - 200]:
                allc.pop(k, None)
    state_update(put)


def office_ki_start(vault, cfg, rel, auftrag, seiten, modus="aendern", quellen=(), prompt_neu=None, stelle=None):
    f = office._file(vault, rel)
    ext = f.suffix.lower()
    frage = modus == "frage"
    if conversation.is_closed(f):
        raise c.Conflict("Dieses Gespräch ist für die KI gesperrt.")
    if not frage and ext not in office.EDIT:
        raise c.Conflict("Ändern mit KI gibt es für .docx, .pptx und Notizen. Ältere Formate (.doc, .ppt) bitte einmal im Programm "
                         "als .docx bzw. .pptx speichern. Fragen zur Datei gehen trotzdem.")
    auftrag = str(auftrag or "").strip()
    if not auftrag:
        raise c.Conflict("Was soll die KI tun? Bitte einsprechen oder eintippen.")
    if "{{SCHREIBREGELN}}" in auftrag:     # Sprachprüfung: eigene Schreibregeln aus den Einstellungen, sonst die Grundregeln
        sf = (cfg["app"].get("style_file") or "").strip()
        auftrag = auftrag.replace("{{SCHREIBREGELN}}", ("den Schreibregeln in „%s“ und " % sf) if sf else "")
    if not c.find_claude():
        raise c.Conflict("Das KI-Programm ist nicht installiert.")
    if not frage and office.locked(f):
        raise c.Conflict("Die Datei ist gerade in einem anderen Programm geöffnet. Bitte dort schließen und noch einmal versuchen.")
    why = "" if frage else file_frozen(vault, rel)
    if why:
        raise c.Conflict(why)
    cur = _oki.get(rel) or {}
    if cur.get("status") in ("wartet", "läuft"):
        raise c.Conflict("Für diese Datei läuft schon ein Auftrag. Bitte kurz warten.")
    seiten = sorted({int(x) for x in (seiten or []) if str(x).isdigit() and 0 < int(x) < 10000})[:60]
    quellen = [q for q in dict.fromkeys(str(x) for x in (quellen or [])) if q != rel and c.inside(vault, vault / q) and (vault / q).is_file()][:8]
    now = dt.datetime.now().isoformat(timespec="seconds")
    art = "folie" if ext in (".pptx", ".ppt", ".odp") else "seite"
    entry = {"id": secrets.token_hex(4), "at": now, "modus": "frage" if frage else "aendern", "text": auftrag[:2000], "seiten": seiten,
             "status": "wartet", "msg": "", "trash": "", "copy": "", "quellen": quellen}
    ort = office.stelle_text(stelle, art)
    if ort:
        entry["stelle"] = str(stelle.get("text") or "")[:120] or "ohne Text"
    hist = [e for e in (state_get().get("office_chat") or {}).get(rel) or [] if e.get("status") in ("fertig", "antwort")][-4:]
    if frage:
        prompt = office.frage_prompt(rel, ext, auftrag, seiten, art, hist, quellen, ort)
    else:
        with c._write_lock:
            folder = neu._trash_dir(vault, cfg, "KI-Änderung " + f.stem)
            copy = neu._keep_copy(vault, folder, rel)
            entry["before"] = neu.file_hash(f)
        neu._write_record(folder, {"action": "ki-datei", "label": "KI-Änderung: " + f.name, "when": now, "changes": [], "skipped": [],
                                   "copies": [{"file": copy, "path": rel}], "restore": [{"file": copy, "path": rel, "after": None}],
                                   "undone": None, "error": None, "auftrag": auftrag[:500], "seiten": seiten})
        entry.update(trash=folder.name, copy=neu.trash_rel(cfg) + "/" + folder.name + "/" + copy)
        prompt = prompt_neu or office.ki_prompt(rel, ext, auftrag, seiten, art, hist, quellen, ort)
        log_protocol("KI-Änderung beauftragt: %s (Sicherung im Papierkorb: %s)" % (rel, folder.name))
    _oki[rel] = entry
    _chat_put(rel, {k: v for k, v in entry.items() if k != "before"})
    enqueue("officeki", {"rel": rel, "prompt": prompt, "id": entry["id"], "frage": frage}, front=True)
    akt_log(("KI beantwortet eine Frage zu %s" if frage else "KI ändert %s") % f.name, "info")
    return office_ki_status(rel)


LESER_START = [
    {"name": "Geschäftsführung", "blick": "Hat wenig Zeit: Will Kernaussage, Entscheidungsbedarf, Kosten und Risiken auf der ersten Seite und eine klare Empfehlung."},
    {"name": "Finanzen und Controlling", "blick": "Fragt nach Kosten, Folgekosten, Finanzierung und Wirkung. Misstraut Zahlen ohne Beleg."},
    {"name": "Fachabteilung", "blick": "Fragt nach Umsetzbarkeit, Aufwand, Zuständigkeit, Personal und was sich im Arbeitsalltag ändert."},
    {"name": "Kundschaft", "blick": "Was habe ich davon, was kostet es mich, was muss ich tun? Will Klartext ohne Werbesprache."},
    {"name": "Menschen ohne Fachwissen", "blick": "Ist alles verständlich, ohne Abkürzungen und Fachbegriffe, und was bedeutet es für mich?"},
    {"name": "Fachpublikum", "blick": "Kennt das Thema gut: Ist es fachlich richtig, aktuell, belegt und nicht zu oberflächlich?"},
    {"name": "Politik und Gremien", "blick": "Mitglied eines Rats, Beirats oder Vorstands: Was kostet es, was bringt es, welches Risiko trage ich mit meiner Zustimmung, wie erkläre ich es nach außen?"},
]


def leser_rollen(cfg):
    return [r for r in (cfg["app"].get("leser") or []) if r.get("name")] or LESER_START


def office_leser(vault, cfg, rel, rollen, seiten, quellen):
    """Kaltleser: die KI liest die Datei aus Sicht mehrerer Rollen und liefert je Rolle Funde mit Seite bzw. Folie."""
    alle = {r["name"]: r for r in leser_rollen(cfg)}
    wahl = [alle[n] for n in dict.fromkeys(str(x) for x in (rollen or [])) if n in alle][:6]
    if not wahl:
        raise c.Conflict("Bitte mindestens eine Leserrolle wählen.")
    art = "Folie" if Path(rel).suffix.lower() in (".pptx", ".ppt", ".odp") else "Seite"
    auftrag = ("Lies die Datei nacheinander aus Sicht dieser Leserrollen, jede für sich und ohne Vorwissen über die Entstehung:\n"
               + "\n".join("- %s: %s" % (r["name"], r["blick"] or "eigener Blickwinkel") for r in wahl)
               + "\n\nNenne je Rolle höchstens sechs Funde: was unklar ist, fehlt, nicht überzeugt oder Widerspruch auslösen würde, "
               "jeweils mit %s und einem konkreten Vorschlag, wie man es ändert. Sachlich, ohne Zuspitzung.\n"
               "Schreib zuerst zwei bis drei Sätze Gesamteindruck. Gib danach GENAU EINEN Block in dieser Form aus "
               "(gültiges JSON, nr ist die Nummer der %s oder 0 für die ganze Datei):\n"
               "<<<LESER {\"rollen\": [{\"rolle\": \"Name\", \"eindruck\": \"ein Satz\", \"funde\": "
               "[{\"nr\": 2, \"text\": \"was auffällt\", \"vorschlag\": \"was man ändert\"}]}]} LESER>>>" % (art, art))
    r = office_ki_start(vault, cfg, rel, auftrag, seiten, "frage", quellen)
    o = _oki.get(rel)
    if o:
        o.update(leser=[x["name"] for x in wahl], text="Wie Zielgruppe lesen: " + ", ".join(x["name"] for x in wahl))
        _chat_put(rel, {k: v for k, v in o.items() if k != "before"})
        r = office_ki_status(rel)
    return r


def _leser_bericht(vault, rel, out):
    """JSON-Block aus der Antwort lesen, aufräumen und den Bericht als Notiz neben der Datei ablegen (nie überschreiben)."""
    m = re.search(r"<<<LESER\s*(\{.*\})\s*LESER>>>", out, re.S)
    if not m:
        return None, out, ""
    try:
        data = json.loads(m.group(1))
    except ValueError:
        return None, out, ""
    rollen = []
    for x in (data.get("rollen") or [])[:6]:
        if not isinstance(x, dict):
            continue
        funde = []
        for f in (x.get("funde") or [])[:8]:
            if isinstance(f, dict) and str(f.get("text") or "").strip():
                try:
                    nr = max(0, int(f.get("nr") or 0))
                except (TypeError, ValueError):
                    nr = 0
                funde.append({"nr": nr, "text": str(f["text"]).strip()[:500], "vorschlag": str(f.get("vorschlag") or "").strip()[:500]})
        rollen.append({"rolle": str(x.get("rolle") or "Leser").strip()[:60], "eindruck": str(x.get("eindruck") or "").strip()[:400], "funde": funde})
    eindruck = (out[:m.start()] + out[m.end():]).strip()[-2000:]
    if not rollen:
        return None, eindruck or out, ""
    src = Path(rel)
    art = "Folie" if src.suffix.lower() in (".pptx", ".ppt", ".odp") else "Seite"
    heute = dt.date.today().isoformat()
    lines = ["---", "tags: [leserbericht]", "datei: \"[[%s]]\"" % src.name, "erstellt: %s" % heute, "---", "",
             "# Leserbericht: %s" % src.stem, "", "Zur Datei [[%s]]. Erstellt von der KI in Workplace am %s." % (src.name, dm_de(heute)), ""]
    if eindruck:
        lines += ["## Gesamteindruck", "", eindruck, ""]
    for x in rollen:
        lines += ["## " + x["rolle"], ""] + ([x["eindruck"], ""] if x["eindruck"] else [])
        for f in x["funde"]:
            lines.append("- **%s** %s%s" % ((art + " " + str(f["nr"])) if f["nr"] else "Ganze Datei", f["text"],
                                             (" Vorschlag: " + f["vorschlag"]) if f["vorschlag"] else ""))
        lines.append("")
    note = ""
    try:
        d = (vault / rel).parent
        base = "%s Leserbericht %s" % (src.stem, heute)
        tgt, n = d / (base + ".md"), 2
        while tgt.exists():
            tgt, n = d / ("%s (%d).md" % (base, n)), n + 1
        with c._write_lock:
            tgt.write_text("\n".join(lines), encoding="utf-8")
        note = tgt.relative_to(vault).as_posix()
        log_protocol("Leserbericht abgelegt: %s" % note)
    except OSError:
        traceback.print_exc()
    return rollen, eindruck, note


def dm_de(iso):
    try:
        return dt.date.fromisoformat(iso[:10]).strftime("%d.%m.%Y")
    except ValueError:
        return iso


def office_ki_done(j, p):
    rel = p["rel"]
    o = _oki.get(rel)
    if not o or o.get("id") != p.get("id"):
        return
    cfg = load_cfg()
    vault = Path(cfg["vault_path"])
    try:
        out = Path(j["log"]).read_text(encoding="utf-8", errors="ignore").strip()
    except OSError:
        out = ""
    o["ended"] = dt.datetime.now().isoformat(timespec="seconds")
    if p.get("frage"):
        if j["status"] == "failed":
            o["status"], o["msg"] = "fehler", (j.get("message") or "Fehler")[:300]
        else:
            o["status"], o["msg"] = "antwort", out[-4000:] or "Keine Antwort."
            if o.get("leser"):
                bericht, eindruck, note = _leser_bericht(vault, rel, out)
                if bericht:
                    o.update(bericht=bericht, msg=eindruck[-4000:], note=note)
        _chat_put(rel, {k: v for k, v in o.items() if k != "before"})
        ui_refresh_soon()
        return
    try:
        after = neu.file_hash(neu._safe_file(vault, rel))
    except Exception:
        after = None
    m = re.findall(r"(NICHT GEÄNDERT|GEÄNDERT):\s*(.+)", out)
    o["msg"] = m[-1][1].strip()[:400] if m else ""
    if not after:
        o["status"] = "fertig"
        o["msg"] = "Die Datei liegt nach dem Auftrag nicht mehr an ihrer Stelle. „Zurücknehmen“ stellt die Version von vorher wieder her."
    elif j["status"] == "failed" and after != o.get("before"):
        o["status"] = "fertig"
        o["msg"] = ("Der Auftrag ist abgebrochen (%s), die Datei wurde aber schon verändert. Bitte prüfen oder zurücknehmen."
                    % (j.get("message") or "Fehler")[:200])
    elif j["status"] == "failed":
        o["status"], o["msg"] = "fehler", (j.get("message") or "Fehler")[:300]
    elif after == o.get("before"):
        o["status"] = "unverändert"
        o["msg"] = o["msg"] or "Die KI hat die Datei nicht geändert."
    else:
        o["status"] = "fertig"
    # Rückgängig nur, solange die Datei noch so aussieht wie nach der KI-Änderung
    try:
        d = vault / neu.trash_rel(cfg) / o["trash"]
        rec = json.loads((d / "undo.json").read_text(encoding="utf-8"))
        for r in rec.get("restore") or []:
            r["after"] = after
        rec["ergebnis"] = o["msg"]
        if o["status"] != "fertig":
            rec["error"] = o["msg"] or o["status"]
        neu._write_record(d, rec)
    except Exception:
        traceback.print_exc()
    _chat_put(rel, {k: v for k, v in o.items() if k != "before"})
    log_protocol("KI-Änderung %s: %s%s" % (o["status"], rel, (" (" + o["msg"] + ")") if o["msg"] else ""))
    if o["status"] == "fertig":
        push_msg("Dokument geändert", "%s liegt unter „%s“.%s" % (Path(rel).name, Path(rel).parent.as_posix().replace("/", " › "), " " + o["msg"] if o["msg"] else ""), "file:" + rel)
    ui_refresh_soon()


def office_ki_status(rel):
    """Laufender Auftrag und Verlauf der Datei. Zurücknehmen nur bei Änderungen, deren Papierkorb-Eintrag noch offen ist."""
    hist = [dict(e) for e in (state_get().get("office_chat") or {}).get(rel) or []]
    cur = _oki.get(rel)
    if cur:
        for e in hist:
            if e["id"] == cur["id"]:
                e.update({k: v for k, v in cur.items() if k != "before"})
    elif hist and hist[-1].get("status") in ("wartet", "läuft"):
        hist[-1].update(status="fehler", msg="Abgebrochen, weil Workplace neu gestartet wurde.")
    cfg = load_cfg()
    base = Path(cfg["vault_path"]) / neu.trash_rel(cfg)
    for e in hist:
        e.pop("before", None)
        if e.get("trash") and e.get("status") == "fertig":
            try:
                rec = json.loads((base / e["trash"] / "undo.json").read_text(encoding="utf-8"))
                e["undone"] = bool(rec.get("undone"))
            except (OSError, ValueError):
                e["undone"] = True       # Eintrag ins Archiv verschoben oder weg: nichts mehr anzubieten
    last = hist[-1] if hist else {}
    return {"verlauf": hist, "status": last.get("status", ""), "id": last.get("id", ""),
            "merk": (state_get().get("office_merk") or {}).get(rel) or {}}


def office_quellen(vault, cfg, rel):
    """Vorschläge für Quellen: Projektnotiz, Gespräche, Dailies, andere Dateien des Projekts, Vorlagen (eigene und des Kunden)."""
    parts = rel.split("/")
    pr = c.PATHS["projects"].strip("/").split("/")
    kunde, pdir = "", ""
    if parts[:len(pr)] == pr and len(parts) > len(pr) + 1:
        kunde = parts[len(pr)]
        pdir = "/".join(parts[:len(pr) + 2]) if len(parts) > len(pr) + 2 else "/".join(parts[:len(pr) + 1])
    out, tpl = [dict(x, on=False) for x in werk_sources(cfg, kunde, pdir)], []
    seen = {x["rel"] for x in out} | {rel}
    if pdir and (vault / pdir).is_dir():
        fs = []
        for root, dirs, names in os.walk(vault / pdir):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            for nm in names:
                if nm.lower().endswith((".md", ".docx", ".pptx", ".pdf", ".xlsx", ".txt")) and not nm.startswith("~$"):
                    p = Path(root) / nm
                    fs.append((p.stat().st_mtime, p.relative_to(vault).as_posix()))
        for _, r in sorted(fs, reverse=True)[:30]:
            if r not in seen and not conversation.is_closed(vault / r):
                out.append({"rel": r, "t": Path(r).name, "typ": "Datei", "on": False})
                seen.add(r)
    st = vorlagen.status(vault, cfg, kunde)
    for key, typ in (("kunde", "Kundenvorlage"), ("own", "Vorlage")):
        for f in (st.get(key) or {}).get("files") or []:
            if f["rel"] not in seen:
                tpl.append({"rel": f["rel"], "t": f["name"], "typ": typ, "kind": f.get("kind", "")})
                out.append({"rel": f["rel"], "t": f["name"], "typ": typ, "kind": f.get("kind", ""), "on": False})
                seen.add(f["rel"])
    return {"quellen": out[:60], "vorlagen": tpl, "kunde": kunde, "leser": leser_rollen(cfg)}


def _merk_umzug(rel, von, nach):
    """Merkzettel hängen an der Foliennummer: Zieht eine Folie um, ziehen die Zettel mit."""
    def put(st):
        m = (st.get("office_merk") or {}).get(rel)
        if m:
            def neu_nr(k):
                n = int(k)
                if n == von:
                    return str(nach)
                return str(n - 1 if von < n <= nach else n + 1 if nach <= n < von else n)
            st["office_merk"][rel] = {neu_nr(k): v for k, v in m.items()}
    state_update(put)


def office_folie(vault, cfg, rel, op, nr, to=0):
    """Folien direkt ordnen (verschieben, aus- und einblenden), mit Kopie im Papierkorb und Eintrag im Verlauf."""
    f = office._file(vault, rel)
    if f.suffix.lower() != ".pptx":
        raise c.Conflict("Folien ordnen geht für .pptx.")
    if office.locked(f):
        raise c.Conflict("Die Datei ist gerade in einem anderen Programm geöffnet. Bitte dort schließen und noch einmal versuchen.")
    if (_oki.get(rel) or {}).get("status") in ("wartet", "läuft"):
        raise c.Conflict("Die KI arbeitet gerade an der Datei. Bitte kurz warten.")
    if file_frozen(vault, rel):
        raise c.Conflict(file_frozen(vault, rel))
    nr, to = int(nr), int(to or 0)
    text = {"hoch": "Folie %d eine Stelle nach vorn" % nr, "runter": "Folie %d eine Stelle nach hinten" % nr, "an": "Folie %d an Platz %d gelegt" % (nr, to),
            "aus": "Folie %d ausgeblendet" % nr, "ein": "Folie %d wieder eingeblendet" % nr}.get(op)
    if not text:
        raise c.Conflict("Unbekannte Aktion")
    n = len(office.notes(f))
    if not 1 <= nr <= n or (op == "hoch" and nr == 1) or (op == "runter" and nr == n) or (op == "an" and (not 1 <= to <= n or to == nr)):
        raise c.Conflict("Das geht mit dieser Folie nicht.")
    ziel = {"hoch": nr - 1, "runter": nr + 1, "an": to}.get(op, 0)
    now = dt.datetime.now().isoformat(timespec="seconds")
    with c._write_lock:
        folder = neu._trash_dir(vault, cfg, "Folien ordnen " + f.stem)
        copy = neu._keep_copy(vault, folder, rel)
        if ziel:
            office.slides_move(f, nr, ziel)
        else:
            office.slides_hide(f, nr, op == "aus")
        after = neu.file_hash(f)
    neu._write_record(folder, {"action": "ki-datei", "label": "Folien ordnen: " + f.name, "when": now, "changes": [], "skipped": [],
                               "copies": [{"file": copy, "path": rel}], "restore": [{"file": copy, "path": rel, "after": after}],
                               "undone": None, "error": None})
    e = {"id": secrets.token_hex(4), "at": now, "modus": "ordnen", "text": text, "seiten": [nr], "status": "fertig", "msg": "",
         "trash": folder.name, "copy": neu.trash_rel(cfg) + "/" + folder.name + "/" + copy, "quellen": []}
    if ziel:
        e["zug"] = [nr, ziel]
        _merk_umzug(rel, nr, ziel)
    _oki.pop(rel, None)
    _chat_put(rel, e)
    log_protocol("Folien geordnet: %s (%s, Sicherung: %s)" % (rel, text, folder.name))
    return office_ki_status(rel)


SPRACHEN = {"en": ("EN", "Englisch"), "fr": ("FR", "Französisch"), "es": ("ES", "Spanisch"), "it": ("IT", "Italienisch"),
            "nl": ("NL", "Niederländisch"), "pl": ("PL", "Polnisch"), "de": ("DE", "Deutsch")}


def office_uebersetzen(vault, cfg, rel, sprache):
    f = office._file(vault, rel)
    if f.suffix.lower() not in (".docx", ".pptx", ".md", ".txt"):
        raise c.Conflict("Übersetzen geht für .docx, .pptx und Notizen.")
    code, name = SPRACHEN.get(str(sprache), (None, None))
    if not code:
        raise c.Conflict("Unbekannte Sprache")
    if conversation.is_closed(f):
        raise c.Conflict("Dieses Gespräch ist für die KI gesperrt.")
    if not c.find_claude():
        raise c.Conflict("Das KI-Programm ist nicht installiert.")
    ziel = office.uebersetzt_name(f, code)
    shutil.copy2(f, ziel)
    if f.suffix.lower() == ".md" and conversation.read_note(vault, rel).head("aufnahme"):        # die Kopie ist ein eigener Text, das Gespräch mit Ton und Vorschlägen bleibt das Original
        def own(n):
            n.set_head("aufnahme", "")
            n.set_head("zusammenfassung", "")
        conversation.change_note(vault, ziel.relative_to(vault).as_posix(), own)
    zrel = ziel.relative_to(vault).as_posix()
    log_protocol("Übersetzung angelegt: %s (Kopie von %s)" % (zrel, rel))
    note_made(vault, zrel, "Übersetzung angelegt")
    prompt = office.ki_prompt(zrel, f.suffix.lower(), "Übersetze den gesamten Text dieser Datei ins %s. Fachbegriffe, Eigennamen, Zahlen und "
                              "Formatierung bleiben. Kürze nichts. Auch Tabellen, Notizen und Kopf- und Fußzeilen übersetzen." % name, [], "seite")
    office_ki_start(vault, cfg, zrel, "Übersetzen ins %s (Kopie von %s)" % (name, f.name), [], "aendern", [], prompt)
    return {"rel": zrel}


def file_back(vault, cfg, rel, vid, sure=False):
    """Früheren Stand wiederherstellen. Der jetzige bleibt als Kopie erhalten, so geht es auch wieder vorwärts."""
    f = office._file(vault, rel)
    if (_oki.get(rel) or {}).get("status") in ("wartet", "läuft"):
        raise c.Conflict("Die KI arbeitet noch an der Datei.")
    if f.suffix.lower() == ".md":
        note_save(vault, cfg, rel, file_versions.text(vault, cfg, rel, vid), f.stat().st_mtime, sure)
    else:
        if office.locked(f):
            raise c.Conflict("Die Datei ist gerade in einem anderen Programm geöffnet. Bitte dort schließen und noch einmal versuchen.")
        file_versions.replace(vault, cfg, rel, vid)
    log_protocol("Früherer Stand wiederhergestellt: " + rel)
    return {"rel": rel}


def office_merk(rel, nr, text):
    """Merkzettel an einer Seite oder Folie: nur in Workplace (Zustand), nie in der Datei."""
    nr = str(int(nr))
    text = str(text or "").strip()
    if len(text) > 5000:
        raise c.Conflict("Der Merkzettel ist zu lang (höchstens 5000 Zeichen).")

    def put(st):
        m = st.setdefault("office_merk", {}).setdefault(rel, {})
        if text:
            m[nr] = {"text": text, "at": dt.datetime.now().isoformat(timespec="minutes")}
        else:
            m.pop(nr, None)
        if not m:
            st["office_merk"].pop(rel, None)
    state_update(put)
    return (state_get().get("office_merk") or {}).get(rel) or {}


def office_ki_undo(vault, cfg, rel, eid=""):
    st = office_ki_status(rel)
    cand = [e for e in st["verlauf"] if e.get("trash") and e.get("status") == "fertig" and not e.get("undone")]
    e = next((x for x in cand if x["id"] == eid), None) if eid else (cand[-1] if cand else None)
    if not e:
        raise c.Conflict("Keine offene Sicherung zu dieser Änderung gefunden. Ältere Versionen liegen im Papierkorb.")
    if st["status"] in ("wartet", "läuft"):
        raise c.Conflict("Die KI arbeitet noch an der Datei.")
    newer = [x for x in cand if x["at"] > e["at"]]
    if newer:
        raise c.Conflict("Danach gab es noch %d KI-Änderung(en). Bitte zuerst die neueste zurücknehmen." % len(newer))
    res = neu.trash_undo(vault, cfg, e["trash"])
    if e.get("zug") and not res.get("skipped"):
        _merk_umzug(rel, e["zug"][1], e["zug"][0])
    log_protocol("KI-Änderung zurückgenommen: %s" % rel)
    return res


def werk_stand(vault, outs):
    """Stand bestellter Dokumente: {Pfad: "wartet" | "fertig" | "fehler"}. Eine Datei, die da ist und an der niemand mehr arbeitet, ist fertig."""
    res = {}
    warten = set(docs_open())
    for out in outs:
        j = c.JOBS.get("doc:" + out)
        if out in warten:
            res[out] = "wartet"
        else:
            res[out] = "fertig" if c.inside(vault, vault / out) and (vault / out).is_file() else "fehler" if j else "unbekannt"
    return res


_werk_lock, _werk_namen = threading.Lock(), {}


def werk_start(cfg, req):
    with _werk_lock:
        return _werk_start(cfg, req)


def _werk_start(cfg, req):
    bg = req.get("mode") != "app"
    # Wartende und laufende Aufträge haben ihren Dateinamen schon vergeben: zwei gleiche Aufträge dürfen sich nicht überschreiben
    belegt = docs_open()
    for o in [o for o, t in _werk_namen.items() if time.time() - t > 120]:
        del _werk_namen[o]
    belegt += list(_werk_namen)
    prompt, out = werk_prompt(cfg, dict(req, belegt=[b for b in belegt if b], **({"pdf": False} if bg else {})))
    if not bg:
        return dict(claude_open(prompt, cfg["app"].get("claude_target") or "cowork"), out=out)
    if not c.find_claude():
        raise c.Conflict("Das KI-Programm ist nicht installiert. Nimm „In der KI-App ansehen“.")
    pl = {"out": out, "prompt": prompt, "model": cfg["app"].get("doc_model") or "sonnet", "pdf": bool(req.get("pdf")), "sources": [s for s in req.get("sources") or [] if isinstance(s, str)]}
    if req.get("handy"):
        pl["handy"] = True
    _werk_namen[out] = time.time()
    enqueue("doc", pl, front=True)
    log_protocol("Dokument beauftragt: %s" % out)
    return {"ok": True, "out": out, "queued": True}

# ---------------------------------------------------------------- Unterwegs: Status und Eingang über einen Cloud-Ordner (ab 2.0.36)
_mob = {"last": 0.0, "error": "", "written": "", "took": ""}


def mobil_log(text):
    e = {"at": dt.datetime.now().isoformat(timespec="minutes"), "text": str(text)[:200]}
    state_update(lambda st: st.__setitem__("mobil_log", ([e] + list(st.get("mobil_log") or []))[:20]))
    _mob["last"] = 0.0      # Status bald neu schreiben, damit das Handy es sieht


def mobil_write(cfg, data=None, force=False):
    A = cfg["app"]
    folder = Path(A["mobil_dir"])
    data = data or _ui.get("data") or {}
    now = dt.datetime.now()
    st = named_state(Path(cfg["vault_path"]))
    try:
        projects = workplace.project_list(data)
    except Exception:
        projects = []
    jobs = [j["label"] for j in c.JOBS.values() if j.get("status") == "running"]
    text = mobil.status_md(data, ampel(), projects, st.get("wp_pinned") or [], now, st.get("mobil_log") or [], jobs)
    if mobil.write_status(folder, text, 0 if force else 600):
        _mob["written"] = now.isoformat(timespec="seconds")
    (folder / mobil.EINGANG).mkdir(exist_ok=True)
    return text


def tick_mobil(cfg, data, now):
    A = cfg["app"]
    if not A.get("mobil_on") or not A.get("mobil_dir") or cfg.get("beispiel"):
        return
    folder = Path(A["mobil_dir"])
    if not folder.is_dir():
        _mob["error"] = "Ordner nicht gefunden: %s" % folder
        return
    try:
        for f in mobil.eingang_ready(folder):
            text = mobil.read_text(f)
            if not text:
                continue
            handy_take(text)
            mobil.move_done(f)
            _mob["took"] = dt.datetime.now().isoformat(timespec="seconds")   # Logo zeigt kurz den Abgleich
            mobil_log("Diktat übernommen: „%s“" % mobil._clean(text, 60))
        if time.time() - _mob["last"] >= max(2, int(A.get("mobil_every") or 5)) * 60:
            _mob["last"] = time.time()
            mobil_write(cfg, data)
        _mob["error"] = ""
    except Exception as ex:
        _mob["error"] = str(ex)[:200]
        raise


def handy_take(text, kopf="", projekt="", spoken=""):
    """Diktat vom Handy: Rohtext in die Daily Note, Claude ordnet es ein und führt Anweisungen aus.
    kopf: Zusatz zur Überschrift, projekt: Pfad der Hauptnotiz, wenn das Diktat zu einem Projekt gehört.
    spoken: Tag der Aufnahme, wenn sie nicht von heute ist."""
    zeit = time.strftime("%H:%M:%S")
    rel = append_daily(text, "## Diktat %s%s" % (zeit, kopf))
    log_protocol("Diktat vom Handy übernommen (%s)" % rel)
    akt_log("Diktat vom Handy übernommen (%s)" % zeit[:5], "info", "note:" + rel if rel else "page:tage")   # „Öffnen“ zeigt die Daily Note
    if _claude["status"] in ("ok", "unbekannt") and c.find_claude():
        enqueue("diktat", {"pfad": rel, "zeit": zeit, "datum": dt.date.today().strftime("%d.%m.%Y"), "handy": "1"}
                | ({"projekt": projekt} if projekt else {}) | ({"spoken": spoken} if spoken else {}), front=True)
    else:
        mobil_log("Die KI ist nicht bereit. Das Diktat steht als Rohtext in der Daily Note.")
    ui_refresh_soon()
    return rel


def handy_auftraege(j, payload):
    """Liest „AUFTRAG: {…}“ aus der Antwort der KI und startet die Dokumente wie über „Dokument erstellen“.
    Gilt seit 2.0.56 für jedes Diktat (Handy und PC), damit ein eingesprochener Auftrag nicht nur als Aufgabe liegen bleibt."""
    handy = bool(payload.get("handy"))
    try:
        out = Path(j["log"]).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return
    cfg = load_cfg()
    vault = Path(cfg["vault_path"])
    projs = workplace.projects()
    low = lambda s: str(s or "").casefold().lstrip("! ").strip()
    for a in mobil.parse_auftraege(out[-20000:]):
        p = next((x for x in projs if low(x["name"]) == low(a["projekt"]) or low(x.get("title")) == low(a["projekt"])), None) if a["projekt"] else None
        kunde = (p.get("kunde") if p else "") or a["kunde"]
        tpl = vorlagen.tpl_best(vorlagen.status(vault, cfg)["own"]["files"], a["art"])
        req = {"kind": a["art"], "kunde": kunde, "project": p["name"] if p else "", "project_dir": p.get("dir") or "" if p else "",
               "title": a["titel"] or mobil.KIND_WORDS[a["art"]], "brief": a["auftrag"], "mode": "bg", "pdf": True, "handy": handy,
               "template": tpl["rel"] if tpl else "", "tpl_source": "eigene" if tpl else "ohne",
               "sources": _auf_quellen(vault, a.get("quellen")) + [s["rel"] for s in werk_sources(cfg, kunde, p.get("dir") or "" if p else "") if s.get("on")],
               "vorbilder": [v["rel"] for v in vorlagen.vorbilder(vault, a["art"], a["titel"] or a["auftrag"], kunde, 2)]}
        r = werk_start(cfg, req)
        msg = "%s beauftragt: %s" % (mobil.KIND_WORDS[a["art"]], Path(r["out"]).name)
        if handy:
            mobil_log(msg)
        else:
            akt_log("Aus dem Diktat: " + msg, "info", "werk")


def phone_meetings(j, payload):
    """Liest „TERMIN: {…}“ aus der Antwort der KI. Jeder Termin wartet als Vorschlag bei den anderen Vorschlägen aus Diktaten, eingetragen wird er erst nach dem Ja."""
    vault = Path(load_cfg()["vault_path"])
    if not payload.get("handy") or not workplace.kern_on(vault):
        return
    try:
        out = Path(j["log"]).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return
    names, items = [p["name"] for p in workplace.projects()], []
    for x in mobil.parse_meetings(out[-20000:]):
        y = conversation.clean_item("meeting", x)
        if y:
            items.append(("meeting", dict(y, project=dictation.match_project(x.get("project"), names))))
    if not items:
        return
    tid = dictation.new_id(_dict)
    try:
        n = workplace.kern_read(vault, lambda k: conversation.store(k, tid, payload["pfad"], "", items))
    finally:
        _dict_open["n"] = None
    if n:
        mobil_log("%s: %s. Übernehmen kannst du am PC, oben rechts unter „Vorschläge aus Diktaten“." % ("Terminvorschlag" if n == 1 else "%d Terminvorschläge" % n, mobil._clean(", ".join(y["title"] for _, y in items), 70)))
        push_msg("Termin vom Handy", "1 Vorschlag wartet auf dein Ja." if n == 1 else "%d Vorschläge warten auf dein Ja." % n, "dictation:" + tid, art="dictation")
        ui_refresh_soon()


def _auf_quellen(vault, qs):
    """Vom Diktat genannte Quellen (z. B. ein Transkript): nur vorhandene Dateien im Vault."""
    out = []
    for q in qs or []:
        q = str(q).strip().strip("`").replace("\\", "/")
        if not q.lower().endswith((".md", ".txt", ".vtt", ".docx", ".pdf", ".pptx", ".xlsx")):
            q += ".md"
        f = (vault / q)
        try:
            f.resolve().relative_to(vault.resolve())
        except ValueError:
            continue
        if f.is_file() and q not in out:
            out.append(q)
    return out[:6]


def mobil_status(cfg):
    A = cfg["app"]
    folder = Path(A["mobil_dir"]) if A.get("mobil_dir") else None
    wait = done = 0
    if folder and (folder / mobil.EINGANG).is_dir():
        wait = sum(1 for f in (folder / mobil.EINGANG).iterdir() if f.is_file() and f.suffix.lower() in mobil.TEXT_EXT and not f.name.startswith("."))
        dd = folder / mobil.EINGANG / mobil.DONE
        done = sum(1 for _ in dd.iterdir()) if dd.is_dir() else 0
    return {"on": bool(A.get("mobil_on")), "dir": A.get("mobil_dir") or "", "written": _mob["written"], "error": _mob["error"],
            "wait": wait, "done": done, "log": (state_get().get("mobil_log") or [])[:6]}



# ---------------------------------------------------------------- Unterwegs: Handy-App über die eigene Webadresse (ab 2.0.70)
_uw = {"spiegel_at": 0.0, "kern": "", "eingang_at": 0.0, "fehler": "", "geholt": "", "hochgeladen": "", "geraete": [], "geprueft": "",
       "koppeln": {}, "no_vault": set(), "lock": threading.Lock()}
UW_ABLAGE = unterwegs.Ablage(DATA_DIR)
_uw_ton = threading.Lock()


def uw_bereit(cfg):
    A = cfg["app"]
    return bool(A.get("unterwegs_on") and A.get("unterwegs_url"))


def uw_loop():
    """Eigener Faden: Netzaufrufe zum Webspace sollen den Planer (Erinnerungen, Vorbereitung) nie aufhalten."""
    time.sleep(15)
    try:    # Aufnahmen, die beim letzten Lauf nicht verschriftet wurden, ein zweites Mal versuchen
        ton = DATA_DIR / "unterwegs" / "ton"
        if ton.is_dir():
            for f in sorted(x for x in ton.iterdir() if x.is_file() and x.suffix.lower() != ".json"):
                uw_verschriften(f, wieder=True)
    except Exception:
        traceback.print_exc()
    while True:
        try:
            cfg = load_cfg()
            if uw_bereit(cfg) and not cfg.get("beispiel"):      # erfundene Termine nie aufs Handy schicken
                uw_tick(cfg)
        except Exception:
            traceback.print_exc()
        time.sleep(30)


def uw_tick(cfg, force=False):
    if not uw_bereit(cfg) or not _uw["lock"].acquire(blocking=force):
        return
    try:
        url, token = cfg["app"]["unterwegs_url"], UW_ABLAGE.token()
        try:
            offen = _uw["koppeln"].get("bis", 0) > time.time()
            if force or offen or time.time() - (_uw.get("sync_at") or 0) > 900:
                uw_sync(url, token)
            geraete = {k: v for k, v in UW_ABLAGE.geraete().items() if v.get("gekoppelt")}
            n = uw_eingang(cfg, url, token)
            if n or force or time.time() - _uw["spiegel_at"] >= 60:
                uw_spiegel(cfg, url, token, geraete, force or n > 0)
            _uw["fehler"] = ""
        except unterwegs.Fehler as ex:
            _uw["fehler"] = str(ex)[:240]
    finally:
        _uw["lock"].release()


def uw_sync(url, token):
    """Geräteliste vom Webspace holen und den Stand der Kopplung hier nachziehen."""
    j = unterwegs.aufruf(url, "pc_status", {}, token, timeout=15)
    am_server = {g["id"]: g for g in j.get("geraete") or []}
    for k, v in UW_ABLAGE.geraete().items():
        if k in am_server and not v.get("gekoppelt"):
            UW_ABLAGE.geraet_setzen(k, gekoppelt=True)
            _uw["kern"] = ""            # neues Handy bekommt sofort seinen Tag
            if _uw["koppeln"].get("geraet") == k:
                _uw["koppeln"] = {}
            mobil_log("Handy „%s“ gekoppelt" % (v.get("name") or "Handy"))
        elif v.get("gekoppelt") and k not in am_server:
            UW_ABLAGE.geraet_setzen(k, gekoppelt=False)
    no_vault = {k for k, g in am_server.items() if g.get("tresor") is False}
    if no_vault != _uw["no_vault"]:
        _uw["no_vault"], _uw["kern"] = no_vault, ""      # gleich neu schicken: mit Schlüssel, solange der Tresor fehlt, danach ohne
    _uw["sync_at"] = time.time()
    _uw["geprueft"] = dt.datetime.now().isoformat(timespec="seconds")
    return am_server


def uw_personen(cfg, data):
    """Aktive Kontakte für die Handy-App. None: in den Einstellungen ausgeschaltet."""
    if not cfg["app"].get("unterwegs_kontakte", True):
        return None
    try:
        r = kontakte(cfg)
        if r.get("workplace"):
            hidden = set() if cfg["app"].get("phone_private_projects") else {p["name"] for p in workplace.projects() if uw_private(p)}
            return [dict(p, projekte=[x for x in p.get("projekte") or [] if x not in hidden]) for p in r["people"] if p.get("status") != "ehemalig"]
    except Exception:
        traceback.print_exc()
    return [dict(p, org=p.get("inst") or k.get("name"), letzter=(p.get("last") or {}).get("date") if isinstance(p.get("last"), dict) else p.get("last"))
            for k in data.get("kunden") or [] for p in k.get("people") or []]      # Ordner ohne eigene Personendateien


def uw_private(p):
    """Privates Projekt: Kennzeichen „privat“ oder Ordner „Privat“. Geht nur aufs Handy, wenn es in den Einstellungen eingeschaltet ist."""
    return p.get("label") == "privat" or "privat" in {x.casefold() for x in Path(p.get("dir") or "").parts} | {str(p.get("kunde") or "").casefold()}


def uw_projects(cfg, data, pinned, now):
    """Karten aller nicht abgeschlossenen Projekte fürs Handy, gerechnet aus der Projektseite. Zählt nicht als Besuch (anders als wp_view).
    Neu gerechnet wird, wenn sich der Stand der App geändert hat, sonst alle 15 Minuten."""
    private_on = bool(cfg["app"].get("phone_private_projects"))
    mark = (_ui["built"], private_on, now.strftime("%Y-%m-%d %H"), now.minute // 15)
    if _uw.get("cards_mark") != mark:
        vault, ix, folders = Path(cfg["vault_path"]), c.LAST.get("ix"), {x.lower() for x in cfg["app"]["no_client_folders"]}
        cards = []
        for p in workplace.projects():
            if p.get("group") == "done" or uw_private(p) and not private_on:
                continue
            try:
                hit = ix.find(p["name"], "projekt") if ix else None
                meetings = ix.project_view(hit["rel"])["termine"] + [t for t in ix.kal if t["projekt"] == hit["rel"]] if hit else []
                client = str(p.get("kunde") or "")
                own = "Privat" if uw_private(p) else "" if client and client.lower() not in folders else "Intern" if p.get("label") == "intern" or client.lower() == "intern" else "Eigenes Projekt"
                cards.append(unterwegs.project_card(workplace.view(vault, cfg, p["name"], data, "", cfg.get("self_names") or []), meetings, False, now, own))
            except Exception:           # ein unlesbares Projekt hält die anderen nicht auf
                traceback.print_exc()
        _uw["cards"], _uw["cards_mark"] = cards, mark
    return [dict(x, favorit=x["id"] in pinned) for x in _uw["cards"]]


def uw_client_year(cfg):
    """Verlauf über 12 Monate je Kunde fürs Handy, aus derselben Auswertung wie am PC. Neu gerechnet wird höchstens jede Stunde und im Hintergrund,
    bis dahin gilt der letzte Stand."""
    if _an["data"] is None or time.time() - _an["at"] > 3600:
        analyse_get(cfg)
    data = _an["data"]
    return lambda name: analyse.client_year(data, name)


def uw_spiegel(cfg, url, token, geraete, force=False):
    """Tagesansicht je gekoppeltem Handy verschlüsselt hochladen: bei Änderung sofort, sonst alle 10 Minuten (zeigt „PC aktiv“)."""
    if not geraete:
        return
    data = _ui.get("data") or {}
    if not data:
        return
    now = dt.datetime.now()
    st = named_state(Path(cfg["vault_path"]))
    jobs = [j["label"] for j in c.JOBS.values() if j.get("status") == "running"]
    un = str(cfg["app"].get("user_name") or "").strip()
    try:
        hint = hint_get(cfg).get("hint")
    except Exception:
        hint = st.get("hint")
    heute = now.date().isoformat()
    fertig = sorted(({"at": j.get("ended"), "text": ("Fertig: " if j.get("status") == "done" else "Nicht fertig geworden: ") + str(j.get("label") or "")}
                     for j in list(c.JOBS.values()) if j.get("status") in ("done", "failed") and str(j.get("ended") or "")[:10] == heute),
                    key=lambda x: x["at"] or "", reverse=True)
    sp = unterwegs.spiegel(data, st.get("vorschlaege") or [], ampel(), st.get("mobil_log") or [], jobs, now, un.split()[0] if un else "",
                           hint=hint, kunde_status=st.get("kunde_status") or {}, fertig=fertig,
                           prep_on=bool(cfg["app"].get("unterwegs_vorbereitung", True)), personen=uw_personen(cfg, data),
                           projects=uw_projects(cfg, data, st.get("wp_pinned") or [], now), client_year=uw_client_year(cfg))
    kern = unterwegs.spiegel_kern(sp)
    _uw["spiegel_at"] = time.time()
    if not force and kern == _uw["kern"] and time.time() - (_uw.get("spiegel_voll") or 0) < 600:
        return
    for gid in geraete:
        key = UW_ABLAGE.schluessel(gid)
        if key:
            # Ohne Tresor bekommt das Handy seinen eigenen Schlüssel im verschlüsselten Paket und legt den Tresor beim Entsperren selbst an
            roh = json.dumps(dict(sp, device_key=unterwegs.b64u(key)) if gid in _uw["no_vault"] else sp, ensure_ascii=False).encode("utf-8")
            try:
                unterwegs.aufruf(url, "pc_spiegel", {"geraet": gid, "paket": unterwegs.verschluesseln(key, "spiegel", gid, roh)}, token)
            except unterwegs.Fehler as ex:
                if "unbekannt" in str(ex).lower():      # am Webspace nicht mehr vorhanden: hier auch als abgemeldet markieren
                    UW_ABLAGE.geraet_setzen(gid, gekoppelt=False)
                    continue
                raise
    _uw["kern"], _uw["spiegel_voll"] = kern, time.time()
    _uw["hochgeladen"] = now.isoformat(timespec="seconds")


def uw_eingang(cfg, url, token):
    """Pakete vom Handy holen, entschlüsseln, verarbeiten, quittieren. Gibt die Zahl verarbeiteter Pakete zurück."""
    try:
        unterwegs._aead()
    except RuntimeError as ex:      # ohne Entschlüsselung bliebe jede Nachricht unlesbar und ginge verloren
        raise unterwegs.Fehler(str(ex)) from ex
    j = unterwegs.aufruf(url, "pc_eingang", {}, token)
    n = 0
    for p in j.get("pakete") or []:
        gid, pid = p["geraet"], p["id"]
        key = UW_ABLAGE.schluessel(gid)
        if not key:
            continue        # Gerät hier unbekannt (z. B. anderer PC): liegen lassen
        blob = unterwegs.aufruf(url, "pc_holen", {"geraet": gid, "id": pid}, token, timeout=90)["paket"]
        try:
            d = unterwegs.eingang_lesen(key, gid, blob)
        except Exception as ex:
            mobil_log("Nachricht vom Handy nicht lesbar und verworfen (%s)" % str(ex)[:80])
            unterwegs.aufruf(url, "pc_quittung", {"geraet": gid, "id": pid}, token)
            continue
        kennung = d["msg_id"] or pid
        if not UW_ABLAGE.angenommen(kennung):
            try:
                uw_verarbeiten(cfg, gid, pid, d)
            except Exception as ex:
                traceback.print_exc()
                wo = uw_aufheben(pid, d)
                mobil_log("Vom Handy nicht übernommen: %s%s" % (str(ex)[:120], wo))
            UW_ABLAGE.annehmen(kennung)
        unterwegs.aufruf(url, "pc_quittung", {"geraet": gid, "id": pid}, token)
        UW_ABLAGE.geraet_setzen(gid, zuletzt=dt.datetime.now().isoformat(timespec="minutes"))
        _uw["geholt"] = dt.datetime.now().isoformat(timespec="seconds")
        _mob["took"] = _uw["geholt"]            # Logo zeigt kurz den Abgleich
        n += 1
    if n:
        ui_refresh_soon()
    return n


def uw_aufheben(pid, d):
    """Text oder Ton, der nicht in die Daily Note kam, im Datenordner aufheben. Gibt den Hinweis fürs Protokoll zurück."""
    if d["typ"] not in ("text", "audio"):
        return ""
    ordner = DATA_DIR / "unterwegs" / "ton" / "beiseite"
    ordner.mkdir(parents=True, exist_ok=True)
    if d["typ"] == "text":
        (ordner / (pid + ".txt")).write_text(d["text"], encoding="utf-8")
    else:
        (ordner / (pid + d["endung"])).write_bytes(d["ton"])
    return ". Die Nachricht liegt im Datenordner unter unterwegs/ton/beiseite."


def uw_verarbeiten(cfg, gid, pid, d):
    vault = Path(cfg["vault_path"])
    typ = d["typ"]
    if typ == "text":
        if d["text"]:
            uw_text(d, d["text"])
        return
    if typ == "audio":
        ordner = DATA_DIR / "unterwegs" / "ton"
        ordner.mkdir(parents=True, exist_ok=True)
        f = ordner / ("%s%s" % (pid, d["endung"]))
        f.write_bytes(d["ton"])
        f.with_suffix(".json").write_text(json.dumps({k: d.get(k) for k in ("zweck", "termin", "kunde", "projekt", "person", "at")}, ensure_ascii=False), encoding="utf-8")
        mobil_log("Aufnahme vom Handy angekommen (%s s), wird verschriftet" % (d.get("dauer") or "?"))
        threading.Thread(target=uw_verschriften, args=(f,), daemon=True).start()
        return
    if typ == "hinweis":
        st = state_get()
        h = st.get("hint") or {}
        if d["mode"] == "task" and h.get("k") == d["k"] and h.get("task"):
            r = radar_task(cfg, {"project": h.get("proj") or "", "text": h["task"]})
            mobil_log("Aufgabe aus dem Tageshinweis angelegt in %s: %s" % (r.get("where") or "der Daily Note", mobil._clean(h["task"], 60)))
            d["tid"] = r.get("tid")
        tageshinweis_set({"k": d["k"], "mode": d["mode"], "tid": d.get("tid")})
        if d["mode"] != "task":
            mobil_log("Tageshinweis: " + ("in 7 Tagen wieder" if d["mode"] == "later" else "passt so"))
        _uw["kern"] = ""
        return
    if typ == "erledigt":
        r, today = d.get("ref") or {}, dt.date.today()
        try:
            ziel = d.get("ziel") or "done"
            task_act(cfg, [r], ziel, d.get("art") == "zusage")
            day = c.next_workday(today) if ziel == "tomorrow" else None
            mobil_log({"tomorrow": day and "Geplant für %s %s: " % (DAYNAMES[day.weekday()], day.strftime("%d.%m.")), "next": "Auf nächste Woche verschoben: "}.get(d.get("ziel"), "Abgehakt vom Handy: ")
                      + mobil._clean(d.get("text"), 70))
        except c.Conflict:
            mobil_log("Nicht abgehakt, die Aufgabe hat sich inzwischen geändert: %s" % mobil._clean(d.get("text"), 60))
        return
    if typ == "vorschlag":
        mode = d.get("mode") if d.get("mode") in ("ok", "task") else "no"
        v = next((x for x in state_get().get("vorschlaege") or [] if x["id"] == str(d.get("id") or "")), None)
        r = vs_set(cfg, {"ids": [str(d.get("id") or "")], "mode": mode})
        was = {"ok": "Vorschlag übernommen", "task": "Vorschlag als Aufgabe gespeichert", "no": "Vorschlag verworfen"}[mode]
        mobil_log("%s: %s" % (was if r.get("n") else "Vorschlag nicht übernommen (%s)" % (r.get("errors") or ["schon erledigt"])[0], mobil._clean((v or {}).get("titel") or "", 60)))
        _uw["kern"] = ""
        return
    if typ in ("news", "event"):
        uw_horizon(cfg, d)
        return
    if typ == "favorit":
        if not any(p["name"] == d["projekt"] for p in workplace.projects()):
            raise c.Conflict("Das Projekt „%s“ gibt es nicht mehr" % mobil._clean(d["projekt"], 60))
        wp_act(cfg, {"op": "pin_project", "project": d["projekt"], "off": not d["an"]})
        mobil_log("%s: %s" % ("Als Favorit markiert" if d["an"] else "Kein Favorit mehr", mobil._clean(d["projekt"], 60)))
        _uw["kern"] = ""
        return
    if typ == "vorbereiten":
        e = d.get("termin") or {}
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", str(e.get("start") or "")[:16]):
            raise c.Conflict("Termin ungültig")
        state_update(lambda st: st.get("prep_fail", {}).pop(ev_key(e), None))
        enqueue("prep", {"event": {k: e.get(k) for k in ("start", "end", "title", "loc", "project", "persons", "kunde")}, "renew": False}, front=True)
        mobil_log("Vorbereitung beauftragt: %s" % mobil._clean(e.get("title"), 60))


def uw_horizon(cfg, d):
    """News und Events vom Handy: Das Handy nennt nur die Kennung, alles andere steht im eigenen Bestand."""
    data = ui_get() or {}
    if d["typ"] == "news":
        n = next((x for x in data.get("newsAll") or [] if unterwegs.news_ref(x) == d["ref"]), None)
        if not n:
            raise c.Conflict("Die Meldung „%s“ steht nicht mehr in deinen News" % d.get("titel", ""))
        if d["op"] == "task":
            radar_task(cfg, {"text": ("Meldung prüfen: %s %s" % (n["title"], n.get("link") or "")).strip()})
            mobil_log("Aufgabe aus einer Meldung angelegt: " + mobil._clean(n["title"], 60))
        else:
            c.news_keep(Path(cfg["vault_path"]), {"title": n["title"], "source": n.get("via") or n.get("source") or "", "date": n.get("date"), "link": n.get("link") or ""})
            mobil_log("Meldung in der Inbox gemerkt: " + mobil._clean(n["title"], 60))
    else:
        e = next((x for x in data.get("evAll") or [] if unterwegs.event_ref(x) == d["ref"]), None)
        if not e:
            raise c.Conflict("„%s“ steht nicht mehr in deinen Events" % d.get("titel", ""))
        if d["op"] == "task":
            tag = lambda iso: "%s.%s.%s" % (iso[8:10], iso[5:7], iso[:4])
            wann = "" if e.get("open") else " am " + tag(e["von"])
            radar_task(cfg, {"text": "Veranstaltung prüfen: %s%s%s" % (e["title"], wann, " (%s)" % e["ort"] if e.get("ort") else "")})
            mobil_log("Aufgabe zu einer Veranstaltung angelegt: " + mobil._clean(e["title"], 60))
        else:
            event_act(cfg, {"op": "status", "id": e["id"], "status": d["status"]} if e.get("id") else {"op": "status", "event": e, "status": d["status"]})
            wort = {"interessant": "Interessant", "dabei": "Dabei", "nein": "Ausgeblendet", "": "Status entfernt"}[d["status"]]
            mobil_log("%s: %s" % (wort, mobil._clean(e["title"], 70)))
    _uw["kern"] = ""


def uw_karte(d):
    """Überschrift mit Verweis auf die Kontaktkarte, damit die Notiz dort erscheint. Leer, wenn die Karte fehlt oder der Name mehrfach vorkommt."""
    art, name = ("person", d["person"]) if d.get("person") else ("organisation", d["kunde"])
    ix = ix_now(load_cfg())
    if not ix or art == "person" and sum(p["name"].casefold() == name.casefold() for p in ix.people()) > 1:
        return ""
    hit = ix.find(name, art)
    return " · %s %s\n\nKontakt: [[%s|%s]]" % ("Kontakt" if art == "person" else "Kunde", name[:120], hit["rel"][:-3], hit["name"]) if hit else ""


def uw_project(name):
    """Projekt zum Namen aus dem Handy-Paket. Dort stehen lange Namen gekürzt: Passt der gekürzte Name zu mehreren Projekten, gilt keins."""
    hits = [p for p in workplace.projects() if name and p["name"] == name] or [p for p in workplace.projects() if name and unterwegs._kurz(p["name"], 60) == name]
    return hits[0] if len(hits) == 1 else None


def uw_project_head(p):
    """Zusatz zur Überschrift des Diktats: ordnet die Notiz dem Projekt zu."""
    return " · Projekt %s\n\nProjekt: [[%s|%s]]" % (p["name"][:80], p["path"][:-3], p["name"])


def uw_spoken(at):
    """Tag der Aufnahme als TT.MM.JJJJ, wenn der PC sie erst an einem späteren Tag bekommt. Sonst leer, dann gilt heute."""
    try:
        day = dt.datetime.fromisoformat(str(at or "").replace("Z", "+00:00")).astimezone().date()
    except ValueError:
        return ""
    return day.strftime("%d.%m.%Y") if dt.timedelta(0) < dt.date.today() - day < dt.timedelta(days=60) else ""


def uw_text(d, text):
    """Text vom Handy (getippt oder verschriftet) je nach Zweck ablegen. Alles landet in der Daily Note von heute;
    die KI ordnet es dort ein und überträgt Gesprächsnotizen ins Projekt (Ablauf wie beim Diktat)."""
    zweck, t = d.get("zweck") or "diktat", d.get("termin") or {}
    text = str(text or "").strip()
    if not text:
        return ""
    if zweck == "merken":
        r = lern_merk("Merk dir: " + text, "Handy")
        if r:
            mobil_log("Gemerkt: " + mobil._clean(r, 90))
            return ""
    vor = kopf = projekt = ""
    if zweck == "notiz" and t:
        zeit = ("%s.%s. %s Uhr" % (t["start"][8:10], t["start"][5:7], t["start"][11:16])) if re.match(r"\d{4}-\d\d-\d\dT\d\d:\d\d", t.get("start") or "") else ""
        teile = [x for x in (("Projekt " + t["projekt"]) if t.get("projekt") else "", ("Kunde " + t["kunde"]) if t.get("kunde") else "",
                             ("mit " + ", ".join(t["personen"])) if t.get("personen") else "") if x]
        vor = "Gesprächsnotiz zum Termin „%s“%s%s. Bitte als Gespräch einordnen und ins Projekt übertragen." % (
            t.get("titel") or "Termin", (" am " + zeit) if zeit else "", (" (" + ", ".join(teile) + ")") if teile else "")
        p = uw_project(t.get("projekt"))
        if p:
            kopf, projekt = uw_project_head(p), p["path"]
    elif zweck == "notiz" and d.get("projekt"):
        p = uw_project(d["projekt"])
        if p:
            kopf, projekt = uw_project_head(p), p["path"]
        else:           # inzwischen umbenannt oder archiviert: nichts verlieren, die KI sucht das passende
            vor = "Notiz zum Projekt „%s“. Bitte im passenden Projekt einordnen." % d["projekt"]
    elif zweck == "notiz" and (d.get("person") or d.get("kunde")) and (karte := uw_karte(d)):
        kopf = karte
    elif zweck == "notiz" and d.get("person"):
        vor = "Notiz zu %s%s. Bitte bei der Person und, wenn erkennbar, im passenden Projekt einordnen." % (
            d["person"], (" (%s)" % d["kunde"]) if d.get("kunde") else "")
    elif zweck == "notiz" and d.get("kunde"):
        vor = "Notiz zum Kunden %s. Bitte beim Kunden und im passenden Projekt einordnen." % d["kunde"]
    elif zweck == "auftrag":
        vor = "Auftrag für ein Dokument:"
    elif zweck == "abschluss":
        vor = "Tagesabschluss:"
    spoken = uw_spoken(d.get("at"))
    rel = handy_take((vor + "\n\n" + text) if vor else text, kopf, projekt, **({"spoken": spoken} if spoken else {}))
    was = {"notiz": "Notiz", "auftrag": "Auftrag", "abschluss": "Tagesabschluss", "merken": "Merk dir (als Notiz)"}.get(zweck, "Diktat")
    zu = d.get("projekt") or d.get("person") or ""
    mobil_log("%s%s in Daily Note %s abgelegt: „%s“" % (was, (" zu " + mobil._clean(zu, 40)) if zweck == "notiz" and zu and not t else "", Path(rel).stem, mobil._clean(text, 60)))
    _uw["kern"] = ""            # Handy soll das Ergebnis bald sehen
    return rel


def uw_ton_lesen(f):
    """Aufnahme vom Handy (m4a, webm, ogg) in 16-kHz-Mono für die Spracherkennung. Eigene Dekodierung, weil
    faster-whisper beim Öffnen Schalter an PyAV übergibt, die neuere PyAV-Versionen nicht mehr kennen."""
    import av
    import numpy as np
    teile = []
    rs = av.audio.resampler.AudioResampler(format="s16", layout="mono", rate=16000)

    def nimm(x):
        for fr in (x if isinstance(x, (list, tuple)) else [x] if x is not None else []):
            teile.append(fr.to_ndarray().reshape(-1))
    with av.open(str(f)) as cont:
        st = next((s for s in cont.streams if s.type == "audio"), None)
        if st is None:
            raise ValueError("Die Aufnahme enthält keinen Ton")
        for frame in cont.decode(st):
            frame.pts = None
            nimm(rs.resample(frame))
        try:
            nimm(rs.resample(None))
        except Exception:
            pass
    if not teile:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(teile).astype(np.float32) / 32768.0


def uw_verschriften(f, wieder=False):
    """Ton vom Handy mit der eingebauten Spracherkennung in Text verwandeln und wie ein Handy-Diktat einordnen."""
    try:
        cfg = load_cfg()
        name = cfg["app"]["whisper_model"]
        with _uw_ton:       # eigene Sperre: das Diktat am PC (REC) soll nicht auf das Handy warten
            model = REC.model if REC.model is not None and REC.model_name == name else None
            if model is None:
                from faster_whisper import WhisperModel
                model = WhisperModel(name, device="cpu", compute_type="int8", download_root=str(DATA_DIR / "models"))
                if REC.model is None:
                    REC.model, REC.model_name = model, name
            voc = whisper_vocab(cfg) if cfg["app"].get("whisper_vocab", True) else ""
            segs, _ = model.transcribe(uw_ton_lesen(f), language=ui_lang(), vad_filter=True, beam_size=5,
                                           initial_prompt=("Notiz auf Deutsch. Namen: " + voc + ".") if voc else None)
            text = " ".join(s.text.strip() for s in segs).strip()
        if not text:
            mobil_log("Im Diktat vom Handy war nichts zu verstehen. Die Aufnahme liegt im Datenordner unter unterwegs/ton%s." % ("/beiseite" if wieder else ""))
            if wieder:
                uw_beiseite(f)
            return
        meta = {}
        try:
            meta = json.loads(f.with_suffix(".json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
        uw_text(meta if isinstance(meta, dict) else {}, text)
        for x in (f, f.with_suffix(".json")):
            try:
                x.unlink()          # Text steht jetzt in der Daily Note; Ton und Angaben werden nicht mehr gebraucht
            except OSError:
                pass
    except Exception as ex:
        traceback.print_exc()
        mobil_log("Diktat vom Handy nicht verschriftet (%s). Die Aufnahme liegt im Datenordner unter unterwegs/ton%s." % (str(ex)[:80], "/beiseite" if wieder else ""))
        if wieder:
            uw_beiseite(f)


def uw_beiseite(f):
    """Nach dem zweiten erfolglosen Versuch: Aufnahme beiseitelegen, damit sie nicht bei jedem Start wieder versucht wird."""
    try:
        d = f.parent / "beiseite"
        d.mkdir(exist_ok=True)
        os.replace(f, d / f.name)
        if f.with_suffix(".json").exists():
            os.replace(f.with_suffix(".json"), d / f.with_suffix(".json").name)
    except OSError:
        pass


def uw_status(cfg, pruefen=False):
    A = cfg["app"]
    lokal = UW_ABLAGE.geraete()
    out = {"on": bool(A.get("unterwegs_on")), "url": A.get("unterwegs_url") or "", "fehler": _uw["fehler"], "geholt": _uw["geholt"],
           "hochgeladen": _uw["hochgeladen"], "geprueft": _uw["geprueft"], "paket": str(DATA_DIR / "unterwegs" / "Webspace"),
           "geraete": [{"id": k, "name": v.get("name"), "seit": v.get("seit"), "zuletzt": v.get("zuletzt"), "gekoppelt": bool(v.get("gekoppelt"))}
                       for k, v in lokal.items()], "server": None, "krypto": True}
    try:
        unterwegs._aead()
    except RuntimeError:
        out["krypto"] = False
    if pruefen and A.get("unterwegs_url"):
        try:
            am_server = uw_sync(A["unterwegs_url"], UW_ABLAGE.token())
            out["server"] = {"ok": True}
            _uw["fehler"] = ""
            out["geraete"] = [dict(g, gekoppelt=g["id"] in am_server, wartet=(am_server.get(g["id"]) or {}).get("wartet", 0), tresor=(am_server.get(g["id"]) or {}).get("tresor")) for g in out["geraete"]]
        except unterwegs.Fehler as ex:
            out["server"] = {"ok": False, "fehler": str(ex)}
    return out


def uw_paket(cfg):
    url = cfg["app"].get("unterwegs_url") or ""
    if not url:
        raise c.Conflict("Bitte zuerst die Webadresse eintragen und speichern, z. B. https://unterwegs.example.org")
    r = unterwegs.paket_bauen(APP_DIR, DATA_DIR / "unterwegs", url, UW_ABLAGE.token(), VERSION)
    log_protocol("Webspace-Paket für die Handy-App erstellt: %s" % r["zip"])
    os_open(r["ordner"])
    return r


def uw_koppeln(cfg, name):
    url = cfg["app"].get("unterwegs_url") or ""
    if not url:
        raise c.Conflict("Bitte zuerst die Webadresse eintragen und speichern.")
    name = re.sub(r"\s+", " ", name).strip()[:40] or "Handy"
    token = UW_ABLAGE.token()
    try:
        uw_sync(url, token)
    except unterwegs.Fehler as ex:
        raise c.Conflict("Keine Verbindung zum Webspace: %s" % ex)
    # offene, nie abgeschlossene Kopplungen aufräumen
    for k, v in UW_ABLAGE.geraete().items():
        if not v.get("gekoppelt") and not v.get("zuletzt") and k != _uw["koppeln"].get("geraet"):
            UW_ABLAGE.geraet_weg(k)
    gid, key = UW_ABLAGE.geraet_neu(name)
    code = unterwegs.code_neu()
    slot, paket, pruef = unterwegs.koppel_paket(code, gid, key, name, url)
    try:
        unterwegs.aufruf(url, "pc_koppeln", {"slot": slot, "geraet": gid, "name": name, "pruefwert": pruef, "paket": paket}, token)
    except unterwegs.Fehler as ex:
        UW_ABLAGE.geraet_weg(gid)
        raise c.Conflict("Kopplung nicht möglich: %s" % ex)
    link = url + "/#k=" + code
    _uw["koppeln"] = {"geraet": gid, "bis": time.time() + unterwegs.KOPPELN_MIN * 60}
    log_protocol("Handy-App: Kopplung für „%s“ gestartet" % name)
    return {"ok": True, "code": code, "link": link, "qr": unterwegs.qr_svg(link), "geraet": gid, "minuten": unterwegs.KOPPELN_MIN}


def uw_weg(cfg, gid):
    if not re.fullmatch(r"[a-f0-9]{16}", gid):
        raise c.Conflict("Ungültiges Gerät")
    url = cfg["app"].get("unterwegs_url") or ""
    if url:
        try:
            with _uw["lock"]:
                while uw_eingang(cfg, url, UW_ABLAGE.token()):       # Wartendes vorher abholen (je Abruf 50), danach fehlt der Schlüssel
                    pass
        except Exception:
            traceback.print_exc()
        try:
            unterwegs.aufruf(url, "pc_geraet_weg", {"geraet": gid}, UW_ABLAGE.token())
        except unterwegs.Fehler as ex:
            raise c.Conflict("Abmelden am Webspace nicht möglich: %s" % ex)
    name = (UW_ABLAGE.geraete().get(gid) or {}).get("name") or "Handy"
    UW_ABLAGE.geraet_weg(gid)
    log_protocol("Handy-App: Gerät „%s“ abgemeldet" % name)
    return uw_status(cfg)

# ---------------------------------------------------------------- Workplace (ab 1.9.0)
FILE_TOKEN = secrets.token_hex(16)    # Vorschau-Dateien nur für die eigene Oberfläche (andere Webseiten kennen den Wert nicht)


def wp_view(cfg, name):
    vault = Path(cfg["vault_path"])
    # Während Claude im Hintergrund schreibt, baut sich der Stand laufend neu. Dann nicht warten, sondern den letzten Stand zeigen,
    # sonst hakt der Wechsel zwischen Projekten.
    busy = any(j.get("status") == "running" for j in c.JOBS.values())
    data = ui_fresh(1.5 if busy else 60) or {}
    st = state_get()
    key = entry_key(vault, name)
    last = (st.get("wp_visit") or {}).get(key, "")
    v = workplace.view(vault, cfg, name, data, last, cfg.get("self_names") or [])
    now = dt.datetime.now().isoformat(timespec="minutes")

    def visited(s):
        vis = s.setdefault("wp_visit", {})
        # Besuch erst nach 30 Minuten neu zählen: ein Neuladen soll „Seit deinem letzten Besuch“ nicht leeren
        if not vis.get(key) or vis[key] < (dt.datetime.now() - dt.timedelta(minutes=30)).isoformat(timespec="minutes"):
            vis[key] = now
        rec = [x for x in s.get("wp_recent", []) if x != key]
        s["wp_recent"] = [key] + rec[:11]
    state_update(visited)
    v["job"] = next((j["label"] for j in c.JOBS.values() if j["status"] == "running"), "")
    try:
        k = workplace.kern_of(vault)
        if k:
            with k:
                _, r = k.find(name, "projekt")
                v["nr"] = K.nr_label("projekt", r) if r else ""
    except Exception as ex:      # Nummer ist nur Anzeige
        print("Projektnummer:", ex)
    return v


def wp_list(cfg):
    data = ui_fresh(1.5 if any(j.get("status") == "running" for j in c.JOBS.values()) else 60) or {}
    st = named_state(Path(cfg["vault_path"]))
    pl = workplace.project_list(data)
    have = {p["name"] for p in pl}   # nach einem Wechsel des Arbeitsbereichs nur Projekte, die es hier gibt
    return {"projects": pl, "recent": [n for n in st.get("wp_recent", []) if n in have][:8], "pinned": st.get("wp_pinned", []), "fill": fill_status(Path(cfg["vault_path"])),
            "kunden": sorted({k["name"] for k in data.get("kunden") or []} | _kern_orgs(cfg), key=str.lower)}


def _kern_orgs(cfg):
    """Alle Organisationen aus der Datenbank, auch ohne Projekt (für „Neues Projekt“ › Kunde)."""
    try:
        k = workplace.kern_of(Path(cfg["vault_path"]))
        if not k:
            return set()
        try:
            return {r["name"] for r in k.rows("organisation") if r.get("name")}
        finally:
            k.close()
    except Exception:
        return set()


def head_changed(vault, name, label, key, save):
    """One line in the head of the project note changes. The log of the project notes the old and the new text."""
    rel = workplace.project(name)["path"]
    read = lambda: str(c.frontmatter(c.read(c.safe_path(vault, rel)) or "")[0].get(key) or "")
    was, r = read(), save(rel)
    if workplace.kern_on(vault):
        with workplace.kern_of(vault) as k:
            pid = (k.find(name, "projekt")[1] or {}).get("id")
            if pid:
                project_plan.note_log(k, pid, label, was, read())
    return r


def event_ignore(title, off=False):
    """„Ignorieren“ on the project page: all appointments with exactly this title count as optional from now on. off takes it back.
    The setting „optional_meetings“ is the only place where this stands, the calendar itself stays as it is."""
    if not c.title_key(title):
        raise c.Conflict("Der Termin hat keinen Titel.")
    with _ignore_lock:
        old = [str(x).strip() for x in (load_cfg().get("app") or {}).get("optional_meetings") or [] if str(x).strip()]
        fit = [x for x in old if c.optional_rules(title, [x.lower()])]
        if off and fit:
            save_cfg_patch({"optional_meetings": [x for x in old if x not in fit]})
        elif not off and not fit:
            save_cfg_patch({"optional_meetings": old + ["=" + re.sub(r"\s+", " ", title).strip()]})
    return not off


_ignore_lock = threading.Lock()


def wp_act(cfg, req):
    vault = Path(cfg["vault_path"])
    op = req.get("op")
    s = lambda k: str(req.get(k) or "")
    if op == "fill_all":                    # alle laufenden Projekte, die noch leer sind
        return {"n": plan_fill(vault, fill_status(vault)["names"])}
    if op == "task_add":
        r = workplace.task_add(vault, cfg, workplace.project(s("project"))["path"], s("text"), s("due"))
    elif op == "task_edit" and workplace.kern_on(vault):
        data = {f: s(x) for f, x in (("text", "text"), ("frist", "due")) if req.get(x) is not None}
        return {"undo": task_db(cfg, lambda k: tasks_note.change(vault, cfg, k, [(tasks_note.tid_of(req), data)]))}
    elif op == "task_edit":
        r = workplace.task_edit(vault, cfg, s("path"), req.get("line"), s("raw"), None if req.get("text") is None else s("text"), req.get("due") if "due" in req else None)
    elif op == "task_delete" and workplace.kern_on(vault):
        return {"undo": task_db(cfg, lambda k: tasks_note.delete(vault, cfg, k, [tasks_note.tid_of(req)]))}
    elif op == "task_delete":
        r = workplace.task_delete(vault, cfg, s("path"), req.get("line"), s("raw"))
    elif op == "pin":
        rel = workplace.project(s("project"))["path"]
        was = workplace.pin_of(vault, s("project"), c.read(c.safe_path(vault, rel)) or "")
        pin, seen = {f: s(f) for f in ("ziel", "kern", "notiz")}, req.get("was") or {}      # was: so stand es beim Öffnen des Dialogs
        for f, t in (("ziel", "Ziel des Projekts"), ("kern", "Kernbotschaft"), ("notiz", "Aktueller Stand")):
            if f in seen and pin_lines(pin[f]) == pin_lines(seen[f]):
                pin[f] = was[f]              # nicht angefasst: Es gilt, was inzwischen gespeichert ist
            elif f in seen and not req.get("sure") and pin_lines(was[f]) not in (pin_lines(seen[f]), pin_lines(pin[f])):
                raise c.Conflict("„%s“ wurde inzwischen an anderer Stelle geändert. Noch einmal speichern ersetzt die fremde Änderung." % t)
        if workplace.kern_on(vault):         # Ziel und Stand stehen in der Datenbank, die Notiz zeigt sie
            def put(k):
                pid = project_plan.project_id(k, s("project"))
                if pin_lines(pin["ziel"]) != pin_lines(was["ziel"]):
                    project_plan.save(k, pid, "project_plan", {"objective": pin["ziel"]}, text="Ziel des Projekts geändert: " + s("project"))
                project_plan.note_log(k, pid, "Kernbotschaft", was["kern"], pin["kern"])
                project_plan.set_state(k, pid, pin["notiz"])
                return {"changed": True}
            if pin["kern"].strip() != was["kern"].strip():
                now = workplace.read_pin(c.read(c.safe_path(vault, rel)) or "")
                workplace.pin_save(vault, cfg, rel, now["ziel"], pin["kern"], now["notiz"])
            r = workplace.kern_write(vault, cfg, put)
        else:
            r = workplace.pin_save(vault, cfg, rel, pin["ziel"], pin["kern"], pin["notiz"])
    elif op == "note_new":
        r = workplace.note_new(vault, cfg, s("project"), s("title"), s("kind") or "gespraech", s("text"),
                               [x for x in req.get("persons") or [] if isinstance(x, str)])
    elif op == "project_new":
        r = workplace.project_new(vault, cfg, s("kunde"), s("name"), s("ziel"))
    elif op == "project_status":
        r = workplace.project_status(vault, cfg, workplace.project(s("project"))["path"], s("status"))
    elif op == "project_label":
        r = head_changed(vault, s("project"), "Kennzeichen", "kennzeichen", lambda rel: workplace.project_label(vault, cfg, rel, s("label")))
    elif op == "project_role":
        r = head_changed(vault, s("project"), "Deine Rolle", "meine_rolle", lambda rel: workplace.project_role(vault, cfg, rel, s("role")))
    elif op == "daily_add":
        p_ = workplace.project(s("project"))
        text = s("text").strip()
        if not text:
            raise c.Conflict("Der Text fehlt.")
        rel = daily_today()["path"]
        r = dict(quellen._edit(vault, cfg, rel, "Daily Note: " + p_["name"], lambda L: workplace.daily_eintrag(L, p_["name"], text, workplace.projekt_datei(p_))), path=rel)
    elif op == "kunde_new":
        r = workplace.kunde_new(vault, cfg, s("name"), req.get("fields"))
    elif op == "trash":
        why = "" if s("path").startswith(("Personen/", "Organisationen/")) else file_frozen(vault, s("path")) or filing.guard(s("path"))      # Kontakte löscht die Seite über ihre Datei
        if why:
            raise c.Conflict("Bleibt liegen: " + why)
        r = workplace.trash_move(vault, cfg, s("path"), s("label"))
    elif op == "project_delete":
        r = workplace.project_delete(vault, cfg, s("project"))
    elif op == "person_add":
        r = workplace.person_add(vault, cfg, s("kunde"), s("name"), s("funktion"), s("project"))
    elif op == "person_edit":
        r = workplace.person_edit(vault, cfg, s("name"), s("funktion"), s("kunde"))
    elif op == "person_remove":
        r = workplace.person_remove(vault, cfg, s("kunde"), s("name"), s("project"))
    elif op == "link_add":
        r = workplace.link_add(vault, cfg, workplace.project(s("project"))["path"], s("title"), s("url"))
    elif op == "search":
        return workplace.search(vault, workplace.project(s("project"))["dir"], s("q"))
    elif op == "open_vault":      # Vault oder einen Ordner darin im Explorer zeigen, eine Datei (PDF, E-Rechnung, Nachweis) mit ihrem Programm öffnen
        d = (vault / s("rel")).resolve() if s("rel") else vault.resolve()
        d.relative_to(vault.resolve())
        if not d.exists():
            raise c.Conflict("Datei oder Ordner nicht gefunden: " + str(d))
        if d.is_file() and d.suffix.lower() in RUNS:
            raise c.Conflict("Programme und Skripte öffnet work/place nicht: " + d.name)
        opened = os_open(d)
        return {"ok": True, "abs": str(d), "opened": opened}
    elif op == "open_tpl":        # Vorlagenordner (eigener oder der einer Organisation) im Explorer bzw. Finder zeigen, beim ersten Mal anlegen
        d = vault / (client_templates(cfg, s("org")) if s("org") else vorlagen.own_dir(vault, cfg))
        if not c.inside(vault, d):
            raise c.Conflict("Ablage nur innerhalb des Vaults möglich.")
        d.mkdir(parents=True, exist_ok=True)
        opened = os_open(d)
        return {"ok": True, "abs": str(d), "opened": opened}
    elif op == "event_ignore":
        r = {"ok": True, "ignored": event_ignore(s("title"), bool(req.get("off")))}
    elif op == "pin_project":
        nm = entry_key(vault, s("project"))
        state_update(lambda st: st.__setitem__("wp_pinned", ([x for x in st.get("wp_pinned", []) if x != nm] + ([] if req.get("off") else [nm]))[-200:]))      # Favoriten; kleine Grenze würde still die ältesten verlieren
        r = {"ok": True}
    else:
        raise c.Conflict("Unbekannte Aktion")
    ui_refresh_soon()
    return r


def pruefung(cfg):
    """Konsistenzprüfung: Datenbank, Aufgaben, Termine, Verweise in den Notizen. Ändert nichts; je Fund steht unter „tun“,
    was ein Klick reparieren kann."""
    vault = Path(cfg["vault_path"])
    kern = workplace.kern_on(vault)
    if kern:            # zuerst die Datei selbst: Ist sie beschädigt, helfen die übrigen Prüfungen nicht weiter
        try:
            with K.Kern(vault) as k:
                k.db.execute("SELECT count(*) FROM protokoll").fetchone()
                heil = [x[0] for x in k.db.execute("PRAGMA quick_check(3)")]
            schaden = "" if heil == ["ok"] else "; ".join(heil)
        except sqlite3.DatabaseError as ex:
            schaden = str(ex)
        if schaden:
            return {"workplace": True, "kern": True, "beschaedigt": True, "summary": {"anzahl": {}, "aufgaben": 0}, "zeit": pruef_merken([{"art": "db"}], True),
                    "issues": [{"art": "db", "text": "Die Datenbankdatei ist beschädigt: " + schaden[:200], "rel": "", "line": None, "target": None,
                                "tun": {"op": "sicherung"}}]}
    ui_get(force=True)       # Prüfung auf dem aktuellen Stand der Dateien, auch nach Änderungen in Obsidian
    ix = c.LAST.get("ix") if c.WORKPLACE else None
    if not ix:
        return {"workplace": False}
    issues = [dict(i) for i in ix.issues]
    namen = sorted({it["name"] for it in ix.items.values() if it["typ"] in ("organisation", "person", "projekt")})
    typ_von = {it["rel"]: (it["typ"], it["name"]) for it in ix.items.values()}
    for i in issues:
        t = typ_von.get(i["rel"], ("", ""))
        if i["art"] == "leer" and i.get("target"):
            nah = difflib.get_close_matches(i["target"], namen, 3, 0.72)
            if nah:
                i["tun"] = {"op": "verweis", "ziele": nah}
        elif i["art"] in ("ohne", "phase", "doppelt", "aehnlich") and kern and t[0] in K.TYPES:
            i["tun"] = {"op": "eintrag", "typ": t[0], "name": t[1]}
    sm = ix.summary()
    if kern:
        for it in ix.items.values():
            if it["typ"] in ("organisation", "person", "termin") and str(it["fm"].get("quelle") or "") != "datenbank":
                issues.append({"art": "kern", "text": "Nicht in der Datenbank: %s" % it["name"], "rel": it["rel"], "line": None, "target": None})
            elif it["typ"] == "projekt" and not it["fm"].get("id"):
                issues.append({"art": "kern", "text": "Projekt nicht in der Datenbank: %s" % it["name"], "rel": it["rel"], "line": None, "target": None})
        note_tasks(cfg, True)
        sm["aufgaben"] = len(ix.cards or [])
        for x in _notes["diff"]:
            issues.append({"art": "zeile", "text": x["text"][:160], "rel": x["path"], "line": x["line"], "target": None, "note": x["note"], "tun": {"op": "task_line", "id": x["tid"]}})
        pr, notes, kal, found, moved = workplace.kern_read(vault, lambda k: (k.pruefen(), k.hinweise(), k.kalender_stand(), consistency.run(k), upgrade.note(k.db)))
        issues += [dict(i, rel="", line=None, target=None) for i in found]
        sm["umstellung"] = moved
        if kal.get("unsicher"):
            issues.append({"art": "kalender", "text": "Beim letzten Abruf fehlten auffällig viele Termine (%d). work/place hat nichts als entfallen markiert." % kal["unsicher"],
                           "rel": "", "line": None, "target": None})
        for i in pr:
            tun = {"op": "sicherung"} if i["art"] == "db" else \
                {"op": "eintrag", "typ": {"ter": "termin", "per": "person", "prj": "projekt", "org": "organisation"}.get(i["id"][:3], ""), "id": i["id"]}
            issues.append({"art": i["art"], "text": i["text"], "rel": "", "line": None, "target": None, "tun": tun if tun.get("typ", "x") else None})
        issues += [{"art": "hand", "text": n["text"] + (" (" + n["zeit"] + ")" if n.get("zeit") else ""), "rel": n.get("rel", ""), "line": None, "target": None}
                   for n in notes[-20:]]
    return {"workplace": True, "kern": kern, "summary": sm, "zeit": pruef_merken(issues), "issues": issues[:500]}


def pruef_merken(issues, beschaedigt=False):
    zeit = dt.datetime.now().isoformat(timespec="seconds")
    state_update(lambda st: st.__setitem__("db_check", {"zeit": zeit, "funde": len(issues), "beschaedigt": beschaedigt}))
    return zeit


def pruefung_taeglich(cfg, now=None):
    """Einmal am Tag, zur Uhrzeit der Sicherung und immer vor ihr. Gibt False zurück, wenn die Datenbank beschädigt ist."""
    if not workplace.kern_on(Path(cfg["vault_path"])):
        return True
    alt = state_get().get("db_check") or {}
    try:
        r = pruefung(cfg)
    except Exception as ex:             # eine gescheiterte Prüfung darf die Sicherung nicht verhindern; morgen wieder
        traceback.print_exc()
        akt_log("Datenbankprüfung fehlgeschlagen: %s" % str(ex)[:100], "fehler")
        pruef_merken([], False)
        return True
    if r.get("beschaedigt"):
        if not alt.get("beschaedigt"):
            push_msg("Datenbank beschädigt", "Die Datenbank lässt sich nicht fehlerfrei lesen. Ältere Sicherungen bleiben erhalten. Einstellungen › Datenbank › Prüfung.", "einstellungen")
        return False
    n = len(r.get("issues") or [])
    akt_log("Datenbank geprüft: %s" % ("alles in Ordnung" if not n else "1 Fund" if n == 1 else "%d Funde" % n))
    return True


def tick_pruefung(cfg, now):
    A = cfg["app"]
    t0 = hm(A.get("backup_time"), "18:00")
    if now.time() < t0 or (state_get().get("db_check") or {}).get("zeit", "")[:10] == now.date().isoformat():
        return
    pruefung_taeglich(cfg, now)


def kontakte(cfg):
    ix = ix_now(cfg)
    if not ix:
        return {"workplace": False}
    return {"workplace": True, "orgs": ix.orgs(), "people": ix.people()}


def db_tidy(vault):
    """Kleine Umzüge aus früheren Versionen, bevor eine Seite aus der Datenbank liest."""
    try:
        if workplace.kern_on(vault):
            with workplace.kern_of(vault) as k:
                names_to_ids(vault, k)
                workplace.institutions_once(vault, k)
    except Exception as ex:
        print("Status in die Datenbank:", ex)


def slots_lesen(vault):
    return workplace.kern_read(vault, lambda k: k.bloecke()) if workplace.kern_on(vault) else []


# Kundenstatus und Wiedervorlage stehen mit Datenbank nur dort. Favoriten, zuletzt geöffnete Projekte, Besuche und die Herkunft
# von Angaben aus dem Internet stehen in state.json unter der ID des Eintrags, dann übersteht das jedes Umbenennen.
ID_RE = re.compile(r"^(?:(?:org|person):)?(?:org|per|prj)-[0-9a-f]+$")
MARK_TYPE = {"org": "organisation", "person": "person"}


def entry_key(vault, name, typ="projekt"):
    """ID eines Eintrags, ohne Datenbank sein Name."""
    hit = workplace.kern_read(vault, lambda k: k.find(name, typ)[1]) if workplace.kern_on(vault) else None
    return hit["id"] if hit else name


def named_state(vault):
    """state.json für die Anzeige: heutige Namen statt der IDs, Kundenstatus und Wiedervorlage aus der Datenbank."""
    st = state_get()
    if not workplace.kern_on(vault):
        return st
    P, O, W = workplace.kern_read(vault, lambda k: ({r["id"]: r["name"] for r in k.rows("projekt")}, k.rows("organisation"), {r["id"]: r["name"] for r in k.rows("person")} if st.get("web_filled") else {}))
    today, names = dt.date.today().isoformat(), dict(P, **W, **{r["id"]: r["name"] for r in O})
    st.update({f: [P[x] for x in st.get(f) or [] if x in P] for f in ("wp_pinned", "wp_recent")})
    st["wp_visit"] = {P[x]: t for x, t in (st.get("wp_visit") or {}).items() if x in P}
    st["web_filled"] = {"%s:%s" % (t, names[i]): v for (t, i), v in ((x.split(":", 1), v) for x, v in (st.get("web_filled") or {}).items()) if i in names}
    st["kunde_status"] = {r["name"]: r["kundenstatus"] for r in O if r["kundenstatus"] not in ("", None, "aktiv")}
    st["kunde_wv"] = {r["name"]: r["wiedervorlage"][:10] for r in O if (r["wiedervorlage"] or "")[:10] > today}
    return st


def client_set(vault, name, field, value):
    """Kundenstatus oder Wiedervorlage eines Kunden. Ohne Datenbank in state.json."""
    if workplace.kern_on(vault):
        def put(k):
            r = k.find(name, "organisation")[1]
            if not r:
                raise c.Conflict("„%s“ steht nicht als Organisation in deinen Kontakten." % name)
            k.save("organisation", {field: value}, r["id"], "%s: %s" % (K.LABELS[field], r["name"]))
        return workplace.kern_read(vault, put)
    f = "kunde_status" if field == "kundenstatus" else "kunde_wv"
    state_update(lambda s: s.__setitem__(f, {**{n: x for n, x in (s.get(f) or {}).items() if n != name}, **({name: value} if value else {})}))


def names_to_ids(vault, k):
    """Einmaliger Umzug aus Versionen vor 2.6.0, die sich Namen merkten. Was dieser Arbeitsbereich nicht kennt, gehört zu einem anderen und bleibt stehen."""
    st = state_get()
    marks = [x for f in ("wp_pinned", "wp_recent", "wp_visit", "web_filled") for x in st.get(f) or []]
    clients = {**{n: "nebenprojekt" for n in st.get("kunde_ruhig") or []}, **(st.get("kunde_status") or {})}
    later = st.get("kunde_wv") or {}
    if not clients and not later and "namen" not in st and all(ID_RE.match(x) for x in marks):
        return
    find = lambda x, t: x if ID_RE.match(x) else (k.find(x, t)[1] or {}).get("id") or x

    def web(x):
        t, n = x.split(":", 1)
        return "%s:%s" % (t, find(n, MARK_TYPE.get(t, "person")))
    known = {x: web(x) if x in (st.get("web_filled") or {}) else find(x, "projekt") for x in marks}
    last, done = (st.get("db_neben") or {}).get("n") or {}, set()
    for n in set(clients) | set(later):
        r = k.find(n, "organisation")[1]
        if r:
            done.add(n)
            s = clients.get(n, "") if clients.get(n) in KUNDE_STATUS and clients.get(n) != "aktiv" else ""
            now = [s, later.get(n, "")[:10]]
            have = [r["kundenstatus"] if r["kundenstatus"] != "aktiv" else "", (r["wiedervorlage"] or "")[:10]]
            if now != have and (not any(have) or now != last.get(r["id"], now)):
                k.save("organisation", {"kundenstatus": now[0], "wiedervorlage": now[1]}, r["id"], "Kundenstatus: %s" % r["name"])

    def put(x):
        for f in ("wp_pinned", "wp_recent"):
            if x.get(f):
                x[f] = list(dict.fromkeys(known.get(y, y) for y in x[f]))
        for f in ("wp_visit", "web_filled"):
            if x.get(f):
                x[f] = {known.get(y, y): v for y, v in x[f].items()}
        x["kunde_status"] = {n: s for n, s in clients.items() if n not in done}
        x["kunde_wv"] = {n: d for n, d in (x.get("kunde_wv") or {}).items() if n not in done}
        for f in ("kunde_status", "kunde_wv"):
            if not x[f]:
                x.pop(f)
        x.pop("kunde_ruhig", None)
        x.pop("namen", None)
    state_update(put)


def person_view(cfg, name):
    ix = ix_now(cfg)
    hit = ix and (ix.find(name, "person") or ix.find(workplace.hiess(name, "person") or "-", "person"))
    if not hit:
        raise c.Conflict("Person nicht gefunden: " + name)
    out, vault = ix.person_view(hit["rel"]), Path(cfg["vault_path"])
    if workplace.kern_on(vault):
        out["id"], out["former"] = workplace.kern_read(vault, lambda k: next(((r["id"], k.former_of(r["id"])) for r in [k.find(out["name"], "person")[1]] if r), ("", [])))
    return out


def person_forget(cfg, vault, rid):
    """Delete the data of a person for good, in the database, its generated file and the own memory of the app. Notes, backups and the
    trash are left to the user, the answer says where the name still stands."""
    done = {}

    def act(k):
        L = k.db.execute("SELECT pfad, hash FROM spiegel WHERE ref_id = ?", (rid,)).fetchall()
        done.update(privacy.forget(k, rid))
        for x in L:                 # written by work/place out of the database, so no copy goes to the trash. A file changed by hand does
            f = vault / x["pfad"]
            if f.is_file() and K._hash(K.read_text(f) or "") == x["hash"]:
                f.unlink()
        return {"ok": True}
    workplace.kern_write(vault, cfg, act, "Daten einer Person endgültig gelöscht")
    find = done["find"]

    def forget_in_state(st):
        new = privacy.replace(find, done["new"], dict(st))
        st.clear()
        st.update(new)
    state_update(forget_in_state)
    skip = vault / neu.trash_rel(cfg)
    notes = [f for f in vault.rglob("*.md") if not c.inside(skip, f) and find.search(K.read_text(f) or "")]
    return {"ok": True, "new": done["new"], "documents": done["frozen"], "unsure": done["unsure"] if done["places"] else [], "places": done["places"], "kept": done["kept"], "notes": len(notes), "paths": [f.relative_to(vault).as_posix() for f in notes[:12]]}


# ---------------------------------------------------------------- Import-Assistent: vorhandene Notizen in die Datenbank übernehmen (vault_import.py)
_import_lock = threading.Lock()


def import_folder(cfg):
    """Wohin die Sicherung vor der Übernahme kommt: in den eingerichteten Sicherungsordner, sonst in den Datenordner der App."""
    d = Path(cfg["app"].get("backup_dir") or "")
    return d if cfg["app"].get("backup_dir") and d.is_dir() else c.BACKUP_DIR


def import_look(cfg):
    """Liest nur. Vorschläge mit Quelle, Offenes als Rückfrage."""
    vault = Path(cfg.get("vault_path") or "")
    if not cfg.get("vault_path") or not vault.is_dir():
        raise c.Conflict("Noch kein Notizordner gewählt.")
    return dict(vault_import.look(vault, cfg), backup=str(import_folder(cfg)))


def import_apply(cfg, req):
    """Erst die Sicherung, dann die bestätigten Vorschläge. Ohne Sicherung passiert nichts."""
    vault, keys = Path(cfg.get("vault_path") or ""), lambda f: [str(x) for x in req.get(f) or []][:20000]
    take, no, answers = keys("take"), keys("no"), req.get("answers") if isinstance(req.get("answers"), dict) else {}
    if not cfg.get("vault_path") or not vault.is_dir():
        raise c.Conflict("Noch kein Notizordner gewählt.")
    if not _import_lock.acquire(blocking=False):
        raise c.Conflict("Eine Übernahme läuft schon.")
    try:
        if _bk["running"]:
            raise c.Conflict("Gerade läuft eine Sicherung. Bitte gleich noch einmal versuchen.")
        _bk.update(running=True, error="")
        try:
            dest = import_folder(cfg)
            dest.mkdir(parents=True, exist_ok=True)
            _backup_run(vault, dest, "notizen", False)
        finally:
            _bk["running"] = False
        if _bk["error"]:
            raise c.Conflict("Die Sicherung ist fehlgeschlagen, deshalb wurde nichts übernommen: %s" % _bk["error"])
        copy = _bk["file"]
        _kern_auto.add(str(vault))
        res = vault_import.apply(vault, cfg, take, {x for x in no if x not in take}, answers)
        cfg = load_cfg()                        # der Ordner hat jetzt eine Datenbank
        notes = workplace.kern_sync(vault, cfg, None, "Übernahme in die Datenbank", persist=not res["built"])
        rel = "System/Notizen übernommen %s.md" % dt.datetime.now().strftime("%Y-%m-%d %H-%M-%S")
        c.write_text(vault / rel, vault_import.report(res, copy, [{"path": x.get("rel") or "", "text": x["text"]} for x in notes if x]), False)
        n = {t: len(L) for t, L in res["new"].items()}
        log_protocol("Cockpit: Notizen in die Datenbank übernommen (%s, %d ergänzt, %d offen)" % (", ".join("%d %s" % (x, t) for t, x in n.items()), len(res["more"]), len(res["left"])))
        _an.update(data=None, at=0)
        ui_get(force=True)                      # liest dabei auch die Aufgaben aus den Notizen
        fill = fill_status(vault) or {"names": []}
        return dict(res, n=n, backup=copy, report=rel, tasks=workplace.kern_read(vault, lambda k: len(tasks.rows(k))), fill=len(fill["names"]))
    except K.KernFehler as ex:
        raise c.Conflict(str(ex))
    finally:
        _import_lock.release()


# ---------------------------------------------------------------- Kontakte aus dem Adressbuch (contacts_import.py): Datei lesen, vergleichen, Bestätigtes speichern
_contacts = {"token": "", "cards": [], "name": "", "at": 0.0}      # die gelesene Datei, nur im Arbeitsspeicher
CONTACTS_KEEP = 3600


def _contacts_me(cfg):
    return list(c.SELF_NAMES) + [cfg["app"].get("user_name") or ""]


def _contacts_db(cfg):
    vault = Path(cfg.get("vault_path") or "")
    if not cfg.get("vault_path") or not workplace.kern_on(vault):
        raise c.Conflict("Für den Import braucht work/place eine Datenbank. Du legst sie unter Einstellungen › Datenbank › Übernahme an.")
    return vault


def _contacts_cards(req):
    if not _contacts["token"] or req.get("token") != _contacts["token"] or time.time() - _contacts["at"] > CONTACTS_KEEP:
        _contacts.update(token="", cards=[], name="")
        raise c.Conflict("Die gelesene Datei liegt nicht mehr vor. Bitte noch einmal auswählen.")
    _contacts["at"] = time.time()
    return _contacts["cards"]


def contacts_read(cfg, req):
    """Liest eine Datei und vergleicht sie mit der Datenbank. Gespeichert wird nichts, auch nicht die Datei."""
    vault = _contacts_db(cfg)
    try:
        data = base64.b64decode(str(req.get("data") or ""), validate=True)
    except ValueError:
        raise c.Conflict("Die Datei ist nicht vollständig angekommen. Bitte noch einmal auswählen.")
    try:
        cards = contacts_import.parse(data)
    except contacts_import.Unreadable as ex:
        raise c.Conflict(str(ex))
    res = workplace.kern_read(vault, lambda k: contacts_import.look(k, cards, _contacts_me(cfg)))
    _contacts.update(token=secrets.token_hex(12), cards=cards, name=str(req.get("name") or "")[:200], at=time.time())
    return dict(res, token=_contacts["token"], file=_contacts["name"])


def contacts_apply(cfg, req):
    """Schreibt nur, was bestätigt ist. Danach ist die gelesene Datei vergessen."""
    vault, cards = _contacts_db(cfg), _contacts_cards(req)
    take = req.get("take") if isinstance(req.get("take"), dict) else {}
    no = [str(x) for x in req.get("no") or []][:contacts_import.MAX_CARDS]
    res = workplace.kern_write(vault, cfg, lambda k: contacts_import.apply(k, cards, take, no, _contacts_me(cfg)), "Kontakte aus dem Adressbuch")
    _contacts.update(token="", cards=[], name="")
    contacts_recount(cfg)
    if res["new"] or res["more"]:
        log_protocol("Cockpit: Kontakte aus dem Adressbuch übernommen (%d neu, %d ergänzt)" % (len(res["new"]), len(res["more"])))
    ui_get(force=True)                          # Kontakte, Suche und Projekte zeigen den neuen Stand sofort
    return res


def contacts_undo(cfg, req):
    log = [int(x) for x in req.get("log") or [] if isinstance(x, int)][:100000]
    res = workplace.kern_write(_contacts_db(cfg), cfg, lambda k: {"ok": True, "left": contacts_import.undo(k, log)}, "Kontakte-Import zurückgenommen")
    contacts_recount(cfg)
    ui_get(force=True)
    return res


# Abgleich mit dem Adressbuch einer Nextcloud (contacts_sync.py): liest nur, das Ergebnis sind Vorschläge auf der Seite „Kontakte importieren“.
# Die gelesenen Karten bleiben im Arbeitsspeicher, nach einem Neustart liest work/place neu.
CONTACTS_EVERY, CONTACTS_RETRY, CONTACTS_LOGIN = 3600, 900, 1200        # Sekunden, die Nextcloud lässt für die Anmeldung 20 Minuten Zeit
_cs = {"cards": None, "state": None, "tried": 0.0, "at": "", "error": "", "denied": False, "n": 0, "private": 0, "flow": None, "login_error": ""}
_cs_lock = threading.Lock()


def _cs_account(cfg):
    a = cfg["app"].get("contacts_sync")
    return (a["url"], a["user"]) if isinstance(a, dict) and a.get("url") and a.get("user") else None


def _cs_reset():
    _cs.update(cards=None, state=None, tried=0.0, at="", error="", denied=False, n=0, private=0)


def contacts_recount(cfg):
    """Wie viele Vorschläge offen sind. Personen ohne Organisation zählen getrennt, weil es oft private Kontakte sind."""
    cards = _cs["cards"]
    if cards is None or not _cs_account(cfg):
        return
    items = [i for i in workplace.kern_read(_contacts_db(cfg), lambda k: contacts_import.look(k, cards, _contacts_me(cfg)))["items"] if not i["no"]]
    private = sum(1 for i in items if i["group"] == "private")
    _cs.update(n=len(items) - private, private=private)


def contacts_fetch(cfg):
    """Das Adressbuch lesen und vergleichen. Fehler stehen danach im Status, work/place versucht es später wieder."""
    with _cs_lock:
        account = _cs_account(cfg)
        if not account:
            return
        _cs["tried"] = time.time()
        try:
            password = secret_store.get("Nextcloud", "%s %s" % account)
            if not password:
                raise contacts_sync.SyncError("Auf diesem Rechner fehlt die Anmeldung bei der Nextcloud. Bitte neu verbinden.", True)
            state, cards = contacts_sync.fetch(*account, password, _cs["state"])
            if _cs_account(load_cfg()) != account:              # inzwischen getrennt
                return
            _cs["state"] = state
            if cards is not None:
                _cs["cards"] = cards
            contacts_recount(cfg)
            _cs.update(at=dt.datetime.now().isoformat(timespec="seconds"), error="", denied=False)
        except (contacts_sync.SyncError, secret_store.Unavailable, c.Conflict) as ex:
            _cs.update(error=str(ex), denied=getattr(ex, "denied", False))


def tick_contacts(cfg):
    if cfg.get("beispiel") or not _cs_account(cfg) or _cs["denied"] or _cs_lock.locked():       # nach einer Absage nicht weiter anfragen, sonst sperrt die Nextcloud den Rechner
        return
    if time.time() - _cs["tried"] >= (CONTACTS_RETRY if _cs["error"] else CONTACTS_EVERY):
        threading.Thread(target=contacts_fetch, args=(cfg,), daemon=True).start()


def contacts_notice(cfg):
    """Für „Braucht dich“: offene Vorschläge und eine abgelaufene Anmeldung."""
    return {"n": _cs["n"], "denied": _cs["denied"]} if _cs_account(cfg) and (_cs["n"] or _cs["denied"]) else None


def contacts_status(cfg):
    a = _cs_account(cfg)
    return {"on": bool(a), "server": a[0] if a else "", "user": a[1] if a else "", "at": _cs["at"], "error": _cs["error"], "denied": _cs["denied"], "n": _cs["n"], "private": _cs["private"],
            "busy": bool(a) and _cs_lock.locked(), "login": _cs["flow"]["login"] if _cs["flow"] else "", "login_error": _cs["login_error"]}


def _contacts_wait(flow):
    """Wartet, bis die Anmeldung im Browser bestätigt ist. Eine neue Anmeldung oder „Abbrechen“ beendet das Warten."""
    end, error = time.time() + CONTACTS_LOGIN, "Die Anmeldung wurde nicht bestätigt. Bitte noch einmal verbinden."
    while _cs["flow"] is flow and time.time() < end:
        time.sleep(2)
        if _cs["flow"] is not flow:
            return
        try:
            got = contacts_sync.poll(flow)
        except contacts_sync.SyncError as ex:
            if time.time() + 60 < end and "nicht erreichbar" in str(ex):        # kurze Unterbrechung
                continue
            error = str(ex)
            break
        if not got:
            continue
        server, user, password = got
        if _cs["flow"] is not flow:             # zu spät: das Passwort wird nicht gebraucht
            contacts_sync.revoke(server, user, password)
            return
        try:
            contacts_disconnect(load_cfg())             # die bisherige Verbindung endet erst, wenn die neue steht
            secret_store.put("Nextcloud", "%s %s" % (server, user), password)
            save_cfg_patch({"contacts_sync": {"url": server, "user": user}})
        except (secret_store.Unavailable, OSError) as ex:
            contacts_sync.revoke(server, user, password)
            error = str(ex)
            break
        _cs.update(flow=None, login_error="")
        log_protocol("Cockpit: Adressbuch der Nextcloud verbunden, work/place liest nur")
        return contacts_fetch(load_cfg())
    if _cs["flow"] is flow:
        _cs.update(flow=None, login_error=error)


def contacts_disconnect(cfg):
    """Trennen: Das Passwort wird in der Nextcloud und auf diesem Rechner gelöscht. Übernommene Kontakte bleiben."""
    a, revoked = _cs_account(cfg), True
    if a:
        name = "%s %s" % a
        try:
            password = secret_store.get("Nextcloud", name)
            revoked = bool(password) and contacts_sync.revoke(*a, password)
            secret_store.remove("Nextcloud", name)
        except secret_store.Unavailable:
            revoked = False
        save_cfg_patch({"contacts_sync": {}})
        log_protocol("Cockpit: Adressbuch der Nextcloud getrennt")
    _cs_reset()
    return revoked


def contacts_connection(cfg, req):
    """op: status, connect (address), cancel, now, open (Vorschläge ansehen), disconnect."""
    op, more = req.get("op"), {}
    try:
        if op == "connect":
            _contacts_db(cfg)
            if cfg.get("beispiel"):
                raise c.Conflict("Im Beispiel gibt es keine Verbindung. Wechsle zuerst in deinen eigenen Arbeitsbereich.")
            flow = contacts_sync.start(req.get("address"))
            _cs.update(flow=flow, login_error="")
            threading.Thread(target=_contacts_wait, args=(flow,), daemon=True).start()
            open_url(flow["login"])
        elif op == "cancel":
            _cs.update(flow=None, login_error="")
        elif op == "now":
            _cs["denied"] = False
            contacts_fetch(cfg)
        elif op == "disconnect":
            more = {"revoked": contacts_disconnect(cfg)}
        elif op == "open":
            vault, cards = _contacts_db(cfg), _cs["cards"]
            if cards is None or not _cs_account(cfg):
                raise c.Conflict("Das Adressbuch ist noch nicht gelesen. Bitte zuerst „Jetzt abgleichen“ wählen.")
            res = workplace.kern_read(vault, lambda k: contacts_import.look(k, cards, _contacts_me(cfg)))
            _contacts.update(token=secrets.token_hex(12), cards=cards, name="Nextcloud", at=time.time())
            return dict(res, token=_contacts["token"], file=_contacts["name"])
    except (contacts_sync.SyncError, secret_store.Unavailable) as ex:
        raise c.Conflict(str(ex))
    return dict(contacts_status(load_cfg()), **more)


def kern_status(cfg):
    vault = Path(cfg["vault_path"])
    st = {"workplace": c.WORKPLACE, "exists": workplace.kern_on(vault), "fields": K.FIELDS, "arten": K.ARTEN, "phasen": K.PHASES, "labels": K.LABELS, "art_labels": K.ART_LABELS, "typ_labels": K.TYPE_LABELS,
          "hinweise": []}
    if st["exists"]:
        def rd(k):
            st["anzahl"] = {t: len(k.rows(t)) for t in K.TYPES}
            st["geloescht"] = {t: len(k.rows(t, True)) - st["anzahl"][t] for t in K.TYPES}
            all_, now_ = len(tasks.rows(k, True, bin=True)), len(tasks.rows(k))
            st["anzahl"]["aufgabe"], st["geloescht"]["aufgabe"] = now_, all_ - now_
            st["protokoll"] = k.protokoll(200)
            st["check"] = state_get().get("db_check") or {}
            st["kalender"] = k.kalender_stand()
            st["spalten"] = [{"id": x["id"], "name": x["name"]} for x in kanban_get()["cols"]]
            st["hinweise"] = k.hinweise()[-30:]
            st["datei"] = str(K.db_path(vault))
        workplace.kern_read(vault, rd)
    return st


def kern_rows(cfg, typ, deleted=False):
    vault = Path(cfg["vault_path"])
    if not workplace.kern_on(vault):
        raise c.Conflict("Keine Datenbank in diesem Arbeitsbereich")
    if typ == "aufgabe":
        ui_get(wait=False)
        cols, today = kanban_get()["cols"], dt.date.today()

        def rows(k):
            L = tasks_note.table(k, deleted)
            for r in L:
                r["spalte"] = tasks.column(r, cols, today) if r["status"] in tasks.OPEN else ""
            return L
        return workplace.kern_read(vault, rows)
    if typ not in K.TYPES:
        raise c.Conflict("Unbekannter Typ")
    if typ in ("termin", "organisation"):
        db_tidy(vault)
    out = workplace.kern_read(vault, lambda k: [dict(k.view(typ, r), id=r["id"]) for r in k.rows(typ, deleted) if deleted or not r["geloescht"]])
    if typ == "termin":         # was work/place aus Titel und Kontakten vermutet, solange nichts eingetragen ist
        ver = c.LAST.get("termin_vermutet") or {}
        for r in out:
            v = ver.get(r["id"]) or {}
            r["vermutet"] = {"projekt": v.get("projekt", "") if not r.get("projekt") else "", "teilnehmende": v.get("personen", []) if not r.get("teilnehmende") else []}
    return out


def entry_window(cfg, vault, req):
    """What the window for one record shows (web/entry-windows.js): the record itself, its fields and what there is to choose from.
    Tasks come by number or by the line of a note, everything else by id, number or name. No answer has a record that is gone."""
    typ, key = str(req.get("typ") or ""), str(req.get("id") or "")
    if typ != "aufgabe" and typ not in K.TYPES:
        raise c.Conflict("Unbekannter Typ")
    if not workplace.kern_on(vault):            # a folder without database knows projects and clients from its notes
        L = wp_list(cfg)
        return {"plain": True, "row": None, "fields": [], "labels": K.LABELS, "art_labels": K.ART_LABELS, "names": {"projekt": [p["name"] for p in L["projects"]], "organisation": L["kunden"]}}
    if typ == "aufgabe" and not key and req.get("raw"):
        key = tasks_note.tid_of(req)
    row = next((r for r in kern_rows(cfg, typ, typ == "aufgabe") if key in (r["id"], r.get("nr"), r.get("name")) and not r.get("geloescht")), None) if key else None      # a finished task opens too
    if key and not row:
        raise c.Conflict("Diesen Eintrag gibt es nicht mehr. Bitte neu laden.")
    out = workplace.kern_read(vault, lambda k: entries.window(k, typ, row))
    return dict(out, spalten=[{"id": x["id"], "name": x["name"]} for x in kanban_get()["cols"]]) if typ == "aufgabe" else out


def task_form(cfg, tid, data, new_people=()):
    """Maske unter Einstellungen › Datenbank: eine Aufgabe anlegen oder ändern. Personen stehen je Rolle als Namen.
    new_people: Namen aus der Personenauswahl, die es noch nicht gibt. Sie entstehen mit der Aufgabe, ganz oder gar nicht."""
    vault, cols, today = Path(cfg["vault_path"]), kanban_get()["cols"], dt.date.today()
    s = lambda f: re.sub(r"\s+", " ", str(data.get(f) or "")).strip()
    note = daily_today()["path"] if not tid and not s("projekt") else ""

    def run(k):
        old = tasks.get(k, tid) if tid else None
        if tid and not old:
            raise c.Conflict("Aufgabe nicht gefunden: %s" % tid)
        out = tasks.from_names(k, data)
        col = s("spalte")
        if col and col != tasks.column(old or {"status": "offen", "geplant": "", "frist": "", "spalte": ""}, cols, today):
            out.update(tasks.to_column(dict(old or {"geplant": "", "frist": ""}, **{f: v for f, v in out.items() if f in ("geplant", "frist")}), col, cols, today))
        if tid:
            return {"id": tid, "undo": tasks_note.change(vault, cfg, k, [(tid, out)])}
        if out.get("projekt_id"):
            new = []
            undo = tasks_note.recorded(vault, cfg, k, lambda: new.append(tasks.save(k, out)))
            return {"id": new[0], "undo": undo}
        return {"id": tasks_note.add(vault, cfg, k, out, note)}

    def with_people(k):
        with K._lock, k._tx():
            created.extend(personen_anlegen(k, new_people))
            return run(k)
    created = []
    r = dict(task_db(cfg, with_people if new_people else run), ok=True)
    if created:
        workplace.kern_write(vault, cfg, lambda k: None)        # neue Personen in Kontakte und Dateien nachführen
        for n in created:
            stamm_bald(cfg, n)
    return r


def csv_ablegen(vault, typ, text):
    d = vault / "System" / "Export"
    d.mkdir(parents=True, exist_ok=True)
    f, n = d / ("%s %s.csv" % (typ.capitalize(), time.strftime("%Y-%m-%d %H-%M"))), 2
    while f.exists():
        f = d / ("%s %s (%d).csv" % (typ.capitalize(), time.strftime("%Y-%m-%d %H-%M"), n))
        n += 1
    with open(f, "w", encoding="utf-8", newline="") as fh:     # csv schreibt schon \r\n; kein zweites \r unter Windows
        fh.write(text)
    os_open(f, reveal=True)       # im Explorer bzw. Finder zeigen, Tabellenprogramm öffnet die Datei per Doppelklick
    return {"ok": True, "path": f.relative_to(vault).as_posix(), "abs": str(f)}


_aufgabe_lock = threading.Lock()


def nicht_ueberholt(jetzt, vorher, data):
    """vorher: was die Maske beim Öffnen zeigte. Hat ein anderes Fenster, die KI oder Obsidian dasselbe Feld inzwischen
    geändert, wird nichts überschrieben."""
    zelle = lambda v: "; ".join(str(x) for x in v) if isinstance(v, list) else str(v if v is not None else "")
    glatt = lambda v: zelle(v).replace("\r", "").strip()
    menge = lambda v: sorted(K.fold(x) for x in K.as_list(v))
    for f, alt in (vorher if isinstance(vorher, dict) else {}).items():
        if f in ("beteiligte", "teilnehmende") and menge(jetzt.get(f)) == menge(alt):
            continue                    # gleiche Personen, nur anders sortiert
        if f in data and glatt(jetzt.get(f)) not in (glatt(alt), glatt(data[f])):
            raise c.Conflict("„%s“ wurde inzwischen an anderer Stelle geändert (jetzt: %s). Bitte schließen und neu öffnen." % (K.LABELS.get(f, f), glatt(jetzt.get(f))[:80] or "leer"))


def organisation_tags_act(cfg, req):
    """Give an organisation tags (add) and take some away or refuse suggestions (drop)."""
    vault = Path(cfg["vault_path"])
    if not workplace.kern_on(vault):
        raise c.Conflict("Keine Datenbank in diesem Arbeitsbereich")
    words = lambda f: [str(x) for x in req[f]][:40] if isinstance(req.get(f), list) else []

    def act(k):
        _, hit = k.find(str(req.get("name") or ""), "organisation")
        if not hit:
            raise c.Conflict("Organisation nicht gefunden")
        return {"ok": True, "undo": k.change_tags(hit["id"], words("add"), words("drop")), "tags": k.tags(hit["id"])}
    r = workplace.kern_write(vault, cfg, act)
    ui_refresh_soon()
    return r


def kern_do(cfg, req):
    vault = Path(cfg["vault_path"])
    if not workplace.kern_on(vault):
        raise c.Conflict("Keine Datenbank in diesem Arbeitsbereich")
    op, typ = str(req.get("op") or ""), str(req.get("typ") or "")
    if typ == "aufgabe" and op in ("save", "delete"):
        d_, tid = req.get("data") if isinstance(req.get("data"), dict) else {}, str(req.get("id") or "")
        with _aufgabe_lock:
            if op == "delete":
                return {"ok": True, "undo": task_db(cfg, lambda k: tasks_note.delete(vault, cfg, k, [tid]))}
            if tid and req.get("vorher"):
                nicht_ueberholt(next((x for x in kern_rows(cfg, "aufgabe", True) if x["nr"] == tid), {}), req["vorher"], d_)
            return task_form(cfg, tid, d_, req.get("neu"))
    if op == "restore" and typ == "aufgabe":
        return {"ok": True, "undo": task_db(cfg, lambda k: tasks_note.restore(vault, cfg, k, [str(req.get("id"))]))}
    if typ == "aufgabe" and op == "export":
        rows = kern_rows(cfg, "aufgabe", bool(req.get("deleted")))
        sp = {x["id"]: x["name"] for x in kanban_get()["cols"]}
        for r in rows:
            r["spalte"] = sp.get(r["spalte"], "")
            r.update({f: "; ".join(r[f]) for f in ("macht", "bekommt", "betrifft")})
        return csv_ablegen(vault, "aufgabe", K.csv_text(["nr", "text", "projekt", "macht", "bekommt", "betrifft", "frist", "geplant", "spalte", "status", "erledigt", "pfad"], rows))
    if typ not in K.TYPES and op not in ("undo", "sync", "clear_notes"):
        raise c.Conflict("Unbekannter Typ")
    if op == "save":
        data = req.get("data") if isinstance(req.get("data"), dict) else {}
        data.pop("id", None)

        def sichern(k):
            rid = req.get("id") or None
            if rid and "notiz" in data:
                k.adopt()           # Text aus Obsidian zuerst übernehmen, sonst landet er beim Abgleich im Papierkorb
            with K._lock:
                if rid and req.get("vorher") and k.get(typ, rid):
                    nicht_ueberholt(k.view(typ, k.get(typ, rid)), req["vorher"], data)
                with k._tx():       # neue Personen und der Eintrag selbst: ganz oder gar nicht
                    angelegt.extend(personen_anlegen(k, req.get("neu")))
                    return {"id": k.save(typ, data, rid)}
        angelegt = []
        r = workplace.kern_write(vault, cfg, sichern)
        for n in angelegt:
            stamm_bald(cfg, n)
        if not req.get("id") and typ in ("organisation", "person"):
            stamm_bald(cfg, str(data.get("name") or ""))
        return r
    if op == "delete":
        rid = str(req.get("id"))
        lab = "Gelöscht: " + (workplace.kern_read(vault, lambda k: k.name_of(typ, rid)) or rid)
        return workplace.kern_write(vault, cfg, lambda k: k.delete(typ, rid, lab) or {"ok": True}, lab)
    if op == "forget" and typ == "person":
        return person_forget(cfg, vault, str(req.get("id")))
    if op == "former_remove" and typ == "person":       # an employer that never was one
        return workplace.kern_write(vault, cfg, lambda k: {"ok": True, "undo": k.former_remove(str(req.get("id")), str(req.get("entry")))})
    if op == "restore":
        return workplace.kern_write(vault, cfg, lambda k: k.restore(typ, str(req.get("id"))) or {"ok": True})
    if op == "undo":
        if isinstance(req.get("nr"), list):         # one click changed several records, the latest goes back first
            nrs = sorted((int(n) for n in req["nr"]), reverse=True)

            def back(k):
                with K._lock, k._tx():
                    for n in nrs:
                        k.undo(n)
                return {"ok": True}
            return workplace.kern_write(vault, cfg, back)
        try:
            nr = int(req.get("nr"))
        except (TypeError, ValueError):
            raise c.Conflict("Eintrag nicht gefunden")
        e = workplace.kern_read(vault, lambda k: k.protokoll_eintrag(nr))
        if e and e["typ"] == "aufgabe":
            task_db(cfg, lambda k: tasks_note.undo(vault, cfg, k, [nr]))
            return {"ok": True}
        return workplace.kern_write(vault, cfg, lambda k: k.undo(nr) or {"ok": True})
    if op == "clear_notes":
        workplace.kern_read(vault, lambda k: k.hinweise_clear())
        return {"ok": True}
    if op == "sync":
        res = workplace.kern_write(vault, cfg, lambda k: {"ok": True})
        return {"ok": True, "hinweise": res.get("abgleich") or []}
    if op == "import":
        apply = bool(req.get("apply"))
        text = str(req.get("text") or "")
        if len(text) > 5_000_000:
            raise c.Conflict("Datei zu groß")
        if apply:
            return workplace.kern_write(vault, cfg, lambda k: k.import_csv(typ, text, True))
        return workplace.kern_read(vault, lambda k: k.import_csv(typ, text, False))
    if op == "export":
        text = workplace.kern_read(vault, lambda k: k.export_csv(typ, bool(req.get("deleted"))))
        return csv_ablegen(vault, typ, text)
    raise c.Conflict("Unbekannte Aktion")


def vault_file(cfg, rel, token):
    if token != FILE_TOKEN:
        raise c.Conflict("nicht erlaubt")
    vault = Path(cfg["vault_path"])
    if not isinstance(rel, str) or not rel or ".." in Path(rel).parts:
        raise c.Conflict("Pfad nicht erlaubt")
    f = vault / rel
    if not c.inside(vault, f) or not f.is_file() or f.stat().st_size > 80e6:
        raise c.Conflict("Datei nicht verfügbar")
    mt = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
    if f.suffix.lower() in (".md", ".txt", ".csv"):
        mt = "text/plain; charset=utf-8"
    return f.read_bytes(), mt


# ---------------------------------------------------------------- Inbox: Dateien ablegen, Desktop-Verknüpfung
def inbox_dir(cfg):
    return Path(cfg["vault_path"]) / c.PATHS["inbox"] / "Inbox Upload"


def project_docs_dir(cfg, d):
    """Ordner „Dokumente“ eines Projekts; nur innerhalb des Projekte-Ordners erlaubt."""
    vault = Path(cfg["vault_path"])
    base = (vault / c.PATHS["projects"]).resolve()
    f = (vault / d).resolve()
    try:
        f.relative_to(base)
    except ValueError:
        raise c.Conflict("Ablage nur in Projektordnern möglich.")
    if f == base or not f.is_dir():
        raise c.Conflict("Projektordner nicht gefunden: " + d)
    return f / "Dokumente"


def client_templates(cfg, org):
    """Template folder of an organisation, for uploads and „Ordner öffnen“ from any page. Refuses names that are no organisation, so that no stray folder appears."""
    vault, org = Path(cfg["vault_path"]), str(org or "").strip()
    known = workplace._org_row(vault, org) if workplace.kern_on(vault) else (vault / vorlagen.client_folder(vault, org)).is_dir()
    if not org or not known:
        raise c.Conflict("Organisation nicht gefunden: " + (org or "ohne Namen"))
    return vorlagen.kunde_dir(vault, cfg, org)


def inbox_save(cfg, rel, data, base=None):
    """Legt eine hineingezogene Datei in Inbox Upload (oder base) ab. Überschreibt nie, sondern hängt (2), (3) … an."""
    parts = [p for p in re.split(r"[\\/]+", rel or "") if p not in ("", ".", "..")]
    if not parts:
        raise c.Conflict("Dateiname fehlt")
    parts = [re.sub(r'[<>:"|?*\x00-\x1f]', "_", p).strip(" .") or "_" for p in parts]
    # unter Windows reservierte Gerätenamen (CON, NUL, AUX, COM1 …) nicht als Dateinamen verwenden
    parts = [("_" + p) if re.fullmatch(r"(?i)(con|prn|aux|nul|com[1-9]|lpt[1-9])(\..*)?", p) else p for p in parts]
    parts = [p if len(p) <= 150 else Path(p).stem[:140] + Path(p).suffix[:10] for p in parts]
    base = base or inbox_dir(cfg)
    f = base.joinpath(*parts)
    f.resolve().relative_to(base.resolve())
    f.parent.mkdir(parents=True, exist_ok=True)
    i = 2
    while True:
        try:
            with open(f, "xb") as fh:      # "xb" scheitert, wenn es die Datei schon gibt: dann (2), (3) …
                fh.write(data)
            return f.relative_to(base).as_posix()
        except FileExistsError:
            f = f.with_name("%s (%d)%s" % (Path(parts[-1]).stem, i, Path(parts[-1]).suffix))
            i += 1


def desktop_link(cfg):
    if IS_MAC:     # auf dem Mac ein Verweis (symbolischer Link) auf dem Schreibtisch
        target = inbox_dir(cfg)
        target.mkdir(parents=True, exist_ok=True)
        d = Path.home() / "Desktop"
        ln = d / "Vault-Inbox"
        if not ln.exists():
            ln.symlink_to(target, target_is_directory=True)
        return {"desktop": str(d)}
    if os.name != "nt":
        raise c.Conflict("Die Desktop-Verknüpfung gibt es nur unter Windows und macOS.")
    target = inbox_dir(cfg)
    target.mkdir(parents=True, exist_ok=True)
    ps = ("$d=[Environment]::GetFolderPath('Desktop'); $s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d 'Vault-Inbox.lnk')); "
          "$s.TargetPath=$env:BC_TARGET; $s.Description='Dateien hierher ziehen: landen in der Inbox von work/place'; $s.Save(); Write-Output $d")
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps], capture_output=True, text=True,
                       env=dict(os.environ, BC_TARGET=str(target)), creationflags=0x08000000, timeout=30)
    if r.returncode:
        raise c.Conflict("Verknüpfung nicht angelegt: " + (r.stderr or "").strip()[:200])
    return {"desktop": r.stdout.strip()}


LANGS = {"de": "Deutsch", "en": "English"}       # Sprachen der Oberfläche; Wörterbücher liegen in web/i18n/<code>.js


def os_lang():
    """Sprache von Windows (bzw. des Systems) als Kürzel, für die Einstellung „automatisch“."""
    try:
        if os.name == "nt":
            import ctypes
            lid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            return "de" if (lid & 0x3FF) == 0x07 else "en"
        if IS_MAC:
            r = subprocess.run(["defaults", "read", "-g", "AppleLanguages"], capture_output=True, text=True, timeout=5)
            m = re.search(r'"?([a-z]{2})', r.stdout or "")
            if m:
                return "de" if m.group(1) == "de" else "en"
        import locale
        loc = (locale.getlocale()[0] or os.environ.get("LANG") or "de").lower()
        return "de" if loc.startswith("de") else "en"
    except Exception:
        return "de"


def ui_lang(app=None):
    """Wirksame Sprache der Oberfläche: de oder en."""
    v = str((app if app is not None else (load_cfg().get("app") or {})).get("lang") or "auto")
    v = os_lang() if v == "auto" else v
    return v if v in LANGS else "de"


_EN_DICT = None


def tr_en(text):
    """Übersetzt einen Text der Oberfläche mit dem Wörterbuch web/i18n/en.js (ganze Texte, Zahlen-Muster, rx-Muster).
    Für Windows-Meldungen, die nicht durch die Seite laufen. Unbekanntes bleibt, wie es ist."""
    global _EN_DICT
    if not text:
        return text
    if _EN_DICT is None:
        try:
            raw = (c.WEB_DIR / "i18n" / "en.js").read_text(encoding="utf-8")
            d = json.loads(raw[raw.index("window.I18N.en = ") + 17:].rstrip().rstrip(";"))
            num = {re.sub(r"\d+(?:[.,]\d+)?", "#", k): re.sub(r"\d+(?:[.,]\d+)?", "#", v) for k, v in d.get("full", {}).items() if re.search(r"\d", k)}
            num.update(d.get("num") or {})
            rx = []
            for p_, r_ in d.get("rx") or []:
                try:
                    rx.append((re.compile("^" + p_ + "$"), re.sub(r"\$(\d)", r"\\g<\1>", r_)))
                except re.error:
                    pass
            _EN_DICT = (d.get("full") or {}, num, rx)
        except Exception as ex:
            print("Wörterbuch en.js nicht lesbar:", ex)
            _EN_DICT = ({}, {}, [])
    full, num, rx = _EN_DICT
    s = re.sub(r"\s+", " ", text).strip()
    if s in full:
        return full[s]
    if re.search(r"\d", s):
        k = re.sub(r"\d+(?:[.,]\d+)?", "#", s)
        if k in num:
            it = iter(re.findall(r"\d+(?:[.,]\d+)?", s))
            return re.sub("#", lambda m: re.sub(r"^(\d+),(\d+)$", r"\1.\2", next(it, "#")), num[k])
    for r_, rep in rx:
        if r_.match(s):
            out = r_.sub(rep, s)
            return re.sub(r"\{\{(.+?)\}\}", lambda m: tr_en(m.group(1)), out)
    return text


def lang_page(name):
    """HTML-Seite mit Sprache: Bei Englisch kommen Wörterbuch und Übersetzer vor das erste Skript."""
    raw = appearance.page((c.WEB_DIR / name).read_bytes().decode("utf-8"), load_cfg()["app"], appearance.picture_state(DATA_DIR / "background.jpg"))
    try:
        L = ui_lang()
    except Exception:
        L = "de"
    if L != "de" and (c.WEB_DIR / "i18n" / (L + ".js")).exists():
        tag = '<script>window.LANG="%s"</script><script src="/i18n/%s.js"></script><script src="/i18n/engine.js"></script>' % (L, L)
        raw = raw.replace(' lang="de">', ' lang="%s">' % L, 1)
        i = raw.find("<script")
        raw = raw[:i] + tag + raw[i:] if i >= 0 else raw + tag
    if IS_MAC:      # Tastenkürzel (⌃⌥, ⌘) und Finder statt Explorer in der Anzeige
        i = raw.find("</head>")
        raw = raw[:i] + '<script src="/i18n/mac.js" defer></script>' + raw[i:] if i >= 0 else raw
    return raw.encode("utf-8")


def lang_note():
    """Zusatz für Claude-Aufträge, wenn die Oberfläche englisch ist: Ergebnisse auf Englisch schreiben."""
    try:
        return "" if ui_lang() == "de" else "\n\nWichtig: Schreibe alle Texte, die du erzeugst (Briefings, Notizen, Antworten), auf Englisch. Datei- und Ordnernamen im Vault bleiben, wie sie sind.\n"
    except Exception:
        return ""


def whisper_vocab(cfg):
    """Namen aus dem Vault als Hilfe für die Spracherkennung (Personen, Kunden, Projekte)."""
    try:
        d = ui_get(wait=False) or {}
        names = []
        for k in d.get("kunden") or []:
            names.append(k.get("name", ""))
            names += [p.get("name", "") for p in (k.get("people") or [])][:6]
            names += [p.get("name", "") for p in (k.get("proj") or [])][:4]
        names += [n for n in (cfg.get("self_names") or [])]
        seen, out = set(), []
        for n in names:
            n = re.sub(r"\s*\(.*?\)", "", str(n)).strip()
            if n and n.lower() not in seen:
                seen.add(n.lower()); out.append(n)
        return ", ".join(out)[:600]
    except Exception:
        return ""


c.PROMPT_HOOK = lambda vault: lernen.prompt_block(vault) + lang_note()      # gelernte Regeln, bei Englisch: Ausgabe auf Englisch


def lern_merk(text, quelle):
    """„Merk dir: …“ im Diktat oder beim Festhalten: Regel speichern statt ablegen. Gibt die Regel oder "" zurück."""
    r = lernen.merk(text)
    if not r:
        return ""
    cfg = load_cfg()
    new = lernen.add(Path(cfg["vault_path"]), r, quelle)
    akt_log(("Gelernt: " if new else "Kannte ich schon: ") + r[:90], "ok", "lernen")
    log_protocol("Workplace lernt: %s (%s)" % (r, quelle))
    push_msg("Gelernt" if new else "Schon gemerkt", r, toast=True)
    return r


VS_DAILY = []          # weitere tägliche Vorbereiter (Signalwörter, Kapazität …) hängen sich hier an


SIGNAL = re.compile(r"ausschreib|vergabe|förderaufruf|förderprogramm|förderrichtlinie|wettbewerb|modellprojekt|digitalstrateg|smart[ -]?cit|"
                    r"neue[rn]? (?:bürgermeister|landrat|landrätin|oberbürgermeister|dezernent|cdo|wirtschaftsförder)|"
                    r"wirtschaftsförderung (?:neu|startet|sucht)|chief digital|haushalt (?:beschlossen|verabschiedet)|kooperation startet", re.I)


def vs_chancen(cfg):
    """Akquise-Radar: Meldungen mit Signalwörtern (Ausschreibung, Förderaufruf, neue Leitung …) als Vorschlag „Prüfen“.
    Höchstens fünf neue pro Tag, nur aus deinen eigenen News-Quellen."""
    data = _ui.get("data") or {}
    n = 0

    def put(st):
        nonlocal n
        for it in (data.get("newsAll") or [])[:300]:
            t = str(it.get("title") or "")
            m = SIGNAL.search(t + " " + str(it.get("summary") or ""))
            if not m or n >= 5:
                continue
            bez = ", ".join((it.get("kunden") or [])[:2]) or ", ".join((it.get("themen") or [])[:2])
            wort = (re.search(r"\w*" + re.escape(m.group(0)) + r"\w*", t + " " + str(it.get("summary") or ""), re.I) or m).group(0)
            zg = zugang(t + " " + str(it.get("summary") or ""), it.get("kunden") or [])
            zt = ("Zugang über " + ", ".join(z["name"] for z in zg[:2])) if zg else ""
            beleg = "Signal „%s“%s%s" % (wort, (" · " + bez) if bez else "", (" · " + zt) if zt else "")
            txt = "Prüfen, ob daraus eine Chance wird: " + t[:160] + (" (%s fragen)" % zg[0]["name"] if zg else "")
            if vorschlag.add(st, "chance", it.get("link") or t, t[:140], beleg,
                             {"text": txt, "project": "", "zugang": zg}, it.get("via") or it.get("source") or "News"):
                n += 1
    state_update(put)
    if n:
        akt_log("Akquise-Radar: %d %s gefunden" % (n, "Signal" if n == 1 else "Signale"), "info", "vs:chance")
    return n


VS_DAILY.append(vs_chancen)


_ORG_PRE = re.compile(r"^(?:landeshauptstadt|hansestadt|universitätsstadt|kreisstadt|stadt|gemeinde|samtgemeinde|flecken|landkreis|kreis|"
                      r"region|bezirk|verbandsgemeinde|amt|markt)\s+", re.I)
_ORG_STOP = {"gmbh", "mbh", "e.v.", "ev", "ag", "kg", "und", "der", "die", "das", "für", "von", "des", "stadt", "land", "kreis",
             "region", "digital", "service", "gesellschaft", "verband", "verwaltung", "niedersachsen", "deutschland", "kommunal",
             "niedersächsisches", "niedersächsischer", "ministerium", "landesamt", "landesverband", "bundesinstitut", "kommunale"}


def _org_kerne(name):
    """Unterscheidende Wörter eines Organisationsnamens („Stadt Musterstadt“ → musterstadt)."""
    n = _ORG_PRE.sub("", re.sub(r"\s*\(.*?\)", "", str(name or "")).strip())
    return [w for w in re.findall(r"[\wäöüß\-]+", n.lower()) if len(w) >= 4 and w not in _ORG_STOP]


def zugang(text, kunden=()):
    """Wer kennt wen: Welche deiner Kontakte haben einen Zugang zu der Organisation, um die es in einer Meldung geht?
    Direkt = arbeitet dort; über Projekt = kennt dort jemanden aus einem gemeinsamen Projekt. Höchstens drei, zuletzt gesprochene zuerst."""
    ix = c.LAST.get("ix") if c.WORKPLACE else None
    if not ix:
        return []
    low = " " + str(text or "").lower() + " "
    ks = {str(k).lower() for k in kunden or []}
    voll, teil = [], []
    for o in ix.orgs():
        nm = o.get("name") or ""
        if o.get("art") == "intern":          # eigene Firma, Ehrenamt usw. sind kein Akquise-Ziel
            continue
        kern = _org_kerne(nm)
        if nm.lower() in ks or nm.lower() in low or any(str(a).lower() in low for a in (o.get("alias") or []) if len(str(a)) >= 4):
            voll.append(o)
        elif kern and all(re.search(r"(?<![\wäöüß])" + re.escape(w) + r"(?![\wäöüß])", low) for w in kern[:3]):
            teil.append(o)
    hits = voll or teil                       # „Region Musterstadt“ im Text: nicht auch die gleichnamige Stadt nennen
    me = {str(n).lower() for n in (load_cfg().get("self_names") or [])}
    out, seen = [], set()
    for o in hits[:4]:
        it = ix.find(o["name"], "organisation")
        if not it:
            continue
        try:
            ov = ix.org_view(it["rel"])
        except Exception:
            continue
        for q in ov.get("personen") or []:
            if q["name"] not in seen and q["name"].lower() not in me:
                seen.add(q["name"])
                out.append({"name": q["name"], "org": o["name"], "weg": "arbeitet dort", "letzter": q.get("letzter") or "", "rel": q.get("rel")})
        for q in ov.get("extern") or []:
            if q["name"] not in seen and q["name"].lower() not in me:
                seen.add(q["name"])
                via = ", ".join(q.get("via") or [])[:60]
                out.append({"name": q["name"], "org": q.get("org") or "", "weg": ("kennt %s über %s" % (o["name"], via)) if via else "kennt " + o["name"],
                            "letzter": q.get("letzter") or "", "rel": q.get("rel")})
    out.sort(key=lambda z: z["letzter"] or "", reverse=True)
    out.sort(key=lambda z: z["weg"] != "arbeitet dort")
    return out[:3]


def vs_vorlauf(cfg):
    """Themen-Vorlauf: Ein Thema wird in deinen News wärmer, taucht in deinen Notizen aber (noch) kaum auf.
    Höchstens ein Hinweis pro Woche; angenommen wird daraus eine Aufgabe."""
    data = _ui.get("data") or {}
    today = dt.date.today()
    d14, d45 = (today - dt.timedelta(days=14)).isoformat(), (today - dt.timedelta(days=45)).isoformat()
    neu, alt = {}, {}
    for it in data.get("newsAll") or []:
        dd = str(it.get("date") or "")[:10]
        for th in it.get("themen") or []:
            if th == "Politik":
                continue
            if dd >= d14:
                neu[th] = neu.get(th, 0) + 1
            elif dd >= d45:
                alt[th] = alt.get(th, 0) + 1
    if not neu:
        return 0
    try:
        terms = {t["name"]: t["terms"] for t in c.load_news_terms(Path(cfg["vault_path"]), {})["themen"]}
    except Exception:
        terms = {}
    days = [x for x in (c.LAST.get("days") or []) if str(x.get("date") or "") >= (today - dt.timedelta(days=30)).isoformat()]
    body = " ".join(str(x.get("_body") or x.get("text") or "") for x in days).lower()
    best = None
    for th, n in neu.items():
        rate_alt = alt.get(th, 0) * 14 / 31.0           # gleicher Zeitraum zum Vergleich
        if n < 3 or n < 2 * max(rate_alt, 0.5):
            continue
        ws = [w.lower() for w in ([th] + list(terms.get(th) or [])) if len(w) >= 3]
        notiz = sum(body.count(w) for w in ws)
        if notiz > 2:
            continue
        sc = n - rate_alt
        if not best or sc > best[0]:
            best = (sc, th, n, round(rate_alt, 1), notiz)
    if not best:
        return 0
    _, th, n, ra, notiz = best
    kw = "kw%02d-%d" % (today.isocalendar()[1], today.isocalendar()[0])
    beleg = "%d Meldungen in 14 Tagen (vorher etwa %s), in deinen Notizen der letzten 30 Tage %s" % (
        n, str(ra).replace(".", ","), "nicht erwähnt" if not notiz else "%d× erwähnt" % notiz)
    titel = "Thema „%s“ wird wärmer: hier könntest du früh dabei sein" % th
    done = [0]

    def put(st):
        if any(v.get("art") == "vorlauf" and str(v.get("key", "")).startswith(kw) for v in st.get("vorschlaege") or []):
            return
        if vorschlag.add(st, "vorlauf", kw + "|" + th, titel, beleg,
                         {"text": "Thema %s: früh einsteigen, wen ansprechen, was anbieten?" % th, "project": "", "thema": th}, "News"):
            done[0] = 1
    state_update(put)
    if done[0]:
        akt_log("Themen-Vorlauf: %s wird wärmer" % th, "info", "vs:vorlauf")
    return done[0]


VS_DAILY.append(vs_vorlauf)


def _due_date(s, today):
    """„16.12.“ oder „2026-12-16“ als Datum (Jahreswechsel beachtet)."""
    s = str(s or "").strip()
    m = re.match(r"(\d{4})-(\d\d)-(\d\d)", s)
    if m:
        return dt.date(int(m[1]), int(m[2]), int(m[3]))
    m = re.match(r"(\d{1,2})\.(\d{1,2})\.(\d{2,4})?", s)
    if not m:
        return None
    y = int(m[3]) if m[3] else today.year
    y = y + 2000 if y < 100 else y
    try:
        d = dt.date(y, int(m[2]), int(m[1]))
    except ValueError:
        return None
    if not m[3] and (today - d).days > 180:
        d = d.replace(year=y + 1)
    return d


def vs_kapazitaet(cfg):
    """Kapazitätswarnung: Wenn bis zu einer Frist kaum freie Zeit bleibt, Schreibzeit vorschlagen.
    Höchstens ein Vorschlag pro Woche; angenommen legt Workplace einen Termin „Schreibzeit“ an."""
    data = _ui.get("data") or {}
    now = dt.datetime.now()
    today = now.date()
    cap = [x for x in (data.get("cap") or []) if x.get("date", "") >= today.isoformat()][:5]
    if not cap:
        return 0
    zus = [z for z in (data.get("zusall") or []) if z.get("mine")]
    evs = [e for L in (data.get("weekev") or {}).values() for e in L]
    due = []
    for z in zus:
        d = _due_date(z.get("due") or z.get("due_raw"), today)
        if d and today <= d <= dt.date.fromisoformat(cap[-1]["date"]):
            due.append((d, z))
    if not due:
        return 0
    due.sort(key=lambda x: x[0])
    last = due[-1][0]
    frei = sum(x.get("free_h") or 0 for x in cap if x["date"] <= last.isoformat())
    eng = [x for x in cap if (x.get("free_h") or 0) < 2.5 or x.get("allday_busy")]
    need = 1.5 * len(due)               # grobe Annahme: je Zusage anderthalb Stunden Arbeit
    if frei >= need + 4 and not eng:
        return 0
    # freiesten Tag bis zur ersten Frist suchen, dort eine Lücke ab zwei Stunden
    first = due[0][0]
    days = sorted([x for x in cap if x["date"] <= first.isoformat()] or cap[:1], key=lambda x: -(x.get("free_h") or 0))
    slot = None
    for x in days:
        dd = dt.date.fromisoformat(x["date"])
        for a, b in neu._free_gaps(evs, dd, cfg, now):
            if (b - a) >= dt.timedelta(hours=2):
                slot = (a, a + dt.timedelta(hours=2))
                break
        if slot:
            break
    if not slot:
        return 0
    kw = today.isocalendar()[1]
    DS = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
    knapp = ", ".join("%s %s h" % (DS[dt.date.fromisoformat(x["date"]).weekday()], str(round(x.get("free_h") or 0, 1)).replace(".", ",")) for x in eng[:3])
    beleg = "%d %s fällig bis %s%s" % (len(due), "Zusage" if len(due) == 1 else "Zusagen", last.strftime("%d.%m."),
                                         (" · knapp: " + knapp) if knapp else " · frei bis dahin %s h" % str(round(frei, 1)).replace(".", ","))
    titel = "Schreibzeit blocken: %s %s, %s–%s Uhr" % (DS[slot[0].weekday()], slot[0].strftime("%d.%m."), slot[0].strftime("%H:%M"), slot[1].strftime("%H:%M"))
    was = "; ".join(z.get("text", "")[:70] for _, z in due[:3])
    hit = []
    state_update(lambda st: hit.append(vorschlag.add(st, "kapazitaet", "kw%d-%d" % (kw, today.year), titel, beleg,
                                                     {"beginn": slot[0].strftime("%Y-%m-%dT%H:%M"), "ende": slot[1].strftime("%Y-%m-%dT%H:%M"),
                                                      "notiz": "Geblockt für: " + was}, "Kalender + Zusagen")))
    if hit and hit[0]:
        akt_log("Die Woche wird eng: Schreibzeit vorgeschlagen", "info", "vs:kapazitaet")
        return 1
    return 0


VS_DAILY.append(vs_kapazitaet)
VS_DAILY.append(vs_quellen_auto)
VS_DAILY.append(vs_landmarks)


def tick_vorschlaege(cfg, now):
    """Einmal am Tag (ab 7 Uhr) im Hintergrund vorbereiten: Regionen, Kontakte, Sicherungen aufräumen.
    Ändert nichts, legt nur Vorschläge an; sichtbar in der Statuszentrale."""
    if cfg.get("beispiel") or now.hour < 7 or state_get().get("vs_day") == now.date().isoformat():
        return
    state_update(lambda st: st.__setitem__("vs_day", now.date().isoformat()))
    for f in [lambda: vs_regionen(cfg), lambda: vs_linkedin(cfg), lambda: backup_vorschlag(cfg), lambda: vs_stamm(cfg), lambda: vs_gaps(cfg, auto=True)] + VS_DAILY:
        try:
            f() if f.__code__.co_argcount == 0 else f(cfg)
        except Exception:
            traceback.print_exc()


UPDATE_DAYS = {"daily": 1, "weekly": 7, "monthly": 30}
_update_try = {"at": 0.0, "busy": False}


def update_due(cfg, now):
    """Ist die nächste selbsttätige Suche nach einer neuen Version fällig?"""
    days = UPDATE_DAYS.get(cfg["app"].get("update_every"))
    if not days or _update_try["busy"] or time.time() - _update_try["at"] < 3600:      # nach einem Fehler erst in einer Stunde wieder
        return False
    try:
        last = dt.date.fromisoformat(str((state_get().get("update_auto") or {}).get("day")))
    except ValueError:
        return True
    return abs((now.date() - last).days) >= days


def update_look(now):
    """Sieht nach und merkt sich das Ergebnis. Ohne Netz bleibt es still, dann versucht work/place es später noch einmal."""
    try:
        u = update_check()
        if u.get("error"):
            return
        state_update(lambda s: s.__setitem__("update_auto", dict(s.get("update_auto") or {}, day=now.date().isoformat(), version=u["available"])))
        ui_refresh_soon()
    except Exception:
        traceback.print_exc()
    finally:
        _update_try["busy"] = False


def update_waiting(cfg):
    """Nummer der neueren Version, die die selbsttätige Suche gefunden hat, sonst ''."""
    v = (state_get().get("update_auto") or {}).get("version")
    return v if v and cfg["app"].get("update_every") in UPDATE_DAYS and version_key(v) > version_key(VERSION) else ""


def tick_update(cfg, data, now):
    """Nach dem eingestellten Abstand nachsehen. Eine neue Version wird einmal gemeldet, nie von selbst installiert."""
    if update_due(cfg, now):
        _update_try.update(at=time.time(), busy=True)
        threading.Thread(target=update_look, args=(now,), daemon=True).start()
        return
    v = update_waiting(cfg)
    if v and (state_get().get("update_auto") or {}).get("told") != v and not in_meeting(data, now):
        state_update(lambda s: s["update_auto"].__setitem__("told", v))
        push_msg("Update verfügbar", "Version %s liegt bereit. Installiert wird sie erst nach deinem Klick." % v, "update")


def scheduler():
    ki_token_apply()
    time.sleep(8)
    claude_check()
    last_check = time.time()
    while True:
        try:
            cfg = load_cfg()
            now = dt.datetime.now()
            data = ui_get(wait=False)
            due = 6 * 3600 if _claude["status"] == "ok" else 600     # nicht angemeldet: alle 10 Minuten neu prüfen
            if time.time() - last_check > due and not job_running():
                claude_check()
                last_check = time.time()
            # jede Aufgabe für sich: ein Fehler in einer (z. B. kaputter Wert) hält die anderen nicht an
            for step in (lambda: tick_reminders(cfg, data, now), lambda: tick_routines(cfg, now),
                         lambda: tick_preps(cfg, data, now),
                         lambda: tick_pruefung(cfg, now),            # immer vor der Sicherung
                         lambda: not cfg.get("beispiel") and backup_due(cfg, now) and backup_start(cfg),
                         lambda: tick_mobil(cfg, data, now),
                         lambda: tick_contacts(cfg),
                         lambda: tick_vorschlaege(cfg, now),
                         lambda: tick_update(cfg, data, now),
                         lambda: tick_client_templates(cfg, now),
                         lambda: tick_talk(cfg),
                         lambda: HOOKS["status_changed"](ampel())):
                try:
                    step()
                except Exception:
                    traceback.print_exc()
        except Exception:
            traceback.print_exc()
        time.sleep(30)


# ======================================================================= Sprachaufnahme
class Recorder:
    def __init__(self):
        self.state, self.target, self.meta = "idle", None, {}
        self.chunks, self.levels, self.text, self.error, self.started, self.result = [], [], "", "", 0, None
        self.stream, self.model, self.model_name, self.lock, self.loading = None, None, None, threading.Lock(), threading.Lock()

    def available(self):
        # Nur nachsehen, ob die Pakete da sind (find_spec), nicht laden: das Laden von faster_whisper dauert unter Windows
        # mehrere Sekunden und hat die Einstellungen beim ersten Öffnen ausgebremst.
        import importlib.util
        miss = [m for m in ("sounddevice", "numpy") if importlib.util.find_spec(m) is None]
        if miss:
            return False, "Aufnahme-Pakete fehlen (%s). Bitte die Installation erneut ausführen." % ", ".join(miss)
        if importlib.util.find_spec("faster_whisper") is None:
            return False, "Spracherkennung fehlt (faster_whisper). Bitte die Installation erneut ausführen."
        return True, ""

    def start(self, target, meta=None):
        with self.lock:
            if self.state == "recording":
                return self.status()
            if self.state in ("transcribing", "loading"):
                raise c.Conflict("Die vorige Aufnahme wird noch verschriftet. Bitte einen Moment warten.")
            if TALK.active:
                raise c.Conflict("Gerade läuft eine Gesprächsaufnahme. Das Diktat geht wieder, sobald sie beendet ist.")
            ok, msg = self.available()
            if not ok:
                self.state, self.error = "error", msg
                raise c.Conflict(msg)
            import sounddevice as sd
            self.chunks, self.levels, self.text, self.error, self.result = [], [], "", "", None
            self.target, self.meta, self.started = target, meta or {}, time.time()

            def cb(indata, frames, t, status):
                self.chunks.append(indata.copy())
                import numpy as np
                self.levels = (self.levels + [float(np.sqrt(np.mean(indata ** 2)))])[-60:]
            try:
                self.stream = sd.InputStream(samplerate=16000, channels=1, dtype="float32", callback=cb, blocksize=1600)
                self.stream.start()
            except Exception as ex:
                self.state, self.error = "error", "Mikrofon nicht verfügbar: %s" % ex
                raise c.Conflict(self.error)
            self.state = "recording"
            HOOKS["status_changed"](ampel())
            return self.status()

    def stop(self, cancel=False):
        with self.lock:
            if self.state != "recording":
                return self.status()
            try:
                self.stream.stop()
                self.stream.close()
            except Exception:
                pass
            self.stream = None
            if cancel:
                self.state = "idle"
                HOOKS["status_changed"](ampel())
                return self.status()
            self.state = "transcribing"
            chunks, self.chunks = self.chunks, []
        threading.Thread(target=self._transcribe, args=(chunks,), daemon=True).start()
        HOOKS["status_changed"](ampel())
        return self.status()

    def _save_wav(self, audio):
        """Aufnahme vor dem Verschriften sichern: Scheitert die Spracherkennung, ist das Diktat nicht verloren."""
        import wave
        import numpy as np
        d = DATA_DIR / "aufnahmen"
        d.mkdir(parents=True, exist_ok=True)
        p = d / ("diktat-%s.wav" % time.strftime("%Y%m%d-%H%M%S"))
        pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes()
        with wave.open(str(p), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(pcm)
        return p

    def load(self):
        """Das eingestellte Sprachmodell, einmal geladen für Diktat und Gespräche."""
        with self.loading:
            name = load_cfg()["app"]["whisper_model"]
            if self.model is None or self.model_name != name:
                from faster_whisper import WhisperModel
                self.model = WhisperModel(name, device="cpu", compute_type="int8", download_root=str(DATA_DIR / "models"))
                self.model_name = name
            return self.model

    def _transcribe(self, chunks=None):
        wav = None
        try:
            import numpy as np
            chunks = self.chunks if chunks is None else chunks
            audio = np.concatenate(chunks).flatten() if chunks else np.zeros(0, dtype="float32")
            if len(audio) < 16000 * 0.6:
                raise c.Conflict("Die Aufnahme war zu kurz.")
            try:
                wav = self._save_wav(audio)
            except Exception as ex:
                print("Aufnahme sichern:", ex)
            cfg = load_cfg()
            if self.model is None or self.model_name != cfg["app"]["whisper_model"]:
                self.state = "loading"
                self.load()
                self.state = "transcribing"
            voc = whisper_vocab(cfg) if cfg["app"].get("whisper_vocab", True) else ""
            segs, _ = self.model.transcribe(audio, language=ui_lang(), vad_filter=True, beam_size=5,
                                            initial_prompt=("Notiz auf Deutsch. Namen: " + voc + ".") if voc else None)
            self.text = " ".join(s.text.strip() for s in segs).strip()
            if not self.text:
                raise c.Conflict("Ich habe nichts verstanden. Bitte noch einmal.")
            self.state = "done"
            if self.target and self.target != "auto":
                self.result = assign(self.target, self.text, self.meta)
            if wav:      # Text ist da: die Sicherheitskopie der Aufnahme (Programmdaten, nicht Vault) wird nicht mehr gebraucht
                try:
                    wav.unlink()
                except Exception:
                    pass
        except Exception as ex:
            traceback.print_exc()
            msg = str(ex)
            if wav and wav.exists() and not self.text:
                msg += " Die Aufnahme ist gesichert: %s" % wav
            self.state, self.error = "error", msg
        HOOKS["status_changed"](ampel())

    def status(self):
        return {"state": self.state, "target": self.target, "meta": self.meta, "secs": int(time.time() - self.started) if self.started else 0,
                "levels": [round(x, 4) for x in self.levels[-40:]], "text": self.text, "error": self.error, "result": self.result,
                "model": load_cfg()["app"]["whisper_model"], "model_ready": self.model is not None}


REC = Recorder()


# ======================================================================= Gespräche aufnehmen und auswerten (conversation.py)
TALK = conversation.Recorder(DATA_DIR / "aufnahmen", lambda: HOOKS["status_changed"](ampel()))
_talk = {"queue": [], "id": "", "step": "", "share": 0.0, "stop": False}       # Verschriften, immer eines nach dem anderen
_talk_ai = {}           # Aufnahme-ID → {"state": waiting|error, "error"}
_talk_lock, _talk_jot = threading.Lock(), threading.Lock()
c.CLOSED_HOOK = conversation.closed_to_ai


def talk_dir(tid):
    d = conversation.folder(TALK.root, tid)
    if not d.is_dir():
        raise c.Conflict("Die Tonaufnahme gibt es nicht mehr.")
    return d


def talk_start(cfg, req):
    s = lambda f, n=200: conversation.one_line(req.get(f), n)
    if REC.state in ("recording", "loading", "transcribing"):
        raise c.Conflict("Gerade läuft ein Diktat. Bitte einen Moment warten.")
    ok_, msg = REC.available()
    if not ok_:
        raise c.Conflict(msg)
    return TALK.start(talk_meta(cfg, req, s))


def talk_meta(cfg, req, s):
    """Was vor der Aufnahme feststeht. Die Zustimmung bekommt den Zeitpunkt, an dem sie bestätigt wurde."""
    if req.get("consent") is not True:
        raise c.Conflict("Bitte zuerst bestätigen, dass alle Beteiligten der Aufnahme zugestimmt haben.")
    vault, project, note = Path(cfg["vault_path"]), s("project"), s("note", 600)
    if project:
        project = workplace.project(project)["name"]
    if note and not c.safe_path(vault, note).is_file():
        note = ""
    try:
        count = max(0, min(12, int(req.get("speakers") or 0)))
    except (TypeError, ValueError):
        count = 0
    people = [conversation.plain_name(x) for x in req.get("people") or [] if conversation.plain_name(x)][:30] if isinstance(req.get("people"), list) else []
    length = req.get("length") if req.get("length") in conversation.LENGTHS else conversation.settings(cfg["app"])["length"]
    return {"consent": dt.datetime.now().isoformat(timespec="seconds"), "title": s("title", 90) or "Gespräch", "project": project, "note": note, "people": people, "speakers": count,
            "ai": req.get("ai") is not False, "length": length, "vault": str(vault)}


def talk_import(cfg, req, name, body):
    """Eine vorhandene Tondatei, zum Beispiel vom Handy, geht denselben Weg wie eine Aufnahme."""
    ext = Path(name).suffix.lower()
    if ext not in (".wav", ".mp3", ".m4a", ".aac", ".ogg", ".opus", ".webm", ".flac", ".mp4", ".wma"):
        raise c.Conflict("Diese Datei ist keine Tondatei, die work/place lesen kann.")
    m = talk_meta(cfg, req, lambda f, n=200: conversation.one_line(req.get(f), n))
    TALK.root.mkdir(parents=True, exist_ok=True)
    with _talk_lock:
        tid = conversation.new_id(TALK.root)
        d = TALK.root / tid
        d.mkdir()
    (d / ("import" + ext)).write_bytes(body)
    day = c.valid_iso(str(req.get("day") or "")) or dt.date.today().isoformat()
    conversation.meta_write(d, id=tid, state="saved", created=day + dt.datetime.now().strftime("T%H:%M:%S"), **m)
    talk_queue(tid)
    return tid


def talk_queue(tid, count=None):
    """Aufnahme verschriften lassen. count: neue Zahl der Sprecher, dann bleibt der Text und nur die Zuordnung entsteht neu."""
    d = talk_dir(tid)
    with _talk_lock:
        if _talk["id"] == tid or any(x[0] == tid for x in _talk["queue"]):
            return
        _talk["queue"].append((tid, count))
        conversation.meta_write(d, state="queued", error="", **({} if count is None else {"speakers": count}))
        if len(_talk["queue"]) == 1 and not _talk["id"]:
            threading.Thread(target=talk_work, daemon=True).start()


def talk_work():
    while True:
        with _talk_lock:
            if not _talk["queue"]:
                _talk.update(id="", step="", share=0.0)
                return
            tid, count = _talk["queue"].pop(0)
            _talk.update(id=tid, step="", share=0.0, stop=False)
        d = TALK.root / tid
        bg_start("talk", "Gespräch verschriften")
        text, art = "", "ok"
        try:
            rel = talk_transcribe(d, count is not None)
            text = "Gespräch verschriftet: " + Path(rel).stem
        except conversation.Cancelled:
            conversation.meta_write(d, state="saved", error="Angehalten.")
        except Exception as ex:
            traceback.print_exc()
            msg = str(ex) if isinstance(ex, (c.Conflict, ValueError)) else "Das Verschriften ist fehlgeschlagen (%s)." % str(ex)[:160]
            if d.is_dir():
                conversation.meta_write(d, state="saved", error=msg)
            text, art = "Gespräch nicht verschriftet: " + msg, "fehler"
        bg_end("talk", text, art)
        ui_refresh_soon()


BAUSTEIN = "Baustein für die Sprechertrennung wird geladen, nur beim ersten Mal"


def talk_transcribe(d, again=False):
    """Ton → Text mit Sprechern → Notiz im Vault. again: nur die Sprecher neu zuordnen."""
    cfg, m, models = load_cfg(), conversation.meta_read(d), DATA_DIR / "models"
    S, vault, left = conversation.settings(cfg["app"]), Path(cfg["vault_path"]), ""
    if m.get("vault") != str(vault):
        raise c.Conflict("Das Gespräch gehört zu einem anderen Arbeitsbereich. Bitte dorthin wechseln und noch einmal starten.")

    def step(name, a=0.0, b=1.0):
        def f(share):
            if _talk["stop"]:
                raise conversation.Cancelled()
            _talk.update(step=name, share=round(a + (b - a) * min(1, share), 3))
        f(0)
        return f
    stop = lambda: _talk["stop"]
    conversation.meta_write(d, state="transcribing", error="")
    step("Ton wird gelesen")
    src = conversation.sound(d) or next(iter(sorted(d.glob("import.*"))), None)
    if not src:
        raise c.Conflict("Die Tonaufnahme gibt es nicht mehr.")
    if src.name == "ton.wav":
        conversation.repair(src)
    x = conversation.load(src)
    secs = len(x) / conversation.RATE
    if secs < 1:
        raise c.Conflict("Die Aufnahme war zu kurz.")
    try:
        words = [tuple(w) for w in json.loads((d / "worte.json").read_text(encoding="utf-8"))]
    except (OSError, ValueError):
        words = None
    if words is None:
        if S["engine"] == "parakeet":
            try:
                step(BAUSTEIN)
                conversation.install_sherpa()
                conversation.fetch("parakeet", models, step("Sprachmodell wird geladen, nur beim ersten Mal"), stop)
                words = conversation.parakeet_words(x, models, step("Text entsteht"), stop)
            except (c.Conflict, RuntimeError, OSError) as ex:
                left = "Parakeet ließ sich nicht nutzen, der Text kommt von Whisper. "
                print("Parakeet:", ex)
        if words is None:
            step("Text entsteht")
            voc = whisper_vocab(cfg) if cfg["app"].get("whisper_vocab", True) else ""
            voc = ", ".join((m.get("people") or []) + ([voc] if voc else []))[:600]
            words = conversation.whisper_words(x, REC.load(), ui_lang(), "Gespräch auf Deutsch. Namen: %s." % voc if voc and ui_lang() == "de" else "", step("Text entsteht"), stop)
        (d / "worte.json").write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")
    segs = []
    if m.get("speakers") == 1 or not S["speakers"]:
        pass
    else:
        try:
            step(BAUSTEIN)
            conversation.install_sherpa()
            for name in ("segmentation", "voices"):
                conversation.fetch(name, models, step("Modell für die Sprechertrennung wird geladen, nur beim ersten Mal"), stop)
            segs = conversation.speakers(x, models, m.get("speakers") or 0, step("Sprecher werden getrennt"), stop)
        except conversation.Cancelled:
            raise
        except Exception as ex:
            traceback.print_exc()
            left += "Die Sprecher ließen sich nicht trennen. %s Später geht es mit „Neu trennen“ noch einmal." % (ex if isinstance(ex, c.Conflict) else "(%s)" % str(ex)[:120])
    step("Notiz wird geschrieben")
    T = conversation.turns(words, segs)
    with _talk_jot:
        m = conversation.meta_read(d)               # Notizen, die während des Verschriftens dazukamen
        rel = conversation.write_note(vault, m, T, secs, bool(segs) or m.get("speakers") == 1)
        conversation.meta_write(d, state="finishing", note=rel, notes="")
    first = not m.get("ready_at")
    if src.name != "ton.mp3":
        conversation.to_mp3(d, x)
    conversation.meta_write(d, state="ready", ready_at=time.time(), note=rel, seconds=round(secs), error=left)
    if first:           # jedes Gespräch steht als Verweis in der Daily Note seines Tages, die Notiz selbst liegt nur einmal
        project = "\n\nProjekt: [[%s|%s]]" % (workplace.project(m["project"])["path"][:-3], m["project"]) if m.get("project") else ""
        append_daily(conversation.LINKED + "[[%s|%s]]%s" % (rel[:-3], Path(rel).stem, project), "## Gespräch: " + m["title"], past_day(m["created"][:10]))
    if first and m.get("ai", True) and T:
        try:
            talk_ai(cfg, rel, m["length"])
        except c.Conflict as ex:
            _talk_ai[m["id"]] = {"state": "error", "error": str(ex)}
    talk_clear(cfg)
    return rel


def talk_clear(cfg):
    n = len(conversation.clear_old(TALK.root, conversation.settings(cfg["app"])["keep_days"]))
    if n:
        akt_log("%s gelöscht, die Transkripte bleiben" % ("1 Tonaufnahme" if n == 1 else "%d Tonaufnahmen" % n))


def talk_me(cfg):
    return [x for x in [(cfg["app"].get("user_name") or "").strip()] + list(cfg.get("self_names") or []) if x]


def talk_project(vault, rel, n):
    """Zu welchem Projekt die Notiz gehört: nach ihrem Ordner, sonst nach der Zeile „Projekt: [[…]]“."""
    hit = filing.project_of(workplace.projects(), rel)
    if not hit:
        line = next((l for l in n.lines[:40] if l.startswith("Projekt: [[")), "")
        hit = next((p for p in workplace.projects() if line and "[[%s|" % p["path"][:-3] in line), None)
    return hit["name"] if hit else ""


def talk_ai(cfg, rel, length, only_summary=False):
    """Zusammenfassung und Vorschläge bestellen. Gespräche „ohne KI“ gehen nie hinaus."""
    vault = Path(cfg["vault_path"])
    n = conversation.read_note(vault, rel)
    tid = n.head("aufnahme")
    if not conversation.ID.fullmatch(tid):
        raise c.Conflict("In dieser Notiz steht kein aufgenommenes Gespräch.")
    if n.head("ki") == "nein":
        raise c.Conflict("Dieses Gespräch ist für die KI gesperrt.")
    if length not in conversation.LENGTHS:
        raise c.Conflict("Unbekannte Länge")
    ai_ready()
    if (_talk_ai.get(tid) or {}).get("state") == "waiting":
        raise c.Conflict("Die KI arbeitet schon an diesem Gespräch.")
    project = talk_project(vault, rel, n)
    known = workplace.kern_read(vault, lambda k: [conversation._words(r["kind"], r["data"]) for r in conversation.rows(k, tid)]) if workplace.kern_on(vault) and not only_summary else []
    names = [x for x in n.names() if not x.startswith(conversation.SPEAKER + " ")] + [re.sub(r"[\"\[\]]", "", x).strip() for x in n.head("kontakte").strip("[]").split(",")]
    if project:
        names += [str(x) for x in workplace.project(project).get("kontakte") or []]
    places = talk_places(vault) if not project and not only_summary else ""       # liegt es im Projekt, ist der Ort entschieden
    me = (talk_me(cfg) or [""])[0]
    day = c.valid_iso(n.head("date") or n.head("datum")) or dt.date.today().isoformat()
    _talk_ai[tid] = {"state": "waiting"}
    enqueue("talk", {"id": tid, "rel": rel, "vault": str(vault), "project": project, "length": length, "only": only_summary,
                     "prompt": conversation.prompt(Path(rel).stem[13:] or "Gespräch", day, project, n.section(conversation.TRANSCRIPT), length, names, me, known, only_summary, n.section(conversation.NOTES), places)}, front=True)


def talk_places(vault):
    """Projekte und Ordner, aus denen die KI einen Ablageort vorschlagen kann."""
    P = sorted((p for p in workplace.projects() if p.get("is_dir") and p.get("group") != "done"), key=lambda p: p["name"].lower())
    return "\n".join(["- Projekt: %s%s" % (p["name"], " (%s)" % p["kunde"] if p.get("kunde") else "") for p in P[:200]] + ["- Ordner: " + o for o in einsortieren.ordnerliste(vault, P) if not filing.shut(o)])


def talk_place(vault, w):
    """Aus der Antwort der KI: der Ordner im Vault, wenn es ihn gibt."""
    z = einsortieren.ziel(vault, workplace.projects(), w.get("project"), w.get("folder")) if w.get("project") or w.get("folder") else None
    if not z:
        return None
    p = filing.project_of(workplace.projects(), z["ordner"])
    folder = p["dir"] + "/Gespräche" if p else z["ordner"]
    return None if filing.shut(folder) else {"folder": folder, "why": w.get("why") or ""}


def talk_ai_done(j, p):
    res = {"state": "error", "error": "Die KI hat keine lesbare Antwort geliefert. Bitte noch einmal versuchen."}
    try:
        if j["status"] == "failed":
            res["error"] = (j.get("message") or "Die KI hat nicht geantwortet.")[:200]
        else:
            found = conversation.parse(Path(j["log"]).read_text(encoding="utf-8", errors="ignore"))
            vault = Path(p["vault"])
            if found and found["summary"]:
                body = found["summary"]
                conversation.change_note(vault, p["rel"], lambda n: (n.set_section(conversation.SUMMARY, body, ("Aufnahme", conversation.NOTES, conversation.TRANSCRIPT)),
                                                                    n.set_head("zusammenfassung", p["length"] + " " + conversation.sign_of(body))))
            if found and not p["only"] and workplace.kern_on(vault):
                n = conversation.read_note(vault, p["rel"])
                w = talk_place(vault, found["place"]) if not talk_project(vault, p["rel"], n) else None
                items = found["items"] + ([("place", w)] if w and w["folder"] != p["rel"].rsplit("/", 1)[0] else [])
                workplace.kern_read(vault, lambda k: conversation.store(k, p["id"], p["rel"], p["project"], items))
            if found:
                res = None
        try:            # die Antwort enthält Teile des Gesprächs und bleibt nicht im Protokollordner liegen
            Path(j["log"]).unlink()
        except OSError:
            pass
    except Exception as ex:
        traceback.print_exc()
        if isinstance(ex, c.Conflict):
            res["error"] = str(ex)
    if res:
        _talk_ai[p["id"]] = res
    else:
        _talk_ai.pop(p["id"], None)
        push_msg("Gespräch ausgewertet", Path(p["rel"]).stem, "note:" + p["rel"], art="talk")
    ui_refresh_soon()


def talk_state(cfg):
    """Für die Anzeige auf jeder Seite: Was läuft, was wartet auf eine Antwort?"""
    vault = str(cfg.get("vault_path") or "")
    L = [m for m in conversation.all_meta(TALK.root) if m.get("vault") == vault]
    wait = [{f: m.get(f) for f in ("id", "title", "project", "created", "state", "error")} | {"secs": m.get("seconds") or round(conversation.seconds(TALK.root / m["id"]))}
            for m in L if m["state"] in ("saved", "interrupted")]
    return {"rec": TALK.status(), "work": {f: _talk[f] for f in ("id", "step", "share")} | {"queue": len(_talk["queue"])}, "waiting": wait}


def talk_view(cfg, req):
    """Ein Gespräch: über die ID der Aufnahme, solange es noch keine Notiz gibt, sonst über die Notiz."""
    vault, rel, tid = Path(cfg["vault_path"]), str(req.get("rel") or ""), str(req.get("id") or "")
    m = conversation.meta_read(talk_dir(tid)) if tid and not rel else None
    if m and m.get("state") == "ready":
        rel = m.get("note") or ""
    if not rel:
        if not m:
            raise c.Conflict("Die Tonaufnahme gibt es nicht mehr.")
        return {"id": tid, "rel": "", "state": m["state"], "title": m["title"], "project": m.get("project", ""), "error": m.get("error", ""), "secs": m.get("seconds") or round(conversation.seconds(TALK.root / tid)),
                "ai": m.get("ai", True), "day": m["created"][:10], "jot": m.get("notes", ""), "work": talk_state(cfg)}
    n = conversation.read_note(vault, rel)
    tid = n.head("aufnahme")
    if not conversation.ID.fullmatch(tid):
        raise c.Conflict("In dieser Notiz steht kein aufgenommenes Gespräch.")
    d = TALK.root / tid
    m = conversation.meta_read(d) or {}
    S, sound = conversation.settings(cfg["app"]), conversation.sound(d) if d.is_dir() else None
    until = dt.date.fromtimestamp(m["ready_at"] + S["keep_days"] * 86400).isoformat() if sound and m.get("ready_at") and S["keep_days"] >= 0 else ""
    on = workplace.kern_on(vault)
    sug = workplace.kern_read(vault, lambda k: conversation.rows(k, tid)) if on else []
    people = [x for x in (re.sub(r"[\"\[\]]", "", y).strip() for y in n.head("kontakte").strip("[]").split(",")) if x]
    return {"id": tid, "rel": rel, "state": m.get("state") or "ready", "title": Path(rel).stem[13:] or Path(rel).stem, "day": rel.rsplit("/", 1)[-1][:10], "project": talk_project(vault, rel, n), "people": people, "me": (talk_me(cfg) or [""])[0],
            "turns": n.turns(), "names": n.names(), "summary": n.section(conversation.SUMMARY), "notes": n.section(conversation.NOTES), "length": (n.head("zusammenfassung") or S["length"]).split(" ")[0], "mine": n.summary_mine(),
            "ai": n.head("ki") != "nein", "consent": n.head("zustimmung"), "sound": bool(sound), "until": until, "words": (d / "worte.json").is_file() and bool(sound), "error": m.get("error", ""),
            "suggestions": [x for x in sug if x["kind"] != "place"], "place": next(({"id": x["id"]} | x["data"] for x in sug if x["kind"] == "place" and x["status"] == "open"), None), "db": on, "job": _talk_ai.get(tid), "work": talk_state(cfg), "projects": [p["name"] for p in workplace.projects() if p.get("group") != "done"]}


def talk_do(cfg, op, req):
    vault, tid, rel = Path(cfg["vault_path"]), str(req.get("id") or ""), str(req.get("rel") or "")
    if op == "start":
        return {"id": talk_start(cfg, req)}
    if op == "pause":
        TALK.pause()
    elif op == "resume":
        TALK.resume()
    elif op == "stop":
        tid = TALK.stop(bool(req.get("discard")))
        if tid:
            talk_queue(tid)
        return {"id": tid}
    elif op == "state":
        return talk_state(cfg)
    elif op == "setup":                 # was das Startfenster braucht
        ok_, msg = REC.available()
        S = conversation.settings(cfg["app"])
        return {"ok": ok_, "error": "" if ok_ else msg, "length": S["length"], "keep_days": S["keep_days"], "separate": S["speakers"], "projects": [p["name"] for p in workplace.projects() if p.get("group") != "done"]}
    elif op == "jot":                   # eigene Notizen während des Gesprächs, sie ziehen mit dem Transkript in die Gesprächsnotiz um
        with _talk_jot:
            d = talk_dir(tid)
            if (conversation.meta_read(d) or {}).get("state") in ("finishing", "ready"):
                raise c.Conflict("Das Gespräch ist fertig. Bitte in der Gesprächsnotiz weiterschreiben.")
            conversation.meta_write(d, notes=re.sub(r"(?m)^#{1,2} ", "### ", str(req.get("text") or "")[:20000]))
    elif op == "transcribe":
        talk_queue(tid)
    elif op == "again":                 # Sprecher neu trennen
        m = conversation.meta_read(talk_dir(tid)) or {}
        if not conversation.sound(TALK.root / tid):
            raise c.Conflict("Die Tonaufnahme ist schon gelöscht, die Sprecher lassen sich nicht mehr neu trennen.")
        conversation.meta_write(TALK.root / tid, note=rel or m.get("note", ""))
        talk_queue(tid, max(0, min(12, int(req.get("speakers") or 0))))
    elif op == "cancel":
        with _talk_lock:
            if _talk["id"] == tid:
                _talk["stop"] = True
            for x in [x for x in _talk["queue"] if x[0] == tid]:
                _talk["queue"].remove(x)
                conversation.meta_write(TALK.root / tid, state="saved")
    elif op == "drop":                  # nur der Ton, eine Notiz bleibt
        d = talk_dir(tid)
        if _talk["id"] == tid or TALK.id == tid:
            raise c.Conflict("Diese Aufnahme wird gerade benutzt.")
        conversation.remove(d)
        log_protocol("Tonaufnahme gelöscht: " + tid)
    elif op == "rename":
        only = req.get("line")
        old, new = str(req.get("old") or ""), str(req.get("new") or "")
        conversation.change_note(vault, rel, lambda n: n.rename(old, new, only if isinstance(only, int) else None))
        if not isinstance(only, int) and conversation.NUMBERED.fullmatch(old) and workplace.kern_on(vault):
            tid = conversation.read_note(vault, rel).head("aufnahme")
            workplace.kern_read(vault, lambda k: conversation.revise(k, tid, lambda x: conversation.named(x, old, conversation.plain_name(new))))
    elif op == "list":
        P = sorted((p for p in workplace.projects() if p.get("is_dir")), key=lambda p: -len(p["dir"]))
        return {"items": [dict(x, project=next((p["name"] for p in P if x["rel"].startswith(p["dir"] + "/")), "")) for x in conversation.listing(vault)]}
    elif op == "project":
        return talk_assign(cfg, vault, rel, str(req.get("project") or ""))
    elif op == "ai":
        n = conversation.read_note(vault, rel)
        if n.summary_mine() and not req.get("sure"):
            return {"ask": "summary"}
        talk_ai(cfg, rel, str(req.get("length") or ""), bool(req.get("only")))
    elif op in ("reject", "reopen"):
        workplace.kern_read(vault, lambda k: conversation.answer(k, tid, req.get("ids") or [], "rejected" if op == "reject" else "open"))
    elif op == "edit":
        workplace.kern_read(vault, lambda k: conversation.edit(k, tid, str(req.get("sid") or ""), req.get("data") if isinstance(req.get("data"), dict) else {}))
    elif op == "accept":
        ids = [str(x) for x in req.get("ids") or []]
        return talk_people(cfg, vault, {tid: ids}, req) or talk_accept(cfg, vault, tid, rel, ids)
    elif op == "ics":
        return talk_ics(vault, tid, str(req.get("sid") or ""))
    else:
        raise c.Conflict("Unbekannte Aktion")
    return {}


_talk_accept = threading.Lock()


def talk_assign(cfg, vault, rel, project, folder=""):
    """Gespräch einem Projekt zuordnen, daraus lösen oder in einen gewählten Ordner legen (folder, dann gilt das Projekt dieses Ordners). Offene Vorschläge gehen mit, übernommene bleiben, wo sie sind."""
    if folder:
        folder = filing.check(vault, folder)
        project = (filing.project_of(workplace.projects(), folder) or {}).get("name") or ""
    with _talk_accept:
        n = conversation.read_note(vault, rel)
        tid = n.head("aufnahme")
        if not conversation.ID.fullmatch(tid):
            raise c.Conflict("In dieser Notiz steht kein aufgenommenes Gespräch.")
        with _talk_lock:
            if _talk["id"] == tid or any(x[0] == tid for x in _talk["queue"]):
                raise c.Conflict("Das Gespräch wird gerade verschriftet. Bitte danach zuordnen.")
        if (_talk_ai.get(tid) or {}).get("state") == "waiting":
            raise c.Conflict("Die KI liest das Gespräch gerade. Bitte danach zuordnen.")
        left = conversation.made_from(vault, rel)
        if any((_oki.get(r) or {}).get("status") in ("wartet", "läuft") for r in [rel] + left) or docs_open(rel):
            raise c.Conflict("Die KI arbeitet gerade an diesem Gespräch. Bitte danach zuordnen.")
        was, day = talk_project(vault, rel, n), Path(rel).name[:10]
        if not c.valid_iso(day):
            day = c.valid_iso(n.head("date") or n.head("datum")) or dt.date.today().isoformat()
        new, moved = conversation.assign(vault, rel, project, day, daily_path(vault, dt.date.fromisoformat(day)).relative_to(vault).as_posix(), folder)
        d = TALK.root / tid
        if d.is_dir() and conversation.meta_read(d):
            conversation.meta_write(d, note=new, project=project)
        if workplace.kern_on(vault):
            workplace.kern_read(vault, lambda k: conversation.revise(k, tid, lambda x: dict(x, project=project) if (x.get("project") or "") == was else x, new))
            workplace.kern_read(vault, lambda k: conversation.settle(k, tid, new.rsplit("/", 1)[0]))
    file_moved(vault, moved)
    return {"rel": new, "project": project, "left": [r for r in left if r not in moved]}


def file_moved(vault, moved, whole=None, short=True):
    """Nach dem Verschieben oder Umbenennen: Verweise, Verzeichnis und Verlauf zeigen auf den neuen Ort. whole: {alter Ordner: neuer Ordner}, wenn alle Dateien aus ihm stammen."""
    filing.relink(vault, moved, workplace.projects(), short)
    if workplace.kern_on(vault):
        for a, b in (whole or moved).items():
            if a != b:
                workplace.kern_read(vault, lambda k: k.moved(a, b))

    def follow(st):                     # was die KI an der Datei getan hat, bleibt unter dem neuen Ort sichtbar
        for key in ("office_chat", "office_merk"):
            for a, b in moved.items():
                if a != b and a in (st.get(key) or {}):
                    st[key][b] = st[key].pop(a)
    state_update(follow)
    ui_refresh_soon()


def file_frozen(vault, rel):
    """Warum der Inhalt dieser Datei feststeht (gestellte Rechnung, verschicktes Angebot), sonst leer."""
    return workplace.kern_read(vault, lambda k: filing.frozen(k, rel)) if workplace.kern_on(vault) else ""


def file_hold(vault, rel):
    return workplace.kern_read(vault, lambda k: filing.hold(vault, rel, k)) if workplace.kern_on(vault) else filing.hold(vault, rel)


def files_known(vault):
    """Was work/place über Änderungen an Dateien weiß: aus dem Protokoll und den Aufträgen an die KI, gelesen und nicht gespeichert."""
    return file_history.events(file_history.log_tail(vault), state_get().get("office_chat") or {})


def files_recent(cfg, vault, req):
    """Seite „Dateien“: der Verlauf rechts, die Zahlen an den Ordnern, Favoriten und Farben. Wartet nie auf die Platte."""
    files, busy, at = file_history.FILES.get(vault, cfg)
    if files is None:
        return {"ready": False, "marks": file_marks(vault)}
    days, news = int(req.get("days", 1)), int(req.get("news") or 0)
    r = file_history.recent(files, files_known(vault), days if days in (0, 1, 7, 30) else 1, str(req.get("dir") or ""), str(req.get("q") or "")[:300], group=str(req.get("group") or ""), news=news if news in (1, 7, 30) else None)
    return dict(r, marks=file_marks(vault), ready=True, busy=busy, read_at=dt.datetime.fromtimestamp(at).isoformat(timespec="seconds"), files=len(files))


MARK_COLORS = ("red", "orange", "yellow", "green", "teal", "blue", "purple")


def file_marks(vault):
    """Favoriten und Ordnerfarben: [{rel, dir, there, fav, color}]. there ist False, wenn an diesem Ort nichts mehr liegt."""
    out = []
    for rel, (fav, color) in sorted((workplace.kern_read(vault, lambda k: k.marks()) if workplace.kern_on(vault) else {}).items(), key=lambda x: x[0].rsplit("/", 1)[-1].casefold()):
        p = vault / rel
        there = p.exists()
        out.append({"rel": rel, "dir": p.is_dir() if there else bool(color) or not re.search(r"\.\w{1,5}$", rel), "there": there, "fav": fav, "color": color})
    return out


def file_mark(vault, req):
    """Eine Datei oder einen Ordner als Favorit merken, einem Ordner eine Farbe geben. Beides steht in der Datenbank beim Pfad."""
    rel = str(req.get("path") or "").replace("\\", "/").strip("/")
    fav, color = req.get("fav"), req.get("color")
    p = vault / rel
    if not workplace.kern_on(vault):
        raise c.Conflict("Favoriten und Farben brauchen die Datenbank. Sie entsteht unter Einstellungen › Datenbank.")
    if not rel or ".." in rel.split("/") or not c.inside(vault, p):
        raise c.Conflict("Pfad nicht erlaubt")
    if not p.exists() and (fav or color):          # einen Eintrag wegnehmen geht auch, wenn dort nichts mehr liegt
        raise c.Conflict("Das gibt es nicht mehr. Bitte neu wählen.")
    if color is not None and (color not in ("", *MARK_COLORS) or color and not p.is_dir()):
        raise c.Conflict("Eine Farbe gibt es nur für Ordner.")
    workplace.kern_read(vault, lambda k: k.mark(rel, None if fav is None else bool(fav), color))
    return {"marks": file_marks(vault)}


def folder_favorites(cfg, vault):
    """Pfade der Favoriten. Jeder übliche Ordner (filing.usual_folders) bekommt einmal von selbst einen Stern. Ohne Datenbank sind es genau diese."""
    usual = filing.usual_folders(vault, vorlagen.shared_dir(vault, cfg))
    if not workplace.kern_on(vault):
        return usual
    workplace.kern_read(vault, lambda k: k.first_favorites(usual))
    return [rel for rel, (fav, _) in workplace.kern_read(vault, lambda k: k.marks()).items() if fav]


def folder_level(cfg, vault, rel, files, main=False):
    """Ein Ordner des Vaults. keep: Warum ein Ordner seinen Namen behält, sonst leer. main: nur die Favoriten-Ordner."""
    r = filing.favorite_level(vault, folder_favorites(cfg, vault), vorlagen.shared_dir(vault, cfg), files) if main else filing.level(vault, rel, files)
    P, own = workplace.projects(), folders_used(cfg, vault)
    for d in r["dirs"]:
        d["keep"] = filing.folder_keep(vault, d["rel"], P, own)
    return r


def folders_used(cfg, vault):
    """Ordner, auf die eine Einstellung oder ein Auftrag zeigt."""
    out = {vorlagen.own_dir(vault, cfg), vorlagen.shared_dir(vault, cfg), *file_history.skipped(vault, cfg)}
    if workplace.kern_on(vault):
        out |= {r[0] for r in workplace.kern_read(vault, lambda k: k.db.execute("SELECT folder FROM contract WHERE folder <> '' AND deleted IS NULL").fetchall())}
    return {str(x).replace("\\", "/") for x in out if x}


def folder_free(cfg, vault, rel):
    """Prüft vor dem Umbenennen oder Wegräumen, ob der Ordner frei ist, und gibt seine Dateien zurück."""
    d = vault / rel
    if not rel or ".." in rel.split("/") or not c.inside(vault, d) or not d.is_dir():
        raise c.Conflict("Diesen Ordner gibt es nicht mehr.")
    why = filing.folder_keep(vault, rel, workplace.projects(), folders_used(cfg, vault))
    if why:
        raise c.Conflict(why)
    return filing.inside(vault, rel)


def file_rename(cfg, vault, rel, name):
    """Eine Datei oder einen Ordner umbenennen. Verweise in Daily Notes und Projektnotizen ziehen mit, wie beim Verschieben."""
    rel = rel.replace("\\", "/").strip("/")
    if (vault / rel).is_dir() and rel:
        L = folder_free(cfg, vault, rel)
        for r in L:
            why = file_hold(vault, r) or ("Darin liegt ein aufgenommenes Gespräch." if r.endswith(".md") and conversation.ID.fullmatch(conversation.read_note(vault, r).head("aufnahme")) else "") \
                or ("Die KI arbeitet noch an einer Datei darin." if (_oki.get(r) or {}).get("status") in ("wartet", "läuft") or docs_open(r) else "")
            if why:
                raise c.Conflict("Der Ordner behält seinen Namen. %s: %s" % (Path(r).name, why))
        if any(x.startswith(rel + "/") for x in docs_open()):
            raise c.Conflict("Die KI legt gerade ein Dokument in diesen Ordner. Bitte danach umbenennen.")
        new = filing.give_name(vault, rel, name)
        if new != rel:
            file_moved(vault, {r: new + r[len(rel):] for r in L}, {rel: new})
            log_protocol("Ordner umbenannt: %s → %s" % (rel, new))
        return {"rel": new}
    rel = office._file(vault, rel).resolve().relative_to(vault.resolve()).as_posix()
    if rel.endswith(".md") and conversation.ID.fullmatch(conversation.read_note(vault, rel).head("aufnahme")):
        raise c.Conflict("Das ist die Notiz eines aufgenommenen Gesprächs. Sie behält ihren Namen.")
    if (_oki.get(rel) or {}).get("status") in ("wartet", "läuft") or docs_open(rel):
        raise c.Conflict("Die KI arbeitet noch an der Datei. Bitte danach umbenennen.")
    why = file_stays(vault, rel)
    if why:
        raise c.Conflict(why)
    short = file_alone(cfg, vault, rel)
    new = filing.give_name(vault, rel, name)
    if new != rel:
        file_moved(vault, {rel: new}, short=short)
        log_protocol("Umbenannt: %s → %s" % (rel, new))
    return {"rel": new}


def file_alone(cfg, vault, rel):
    """True, wenn keine zweite Datei so heißt. Nur dann meint ein Verweis ohne Ordner sicher diese Datei."""
    files, name = file_history.FILES.get(vault, cfg)[0], rel.rsplit("/", 1)[-1].casefold()
    return files is not None and not any(r != rel and r.rsplit("/", 1)[-1].casefold() == name for r, _ in files)


def files_linked(cfg, vault, old, new):
    """Notizen, in denen nach dem Umbenennen noch der alte Name steht. work/place ändert sie nicht, es nennt sie nur."""
    files = file_history.FILES.get(vault, cfg)[0] or []
    d = vault / new
    if not c.inside(vault, d):
        raise c.Conflict("Pfad nicht erlaubt")
    moved = {old + r[len(new):]: r for r in filing.inside(vault, new)} if d.is_dir() else {old: new}
    skip = file_history.skipped(vault, cfg)
    L = [r for r, _ in files if r.endswith(".md") and not file_history.own(r) and not any(r.startswith(s + "/") for s in skip) and (vault / r).is_file()]
    return {"notes": filing.still_linked(vault, moved, L, not any(r != old and r != new and r.rsplit("/", 1)[-1].casefold() == old.rsplit("/", 1)[-1].casefold() for r, _ in files))}


def folder_trash(cfg, vault, rel):
    """Einen leeren Ordner in den Papierkorb legen. Liegt noch etwas darin, bleibt er."""
    rel = rel.replace("\\", "/").strip("/")
    if [f for f in folder_free(cfg, vault, rel) if Path(f).name.lower() not in JUNK]:
        raise c.Conflict("In dem Ordner liegen noch Dateien. Nur ein leerer Ordner kommt in den Papierkorb.")
    return workplace.trash_move(vault, cfg, rel, "Leerer Ordner: " + Path(rel).name)


def file_one(cfg, vault, rel):
    """Seite „Dateien“ in der Mitte: was mit dieser Datei geschah und was mit ihr geht."""
    f = office._file(vault, rel)
    rel = f.resolve().relative_to(vault.resolve()).as_posix()
    frozen, ext = file_frozen(vault, rel), f.suffix.lower()
    run = _oki.get(rel) or {}
    p = filing.project_of(workplace.projects(), rel)
    return {"rel": rel, "name": f.name, "ext": ext[1:], "dir": rel.rsplit("/", 1)[0] if "/" in rel else "", "mtime": dt.datetime.fromtimestamp(f.stat().st_mtime).isoformat(timespec="minutes"),
            "project": (p or {}).get("name") or "", "client": (p or {}).get("kunde") or "", "pdir": (p or {}).get("dir") or "",
            "change": ext in office.EDIT and not frozen, "frozen": frozen, "plan": workplace.kern_on(vault) and workplace.kern_read(vault, lambda k: filing.written(k, rel)) == "plan", "hold": file_stays(vault, rel), "run": run.get("status") in ("wartet", "läuft"),
            "story": file_history.story(rel, f.stat().st_mtime, files_known(vault), file_versions.versions(vault, cfg, rel)["items"])}


def file_move(cfg, vault, rel, folder):
    """Eine Datei in einen anderen Ordner legen. Es gibt sie danach nur dort."""
    f = office._file(vault, rel)
    if f.suffix.lower() == ".md" and conversation.ID.fullmatch(conversation.read_note(vault, rel).head("aufnahme")):
        return talk_assign(cfg, vault, rel, "", folder)
    if (_oki.get(rel) or {}).get("status") in ("wartet", "läuft") or docs_open(rel):
        raise c.Conflict("Die KI arbeitet noch an der Datei. Bitte danach verschieben.")
    why = file_stays(vault, rel)
    if why:
        raise c.Conflict(why)
    new = filing.move(vault, rel, folder)
    if new != rel:
        file_moved(vault, {rel: new})
        log_protocol("Verschoben: %s → %s" % (rel, new))
    return {"rel": new, "project": (filing.project_of(workplace.projects(), new) or {}).get("name") or "", "left": [], "back": new != rel and "/" in rel and not filing.shut(rel.rsplit("/", 1)[0])}


def place_guess(vault, req):
    """Vorschlag, wohin ein neues Dokument kommt. Entsteht es aus einem Gespräch, gilt dessen Projekt oder der Ort, den die KI dafür vorgeschlagen hat."""
    rel, P = str(req.get("path") or ""), workplace.projects()

    def with_client(g):
        p = next((p for p in P if g["project"] and p["name"] == g["project"]), {})
        return dict(g, client=p.get("kunde") or "", pdir=p.get("dir") or "")
    if rel and not req.get("project") and not filing.project_of(P, rel) and rel.endswith(".md") and (vault / rel).is_file() and workplace.kern_on(vault):
        tid = conversation.read_note(vault, rel).head("aufnahme")
        w = next((x["data"] for x in workplace.kern_read(vault, lambda k: conversation.rows(k, tid, "open")) if x["kind"] == "place"), None) if tid else None
        p = filing.project_of(P, w["folder"]) if w else None
        if w:
            return with_client({"dir": p["dir"] + "/Dokumente" if p else w["folder"], "project": p["name"] if p else "", "why": w.get("why") or ""})
    return with_client(filing.guess(vault, P, str(req.get("text") or "")[:20000], str(req.get("project") or ""), str(req.get("kunde") or ""), rel))


def note_made(vault, rel, what):
    """Verweis in der heutigen Daily Note, beim Projekt der Datei. Die Datei selbst liegt nur an ihrem Ort."""
    p = filing.project_of(workplace.projects(), rel)
    line = "- %s: [[%s|%s]]" % (what, rel, Path(rel).name)

    def put(n):
        n.lines[:] = workplace.daily_eintrag(list(n.lines), p["name"], line, workplace.projekt_datei(p)) if p else einsortieren.unter(list(n.lines), "## Dokumente", [line])
    conversation.change_note(vault, daily_today()["path"], put)


def talk_people(cfg, vault, groups, req):
    """Before suggestions are accepted: names the user recognised as somebody known (same_as) are corrected in the suggestions. A new name close to a known one
    is asked about first, then all new names together. groups: {talk or dictation: [ids]}. Returns the question, or None."""
    same = {str(a): str(b) for a, b in req["same_as"].items()} if isinstance(req.get("same_as"), dict) else {}
    sure = req.get("names_ok") if isinstance(req.get("names_ok"), list) else []

    def look(k):
        for tid, ids in groups.items():
            for r in conversation.rows(k, tid, "open") if same else []:
                x = r["data"]
                new = {f: [same.get(n, n) for n in v] if isinstance(v, list) else same.get(v, v) for f, v in x.items() if f in ("people", "person") and v}
                if r["id"] in ids and any(x[f] != v for f, v in new.items()):
                    conversation.edit(k, tid, r["id"], new)
        new = list(dict.fromkeys(n for tid, ids in groups.items() for n in conversation.unknown_people(k, tid, ids, talk_me(cfg))))
        found = entries.similar(k, new, sure)
        if found:
            raise entries.SimilarNames(found)
        return new
    new = workplace.kern_read(vault, look)
    return {"ask": "people", "names": new, "names_ok": sure} if [n for n in new if n not in sure] and not req.get("create") else None


def talk_accept(cfg, vault, tid, rel, ids):
    """Vorschläge übernehmen. Neue Personen darin entstehen mit, talk_people hat vorher danach gefragt."""
    me, done, failed, lines = talk_me(cfg), [], [], []
    with _talk_accept:
        new = workplace.kern_read(vault, lambda k: conversation.unknown_people(k, tid, ids, me))
        kinds = workplace.kern_read(vault, lambda k: {r["id"]: r for r in conversation.rows(k, tid, "open")})
        need_day = any(i in kinds and kinds[i]["kind"] == "task" and not kinds[i]["data"].get("project") for i in ids)
        daily = daily_today()["path"] if need_day else ""

        def run(k):
            if new:
                with k.lock, k._tx():
                    personen_anlegen(k, new)
            for i in ids:
                try:
                    kind, target, line = conversation.accept(vault, cfg, k, tid, i, daily, me)
                    done.append({"id": i, "kind": kind, "target": target})
                    lines.extend([(kinds[i]["data"].get("project") or "", line)] if line else [])
                except (c.Conflict, K.KernFehler) as ex:
                    failed.append(str(ex))
            return {}
        workplace.kern_write(vault, cfg, run)
        if tid.startswith("d-"):
            dictation_notes(vault, rel, lines)
        elif lines:
            conversation.change_note(vault, rel, lambda n: n.set_section(conversation.NOTES, (n.section(conversation.NOTES) + "\n" + "\n".join(x for _, x in lines)).strip(), ("Aufnahme", conversation.TRANSCRIPT)))
    plan_export_soon(cfg)
    ui_refresh_soon()
    return {"done": done, "failed": failed, "people": new}


def talk_ics(vault, tid, sid):
    """Angenommener Termin als Kalenderdatei, das Kalenderprogramm öffnet sie. Kommt er mit dem Kalender zurück, erkennt ihn die Datenbank an Beginn und Titel."""
    def get(k):
        r = next((r for r in conversation.rows(k, tid, "accepted") if r["id"] == sid and r["kind"] == "meeting"), None)
        return r and k.get("termin", r["target"])
    t = workplace.kern_read(vault, get)
    if not t or t["geloescht"]:
        raise c.Conflict("Diesen Termin gibt es nicht mehr.")
    import tempfile
    f = Path(tempfile.mkdtemp(prefix="workplace-")) / "Termin.ics"
    f.write_text(conversation.ics(t["id"], t["titel"], t["beginn"], t["ende"] or "", t["ort"] or ""), encoding="utf-8", newline="")
    os_open(f)
    return {}


# ======================================================================= Einsprechen: Die KI sortiert ein Diktat (dictation.py)
_dict = {}              # Diktat -> {"state": waiting|done|daily|error, "text", "rel", "time", "here", "ask", "error", "seen"}, nur im Speicher. Der Text steht in der Daily Note
_dict_open = {"vault": "", "n": None}


def dictation_open(cfg):
    """Wie viele Vorschläge aus Diktaten noch auf eine Antwort warten."""
    vault = str(cfg.get("vault_path") or "")
    if _dict_open["n"] is None or _dict_open["vault"] != vault:
        try:
            _dict_open.update(vault=vault, n=workplace.kern_read(Path(vault), dictation.count_open) if vault and workplace.kern_on(Path(vault)) else 0)
        except Exception:
            traceback.print_exc()
            return 0
    return _dict_open["n"]


def dictation_ready(vault):
    return workplace.kern_on(vault) and _claude["status"] in ("ok", "unbekannt") and bool(c.find_claude())


def dictation_people(vault):
    return workplace.kern_read(vault, lambda k: [r[0] for r in k.db.execute("SELECT name FROM person WHERE geloescht IS NULL ORDER BY name")])


def dictation_start(cfg, text, here=""):
    """Der Text kommt sofort und wörtlich in die Daily Note, das ist sein einziger Ort. Danach sortiert ihn die KI, gespeichert wird nur, was der Nutzer übernimmt."""
    vault, zeit = Path(cfg["vault_path"]), time.strftime("%H:%M")
    me = {x.casefold() for x in talk_me(cfg)}
    ix = ix_now(cfg)
    hits = [ix.find(n, "person") for n in dictation.spoken_names(text, dictation_people(vault)) if n.casefold() not in me] if ix else []
    links = ", ".join("[[%s|%s]]" % (h["rel"][:-3], h["name"]) for h in hits if h and h.get("rel"))        # damit das Diktat auch bei der Person steht
    rel = append_daily(text.strip() + ("\n\nPersonen: " + links if links else ""), "## Diktat " + zeit)
    tid = dictation.new_id(_dict)
    for old in list(_dict)[:-20]:
        _dict.pop(old, None)
    _dict[tid] = {"state": "waiting", "text": text, "rel": rel, "time": zeit, "here": here}
    dictation_ai(cfg, tid)
    ui_refresh_soon()
    return {"target": "smart", "id": tid, "path": rel, "claude": True}


def dictation_ai(cfg, tid):
    vault, d = Path(cfg["vault_path"]), _dict[tid]
    P = [(p["name"], p.get("kunde") or "") for p in workplace.projects() if p.get("group") != "done"]
    here = d["here"] if d["here"] in [n for n, _ in P] else ""
    day = "%s-%s-%s" % (tid[2:6], tid[6:8], tid[8:10])
    d.update(state="waiting", error="")
    enqueue("dictation", {"id": tid, "vault": str(vault), "label": "Diktat sortieren",
                          "prompt": dictation.prompt(d["text"], day, P, dictation.near_names(d["text"], dictation_people(vault)), (talk_me(cfg) or [""])[0], here)}, front=True)


def dictation_done(j, p):
    d, n = _dict.get(p["id"]), 0
    if d is None:
        return
    try:
        if j["status"] == "failed":
            raise c.Conflict((j.get("message") or "Die KI hat nicht geantwortet.")[:200])
        found = dictation.parse(Path(j["log"]).read_text(encoding="utf-8", errors="ignore"), [x["name"] for x in workplace.projects()])
        if found is None:
            raise c.Conflict("Die KI hat keine lesbare Antwort geliefert. Bitte noch einmal versuchen.")
        if dictation.plain(found):          # nichts zu entscheiden: Die Daily Note wird geordnet wie bei jedem anderen Diktat
            d["state"] = "daily"
            enqueue("diktat", {"pfad": d["rel"], "zeit": d["time"], "datum": dt.date.fromisoformat("%s-%s-%s" % (p["id"][2:6], p["id"][6:8], p["id"][8:10])).strftime("%d.%m.%Y")}, front=True)
        else:
            n = workplace.kern_read(Path(p["vault"]), lambda k: conversation.store(k, p["id"], d["rel"], "", found["items"]))
            d.update(state="done", ask=found["ask"])
    except Exception as ex:
        if not isinstance(ex, c.Conflict):
            traceback.print_exc()
        d.update(state="error", error=str(ex) if isinstance(ex, c.Conflict) else "Beim Sortieren ist etwas schiefgegangen. Bitte noch einmal versuchen.")
    finally:
        try:            # die Antwort enthält Teile des Diktats und bleibt nicht im Protokollordner liegen
            Path(j["log"]).unlink()
        except OSError:
            pass
        _dict_open["n"] = None
    if time.time() - d.get("seen", 0) > 6:          # das Fenster ist zu
        if d["state"] == "done":
            push_msg("Diktat sortiert", ("1 Vorschlag wartet auf dein Ja." if n == 1 else "%d Vorschläge warten auf dein Ja." % n) if n else "Darin steckt eine Frage an work/place.", "dictation:" + p["id"], art="dictation")
        elif d["state"] == "error":
            push_msg("Diktat nicht sortiert", "Der Text steht in der Daily Note.", "dictation:" + p["id"], art="dictation")
    ui_refresh_soon()


def dictation_notes(vault, rel, lines):
    """Übernommene Notizen stehen beim Projekt in der Daily Note des Diktats. Ohne Projekt gibt es nichts zu tun: Der Text steht dort schon wörtlich."""
    P = {p["name"]: p for p in workplace.projects()}
    todo = [(P[n], line) for n, line in lines if n in P]
    if todo:
        def put(n):
            for p, line in todo:
                n.lines[:] = workplace.daily_eintrag(list(n.lines), p["name"], line, workplace.projekt_datei(p))
        conversation.change_note(vault, rel if (vault / rel).is_file() else daily_today()["path"], put)


def dictation_view(cfg, req):
    """Ein Diktat mit allen Vorschlägen (id) oder alles, was aus Diktaten noch offen ist. keep: gerade beantwortete, die noch zu sehen sein sollen."""
    vault, tid = Path(cfg["vault_path"]), str(req.get("id") or "")
    d = _dict.get(tid) or {}
    d and d.update(seen=time.time())
    on = workplace.kern_on(vault)
    keep = {str(x) for x in req.get("keep") or []}
    sug = [] if not on else workplace.kern_read(vault, lambda k: conversation.rows(k, tid) if dictation.ID.fullmatch(tid) else dictation.open_rows(k, keep))
    P = [p for p in workplace.projects() if p.get("group") != "done"]
    return {"id": tid, "dictation": True, "db": on, "suggestions": sug, "names": [], "people": [], "me": (talk_me(cfg) or [""])[0], "projects": [p["name"] for p in P],
            "places": {p["name"]: {"client": p.get("kunde") or "", "dir": p.get("dir") or ""} for p in P},
            "text": d.get("text", ""), "rel": d.get("rel") or next((x["path"] for x in sug), ""), "state": d.get("state") or "done", "error": d.get("error", ""), "ask": d.get("ask", "")}


def dictation_do(cfg, op, req):
    vault = Path(cfg["vault_path"])
    ids = [str(x) for x in req.get("ids") or ([req["sid"]] if req.get("sid") else [])]
    if op == "text":                    # getippt statt gesprochen
        return assign("smart", str(req.get("text") or "")[:20000], req.get("meta") if isinstance(req.get("meta"), dict) else {})
    if op == "retry":
        d = _dict.get(str(req.get("id") or ""))
        if not d:
            raise c.Conflict("Dieses Diktat steht nur noch in der Daily Note.")
        if d["state"] == "error":
            ai_ready()
            dictation_ai(cfg, str(req["id"]))
        return {}
    G = workplace.kern_read(vault, lambda k: dictation.by_dictation(k, ids)) if workplace.kern_on(vault) else {}
    if not G:
        raise c.Conflict("Diesen Vorschlag gibt es nicht mehr. Bitte neu laden.")
    first = next(iter(G))
    try:
        if op in ("reject", "reopen"):
            for tid, L in G.items():
                workplace.kern_read(vault, lambda k: conversation.answer(k, tid, L, "rejected" if op == "reject" else "open"))
        elif op == "edit":
            workplace.kern_read(vault, lambda k: conversation.edit(k, first, ids[0], req.get("data") if isinstance(req.get("data"), dict) else {}))
        elif op == "kind":
            workplace.kern_read(vault, lambda k: conversation.change_kind(k, first, ids[0], req.get("kind")))
        elif op == "ordered":
            workplace.kern_read(vault, lambda k: dictation.ordered(k, first, ids[0]))
        elif op == "ics":
            return talk_ics(vault, first, ids[0])
        elif op == "accept":
            question = talk_people(cfg, vault, G, req)
            if question:
                return question
            out = {"done": [], "failed": [], "people": []}
            for tid, L in G.items():
                rel = next((x["path"] for x in workplace.kern_read(vault, lambda k: conversation.rows(k, tid)) if x["path"]), "")
                for f, x in talk_accept(cfg, vault, tid, rel, L).items():
                    out[f] += x
            return out
        else:
            raise c.Conflict("Unbekannte Aktion")
    finally:
        _dict_open["n"] = None
    return {}


def tick_client_templates(cfg, now, _seen={"day": "", "names": set()}):
    """Every client folder has the fixed folder „Vorlagen“. Only the missing empty folder is created, next to an existing client folder.
    A folder that belongs to no organisation (a project without client) is left alone and looked at again the next day."""
    vault = Path(cfg["vault_path"])
    base = vault / c.PATHS["projects"]
    if _seen["day"] != str((vault, now.date())):
        _seen.update(day=str((vault, now.date())), names=set())
    if not base.is_dir() or not workplace.kern_on(vault):
        return
    new = {d.name for d in base.iterdir() if d.is_dir() and not d.name.startswith((".", "_"))} - _seen["names"]
    new = {n for n in new if not (base / n / "Vorlagen").is_dir()}
    if not new:
        return
    _seen["names"] |= new
    with workplace.K.Kern(vault) as k:
        names = [o["name"] for o in k.rows("organisation")]
    for org in names:
        d = vault / vorlagen.kunde_dir(vault, cfg, org)
        if d.name == "Vorlagen" and d.parent.parent == base and d.parent.name in new and d.parent.is_dir():
            d.mkdir(exist_ok=True)


def tick_talk(cfg, _day=[""]):
    today = dt.date.today().isoformat()
    if _day[0] != today:
        _day[0] = today
        talk_clear(cfg)


def daily_path(vault, day):
    base = vault / c.PATHS["daily"]
    name = day.isoformat() + ".md"
    # Gibt es die Daily Note des Tages schon (flach oder in Unterordnern)? Dann diese nehmen, keine zweite anlegen.
    for cand in (base / name, base / day.strftime("%Y") / day.strftime("%Y-%m") / name):
        if cand.exists():
            return cand
    if (c.WORKPLACE and not c.vault_layout()) or load_cfg()["app"].get("daily_subfolders", True):    # Workplace-Ordner: Tage/JJJJ/JJJJ-MM fest; bisheriger Vault: Einstellung
        base = base / day.strftime("%Y") / day.strftime("%Y-%m")
    return base / (day.isoformat() + ".md")


def daily_today():
    """Heutige Daily Note anlegen, wenn sie fehlt (nie überschreiben). Gibt den relativen Pfad."""
    cfg = load_cfg()
    vault = Path(cfg["vault_path"])
    today = dt.date.today()
    p = daily_path(vault, today)
    with c._write_lock:
        if not p.exists():
            p.parent.mkdir(parents=True, exist_ok=True)
            wd = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"][today.weekday()]
            head = ("---\ntyp: daily\ndatum: %s\n---\n\n# %s – %s\n\n" % (today.isoformat(), today.isoformat(), wd)) if c.WORKPLACE else \
                ("---\ndate: %s\ntags: [daily]\nkontakte: []\n---\n\n# %s – %s\n\n" % (today.isoformat(), today.isoformat(), wd))
            c.write_text(p, head, False)
    ui_refresh_soon()
    return {"path": p.relative_to(vault).as_posix()}


def past_day(value):
    """Tag für einen Nachtrag. Leer, ungültig, heute oder in der Zukunft: None, dann gilt die Daily Note von heute."""
    try:
        day = dt.date.fromisoformat(str(value or "")[:10])
    except ValueError:
        return None
    return day if day < dt.date.today() else None


def append_daily(text, heading, day=None):
    cfg = load_cfg()
    vault = Path(cfg["vault_path"])
    today = day or dt.date.today()
    p = daily_path(vault, today)
    rel = p.relative_to(vault).as_posix()
    with c._write_lock:
        if not p.exists():
            p.parent.mkdir(parents=True, exist_ok=True)
            wd = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"][today.weekday()]
            c.write_text(p, ("---\ntyp: daily\ndatum: %s\n---\n\n# %s – %s\n" if c.WORKPLACE else "---\ndate: %s\ntags: [daily]\nkontakte: []\n---\n\n# %s – %s\n")
                         % (today.isoformat(), today.isoformat(), wd), False)
        b = p.read_bytes()
        bom = b.startswith(b"\xef\xbb\xbf")
        content = b[3:].decode("utf-8") if bom else b.decode("utf-8")
        nl = "\r\n" if "\r\n" in content else "\n"
        c.backup(p, vault)
        content = content.rstrip() + nl + nl + heading + nl + nl + text.strip().replace("\n", nl) + nl
        c.write_text(p, content, bom)
    return rel


JUNK = {"desktop.ini", "thumbs.db", ".ds_store"}


def inbox_leere_ordner(vault: Path, cfg, min_alter=600):
    """Ordner im Inbox Upload, die nach dem Einsortieren leer sind (höchstens Systemdateien wie desktop.ini),
    wandern in den Papierkorb-Ordner. Nichts wird gelöscht, Zurücknehmen geht im Papierkorb. Ordner, die gerade erst
    entstanden oder geändert sind (jünger als min_alter Sekunden), bleiben liegen: dort kopiert vielleicht noch jemand."""
    up = vault / c.PATHS["inbox"] / "Inbox Upload"
    if not up.is_dir():
        return 0
    leer = []
    now = time.time()
    for d in sorted(up.iterdir(), key=lambda x: x.name.lower()):
        if not d.is_dir() or d.name.startswith(".") or d.name == "_to_delete":
            continue
        try:
            files = [f for f in d.rglob("*") if f.is_file()]
            newest = max([d.stat().st_mtime] + [x.stat().st_mtime for x in d.rglob("*")])
        except OSError:
            continue
        if any(f.name.lower() not in JUNK for f in files) or now - newest < min_alter:
            continue
        leer.append(d)
    if not leer:
        return 0
    folder = neu._trash_dir(vault, cfg, "Leere Ordner aus Inbox Upload")
    moved = []
    for d in leer:
        dst, i = folder / d.name, 2
        while dst.exists():
            dst, i = folder / ("%s (%d)" % (d.name, i)), i + 1
        try:
            shutil.move(str(d), str(dst))
            moved.append({"from": d.relative_to(vault).as_posix(), "to": dst.name, "renamed": []})
        except OSError as ex:
            print("Leeren Ordner nicht verschoben:", d, ex)
    neu._write_record(folder, {"action": "trash", "label": "Leere Ordner aus Inbox Upload",
                               "when": dt.datetime.now().isoformat(timespec="seconds"), "changes": [], "skipped": [],
                               "copies": [], "moved": moved, "undone": None, "error": None})
    if moved:
        log_protocol("Inbox Upload: %d leere Ordner in den Papierkorb gelegt (%s)" % (len(moved), ", ".join(m["from"].rsplit("/", 1)[-1] for m in moved)[:200]))
        ui_refresh_soon()
    return len(moved)


BT_DATEI = "Workplace Beiträge.md"
BT_RULE = """

## Wohin die Ideen gehören (gilt immer, auch wenn oben etwas anderes steht)
- Die Beiträge stehen in der Datenbank von work/place. `%(list)s` ist nur eine Ausgabe davon: lies sie, damit du nichts wiederholst, ändere sie aber nie.
- Neue Ideen schreibst du im oben genannten Aufbau in die Datei `%(new)s`. Fehlt sie, leg sie an. work/place übernimmt sie danach selbst."""


def bt_rel():
    """Liste der Beiträge, geschrieben aus der Datenbank (events_posts.py). Bilder liegen in „…/Bilder“."""
    return c.PATHS["cockpit"] + "/Social Media/Texte/" + BT_DATEI


def bt_new_rel():
    """Hier übergibt die KI neue Ideen. Nach dem Übernehmen kommt die Datei in den Papierkorb."""
    return c.PATHS["cockpit"] + "/Social Media/Texte/Neue Ideen.md"


def bt_bilder_rel():
    return c.PATHS["cockpit"] + "/Social Media/Bilder"


def list_db(cfg, run):
    """Veranstaltungen und Beiträge ändern: in der Datenbank, danach Seiten und Ausgaben nachführen."""
    vault = Path(cfg["vault_path"])
    if not workplace.kern_on(vault):
        raise c.Conflict("Veranstaltungen und Beiträge brauchen die Datenbank. Einrichten unter Einstellungen › Datenbank.")
    r = workplace.kern_read(vault, run)
    ui_refresh_soon()
    return r


def beitraege_read(cfg):
    """Ideen für Social-Media-Beiträge, eigene und die der Routine beitraege."""
    vault = Path(cfg["vault_path"])
    rows = workplace.kern_read(vault, lambda k: events_posts.rows(k, "post")) if workplace.kern_on(vault) else []
    items = [dict({word: p[f] for word, f in events_posts.POST_LINES}, id=p["id"], titel=p["title"], text=p["text"], bilder=[{"rel": b["path"], "alt": b["alt"], "ki": bool(b["by_ai"])} for b in p["images"]]) for p in rows]
    qd = any(q.get("payload") == "beitraege" for q in list(_queue))
    return {"items": items, "stand": max((p["created"] or "" for p in rows), default="")[:10], "rel": bt_rel(), "bilder_rel": bt_bilder_rel(), "exists": (vault / bt_rel()).is_file(), "queued": qd,
            "claude": bool(c.find_claude()), "token": FILE_TOKEN}


def beitraege_set(cfg, req):
    list_db(cfg, lambda k: events_posts.save(k, "post", {"status": str(req.get("status") or "")}, str(req.get("id") or "")))
    return {"ok": True}


STUDY_LABEL = "Studien zu deinen Themen suchen"
_studies = {"running": False}           # the last search, kept until the program ends: the studies themselves are in the database
_studies_lock = threading.Lock()


def studies_state(k, app):
    return dict({x: y for x, y in _studies.items() if x not in ("vault", "left")}, groups=study_search.groups(k), claude=_claude["status"], weekly=str(app.get("foresight_next_search") or ""))


def need_ai():
    if not c.find_claude():
        raise c.Conflict("Das KI-Programm ist nicht installiert. Einrichten unter Einstellungen › KI & Aufnahme.")
    if _claude["status"] in ("abgemeldet", "fehlt"):
        raise c.Conflict("Die KI ist nicht angemeldet. Anmelden unter Einstellungen › KI & Aufnahme.")


STUDY_TOPICS = 3                        # so many topics per order: with more of them the AI looks only at a few


def studies_start(vault, k, data, front=True):
    """front: the user asked, every topic gets its turn, a few per order. The weekly search is one order for all topics."""
    need_ai()
    o = study_search.order(k, str(data.get("topic") or ""), data.get("groups") if isinstance(data.get("groups"), list) else [], data.get("wish") or "")
    with _studies_lock:                 # a double click or two windows: one search
        if _studies["running"]:
            return
        _studies.clear()
        L = o["topics"]
        parts = [L[i:i + STUDY_TOPICS] for i in range(0, len(L), STUDY_TOPICS)] if front else [L]
        orders = [dict(o, topics=part) for part in parts]
        _studies.update(running=True, vault=str(vault), skipped=o["skipped"], of=len(L), done=0, left=orders[1:])
    enqueue("studies", orders[0], front=front)


def studies_weekly(cfg, today=None):
    """Once a week, only if switched on, and not while proposals still wait for an answer."""
    today, vault = today or dt.date.today(), Path(cfg["vault_path"])
    due = str(cfg["app"].get("foresight_next_search") or "")
    if not due or due > today.isoformat() or cfg.get("beispiel") or _studies["running"] or not workplace.kern_on(vault):
        return 0

    def run(k):
        if any(not f["confirmed_on"] for f in foresight_data.rows(k, "finding")) or not foresight_data.rows(k, "topic"):
            return 0
        studies_start(vault, k, {"groups": foresight_data.settings(cfg["app"])["groups"] or study_search.groups(k)}, front=False)
        return 1
    try:
        started = workplace.kern_read(vault, run)
    except (c.Conflict, K.KernFehler) as ex:
        print("Studiensuche:", ex)
        return 0
    if started:
        save_cfg_patch({"foresight_next_search": (today + dt.timedelta(days=7)).isoformat()})
    return started


VS_DAILY.append(studies_weekly)


def studies_done(j, o):
    """Reads the answer, opens every source again and enters what stands there as unconfirmed."""
    res = {"error": "Die Studien ließen sich nicht auswerten."}
    try:
        found = None if j["status"] == "failed" else study_search.parse(Path(j["log"]).read_text(encoding="utf-8", errors="ignore"), o)
        if found is None:
            res = {"error": (j.get("message") or "Die KI hat nicht geantwortet.")[:200] if j["status"] == "failed" else "Die KI hat keine lesbare Liste geliefert. Bitte noch einmal versuchen."}
            return
        good, dropped = study_search.check(found)
        vault = Path(load_cfg()["vault_path"])
        if str(vault) != _studies.get("vault"):         # another folder was opened meanwhile, its topics are others
            res = {"error": "Während der Suche wurde ein anderer Arbeitsbereich geöffnet. Bitte noch einmal suchen."}
            return
        n = workplace.kern_read(vault, lambda k: study_search.store(k, good)) if good else 0
        res = {"error": "", "found": n + (_studies.get("found") or 0), "dropped": dropped + (_studies.get("dropped") or 0)}
        if _studies.get("left"):
            nxt, res["done"] = _studies["left"].pop(0), _studies["done"] + len(o["topics"])
            nxt["known"] = ([{"title": s["title"], "url": s["url"]} for s in found] + o["known"])[:80]         # nobody has to find the same study twice
            _studies.update(res)
            enqueue("studies", nxt, front=True)
            return
        n = res["found"]
        akt_log("Foresight: %s zum Bestätigen" % ("1 Studie" if n == 1 else "%d Studien" % n), "info", "page:foresight" if n else "")
    except Exception:
        traceback.print_exc()
    finally:
        if res["error"]:
            akt_log("Foresight, Studiensuche: " + res["error"][:120], "fehler")
        if "done" not in res:           # with „done“ the next topics have their turn
            _studies.update(res, running=False, left=[])


TOPIC_LABELS = {False: "Begriffe und Unterthemen in Foresight ergänzen", True: "Themen für Foresight vorschlagen"}
_topic_words = {}                       # {topic: {"waiting": True}, {"running": True}, {"error": "…"} or the answer}, "" is the search for new topics. Kept until the program ends
_topic_words_lock = threading.Lock()


def topic_words_state(k):
    have = dict(_topic_words)
    return {"busy": [t for t, x in have.items() if x.get("running") or x.get("waiting")], "errors": {t: x["error"] for t, x in have.items() if x.get("error")},
            "parts": topic_words.open_parts(k, have), "topics": (have.get("") or {}).get("topics")}


def topic_words_start(vault, k, ids, off=()):
    """ids: topics to complete, none: look for new topics. What is created while an order runs waits and goes out together with the next one."""
    need_ai()
    if not ids:
        with _topic_words_lock:
            if _topic_words.get("", {}).get("running"):
                return
            _topic_words[""] = {"running": True}
        try:
            o = topic_words.find_order(k, vault, off)
        except Exception:
            _topic_words.pop("", None)
            raise
        if not o["words"]:
            _topic_words[""] = {"error": "In deinen Vorhaben stehen noch zu wenige Fachwörter, die mehrmals vorkommen."}
            return
        return enqueue("topicwords", dict(o, find=True, vault=str(vault)), front=True)
    with _topic_words_lock:
        for t in ids:
            if not any(_topic_words.get(t, {}).get(x) for x in ("running", "waiting")):
                _topic_words[t] = {"waiting": True}
    topic_words_next(vault, k)


def topic_words_next(vault, k):
    with _topic_words_lock:
        if any(x.get("running") for t, x in _topic_words.items() if t):
            return
        ids = [t for t, x in _topic_words.items() if x.get("waiting")][:topic_words.AT_ONCE]
        o = topic_words.complete_order(k, ids)
        for t in ids:
            _topic_words.pop(t)         # deleted meanwhile
        for t in o["skipped"]:
            _topic_words[t] = {"error": "Der Name steht als Kunde, Projekt oder Person in deiner Datenbank. Solche Namen gehen nicht an die KI."}
        for t in o["topics"]:
            _topic_words[t["id"]] = {"running": True}
    if o["topics"]:
        enqueue("topicwords", dict(o, find=False, vault=str(vault)), front=True)
    elif ids:                           # none of these may be sent: the next ones
        topic_words_next(vault, k)


def topic_words_end(o, found=None, error=""):
    with _topic_words_lock:
        for t in [""] if o["find"] else [t["id"] for t in o["topics"]]:
            _topic_words[t] = {"error": error} if error else {"topics": found} if o["find"] else found.get(t) or {}
    if error:
        akt_log("Foresight, Themen: " + error[:120], "fehler")


def topic_words_done(j, o):
    found, error = None, "Die Antwort der KI ließ sich nicht auswerten."
    try:
        if j["status"] == "failed":
            error = (j.get("message") or "Die KI hat nicht geantwortet.")[:200]
        else:
            found = (topic_words.find_parse if o["find"] else topic_words.complete_parse)(Path(j["log"]).read_text(encoding="utf-8", errors="ignore"), o)
            error = "" if found is not None else "Die KI hat keine lesbare Antwort geliefert. Bitte noch einmal versuchen."
    except Exception:
        traceback.print_exc()
    topic_words_end(o, found, error)
    vault = Path(load_cfg()["vault_path"])
    if str(vault) != o["vault"]:        # another folder was opened meanwhile, its topics are others
        _topic_words.clear()
    elif not o["find"]:
        workplace.kern_read(vault, lambda k: topic_words_next(vault, k))


IDEAS_LABEL = "Vorschläge zu einem Thema in Foresight"
_ideas = {}                             # {topic: {"running": True} or {"error": "…"} or {"found": n}}, kept until the program ends
_ideas_lock = threading.Lock()


def ideas_start(vault, k, cfg, topic, until):
    """The AI suggests open questions, learning and offers for one topic (topic_ideas.py)."""
    need_ai()
    o = topic_ideas.order(k, foresight_data.view(k, vault, cfg["app"], until), topic)
    with _ideas_lock:                   # a double click or two windows: one order
        if _ideas.get(topic, {}).get("running"):
            return
        _ideas[topic] = {"running": True}
    enqueue("ideas", dict(o, vault=str(vault)), front=True)


def ideas_done(j, o):
    res = {"error": "Die Vorschläge ließen sich nicht auswerten."}
    try:
        found = None if j["status"] == "failed" else topic_ideas.parse(Path(j["log"]).read_text(encoding="utf-8", errors="ignore"), o)
        vault = Path(load_cfg()["vault_path"])
        if found is None:
            res = {"error": (j.get("message") or "Die KI hat nicht geantwortet.")[:200] if j["status"] == "failed" else "Die KI hat keine lesbare Antwort geliefert. Bitte noch einmal versuchen."}
        elif str(vault) != o["vault"]:  # another folder was opened meanwhile, its topics are others
            res = {"error": "Inzwischen wurde ein anderer Arbeitsbereich geöffnet. Bitte noch einmal versuchen."}
        else:
            res = {"found": workplace.kern_read(vault, lambda k: topic_ideas.store(k, o["topic"], found))}
    except Exception:
        traceback.print_exc()
    finally:
        if res.get("error"):
            akt_log("Foresight, Vorschläge: " + res["error"][:120], "fehler")
        _ideas[o["topic"]] = res


def foresight_act(cfg, req):
    """Foresight: lesen, Themen, Studien und Aussagen ändern, Quellen abwählen, Vorhersage festhalten, Gewichte und Kundengruppen merken."""
    op, table, rid, vault = str(req.get("op") or "view"), str(req.get("table") or ""), str(req.get("id") or ""), Path(cfg["vault_path"])
    data = req.get("data") if isinstance(req.get("data"), dict) else {}
    ids = req.get("ids") if isinstance(req.get("ids"), list) else []
    until = dt.date.today().year + 5
    if op == "settings":
        try:
            v = foresight_data.clean_settings(data)
        except (ValueError, TypeError, AttributeError):
            raise c.Conflict("Unbekannte Einstellung für Foresight")
        save_cfg_patch({"foresight": v})
        return {"ok": True, "settings": v}
    if op == "folders":                     # Bereiche des Vaults, die nicht mitzählen
        save_cfg_patch({"foresight_folders_off": foresight_data.folders_off({"foresight_folders_off": data.get("off")})})
        return {"ok": True}
    if op == "study_weekly":                # from tomorrow on, today there is the button
        day = "" if as_bool(req.get("off")) else (dt.date.today() + dt.timedelta(days=1)).isoformat()
        save_cfg_patch({"foresight_next_search": day})
        return {"ok": True, "weekly": day}
    if not workplace.kern_on(vault):
        raise c.Conflict("Foresight braucht die Datenbank. Einrichten unter Einstellungen › Datenbank.")
    if op in ("view", "research"):          # „research“ fragt OpenAlex nach fehlenden Zahlen, „view“ nimmt die gespeicherten
        app = cfg["app"]
        if "weights" in data:               # Vorschau beim Ziehen an einem Regler, gemerkt wird erst mit „settings“
            try:
                app = dict(app, foresight=foresight_data.clean_settings(dict(app.get("foresight") or {}, weights=data["weights"])))
            except (ValueError, TypeError, AttributeError):
                raise c.Conflict("Unbekannte Einstellung für Foresight")
        return dict(workplace.kern_read(vault, lambda k: dict(foresight_data.view(k, vault, app, until, load=op == "research"), ideas=topic_ideas.rows(k))), ok=True)
    if op == "ideas_state":
        return {"ok": True, "ideas": dict(_ideas)}
    if op == "idea_task":                   # erst beantwortet, dann angelegt: ein zweiter Klick legt keine zweite Aufgabe an
        name, text = workplace.kern_read(vault, lambda k: topic_ideas.answer(k, rid, "accepted"))
        try:
            return radar_task(cfg, {"text": "%s: %s" % (name, text)})
        except Exception:
            workplace.kern_read(vault, lambda k: topic_ideas.answer(k, rid, "open", "accepted"))
            raise
    if op == "proposals":
        return dict(list=workplace.kern_read(vault, lambda k: foresight_data.proposals(k, vault, off=foresight_data.folders_off(cfg["app"]))), ok=True)

    def run(k):
        if op == "study_search":
            studies_start(vault, k, data)
            return studies_state(k, cfg["app"])
        if op == "ideas":
            ideas_start(vault, k, cfg, rid, until)
            return {"ideas": dict(_ideas)}
        if op == "idea_no":                 # mit „off“ zurück zu offen
            topic_ideas.answer(k, rid, *(("open", "rejected") if as_bool(req.get("off")) else ("rejected",)))
            return {}
        if op == "words":                   # Begriffe und Unterthemen zu Themen, ohne „ids“ neue Themen
            topic_words_start(vault, k, [str(i) for i in ids], foresight_data.folders_off(cfg["app"]))
            return topic_words_state(k)
        if op == "words_state":
            return topic_words_state(k)
        if op == "words_no":                # bis zum nächsten Auftrag weg, gelöscht wird nichts
            _topic_words.pop(rid, None)
            return topic_words_state(k)
        if op == "extend":
            new, back = foresight_data.extend(k, [x for x in data.get("list") or [] if isinstance(x, dict)][:60])
            return {"ids": new, "back": back}
        if op == "take_back":
            foresight_data.take_back(k, ids)
            return {}
        if op == "study_state":
            return studies_state(k, cfg["app"])
        if op == "confirm":
            return {"ids": study_search.confirm(k, ids, not as_bool(req.get("off")))}
        if op == "dismiss":
            return {"back": study_search.dismiss(k, ids)}
        if op == "restore":
            study_search.restore(k, ids)
            return {}
        if op == "save":
            with k.lock, k._tx():           # der Name des Herausgebers im Fenster einer Studie: eine Quelle entsteht nur zusammen mit ihr
                more = {"source_id": foresight_data.source_for(k, data["source"])} if table == "study" and "source" in data else {}
                return {"id": foresight_data.save(k, table, dict(data, **more), rid or None)}
        if op == "delete":
            foresight_data.delete(k, table, rid)
            return {"id": rid, "undo": k.db.execute("SELECT max(nr) FROM protokoll").fetchone()[0]}
        if op == "switch":
            foresight_data.switch(k, str(req.get("topic") or ""), str(req.get("study") or ""), as_bool(req.get("off")))
            return {}
        if op == "merge":
            return {"back": foresight_data.merge(k, rid, str(req.get("into") or ""))}
        if op == "unmerge":
            foresight_data.unmerge(k, rid, ids)
            return {}
        if op == "refuse":
            return {"said": task_match.refuse_topic(k, str(req.get("name") or ""))}
        if op == "ask_again":
            task_match.ask_again(k, [rid])
            return {}
        if op == "record":
            return {"count": foresight_data.record(k, rid, until)}
        raise c.Conflict("Unbekannter Schritt")
    return dict(workplace.kern_read(vault, run), ok=True)


def event_act(cfg, req):
    """Events: Status setzen (auch bei einem Eintrag aus einem Kalender-Feed), selbst eintragen, ändern, löschen."""
    op, rid = str(req.get("op") or "status"), str(req.get("id") or "")
    data = req.get("data") if isinstance(req.get("data"), dict) else {}

    def run(k):
        if op == "status":
            return events_posts.mark_event(k, dict(req.get("event") or {}, id=rid), str(req.get("status") or "").lower()), None
        if op == "delete":
            events_posts.delete(k, "event", rid)
            return rid, k.db.execute("SELECT max(nr) FROM protokoll").fetchone()[0]
        return events_posts.save(k, "event", data, rid or None), None
    rid, nr = list_db(cfg, run)
    return {"ok": True, "id": rid, "undo": nr}


BILD_ENDUNGEN = (".jpg", ".jpeg", ".png", ".gif")


def _bt_bild_ok(vault, rel):
    """Nur Bilddateien im Vault, keine Pfade nach außen."""
    if not isinstance(rel, str) or not rel or ".." in Path(rel).parts or not rel.lower().endswith(BILD_ENDUNGEN):
        raise c.Conflict("Bild nicht erlaubt")
    f = vault / rel
    if not c.inside(vault, f) or not f.is_file():
        raise c.Conflict("Das Bild liegt nicht mehr dort: " + rel)
    return f


def _bt_bilder_set(cfg, iid, fn):
    """Bilder eines Beitrags ändern. fn bekommt die Liste [{rel, alt, ki}] und gibt die neue zurück."""
    def run(k):
        p = events_posts.get(k, "post", iid)
        if not p or p["deleted"]:
            raise c.Conflict("Den Beitrag gibt es nicht mehr. Bitte neu laden.")
        L = fn([{"rel": b["path"], "alt": b["alt"], "ki": bool(b["by_ai"])} for b in p["images"]])[:social.MAX_BILDER]
        events_posts.save(k, "post", {"images": [{"path": b["rel"], "alt": _bt_alt_text(b.get("alt")), "by_ai": int(bool(b.get("ki")))} for b in L]}, iid)
    list_db(cfg, run)


def beitraege_bild(cfg, req):
    """Bilder für Social-Media-Beiträge: hinzufügen (Upload oder Vault-Bild), Beschreibung setzen, abhängen, Vorschläge.
    Hochgeladene Bilder landen in Social Media/Bilder. Abhängen löscht keine Datei."""
    vault = Path(cfg["vault_path"])
    op, iid = str(req.get("op") or ""), str(req.get("id") or "")
    if op == "add":
        data, rel = str(req.get("data") or ""), str(req.get("rel") or "")
        if data:
            m = re.match(r"^data:image/(jpeg|png);base64,([A-Za-z0-9+/=]+)$", data)
            if not m or len(data) > 14_000_000:
                raise c.Conflict("Bild bitte als JPEG oder PNG, höchstens etwa 10 MB")
            try:
                raw = base64.b64decode(m.group(2), validate=True)
            except ValueError:
                raise c.Conflict("Das Bild ließ sich nicht lesen.")
            if not social.bild_art(raw):
                raise c.Conflict("Das ist kein JPEG- oder PNG-Bild")
            d = vault / bt_bilder_rel()
            d.mkdir(parents=True, exist_ok=True)
            stem = re.sub(r"[^0-9A-Za-z-]", "", iid) or ("eigen-" + time.strftime("%Y%m%d-%H%M"))
            ext = ".png" if m.group(1) == "png" else ".jpg"
            n = 1
            while (d / ("%s-%d%s" % (stem, n, ext))).exists():
                n += 1
            f = d / ("%s-%d%s" % (stem, n, ext))
            f.write_bytes(raw)
            rel = f.relative_to(vault).as_posix()
        else:
            _bt_bild_ok(vault, rel)
        alt = str(req.get("alt") or "").strip()
        if iid:
            def add(L):
                if any(b["rel"] == rel for b in L):
                    return L
                if len(L) >= social.MAX_BILDER:
                    raise c.Conflict("Höchstens %d Bilder je Beitrag." % social.MAX_BILDER)
                return L + [{"rel": rel, "alt": alt, "ki": False}]
            _bt_bilder_set(cfg, iid, add)
        return {"rel": rel}
    if op == "alt":
        rel, alt = str(req.get("rel") or ""), str(req.get("alt") or "").strip()
        if iid:
            def setalt(L):
                for b in L:
                    if b["rel"] == rel:
                        b["alt"], b["ki"] = alt, bool(req.get("ki"))
                return L
            _bt_bilder_set(cfg, iid, setalt)
        return {"ok": True}
    if op == "weg":
        rel = str(req.get("rel") or "")
        if iid:
            _bt_bilder_set(cfg, iid, lambda L: [b for b in L if b["rel"] != rel])
        return {"ok": True}
    if op == "vor":
        return {"bilder": bt_bild_vorschlaege(cfg, str(req.get("anlass") or ""))}
    raise c.Conflict("Unbekannte Aktion")


def bt_bild_vorschlaege(cfg, anlass):
    """Bilder, die zum Anlass passen: aus dem Projektordner der verlinkten Notiz, dazu die zuletzt
    genutzten aus Social Media/Bilder. Die App sucht nur aus, sie ändert nichts."""
    vault = Path(cfg["vault_path"])
    orte = []
    m = re.search(r"\[\[([^\]|#]+)", anlass or "")
    if m:
        name = Path(m.group(1).strip()).name
        base = vault / c.PATHS["projects"]
        try:
            hit = next((p for p in base.rglob(name + ".md") if c.inside(vault, p)), None) if base.is_dir() else None
        except OSError:
            hit = None
        if hit:
            try:
                top = base / hit.relative_to(base).parts[0]
            except (ValueError, IndexError):
                top = hit.parent
            orte.append(top if top.is_dir() else hit.parent)
    orte.append(vault / bt_bilder_rel())
    out, seen = [], set()
    for o in orte:
        try:
            fs = [f for f in o.rglob("*") if f.suffix.lower() in BILD_ENDUNGEN and f.is_file() and f.stat().st_size < 40e6]
        except OSError:
            continue
        fs.sort(key=lambda f: f.stat().st_mtime, reverse=True)
        for f in fs[:12]:
            r = f.relative_to(vault).as_posix()
            if r not in seen and neu.trash_rel(cfg) not in r:
                seen.add(r)
                out.append({"rel": r, "name": f.name, "ort": "Projekt" if o != vault / bt_bilder_rel() else "Social Media"})
    return out[:16]


BT_ALT_PROMPT = """Schau dir das Bild `{rel}` im Vault an (mit dem Werkzeug Read).
Schreibe eine sachliche Bildbeschreibung für Menschen, die das Bild nicht sehen (Alternativtext für Social Media).
Ein bis zwei Sätze, höchstens 250 Zeichen, Deutsch, ohne „Bild von“ am Anfang. Nenne keine Namen von Personen,
außer sie stehen gut lesbar im Bild. Lesbaren Text im Bild gib kurz wieder.
{kontext}
Antworte NUR in dieser Form:
<<<ALT
<Beschreibung>
ALT>>>
"""
_bt_alt = {}


def _bt_alt_text(s):
    """Bildbeschreibung, wie sie in der Notiz steht."""
    return re.sub(r"[|\r\n]+", " ", str(s or "")).strip()[:1000]


def bt_alt_start(cfg, req):
    vault = Path(cfg["vault_path"])
    rel = str(req.get("rel") or "")
    _bt_bild_ok(vault, rel)
    j = c.JOBS.get("bild-alt")
    if j and j["status"] == "running":
        raise c.Conflict("Die KI beschreibt gerade noch ein anderes Bild.")
    kt = re.sub(r"\s+", " ", str(req.get("text") or ""))[:600]
    prompt = BT_ALT_PROMPT.format(rel=rel, kontext=("Der Beitrag, zu dem das Bild gehört (nur als Hinweis): " + kt) if kt else "")
    _bt_alt.clear()
    _bt_alt.update({"rel": rel, "id": str(req.get("id") or ""), "was": _bt_alt_text(req.get("alt"))})
    c.start_claude_job(vault, "bild-alt", "Bildbeschreibung", prompt,
                       extra_args=("--disallowedTools", "Write,Edit,MultiEdit,NotebookEdit,Bash,WebSearch,WebFetch"))
    akt_log("KI beschreibt ein Bild für Social Media", "info", "werk")
    return {"ok": True}


def bt_alt_status(cfg):
    j = c.JOBS.get("bild-alt")
    if not j:
        return {"status": "none"}
    out = {"status": j["status"], "rel": _bt_alt.get("rel", "")}
    if j["status"] == "done":
        txt = Path(j["log"]).read_text(encoding="utf-8", errors="ignore")
        m = re.findall(r"<<<ALT\s*(.*?)\s*ALT>>>", txt, re.S)
        if not m or not m[-1].strip():
            out["status"], out["message"] = "failed", "Die KI hat keine Beschreibung geliefert."
            return out
        out["alt"] = re.sub(r"\s+", " ", m[-1]).strip()[:1000]
        if _bt_alt.get("id") and not _bt_alt.get("saved"):
            _bt_alt["saved"] = True
            try:
                def setalt(L):
                    for b in L:
                        if b["rel"] == _bt_alt["rel"] and _bt_alt_text(b.get("alt")) == _bt_alt["was"]:      # inzwischen selbst Geschriebenes bleibt
                            b["alt"], b["ki"] = out["alt"], True
                    return L
                _bt_bilder_set(cfg, _bt_alt["id"], setalt)
            except c.Conflict:
                pass
    elif j["status"] == "failed":
        out["message"] = j.get("message") or "Die Bildbeschreibung ist fehlgeschlagen."
    return out


def eingang_zeile(cfg, req):
    """Brain Dump per Sprache durchgehen: eine Zeile wird Aufgabe (Projekt oder heute), kommt in die Daily Note
    oder wird verworfen. Die Zeile wandert in den Abschnitt „✅“ der Datei, nichts wird gelöscht (Kopie im Papierkorb)."""
    vault = Path(cfg["vault_path"])
    text = str(req.get("text") or "").strip()
    op = str(req.get("op") or "")
    if not text or op not in ("aufgabe", "daily", "weg"):
        raise c.Conflict("Ungültige Angabe")
    rel = c.PATHS["inbox"] + "/Brain Dump.md"
    clean = re.sub(r"^[-*]\s+(\[.\]\s+)?", "", text).replace("**", "").strip()
    ziel = ""

    def steht(L):       # (Anfang, Zeilenzahl); Leerzeilen im Eintrag zeigt die Liste nicht
        soll = text.split("\n")
        L = [re.sub(r"<!--.*?-->", "", l) for l in L]
        for n in range(len(L)):
            k = i = 0
            while n + k < len(L) and i < len(soll) and (L[n + k].strip() == soll[i] or (i and not L[n + k].strip())):
                i += L[n + k].strip() == soll[i]
                k += 1
            m = next((l for l in L[n + k:] if l.strip()), "")
            if i == len(soll) and not re.match(r"\t| {2,}", m):      # geht der Eintrag eingerückt weiter, ist es ein anderer
                return n, k
        return None

    try:
        jetzt = K.read_text(vault / rel) or ""
    except OSError:
        jetzt = ""
    if not steht(jetzt.replace("\r\n", "\n").split("\n")):      # vor dem Anlegen prüfen, sonst entsteht die Aufgabe doppelt
        raise c.Conflict("Die Zeile steht nicht mehr im Brain Dump. Bitte neu laden.")
    if op == "aufgabe":
        clean = re.sub(r"\s*\n\s*", " ", clean)
        pr = None
        if req.get("project"):
            try:
                pr = workplace.project(str(req["project"]))
            except c.Conflict:
                pr = None
        trel = pr["path"] if pr else daily_today()["path"]
        nur = re.sub(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2} · ", "", clean)[:300]      # Zeitstempel des Eintrags gehört nicht in die Aufgabe
        workplace.task_add(vault, cfg, trel, nur, "", "" if pr else dt.date.today().isoformat())
        ziel = "Aufgabe in " + (str(req["project"]) if pr else "der Daily Note")
    elif op == "daily":
        append_daily(clean, "## Aus dem Brain Dump")
        ziel = "in die Daily Note"
    else:
        ziel = "verworfen"
    stamp = dt.date.today().strftime("%d.%m.")

    def fn(lines):
        hit = steht(lines)
        if hit is None:
            raise c.Conflict("Die Zeile steht nicht mehr im Brain Dump. Bitte neu laden.")
        out = lines[:hit[0]] + lines[hit[0] + hit[1]:]
        done = "- [x] %s · %s %s" % (re.sub(r"\s*\n\s*", " ", clean), ziel, stamp)
        j = next((n for n, l in enumerate(out) if l.startswith("## ✅")), None)
        if j is None:
            out += ["", "## ✅ Erledigt", done]
        else:
            out.insert(j + 1, done)
        return out
    quellen._edit(vault, cfg, rel, "Brain Dump: " + ziel, fn)
    log_protocol("Brain Dump per Durchgang: „%s“ → %s" % (clean[:80], ziel))
    ui_refresh_soon()
    return {"ok": True, "ziel": ziel}


def assign(target, text, meta=None):
    """Legt verschrifteten Text ab: Daily Note, Brain Dump oder Hinweis zu einem Termin."""
    meta = meta or {}
    if not str(text or "").strip():
        raise c.Conflict("Kein Text erkannt. Bitte noch einmal sprechen oder tippen.")
    cfg = load_cfg()
    vault = Path(cfg["vault_path"])
    zeit = time.strftime("%H:%M")
    if target in ("daily", "capture", "nach", "smart"):
        r = lern_merk(text, "eingesprochen")
        if r:
            ui_refresh_soon()
            return {"target": "lernen", "rule": r, "path": lernen.rel(), "claude": False}
    if target == "smart":
        if dictation_ready(vault):
            return dictation_start(cfg, text, str(meta.get("project") or ""))
        target = "daily"                    # ohne KI oder Datenbank: wie jedes andere Diktat
    if target in ("daily", "nach"):
        head = "## Diktat %s" % zeit + (" · Nachbereitung %s" % meta.get("title", "")[:80] if target == "nach" else "")
        day = past_day(meta.get("day")) if target == "daily" else None
        if day:                             # Nachtrag: in die Daily Note des gewählten Tages, der Tag des Sprechens steht dabei
            head += " · Nachtrag vom %s" % dt.date.today().strftime("%d.%m.%Y")
        elif target == "daily" and meta.get("about"):
            head += " · " + " ".join(str(meta["about"]).split())[:80]
        rel = append_daily(text, head, day)
        res = {"target": target, "path": rel, "claude": False}
        if day:
            res["day"] = day.isoformat()
        if _claude["status"] in ("ok", "unbekannt"):
            enqueue("diktat", {"pfad": rel, "zeit": zeit, "datum": dt.date.today().strftime("%d.%m.%Y")}, front=True)
            res["claude"] = True
        ui_refresh_soon()
        return res
    if target == "projekt":
        # Diktat zu einem Projekt: Rohtext in die Daily Note (Quelle bleibt nachvollziehbar), Claude zerlegt es danach
        # in Aufgaben, Zusagen und Notiz im Projekt
        pname = str(meta.get("project") or "")
        pr = workplace.project(pname)
        rel = append_daily(text, "## Diktat %s · Projekt %s\n\nProjekt: [[%s|%s]]" % (zeit, pname[:80], pr["path"][:-3], pname))
        res = {"target": target, "path": rel, "claude": False}
        if _claude["status"] in ("ok", "unbekannt"):
            enqueue("diktat", {"pfad": rel, "zeit": zeit, "datum": dt.date.today().strftime("%d.%m.%Y"), "projekt": pr["path"]}, front=True)
            res["claude"] = True
        ui_refresh_soon()
        return res
    if target in ("kunde", "kontakt"):
        # Notiz zu einem Kontakt: Rohtext in die Daily Note, mit Verweis auf die Karte, damit er dort erscheint. Die KI ordnet ihn danach.
        art = "person" if target == "kontakt" and meta.get("person") else "organisation"
        kname = str(meta.get("person") or meta.get("kunde") or "Kontakt")[:120]
        ix = ix_now(cfg)
        hit = ix.find(kname, art) if ix else None
        kopf = "## Diktat %s · %s %s" % (zeit, "Kunde" if target == "kunde" else "Kontakt", kname)
        rel = append_daily(text, kopf + ("\n\nKontakt: [[%s|%s]]" % (hit["rel"][:-3], hit["name"]) if hit else ""))
        res = {"target": target, "path": rel, "claude": False}
        if _claude["status"] in ("ok", "unbekannt"):
            enqueue("diktat", {"pfad": rel, "zeit": zeit, "datum": dt.date.today().strftime("%d.%m.%Y")}, front=True)
            res["claude"] = True
        ui_refresh_soon()
        return res
    if target == "termin":
        # Diktat direkt in die Notiz zu einem Termin (Heute › Notiz): Rohtext als eigener Abschnitt, Claude ordnet ihn danach
        rel = str(meta.get("path") or "").replace("\\", "/").lstrip("/")
        p = (vault / rel).resolve()
        if not rel.endswith(".md") or vault.resolve() not in p.parents or not p.is_file():
            rel = append_daily(text, "## Diktat %s · %s" % (zeit, str(meta.get("title") or "Termin")[:80]))
            return {"target": "daily", "path": rel, "claude": False}
        with c._write_lock:
            raw = p.read_bytes()
            bom = raw.startswith(b"\xef\xbb\xbf")
            content = raw[3:].decode("utf-8") if bom else raw.decode("utf-8")
            nl = "\r\n" if "\r\n" in content else "\n"
            c.backup(p, vault)
            content = content.rstrip() + nl + nl + "## Diktat " + zeit + nl + nl + text.strip().replace("\n", nl) + nl
            c.write_text(p, content, bom)
        res = {"target": target, "path": rel, "claude": False}
        if _claude["status"] in ("ok", "unbekannt"):
            enqueue("diktat", {"pfad": rel, "zeit": zeit, "datum": dt.date.today().strftime("%d.%m.%Y"), "termin": "1"}, front=True)
            res["claude"] = True
        ui_refresh_soon()
        return res
    if target == "braindump":
        c.capture(vault, text)
        ui_refresh_soon()
        return {"target": target, "path": c.PATHS["inbox"] + "/Brain Dump.md"}
    if target == "hint":
        key = meta.get("key") or ""
        hint_add(key, text)
        ui_refresh_soon()
        return {"target": target, "key": key}
    raise c.Conflict("Unbekanntes Ziel")


# ======================================================================= Kleinere Aktionen
RUNS = (".exe", ".com", ".bat", ".cmd", ".ps1", ".psm1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".hta", ".msi", ".msp", ".scr", ".pif", ".cpl", ".jar", ".reg", ".lnk", ".url", ".sh", ".command", ".app", ".py", ".pyw")


def os_open(path, reveal=False):
    """Datei oder Ordner mit dem Standardprogramm öffnen (reveal: im Explorer bzw. Finder zeigen). Gibt True zurück, wenn es ging."""
    try:
        if IS_WIN:
            if reveal:
                subprocess.Popen(["explorer", "/select,", str(path)])
            else:
                os.startfile(str(path))
            return True
        if IS_MAC:
            subprocess.Popen(["open", "-R", str(path)] if reveal else ["open", str(path)])
            return True
    except Exception as ex:
        print("Öffnen:", ex)
    return False


def open_url(url):
    if not re.match(r"^(https?://|obsidian://|mailto:|claude://)", url or ""):
        raise c.Conflict("Adresse nicht erlaubt")
    if IS_WIN:
        os.startfile(url)
    elif IS_MAC:
        subprocess.Popen(["open", url])
    else:
        import webbrowser
        webbrowser.open(url)


def obsidian_url(rel):
    vault = load_cfg()["vault_name"]
    return "obsidian://open?vault=%s&file=%s" % (urllib.parse.quote(vault), urllib.parse.quote(re.sub(r"\.md$", "", rel)))


def set_clipboard(text):
    if IS_MAC:
        try:
            subprocess.run(["pbcopy"], input=text.encode("utf-8"), timeout=5, check=True)
            return True
        except Exception:
            return False
    if not IS_WIN:
        return False
    import ctypes
    from ctypes import wintypes
    k32, u32 = ctypes.windll.kernel32, ctypes.windll.user32
    k32.GlobalAlloc.restype = wintypes.HGLOBAL
    k32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    k32.GlobalLock.restype = ctypes.c_void_p
    k32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    k32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    u32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    u32.SetClipboardData.restype = wintypes.HANDLE
    u32.OpenClipboard.argtypes = [wintypes.HWND]
    data = (text + "\0").encode("utf-16-le")
    for _ in range(5):
        if u32.OpenClipboard(None):
            break
        time.sleep(0.1)
    else:
        return False
    try:
        u32.EmptyClipboard()
        h = k32.GlobalAlloc(0x0042, len(data))
        ptr = k32.GlobalLock(h)
        ctypes.memmove(ptr, data, len(data))
        k32.GlobalUnlock(h)
        u32.SetClipboardData(13, h)
        return True
    finally:
        u32.CloseClipboard()


def claude_open(prompt, target):
    cfg = load_cfg()
    folder = cfg["vault_path"]
    q = urllib.parse.quote(prompt[:13000], safe="")
    f = urllib.parse.quote(folder, safe="")
    url = ("claude://code/new?q=%s&folder=%s" if target == "code" else "claude://cowork/new?q=%s&folder=%s") % (q, f)
    clip = set_clipboard(prompt)
    open_url(url)
    return {"ok": True, "clipboard": clip}


def settings_view():
    cfg = load_cfg()
    A = cfg["app"]
    ok, msg = REC.available()
    return {"app": {k: v for k, v in A.items() if k != "routines"}, "routines": [
        {"name": R["name"], "label": R["label"], "days": ", ".join(DAYNAMES[d] for d in R["days"]) if len(R["days"]) < 7 else "täglich",
         "times": ", ".join(A["routines"][R["name"]]["times"]), "on": A["routines"][R["name"]]["on"],
         "last": state_get().get("last_run", {}).get(R["name"])} for R in ROUTINES],
        "vault_path": cfg["vault_path"], "self_names": ", ".join(cfg.get("self_names", [])), "paths": dict(c.PATHS),
        "workday_start": cfg["workday_start"], "workday_end": cfg["workday_end"],
        "calendar_set": bool(cfg.get("calendar_html_url")), "calendar_file": cfg.get("calendar_file"),
        "calendar_ics_set": bool(cfg.get("calendar_url")),
        "version": VERSION, "program_dir": str(APP_DIR), "data_dir": str(DATA_DIR),
        "claude": dict(_claude), "rec_ok": ok, "rec_msg": msg, "talks": conversation.settings(cfg["app"]), "autostart": HOOKS["autostart_state"](),
        "hotkeys": HOOKS["hotkeys_state"](), "leser_start": LESER_START, "controlling_form": controlling.form(cfg)}


def ws_list(cfg):
    """Arbeitsbereiche (Entwickleransicht). Der aktuelle steht immer drin."""
    L = [w for w in (cfg["app"].get("workspaces") or []) if isinstance(w, dict) and w.get("path")]
    cur = cfg.get("vault_path") or ""
    if cur and not any(w["path"] == cur for w in L):
        L.insert(0, {"name": "Mein Arbeitsbereich", "path": cur, "paths": dict(c.PATHS)})
    for w in L:
        w["current"] = w["path"] == cur
        w["exists"] = Path(w["path"]).is_dir()
    return L


WS_OPTS = ("daily_subfolders", "no_client_folders", "tpl_dir")     # gelten je Arbeitsbereich


def ws_badge(cfg):
    """Name des aktiven Arbeitsbereichs, wenn es nicht der erste (eigene) ist. Das Beispiel hat eine eigene Leiste (beispiel_info)."""
    if cfg.get("beispiel"):
        return ""
    L = cfg["app"].get("workspaces") or []
    cur = cfg.get("vault_path")
    return next((w["name"] for i, w in enumerate(L) if i > 0 and w.get("path") == cur), "")


def ws_add(cfg, name, path, paths):
    L = [w for w in ws_list(cfg) if w["path"] != path]
    L.append({"name": name, "path": path, "paths": paths})
    save_cfg_patch({"workspaces": [{k: w.get(k) for k in ("name", "path", "paths", "opts") if w.get(k) is not None} for w in L]})


def ws_eigener(cfg):
    """Der eigene Arbeitsbereich, zu dem es vom Beispiel aus zurückgeht. None, wenn noch keiner eingerichtet ist."""
    return next((w for w in cfg["app"].get("workspaces") or [] if isinstance(w, dict) and w.get("path") and Path(w["path"]).is_dir()
                 and not beispiel.lesen(w["path"])), None)


def beispiel_info(cfg):
    """Angaben für Leiste und Rundgang, solange das Beispiel offen ist."""
    m = beispiel.lesen(cfg.get("vault_path") or "") if cfg.get("beispiel") else None
    return dict({k: m.get(k, "") for k in ("projekt", "termin", "titel")}, eigener=bool(ws_eigener(cfg))) if m else None


def beispiel_start(cfg):
    """Beispiel anlegen (oder ein frisches weiterverwenden) und dorthin wechseln. Der eigene Notizordner bleibt unberührt."""
    if cfg.get("beispiel"):
        return {"path": cfg["vault_path"], "neu": False}
    ziel = beispiel.ordner(Path.home())
    neu_ = not beispiel.lesen(ziel)
    if neu_:
        beispiel.anlegen(ziel, ui_lang(cfg["app"]))
    alt = [w for w in cfg["app"].get("workspaces") or [] if isinstance(w, dict) and not beispiel.lesen(w.get("path") or "")]
    ws_add(dict(cfg, app=dict(cfg["app"], workspaces=alt)), "Beispiel", str(ziel), dict(c.WP_PATHS))
    ws_switch(str(ziel))
    ui_get(force=True)      # die Seite lädt gleich neu und soll schon das Beispiel zeigen
    return {"path": str(ziel), "neu": neu_}


def beispiel_ende(cfg):
    """Zurück zum eigenen Arbeitsbereich. Gibt es noch keinen, öffnet die Oberfläche den Einrichtungsassistenten."""
    w = ws_eigener(cfg)
    if not cfg.get("beispiel") or not w:
        return {"einrichten": not w}
    r = dict(ws_switch(w["path"]), einrichten=False)
    ui_get(force=True)
    return r


def ws_switch(path):
    cfg = load_cfg()
    L = ws_list(cfg)
    w = next((x for x in L if x["path"] == path), None)
    if not w:
        raise c.Conflict("Diesen Arbeitsbereich kenne ich nicht.")
    if not Path(path).is_dir():
        raise c.Conflict("Den Ordner gibt es nicht mehr: %s" % path)
    for x in L:          # aktuelle Zuordnung und ordnerbezogene Einstellungen beim alten Arbeitsbereich merken
        if x["current"]:
            x["paths"] = dict(c.PATHS) if c.WORKPLACE else dict(cfg.get("paths") or {}, **c.PATHS)   # eigene Schlüssel (z. B. trash) behalten
            x["opts"] = {k: cfg["app"].get(k) for k in WS_OPTS}
    opts = dict({"tpl_dir": ""}, **(w.get("opts") or {"daily_subfolders": daten.is_workplace(path),
                                                       "no_client_folders": APP_DEFAULTS["no_client_folders"]}))
    save_cfg_patch(dict({"workspaces": [{k: x.get(k) for k in ("name", "path", "paths", "opts") if x.get(k) is not None} for x in L]},
                        **{k: v for k, v in opts.items() if k in WS_OPTS}),
                   {"vault_path": path, "vault_name": Path(path).name, "paths": w.get("paths") or dict(c.PATHS)})
    c.PATHS.update(w.get("paths") or {})
    c.apply_paths(load_cfg())
    _an.update(data=None, at=0)
    log_protocol("Cockpit: Arbeitsbereich gewechselt zu %s" % w["name"])
    ui_refresh_soon()
    return {"name": w["name"], "path": path}


HM_RE = re.compile(r"(?:[01]?\d|2[0-3]):[0-5]\d")
ZOOM_STEP = 10
NUM_RANGES = {"float_opacity": (0.2, 1.0), "ui_zoom": (80, 150), "glass_strength": (0, 100), "remind_before_min": (0, 240), "avatar_every": (1, 3600),
              "backup_day": (0, 6), "backup_keep_full": (1, 3650), "backup_keep_notes": (1, 3650), "backup_keep_min": (1, 50), "backup_max_gb": (0, 100000), "mobil_every": (2, 60), "float_x": (-10000, 10000), "float_y": (-10000, 10000)}


def as_bool(v):
    if isinstance(v, str):
        return v.strip().lower() not in ("", "0", "false", "nein", "no", "off", "aus")
    return bool(v)


NUM_LABELS = {"remind_before_min": "Vor Gesprächen erinnern", "mobil_every": "Status neu schreiben alle", "avatar_every": "Wie oft", "float_opacity": "Deckkraft", "glass_strength": "Glas", "ui_zoom": "Größe der Oberfläche",
              "backup_day": "Wochentag der Sicherung", "backup_max_gb": "Höchstens belegen", "invoice_start": "Laufende Nummer beginnt bei"}


def as_num(k, v, typ):
    import math
    label = "„%s“" % NUM_LABELS.get(k, "Einstellungen")
    try:
        n = typ(v)
    except (TypeError, ValueError):
        raise c.Conflict("Ungültige Zahl bei %s" % label)
    if isinstance(n, float) and not math.isfinite(n):
        raise c.Conflict("Ungültige Zahl bei %s" % label)
    lo, hi = NUM_RANGES.get(k, (None, None))
    if lo is not None:
        n = typ(min(max(n, lo), hi))
    return n


_zoom_lock = threading.Lock()


def zoom_set(how):
    """Größe der Oberfläche: „in“ und „out“ gehen eine Stufe weiter, „reset“ stellt 100 % ein, eine Zahl gilt direkt. Die Hülle stellt danach ihre Fenster um."""
    with _zoom_lock:
        now = as_num("ui_zoom", load_cfg()["app"]["ui_zoom"], int)
        new = {"in": now + ZOOM_STEP, "out": now - ZOOM_STEP, "reset": APP_DEFAULTS["ui_zoom"]}.get(str(how), how)
        new = as_num("ui_zoom", new, int)
        if new != now:
            save_cfg_patch({"ui_zoom": new})
        HOOKS["zoom"]()
        return new


def settings_save(req):
    if not isinstance(req, dict):
        raise c.Conflict("Ungültige Anfrage")
    cfg = load_cfg()
    A = cfg["app"]
    patch, root = {}, {}
    for k, v in (req.get("app") or {}).items():
        if k not in APP_DEFAULTS or k in ("routines", "workspaces", "contacts_sync"):
            continue
        dv = APP_DEFAULTS[k]
        if isinstance(dv, bool):
            v = as_bool(v)
        elif isinstance(dv, (int, float)) and not isinstance(dv, bool):
            v = as_num(k, v, float if isinstance(dv, float) else int)
        elif k in ("prep_evening", "prep_from", "prep_until"):
            if not HM_RE.fullmatch(str(v)):
                raise c.Conflict("Uhrzeit bitte als HH:MM zwischen 00:00 und 23:59")
        elif k == "lunch":
            v = str(v or "").strip().replace("–", "-").replace(" bis ", "-")
            if v and not re.fullmatch(r"(?:[01]?\d|2[0-3]):[0-5]\d\s*-\s*(?:[01]?\d|2[0-3]):[0-5]\d", v):
                raise c.Conflict("Mittagspause bitte als 12:00-13:00 oder leer lassen")
            if v and not c.lunch_block(dt.date.today(), {"app": {"lunch": v}}):
                raise c.Conflict("Das Ende der Mittagspause muss nach dem Beginn liegen")
        elif k == "lang" and v not in LANGS and v != "auto":
            raise c.Conflict("Unbekannte Sprache")
        elif k in appearance.CHOICES and v not in appearance.CHOICES[k][0]:
            raise c.Conflict(appearance.CHOICES[k][1])
        elif k == "backup_every" and v not in ("stündlich", "täglich", "wöchentlich"):
            raise c.Conflict("Unbekannter Abstand für die Sicherung")
        elif k == "backup_scope" and v not in ("alles", "notizen", "wechsel"):
            raise c.Conflict("Unbekannter Umfang für die Sicherung")
        elif k == "backup_time" and not HM_RE.fullmatch(str(v)):
            raise c.Conflict("Uhrzeit der Sicherung bitte als HH:MM")
        elif k == "backup_dir":
            v = str(v or "").strip()
            if v and not Path(v).is_dir():
                raise c.Conflict("Sicherungsordner nicht gefunden: " + v)
        elif k == "mobil_dir":
            v = str(v or "").strip()
            if v and not Path(v).is_dir():
                raise c.Conflict("Ordner fürs Handy nicht gefunden: " + v)
            if v and c.inside(Path(cfg["vault_path"]), Path(v)):
                raise c.Conflict("Der Ordner fürs Handy darf nicht im Vault liegen. Nimm einen eigenen Ordner in Nextcloud, z. B. „Workplace“.")
        elif k == "unterwegs_url":
            try:
                v = unterwegs.url_norm(v)
            except ValueError as ex:
                raise c.Conflict(str(ex))
        elif k == "tpl_dir":
            v = str(v or "").replace("\\", "/").strip().strip("/")
            if v and (".." in Path(v).parts or Path(v).is_absolute() or re.match(r"^[A-Za-z]:", v)):
                raise c.Conflict("Der Vorlagenordner muss im Vault liegen (Pfad relativ zum Vault, ohne „..“)")
            if v and not (Path(cfg["vault_path"]) / v).is_dir():
                raise c.Conflict("Vorlagenordner im Vault nicht gefunden: " + v)
        elif k == "tpl_roles":
            v = {str(a): str(b) for a, b in (v or {}).items() if str(b) in ("", "ppt", "konzept", "brief", "protokoll", "angebot")} if isinstance(v, dict) else {}
        elif k == "doc_model" and v not in ("sonnet", "opus"):
            raise c.Conflict("Unbekanntes Modell")
        elif k == "open_with" and v not in ("obsidian", "cockpit"):
            raise c.Conflict("Unbekannte Auswahl")
        elif k == "whisper_model" and v not in ("base", "small", "medium", "large-v3-turbo", "large-v3"):
            raise c.Conflict("Unbekanntes Sprachmodell")
        elif k == "claude_target" and v not in ("cowork", "code"):
            raise c.Conflict("Unbekanntes Ziel")
        elif k == "avatar_anim" and v not in ("aus", "dezent", "lebhaft", "verrueckt"):
            raise c.Conflict("Unbekannte Animation")
        elif k == "avatar" and not re.fullmatch(r"([answxgfqb]\d{1,2}|me)?", str(v)):
            raise c.Conflict("Unbekannter Avatar")
        elif k == "avatar_style" and v not in ("porcelain", "watercolor"):
            raise c.Conflict("Unbekannter Zeichenstil")
        elif k == "avatar_me":      # Avatar aus dem Foto: nur Farben, Frisur und zwei Schalter
            v = v if isinstance(v, dict) else {}
            col = lambda x: x if re.fullmatch(r"#[0-9a-fA-F]{6}", str(x or "")) else ""
            v = {"skin": col(v.get("skin")), "hair": col(v.get("hair")),
                 "st": v.get("st") if v.get("st") in ("short", "side", "long", "curly", "bun", "pony", "buzz", "bald") else "short",
                 "beard": bool(v.get("beard")), "glasses": bool(v.get("glasses"))}
        elif k == "invoice_start_year":         # setzt nur die App, siehe unten
            continue
        elif k == "invoice_sender":
            try:
                v = invoices.clean_sender(v if isinstance(v, dict) else {})
            except ValueError as ex:
                raise c.Conflict(str(ex))
            for f, own in (("name", "user_name"), ("company", "company")):      # Name und Firma stehen im Profil, hier nur eine Abweichung
                if v[f] == str(req["app"].get(own, A.get(own)) or "").strip():
                    v[f] = ""
        elif k == "controlling":
            try:
                v = controlling.clean(dict((A.get(k) or {}), **(v if isinstance(v, dict) else {})))
            except (ValueError, TypeError) as ex:
                raise c.Conflict(str(ex))
        elif k == "talks":
            try:
                v = conversation.clean_settings(dict((A.get(k) or {}), **(v if isinstance(v, dict) else {})))
            except (ValueError, TypeError):
                raise c.Conflict("Unbekannte Einstellung für Gespräche")
        elif k == "invoice_format":
            try:
                v = invoices.check_format(v)
            except ValueError as ex:
                raise c.Conflict(str(ex))
        elif k == "leser":          # Leserrollen: Name und Blickwinkel, höchstens 20. Zu Langes wird gemeldet, nicht gekürzt
            v = [{"name": str(x.get("name") or "").strip(), "blick": str(x.get("blick") or "").strip()}
                 for x in (v if isinstance(v, list) else []) if isinstance(x, dict) and str(x.get("name") or "").strip()]
            if len(v) > 20:
                raise c.Conflict("Leserrollen: höchstens 20, im Moment sind es %d." % len(v))
            for x in v:
                if len(x["name"]) > 60:
                    raise c.Conflict("Leserrollen: Der Name „%s …“ hat %d Zeichen, möglich sind 60." % (x["name"][:30], len(x["name"])))
                if len(x["blick"]) > 400:
                    raise c.Conflict("Leserrollen: Der Blickwinkel bei „%s“ hat %d Zeichen, möglich sind 400." % (x["name"], len(x["blick"])))
        elif k == "energy":
            v = {str(int(h)): str(l) for h, l in (v or {}).items()
                 if str(h).isdigit() and 0 <= int(h) <= 23 and str(l) in ("h", "m", "l")} if isinstance(v, dict) else {}
        elif isinstance(dv, list):
            v = [str(x).strip() for x in (v if isinstance(v, list) else ("" if v is None else str(v)).split(",")) if str(x).strip()]
        elif isinstance(dv, str) and k in ("user_name", "user_role", "company") and len(str(v or "")) > 200:
            raise c.Conflict("Text zu lang")
        elif isinstance(dv, str) and k not in ("prep_evening", "prep_from", "prep_until", "whisper_model", "claude_target", "lunch", "backup_every", "backup_scope", "backup_time", "backup_dir", "open_with", "tpl_dir", "doc_model"):
            v = "" if v is None else str(v)
        if k in ("user_name", "company") and str(v or "").strip() != str(A.get(k) or "").strip():      # der gleiche alte Wert bei den Rechnungen war keine Abweichung
            f, old = "name" if k == "user_name" else "company", dict(patch.get("invoice_sender") or A.get("invoice_sender") or {})
            if old.get(f) and old[f] == str(A.get(k) or "").strip():
                patch["invoice_sender"] = dict(old, **{f: ""})
        patch[k] = v
        if k == "invoice_start":
            if not 1 <= v <= 10 ** 9:
                raise c.Conflict("Die laufende Nummer beginnt frühestens bei 1.")
            if v != (A.get(k) or 1):
                patch["invoice_start_year"] = dt.date.today().year          # der Startwert gilt für das Jahr, in dem er eingetragen wurde
    if ("prep_from" in patch or "prep_until" in patch) and hm(patch.get("prep_from", A["prep_from"])) >= hm(patch.get("prep_until", A["prep_until"])):
        raise c.Conflict("Die KI arbeitet zwischen: Das Ende muss nach dem Beginn liegen")
    if "routines" in req:
        r = {}
        for x in (req["routines"] if isinstance(req["routines"], list) else []):
            if not isinstance(x, dict) or not any(R["name"] == x.get("name") for R in ROUTINES):
                continue
            times = [t.strip() for t in str(x.get("times", "")).split(",") if t.strip()]
            if not times or not all(HM_RE.fullmatch(t) for t in times):
                raise c.Conflict("Zeiten bei %s bitte als HH:MM, mehrere mit Komma" % next(R["label"] for R in ROUTINES if R["name"] == x["name"]))
            r[x["name"]] = {"on": bool(x.get("on")), "times": times}
        patch["routines"] = r
    if "vault_path" in req:
        vp = str(req["vault_path"]).strip()
        if not Path(vp).is_dir():
            raise c.Conflict("Vault-Ordner nicht gefunden: " + vp)
        root["vault_path"] = vp
        root["vault_name"] = Path(vp).name
    if isinstance(req.get("paths"), dict):
        merged = dict(cfg.get("paths") or {})          # nur die genannten Ordner ändern, die anderen behalten
        for k, v in req["paths"].items():
            v = str(v or "").strip().strip("/\\").replace("\\", "/")
            if k not in c.PATHS or not v:
                continue
            if Path(v).is_absolute() or ":" in v or ".." in Path(v).parts:
                raise c.Conflict("Ordner bitte relativ zum Vault angeben: " + v)
            merged[k] = v
        root["paths"] = merged
    if "self_names" in req:
        sn = req["self_names"]
        root["self_names"] = [str(s).strip() for s in (sn if isinstance(sn, list) else str(sn or "").split(",")) if str(s).strip()]
    wd = {}
    for k in ("workday_start", "workday_end"):
        if k in req:
            try:
                wd[k] = int(req[k])
            except (TypeError, ValueError):
                raise c.Conflict("Arbeitszeit bitte als volle Stunde von 0 bis 23")
            if not 0 <= wd[k] <= 23:
                raise c.Conflict("Arbeitszeit bitte als volle Stunde von 0 bis 23")
    if wd:
        s_h = wd.get("workday_start", int(cfg.get("workday_start", 8)))
        e_h = wd.get("workday_end", int(cfg.get("workday_end", 18)))
        if s_h >= e_h:
            raise c.Conflict("Das Ende der Arbeitszeit muss nach dem Beginn liegen")
        root.update(wd)
    if (req.get("calendar_html_url") or "").strip():
        u = req["calendar_html_url"].strip()
        if not u.startswith(("https://", "http://")):
            raise c.Conflict("Der Link zum Outlook-Kalender muss mit https:// beginnen.")
        root["calendar_html_url"] = u
    if (req.get("calendar_url") or "").strip():
        u = req["calendar_url"].strip()
        if not u.startswith(("https://", "http://", "webcal://")):
            raise c.Conflict("Der Kalender-Link muss mit https:// oder webcal:// beginnen.")
        root["calendar_url"] = u
    if req.get("calendar_clear") in ("ics", "html"):
        root["calendar_url" if req["calendar_clear"] == "ics" else "calendar_html_url"] = ""
    save_cfg_patch(patch, root)
    if "autostart" in req:
        HOOKS["set_autostart"](bool(req["autostart"]))
    HOOKS["settings_changed"](load_cfg())
    ui_refresh_soon()
    return settings_view()


# Mitgelieferte Leserrollen bis 2.1.11 (Schwerpunkt Verwaltung). Wer work/place schon nutzt, behält sie.
READER_ROLES_BEFORE_2112 = [
    {"name": "Politik und Rat", "blick": "Mitglied eines Rats oder Ausschusses: Was kostet es, was bringt es vor Ort, welches Risiko trage ich mit meiner Zustimmung, wie erkläre ich es öffentlich?"},
    {"name": "Finanzen und Kämmerei", "blick": "Fragt nach Kosten, Folgekosten, Finanzierung, Fördermitteln und Wirkung auf den Haushalt. Misstraut Zahlen ohne Beleg."},
    {"name": "Verwaltungsspitze", "blick": "Hat wenig Zeit: Will Kernaussage, Entscheidungsbedarf und Risiken auf der ersten Seite und eine klare Empfehlung."},
    {"name": "Fachabteilung", "blick": "Fragt nach Umsetzbarkeit, Aufwand, Zuständigkeit, Personal und was sich im Arbeitsalltag ändert."},
    {"name": "Geschäftsführung", "blick": "Achtet auf Nutzen, Kosten, Zeitplan, Risiken und Wirkung auf Kunden und Mitarbeitende."},
    {"name": "Bürgerinnen und Bürger", "blick": "Ohne Fachwissen: Ist alles verständlich, ohne Abkürzungen und Fachbegriffe, und was habe ich davon?"},
    {"name": "Fachpublikum", "blick": "Kennt das Thema gut: Ist es fachlich richtig, aktuell, belegt und nicht zu oberflächlich?"},
]


def raw_app_config():
    """Persönliche Einstellungen, wie sie in der Datei stehen. None heißt: Datei beschädigt, nichts überschreiben."""
    raw = {}
    if c.CONFIG_PATH.exists():
        try:
            raw = json.loads(c.CONFIG_PATH.read_text(encoding="utf-8-sig") or "{}")
        except ValueError:
            return None, False
    app = raw.get("app") or {}
    return app, bool(str(raw.get("vault_path") or "").strip() or app.get("setup_done"))


def keep_reader_roles():
    """Seit 2.1.12 sind die mitgelieferten Leserrollen für alle Berufe gedacht. Der erste Start hält den bisherigen Stand fest."""
    app, used = raw_app_config()
    if app is not None and "leser" not in app:
        save_cfg_patch({"leser": READER_ROLES_BEFORE_2112 if used else []})


def move_theme():
    """Seit dem neuen Aussehen gibt es keine Design-Sets mehr. Nimmt ihre Einträge einmal aus config.json heraus, eine dunkle Fläche bleibt dunkel."""
    app, _ = raw_app_config()
    if app and any(k in app for k in appearance.REPLACED):
        dark = (app.get("theme_dark") or app.get("theme") == "weltraum") and "glass_mode" not in app
        save_cfg_patch({"glass_mode": "dark"} if dark else None, drop_app=appearance.REPLACED)


def setup_needed():
    """Assistent nur zeigen, wenn noch nichts eingerichtet ist (bestehende Installationen bleiben unberührt)."""
    cfg = load_cfg()
    if cfg["app"].get("setup_done"):
        return False
    v = Path(cfg.get("vault_path") or "")
    return not (str(v) not in ("", ".") and v.is_dir() and (v / c.PATHS["daily"]).is_dir())


def version_key(v):
    """'1.10.0' -> (1, 10, 0, 1). Vorabversionen ('1.9.0-beta') zählen weniger als die fertige Version."""
    v = str(v or "").strip("\ufeff \t\r\n").lstrip("vV")
    core, _, pre = v.partition("-")
    nums = []
    for part in core.split("."):
        m = re.match(r"\d+", part)
        nums.append(int(m.group(0)) if m else 0)
    while len(nums) < 3:
        nums.append(0)
    return tuple(nums) + (0 if pre else 1,)


def update_check():
    """Sucht eine neuere Version: zuerst im eigenen Ordner, falls einer eingetragen ist, sonst auf GitHub.
    Liegt im Ordner nichts Neueres oder fehlt er, fragt work/place ebenfalls GitHub. So hilft auch der alte
    Installationsordner weiter, den install.sh bis 2.1.17 als Quelle eingetragen hat."""
    raw = str(load_cfg()["app"].get("update_source") or "").strip()
    if raw and raw != ".":
        out = update_check_folder(Path(raw))
        if out["newer"]:
            return out
    out = {"installed": VERSION, "available": None, "source": github_update.LABEL, "newer": False}
    try:
        rel = github_update.latest()
    except github_update.UpdateError as ex:
        return dict(out, error=str(ex))
    return dict(out, available=rel["version"], release=rel, newer=version_key(rel["version"]) > version_key(VERSION))


def update_check_folder(src):
    try:    # Paket umgezogen? Dann zeigt UMZUG.txt im alten Ordner auf den neuen, und die Quelle wird umgestellt
        mv = src / "UMZUG.txt"
        if mv.exists():
            new = Path(mv.read_text(encoding="utf-8").strip().splitlines()[0].strip())
            if (new / "version.txt").exists() and new != src:
                save_cfg_patch({"update_source": str(new)})
                src = new
    except Exception as ex:
        print("Umzug der Update-Quelle:", ex)
    try:
        v = (src / "version.txt").read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        v = None
    return {"installed": VERSION, "available": v, "source": str(src),
            "newer": bool(v and version_key(v) > version_key(VERSION))}


_release_since = None      # Version vor dem Update, solange das Fenster mit den Neuerungen noch aussteht ("" = unbekannt), sonst None


def release_notes_start():
    """Beim Start: Läuft eine neuere Version als beim letzten Mal, zeigt die Oberfläche einmal die Neuerungen.
    Eine frische Installation bekommt das Fenster nicht, dort führt der Assistent."""
    global _release_since
    _release_since = None
    try:
        seen = str(state_get().get("release_seen") or "")
        if seen and version_key(seen) == version_key(VERSION):
            return
        if version_key(seen) < version_key(VERSION) and (seen or raw_app_config()[1]):
            since = seen or release_before()
            if release_list(since):
                _release_since = since
                return
        release_notes_seen()
    except Exception:
        traceback.print_exc()      # ohne Neuerungen startet die App trotzdem


def release_before():
    """Vor 2.4.1 merkte sich work/place die Version nicht. Nach einem Update liegt die alte aber als Kopie im Sicherungsordner."""
    for d in sorted((DATA_DIR / "backup").glob("programm-*"), reverse=True):
        try:
            v = (d / "version.txt").read_text(encoding="utf-8-sig").strip()
        except (OSError, UnicodeDecodeError):
            continue
        return v if version_key(v) < version_key(VERSION) else ""
    return ""


def release_list(since, count=0):
    """Neuerungen seit einer Version. Mit count die letzten Versionen, unabhängig davon, was schon gezeigt wurde."""
    L = release_notes.parse((APP_DIR / "LIESMICH.md").read_text(encoding="utf-8-sig"))
    return L[:count] if count else release_notes.between(L, version_key, since, VERSION)


def release_notes_pending():
    return _release_since is not None


def release_notes_seen():
    global _release_since
    state_update(lambda s: s.__setitem__("release_seen", VERSION))
    _release_since = None


def update_folder(u):
    """Ordner mit den neuen Programmdateien. Bei GitHub wird das Paket dafür erst geladen und geprüft."""
    return str(github_update.download(u["release"], DATA_DIR)) if u.get("release") else u["source"]


# ======================================================================= Webserver
MAX_BODY = 200 * 1024 * 1024


class Handler(c.Handler):
    timeout = 120     # hängende Verbindungen (falsche Content-Length) blockieren keinen Thread mehr

    def host_ok(self):
        """Nur Anfragen an 127.0.0.1/localhost annehmen. Schützt vor DNS-Rebinding: Eine fremde Seite, deren
        Domain auf 127.0.0.1 zeigt, schickt ihren eigenen Namen als Host und wird abgewiesen."""
        host = (self.headers.get("Host") or "").strip().lower()
        return bool(re.fullmatch(r"(127\.0\.0\.1|localhost|\[::1\])(:\d+)?", host))

    def do_GET(self):
        if not self.host_ok():
            return self.send(403, json.dumps({"error": "nicht erlaubt"}))
        path, _, qs = self.path.partition("?")
        q = urllib.parse.parse_qs(qs)
        try:
            if path in ("/", "/index.html", "/app"):
                return self.send(200, lang_page("cockpit.html"), "text/html; charset=utf-8")
            if path == "/api/v2/social/linkedin/callback":   # Rückkehr aus der LinkedIn-Anmeldung im Browser
                cfg = load_cfg()
                try:
                    if q.get("error"):
                        raise social.Fehler((q.get("error_description") or q.get("error"))[0])
                    art = social.li_callback(DATA_DIR, li_redirect(cfg), (q.get("code") or [""])[0], (q.get("state") or [""])[0])
                    log_protocol("Social Media: LinkedIn verbunden (%s)" % ("lesen" if art == "dma" else "posten"))
                    msg, ok_ = "LinkedIn ist mit work/place verbunden. Du kannst dieses Fenster schließen.", True
                except social.Fehler as e:
                    msg, ok_ = str(e), False
                ui_refresh_soon()
                html = "<!doctype html><meta charset=utf-8><title>work/place</title><body style='font:16px system-ui;padding:40px;color:#0f1b33'><h2>%s</h2><p>%s</p>" % ("Verbunden" if ok_ else "Nicht verbunden", msg.replace("<", "&lt;"))
                return self.send(200, html, "text/html; charset=utf-8")
            if path.startswith("/i18n/"):        # Übersetzung der Oberfläche (web/i18n)
                name = path.rsplit("/", 1)[-1]
                f = c.WEB_DIR / "i18n" / name
                if re.fullmatch(r"[a-z0-9_-]+\.js", name) and f.exists():
                    return self.send(200, f.read_bytes(), "application/javascript; charset=utf-8")
                return self.send(404, json.dumps({"error": "nicht gefunden"}))
            if path in ("/topics.js", "/sources.js", "/vault-import.js", "/contacts-import.js", "/conversation.js", "/dictation.js", "/zeitreise.js", "/spiel.js", "/landmarks.js", "/game-objects.js", "/goal-view.js"):   # Zeitreise mit Projektweg und das Spiel darin, erst beim ersten Öffnen geladen
                return self.send(200, (c.WEB_DIR / path[1:]).read_bytes(), "application/javascript; charset=utf-8")
            if path in ("/fields.json", "/places.json"):   # Themenkatalog und Orte, erst bei Bedarf geladen
                return self.send(200, (c.WEB_DIR / path[1:]).read_bytes(), "application/json; charset=utf-8")
            if path.startswith("/vendor/"):      # Fremde Bausteine: Umrisse der Bundesländer (CC BY 4.0) und Three.js (MIT), Lizenztexte liegen daneben
                name = path.rsplit("/", 1)[-1]
                f = c.WEB_DIR / "vendor" / name
                if path.startswith("/vendor/fonts/") and re.fullmatch(r"[a-z-]+\.woff2", name):
                    f = c.WEB_DIR / "vendor" / "fonts" / name
                    return self.send(200, f.read_bytes(), "font/woff2") if f.exists() else self.send(404, "{}")
                if re.fullmatch(r"[a-z0-9_.-]+\.(js|css)", name) and f.exists():
                    return self.send(200, f.read_bytes(), ("text/css" if name.endswith(".css") else "application/javascript") + "; charset=utf-8")
                return self.send(404, json.dumps({"error": "nicht gefunden"}))
            if path.startswith("/bilder/"):      # Bild-Piktogramme (Fluent Emoji, MIT, siehe web/bilder/LIZENZ-Fluent-Emoji.txt)
                name = path.rsplit("/", 1)[-1]
                f = c.WEB_DIR / "bilder" / name
                if re.fullmatch(r"[a-z0-9-]+\.png", name) and f.exists():
                    return self.send(200, f.read_bytes(), "image/png")
                return self.send(404, json.dumps({"error": "nicht gefunden"}))
            if path.startswith("/glass/"):       # Hintergrundbilder, selbst gerechnet, ohne fremde Rechte
                name = path.rsplit("/", 1)[-1]
                f = c.WEB_DIR / "glass" / name
                if re.fullmatch(r"[a-z]+\.jpg", name) and f.exists():
                    return self.send(200, f.read_bytes(), "image/jpeg")
                return self.send(404, json.dumps({"error": "nicht gefunden"}))
            if path.startswith("/handbuch/"):
                name = path.rsplit("/", 1)[-1]
                f = c.WEB_DIR / "handbuch" / name
                if re.fullmatch(r"[a-z0-9_-]+\.jpg", name) and f.exists():
                    return self.send(200, f.read_bytes(), "image/jpeg")
                return self.send(404, json.dumps({"error": "nicht gefunden"}))
            if path == "/float":
                return self.send(200, lang_page("float.html"), "text/html; charset=utf-8")
            if path in ("/project", "/picture"):           # Fenster „Projektmanagement“ und „Projektbild“
                page = lang_page("project-window.html" if path == "/project" else "project-picture.html")
                return self.send(200, page, "text/html; charset=utf-8")
            if path in ("/shared.js", "/shared.css", "/glass.js", "/glass.css", "/people-picker.js", "/parts.js", "/entry-windows.js", "/project-window.js", "/project-window.css", "/project-board.js", "/project-desk.js", "/project-actions.js", "/templates.js", "/org-logos.js", "/folders.js", "/document-order.js", "/files-page.js", "/radar-views.js", "/effect-field.js", "/avatar-styles.js", "/files-page.css", "/foresight.js", "/foresight.css", "/meeting-prep.js", "/project-desk.css", "/contracts.js", "/reporting.js", "/billing.js", "/project-picture.js", "/project-picture.css"):
                return self.send(200, (c.WEB_DIR / path[1:]).read_bytes(), ("text/css" if path.endswith("css") else "application/javascript") + "; charset=utf-8")
            if path == "/contract-name.js":
                return self.send(200, ("window.CONTRACT_NAME = %s; window.STATES = %s; window.PAUSED = %s;" % tuple(json.dumps(x, ensure_ascii=False) for x in (contracts.PAGE_NAMES_EN if ui_lang() == "en" else contracts.PAGE_NAMES, project_status.STATES, project_status.PAUSED))).encode("utf-8"), "application/javascript; charset=utf-8")
            if path == "/api/ui":
                # Nach einer Aktion läuft der Neuaufbau schon (want > have): nicht noch einen zweiten erzwingen, nur auf den laufenden warten.
                # Das halbiert die Wartezeit nach Anlegen, Archivieren usw.
                pending = _ui.get("have", 0) < _ui.get("want", 0) or _ui["building"]
                data = ui_get(force="force" in q and not pending and time.time() - _ui["built"] > 3)
                if _ui.get("have", 0) < _ui.get("want", 0):
                    data = ui_fresh(20) or data     # nach einer Änderung den neuen Stand zeigen, nicht den alten
                if data is None:
                    return self.send(500, json.dumps({"error": _ui["error"] or "Daten nicht verfügbar"}, ensure_ascii=False))
                CFG = load_cfg(); A = CFG["app"]; ST = named_state(Path(CFG.get("vault_path") or ""))
                return self.send(200, json.dumps(dict(data, eingang=inbox_jetzt(data), aufr={"diff": len(_notes["diff"]), "match": _notes["match"]}, ver=_ui.get("have", 0), built_at=int(_ui.get("built", 0) * 1000), ampel=ampel(), workday=[CFG.get("workday_start", 8), CFG.get("workday_end", 18)], app=dict({k: A[k] for k in ("prep_evening", "prep_auto", "claude_target", "user_name", "user_role", "doc_hint_pptx", "doc_hint_docx", "avatar", "avatar_anim", "avatar_every", "avatar_style", "avatar_eyes", "avatar_icon", "avatar_me", "photo_anim", "photo_ring", "setup_done", "energy", *appearance.KEYS, "lang", "stamm_web", "logo_anim", "ui_zoom")}, web_filled=ST.get("web_filled", {}), lang_eff=ui_lang(A), photo=(DATA_DIR / "profilbild.jpg").exists(), photo_rand=(DATA_DIR / "profilbild-rand.jpg").exists(), face=(DATA_DIR / "gesicht.png").exists(), logo=firmenlogo_stand(), picture=appearance.picture_state(DATA_DIR / "background.jpg"), org_logos=org_logo_names(Path(CFG.get("vault_path") or "")), setup_needed=setup_needed(), release_notes=release_notes_pending(), ws=ws_badge(CFG), beispiel=beispiel_info(CFG), open_with=open_with(CFG), obsidian=obsidian_installed(), lunch=A.get("lunch", ""), kunde_status=ST.get("kunde_status", {}), kunde_wv={k: v for k, v in ST.get("kunde_wv", {}).items() if v > dt.date.today().isoformat()}, workplace=c.WORKPLACE, company=A.get("company", ""), kanban=kanban_get(), wp_recent=[n for n in ST.get("wp_recent", []) if n in {p["name"] for p in workplace.project_list(data)}][:5], ft=FILE_TOKEN)), ensure_ascii=False))
            if path == "/api/float":
                return self.send(200, json.dumps(dict(float_data(), look=appearance.look(load_cfg()["app"], appearance.picture_state(DATA_DIR / "background.jpg"))), ensure_ascii=False))
            if path == "/api/status":
                return self.send(200, json.dumps(ampel(), ensure_ascii=False))
            if path == "/api/v2/talk/sound":
                return self.talk_sound(q)
            if path == "/api/rec":
                return self.send(200, json.dumps(REC.status(), ensure_ascii=False))
            if path == "/api/settings":
                return self.send(200, json.dumps(settings_view(), ensure_ascii=False))
            if path == "/api/update":
                return self.send(200, json.dumps(update_check(), ensure_ascii=False))
            if path == "/api/v2/release_notes":
                return self.send(200, json.dumps({"version": VERSION, "since": _release_since or "", "releases": release_list(_release_since or "", 10 if q.get("all") else 0)}, ensure_ascii=False))
            if path == "/api/v2/avatar":
                f = DATA_DIR / "profilbild.jpg"
                if q.get("rand") and (DATA_DIR / "profilbild-rand.jpg").exists():
                    f = DATA_DIR / "profilbild-rand.jpg"
                if not f.exists():
                    return self.send(404, json.dumps({"error": "kein Bild"}))
                return self.send(200, f.read_bytes(), "image/jpeg")
            if path == "/api/v3/background":
                f = DATA_DIR / "background.jpg"
                if not f.exists():
                    return self.send(404, json.dumps({"error": "kein Bild"}))
                return self.send(200, f.read_bytes(), "image/jpeg")
            if path == "/api/v2/firmenlogo":
                f = DATA_DIR / "firmenlogo.png"
                if not f.exists():
                    return self.send(404, json.dumps({"error": "kein Logo"}))
                return self.send(200, f.read_bytes(), "image/png")
            if path == "/api/v3/org-logo":
                f = org_logos.path(Path(load_cfg()["vault_path"]), (q.get("id") or [""])[0])
                if not f.is_file():
                    return self.send(404, json.dumps({"error": "kein Logo"}))
                return self.send(200, f.read_bytes(), "image/png")
            if path == "/api/v2/face.png":
                f = DATA_DIR / "gesicht.png"
                if not f.exists():
                    return self.send(404, json.dumps({"error": "kein Bild"}))
                return self.send(200, f.read_bytes(), "image/png")
            if path == "/api/v2/trash":
                cfg = load_cfg()
                return self.send(200, json.dumps({"items": neu.trash_list(Path(cfg["vault_path"]), cfg, 1000), "dir": neu.trash_rel(cfg)}, ensure_ascii=False))
            if path == "/api/v2/office/seite":
                cfg = load_cfg()
                if (q.get("t") or [""])[0] != FILE_TOKEN:
                    return self.send(403, json.dumps({"error": "nicht erlaubt"}))
                try:
                    pdf, k = office.preview_pdf(Path(cfg["vault_path"]), (q.get("rel") or [""])[0])
                    return self.send(200, office.page_png(pdf, k, int((q.get("nr") or ["1"])[0]), int((q.get("w") or ["480"])[0])), "image/png")
                except (c.Conflict, ValueError) as ex:
                    return self.send(404, json.dumps({"error": str(ex)}, ensure_ascii=False))
            if path == "/api/v2/file":
                try:
                    body, mt = vault_file(load_cfg(), (q.get("rel") or [""])[0], (q.get("t") or [""])[0])
                except c.Conflict as ex:
                    return self.send(404, json.dumps({"error": str(ex)}, ensure_ascii=False))
                return self.send(200, body, mt)
            if path == "/api/ping":
                return self.send(200, json.dumps({"ok": True, "version": VERSION}))
        except Exception as ex:
            traceback.print_exc()
            return self.send(500, json.dumps({"error": str(ex)}, ensure_ascii=False))
        return super().do_GET()

    def talk_sound(self, q):
        """Ton eines Gesprächs. Mit Bereichen (Range), damit die Seite zu einer Stelle springen kann."""
        if (q.get("t") or [""])[0] != FILE_TOKEN:
            return self.send(403, json.dumps({"error": "nicht erlaubt"}))
        try:
            f = conversation.sound(talk_dir((q.get("id") or [""])[0]))
        except c.Conflict:
            f = None
        if not f:
            return self.send(404, json.dumps({"error": "nicht gefunden"}))
        size = f.stat().st_size
        m = re.fullmatch(r"bytes=(\d+)-(\d*)", (self.headers.get("Range") or "").strip())
        a, b = (int(m.group(1)), min(size - 1, int(m.group(2) or size))) if m else (0, size - 1)
        if a > b:
            return self.send(416, "{}")
        b = min(b, a + 4 * 1024 * 1024 - 1) if m else b
        self.send_response(206 if m else 200)
        self.send_header("Content-Type", "audio/mpeg" if f.suffix == ".mp3" else "audio/wav")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(b - a + 1))
        if m:
            self.send_header("Content-Range", "bytes %d-%d/%d" % (a, b, size))
        self.end_headers()
        with open(f, "rb") as fh:
            fh.seek(a)
            left = b - a + 1
            while left > 0:
                x = fh.read(min(left, 1 << 18))
                if not x:
                    break
                self.wfile.write(x)
                left -= len(x)

    def do_POST(self):
        origin = self.headers.get("Origin", "")
        if not self.host_ok() or self.headers.get("X-Cockpit") != "1" or \
                (origin and not re.match(r"^http://(127\.0\.0\.1|localhost):\d+$", origin)):
            return self.send(403, json.dumps({"error": "nicht erlaubt"}))
        path = self.path.split("?", 1)[0]
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            n = -1
        if not 0 <= n <= MAX_BODY:
            return self.send(400, json.dumps({"error": "Ungültige Länge der Anfrage"}, ensure_ascii=False))
        body = self.rfile.read(n)
        self._body = body
        try:
            if path == "/api/v2/inbox/upload":
                from urllib.parse import unquote
                cfg0 = load_cfg()
                d = unquote(self.headers.get("X-Dir", ""))
                kind = self.headers.get("X-Kind", "")
                if kind == "owntpl":
                    base = Path(cfg0["vault_path"]) / vorlagen.own_dir(Path(cfg0["vault_path"]), cfg0)
                elif kind == "tpl":
                    base = Path(cfg0["vault_path"]) / client_templates(cfg0, unquote(self.headers.get("X-Org", "")))
                elif kind == "contract":        # nur in einen Ordner, der bei einem Auftrag festgelegt ist
                    if not d or not workplace.kern_read(Path(cfg0["vault_path"]), lambda k: k.db.execute("SELECT 1 FROM contract WHERE folder = ? AND deleted IS NULL", (d,)).fetchone()):
                        raise c.Conflict("Dieser Ordner gehört zu keinem Auftrag.")
                    base = Path(cfg0["vault_path"]) / d
                elif kind == "shared":          # AGB, Vorlagen: Ordner für alle Projekte, erst nach „Ordner anlegen“
                    if d not in dict(controlling.FOLDERS) or not shared_folder(cfg0, Path(cfg0["vault_path"]), d).is_dir():
                        raise c.Conflict("Diesen Ordner gibt es noch nicht. Bitte zuerst anlegen.")
                    base = shared_folder(cfg0, Path(cfg0["vault_path"]), d)
                elif kind == "evidence":
                    base = evidence_dir(cfg0, Path(cfg0["vault_path"]))
                elif kind == "folder":          # in genau den Ordner, den jemand auf der Seite „Dateien“ gewählt hat
                    base = Path(cfg0["vault_path"]) / filing.check(Path(cfg0["vault_path"]), d)
                else:
                    base = project_docs_dir(cfg0, d) if d else None
                if base is not None and not c.inside(Path(cfg0["vault_path"]), base):
                    raise c.Conflict("Ablage nur innerhalb des Vaults möglich.")
                rel = inbox_save(cfg0, unquote(self.headers.get("X-Rel", "")), body, base)
                if kind in ("evidence", "folder"):          # der Nachweis merkt sich den Pfad im Vault
                    rel = (base / rel).relative_to(Path(cfg0["vault_path"])).as_posix()
                ui_refresh_soon()
                return self.send(200, json.dumps({"ok": True, "rel": rel}, ensure_ascii=False))
            if path == "/api/v2/talk/import":
                head = json.loads(urllib.parse.unquote(self.headers.get("X-Talk", "") or "{}"))
                return self.send(200, json.dumps({"ok": True, "id": talk_import(load_cfg(), head if isinstance(head, dict) else {}, urllib.parse.unquote(self.headers.get("X-Rel", "")), body)}, ensure_ascii=False))
            try:
                req = json.loads(body.decode("utf-8") or "{}")
            except ValueError:
                return self.send(400, json.dumps({"error": "Ungültige Anfrage (kein JSON)"}, ensure_ascii=False))
            if not isinstance(req, dict):
                return self.send(400, json.dumps({"error": "Ungültige Anfrage"}, ensure_ascii=False))
            cfg = load_cfg()
            vault = Path(cfg["vault_path"])
            today = dt.date.today()
            ok = lambda extra=None: self.send(200, json.dumps(dict({"ok": True}, **(extra or {})), ensure_ascii=False))
            if (entries.new_names(path, req) or entries.new_orgs(path, req)) and workplace.kern_on(vault):       # nobody is created twice, whatever button it came from
                workplace.kern_read(vault, lambda k: entries.check_names(k, path, req))
                known = workplace.kern_write(vault, cfg, lambda k: entries.known_org(k, path, req)) if req.get("same_as") and entries.new_orgs(path, req) else None
                if known:
                    ui_refresh_soon()
                    return ok(known)
            if path == "/api/v2/talk/view":
                return ok(talk_view(cfg, req))
            if path.startswith("/api/v2/talk/"):
                return ok(talk_do(cfg, path.rsplit("/", 1)[-1], req))
            if path == "/api/v2/dictation/view":
                return ok(dictation_view(cfg, req))
            if path.startswith("/api/v2/dictation/"):
                return ok(dictation_do(cfg, path.rsplit("/", 1)[-1], req))
            if path == "/api/todo":
                return ok(task_act(cfg, [req], str(req.get("target") or "")))
            if path == "/api/todo/undo":        # „Rückgängig“ nach einem Knopf an einer Aufgabe
                nrs = [int(n) for n in req.get("undo") or []]
                task_db(cfg, lambda k: tasks_note.undo(vault, cfg, k, nrs))
                return ok()
            if path == "/api/todo/wieder":      # aus der Spalte „Erledigt“: Haken zurücknehmen
                return ok({"undo": task_db(cfg, lambda k: tasks_note.change(vault, cfg, k, [(str(req.get("nr") or ""), {"status": "offen"})]))})
            if path == "/api/v3/kern/erledigt":
                return ok({"rows": workplace.kern_read(vault, tasks.finished) if workplace.kern_on(vault) else []})
            if path == "/api/zusage":
                return ok(task_act(cfg, [req], str(req.get("target") or ""), True))
            if path == "/api/v2/task/parts":        # Vorschlag, wie sich eine Zeile mit mehreren Aufgaben teilen lässt; schreibt nichts
                return ok(task_split.parts(req.get("raw")))
            if path == "/api/v2/task/split":
                r = task_db(cfg, lambda k: task_split.split(vault, cfg, k, tasks_note.tid_of(req), req.get("parts") or [], req.get("note")))
                log_protocol("Aufgabe aufgeteilt in %d: %s" % (len(r["tids"]), r["tids"][0]))
                return ok(r)
            if path == "/api/capture":
                if lern_merk(req.get("text", ""), "festgehalten"):
                    return ok({"lernen": True})
                c.capture(vault, req.get("text", ""))
                ui_refresh_soon()
                return ok({"braindump": c.load_inbox(vault)["braindump"]})      # die Liste stimmt sofort, nicht erst nach dem Neuaufbau
            if path == "/api/followup":
                rel, created = c.create_followup(vault, req.get("project") or "", req.get("title", ""), req.get("date", ""),
                                                 req.get("persons") or [], req.get("meta", ""), req.get("start") or "")
                ui_refresh_soon()
                view = False
                if req.get("open"):
                    # Einstellung „Notizen öffnen mit“ gilt auch hier: sonst zeigt die App die Notiz selbst
                    if open_with(cfg) == "obsidian" and (Path(cfg["vault_path"]) / ".obsidian").is_dir():
                        open_url(obsidian_url(rel))
                    else:
                        view = True
                return ok({"path": rel, "created": created, "view": view})
            if path == "/api/open":
                if req.get("path") and not req.get("url") and not (Path(cfg["vault_path"]) / ".obsidian").is_dir():
                    # Kein Obsidian-Tresor (z. B. Workplace-Ordner): Obsidian würde „Vault not found“ melden
                    return ok({"view": True})
                url = req.get("url") or (obsidian_url(req["path"]) if req.get("path") else "")
                open_url(url)
                return ok()
            if path == "/api/claude/open":
                return ok(claude_open(req.get("prompt", ""), req.get("target") or cfg["app"]["claude_target"]))
            if path == "/api/claude/setup_token":
                claude_setup_token()
                return ok()
            if path == "/api/claude/token":
                return ok(claude_token_save(req.get("token")))
            if path == "/api/claude/login":
                claude_login()
                return ok()
            if path == "/api/claude/check":
                claude_check()
                return ok()
            if path == "/api/claude/install":
                return ok(claude_install())
            if path == "/api/claude/token_remove":
                return ok(ki_token_remove())
            if path == "/api/prep/info":
                return ok(prep_info(cfg, req))
            if path == "/api/prep/start":
                return ok(prep_start(cfg, req))
            if path == "/api/routine/run":
                nm = req.get("name")
                if not isinstance(nm, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,60}", nm) \
                        or not (APP_DIR / "routinen" / (nm + ".md")).exists():
                    raise c.Conflict("Unbekannte Routine")
                enqueue("routine", req["name"], front=True)
                return ok()
            if path == "/api/hint":
                if len(str(req.get("text") or "").strip()) > 4000:
                    raise c.Conflict("Der Text ist zu lang (höchstens 4000 Zeichen).")
                if req.get("kind"):
                    hint_set(req.get("key", ""), req["kind"], req.get("text", ""))
                elif req.get("delete") is not None:
                    hint_del(req["key"], int(req["delete"]))
                else:
                    hint_add(req.get("key", ""), req.get("text", ""))
                ui_refresh_soon()
                return ok({"hints": hints_all().get(req.get("key", ""), [])})
            if path == "/api/rec/start":
                return ok(REC.start(req.get("target") or "auto", req.get("meta") or {}))
            if path == "/api/rec/stop":
                return ok(REC.stop(bool(req.get("cancel"))))
            if path == "/api/rec/assign":
                res = assign(req.get("target"), req.get("text") or REC.text, req.get("meta") or {})
                REC.result, REC.state = res, "idle"
                return ok({"result": res})
            if path == "/api/rec/reset":
                REC.state, REC.text, REC.error = "idle", "", ""
                return ok()
            if path == "/api/dnd":
                m = req.get("mode")
                until = None
                if m == "1h":
                    until = (dt.datetime.now() + dt.timedelta(hours=1)).isoformat(timespec="minutes")
                elif m == "morning":
                    until = dt.datetime.combine(dt.date.today() + dt.timedelta(days=1), dt.time(7, 0)).isoformat(timespec="minutes")
                state_update(lambda st: st.__setitem__("dnd_until", until))
                HOOKS["status_changed"](ampel())
                return ok({"dnd_until": until})
            if path == "/api/msg/dismiss":
                state_update(lambda st: st.__setitem__("msgs", [m for m in st.get("msgs", []) if m.get("id") != req.get("id")]))
                return ok()
            if path == "/api/settings":
                return ok({"settings": settings_save(req)})
            # ---------- großes Cockpit (ab 1.2.0): nie löschen, immer Papierkorb im Vault
            if path.startswith("/api/v2/quellen"):    # Einstellungen › Quellen
                op = path.rsplit("/", 1)[-1]
                R_ = lambda k: str(req.get(k) or "")
                if op == "quellen":
                    res = source_view(cfg, vault)
                elif op == "vorschlagen":
                    res = quellen_ki_start(cfg, R_("wunsch"))
                elif op == "kistand":
                    res = quellen_ki_stand(cfg)
                elif op in ("use", "save", "remove"):
                    res = source_act(cfg, vault, op, req)
                elif op == "find":
                    res = source_find(vault, R_("id"), R_("use"))
                elif op == "test":
                    res = quellen.source_test(R_("url"), R_("art"))
                elif op == "feedtest":
                    res = quellen.ev_feed_test(R_("url"))
                elif op == "terms":
                    res = quellen.terms_save(vault, cfg, req.get("terms") or {})
                elif op == "selection":      # Auswahl aus dem Themenkatalog: Begriffe und Quellen zusammen
                    picked = [x for x in (req.get("sources") or [])[:200] if isinstance(x, dict)]
                    added = sources_add(vault, picked)
                    res = quellen.terms_save(vault, cfg, req.get("terms") or {})
                    res.update(added=added, changed=res["changed"] or bool(added))
                elif op == "person":
                    res = quellen.person_set(vault, cfg, R_("name"), R_("funktion"), R_("k"))
                else:
                    raise c.Conflict("Unbekannte Aktion")
                if res.get("changed"):
                    log_protocol("Cockpit: Quellen geändert (%s, Papierkorb: %s)" % (op, res.get("trash")))
                    ui_refresh_soon()
                return ok(res)
            if path == "/api/v2/bulk":
                items = [x for x in (req.get("items") or [])[:500] if isinstance(x, dict)]
                to = str(req.get("target") or "")
                if not workplace.kern_on(vault):
                    res = neu.bulk(vault, cfg, to, [{"path": str(x["path"]), "line": int(x.get("line") or 0), "raw": str(x["raw"])} for x in items], today)
                    ui_refresh_soon()
                    return ok(res)
                res = task_act(cfg, items, to)
                log_protocol("Cockpit: %s, %d Aufgaben" % (neu.LABELS.get(to, to), res["changed"]))
                return ok(res)
            if path == "/api/v3/daily/suche":
                q = str(req.get("q") or "").strip().casefold()
                root = vault / c.PATHS["daily"]
                return ok({"paths": [p.relative_to(vault).as_posix() for p in sorted(root.rglob("*.md")) if q in (c.read(p) or "").casefold()]
                           if len(q) > 1 and root.is_dir() else []})
            if path == "/api/v3/daily/today":
                return ok(daily_today())
            if path == "/api/v3/kern/status":
                return ok(kern_status(cfg))
            if path == "/api/v3/kern/rows":
                return ok({"rows": kern_rows(cfg, str(req.get("typ") or ""), bool(req.get("deleted")))})
            if path == "/api/v3/import/look":
                return ok(import_look(load_cfg()))
            if path == "/api/v3/import/apply":
                return ok(import_apply(load_cfg(), req))
            if path == "/api/v3/contacts/read":
                return ok(contacts_read(load_cfg(), req))
            if path == "/api/v3/contacts/apply":
                return ok(contacts_apply(load_cfg(), req))
            if path == "/api/v3/contacts/sync":
                return ok(contacts_connection(load_cfg(), req))
            if path == "/api/v3/contacts/undo":
                return ok(contacts_undo(load_cfg(), req))
            if path == "/api/v3/kern/adopt":
                if not workplace.kern_on(vault):
                    raise c.Conflict("Keine Datenbank in diesem Arbeitsbereich")
                def adopt(k):
                    return k.import_files(c.frontmatter, apply=True)
                res = workplace.kern_write(vault, cfg, adopt)
                log_protocol("Cockpit: Dateien in die Datenbank übernommen (%s)" % ", ".join("%d %s" % (n, t) for t, n in res["angelegt"].items()))
                ui_refresh_soon()
                return ok(res)
            if path == "/api/v2/stamm":
                if req.get("op") == "plan":
                    return ok(stamm_plan(load_cfg(), True))
                if req.get("op") == "stop":
                    return ok(stamm_stop())
                nur = [str(x) for x in req.get("nur") or []][:20]
                modus = str(req.get("modus") or "luecken")
                if modus == "notes":
                    return ok(vs_gaps(load_cfg(), nur))
                if not nur and modus not in ("luecken", "alle"):
                    raise c.Conflict("Ungültige Angabe")
                return ok(vs_stamm(load_cfg(), nur=nur or None, modus=modus))
            if path == "/api/v3/luecken":
                return ok(luecken(load_cfg()))
            if path == "/api/v3/luecken/save":
                return ok(luecken_save(cfg, req))
            if path == "/api/v3/person/merge":
                return ok(person_merge(cfg, str(req.get("weg") or ""), str(req.get("bleibt") or "")))
            if path == "/api/v3/organisation/merge":
                return ok(org_merge(cfg, str(req.get("a") or ""), str(req.get("b") or ""), str(req.get("name") or "")))
            if path == "/api/v3/person/anders":      # „Sind verschiedene Personen“ oder Organisationen: nicht wieder vorschlagen
                paar = sorted(str(x)[:40] for x in (req.get("a"), req.get("b")) if x)
                if len(paar) != 2:
                    raise c.Conflict("Ungültige Angabe")
                state_update(lambda st: st.__setitem__("nicht_doppelt", ([x for x in st.get("nicht_doppelt") or [] if x != paar] + [paar])[-500:]))
                return ok({"ok": True})
            if path == "/api/v3/kern/do":
                res = kern_do(cfg, req)
                if req.get("typ") in ("organisation", "termin") or req.get("op") == "undo":
                    db_tidy(vault)
                if req.get("op") != "export" and not (req.get("op") == "import" and not req.get("apply")):
                    log_protocol("Cockpit: Datenbank %s %s" % (req.get("op"), req.get("typ") or ""))
                    ui_refresh_soon()
                return ok(res)
            if path == "/api/v3/kontakte":
                return ok(kontakte(load_cfg()))
            if path == "/api/v3/org":
                ix = ix_now(load_cfg())
                hit = ix and (ix.find(str(req.get("name") or ""), "organisation") or ix.find(workplace.hiess(str(req.get("name") or ""), "organisation") or "-", "organisation"))
                if not hit:
                    raise c.Conflict("„%s“ steht nicht als Organisation in deinen Kontakten." % str(req.get("name") or ""))
                v = ix.org_view(hit["rel"])
                return ok(dict(v, **neu.organisation_tags(ix, v, c.LAST.get("hide_tags", set()))))
            if path == "/api/v3/org/tags":
                return ok(organisation_tags_act(load_cfg(), req))
            if path == "/api/v3/org-logo":
                return ok(org_logo_act(load_cfg(), req))
            if path == "/api/v3/org/save":
                if not c.WORKPLACE:
                    raise c.Conflict("Organisationen gibt es nur im work/place-Ordner")
                f = {k: req[k] for k in ("art", "kurz", "region", "ort", "adresse", "website", "telefon", "email", "notiz", "notiz_alt", "alias", "kundenstatus", "wiedervorlage", "tags", "neuer_name", "vorher") if k in req}
                r = workplace.wp_org_save(vault, cfg, str(req.get("name") or ""), f, bool(req.get("create")))
                if req.get("create"):
                    stamm_bald(cfg, str(req.get("name") or ""))
                ui_refresh_soon()
                return ok(r)
            if path == "/api/v3/person":
                return ok(person_view(load_cfg(), str(req.get("name") or "")))
            if path == "/api/v3/person/save":
                if not c.WORKPLACE:
                    raise c.Conflict("Kontaktkarten gibt es nur im work/place-Ordner")
                f = {k: req[k] for k in ("funktion", "organisation", "weitere", "alias", "email", "telefon", "status", "notiz", "notiz_alt", "neuer_name", "vorher", "project", "side", "role") if k in req}
                if req.get("create") and workplace.kern_on(vault):
                    r = workplace.kern_write(vault, cfg, lambda k: entries.save_person(k, dict(f, name=req.get("name"))))
                else:
                    r = workplace.wp_person_save(vault, cfg, str(req.get("name") or ""), f, bool(req.get("create")))
                    if req.get("create") and f.get("project"):
                        workplace.person_add(vault, cfg, "", str(req.get("name") or ""), "", str(f["project"]))
                if req.get("create") and r.get("created", True):
                    stamm_bald(cfg, str(req.get("name") or ""))
                ui_refresh_soon()
                return ok(r)
            if path == "/api/v3/entry":
                return ok(entry_window(cfg, vault, req))
            if path == "/api/v3/pruefung":
                return ok(pruefung(cfg))
            if path == "/api/v3/link":
                if req.get("ersatz"):        # Verweis ins Leere: Ziel durch einen vorhandenen Namen ersetzen
                    res = workplace.wp_link_ersetzen(vault, cfg, str(req.get("rel", "")), str(req.get("name", "")), str(req["ersatz"]))
                else:
                    res = workplace.wp_link_name(vault, cfg, str(req.get("rel", "")), req.get("line"), str(req.get("name", "")))
                ui_refresh_soon()
                return ok(res)
            if path == "/api/v2/stand":      # klein und schnell: Hat sich seit dem letzten Laden etwas geändert?
                return self.send(200, json.dumps({"ver": _ui.get("have", 0), "want": _ui.get("want", 0), "building": bool(_ui.get("building"))}))
            if path == "/api/v2/kanban":
                return ok(kanban_set(cfg, req))
            if path == "/api/v2/kanban/sug":
                return ok({"sug": board_sug(vault)} if not req.get("op") else board_sug_act(cfg, req))
            if path == "/api/v2/trash/archive":
                res = neu.trash_archive(vault, cfg, int(req.get("days") or 90))
                log_protocol("Cockpit: %d Papierkorb-Einträge ins Archiv verschoben (%s)" % (res["moved"], res["archiv"]))
                ui_refresh_soon()
                return ok(res)
            if path == "/api/v2/undo":
                if any(o.get("trash") and o.get("trash") == str(req.get("id", "")) and o.get("status") in ("wartet", "läuft") for o in list(_oki.values())):
                    raise c.Conflict("Die KI arbeitet noch an dieser Datei. Bitte warten, bis der Auftrag fertig ist, und dann zurücknehmen.")
                res = bin_undo(cfg, str(req.get("id", "")))
                ablage_zurueck(Path(vault), res)
                log_protocol("Cockpit: zurückgenommen %s, %d Zeilen" % (req.get("id"), res["restored"]))
                ui_refresh_soon()
                return ok(res)
            if path == "/api/v2/setup/vaults":
                return ok({"vaults": einrichtung.find_vaults(), "current": "" if cfg.get("beispiel") else cfg.get("vault_path", ""), "beispiel": bool(cfg.get("beispiel")),
                           "suggested": einrichtung.suggest_folder(ui_lang(cfg["app"])),
                           "lang": {"lang": cfg["app"].get("lang") or "auto", "lang_eff": ui_lang(cfg["app"])}})
            if path == "/api/v2/setup/beispiel":
                return ok(beispiel_start(cfg))
            if path == "/api/v2/setup/beispiel/ende":
                return ok(beispiel_ende(cfg))
            if path in ("/api/v2/setup/scan", "/api/v2/setup/apply") and beispiel.lesen(str(req.get("vault") or "").strip()):
                raise c.Conflict("Das ist der Beispielordner. Bitte einen eigenen Ordner wählen oder einen neuen eintragen.")
            if path == "/api/v2/setup/scan":
                return ok(einrichtung.scan(str(req.get("vault") or "")))
            if path == "/api/v2/setup/apply":
                sv = Path(str(req.get("vault") or "").strip())
                if str(req.get("vault") or "").strip() and sv.is_absolute() and (einrichtung.ist_wp(sv) or einrichtung.ist_neu(sv)):
                    # Ordner mit work/place-Aufbau: nur Fehlendes ergänzen, die Ordnernamen stehen fest
                    if APP_DIR.resolve() == sv.resolve() or APP_DIR.resolve() in sv.resolve().parents:
                        raise c.Conflict("Der Vault darf nicht im Programmordner liegen.")
                    sv.mkdir(exist_ok=True)
                    res = dict(einrichtung.apply_wp(str(sv)), workplace=True)
                    save_cfg_patch({"daily_subfolders": as_bool(req.get("daily_subfolders"))}, {"vault_path": str(sv), "vault_name": sv.name})
                    load_cfg()
                    _an.update(data=None, at=0)      # Auswertungen des vorigen Ordners (z. B. des Beispiels) vergessen
                    ui_refresh_soon()
                    return ok(res)
                try:
                    res = einrichtung.apply(str(req.get("vault") or ""), req.get("paths") if isinstance(req.get("paths"), dict) else {},
                                            APP_DIR, bool(req.get("claude_md", True)))
                except ValueError as ex:
                    raise c.Conflict(str(ex))
                vp = str(req.get("vault")).strip()
                save_cfg_patch({"daily_subfolders": as_bool(req.get("daily_subfolders"))},
                               {"vault_path": vp, "vault_name": Path(vp).name, "paths": res["paths"]})
                c.PATHS.update(res["paths"])
                _an.update(data=None, at=0)
                ui_refresh_soon()
                return ok(res)
            if path == "/api/v2/struct/status":
                A = cfg["app"]
                wpm = c.WORKPLACE and not c.vault_layout()     # Vault-Aufbau: die bisherigen Ordner prüfen, nie Projekte/ usw. anlegen
                return ok({"status": einrichtung.status_wp(cfg["vault_path"]) if wpm else einrichtung.status(cfg["vault_path"], dict(c.PATHS)),
                           "plan": einrichtung.plan_wp(cfg["vault_path"]) if wpm else einrichtung.plan(cfg["vault_path"], dict(c.PATHS), APP_DIR, False),
                           "workspaces": ws_list(cfg), "dev": bool(A.get("dev_mode")), "demo_default": str(Path.home() / "Workplace Test"), "wp_default": str(Path.home() / "Workplace Beispiel")})
            if path == "/api/v2/struct/apply":
                if c.WORKPLACE and not c.vault_layout():
                    res = einrichtung.apply_wp(cfg["vault_path"])
                    ui_refresh_soon()
                    return ok(res)
                todo = einrichtung.plan(cfg["vault_path"], dict(c.PATHS), APP_DIR, False)
                if not todo:
                    return ok({"made": []})
                res = einrichtung.apply(cfg["vault_path"], dict(c.PATHS), APP_DIR, False)
                log_protocol("Cockpit: Ordnerstruktur ergänzt (%d neu: %s)" % (len(res["made"]), ", ".join(res["made"][:8])))
                ui_refresh_soon()
                return ok(res)
            if path == "/api/v2/ws/wpdemo":
                # Workplace-Ordner (neue Datenstruktur): vorhandenen hinzufügen oder Beispiel mit erfundenen Namen anlegen
                tgt = Path(str(req.get("path") or (Path.home() / "Workplace Beispiel"))).expanduser()
                if not daten.is_workplace(tgt):
                    if tgt.exists() and any(tgt.iterdir()):
                        raise c.Conflict("Der Ordner ist nicht leer und kein work/place-Ordner: %s" % tgt)
                    r_ = subprocess.run([sys.executable, str(APP_DIR / "werkzeuge" / "workplace_demo.py"), str(tgt)], capture_output=True,
                                        text=True, timeout=60, creationflags=NO_WINDOW)
                    if r_.returncode:
                        raise c.Conflict("Beispiel konnte nicht angelegt werden: " + (r_.stderr or r_.stdout)[-300:])
                ws_add(cfg, "Workplace Beispiel", str(tgt), dict(c.WP_PATHS))
                return ok({"path": str(tgt)})
            if path == "/api/v2/ws/demo":
                res = einrichtung.make_demo(str(req.get("path") or (Path.home() / "Workplace Test")), APP_DIR)
                ws_add(cfg, "Testarbeitsbereich", res["path"], dict(einrichtung.DEFAULT_NAMES))
                return ok(res)
            if path == "/api/v2/analyse":
                return ok(analyse_get(cfg, bool(req.get("force"))))
            if path == "/api/v2/landmarks":
                return ok(landmarks_state(cfg))
            if path == "/api/v2/landmarks/open":
                return ok(landmarks_open(cfg))
            if path == "/api/v2/landmarks/start":
                return ok(landmarks_start(cfg, wanted=True))
            if path == "/api/v2/landmarks/mark":
                landmarks.mark(vault, str(req.get("key") or ""), str(req.get("mark") or ""))
                _an["at"] = 0
                return ok(landmarks_state(cfg))
            if path == "/api/v2/landmarks/path":
                return ok(landmark_path(cfg, req))
            if path == "/api/v2/landmarks/document":
                return ok(landmark_document(vault, req))
            if path == "/api/v2/landmarks/thought":
                return ok(landmark_thought(req))
            if path == "/api/v2/radar/rolle":
                return ok(radar_rolle(cfg, req))
            if path == "/api/v2/radar/region":
                return ok(radar_region(cfg, req))
            if path == "/api/v2/radar/task":
                return ok(radar_task(cfg, req))
            if path == "/api/v2/vorschlag":
                return ok(vs_list(str(req.get("art") or "")))
            if path == "/api/v2/vorschlag/set":
                return ok(vs_set(cfg, req))
            if path == "/api/v2/vorschlag/regionen":
                return ok(vs_regionen(cfg, web=req.get("web", True) is not False))
            if path == "/api/v2/aktiv":
                return ok(aktiv_view(cfg))
            if path == "/api/v2/hinweis":
                return ok(hint_get(cfg))
            if path == "/api/v2/hinweis/set":
                return ok(tageshinweis_set(req))
            if path == "/api/v2/radar/frage":
                return ok(radar_frage(cfg, req))
            if path == "/api/v2/radar/frage/status":
                return ok(radar_frage_status())
            if path == "/api/v2/radar/linkedin":
                return ok(radar_linkedin(cfg, req))
            if path == "/api/v2/tpl/status":
                return ok(vorlagen.status(vault, cfg, str(req.get("kunde") or "")))
            if path == "/api/v2/unterwegs/status":
                return ok(uw_status(cfg, bool(req.get("pruefen"))))
            if path == "/api/v2/unterwegs/paket":
                return ok(uw_paket(cfg))
            if path == "/api/v2/unterwegs/koppeln":
                return ok(uw_koppeln(cfg, str(req.get("name") or "")))
            if path == "/api/v2/unterwegs/weg":
                return ok(uw_weg(cfg, str(req.get("geraet") or "")))
            if path == "/api/v2/unterwegs/jetzt":
                _uw["spiegel_at"] = 0.0
                _uw["kern"] = ""
                uw_tick(cfg, force=True)
                return ok(uw_status(cfg))
            if path == "/api/v2/mobil/status":
                return ok(mobil_status(load_cfg()))
            if path == "/api/v2/mobil/now":
                cfg_ = load_cfg()
                if not cfg_["app"].get("mobil_dir") or not Path(cfg_["app"]["mobil_dir"]).is_dir():
                    raise c.Conflict("Bitte zuerst den Ordner fürs Handy wählen und speichern.")
                _mob["last"] = time.time()
                mobil_write(cfg_, ui_get(), force=True)
                return ok(mobil_status(cfg_))
            if path == "/api/v2/wp/list":
                return ok(wp_list(load_cfg()))
            if path == "/api/v2/wp/view":
                return ok(wp_view(load_cfg(), str(req.get("name") or "")))
            if path == "/api/v2/wp/act":
                return ok(wp_act(load_cfg(), req))
            if path == "/api/v3/plan":       # Fenster „Projektmanagement“
                return ok(plan_act(load_cfg(), req))
            if path == "/api/v3/contracts":  # Menüpunkt mit allen Aufträgen
                if req.get("op") == "folders":
                    shared_folders_make(load_cfg(), vault)
                elif req.get("op"):       # evidence can be kept without a project
                    if req["op"] not in EVIDENCE[:2]:
                        raise c.Conflict("Unbekannte Aktion")
                    evidence_act(vault, req["op"], lambda x: str(req.get(x) or ""), req, req.get("data") if isinstance(req.get("data"), dict) else {})
                return ok(contracts_overview(load_cfg(), req))
            if path == "/api/v3/tasks/match":    # Aufgaben ohne Projekt, vielleicht doppelte Aufgaben
                return ok(task_match_act(load_cfg(), req))
            if path == "/api/v3/check/fix":  # Einstellungen › Datenbank › Prüfung: einen Fund beheben
                return ok(check_fix(load_cfg(), req))
            if path == "/api/v3/picture":    # Fenster „Projektbild“
                return ok(picture_get(load_cfg(), str(req.get("project") or "")))
            if path == "/api/v2/werk/info":
                return ok({"tpl": vorlagen.status(vault, cfg, str(req.get("kunde") or "")),
                           "sources": werk_sources(cfg, str(req.get("kunde") or ""), str(req.get("project_dir") or "")),
                           "recent": vorlagen.recent_docs(vault), "claude": bool(c.find_claude()),
                           "kdocs": vorlagen.kunde_docs(vault, str(req.get("kunde") or ""), (c.LAST or {}).get("projects") or [])})
            if path == "/api/v2/eingang/zeile":
                return ok(eingang_zeile(load_cfg(), req))
            if path == "/api/v2/werk/vorbilder":
                return ok({"items": vorlagen.vorbilder(vault, str(req.get("kind") or ""), str(req.get("title") or ""), str(req.get("kunde") or ""))})
            if path == "/api/v2/werk/prompt":
                p, out = werk_prompt(cfg, req)
                return ok({"prompt": p, "out": out})
            if path == "/api/v2/werk/start":
                return ok(werk_start(cfg, req))
            if path == "/api/v2/office/info":
                return ok(office.info(vault, str(req.get("path") or ""), req.get("pdf", True)))
            if path == "/api/v2/office/liste":
                rel = str(req.get("path") or "")
                if "/" not in rel:                    # Verweis wie [[Name]] im Editor: erst die Datei dazu suchen
                    rel = _note_path(vault, rel).relative_to(vault.resolve()).as_posix()
                return ok(dict(workplace.doc_list(vault, rel), rel=rel))
            if path == "/api/v2/werk/stand":      # Läuft das bestellte Dokument noch? Die Projektseite holt die Datei, sobald sie da ist.
                return ok(werk_stand(vault, [str(x) for x in req.get("out") or []][:10]))
            if path == "/api/v2/office/leser":
                return ok(office_leser(vault, cfg, str(req.get("path") or ""), req.get("rollen") or [], req.get("seiten"), req.get("quellen") or []))
            if path == "/api/v2/office/ki":
                return ok(office_ki_start(vault, cfg, str(req.get("path") or ""), req.get("auftrag"), req.get("seiten"), str(req.get("modus") or "aendern"),
                                          req.get("quellen") or [], stelle=req.get("stelle")))
            if path == "/api/v2/office/quellen":
                return ok(office_quellen(vault, cfg, str(req.get("path") or "")))
            if path == "/api/v2/office/folie":
                return ok(office_folie(vault, cfg, str(req.get("path") or ""), str(req.get("op") or ""), req.get("nr") or 0, req.get("to") or 0))
            if path == "/api/v2/office/stelle":
                pdf, _ = office.preview_pdf(vault, str(req.get("path") or ""))
                return ok({"text": office.stelle(pdf, int(req.get("seite") or 0), float(req.get("x") or 0), float(req.get("y") or 0))})
            if path == "/api/v2/office/uebersetzen":
                return ok(office_uebersetzen(vault, cfg, str(req.get("path") or ""), str(req.get("sprache") or "en")))
            if path == "/api/v2/office/move":
                return ok(file_move(cfg, vault, str(req.get("path") or ""), str(req.get("dir") or "")))
            if path == "/api/v2/place/level":
                return ok(folder_level(cfg, vault, str(req.get("dir") or ""), bool(req.get("files")), bool(req.get("main"))))
            if path == "/api/v2/files/recent":     # Seite „Dateien“
                return ok(files_recent(cfg, vault, req))
            if path == "/api/v2/files/one":
                return ok(file_one(cfg, vault, str(req.get("path") or "")))
            if path == "/api/v2/files/marks":
                return ok({"marks": file_marks(vault)})
            if path == "/api/v2/files/linked":
                return ok(files_linked(cfg, vault, str(req.get("old") or ""), str(req.get("new") or "")))
            if path == "/api/v2/file/mark":         # Favorit, Farbe eines Ordners
                return ok(file_mark(vault, req))
            if path == "/api/v2/file/rename":
                return ok(file_rename(cfg, vault, str(req.get("path") or ""), str(req.get("name") or "")))
            if path == "/api/v2/file/folder":
                return ok({"rel": filing.folder_new(vault, str(req.get("dir") or ""), str(req.get("name") or ""))})
            if path == "/api/v2/file/folder_trash":
                return ok(folder_trash(cfg, vault, str(req.get("path") or "")))
            if path == "/api/v2/place/guess":
                return ok(place_guess(vault, req))
            if path == "/api/v2/office/versions":
                return ok(file_versions.versions(vault, cfg, str(req.get("path") or "")))
            if path == "/api/v2/office/version":
                return ok({"text": file_versions.text(vault, cfg, str(req.get("path") or ""), str(req.get("id") or ""))})
            if path == "/api/v2/office/back":
                return ok(file_back(vault, cfg, str(req.get("path") or ""), str(req.get("id") or ""), req.get("sure")))
            if path == "/api/v2/office/merk":
                office._file(vault, str(req.get("path") or ""))
                return ok({"merk": office_merk(str(req.get("path") or ""), req.get("nr") or 0, req.get("text"))})
            if path == "/api/v2/office/ki/status":
                return ok(office_ki_status(str(req.get("path") or "")))
            if path == "/api/v2/office/oeffnen":        # mit dem Standardprogramm (Word, PowerPoint, Bildanzeige …)
                if not os_open(office._file(vault, str(req.get("path") or ""))):
                    raise c.Conflict("Für diese Datei wurde kein passendes Programm gefunden.")
                return ok()
            if path == "/api/v2/office/zeigen":
                rel_ = str(req.get("path") or "")
                if rel_ and c.inside(vault, Path(vault) / rel_) and (Path(vault) / rel_).is_dir():
                    os_open(Path(vault) / rel_)          # Ordner öffnen
                else:
                    os_open(office._file(vault, rel_), reveal=True)
                return ok()
            if path == "/api/v2/office/zurueck":
                return ok(office_ki_undo(vault, cfg, str(req.get("path") or ""), str(req.get("id") or "")))
            if path == "/api/v2/pdf":
                return ok({"pdf": vorlagen.pdf_export(vault, str(req.get("path") or ""))})
            if path == "/api/v2/note/read":
                return ok(note_read(vault, str(req.get("path") or "")))
            if path == "/api/v2/note/save":
                return ok(note_save(vault, cfg, str(req.get("path") or ""), req.get("text", ""), req.get("mtime"), req.get("sure")))
            if path == "/api/v2/pick_folder":
                st0 = str(req.get("start") or "")
                if st0 == "vault":
                    st0 = load_cfg().get("vault_path") or ""          # Auswahl beginnt im Vault, nicht im zuletzt benutzten Ordner
                return ok({"path": HOOKS["pick_folder"](st0) or ""})
            if path == "/api/v2/backup/status":
                return ok(backup_info(cfg))
            if path == "/api/v2/backup/plan":
                return ok(backup_clean_plan(cfg, req))
            if path == "/api/v2/backup/clean":
                return ok(backup_clean(cfg, {str(x) for x in req.get("files") or []}))
            if path == "/api/v2/backup/now":
                backup_start(cfg, manual=True)
                return ok()
            if path == "/api/v2/inbox/desktop":
                return ok(desktop_link(cfg))
            if path == "/api/v2/ws/switch":
                return ok(ws_switch(str(req.get("path") or "")))
            if path == "/api/v2/setup/caltest":
                return ok(einrichtung.caltest(str(req.get("url") or "")))
            if path == "/api/v2/release_notes/seen":
                release_notes_seen()
                return ok()
            if path == "/api/v2/setup/done":
                save_cfg_patch({"setup_done": True})
                return ok()
            if path == "/api/v2/export":
                res = einrichtung.export(APP_DIR, DATA_DIR, VERSION)
                os_open(res["path"], reveal=True)
                return ok(res)
            if path == "/api/v2/avatar":    # Profilbild; das alte wird nie gelöscht, sondern umbenannt
                f = DATA_DIR / "profilbild.jpg"
                data = str(req.get("data") or "")
                raw = None
                if data:      # erst prüfen, dann das alte Bild beiseitelegen: ein ungültiger Upload lässt das Foto stehen
                    m = re.match(r"^data:image/jpeg;base64,([A-Za-z0-9+/=]+)$", data)
                    if not m or len(data) > 2_000_000:
                        raise c.Conflict("Bild bitte als JPEG, höchstens etwa 1,5 MB")
                    try:
                        raw = base64.b64decode(m.group(1), validate=True)
                    except ValueError:
                        raise c.Conflict("Bild bitte als JPEG, höchstens etwa 1,5 MB")
                    if not raw.startswith(b"\xff\xd8"):
                        raise c.Conflict("Das ist kein JPEG-Bild")
                wide = None       # zweites Bild mit Reserve am Rand, damit das bewegte Foto keine Kanten zeigt
                wd = str(req.get("wide") or "")
                if raw and wd:
                    m = re.match(r"^data:image/jpeg;base64,([A-Za-z0-9+/=]+)$", wd)
                    try:
                        wide = base64.b64decode(m.group(1), validate=True) if m and len(wd) <= 3_000_000 else None
                    except ValueError:
                        wide = None
                    if wide and not wide.startswith(b"\xff\xd8"):
                        wide = None
                fr = DATA_DIR / "profilbild-rand.jpg"
                if "data" in req:   # neues Bild oder ausdrücklich „Foto entfernen“ (data leer)
                    for src, nm in ((f, "profilbild-"), (fr, "profilbild-rand-")):
                        if src.exists():
                            src.replace(_backup_name(nm, ".jpg"))
                if raw:
                    f.write_bytes(raw)
                    if wide:
                        fr.write_bytes(wide)
                    save_cfg_patch({"avatar": ""})
                if "name" in req:
                    save_cfg_patch({"user_name": str(req.get("name") or "").strip()[:60]})
                ui_refresh_soon()
                return ok({"photo": f.exists()})
            if path == "/api/v3/background":
                return ok(background_set(str(req.get("data") or "")))
            if path == "/api/v2/firmenlogo":    # die Oberfläche schickt immer ein PNG; leer heißt entfernen
                return ok(firmenlogo_set(str(req.get("data") or "")))
            if path == "/api/v2/face":    # rundes Gesicht fürs App-Symbol; das alte wandert in backup/
                f = DATA_DIR / "gesicht.png"
                data = str(req.get("data") or "")
                if data:
                    m = re.match(r"^data:image/png;base64,([A-Za-z0-9+/=]+)$", data)
                    if not m or len(data) > 1_500_000:
                        raise c.Conflict("Symbol bitte als PNG")
                    try:
                        raw = base64.b64decode(m.group(1), validate=True)
                    except ValueError:
                        raise c.Conflict("Symbol bitte als PNG")
                    if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
                        raise c.Conflict("Das ist kein PNG-Bild")
                    if f.exists() and f.read_bytes() == raw:
                        return ok({"face": True})
                if "data" not in req:      # ohne Angabe nichts ändern; entfernen nur mit ausdrücklich leerem data
                    return ok({"face": f.exists()})
                if f.exists():
                    f.replace(_backup_name("gesicht-", ".png"))
                if data:
                    f.write_bytes(raw)
                HOOKS["icon_changed"]()
                return ok({"face": f.exists()})
            if path == "/api/v2/focus":
                key, mark = str(req.get("key") or "")[:400], str(req.get("mark") or "")      # Vorbereitung abhaken (done) oder zurücknehmen (leer)
                if not key or mark not in ("", "done"):
                    raise c.Conflict("Ungültige Angabe")
                state_update(lambda st: neu.focus_mark(st, key, mark, today))
                ui_refresh_soon()
                return ok()
            if path == "/api/v2/slot":
                act = req.get("action")
                s_ = {k: str(req.get(k) or "") for k in ("date", "start", "end", "title", "for_key")}
                if act == "add":
                    if not (re.fullmatch(r"\d{4}-\d{2}-\d{2}", s_["date"]) and re.fullmatch(r"\d{2}:\d{2}", s_["start"]) and re.fullmatch(r"\d{2}:\d{2}", s_["end"])):
                        raise c.Conflict("Zeit ungültig")
                    if workplace.kern_on(vault):
                        s_["id"] = workplace.kern_write(vault, cfg, lambda k: k.block_neu(s_["date"], s_["start"], s_["end"], s_["title"] or "Eingeplant", s_["for_key"], str(req.get("projekt") or "")))
                        ui_refresh_soon()
                        return ok({"slots": slots_lesen(vault)})
                    raise c.Conflict("Zeiten einplanen braucht die Datenbank. Einrichten unter Einstellungen › Datenbank.")
                elif act == "drop":   # nicht löschen, nur als verworfen markieren
                    rid = str(req.get("id") or "")
                    if workplace.kern_on(vault):
                        workplace.kern_write(vault, cfg, lambda k: k.delete("termin", rid, "Nicht mehr eingeplant: " + k.name_of("termin", rid)) or {"ok": True})
                        ui_refresh_soon()
                        return ok()
                else:
                    raise c.Conflict("Unbekannte Aktion")
                ui_refresh_soon()
                return ok()
            if path == "/api/v2/kunde/status":       # Kundenstatus (aktiv, nebenprojekt, ruht, ehemalig)
                n, stt = str(req.get("kunde") or "").strip()[:200], str(req.get("status") or "aktiv").strip()
                if not n or stt not in KUNDE_STATUS:
                    raise c.Conflict("Kunde oder Status fehlt")
                client_set(vault, n, "kundenstatus", "" if stt == "aktiv" else stt)
                log_protocol("Kundenstatus: %s → %s" % (n, KUNDE_STATUS[stt]))
                ui_refresh_soon()
                return ok({"kunde_status": named_state(vault).get("kunde_status", {})})
            if path == "/api/v2/kunde/wv":           # Wiedervorlage: Ampel schweigt bis zum Datum, dazu eine Aufgabe mit Frist in der Daily Note
                n, tage = str(req.get("kunde") or "").strip()[:200], int(req.get("tage") or 0)
                if not n or not 1 <= tage <= 120:
                    raise c.Conflict("Kunde oder Termin fehlt")
                bis = (dt.date.today() + dt.timedelta(days=tage)).isoformat()
                client_set(vault, n, "wiedervorlage", bis)
                r = {}
                if req.get("task", True):
                    text = "Wiedervorlage: %s" % n
                    old = next(iter(workplace.kern_read(vault, lambda k: tasks.rows(k, where="a.text = ?", args=(text,)))), None) if workplace.kern_on(vault) else None      # schon vereinbart: nur die Frist ändert sich
                    r = {"undo": task_db(cfg, lambda k: tasks_note.change(vault, cfg, k, [(old["nr"], {"frist": bis, "geplant": ""})]))} if old else workplace.task_add(vault, cfg, daily_today()["path"], text, due=bis)
                log_protocol("Wiedervorlage %s am %s" % (n, bis))
                ui_refresh_soon()
                return ok({"bis": bis, "task": bool(r)})
            if path.startswith("/api/v2/social/"):
                return ok(social_route(cfg, path.rsplit("/", 1)[-1], req))
            if path == "/api/v2/eingang/ablegen":
                return ok(eingang_ablegen(load_cfg(), req))
            if path == "/api/v2/eingang/zurueck":
                return ok(eingang_zurueck(load_cfg(), req))
            if path == "/api/v2/foresight":
                return ok(foresight_act(load_cfg(), req))
            if path == "/api/event":
                return ok(event_act(load_cfg(), req))
            if path == "/api/v2/beitraege":
                return ok(beitraege_read(load_cfg()))
            if path == "/api/v2/beitraege/set":
                return ok(beitraege_set(load_cfg(), req))
            if path == "/api/v2/beitraege/bild":
                return ok(beitraege_bild(load_cfg(), req))
            if path == "/api/v2/beitraege/alt":
                return ok(bt_alt_start(load_cfg(), req))
            if path == "/api/v2/beitraege/alt/status":
                return ok(bt_alt_status(load_cfg()))
            if path == "/api/v2/beitraege/neu":
                enqueue("routine", "beitraege", front=True)
                return ok({"queue": len(_queue)})
            if path == "/api/v2/eingang":
                return ok(eingang_start(req))
            if path == "/api/refresh":
                ui_get(force=True, wait=False)
                return ok()
            if path == "/api/update/apply":
                u = update_check()
                if u.get("error"):
                    raise c.Conflict(u["error"])
                if not u["available"]:
                    raise c.Conflict("Kein Update gefunden in " + u["source"])
                if not u["newer"] and not req.get("force"):
                    raise c.Conflict("Version %s ist nicht neuer als die installierte %s" % (u["available"], u["installed"]))
                try:
                    folder = update_folder(u)
                except github_update.UpdateError as ex:
                    raise c.Conflict(str(ex))
                HOOKS["apply_update"](folder)
                return ok(u)
            if path == "/api/app":
                act = req.get("action")
                if act in ("doc_window", "doc_window_close"):
                    rel = str(req.get("arg") or "")
                    if act == "doc_window" and not re.fullmatch(r"gespraech:g-\d{8}-\d{6}", rel):     # Gespräch, das noch keine Notiz hat
                        office._file(vault, rel)          # nur Dateien im Vault
                    return ok({"opened": bool(HOOKS[act](rel))})
                if act == "project_window":
                    return ok({"opened": bool(HOOKS[act](workplace.project(str(req.get("arg") or ""))["name"], str(req.get("place") or "")))})
                if act in ("doc_full", "project_full"):
                    return ok({"opened": bool(HOOKS[act](str(req.get("arg") or "")))})
                if act == "zoom":
                    return ok({"zoom": zoom_set(req.get("arg"))})
                if act not in ("show_main", "toggle_float", "show_float", "float_opacity", "float_flags", "float_size", "float_hover", "float_drag", "quit", "reload"):
                    raise c.Conflict("Unbekannte Aktion")
                if act == "float_opacity":
                    save_cfg_patch({"float_opacity": float(req.get("value", 0.82))})
                    HOOKS[act](float(req.get("value", 0.82)))
                elif act == "float_flags":
                    flags = {k: bool(v) for k, v in (req.get("flags") or {}).items()
                             if k in ("float_hide_share", "float_hide_meeting", "float_clickthrough", "float_compact")}
                    save_cfg_patch(flags)
                    HOOKS[act](flags)
                else:
                    HOOKS[act](req.get("arg"))
                return ok()
        except entries.SimilarNames as sn:
            return self.send(409, json.dumps({"error": str(sn), "similar": sn.names}, ensure_ascii=False))
        except (c.Conflict, K.KernFehler) as cf:
            return self.send(409, json.dumps({"error": str(cf)}, ensure_ascii=False))
        except sqlite3.OperationalError as ex:
            traceback.print_exc()
            return self.send(409, json.dumps({"error": "Die Datenbank ist gerade belegt oder nicht lesbar (%s). Bitte gleich noch einmal versuchen." % ex}, ensure_ascii=False))
        except KeyError as ex:
            return self.send(400, json.dumps({"error": "Angabe fehlt: %s" % ex}, ensure_ascii=False))
        except UnicodeDecodeError:
            traceback.print_exc()
            return self.send(409, json.dumps({"error": "Die Datei ist nicht als UTF-8 gespeichert. Bitte einmal in Obsidian öffnen und neu speichern, dann geht es hier."}, ensure_ascii=False))
        except (ValueError, TypeError, AttributeError, StopIteration) as ex:
            traceback.print_exc()     # im Protokoll für die Fehlersuche, für die Oberfläche eine verständliche Meldung
            return self.send(400, json.dumps({"error": "Ungültige Angabe (%s)" % (str(ex) or type(ex).__name__)}, ensure_ascii=False))
        except Exception as ex:
            traceback.print_exc()
            return self.send(500, json.dumps({"error": str(ex)}, ensure_ascii=False))
        # alles Übrige (z. B. /api/news/merken) wie bisher
        self.rfile = __import__("io").BytesIO(body)
        # Schreibende Altwege: Neuaufbau anmelden, bevor die Antwort rausgeht. Sonst lädt die Oberfläche direkt danach
        # den alten Stand und der nächste Klick scheitert mit „Zeile wurde inzwischen geändert“.
        self._wr_refresh = path == "/api/news/merken"
        return super().do_POST()

    def send(self, code, body, ctype="application/json; charset=utf-8"):
        if getattr(self, "_wr_refresh", False) and code == 200:
            self._wr_refresh = False
            ui_refresh_soon()
        return super().send(code, body, ctype)


def files_warm():
    """Liest die Dateiliste gleich beim Start im Hintergrund. Sonst beginnt das Lesen erst, wenn jemand die Seite „Dateien“ öffnet, und dauert auf Windows einige Sekunden."""
    try:
        cfg = load_cfg()
        vault = Path(cfg.get("vault_path") or "")
        if cfg.get("vault_path") and vault.is_dir():
            t = time.time()
            file_history.FILES.get(vault, cfg)
            if file_history.FILES.done.wait(300):
                print("Dateiliste gelesen: %d Dateien in %.1f s" % (len(file_history.FILES.items or ()), time.time() - t))
    except Exception:
        traceback.print_exc()


class Server(ThreadingHTTPServer):
    """The page loads dozens of files at once. With the default queue of 5, Windows refuses some of them and the window stays at „Lese den Vault …“."""
    request_queue_size = 128


def start_server():
    release_notes_start()      # vor move_theme: danach steht in jeder config.json etwas
    move_theme()
    keep_reader_roles()
    cfg = load_cfg()
    port = int(cfg["port"])
    srv = Server(("127.0.0.1", port), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    conversation.recover(TALK.root)
    threading.Thread(target=scheduler, daemon=True).start()
    threading.Thread(target=uw_loop, daemon=True).start()
    threading.Thread(target=vault_watch, daemon=True).start()
    threading.Thread(target=files_warm, daemon=True).start()

    def _leer_beim_start():
        try:
            cf = load_cfg()
            if cf.get("vault_path"):
                inbox_leere_ordner(Path(cf["vault_path"]), cf)
        except Exception:
            traceback.print_exc()
    _t = threading.Timer(30, _leer_beim_start)
    _t.daemon = True
    _t.start()
    threading.Thread(target=lambda: ui_get(wait=False), daemon=True).start()
    return srv, "http://127.0.0.1:%d" % port


if __name__ == "__main__":
    srv, url = start_server()
    print("Workplace (ohne Desktop-Hülle) auf", url)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass
