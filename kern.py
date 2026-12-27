"""Workplace-Kern (ab 2.0): Organisationen, Personen, Projekte, Termine und ihre Beziehungen in einer SQLite-Datei.

Warum eine Datenbank für den Kern: Jeder Datensatz hat eine feste ID, Namen sind eindeutig, Verweise zeigen nie ins
Leere und alles, was sich ändert, steht im Protokoll (mit Rückgängig). Notizen, Daily Notes, Dokumente und Anweisungen
bleiben Markdown.

Aus der Datenbank erzeugt die App lesbare Markdown-Dateien (Spiegel) in Organisationen/, Personen/, Termine/ und im
Frontmatter der Projektnotizen. Damit funktionieren [[Verweise]] in Obsidian und Claude kann alles lesen. Geändert wird
der Kern nur über die App oder über diese Datei als Kommandozeile (siehe unten), nie direkt in den Spiegel-Dateien.

Die Datenbank liegt im Workplace-Ordner unter System/kern.db und wandert so mit jeder Sicherung mit.
Gelöscht wird nichts: Löschen setzt nur „geloescht“ und lässt sich zurücknehmen.

Kommandozeile (für Claude und zum Prüfen):
  python kern.py <Workplace-Ordner> zeigen [organisation|person|projekt|termin] [Name]
  python kern.py <Workplace-Ordner> neu <typ> '<JSON>'          z. B. neu person '{"name": "Alex Beispiel", "organisation": "Stadt Musterstadt"}'
  python kern.py <Workplace-Ordner> aendern <typ> <Name|ID> '<JSON>'
  python kern.py <Workplace-Ordner> beteiligen <Projekt> <Person> [--weg]
  python kern.py <Workplace-Ordner> zuordnen <Person> <Organisation> [Funktion] [--weg]
  python kern.py <Workplace-Ordner> zusammenfuehren <falsche Schreibweise> <richtige Person>
  python kern.py <Workplace-Ordner> loeschen <typ> <Name|ID>     (nur markieren, Rückgängig möglich)
  python kern.py <Workplace-Ordner> plan zeigen <Projekt>           Projektplan: Auftrag, Ziele, Meilensteine, Arbeitspakete, Team
  python kern.py <Workplace-Ordner> plan neu <Projekt> <Bereich> '<JSON>'
  python kern.py <Workplace-Ordner> plan aendern <Projekt> <Bereich> <ID> '<JSON>'
  python kern.py <Workplace-Ordner> plan loeschen <Projekt> <Bereich> <ID>
  python kern.py <Workplace-Ordner> protokoll
  python kern.py <Workplace-Ordner> spiegeln
  python kern.py <Workplace-Ordner> pruefen
Jede Änderung wird geprüft (Pflichtfelder, eindeutige Namen, gültige Verweise) und erst dann geschrieben.
"""
import csv
import datetime as dt
import difflib
import hashlib
import io
import json
import os
import re
import sqlite3
import sys
import threading
import time
import unicodedata
import uuid
from pathlib import Path

import project_log
import project_plan
import project_schema
import project_status

DB_REL = "System/kern.db"
TYPES = ("organisation", "person", "projekt", "termin")
ARTEN = ("kunde", "interessent", "partner", "netzwerk", "kontakt", "intern")
PHASES = project_status.CHOICES           # was sich wählen lässt; „Pausiert“ ist ein Schalter und steht in projekt.paused
PREFIX = {"organisation": "org", "person": "per", "projekt": "prj", "termin": "ter"}
# Lesbare laufende Nummern (P-12, O-3, K-27, T-5). Die feste ID bleibt der Schlüssel; eine Nummer wird nie neu vergeben.
NR_PRE = {"organisation": "O", "person": "K", "projekt": "P", "termin": "T"}
NR_RE = re.compile(r"^\s*([OKPT])\s*-\s*(\d{1,6})\s*$", re.I)


def nr_label(typ, row):
    n = (row or {}).get("nr")
    return "%s-%d" % (NR_PRE[typ], n) if n else ""
MARK = "quelle: datenbank"
HINT = "> Diese Datei erzeugt Workplace aus der Datenbank. Den Notiztext unter diesem Hinweis kannst du hier ergänzen, er wird übernommen. Name und Felder oben bitte im Workplace ändern (Kontakte, Kunden, Einstellungen › Datenbank); Änderungen dort oben gehen sonst beim nächsten Abgleich verloren (die alte Fassung landet dann im Papierkorb)."

# Spalten je Typ: (Name, Typ, Pflicht, Beschreibung). Gilt für Formulare, CSV-Export und CSV-Import.
FIELDS = {
    "organisation": [("id", "id", False, "feste ID, leer = neu"), ("name", "text", True, "eindeutiger Name"),
                     ("art", "auswahl:" + "|".join(ARTEN), True, "Beziehung"), ("kurz", "text", False, "Kürzel"),
                     ("alias", "liste", False, "weitere Namen, mit ; getrennt"), ("region", "text", False, ""),
                     ("ort", "text", False, ""), ("adresse", "text", False, ""), ("website", "text", False, ""),
                     ("telefon", "text", False, ""), ("email", "email", False, ""), ("kundenstatus", "auswahl:aktiv|nebenprojekt|ruht|ehemalig", False, ""),
                     ("wiedervorlage", "datumzeit", False, ""), ("notiz", "text", False, "")],
    "person": [("id", "id", False, "feste ID, leer = neu"), ("name", "text", True, "Vorname Nachname, eindeutig"),
               ("organisation", "verweis:organisation", False, "Name der Organisation"), ("funktion", "text", False, ""),
               ("weitere", "zuordnungen", False, "weitere Organisationen mit eigener Funktion, z. B. Stadtwerke Musterstadt: Aufsichtsrat; mit ; getrennt"),
               ("alias", "liste", False, "weitere Schreibweisen, mit ; getrennt"), ("email", "email", False, ""),
               ("telefon", "text", False, ""), ("status", "auswahl:aktiv|ehemalig", False, ""), ("notiz", "text", False, "")],
    "projekt": [("id", "id", False, "feste ID, leer = neu"), ("name", "text", True, "eindeutiger Projektname"),
                ("kunde", "verweis:organisation", True, "Organisation, für die das Projekt läuft"),
                ("phase", "auswahl:" + "|".join(PHASES), True, ""), ("beteiligte", "verweisliste:person", False, "Personen, mit ; getrennt"),
                ("erkennung", "liste", False, "Stichwörter für Kalendertermine, mit ; getrennt"),
                ("alias", "liste", False, "weitere Namen, mit ; getrennt"), ("notiz_pfad", "pfad", False, "Projektnotiz im Ordner (setzt die App)")],
    "termin": [("id", "id", False, "feste ID, leer = neu"), ("titel", "text", True, ""), ("beginn", "datumzeit", True, "JJJJ-MM-TT oder JJJJ-MM-TTThh:mm"),
               ("ende", "datumzeit", False, ""), ("projekt", "verweis:projekt", False, ""),
               ("teilnehmende", "verweisliste:person", False, "Personen, mit ; getrennt"), ("ort", "text", False, ""),
               ("kalender_id", "text", False, "ID im Kalender, wenn bekannt"), ("mitbringen", "text", False, ""), ("erwarten", "text", False, ""),
               ("hinweise", "text", False, "Hinweise für die Vorbereitung, einer je Zeile"), ("notiz", "text", False, "")],
}

TYPE_LABELS = {"organisation": "Organisation", "person": "Person", "projekt": "Projekt", "termin": "Termin"}
LABELS = {"id": "ID", "name": "Name", "art": "Beziehung", "kurz": "Kürzel", "alias": "Weitere Namen", "region": "Region", "ort": "Ort",
          "adresse": "Adresse", "website": "Website", "telefon": "Telefon", "email": "E-Mail", "notiz": "Notiz", "organisation": "Organisation",
          "funktion": "Funktion", "status": "Status", "kunde": "Kunde", "phase": "Status", "beteiligte": "Beteiligte", "erkennung": "Termin-Stichwörter",
          "notiz_pfad": "Projektnotiz", "titel": "Titel", "beginn": "Beginn", "ende": "Ende", "projekt": "Projekt", "teilnehmende": "Teilnehmende",
          "kalender_id": "Kalender-ID", "nr": "Nr.", "weitere": "Weitere Organisationen", "text": "Aufgabe", "frist": "Frist", "geplant": "Geplant für",
          "person": "Person", "spalte": "Spalte", "kundenstatus": "Kundenstatus", "wiedervorlage": "Wiedervorlage", "mitbringen": "Ich bringe ein",
          "erwarten": "Ich erwarte", "hinweise": "Hinweise für die Vorbereitung"}
MEHRZEILIG = ("notiz", "adresse", "mitbringen", "erwarten", "hinweise")
ART_LABELS = {"kunde": "Kunde", "interessent": "Interessent", "partner": "Partner", "netzwerk": "Netzwerk", "kontakt": "Kontakt", "intern": "Eigene Organisation"}

# Seit 2.0.91: Aufgaben und Kalendertermine stehen mit allen Angaben in der Datenbank. Die Spalten kommen beim Öffnen dazu.
SPALTEN_NEU = {
    "organisation": [("kundenstatus", "TEXT NOT NULL DEFAULT ''"), ("wiedervorlage", "TEXT NOT NULL DEFAULT ''")],
    "termin": [("quelle", "TEXT NOT NULL DEFAULT ''"), ("entfallen", "TEXT"), ("kal_key", "TEXT NOT NULL DEFAULT ''"), ("frueher", "TEXT NOT NULL DEFAULT ''"),
               ("mitbringen", "TEXT NOT NULL DEFAULT ''"), ("erwarten", "TEXT NOT NULL DEFAULT ''"), ("hinweise", "TEXT NOT NULL DEFAULT ''"),
               ("fuer", "TEXT NOT NULL DEFAULT ''")],      # fuer: Schlüssel des Termins, für den diese Zeit eingeplant ist (quelle „block“)
    "aufgabe": [("frist", "TEXT NOT NULL DEFAULT ''"), ("geplant", "TEXT NOT NULL DEFAULT ''"), ("projekt_id", "TEXT"), ("person_id", "TEXT"),
                ("spalte", "TEXT NOT NULL DEFAULT ''")],
    "projekt": [("paused", "INTEGER NOT NULL DEFAULT 0 CHECK (paused IN (0,1))")],      # ab 2.4.0, siehe project_status.py
    "landmark": [("reason", "TEXT NOT NULL DEFAULT ''")]} | project_plan.NEW_COLUMNS
for _t, _neu in project_schema.NEW_COLUMNS.items():        # Projekte und Aufträge (ab 2.2.0)
    SPALTEN_NEU[_t] = SPALTEN_NEU.get(_t, []) + _neu
# Was bei einem Kalendertermin der Kalender vorgibt. In work/place änderbar sind Projekt, Teilnehmende und Notiz.
KAL_FELDER = ("titel", "beginn", "ende", "ort", "kalender_id")
KAL_NEBEN = KAL_FELDER + ("kal_key", "frueher", "entfallen", "quelle")

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS organisation (
  id TEXT PRIMARY KEY, name TEXT NOT NULL CHECK (length(trim(name)) >= 2),
  art TEXT NOT NULL DEFAULT 'kontakt' CHECK (art IN ('kunde','interessent','partner','netzwerk','kontakt','intern')),
  kurz TEXT NOT NULL DEFAULT '', region TEXT NOT NULL DEFAULT '', ort TEXT NOT NULL DEFAULT '', adresse TEXT NOT NULL DEFAULT '',
  website TEXT NOT NULL DEFAULT '', telefon TEXT NOT NULL DEFAULT '', email TEXT NOT NULL DEFAULT '', notiz TEXT NOT NULL DEFAULT '',
  erstellt TEXT, geaendert TEXT, geloescht TEXT);
CREATE TABLE IF NOT EXISTS person (
  id TEXT PRIMARY KEY, name TEXT NOT NULL CHECK (instr(trim(name), ' ') > 0),
  organisation_id TEXT REFERENCES organisation(id), funktion TEXT NOT NULL DEFAULT '', email TEXT NOT NULL DEFAULT '',
  telefon TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'aktiv' CHECK (status IN ('aktiv','ehemalig')),
  notiz TEXT NOT NULL DEFAULT '', erstellt TEXT, geaendert TEXT, geloescht TEXT);
CREATE TABLE IF NOT EXISTS projekt (
  id TEXT PRIMARY KEY, name TEXT NOT NULL CHECK (length(trim(name)) >= 2), kunde_id TEXT REFERENCES organisation(id),
  phase TEXT NOT NULL DEFAULT 'Idee' CHECK (phase IN ('Idee','Gespräch','Angebot','Beauftragt','In Arbeit','Abgenommen','Abgeschlossen','pausiert','abgeschlossen','aktiv')),
  erkennung TEXT NOT NULL DEFAULT '', notiz_pfad TEXT, erstellt TEXT, geaendert TEXT, geloescht TEXT);
CREATE TABLE IF NOT EXISTS termin (
  id TEXT PRIMARY KEY, titel TEXT NOT NULL CHECK (length(trim(titel)) >= 2),
  beginn TEXT NOT NULL CHECK (beginn GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]*'), ende TEXT NOT NULL DEFAULT '',
  projekt_id TEXT REFERENCES projekt(id), ort TEXT NOT NULL DEFAULT '', kalender_id TEXT, notiz TEXT NOT NULL DEFAULT '',
  erstellt TEXT, geaendert TEXT, geloescht TEXT);
CREATE TABLE IF NOT EXISTS zugehoerig (person_id TEXT NOT NULL REFERENCES person(id), organisation_id TEXT NOT NULL REFERENCES organisation(id),
  funktion TEXT NOT NULL DEFAULT '', PRIMARY KEY (person_id, organisation_id));
CREATE TABLE IF NOT EXISTS beteiligt (projekt_id TEXT NOT NULL REFERENCES projekt(id), person_id TEXT NOT NULL REFERENCES person(id),
  rolle TEXT NOT NULL DEFAULT '', PRIMARY KEY (projekt_id, person_id));
CREATE TABLE IF NOT EXISTS teilnahme (termin_id TEXT NOT NULL REFERENCES termin(id), person_id TEXT NOT NULL REFERENCES person(id),
  PRIMARY KEY (termin_id, person_id));
CREATE TABLE IF NOT EXISTS alias (name TEXT NOT NULL COLLATE NOCASE, typ TEXT NOT NULL, ref_id TEXT NOT NULL, PRIMARY KEY (name, ref_id));
CREATE TABLE IF NOT EXISTS protokoll (nr INTEGER PRIMARY KEY AUTOINCREMENT, zeit TEXT NOT NULL, quelle TEXT NOT NULL, typ TEXT NOT NULL,
  ref_id TEXT NOT NULL, aktion TEXT NOT NULL, text TEXT NOT NULL DEFAULT '', vorher TEXT, nachher TEXT, zurueck TEXT);
CREATE TABLE IF NOT EXISTS spiegel (pfad TEXT PRIMARY KEY, hash TEXT NOT NULL, ref_id TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS aufgabe (nr INTEGER PRIMARY KEY, pfad TEXT NOT NULL DEFAULT '', text TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'offen', erstellt TEXT, gesehen TEXT, erledigt TEXT);
CREATE TABLE IF NOT EXISTS landmark (key TEXT PRIMARY KEY, kind TEXT NOT NULL DEFAULT '', title TEXT NOT NULL DEFAULT '',
  weight INTEGER NOT NULL DEFAULT 1, checked TEXT, mark TEXT NOT NULL DEFAULT '', other TEXT NOT NULL DEFAULT '');
CREATE UNIQUE INDEX IF NOT EXISTS u_org_name ON organisation(name COLLATE NOCASE) WHERE geloescht IS NULL;
CREATE UNIQUE INDEX IF NOT EXISTS u_per_name ON person(name COLLATE NOCASE) WHERE geloescht IS NULL;
CREATE UNIQUE INDEX IF NOT EXISTS u_prj_name ON projekt(name COLLATE NOCASE) WHERE geloescht IS NULL;
CREATE UNIQUE INDEX IF NOT EXISTS u_ter_kal ON termin(kalender_id) WHERE geloescht IS NULL AND kalender_id IS NOT NULL AND kalender_id <> '';
""" + project_plan.SCHEMA + project_schema.SCHEMA      # Projektmanagement (ab 2.1.16), Stränge und Aufträge (ab 2.2.0)

BAD = re.compile(r'[\\/:*?"<>|#^\[\];\r\n]')
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_lock = threading.RLock()


class KernFehler(Exception):
    """Prüfung fehlgeschlagen. Der Text ist für Menschen gedacht."""


def now():
    return dt.datetime.now().isoformat(timespec="seconds")


def clean(s, n=200):
    return re.sub(r"\s+", " ", BAD.sub("", unicodedata.normalize("NFC", str(s if s is not None else "")))).strip()[:n]


def trenn(s):
    """Titel und Projektnamen: Schrägstrich und Doppelpunkt trennen Wörter weiter („Fahrplan/Budget“ → „Fahrplan-Budget“)."""
    s = re.sub(r"(?<=\S)[\\/:](?=\S)", "-", str(s if s is not None else ""))
    return re.sub(r"\s[\\/]\s", " - ", s)


def clean_line(s, n=300):
    """Einzeiliger Wert (E-Mail, Website, Datum …): nur Zeilenumbrüche und doppelte Leerzeichen weg."""
    return re.sub(r"\s+", " ", str(s if s is not None else "")).strip()[:n]


def clean_text(s, n=200000):
    return str(s if s is not None else "").replace("\r", "").strip()[:n]


def as_list(v):
    if v is None:
        return []
    if isinstance(v, (list, tuple)):
        return [str(x).strip() for x in v if str(x).strip()]
    return [x.strip() for x in re.split(r"[;\n]", str(v)) if x.strip()]


def link_name(s):
    m = re.match(r"^\s*\[\[([^\]|#]+)(?:[#|][^\]]*)?\]\]\s*$", str(s or ""))
    return (m.group(1) if m else str(s or "")).strip()


def fold(s):
    """Vergleichsform für Namen: Groß/Klein auch bei Umlauten (SQLite kann NOCASE nur für A–Z)."""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", str(s or ""))).strip().casefold()      # Mac und manche Sync-Dienste: „ü“ als u + Punkte


WIN_RESERVED = {"CON", "PRN", "AUX", "NUL"} | {"COM%d" % i for i in range(1, 10)} | {"LPT%d" % i for i in range(1, 10)}


def db_path(root):
    return Path(root) / DB_REL


def exists(root):
    return db_path(root).is_file()


def q(s):
    """Wert fürs Frontmatter in Anführungszeichen (JSON-kompatibel, Obsidian liest das)."""
    return json.dumps(str(s if s is not None else ""), ensure_ascii=False)


class Kern:
    Error, lock = KernFehler, _lock      # für project_plan.py, das dieses Modul nicht einbindet

    def __init__(self, root, quelle="app", create=False, path=None):
        """create=True legt die Datenbank an (nur „Datenbank aufbauen“). Sonst muss sie schon da sein, damit ein Lesezugriff
        nie still eine leere Datenbank erzeugt. path=":memory:" für Probeläufe."""
        self.root = Path(root)
        self.quelle = quelle
        p = path or str(db_path(self.root))
        if p != ":memory:":
            if not Path(p).is_file() and not create:
                raise KernFehler("Dieser Ordner hat noch keine Datenbank (Einstellungen › Datenbank › Aufbauen)")
            Path(p).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(p, timeout=15, check_same_thread=False, isolation_level=None)   # Transaktionen selbst steuern
        self.db.row_factory = sqlite3.Row
        self.db.create_function("fold", 1, fold, deterministic=True)
        self._vor_umstellung(p)
        self.db.executescript(SCHEMA)
        self._numbers()
        if p != ":memory:":
            self.db.execute("PRAGMA journal_mode=DELETE")   # eine Datei, gut für Sicherung und Sync
        self._sp = 0

    def _vor_umstellung(self, p):
        """Vor einer Umstellung einmal eine Kopie der Datenbank ablegen: 2.0.89 (mehrere Organisationen je Person) und
        2.0.91 (Aufgaben und Kalendertermine) 2.1.16 (Projektmanagement), 2.1.17 (Angebot), 2.2.0 (Stränge und Aufträge) 2.3.0 (Buchen, Änderungen, Rechnungen) und 2.4.0 (ein Status je Projekt, Zwischenrechnungen). Tabellen und Spalten kommen nur dazu, vorhandene Angaben bleiben."""
        if p == ":memory:":
            return
        with _lock:
            da = {r[0] for r in self.db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            if "person" not in da:
                return
            if "zugehoerig" not in da:
                ziel = Path(p).with_name("kern vor 2.0.89.db")
            elif "aufgabe" in da and "frist" not in {x[1] for x in self.db.execute("PRAGMA table_info(aufgabe)")}:
                ziel = Path(p).with_name("kern vor 2.0.91.db")
            elif "work_package" not in da:
                ziel = Path(p).with_name("kern vor 2.1.16.db")
            elif "offer_number" not in {x[1] for x in self.db.execute("PRAGMA table_info(project_plan)")}:
                ziel = Path(p).with_name("kern vor 2.1.17.db")
            elif "contract" not in da:
                ziel = Path(p).with_name("kern vor 2.2.0.db")
            elif "snapshot" not in {x[1] for x in self.db.execute("PRAGMA table_info(invoice)")}:
                ziel = Path(p).with_name("kern vor 2.3.0.db")
            elif "paused" not in {x[1] for x in self.db.execute("PRAGMA table_info(projekt)")}:
                ziel = Path(p).with_name("kern vor 2.4.0.db")
            else:
                return
            if ziel.exists():
                return
            tmp = ziel.with_name(ziel.name + ".teil")
            try:
                snapshot(p, tmp)
                os.replace(str(tmp), str(ziel))
            except (OSError, sqlite3.Error) as ex:
                self.db.close()
                raise KernFehler("Die Sicherung der Datenbank vor der Umstellung hat nicht geklappt (%s). Es wurde nichts geändert." % ex)

    def _numbers(self):
        """Neue Spalten nachrüsten und alten Datensätzen in Anlage-Reihenfolge eine Nummer geben (einmalig)."""
        if project_status.table_is_old(self.db):
            project_status.rebuild(self.db)
        for t, neu in SPALTEN_NEU.items():
            da = {x[1] for x in self.db.execute("PRAGMA table_info(%s)" % t)}
            for name, art in neu:
                if name not in da:
                    self.db.execute("ALTER TABLE %s ADD COLUMN %s %s" % (t, name, art))
        self.db.executescript(project_schema.AFTER)
        project_schema.migrate(self)
        project_status.migrate(self)
        for t in TYPES:
            cols = [r[1] for r in self.db.execute("PRAGMA table_info(%s)" % t)]
            if "nr" not in cols:
                self.db.execute("ALTER TABLE %s ADD COLUMN nr INTEGER" % t)
            self.db.execute("CREATE UNIQUE INDEX IF NOT EXISTS u_%s_nr ON %s(nr) WHERE nr IS NOT NULL" % (t, t))
            todo = [r[0] for r in self.db.execute("SELECT id FROM %s WHERE nr IS NULL ORDER BY erstellt, rowid" % t)]
            if todo:
                self.db.execute("BEGIN IMMEDIATE")
                try:
                    for rid in todo:
                        self.db.execute("UPDATE %s SET nr = ? WHERE id = ?" % t, (self._next_nr(t), rid))
                    self.db.execute("COMMIT")
                except Exception:
                    self.db.execute("ROLLBACK")
                    raise

    def _next_nr(self, typ):
        m = self.db.execute("SELECT v FROM meta WHERE k = ?", ("nr_" + typ,)).fetchone()
        hi = self.db.execute("SELECT max(nr) FROM %s" % typ).fetchone()[0] or 0
        n = max(int(m[0]) if m and str(m[0]).isdigit() else 0, hi) + 1
        self.db.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", ("nr_" + typ, str(n)))
        return n

    # ------------------------------------------------------------------ Verzeichnis der Aufgaben-IDs
    # Text und ID stehen in der Markdown-Zeile („🆔 A-123“). Die Datenbank vergibt die Nummern (nie doppelt)
    # und führt Fundort, Projekt, Person, Frist, Spalte und Status mit. So fallen doppelte und verschwundene IDs auf.
    def task_ids(self, rows):
        """rows: [(pfad, text)]. Reserviert je Zeile eine neue Nummer und gibt die Kennungen „A-<nr>“ zurück."""
        out, t = [], now()
        with _lock:
            self.db.execute("BEGIN IMMEDIATE")
            try:
                m = self.db.execute("SELECT v FROM meta WHERE k = 'nr_aufgabe'").fetchone()
                hi = self.db.execute("SELECT max(nr) FROM aufgabe").fetchone()[0] or 0
                n = max(int(m[0]) if m and str(m[0]).isdigit() else 0, hi)
                for pfad, text in rows:
                    n += 1
                    self.db.execute("INSERT INTO aufgabe (nr, pfad, text, erstellt, gesehen) VALUES (?, ?, ?, ?, ?)", (n, pfad, text[:300], t, t))
                    out.append("A-%d" % n)
                self.db.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('nr_aufgabe', ?)", (str(n),))
                self.db.execute("COMMIT")
            except Exception:
                self.db.execute("ROLLBACK")
                raise
        return out

    def task_sync(self, found, klaeren=None):
        """found: [{tid, path, text, done, frist, geplant, projekt_id, person_id, spalte}] aus allen Notizen. Bringt das
        Verzeichnis auf den Stand der Notizen und meldet Auffälliges. Bei Aufgaben eines Projekts führt die Datenbank: Was sich in
        der Notiz geändert hat, wird übernommen, was auf beiden Seiten anders ist, meldet „uneins“ (project_schema.merge_task). klaeren(zeile) sagt zu einer offenen Aufgabe, deren
        Zeile fehlt, was mit ihr geschah („archiviert“, „ersetzt“, „gelöscht“) oder None, wenn das unklar ist."""
        t, seen, doppelt, fremd, unvollst = now(), {}, [], [], False
        for f in found:
            seen.setdefault(f["tid"], []).append(f)
        felder = ("pfad", "text", "status", "frist", "geplant", "projekt_id", "person_id", "spalte")
        with _lock, self._tx():
            alt = {x["nr"]: dict(x) for x in self.db.execute("SELECT * FROM aufgabe")}
            moved = []                      # (Nummer, vorher, nachher) für das Logbuch der Projekte
            for tid, L in seen.items():
                if len(L) > 1:
                    doppelt.append({"tid": tid, "pfade": [x["path"] for x in L]})
                m = re.fullmatch(r"A-(\d+)", tid)
                if not m:
                    fremd.append(tid)
                    continue
                f, nr = L[0], int(m.group(1))
                st, o = "erledigt" if f["done"] else "offen", alt.get(nr)
                neu = {"pfad": f["path"], "text": f["text"][:300], "status": st}
                neu.update({k: f[k] or ("" if k not in ("projekt_id", "person_id") else None) for k in felder[3:] if k in f})
                spalte_neu = o is not None and "spalte" in neu and neu["spalte"] != o["spalte"]
                neu.update(project_schema.merge_task(o, {"text": neu["text"], "frist": neu.get("frist", (o or {}).get("frist") or ""), "status": st}, bool(neu.get("projekt_id") or (o or {}).get("projekt_id"))))
                if spalte_neu and o["state"] in ("open", "active", "waiting"):
                    neu["state"] = ""       # in der Liste aller Aufgaben verschoben: Diese Spalte zählt dann auch im Projekt
                if o is None:       # von Hand geschrieben: aufnehmen, Nummer gilt ab jetzt als vergeben
                    neu.update(nr=nr, erstellt=t, gesehen=t, erledigt=t if f["done"] else None)
                    self.db.execute("INSERT INTO aufgabe (%s) VALUES (%s)" % (", ".join(neu), ", ".join("?" * len(neu))), list(neu.values()))
                    moved.append((nr, None, neu))
                elif any(o[k] != v for k, v in neu.items()):
                    neu.update(gesehen=t, erledigt=(o["erledigt"] or t) if neu["status"] == "erledigt" else None)
                    self.db.execute("UPDATE aufgabe SET %s WHERE nr = ?" % ", ".join("%s = ?" % k for k in neu), list(neu.values()) + [nr])
                    moved.append((nr, None if o["projekt_id"] is None and o["gesehen"] == o["erstellt"] else o, dict(o, **neu)))
            offen = [x for x in alt.values() if x["status"] == "offen"]
            weg = [x for x in offen if "A-%d" % x["nr"] not in seen]
            if len(weg) > max(20, len(offen) // 2):     # Projektordner gerade nicht erreichbar: nicht alles für verschwunden halten
                unvollst, weg = True, []
            for x in weg + [x for x in alt.values() if x["status"] == "fehlt" and "A-%d" % x["nr"] not in seen]:
                neu_st = (klaeren(x) if klaeren else None) or "fehlt"
                if neu_st != x["status"]:
                    self.db.execute("UPDATE aufgabe SET status = ? WHERE nr = ?", (neu_st, x["nr"]))
                    moved.append((x["nr"], x, dict(x, status=neu_st)))
            if sum(1 for _, o, _n in moved if o is None) > 30:      # erstes Einlesen: Der Bestand ist keine Neuigkeit
                moved = [m for m in moved if m[1] is not None]
            for m in moved:
                self.task_log(*m)
            hi = self.db.execute("SELECT max(nr) FROM aufgabe").fetchone()[0] or 0
            m = self.db.execute("SELECT v FROM meta WHERE k = 'nr_aufgabe'").fetchone()
            if hi > (int(m[0]) if m and str(m[0]).isdigit() else 0):
                self.db.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('nr_aufgabe', ?)", (str(hi),))
        gone = [dict(x) for x in self.db.execute("SELECT nr, pfad, text FROM aufgabe WHERE status = 'fehlt' ORDER BY nr")]
        uneins = [dict(x, note=json.loads(x["conflict"])) for x in self.db.execute("SELECT * FROM aufgabe WHERE conflict IS NOT NULL AND status IN ('offen','erledigt') ORDER BY nr")]
        n = self.db.execute("SELECT status, count(*) FROM aufgabe GROUP BY status").fetchall()
        return {"doppelt": doppelt, "uneins": uneins, "fehlt": gone, "fremd": fremd, "zahlen": {r[0]: r[1] for r in n}, "unvollstaendig": unvollst}

    def aufgaben(self, alle=False):
        """Aufgaben mit Namen statt IDs, offene nach Frist. alle=True zeigt auch erledigte, archivierte und gelöschte."""
        prj = {x["id"]: x["name"] for x in self.db.execute("SELECT id, name FROM projekt WHERE geloescht IS NULL")}
        per = {x["id"]: x["name"] for x in self.db.execute("SELECT id, name FROM person WHERE geloescht IS NULL")}
        q_ = "SELECT * FROM aufgabe %s ORDER BY status <> 'offen', frist = '', frist, nr DESC" % ("" if alle else "WHERE status = 'offen'")
        return [{"id": "A-%d" % x["nr"], "nr": "A-%d" % x["nr"], "text": x["text"], "projekt": prj.get(x["projekt_id"], ""),
                 "person": per.get(x["person_id"], ""), "frist": x["frist"], "geplant": x["geplant"], "spalte": x["spalte"],
                 "status": x["status"], "pfad": x["pfad"], "geaendert": x["gesehen"] or ""} for x in self.db.execute(q_)]

    def erledigt(self, tage=14, n=15):
        """Zuletzt abgehakte Aufgaben, neueste zuerst (Spalte „Erledigt“ im Board)."""
        ab = (dt.date.today() - dt.timedelta(days=tage)).isoformat()
        return [{"nr": "A-%d" % x["nr"], "text": x["text"], "erledigt": x["erledigt"],
                 "projekt": self.name_of("projekt", x["projekt_id"]) if x["projekt_id"] else ""}
                for x in self.db.execute("SELECT * FROM aufgabe WHERE status = 'erledigt' AND erledigt >= ? ORDER BY erledigt DESC, nr DESC LIMIT ?", (ab, n))]

    def aufgabe(self, tid):
        m = re.fullmatch(r"\s*A-(\d+)\s*", str(tid or ""))
        r = self.db.execute("SELECT * FROM aufgabe WHERE nr = ?", (int(m.group(1)),)).fetchone() if m else None
        return dict(r) if r else None

    def aufgabe_setzen(self, tid, **werte):
        r = self.aufgabe(tid)
        if not r:
            raise KernFehler("Aufgabe nicht gefunden: %s" % tid)
        erlaubt = {k: v for k, v in werte.items() if k in ("status", "spalte", "frist", "geplant", "projekt_id", "person_id", "text", "pfad", "conflict")}
        if "spalte" in erlaubt and r["state"] in ("open", "active", "waiting"):
            erlaubt["state"] = ""           # siehe task_sync
        self.db.execute("UPDATE aufgabe SET %s WHERE nr = ?" % ", ".join("%s = ?" % k for k in erlaubt), list(erlaubt.values()) + [r["nr"]])
        self.task_log(r["nr"], r, dict(r, **erlaubt))

    def task_log(self, nr, old, new):
        """What happened to a task of a project, for the log of that project (project_log.py). Wherever the change came from: every way
        to change a task passes task_sync or aufgabe_setzen. old=None: new. Only fields people know count, the column of a board does not."""
        look = lambda x: {f: x.get(f) or "" for f in project_log.TASK_FIELDS + ("projekt_id",)} if x else None
        a, b = look(old), look(new)
        if a == b or not ((a or {}).get("projekt_id") or b["projekt_id"]):
            return
        said, home = b["text"], b["projekt_id"]
        if b["status"] == "gelöscht":
            action, text = "gelöscht", "Aufgabe gelöscht: "
        elif b["status"] not in ("offen", "erledigt") or (a and a["status"] not in ("offen", "erledigt")):
            return                          # archiviert, ersetzt, gerade nicht zu finden: keine Änderung am Projekt
        elif a is None:
            action, text = "angelegt", "Aufgabe angelegt: "
        elif a["projekt_id"] != home:
            action, text = "geändert", "Aufgabe gehört jetzt zu „%s“: " % self.name_of("projekt", home) if home else "Aufgabe gehört zu keinem Projekt mehr: "
        elif a["status"] != b["status"]:
            action, text = "geändert", "Aufgabe erledigt: " if b["status"] == "erledigt" else "Aufgabe wieder geöffnet: "
        else:
            action, text = "geändert", "Aufgabe geändert: "
        self._log("aufgabe", "A-%d" % nr, action, (text + said)[:300], {**(a or {"projekt_id": home}), "papierkorb": "", "spalte": None}, b)

    # ------------------------------------------------------------------ Kalender
    # Jeder Termin aus dem Kalender bekommt eine Zeile mit fester Nummer (T-…). Zeit, Titel und Ort gibt der Kalender vor,
    # Projekt, Teilnehmende und Notiz bleiben auch nach dem Verschieben am Termin. Private Termine bleiben draußen.
    def kalender_sync(self, events, von, bis, frisch=True):
        """events: [{start, end, title, loc, allday, recurring, kid}] im Fenster von..bis (JJJJ-MM-TT). frisch=False (alter
        Zwischenstand): nur nachschlagen, nichts ändern. Gibt (zuordnung, bericht); zuordnung: „Beginn|Titel“ → Angaben."""
        E = kal_vorbereiten(events)
        rows = [dict(x) for x in self.db.execute("SELECT * FROM termin WHERE geloescht IS NULL AND quelle <> 'block'")]
        kal = [x for x in rows if x["quelle"] == "kalender"]
        frei, paar = {x["id"]: x for x in rows}, []

        def nimm(e, r, wie):
            paar.append((e, r, wie))
            frei.pop(r["id"], None)
            e["ok"] = True

        by_kid = {x["kalender_id"]: x for x in rows if x["kalender_id"]}
        for e in E:
            r = by_kid.get(e["kid"]) if e["kid"] else None
            if r and r["id"] in frei:
                nimm(e, r, "kid")
        genau = {}
        for x in rows:
            genau.setdefault((x["beginn"], fold(clean(x["titel"], 120))), []).append(x)
        for e in E:
            if not e.get("ok"):
                r = next((x for x in genau.get((e["beginn"], fold(e["titel"])), []) if x["id"] in frei), None)
                if r:
                    nimm(e, r, "gleich")
        # selbst angelegter Termin, der mit etwas anderem Titel auch im Kalender steht („Lenkungskreis“ und „Lenkungskreis Daten“): ein Eintrag
        for e in [e for e in E if not e.get("ok")]:
            G = [x for x in rows if x["id"] in frei and x["quelle"] != "kalender" and not x["kalender_id"] and x["beginn"] == e["beginn"] and titel_gleich(x["titel"], e["titel"])]
            N = [y for y in E if not y.get("ok") and y["beginn"] == e["beginn"] and G and titel_gleich(G[0]["titel"], y["titel"])]
            if len(G) == 1 and len(N) == 1:
                nimm(e, G[0], "gleich")
        rep = {"neu": 0, "verschoben": [], "entfallen": 0, "wieder": 0, "unsicher": 0, "mit_id": sum(bool(e["kid"]) for e in E), "termine": len(E)}
        im = lambda x: von <= x["beginn"][:10] <= bis
        rest = [x for x in kal if x["id"] in frei and not x["entfallen"] and im(x)]
        if frisch and rest:
            tag = lambda s_: dt.date.fromisoformat(s_[:10])
            for e in [e for e in E if not e.get("ok")]:
                if e.get("ok"):
                    continue
                G = [x for x in rest if x["id"] in frei and fold(x["titel"]) == fold(e["titel"])]
                N = [y for y in E if not y.get("ok") and fold(y["titel"]) == fold(e["titel"])]
                if len(G) > 1 or len(N) > 1:        # mehrere gleiche: nur zuordnen, wenn es am selben Tag eindeutig ist
                    G = [x for x in G if x["beginn"][:10] == e["beginn"][:10]]
                    N = [y for y in N if y["beginn"][:10] == e["beginn"][:10]]
                if len(G) == 1 and len(N) == 1 and (not e["serie"] or abs((tag(G[0]["beginn"]) - tag(e["beginn"])).days) <= 6):
                    nimm(e, G[0], "verschoben")
            for e in [e for e in E if not e.get("ok")]:     # umbenannt: gleiche Zeit, ein gemeinsames Wort im Titel
                G = [x for x in rest if x["id"] in frei and (x["beginn"], x["ende"]) == (e["beginn"], e["ende"])]
                N = [y for y in E if not y.get("ok") and (y["beginn"], y["ende"]) == (e["beginn"], e["ende"])]
                w = lambda t: set(re.findall(r"\w{4,}", fold(t)))
                if len(G) == 1 and len(N) == 1 and w(G[0]["titel"]) & w(e["titel"]):
                    nimm(e, G[0], "umbenannt")
        if frisch:
            fehlt = [x for x in rest if x["id"] in frei]
            aktiv = sum(1 for x in kal if im(x) and not x["entfallen"])
            if fehlt and (not E or (len(fehlt) > 10 and len(fehlt) > aktiv // 2)):
                rep["unsicher"], fehlt = len(fehlt), []       # Kalender kam unvollständig an: nichts als entfallen markieren
            t, tun = now(), []
            for e, r, wie in paar:
                if r["quelle"] != "kalender" and not e["kid"]:
                    continue                                   # selbst angelegter Termin, der auch im Kalender steht
                neu = {"beginn": e["beginn"], "ende": e["ende"], "ort": e["ort"], "kal_key": e["key"], "entfallen": None}
                if r["quelle"] == "kalender" or wie != "gleich":
                    neu["titel"] = e["titel"]
                if e["kid"]:
                    neu["kalender_id"] = e["kid"]
                if all(r[k] == v for k, v in neu.items()):
                    continue
                if r["kal_key"] and r["kal_key"] != e["key"]:
                    alt = [x for x in _liste(r["frueher"]) if x not in (r["kal_key"], e["key"])]
                    neu["frueher"] = json.dumps((alt + [r["kal_key"]])[-10:], ensure_ascii=False)
                    rep["verschoben"].append((r["kal_key"], e["key"]))
                rep["wieder"] += bool(r["entfallen"])
                neu["geaendert"] = t
                r.update(neu)
                tun.append(("UPDATE termin SET %s WHERE id = ?" % ", ".join("%s = ?" % k for k in neu), list(neu.values()) + [r["id"]]))
            for x in fehlt:
                tun.append(("UPDATE termin SET entfallen = ?, geaendert = ? WHERE id = ?", [t, t, x["id"]]))
            frisch_neu = [e for e in E if not e.get("ok")]
            rep["neu"], rep["entfallen"] = len(frisch_neu), len(fehlt)
            if tun or frisch_neu:
                with _lock, self._tx():
                    # Kennungen erst lösen, dann setzen: getauschte Kennungen stoßen sonst an die Eindeutigkeit
                    for e, r, wie in paar:
                        if e["kid"]:
                            self.db.execute("UPDATE termin SET kalender_id = NULL WHERE kalender_id = ? AND id <> ? AND geloescht IS NULL", (e["kid"], r["id"]))
                    for sql, w in tun:
                        self.db.execute(sql, w)
                    for e in frisch_neu:
                        r = {"id": "ter-" + uuid.uuid4().hex[:8], "titel": e["titel"], "beginn": e["beginn"], "ende": e["ende"], "ort": e["ort"],
                             "kalender_id": e["kid"], "quelle": "kalender", "kal_key": e["key"], "erstellt": t, "geaendert": t, "nr": self._next_nr("termin")}
                        self.db.execute("INSERT INTO termin (%s) VALUES (%s)" % (", ".join(r), ", ".join("?" * len(r))), list(r.values()))
                        paar.append((e, dict(r, projekt_id=None, notiz="", frueher="", entfallen=None), "neu"))
                    teile = [("%d neu", rep["neu"]), ("%d verschoben oder umbenannt", len(rep["verschoben"])), ("%d entfallen", rep["entfallen"])]
                    if any(n for _, n in teile):
                        self._log("termin", "", "kalender", "Kalender abgeglichen: " + ", ".join(x % n for x, n in teile if n), None, None)
            if rep["mit_id"] or E:
                stand = json.dumps({"termine": len(E), "mit_id": rep["mit_id"], "unsicher": rep["unsicher"]})
                m = self.db.execute("SELECT v FROM meta WHERE k = 'kalender'").fetchone()
                if not m or m[0] != stand:
                    self.db.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('kalender', ?)", (stand,))
        out = {}
        for e, r, _ in paar:
            if r["quelle"] != "kalender":
                continue        # selbst angelegte Termine bringt die Termin-Notiz mit
            v = {"id": r["id"], "nr": "T-%s" % r["nr"], "projekt_id": r["projekt_id"], "projekt": self.name_of("projekt", r["projekt_id"]) if r["projekt_id"] else "",
                 "personen": [self.name_of("person", x) for x in self.teilnehmende(r["id"])], "notiz": r["notiz"], "frueher": _liste(r["frueher"])}
            for k in e["keys"]:
                out[k] = v
        return out, rep

    # Eingeplante Arbeits- und Vorbereitungszeiten (Kalender › „Einplanen“): Termine der Datenbank, ohne eigene Datei
    def bloecke(self):
        return [{"id": r["id"], "nr": "T-%s" % r["nr"], "date": r["beginn"][:10], "start": r["beginn"][11:16], "end": r["ende"][11:16], "title": r["titel"], "for_key": r["fuer"], "projekt": self.name_of("projekt", r["projekt_id"]) if r["projekt_id"] else "",
                 "status": "eingeplant"} for r in self.db.execute("SELECT * FROM termin WHERE quelle = 'block' AND geloescht IS NULL AND length(beginn) > 10 ORDER BY beginn")]

    def block_neu(self, datum, start, ende, titel, fuer="", projekt=""):
        titel = re.sub(r"^Arbeitsblock: ", "Arbeitsblock ", titel)        # so heißen alle, das Umbenennen des Projekts erkennt sie daran
        for b in self.bloecke():
            if (b["date"], b["start"], fold(b["title"])) == (datum, start, fold(clean_line(titel, 120))):
                return b["id"]
        with _lock:
            daten = {"titel": titel, "beginn": "%sT%s" % (datum, start), "ende": "%sT%s" % (datum, ende)}
            if projekt and any(r["name"] == projekt for r in self.rows("projekt")):
                daten["projekt"] = projekt
            rid = self.save("termin", daten, None, "Eingeplant: " + titel)
            self.db.execute("UPDATE termin SET quelle = 'block', fuer = ? WHERE id = ?", (fuer, rid))
            self.db.execute("UPDATE protokoll SET nachher = ? WHERE nr = (SELECT max(nr) FROM protokoll WHERE ref_id = ?)",
                            (json.dumps(self._snapshot("termin", rid), ensure_ascii=False), rid))
        return rid

    def termin_schluessel(self):
        """[(id, Schlüssel „Beginn|Titel“, frühere Schlüssel, mitbringen, erwarten, hinweise)] aller Termine."""
        return [(r["id"], r["kal_key"] or kal_schluessel(r["beginn"], r["titel"]) if r["quelle"] == "kalender" else kal_schluessel(r["beginn"], r["titel"]), _liste(r["frueher"]),
                 (r["mitbringen"], r["erwarten"], r["hinweise"]))
                for r in self.db.execute("SELECT * FROM termin WHERE geloescht IS NULL AND quelle <> 'block'")]

    def phase_vor_archiv(self, rid):
        """Status, den ein Projekt vor dem Pausieren oder Abschließen hatte (aus dem Protokoll). Ohne Eintrag: Beauftragt."""
        return project_status.before_pause(self.db, rid) or "Beauftragt"

    def fuer_umziehen(self, moves):
        for alt, neu in moves:
            self.db.execute("UPDATE termin SET fuer = ? WHERE fuer = ?", (neu, alt))

    def kalender_stand(self):
        m = self.db.execute("SELECT v FROM meta WHERE k = 'kalender'").fetchone()
        try:
            return json.loads(m[0]) if m else {}
        except ValueError:
            return {}

    @classmethod
    def probe(cls, root, copy_from=None):
        """Datenbank im Speicher für Probeläufe; mit copy_from eine Kopie der vorhandenen."""
        k = cls(root, "probe", path=":memory:")
        if copy_from is not None:
            src = sqlite3.connect(str(copy_from), timeout=15)
            src.backup(k.db)
            src.close()
            k.db.executescript(SCHEMA)
            k._numbers()
            k.db.create_function("fold", 1, fold, deterministic=True)
        return k

    def _tx(self):
        """Transaktion als Sicherungspunkt: verschachtelbar, bei Fehler wird nur dieser Teil zurückgerollt."""
        kern = self

        class T:
            def __enter__(self):
                kern._sp += 1
                self.name = "sp%d" % kern._sp
                self.aussen = not kern.db.in_transaction
                if self.aussen:      # gleich die Schreibsperre holen: App und Hintergrundlauf warten dann, statt mit „database is locked“ abzubrechen
                    kern.db.execute("BEGIN IMMEDIATE")
                kern.db.execute("SAVEPOINT " + self.name)

            def __exit__(self, et, ev, tb):
                if et:
                    kern.db.execute("ROLLBACK TO " + self.name)
                kern.db.execute("RELEASE " + self.name)
                kern._sp -= 1
                if self.aussen:
                    kern.db.execute("COMMIT")
                return False
        return T()

    def close(self):
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()

    # ------------------------------------------------------------------ Lesen
    def rows(self, typ, deleted=False):
        self._typ(typ)
        sql = "SELECT * FROM %s%s ORDER BY %s COLLATE NOCASE" % (typ, "" if deleted else " WHERE geloescht IS NULL",
                                                                "beginn" if typ == "termin" else "name")
        return [dict(r) for r in self.db.execute(sql)]

    def get(self, typ, rid):
        self._typ(typ)
        r = self.db.execute("SELECT * FROM %s WHERE id = ?" % typ, (rid,)).fetchone()
        return dict(r) if r else None

    def find(self, name, typ=None, deleted=False):
        """Datensatz über ID, Namen oder Alias. Gibt (typ, row) oder (None, None)."""
        name = link_name(name)
        if not name:
            return None, None
        types = [typ] if typ else list(TYPES)
        mn = NR_RE.match(name)
        if mn:
            t = next(k for k, v in NR_PRE.items() if v == mn.group(1).upper())
            if t in types:
                r = self.db.execute("SELECT * FROM %s WHERE nr = ?" % t, (int(mn.group(2)),)).fetchone()
                if r and (deleted or not r["geloescht"]):
                    return t, dict(r)
        for t in types:
            r = self.get(t, name)
            if r and (deleted or not r["geloescht"]):
                return t, r
        for t in types:
            col = "titel" if t == "termin" else "name"
            r = self.db.execute("SELECT * FROM %s WHERE fold(%s) = ? %s ORDER BY geloescht IS NOT NULL" % (t, col, "" if deleted else "AND geloescht IS NULL"),
                                (fold(name),)).fetchone()
            if r:
                return t, dict(r)
        for t in types:
            a = self.db.execute("SELECT ref_id FROM alias WHERE fold(name) = ? AND typ = ?", (fold(name), t)).fetchone()
            if a:
                r = self.get(t, a["ref_id"])
                if r and (deleted or not r["geloescht"]):
                    return t, r
        return None, None

    def aliases(self, rid):
        return [r["name"] for r in self.db.execute("SELECT name FROM alias WHERE ref_id = ? ORDER BY name", (rid,))]

    def name_of(self, typ, rid, deleted=False):
        r = self.get(typ, rid) if rid else None
        return (r["titel"] if typ == "termin" else r["name"]) if r and (deleted or not r["geloescht"]) else ""

    def beteiligte(self, pid):
        return [r["person_id"] for r in self.db.execute(
            "SELECT b.person_id FROM beteiligt b JOIN person p ON p.id = b.person_id WHERE b.projekt_id = ? AND p.geloescht IS NULL ORDER BY p.name", (pid,))]

    def teilnehmende(self, tid):
        return [r["person_id"] for r in self.db.execute(
            "SELECT t.person_id FROM teilnahme t JOIN person p ON p.id = t.person_id WHERE t.termin_id = ? AND p.geloescht IS NULL ORDER BY p.name", (tid,))]

    def weitere(self, pid):
        """Weitere Organisationen einer Person neben der Hauptorganisation: [(organisation_id, name, funktion)]."""
        return [(r["organisation_id"], r["name"], r["funktion"]) for r in self.db.execute(
            "SELECT z.organisation_id, o.name, z.funktion FROM zugehoerig z JOIN organisation o ON o.id = z.organisation_id "
            "WHERE z.person_id = ? AND o.geloescht IS NULL ORDER BY o.name COLLATE NOCASE", (pid,))]

    def _projekt_datei(self, rid, name):
        """Dateiname der Projektnotiz als Linkziel. Nach dem Umbenennen in der Datenbank heißt die Datei noch wie vorher."""
        pfad = (self.get("projekt", rid) or {}).get("notiz_pfad")
        return Path(pfad).stem if pfad else "! " + name

    def view(self, typ, row):
        """Datensatz in der Form von FIELDS (Verweise als Namen) – für Formulare, CSV und Spiegel."""
        out = {}
        for f, kind, _, _ in FIELDS[typ]:
            if f == "alias":
                out[f] = self.aliases(row["id"])
            elif f == "organisation":
                out[f] = self.name_of("organisation", row.get("organisation_id"))
            elif f == "weitere":
                out[f] = [n + (": " + fu if fu else "") for _, n, fu in self.weitere(row["id"])]
            elif f == "kunde":
                out[f] = self.name_of("organisation", row.get("kunde_id"))
            elif f == "projekt":
                out[f] = self.name_of("projekt", row.get("projekt_id"))
            elif f == "beteiligte":
                out[f] = [self.name_of("person", x) for x in self.beteiligte(row["id"])]
            elif f == "teilnehmende":
                out[f] = [self.name_of("person", x) for x in self.teilnehmende(row["id"])]
            elif f == "erkennung":
                out[f] = as_list(row.get("erkennung"))
            elif f == "phase":
                out[f] = project_status.label(row)
            else:
                out[f] = row.get(f) if row.get(f) is not None else ""
        out["geloescht"] = row.get("geloescht") or ""
        out["geaendert"] = row.get("geaendert") or ""
        out["nr"] = nr_label(typ, row)
        if typ == "termin":
            out["quelle"], out["entfallen"] = row.get("quelle") or "", row.get("entfallen") or ""
            out["kal_key"], out["aus_kalender"] = row.get("kal_key") or "", aus_kalender(row)
        return out

    # ------------------------------------------------------------------ Prüfen
    def _typ(self, typ):
        if typ not in TYPES:
            raise KernFehler("Unbekannter Typ: %s" % typ)

    def _name_owner(self, name, own_id=None):
        """Namen (und Aliasse) sind über alle Typen hinweg eindeutig, damit [[Name]] immer genau eins meint."""
        for t in ("organisation", "person", "projekt"):
            r = self.db.execute("SELECT * FROM %s WHERE fold(name) = ? AND geloescht IS NULL AND id IS NOT ?" % t,
                                (fold(name), own_id)).fetchone()
            if r:
                return t, r
        for a in self.db.execute("SELECT typ, ref_id FROM alias WHERE fold(name) = ? AND ref_id IS NOT ?", (fold(name), own_id)).fetchall():
            r = self.get(a["typ"], a["ref_id"])
            if r and not r["geloescht"]:
                return a["typ"], r
        return None, None

    def _name_taken(self, name, own_id=None):
        return self._name_owner(name, own_id)[0]

    def name_taken_text(self, name, own_id=None):
        """Meldung zu einem vergebenen Namen. Ein früherer Name steht in keiner Liste, deshalb nennt sie dann den heutigen."""
        t, r = self._name_owner(name, own_id)
        if t and fold(r["name"]) != fold(name):
            return "„%s“ ist ein früherer oder weiterer Name von „%s“ (%s). Entferne ihn dort unter „Auch bekannt als“, dann ist er wieder frei." % (name, r["name"], TYPE_LABELS[t])
        return "Den Namen „%s“ gibt es schon (als %s)." % (name, TYPE_LABELS[t]) if t else ""

    def _ref(self, typ, value, field):
        value = link_name(value)
        if not value:
            return None
        t, r = self.find(value, typ)
        if not r:
            raise KernFehler("%s: „%s“ gibt es noch nicht als %s. Bitte zuerst anlegen." % (LABELS.get(field, field), value, TYPE_LABELS[typ]))
        return r["id"]

    def _validate(self, typ, data, own_id=None):
        """Prüft und normalisiert. Gibt (spalten, aliasse|None, beziehungen|None)."""
        cols, links, al = {}, None, None
        known = {f for f, _, _, _ in FIELDS[typ]}
        unknown = [k for k in data if k not in known and k not in ("geloescht", "geaendert")]
        if unknown:
            raise KernFehler("Unbekannte Felder für %s: %s" % (typ, ", ".join(unknown)))
        for f, kind, req, _ in FIELDS[typ]:
            if f not in data or f == "id":
                continue
            v = data[f]
            if kind in ("text", "email", "datumzeit") or kind.startswith("auswahl"):
                v = clean_text(v) if f in MEHRZEILIG else clean_line(v, 120) if f == "titel" else (clean(trenn(v) if typ == "projekt" else v, 120) if f == "name" else clean_line(v, 300))
                if f in ("name", "titel") and len(v) == 1:
                    raise KernFehler("%s braucht mindestens zwei Zeichen" % LABELS.get(f, f))
                if kind == "email" and v and not EMAIL_RE.match(v):
                    raise KernFehler("E-Mail sieht nicht gültig aus: %s" % v)
                if kind.startswith("auswahl:") and v:
                    opts = kind.split(":", 1)[1].split("|")
                    if f == "phase":        # auch die Wörter älterer Versionen, „Pausiert“ lässt den Status stehen
                        cols.update(project_status.values(v, self.get(typ, own_id) if own_id else None) or {})
                        if "phase" in cols:
                            continue
                    hit = next((o for o in opts if o.lower() == v.lower()), None)
                    if not hit:
                        raise KernFehler("%s muss eins davon sein: %s" % (LABELS.get(f, f), ", ".join(ART_LABELS.get(o, o) for o in opts)))
                    v = hit
                if kind == "datumzeit" and v:
                    de = re.match(r"(\d{1,2})\.(\d{1,2})\.(\d{4})(?:[ T]+(\d{1,2}):(\d\d)(?::\d\d)?)?$", v)      # so speichert Excel eine exportierte CSV
                    if de:
                        v = "%s-%02d-%02d" % (de[3], int(de[2]), int(de[1])) + ("T%02d:%s" % (int(de[4]), de[5]) if de[4] else "")
                    v = v.replace(" ", "T")[:16]
                    try:
                        dt.datetime.fromisoformat(v) if len(v) > 10 else dt.date.fromisoformat(v)
                    except ValueError:
                        raise KernFehler("Datum nicht lesbar: %s (JJJJ-MM-TT oder JJJJ-MM-TTThh:mm)" % v)
                if req and not v:
                    raise KernFehler("Bitte „%s“ ausfüllen" % LABELS.get(f, f))
                cols[f] = v
            elif kind.startswith("verweis:"):
                col = {"organisation": "organisation_id", "kunde": "kunde_id", "projekt": "projekt_id"}[f]
                cols[col] = self._ref(kind.split(":")[1], v, f)
                if req and not cols[col]:
                    raise KernFehler("Bitte „%s“ ausfüllen" % LABELS.get(f, f))
            elif kind == "zuordnungen":     # „Organisation: Funktion“ (ein Doppelpunkt kommt in Namen nicht vor)
                links = {}
                for x in as_list(v):
                    on, _, fu = x.partition(":")
                    oid = self._ref("organisation", on, f)
                    if oid:
                        links[oid] = clean_line(fu, 120).replace(";", ",")
            elif kind.startswith("verweisliste:"):
                links = [self._ref("person", x, f) for x in as_list(v)]
            elif f == "alias":
                al = [clean(x, 120) for x in as_list(v) if clean(x, 120)]
            elif f == "erkennung":
                cols[f] = "; ".join(clean(x, 80) for x in as_list(v))
            elif kind == "pfad":
                v = str(v or "").replace("\\", "/").strip()
                if v and (".." in v.split("/") or v.startswith("/") or re.match(r"^[A-Za-z]:", v)):
                    raise KernFehler("Pfad muss relativ im Workplace-Ordner liegen: %s" % v)
                if v and not (v.lower().endswith(".md") and "/" in v and not v.startswith(("System/", "Organisationen/", "Personen/", "Termine/"))):
                    raise KernFehler("Die Projektnotiz muss eine .md-Datei im Projektordner sein: %s" % v)
                cols[f] = v or None
        name_col = "titel" if typ == "termin" else "name"
        if name_col in cols:
            if typ != "termin":         # ein Termintitel ist kein Dateiname und behält alle Zeichen
                cols[name_col] = clean(cols[name_col], 120)
                t = self.name_taken_text(cols[name_col], own_id)
                if t:
                    raise KernFehler(t + " Namen müssen eindeutig sein; ergänze z. B. den Ort.")
            if typ == "person" and len(cols["name"].split()) < 2:
                raise KernFehler("Bitte Vor- und Nachnamen eintragen")
        if al is not None:
            own = cols.get(name_col) or ((self.get(typ, own_id) or {}).get(name_col) if own_id else "") or ""
            al = [a for a in dict.fromkeys(al) if fold(a) != fold(own)]
        for a in al or []:
            t = self._name_taken(a, own_id)
            if t:
                raise KernFehler("Der weitere Name „%s“ gehört schon zu einem anderen Eintrag (%s)." % (a, TYPE_LABELS[t]))
        if typ == "termin" and cols.get("kalender_id") == "":
            cols["kalender_id"] = None
        if typ == "termin" and cols.get("ende"):
            beg = cols.get("beginn") or (self.get(typ, own_id) or {}).get("beginn") or ""
            if beg and cols["ende"] < beg:
                raise KernFehler("Das Ende liegt vor dem Beginn")
        nm = cols.get(name_col)
        if nm and typ != "termin" and nm.split(".")[0].upper() in WIN_RESERVED:
            raise KernFehler("„%s“ ist unter Windows als Dateiname reserviert. Bitte anders benennen." % nm)
        return cols, al, links

    # ------------------------------------------------------------------ Schreiben (alles mit Protokoll)
    def _log(self, typ, rid, aktion, text, vorher, nachher):
        self.db.execute("INSERT INTO protokoll (zeit, quelle, typ, ref_id, aktion, text, vorher, nachher) VALUES (?,?,?,?,?,?,?,?)",
                        (now(), self.quelle, typ, rid, aktion, text, json.dumps(vorher, ensure_ascii=False) if vorher is not None else None,
                         json.dumps(nachher, ensure_ascii=False) if nachher is not None else None))

    def _snapshot(self, typ, rid):
        r = self.get(typ, rid)
        if not r:
            return None
        r["_alias"] = self.aliases(rid)
        if typ == "person":       # nur wenn vorhanden: ältere Protokolleinträge kennen das Feld nicht und müssen vergleichbar bleiben
            w = [dict(x) for x in self.db.execute("SELECT organisation_id, funktion FROM zugehoerig WHERE person_id = ? ORDER BY organisation_id", (rid,))]
            if w:
                r["_weitere"] = w
        if typ == "projekt":
            r["_links"] = [dict(x) for x in self.db.execute("SELECT person_id, rolle FROM beteiligt WHERE projekt_id = ?", (rid,))]
        if typ == "termin":
            r["_links"] = [x["person_id"] for x in self.db.execute("SELECT person_id FROM teilnahme WHERE termin_id = ?", (rid,))]
        return r

    def _restore(self, typ, snap):
        rid = snap["id"]
        if typ == "projekt":
            snap = project_status.normal(snap, self.get(typ, rid))
        cols = {k: v for k, v in snap.items() if not k.startswith("_")}
        if self.get(typ, rid):
            self.db.execute("UPDATE %s SET %s WHERE id = ?" % (typ, ", ".join("%s = ?" % k for k in cols)), list(cols.values()) + [rid])
        else:
            self.db.execute("INSERT INTO %s (%s) VALUES (%s)" % (typ, ", ".join(cols), ", ".join("?" * len(cols))), list(cols.values()))
        self.db.execute("DELETE FROM alias WHERE ref_id = ?", (rid,))
        for a in snap.get("_alias") or []:
            self.db.execute("INSERT OR IGNORE INTO alias (name, typ, ref_id) VALUES (?,?,?)", (a, typ, rid))
        if typ == "person":
            self.db.execute("DELETE FROM zugehoerig WHERE person_id = ?", (rid,))
            for x in snap.get("_weitere") or []:
                if self.get("organisation", x["organisation_id"]):
                    self.db.execute("INSERT OR IGNORE INTO zugehoerig VALUES (?,?,?)", (rid, x["organisation_id"], x.get("funktion") or ""))
        if typ == "projekt":
            self.db.execute("DELETE FROM beteiligt WHERE projekt_id = ?", (rid,))
            for x in snap.get("_links") or []:
                if self.get("person", x["person_id"]):
                    self.db.execute("INSERT OR IGNORE INTO beteiligt VALUES (?,?,?)", (rid, x["person_id"], x.get("rolle") or ""))
            self._bloecke_benennen(typ, rid)
        if typ == "termin":
            self.db.execute("DELETE FROM teilnahme WHERE termin_id = ?", (rid,))
            for x in snap.get("_links") or []:
                if self.get("person", x):
                    self.db.execute("INSERT OR IGNORE INTO teilnahme VALUES (?,?)", (rid, x))

    def save(self, typ, data, rid=None, text=""):
        """Neu anlegen (rid=None) oder ändern. data in der Form von FIELDS. Gibt die ID."""
        self._typ(typ)
        data = dict(data or {})
        with _lock:
            old = self._snapshot(typ, rid) if rid else None
            if rid and (not old or old["geloescht"]):
                raise KernFehler("Datensatz nicht gefunden")
            if typ == "termin" and old and aus_kalender(old):
                for f in KAL_FELDER:
                    if f in data and clean_line(data[f]).replace(" ", "T") != clean_line(old[f]).replace(" ", "T"):
                        raise KernFehler("„%s“ kommt aus deinem Kalender. Bitte dort ändern, work/place übernimmt es." % LABELS[f])
                    data.pop(f, None)
            if not rid:
                for f, _, req, _ in FIELDS[typ]:
                    if req and f != "id" and not str(data.get(f) or "").strip():
                        if typ == "organisation" and f == "art":
                            data["art"] = "kontakt"
                            continue
                        if typ == "projekt" and f == "phase":
                            data["phase"] = "Idee"
                            continue
                        raise KernFehler("Bitte „%s“ ausfüllen" % LABELS.get(f, f))
            cols, al, links = self._validate(typ, data, rid)
            try:
              with self._tx():
                if rid:
                    cols["geaendert"] = now()
                    if typ == "termin":
                        cols["frueher"] = _frueher(old, cols.get("beginn", old["beginn"]), cols.get("titel", old["titel"]))
                    self.db.execute("UPDATE %s SET %s WHERE id = ?" % (typ, ", ".join("%s = ?" % k for k in cols)), list(cols.values()) + [rid])
                else:
                    rid = "%s-%s" % (PREFIX[typ], uuid.uuid4().hex[:8])
                    cols.update(id=rid, erstellt=now(), geaendert=now(), nr=self._next_nr(typ))
                    self.db.execute("INSERT INTO %s (%s) VALUES (%s)" % (typ, ", ".join(cols), ", ".join("?" * len(cols))), list(cols.values()))
                if al is not None:
                    self.db.execute("DELETE FROM alias WHERE ref_id = ?", (rid,))
                    for a in al:
                        self.db.execute("INSERT OR IGNORE INTO alias (name, typ, ref_id) VALUES (?,?,?)", (a, typ, rid))
                if typ == "person":
                    if links is not None:
                        self.db.execute("DELETE FROM zugehoerig WHERE person_id = ?", (rid,))
                        for oid, fu in links.items():
                            self.db.execute("INSERT INTO zugehoerig VALUES (?,?,?)", (rid, oid, fu))
                    self._haupt_ordnen(rid)
                elif links is not None:
                    tab, col = ("beteiligt", "projekt_id") if typ == "projekt" else ("teilnahme", "termin_id")
                    rollen = dict(self.db.execute("SELECT person_id, rolle FROM beteiligt WHERE projekt_id = ?", (rid,)).fetchall()) if typ == "projekt" else {}
                    self.db.execute("DELETE FROM %s WHERE %s = ?" % (tab, col), (rid,))
                    for pid in dict.fromkeys(x for x in links if x):
                        self.db.execute("INSERT OR IGNORE INTO %s (%s, person_id) VALUES (?,?)" % (tab, col), (rid, pid))
                    for pid, ro in rollen.items():      # die Rolle im Projekt gehört zur Person und bleibt, wenn die Liste neu gespeichert wird
                        if ro:
                            self.db.execute("UPDATE beteiligt SET rolle = ? WHERE projekt_id = ? AND person_id = ?", (ro, rid, pid))
                if old and typ != "termin" and fold(old["name"]) != fold(cols.get("name", old["name"])):
                    # Umbenennen: alter Name bleibt als weiterer Name, damit alte [[Verweise]] weiter stimmen
                    self.db.execute("INSERT OR IGNORE INTO alias (name, typ, ref_id) VALUES (?,?,?)", (old["name"], typ, rid))
                    self._bloecke_benennen(typ, rid)
                self._log(typ, rid, "geändert" if old else "angelegt", text or self._label(typ, rid), old, self._snapshot(typ, rid))
            except sqlite3.IntegrityError as ex:
                raise KernFehler("Nicht gespeichert, die Prüfung der Datenbank hat abgelehnt: %s" % ex)
        return rid

    def _bloecke_benennen(self, typ, rid):
        """Eingeplante Arbeitszeiten tragen den Projektnamen im Titel. Nach dem Umbenennen gilt überall der neue."""
        if typ != "projekt":
            return
        name = self.name_of("projekt", rid)
        for i, t in self.db.execute("SELECT id, titel FROM termin WHERE quelle = 'block' AND projekt_id = ? AND titel LIKE 'Arbeitsblock %'", (rid,)).fetchall():
            rest = t.split(" · ", 1)[1] if " · " in t else ""
            self.db.execute("UPDATE termin SET titel = ? WHERE id = ?", ("Arbeitsblock " + name + (" · " + rest if rest else ""), i))

    def _haupt_ordnen(self, rid):
        """Jede Person hat höchstens eine Hauptorganisation. Sie steht nicht zusätzlich bei den weiteren, und ohne
        Hauptorganisation rückt die erste weitere nach (mit ihrer Funktion, wenn sie eine hat)."""
        r = self.get("person", rid)
        if r["organisation_id"]:
            self.db.execute("DELETE FROM zugehoerig WHERE person_id = ? AND organisation_id = ?", (rid, r["organisation_id"]))
            return
        w = self.weitere(rid)
        if w:
            self.db.execute("UPDATE person SET organisation_id = ?, funktion = ? WHERE id = ?", (w[0][0], w[0][2] or r["funktion"], rid))
            self.db.execute("DELETE FROM zugehoerig WHERE person_id = ? AND organisation_id = ?", (rid, w[0][0]))

    def zuordnen(self, person, organisation, funktion=None, add=True):
        """Person einer Organisation zuordnen oder von ihr lösen. Gehört sie schon zu einer anderen, kommt die neue dazu.
        funktion gilt nur für diese Organisation (None = unverändert)."""
        _, pe = self.find(person, "person")
        _, o = self.find(organisation, "organisation")
        if not pe or not o:
            raise KernFehler("Person oder Organisation nicht gefunden")
        w = {oid: fu for oid, _, fu in self.weitere(pe["id"])}
        fu = clean_line(funktion, 120).replace(";", ",") if funktion is not None else None
        haupt = pe["organisation_id"] if self.name_of("organisation", pe["organisation_id"]) else None
        d = {}
        if add and haupt in (None, o["id"]):
            if haupt is None:
                d["organisation"] = o["id"]
            if fu is not None:
                d["funktion"] = fu
        elif add:
            w[o["id"]] = fu if fu is not None else w.get(o["id"], "")
        elif haupt == o["id"]:
            d["organisation"] = ""
        else:
            w.pop(o["id"], None)
        d["weitere"] = ["%s: %s" % (oid, f) for oid, f in w.items()]
        return self.save("person", d, pe["id"], "%s %s %s" % (pe["name"], "gehört zu" if add else "gehört nicht mehr zu", o["name"]))

    def _label(self, typ, rid):
        return "%s %s" % (typ.capitalize(), self.name_of(typ, rid) or rid)

    def link(self, projekt, person, add=True, rolle=""):
        _, p = self.find(projekt, "projekt")
        _, pe = self.find(person, "person")
        if not p or not pe:
            raise KernFehler("Projekt oder Person nicht gefunden")
        with _lock, self._tx():
            old = self._snapshot("projekt", p["id"])
            if add:
                self.db.execute("INSERT OR IGNORE INTO beteiligt VALUES (?,?,?)", (p["id"], pe["id"], rolle))
            else:
                self.db.execute("DELETE FROM beteiligt WHERE projekt_id = ? AND person_id = ?", (p["id"], pe["id"]))
            self.db.execute("UPDATE projekt SET geaendert = ? WHERE id = ?", (now(), p["id"]))
            self._log("projekt", p["id"], "geändert", "%s %s %s" % (pe["name"], "beteiligt an" if add else "nicht mehr beteiligt an", p["name"]),
                      old, self._snapshot("projekt", p["id"]))
        return p["id"]

    def rolle(self, projekt, person, rolle=""):
        """Rolle einer Person in einem Projekt setzen (leer = wieder aus der Funktion lesen). Trägt die Person bei Bedarf als beteiligt ein."""
        _, p = self.find(projekt, "projekt")
        _, pe = self.find(person, "person")
        if not p or not pe:
            raise KernFehler("Projekt oder Person nicht gefunden")
        rolle = re.sub(r"\s+", " ", str(rolle or "")).strip()[:60]
        with _lock, self._tx():
            old = self._snapshot("projekt", p["id"])
            self.db.execute("INSERT OR IGNORE INTO beteiligt VALUES (?,?,?)", (p["id"], pe["id"], rolle))
            self.db.execute("UPDATE beteiligt SET rolle = ? WHERE projekt_id = ? AND person_id = ?", (rolle, p["id"], pe["id"]))
            self.db.execute("UPDATE projekt SET geaendert = ? WHERE id = ?", (now(), p["id"]))
            self._log("projekt", p["id"], "geändert", "Rolle von %s in %s: %s" % (pe["name"], p["name"], rolle or "aus der Funktion"),
                      old, self._snapshot("projekt", p["id"]))
        return p["id"]

    def users(self, typ, rid):
        """Wer verweist noch auf diesen Datensatz? Für die Warnung vor dem Löschen."""
        if typ == "organisation":
            return ([("Projekt", r["name"]) for r in self.db.execute("SELECT name FROM projekt WHERE kunde_id = ? AND geloescht IS NULL ORDER BY name", (rid,))] +
                    [("Person", r["name"]) for r in self.db.execute("SELECT name FROM person WHERE geloescht IS NULL AND (organisation_id = ? OR id IN "
                                                                     "(SELECT person_id FROM zugehoerig WHERE organisation_id = ?)) ORDER BY name", (rid, rid))] +
                    [("Auftrag", r["name"]) for r in self.db.execute("SELECT c.name FROM contract c JOIN projekt p ON p.id = c.projekt_id WHERE c.client_id = ? AND c.deleted IS NULL "
                                                                     "AND p.geloescht IS NULL ORDER BY c.name", (rid,))] +
                    [("Nachweis", r["name"]) for r in self.db.execute("SELECT name FROM evidence WHERE organisation_id = ? AND deleted IS NULL ORDER BY name", (rid,))])
        if typ == "projekt":
            return ([("Termin", r["titel"]) for r in self.db.execute("SELECT titel FROM termin WHERE projekt_id = ? AND geloescht IS NULL", (rid,))] +
                    [("Arbeitspaket", r["name"]) for r in self.db.execute("SELECT name FROM work_package WHERE projekt_id = ? AND deleted IS NULL ORDER BY position", (rid,))])
        if typ == "person":
            return [("Arbeitspaket", n) for n in project_plan.packages_of(self, rid)] + [("Buchung", n) for n in project_plan.booked_in(self, rid)]
        return []

    def _not_in_use(self, typ, old):
        """Verständliche Meldung, wenn an einer Organisation oder Person noch etwas hängt."""
        used = self.users(typ, old["id"]) if typ in ("organisation", "person") else []
        liste = lambda L: ", ".join(L[:6]) + (" und %d weitere" % (len(L) - 6) if len(L) > 6 else "")
        packs, booked = ([n for a, n in used if a == x] for x in ("Arbeitspaket", "Buchung"))
        if packs:
            raise KernFehler("„%s“ ist noch für offene Arbeitspakete verantwortlich: %s. Bitte sie zuerst im Fenster „Projektmanagement“ jemand anderem geben." % (
                old["name"], liste(["„%s“" % n for n in packs])))
        if booked:
            raise KernFehler("„%s“ hat gebuchte Stunden in %s und bleibt deshalb erhalten. Bitte stattdessen beim Kontakt den Status „ehemalig“ wählen." % (old["name"], liste(["„%s“" % n for n in booked])))
        if used:
            raise KernFehler("„%s“ hat noch %s. Bitte diese zuerst einer anderen Organisation zuordnen oder löschen. Soll die Organisation nur nicht mehr aktiv sein, wähl beim Kunden den Status „Ehemalig“." % (
                old["name"], liste(["%s %s" % u for u in used])))

    def delete(self, typ, rid, text="", force=False):
        """Nur markieren. Verweise anderer Datensätze bleiben stehen und lassen sich mit Rückgängig wieder herstellen.
        Eine Organisation mit Projekten oder Personen wird nur mit force gelöscht (sonst kommt eine verständliche Meldung)."""
        with _lock, self._tx():
            old = self._snapshot(typ, rid)
            if not old or old["geloescht"]:
                raise KernFehler("Datensatz nicht gefunden")
            if typ == "termin" and aus_kalender(old) and not old["entfallen"]:
                raise KernFehler("Dieser Termin kommt aus deinem Kalender. Bitte dort löschen, work/place markiert ihn dann als entfallen.")
            if not force:
                self._not_in_use(typ, old)
            if not text:
                text = "Gelöscht: " + self._label(typ, rid)
            self.db.execute("UPDATE %s SET geloescht = ?, geaendert = ? WHERE id = ?" % typ, (now(), now(), rid))
            self._log(typ, rid, "gelöscht", text or self._label(typ, rid), old, self._snapshot(typ, rid))

    def restore(self, typ, rid):
        """Gelöschten Datensatz zurückholen (Name muss noch frei sein)."""
        with _lock, self._tx():
            old = self._snapshot(typ, rid)
            if not old or not old["geloescht"]:
                raise KernFehler("Datensatz ist nicht gelöscht")
            if typ != "termin" and self._name_taken(old["name"], rid):
                raise KernFehler("Der Name „%s“ ist inzwischen anders vergeben." % old["name"])
            self._aliases_free(old.get("_alias"), rid)
            self.db.execute("UPDATE %s SET geloescht = NULL, geaendert = ? WHERE id = ?" % typ, (now(), rid))
            self._log(typ, rid, "wiederhergestellt", self._label(typ, rid), old, self._snapshot(typ, rid))

    def _aliases_free(self, names, rid):
        for a in names or []:
            if self._name_taken(a, rid):
                raise KernFehler("Der weitere Name „%s“ gehört inzwischen zu einem anderen Datensatz." % a)

    def undo(self, nr):
        with _lock:
            r = self.db.execute("SELECT * FROM protokoll WHERE nr = ?", (int(nr),)).fetchone()
            if not r:
                raise KernFehler("Eintrag nicht gefunden")
            if r["zurueck"]:
                raise KernFehler("Schon zurückgenommen")
            if r["typ"] == project_plan.LOG_TYPE and r["vorher"]:
                return project_plan.undo(self, r)
            if r["typ"] not in TYPES or not r["ref_id"]:
                raise KernFehler("Dieser Eintrag lässt sich hier nicht zurücknehmen")
            cur = self._snapshot(r["typ"], r["ref_id"])
            after = json.loads(r["nachher"]) if r["nachher"] else None
            neben = ("geaendert", "notiz_pfad", "frueher")      # den Pfad pflegt der Abgleich, er ist keine Änderung des Menschen
            if r["typ"] == "termin" and cur and aus_kalender(cur):
                neben += KAL_NEBEN                    # seitdem im Kalender verschoben: das stört das Zurücknehmen nicht
            # Einträge aus älteren Versionen kennen neue Spalten nicht: fehlend und leer ist dasselbe
            sicht = lambda d: {k: v for k, v in dict(d, **({"phase": project_status.label(d), "paused": ""} if "phase" in d else {})).items() if k not in neben and v not in (None, "")}
            if after and cur and sicht(cur) != sicht(after):
                raise KernFehler("Seitdem hat sich der Datensatz wieder geändert. Nimm zuerst die späteren Änderungen zurück.")
            with self._tx():
                if r["aktion"] == "zusammengeführt":
                    self._trennen(json.loads(r["vorher"]))
                elif r["vorher"]:
                    before = json.loads(r["vorher"])
                    if cur and "notiz_pfad" in before:
                        before["notiz_pfad"] = cur["notiz_pfad"]
                    if r["typ"] == "termin" and cur and aus_kalender(cur):
                        before.update({k: cur[k] for k in KAL_NEBEN})
                    if not before.get("geloescht"):
                        nm = before.get("titel" if r["typ"] == "termin" else "name")
                        if r["typ"] != "termin" and self._name_taken(nm, r["ref_id"]):
                            raise KernFehler("Der Name „%s“ ist inzwischen anders vergeben." % nm)
                        self._aliases_free(before.get("_alias"), r["ref_id"])
                    if r["typ"] == "termin" and cur and not aus_kalender(cur):
                        before["frueher"] = _frueher(cur, before["beginn"], before["titel"])
                    if before.get("geloescht") and cur and not cur["geloescht"]:      # ein Zurückholen zurücknehmen löscht wieder
                        self._not_in_use(r["typ"], cur)
                    self._restore(r["typ"], before)
                else:   # war neu angelegt: zurücknehmen = als gelöscht markieren
                    self._not_in_use(r["typ"], cur)
                    self.db.execute("UPDATE %s SET geloescht = ? WHERE id = ?" % r["typ"], (now(), r["ref_id"]))
                self.db.execute("UPDATE protokoll SET zurueck = ? WHERE nr = ?", (now(), r["nr"]))
                self._log(r["typ"], r["ref_id"], "zurückgenommen", "Zurückgenommen: " + r["text"], cur, self._snapshot(r["typ"], r["ref_id"]))

    # ------------------------------------------------------------------ Doppelte Personen
    def zusammenfuehren(self, weg, bleibt):
        """Zwei Einträge meinen dieselbe Person: Alles von „weg“ wandert zu „bleibt“. Leere Felder werden gefüllt, vorhandene
        bleiben stehen. Die alte Schreibweise wird ein weiterer Name von „bleibt“. Damit zeigen alte [[Verweise]] und Diktate
        auf die richtige Person, und der falsch geschriebene Name entsteht nicht noch einmal. Ein Protokolleintrag, mit
        „Rückgängig“ vollständig zurücknehmbar."""
        _, w = self.find(weg, "person")
        _, b = self.find(bleibt, "person")
        if not w or not b:
            raise KernFehler("Person nicht gefunden: %s" % (bleibt if w else weg))
        if w["id"] == b["id"]:
            raise KernFehler("Das ist schon derselbe Eintrag.")
        with _lock, self._tx():
            alt_b, alt_w = self._snapshot("person", b["id"]), self._snapshot("person", w["id"])
            haupt = b["organisation_id"] if self.name_of("organisation", b["organisation_id"]) else None
            haupt_w = w["organisation_id"] if self.name_of("organisation", w["organisation_id"]) else None
            neu = {f: w[f] for f in ("email", "telefon") if not b[f] and w[f]}
            if not haupt and haupt_w:
                neu["organisation_id"] = haupt_w
            if not b["funktion"] and w["funktion"] and haupt in (None, haupt_w):
                neu["funktion"] = w["funktion"]
            notiz = [x.strip() for x in (b["notiz"], w["notiz"]) if x.strip()]
            if len(notiz) == 2 and notiz[1] in notiz[0]:
                notiz.pop()
            neu["notiz"] = "\n\n".join(notiz)
            neu["geaendert"] = now()
            self.db.execute("UPDATE person SET %s WHERE id = ?" % ", ".join("%s = ?" % f for f in neu), list(neu.values()) + [b["id"]])
            weitere = [(oid, fu) for oid, _, fu in self.weitere(w["id"])] + ([(haupt_w, w["funktion"])] if haupt and haupt_w and haupt_w != haupt else [])
            for oid, fu in weitere:
                self.db.execute("INSERT OR IGNORE INTO zugehoerig VALUES (?,?,?)", (b["id"], oid, fu))
            self.db.execute("DELETE FROM zugehoerig WHERE person_id = ?", (w["id"],))
            self._haupt_ordnen(b["id"])
            zog = {"beteiligt": [], "teilnahme": [], "aufgabe": []}
            for x in self.db.execute("SELECT projekt_id, rolle FROM beteiligt WHERE person_id = ?", (w["id"],)).fetchall():
                da = self.db.execute("SELECT rolle FROM beteiligt WHERE projekt_id = ? AND person_id = ?", (x["projekt_id"], b["id"])).fetchone()
                zog["beteiligt"].append([x["projekt_id"], x["rolle"], da["rolle"] if da else None])
                if da and not da["rolle"] and x["rolle"]:
                    self.db.execute("UPDATE beteiligt SET rolle = ? WHERE projekt_id = ? AND person_id = ?", (x["rolle"], x["projekt_id"], b["id"]))
                self.db.execute("INSERT OR IGNORE INTO beteiligt VALUES (?,?,?)", (x["projekt_id"], b["id"], x["rolle"]))
            for x in self.db.execute("SELECT termin_id FROM teilnahme WHERE person_id = ?", (w["id"],)).fetchall():
                da = self.db.execute("SELECT 1 FROM teilnahme WHERE termin_id = ? AND person_id = ?", (x["termin_id"], b["id"])).fetchone()
                zog["teilnahme"].append([x["termin_id"], bool(da)])
                self.db.execute("INSERT OR IGNORE INTO teilnahme VALUES (?,?)", (x["termin_id"], b["id"]))
            zog["aufgabe"] = [x["nr"] for x in self.db.execute("SELECT nr FROM aufgabe WHERE person_id = ?", (w["id"],)).fetchall()]
            self.db.execute("UPDATE aufgabe SET person_id = ? WHERE person_id = ?", (b["id"], w["id"]))
            zog["plan"] = project_plan.move_person(self, w["id"], b["id"])
            for t in ("beteiligt", "teilnahme"):
                self.db.execute("DELETE FROM %s WHERE person_id = ?" % t, (w["id"],))
            self.db.execute("DELETE FROM alias WHERE ref_id = ?", (w["id"],))
            self.db.execute("UPDATE person SET geloescht = ?, geaendert = ? WHERE id = ?", (now(), now(), w["id"]))
            for a in [w["name"]] + alt_w["_alias"]:
                if fold(a) != fold(b["name"]):
                    self.db.execute("INSERT OR IGNORE INTO alias (name, typ, ref_id) VALUES (?,?,?)", (a, "person", b["id"]))
            self._log("person", b["id"], "zusammengeführt", "%s mit %s zusammengeführt" % (w["name"], b["name"]),
                      dict(alt_b, _merge={"weg": alt_w, "zog": zog}), self._snapshot("person", b["id"]))
        return b["id"]

    def _trennen(self, vorher):
        """Zusammenführen zurücknehmen: beide Personen und ihre Projekte, Termine und Aufgaben wie vorher."""
        m = vorher.pop("_merge")
        b, w, zog = vorher["id"], m["weg"]["id"], m["zog"]
        if not (self.get("person", w) or {}).get("geloescht"):
            raise KernFehler("Der zusammengeführte Eintrag wurde inzwischen wiederhergestellt.")
        self._restore("person", vorher)
        for n in [m["weg"]["name"]] + list(m["weg"].get("_alias") or []):
            if self._name_taken(n, w):
                raise KernFehler("Der Name „%s“ ist inzwischen anders vergeben." % n)
        self._restore("person", m["weg"])
        for pid, rolle_w, rolle_b in zog["beteiligt"]:
            if not self.get("projekt", pid):
                continue
            if rolle_b is None:
                self.db.execute("DELETE FROM beteiligt WHERE projekt_id = ? AND person_id = ?", (pid, b))
            else:
                self.db.execute("UPDATE beteiligt SET rolle = ? WHERE projekt_id = ? AND person_id = ?", (rolle_b, pid, b))
            self.db.execute("INSERT OR IGNORE INTO beteiligt VALUES (?,?,?)", (pid, w, rolle_w))
        for tid, da in zog["teilnahme"]:
            if not self.get("termin", tid):
                continue
            if not da:
                self.db.execute("DELETE FROM teilnahme WHERE termin_id = ? AND person_id = ?", (tid, b))
            self.db.execute("INSERT OR IGNORE INTO teilnahme VALUES (?,?)", (tid, w))
        for nr in zog["aufgabe"]:
            self.db.execute("UPDATE aufgabe SET person_id = ? WHERE nr = ? AND person_id = ?", (w, nr, b))
        project_plan.move_person_back(self, zog.get("plan") or [], w, b)

    def doppelte(self):
        """Personen, die vermutlich nur verschieden geschrieben sind: [(weg, bleibt)] als Zeilen, der vollständigere Eintrag bleibt."""
        P = self.rows("person")
        voll = lambda p: sum(bool(p[f]) for f in ("organisation_id", "funktion", "email", "telefon", "notiz"))
        belegt = lambda p: p["organisation_id"] or p["funktion"] or p["email"]
        out, first = [], {}       # nur gleiche Vornamen vergleichen, jeder mit jedem dauert bei 1.500 Kontakten Sekunden
        for i, p in enumerate(P):
            first.setdefault(name_parts(p["name"])[0], []).append(i)
        for i, a in enumerate(P):
            for b in (P[n] for n in first[name_parts(a["name"])[0]] if n > i):
                if namen_aehnlich(a["name"], b["name"], leer=not (belegt(a) and belegt(b)),
                                  gleiche_org=bool(a["organisation_id"]) and a["organisation_id"] == b["organisation_id"]):
                    out.append((a, b) if voll(a) < voll(b) else (b, a))
        return out

    def neu_pruefen(self, name):
        """Vor dem Anlegen durch die KI: Gab es den Namen schon (gelöscht), oder gibt es eine fast gleich geschriebene Person?"""
        r = self.db.execute("SELECT id FROM person WHERE fold(name) = ? AND geloescht IS NOT NULL", (fold(link_name(name)),)).fetchone()
        if r:
            raise KernFehler("„%s“ wurde in der App gelöscht und wird nicht von selbst neu angelegt. Hat die Nutzerin oder der Nutzer "
                             "ausdrücklich darum gebeten, dann mit \"trotzdem\": true." % name)
        for p in self.rows("person"):
            if namen_aehnlich(name, p["name"], leer=True):
                raise KernFehler("Es gibt schon „%s“. Gemeint ist vermutlich diese Person (Hörfehler oder Tippfehler). Ist es wirklich "
                                 "jemand anderes, dann mit \"trotzdem\": true." % p["name"])

    def hinweise_add(self, notes):
        """Hinweise aus Abgleichen dauerhaft merken (die Datenprüfung zeigt sie), höchstens 50."""
        if not notes:
            return
        old = self.hinweise()
        stamp = now()[:16].replace("T", " ")
        new = [dict(n, zeit=stamp) for n in notes]
        keep = [o for o in old if not any(o.get("text") == n.get("text") for n in new)]
        self.db.execute("INSERT OR REPLACE INTO meta VALUES ('hinweise', ?)", (json.dumps((keep + new)[-50:], ensure_ascii=False),))

    def hinweise(self):
        r = self.db.execute("SELECT v FROM meta WHERE k = 'hinweise'").fetchone()
        try:
            return json.loads(r["v"]) if r else []
        except ValueError:
            return []

    def hinweise_clear(self):
        self.db.execute("DELETE FROM meta WHERE k = 'hinweise'")

    def hiess(self, name, typ):
        """Heutiger Name eines Eintrags, der laut Protokoll einmal so hieß (z. B. nach einer zurückgenommenen Umbenennung), sonst ""."""
        such = json.dumps({"name": link_name(name)}, ensure_ascii=False)[1:-1]
        for r in self.db.execute("SELECT ref_id FROM protokoll WHERE typ = ? AND ref_id != '' AND "
                                 "(instr(vorher, ?) > 0 OR instr(nachher, ?) > 0) ORDER BY nr DESC", (typ, such, such)).fetchall():
            row = self.get(typ, r["ref_id"])
            if row and not row["geloescht"]:
                return row["name"]
        return ""

    def protokoll(self, limit=100):
        """Jüngste Einträge zuerst; „geht“ sagt, ob sich der Eintrag hier zurücknehmen lässt."""
        out = []
        for r in self.db.execute("SELECT nr, zeit, quelle, typ, ref_id, aktion, text, zurueck, vorher FROM protokoll WHERE typ <> 'aufgabe' OR nachher IS NULL ORDER BY nr DESC LIMIT ?", (limit,)):
            r = dict(r)
            v = r.pop("vorher")
            if r["typ"] == "aufgabe":
                v = json.loads(v or "{}") or {}
                r["geht"] = bool(v.get("papierkorb")) or v.get("spalte") is not None
            else:
                r["geht"] = r["typ"] in TYPES + (project_plan.LOG_TYPE,) and bool(r["ref_id"]) and r["aktion"] not in ("zurückgenommen",) + project_plan.FINAL
            out.append(r)
        return out

    def aufgabe_protokoll(self, tid, aktion, text, papierkorb="", spalte=None):
        """Änderung an einer Aufgabe ins Protokoll. Zurücknehmen geht über die Kopie im Papierkorb, die Spalte über den alten Wert."""
        with _lock, self._tx():
            self._log("aufgabe", tid, aktion, text[:300], {"papierkorb": papierkorb or "", "spalte": spalte}, None)

    def protokoll_eintrag(self, nr):
        r = self.db.execute("SELECT * FROM protokoll WHERE nr = ?", (nr,)).fetchone()
        return dict(r, vorher=json.loads(r["vorher"]) if r["vorher"] else None) if r else None

    def protokoll_zurueck(self, nr):
        self.db.execute("UPDATE protokoll SET zurueck = ? WHERE nr = ?", (now(), nr))

    # ------------------------------------------------------------------ Prüfung
    def pruefen(self):
        """Was die Datenbank nicht schon selbst verhindert: beschädigte Datei, Verweise auf gelöschte Datensätze, Projekte ohne Kunde."""
        out = []
        heil = [x[0] for x in self.db.execute("PRAGMA integrity_check(5)")]
        if heil != ["ok"]:
            out.append({"art": "db", "text": "Die Datenbankdatei ist beschädigt: %s" % "; ".join(heil)[:200], "id": ""})
        n = len(self.db.execute("PRAGMA foreign_key_check").fetchall())
        if n:
            out.append({"art": "db", "text": "%d Verweise in der Datenbank zeigen auf Einträge, die es nicht gibt" % n, "id": ""})
        for p in self.rows("person"):
            if p["organisation_id"] and not self.name_of("organisation", p["organisation_id"]):
                out.append({"art": "leer", "text": "Person %s gehört zu einer gelöschten Organisation" % p["name"], "id": p["id"]})
        for p in self.rows("projekt"):
            if not self.name_of("organisation", p["kunde_id"]):
                out.append({"art": "ohne", "text": "Projekt %s hat keinen (gültigen) Kunden" % p["name"], "id": p["id"]})
        for t in self.rows("termin"):
            if t["projekt_id"] and not self.name_of("projekt", t["projekt_id"]):
                out.append({"art": "leer", "text": "Termin %s gehört zu einem gelöschten Projekt" % t["titel"], "id": t["id"]})
            if t["entfallen"] and (t["projekt_id"] or t["notiz"] or self.teilnehmende(t["id"])):
                out.append({"art": "entfallen", "text": "%s am %s steht nicht mehr im Kalender, hat aber Angaben von dir" % (t["titel"], t["beginn"][:16].replace("T", " ")), "id": t["id"]})
        return out + project_plan.problems(self)

    # ------------------------------------------------------------------ CSV
    def export_csv(self, typ, deleted=False):
        buf = io.StringIO()
        cols = [f for f, _, _, _ in FIELDS[typ]]
        w = csv.writer(buf, delimiter=";", quoting=csv.QUOTE_MINIMAL)
        w.writerow(cols)
        for r in self.rows(typ, deleted):
            v = self.view(typ, r)
            w.writerow([_cell("; ".join(v[c]) if isinstance(v[c], list) else v[c]) for c in cols])
        return "﻿" + buf.getvalue()     # BOM: Excel erkennt so UTF-8

    def import_csv(self, typ, text, apply=False):
        """Liest CSV (Semikolon oder Komma). Zeilen mit ID ändern genau diesen Datensatz, Zeilen ohne ID legen neu an,
        außer der Name passt eindeutig zu einem vorhandenen (dann ändern). Leere Zellen lassen Felder unverändert.
        Ohne apply nur Probelauf: nichts wird geschrieben, es kommt nur der Bericht."""
        self._typ(typ)
        text = text.lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n")
        first, _, after = text.partition("\n")
        m = re.match(r"^sep=(.)\s*$", first.strip(), re.I)      # Excel schreibt manchmal „sep=;“ in die erste Zeile
        if m:
            text, delim = after, m.group(1)
        else:
            heads = first
            delim = max((";", ",", "\t"), key=lambda d: heads.count(d)) if any(d in heads for d in ";,\t") else ";"
        rd = csv.DictReader(io.StringIO(text), delimiter=delim)
        known = [f for f, _, _, _ in FIELDS[typ]]
        heads = [h.strip().lower() for h in (rd.fieldnames or [])]
        unknown = [h for h in heads if h and h not in known]
        rep = {"typ": typ, "neu": 0, "geaendert": 0, "gleich": 0, "fehler": [], "unbekannte_spalten": unknown, "angewendet": bool(apply),
               "zeilen": []}
        seen = {}
        name_col = "titel" if typ == "termin" else "name"
        if name_col not in heads and "id" not in heads:
            raise KernFehler("Die CSV braucht mindestens die Spalte „%s“ oder „id“. Erwartet: %s" % (name_col, ", ".join(known)))
        with _lock:
            n = 2 if m else 1       # Zeilennummern wie in Excel (Kopfzeile = 1, mit „sep=“-Zeile eins mehr)
            if True:
                for row in rd:
                    n += 1
                    row = {(k or "").strip().lower(): _uncell((v or "").strip()) for k, v in row.items()
                           if k and isinstance(k, str) and k.strip().lower() in known and isinstance(v, str)}
                    data = {k: v for k, v in row.items() if v != "" and k != "id"}
                    if not data and not row.get("id"):
                        continue
                    try:
                        rid = row.get("id") or None
                        if rid and not self.get(typ, rid):
                            raise KernFehler("ID %s gibt es nicht" % rid)
                        if not rid and data.get(name_col) and typ != "termin":
                            _, hit = self.find(data[name_col], typ)
                            rid = hit["id"] if hit else None
                        keys = [x for x in (rid, ("neu:" + fold(data.get(name_col, ""))) if typ != "termin" and data.get(name_col) else None) if x]
                        dup = next((seen[x] for x in keys if x in seen), None)
                        if dup:
                            raise KernFehler("betrifft denselben Datensatz wie Zeile %d, nicht übernommen" % dup)
                        for x in keys:
                            seen[x] = n
                        label = data.get(name_col) or (self.get(typ, rid) or {}).get(name_col) or ""
                        if rid:
                            cur = self.view(typ, self.get(typ, rid))
                            diff = [k for k, v in data.items() if ("; ".join(cur[k]) if isinstance(cur[k], list) else str(cur[k])) != v]
                            if not diff:
                                rep["gleich"] += 1
                                continue
                            self.save(typ, data, rid, "CSV-Import Zeile %d" % n) if apply else self._dry(typ, data, rid)
                            rep["geaendert"] += 1
                            rep["zeilen"].append({"zeile": n, "name": label, "aktion": "ändern", "felder": diff})
                        else:
                            if apply:
                                seen[self.save(typ, data, None, "CSV-Import Zeile %d" % n)] = n
                            else:
                                self._dry(typ, data, None)
                            rep["neu"] += 1
                            rep["zeilen"].append({"zeile": n, "name": label, "aktion": "neu", "felder": sorted(data)})
                    except KernFehler as ex:
                        rep["fehler"].append({"zeile": n, "text": str(ex)})
        return rep

    def _dry(self, typ, data, rid):
        """Probelauf: dieselbe Prüfung wie beim Speichern, ohne zu schreiben."""
        if not rid:
            for f, _, req, _ in FIELDS[typ]:
                if req and f not in ("id", "art", "phase") and not str(data.get(f) or "").strip():
                    raise KernFehler("Bitte „%s“ ausfüllen" % LABELS.get(f, f))
        self._validate(typ, data, rid)

    # ------------------------------------------------------------------ Spiegel (Markdown zum Lesen)
    def _want(self):
        """Welche Spiegel-Dateien es geben soll: {pfad: (id, frontmatter-zeilen, titel, notiz)}."""
        want, seen_l = {}, set()
        for r in self.rows("organisation"):
            v = self.view("organisation", r)
            fm = ["typ: organisation", "nr: " + v["nr"], "id: " + r["id"], "art: " + v["art"], "kurz: " + q(v["kurz"]), "aliases: " + json.dumps(v["alias"], ensure_ascii=False)]
            fm += ["%s: %s" % (k, q(v[k])) for k in ("region", "ort", "adresse", "website", "telefon", "email")]
            want["Organisationen/%s.md" % safe_file(r["name"])] = (r["id"], fm, r["name"], v["notiz"])
        for r in self.rows("person"):
            v = self.view("person", r)
            fm = ["typ: person", "nr: " + v["nr"], "id: " + r["id"], "organisation: " + (q("[[%s]]" % v["organisation"]) if v["organisation"] else '""'),
                  "funktion: " + q(v["funktion"]), "aliases: " + json.dumps(v["alias"], ensure_ascii=False), "status: " + v["status"],
                  "email: " + q(v["email"]), "telefon: " + q(v["telefon"])]
            w = self.weitere(r["id"])
            if w:        # nur wenn es welche gibt: sonst bleiben die vorhandenen Dateien unverändert
                fm += ["weitere_organisationen: " + json.dumps(["[[%s]]" % n for _, n, _ in w], ensure_ascii=False),
                       "weitere_funktionen: " + json.dumps([fu or "–" for _, _, fu in w], ensure_ascii=False)]
            want["Personen/%s.md" % safe_file(r["name"])] = (r["id"], fm, r["name"], v["notiz"])
        for r in self.rows("termin"):
            if r["quelle"] in ("kalender", "block"):
                continue        # Kalendertermine und eingeplante Zeiten bleiben in der Datenbank, sonst lägen Hunderte Dateien im Ordner Termine
            v = self.view("termin", r)
            b = r["beginn"]
            base = "%s %s%s" % (b[:10], b[11:16].replace(":", "") + " " if len(b) > 10 else "", safe_file(trenn(r["titel"])))
            rel = "Termine/%s/%s.md" % (b[:4], base)
            if rel.lower() in seen_l:       # gleicher Titel zur gleichen Zeit: ID anhängen
                rel = "Termine/%s/%s (%s).md" % (b[:4], base, r["id"])
            seen_l.add(rel.lower())
            fm = ["typ: termin", "nr: " + v["nr"], "id: " + r["id"], "datum: " + b, "ende: " + q(v["ende"]), "kalender_id: " + q(r["kalender_id"] or ""),
                  "projekt: " + (q("[[%s|%s]]" % (self._projekt_datei(r["projekt_id"], v["projekt"]), v["projekt"])) if v["projekt"] else '""'),
                  "teilnehmende: " + json.dumps(["[[%s]]" % x for x in v["teilnehmende"]], ensure_ascii=False), "ort: " + q(v["ort"])]
            want[rel] = (r["id"], fm, r["titel"], v["notiz"])
        want.update(self.plan_files())
        return want

    def plan_files(self):
        """Projektplan als Datei im Projektordner, sobald es einen gibt: {Pfad: (Kennung, None, Name, Text)}."""
        out = {}
        for r in self.rows("projekt"):
            if r["notiz_pfad"] and "/" in r["notiz_pfad"] and project_plan.exists(self, r["id"]):
                stem = self._projekt_datei(r["id"], r["name"])
                rel = "%s/Projektplan %s" % (r["notiz_pfad"].rsplit("/", 1)[0], re.sub(r"^! ", "", stem))
                own = self.root / (rel + ".md")
                if own.is_file() and MARK not in (read_text(own) or "").split("\n---", 1)[0]:     # eigenes Dokument mit diesem Namen: bleibt unangetastet
                    rel += " (Datenbank)"
                out[rel + ".md"] = ("plan-" + r["id"], None, r["name"], project_plan.markdown(self, r["id"], "[[%s|%s]]" % (stem, r["name"])))
        return out

    def plans_stale(self):
        """Weicht ein Projektplan von der zuletzt geschriebenen Datei ab, etwa weil eine Aufgabe in einer Notiz abgehakt wurde?"""
        have = {r["pfad"]: r["hash"] for r in self.db.execute("SELECT pfad, hash FROM spiegel WHERE ref_id LIKE 'plan-%'")}
        return have != {rel: _hash(x[3]) for rel, x in self.plan_files().items()}

    @staticmethod
    def _text(fm, title, body):
        if fm is None:      # fertige Datei (Projektplan)
            return body
        return "---\n" + "\n".join(fm + [MARK]) + "\n---\n\n# " + title + "\n\n" + HINT + "\n" + (("\n" + body.strip() + "\n") if body.strip() else "")

    def adopt(self):
        """Notiztexte und Umbenennungen aus Obsidian jetzt übernehmen (vor dem Speichern aus der Karte)."""
        with _lock:
            self._adopt({r["pfad"]: dict(r) for r in self.db.execute("SELECT * FROM spiegel")}, [])

    def _adopt(self, known, notes):
        """Was man in Obsidian an Spiegel-Dateien sinnvoll ändern kann, übernehmen statt wegräumen:
        nur der Notiztext unter dem Hinweis geändert → in die Datenbank; Datei umbenannt (Person/Organisation) → Name ändern."""
        want = self._want()
        typ_of = {"Organisationen": "organisation", "Personen": "person"}
        for rel, k in known.items():
            p = self.root / rel
            cur = read_text(p) if p.is_file() else None
            cur = cur.replace("\r\n", "\n") if cur else cur       # unter Windows stehen in der Datei CRLF
            if cur is None or _hash(cur) == k["hash"] or rel not in want:
                continue
            rid, fm, title, body = want[rel]
            if fm is None:
                continue
            cut = cur.find(HINT + "\n")
            if cut < 0:
                continue
            head, new_body = cur[:cut + len(HINT) + 1], cur[cut + len(HINT) + 1:].strip()
            if _hash(head + (("\n" + body.strip() + "\n") if body.strip() else "")) != k["hash"]:
                continue        # auch Kopf/Felder geändert: das gilt nicht, siehe mirror()
            typ = next(t for t, pre in PREFIX.items() if rid.startswith(pre + "-"))
            try:
                self.save(typ, {"notiz": new_body}, rid, "Notiz in %s geändert (Obsidian)" % Path(rel).stem)
                notes.append({"art": "uebernommen", "text": "Notiztext aus %s übernommen" % rel, "rel": rel})
            except KernFehler:
                pass
        # umbenannte Dateien: Spiegel-Datei fehlt, eine Datei mit derselben ID und unbekanntem Namen liegt im Ordner
        for top, typ in typ_of.items():
            d = self.root / top
            for p in (d.glob("*.md") if d.is_dir() else []):
                rel = p.relative_to(self.root).as_posix()
                if rel in known or rel in want:
                    continue
                cur = read_text(p)
                if not cur or MARK not in cur.split("\n---", 1)[0]:
                    continue
                m = re.search(r"^id:\s*(\S+)\s*$", cur, re.M)
                row = self.get(typ, m.group(1)) if m else None
                if not row or row["geloescht"]:
                    continue
                old_rel = "%s/%s.md" % (top, safe_file(row["name"]))
                if (self.root / old_rel).exists():
                    continue
                try:
                    self.save(typ, {"name": p.stem}, row["id"], "In Obsidian umbenannt: %s → %s" % (row["name"], p.stem))
                    self.db.execute("DELETE FROM spiegel WHERE pfad = ?", (old_rel,))
                    self.db.execute("INSERT OR REPLACE INTO spiegel VALUES (?,?,?)", (rel, _hash(cur), row["id"]))   # wird ohne Papierkorb erneuert
                    notes.append({"art": "uebernommen", "text": "%s heißt jetzt %s (in Obsidian umbenannt)" % (row["name"], p.stem), "rel": rel})
                except KernFehler as ex:
                    notes.append({"art": "hand", "text": "%s wurde in Obsidian umbenannt, das ging nicht: %s" % (rel, ex), "rel": rel})

    def mirror(self, trash=None):
        """Schreibt die Spiegel-Dateien neu, wo sich etwas geändert hat. trash(rel, label) legt eine Datei in den
        Papierkorb (vom Aufrufer, damit die App ihren Papierkorb benutzt). Gibt eine Liste der Hinweise."""
        notes = []
        with _lock:
            known = {r["pfad"]: dict(r) for r in self.db.execute("SELECT * FROM spiegel")}
            self._adopt(known, notes)
            known = {r["pfad"]: dict(r) for r in self.db.execute("SELECT * FROM spiegel")}
            known_l = {k_.lower(): v for k_, v in known.items()}
            want = self._want()
            want_l = {w.lower() for w in want}
            listing = {}

            def real(p):        # tatsächliche Schreibweise, Verzeichnis nur einmal lesen (sonst quadratisch langsam)
                d = listing.get(p.parent)
                if d is None:
                    try:
                        d = {x.name.lower(): x.name for x in p.parent.iterdir()}
                    except OSError:
                        d = {}
                    listing[p.parent] = d
                return d.get(p.name.lower())
            for rel, (rid, fm, title, body) in want.items():
                text = self._text(fm, title, body)
                p = self.root / rel
                h = _hash(text)
                rn = real(p)
                cur = read_text(p) if rn else None
                if cur is not None and _hash(cur) == h:
                    if rel not in known or known[rel]["hash"] != h:
                        self.db.execute("INSERT OR REPLACE INTO spiegel VALUES (?,?,?)", (rel, h, rid))
                    if rn == p.name:
                        continue
                if cur is not None and _hash(cur) != h and MARK in cur.split("\n---", 1)[0] and _norm(cur) == _norm(text):
                    cur = None      # nur Leerzeilen/Zeilenenden anders (z. B. nach Übernahme des Notiztexts): ohne Papierkorb erneuern
                if cur is not None and _hash(cur) != h:
                    k = known.get(rel) or known_l.get(rel.lower())
                    if trash is None and (MARK not in cur.split("\n---", 1)[0] or not k or _hash(cur) != k["hash"]):
                        notes.append({"art": "hand", "text": "%s nicht überschrieben (von Hand geändert); das übernimmt die App beim nächsten Abgleich" % rel, "rel": rel})
                        continue
                    if MARK not in cur.split("\n---", 1)[0]:
                        if trash:   # Datei von vor der Datenbank (oder gleichnamige fremde Datei): Original aufheben
                            trash(rel, "Vor Übernahme in die Datenbank: " + Path(rel).stem)
                        notes.append({"art": "hand", "text": "%s gab es schon als eigene Datei. Sie liegt im Papierkorb, die Datenbank gilt." % rel, "rel": rel})
                    elif not k or _hash(cur) != k["hash"]:
                        if trash:
                            trash(rel, "Kern-Datei von Hand geändert: " + Path(rel).stem)
                        notes.append({"art": "hand", "text": "%s war von Hand geändert. Die Version liegt im Papierkorb, die Datenbank gilt. "
                                      "Ändern bitte über Kontakte oder Einstellungen › Datenbank." % rel, "rel": rel})
                try:
                    _write(p, text, rn)
                    listing.setdefault(p.parent, {})[p.name.lower()] = p.name
                except OSError as ex:
                    notes.append({"art": "kern", "text": "%s ließ sich nicht schreiben (%s). Nächster Versuch beim nächsten Abgleich." % (rel, ex), "rel": rel})
                    continue
                self.db.execute("INSERT OR REPLACE INTO spiegel VALUES (?,?,?)", (rel, h, rid))
            for top in ("Organisationen", "Personen", "Termine"):     # verwaiste Spiegel-Dateien (z. B. aus dem Papierkorb zurückgelegt)
                d = self.root / top
                for p in (d.rglob("*.md") if d.is_dir() else []):
                    rel = p.relative_to(self.root).as_posix()
                    if rel.lower() in want_l or rel in known:
                        continue
                    head = (read_text(p) or "").split("\n---", 1)[0]
                    if MARK in head and trash:
                        trash(rel, "Kern-Datei ohne Datensatz: " + p.stem)
            for rel, k in known.items():
                if rel in want:
                    continue
                p = self.root / rel
                twin = next((self.root / w for w in want if w.lower() == rel.lower()), None)
                same = twin is not None and twin.exists() and p.exists() and os.path.samefile(p, twin)
                if p.is_file() and not same and trash:
                    trash(rel, "Kern-Datei ersetzt: " + Path(rel).stem)   # umbenannt oder gelöscht: alte Spiegel-Datei aus dem Weg
                self.db.execute("DELETE FROM spiegel WHERE pfad = ?", (rel,))
        return notes

    def project_frontmatter(self, pid):
        """Frontmatter-Zeilen, die die App in der Projektnotiz aus der Datenbank pflegt. „projektname“ nur, wenn das Projekt
        umbenannt ist: Ordner und Datei heißen weiter wie vorher, damit alle Verweise stimmen."""
        r = self.get("projekt", pid)
        v = self.view("projekt", r)
        datei = re.sub(r"^! ", "", self._projekt_datei(pid, r["name"]))
        teile = (r["notiz_pfad"] or "").split("/")      # Projekte/Kunde/Projekt/Datei.md: Die Projektseite nimmt den Ordnernamen
        heisst = {datei.casefold()} | ({teile[-2].casefold()} if len(teile) >= 4 else set())
        name = {"projektname": "projektname: " + q(r["name"])} if heisst != {safe_file(r["name"]).casefold()} else {}
        return {**name, "typ": "typ: projekt", "nr": "nr: " + v["nr"], "id": "id: " + r["id"], "kunde": "kunde: " + (q("[[%s]]" % v["kunde"]) if v["kunde"] else '""'),
                "phase": "phase: " + v["phase"], "beteiligte": "beteiligte: " + json.dumps(["[[%s]]" % x for x in v["beteiligte"]], ensure_ascii=False),
                "termin_erkennung": "termin_erkennung: " + json.dumps(v["erkennung"], ensure_ascii=False),
                "aliases": "aliases: " + json.dumps(v["alias"], ensure_ascii=False)}

    def write_project_heads(self, frontmatter_fn):
        """Projektköpfe ohne Papierkorb schreiben (nur für frisch erzeugte Beispiel-Ordner; die App nimmt kern_sync)."""
        for r in self.rows("projekt"):
            p = self.root / (r["notiz_pfad"] or "")
            if not r["notiz_pfad"] or not p.is_file():
                continue
            text = p.read_text(encoding="utf-8-sig")
            m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
            lines = m.group(1).split("\n") if m else []
            rest = text[m.end():] if m else text
            want = self.project_frontmatter(r["id"])
            out, done = [], set()
            for ln in lines:
                km = re.match(r"^([\wÄÖÜäöüß-]+)\s*:", ln)
                if km and km.group(1) in want:
                    out.append(want[km.group(1)])
                    done.add(km.group(1))
                elif not (ln.startswith((" ", "\t", "- ")) and out and out[-1].split(":")[0] in done):
                    out.append(ln)
            out += [v for k_, v in want.items() if k_ not in done]
            p.write_text("---\n" + "\n".join(out) + "\n---\n" + rest, encoding="utf-8")

    # ------------------------------------------------------------------ Übernahme aus Dateien
    def import_files(self, frontmatter_fn, apply=True):
        """Baut den Kern aus vorhandenen Markdown-Dateien (Organisationen/, Personen/, Projekte/, Termine/).
        Gibt einen Bericht. Mit apply=False nur Probelauf (alles in einer Transaktion, danach zurückgerollt)."""
        rep = {"angelegt": {t: 0 for t in TYPES}, "fehler": [], "hinweise": []}
        files = {t: [] for t in TYPES}
        for p in sorted(self.root.rglob("*.md")):
            rel = p.relative_to(self.root).as_posix()
            if rel.startswith(("System/", ".")) or "/." in rel or "/_Archiv/" in "/" + rel:
                continue
            try:
                fm, body = frontmatter_fn(read_text(p) or "")
            except Exception as ex:
                rep["fehler"].append({"datei": rel, "text": "nicht lesbar: %s" % ex})
                continue
            t = str(fm.get("typ") or "").strip().lower()
            if t in TYPES and not (t == "projekt" and False):
                files[t].append((rel, p, fm, body))
        old_q = self.quelle
        self.quelle = "übernahme"
        class _Probe(Exception):
            pass
        own = {"organisation": {"typ", "id", "art", "kurz", "alias", "aliases", "region", "ort", "adresse", "website", "telefon", "email", "quelle", "tags"},
               "person": {"typ", "id", "organisation", "funktion", "alias", "aliases", "status", "email", "telefon", "quelle", "tags",
                          "weitere_organisationen", "weitere_funktionen"},
               "projekt": {"typ", "id", "kunde", "phase", "status", "beteiligte", "termin_erkennung", "alias", "aliases", "tags", "erstellt"},
               "termin": {"typ", "id", "datum", "ende", "ort", "kalender_id", "projekt", "teilnehmende", "quelle", "tags"}}

        def extra(typ, fm, rel):
            more = [k_ for k_ in fm if k_ not in own[typ]]
            if more:
                rep["hinweise"].append({"datei": rel, "text": "Felder bleiben nur in der Originaldatei (Papierkorb): " + ", ".join(more)})

        def al(fm, name):
            return [x for x in dict.fromkeys(as_list(fm.get("aliases")) + as_list(fm.get("alias"))) if fold(x) != fold(name)]
        try:
          with _lock, self._tx():
            def body_text(body, name):
                b = re.sub(r"^#\s+.*$", "", body, count=1, flags=re.M)
                b = b.replace(HINT, "").strip()
                return b

            def try_save(typ, data, rel):
                try:
                    return self.save(typ, data, None, "Übernahme aus %s" % rel)
                except KernFehler as ex:
                    rep["fehler"].append({"datei": rel, "text": str(ex)})
                    return None
            for rel, p, fm, body in files["organisation"]:
                if fm.get("id") and self.get("organisation", str(fm["id"])):
                    continue
                art = str(fm.get("art") or "kontakt").strip().lower()
                d = {"name": p.stem, "art": art if art in ARTEN else "kontakt", "notiz": body_text(body, p.stem),
                     "alias": al(fm, p.stem)}
                for k in ("kurz", "region", "ort", "adresse", "website", "telefon", "email"):
                    if fm.get(k):
                        d[k] = str(fm[k])
                extra("organisation", fm, rel)
                if try_save("organisation", d, rel):
                    rep["angelegt"]["organisation"] += 1
            for rel, p, fm, body in files["person"]:
                if fm.get("id") and self.get("person", str(fm["id"])):
                    continue
                d = {"name": p.stem, "funktion": str(fm.get("funktion") or ""), "notiz": body_text(body, p.stem),
                     "alias": al(fm, p.stem)}
                for k in ("email", "telefon"):
                    if fm.get(k):
                        d[k] = str(fm[k])
                if str(fm.get("status") or "").strip().lower() in ("aktiv", "ehemalig"):
                    d["status"] = str(fm["status"]).strip().lower()
                extra("person", fm, rel)
                org = link_name(fm.get("organisation"))
                if org:
                    if self.find(org, "organisation")[1]:
                        d["organisation"] = org
                    else:
                        rep["hinweise"].append({"datei": rel, "text": "Organisation „%s“ nicht gefunden, Person ohne Organisation übernommen" % org})
                wo, wf = as_list(fm.get("weitere_organisationen")), as_list(fm.get("weitere_funktionen"))
                for i, x in enumerate(wo):
                    if self.find(link_name(x), "organisation")[1]:
                        fu = wf[i] if len(wf) == len(wo) and wf[i] != "–" else ""
                        d.setdefault("weitere", []).append("%s: %s" % (link_name(x), fu))
                    else:
                        rep["hinweise"].append({"datei": rel, "text": "Weitere Organisation „%s“ nicht gefunden" % link_name(x)})
                if try_save("person", d, rel):
                    rep["angelegt"]["person"] += 1
            for rel, p, fm, body in files["projekt"]:
                if fm.get("id") and self.get("projekt", str(fm["id"])):
                    continue
                name = p.stem[2:] if p.stem.startswith("! ") else p.stem
                kunde = link_name(fm.get("kunde"))
                d = {"name": name, "phase": str(fm.get("phase") or fm.get("status") or "Idee"), "notiz_pfad": rel,
                     "erkennung": as_list(fm.get("termin_erkennung")), "alias": al(fm, name)}
                if project_status.read(d["phase"]) == (None, None):
                    rep["hinweise"].append({"datei": rel, "text": "Phase „%s“ unbekannt, als Idee übernommen" % d["phase"]})
                    d["phase"] = "Idee"
                if kunde and self.find(kunde, "organisation")[1]:
                    d["kunde"] = kunde
                else:
                    rep["fehler"].append({"datei": rel, "text": "Kunde „%s“ nicht gefunden, Projekt nicht übernommen" % kunde})
                    continue
                bet = []
                for x in as_list(fm.get("beteiligte")):
                    n = link_name(x)
                    if self.find(n, "person")[1]:
                        bet.append(n)
                    else:
                        rep["hinweise"].append({"datei": rel, "text": "Beteiligte Person „%s“ gibt es nicht, nicht übernommen" % n})
                d["beteiligte"] = bet
                if try_save("projekt", d, rel):
                    rep["angelegt"]["projekt"] += 1
            for rel, p, fm, body in files["termin"]:
                if fm.get("id") and self.get("termin", str(fm["id"])):
                    continue
                m = re.search(r"^#\s+(.+)$", body, re.M)
                title = m.group(1).strip() if m else re.sub(r"^\d{4}-\d{2}-\d{2}( \d{4})? ", "", p.stem)
                d = {"titel": title, "beginn": str(fm.get("datum") or "")[:16], "notiz": body_text(body, title)}
                for k in ("ende", "ort", "kalender_id"):
                    if fm.get(k):
                        d[k] = str(fm[k])
                pr = link_name(fm.get("projekt"))
                if pr:
                    if self.find(pr, "projekt")[1]:
                        d["projekt"] = pr
                    else:
                        rep["hinweise"].append({"datei": rel, "text": "Projekt „%s“ nicht gefunden, Termin ohne Projekt" % pr})
                tn = []
                for x in as_list(fm.get("teilnehmende")):
                    n = link_name(x)
                    if self.find(n, "person")[1]:
                        tn.append(n)
                    else:
                        rep["hinweise"].append({"datei": rel, "text": "Teilnehmende Person „%s“ gibt es nicht" % n})
                d["teilnehmende"] = tn
                extra("termin", fm, rel)
                if try_save("termin", d, rel):
                    rep["angelegt"]["termin"] += 1
            if not apply:
                raise _Probe()      # Probelauf: alles zurückrollen
        except _Probe:
            pass
        finally:
            self.quelle = old_q
        rep["angewendet"] = bool(apply)
        return rep


TITEL_RX = re.compile(r"\b(prof|dr|ing|dipl|med|jur|phil|h\.?\s?c|mag|frau|herr|herrn)\b\.?", re.I)


def name_parts(n):
    """Vorname und Nachname ohne Titel in Vergleichsschreibweise, zwei leere Texte bei nur einem Wort."""
    w = fold(re.sub(r"[.,]", " ", TITEL_RX.sub(" ", str(n or "")))).split()
    return (w[0], " ".join(w[1:])) if len(w) > 1 else ("", "")


def namen_aehnlich(a, b, leer=False, gleiche_org=False):
    """Meinen zwei Schreibweisen wohl dieselbe Person? Gleicher Vorname und fast gleicher Nachname. Klingt der Nachname nur
    ähnlich (typischer Hörfehler beim Diktat), zählt das nur, wenn ein Eintrag leer ist oder beide zur selben Organisation gehören."""
    (va, na), (vb, nb) = name_parts(a), name_parts(b)
    if not va or va != vb or not na or not nb:
        return False
    q_ = difflib.SequenceMatcher(None, na, nb).ratio()
    return q_ >= .8 or (q_ >= .5 and (leer or gleiche_org))


def csv_text(cols, rows):
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", quoting=csv.QUOTE_MINIMAL)
    w.writerow(cols)
    for r in rows:
        w.writerow([_cell(r.get(x) or "") for x in cols])
    return "\ufeff" + buf.getvalue()


def aus_kalender(row):
    return row.get("quelle") == "kalender" or str(row.get("kalender_id") or "").startswith(("o:", "i:"))


def kal_schluessel(beginn, titel):
    """Unter diesem Schlüssel hängen Hinweise, geblockte Zeiten und Vorbereitung an einem Termin: „Beginn|Titel“."""
    return "%s|%s" % ((beginn if len(beginn) > 10 else beginn + "T00:00")[:16], titel)


def _frueher(alt, beginn, titel):
    """Selbst angelegter Termin verschoben oder umbenannt: den bisherigen Schlüssel merken, damit Hinweise und Vorbereitung mitgehen."""
    if aus_kalender(alt):
        return alt["frueher"] if alt.get("frueher") else ""
    a, neu = kal_schluessel(alt["beginn"], alt["titel"]), kal_schluessel(beginn, titel)
    L = [x for x in _liste(alt.get("frueher")) if x not in (a, neu)]
    return json.dumps((L + ([a] if a != neu else []))[-10:], ensure_ascii=False)


def titel_gleich(a, b):
    """Derselbe Termin mit leicht anderem Titel? Alle längeren Wörter des kürzeren Titels stehen auch im längeren."""
    a, b = (set(re.findall(r"\w{4,}", fold(x))) for x in (a, b))
    return bool(a and b) and (a <= b or b <= a)


def _liste(text):
    try:
        L = json.loads(text or "[]")
        return L if isinstance(L, list) else []
    except ValueError:
        return []


KAL_PRIVAT = re.compile(r"^\s*(privat\b|privater termin|private appointment)", re.I)


def kal_vorbereiten(events):
    """Kalendereinträge für die Datenbank: ohne private und abonnierte, mehrtägige Ganztagstermine als ein Eintrag."""
    out, offen, anzahl = [], {}, {}
    for e in sorted(events, key=lambda x: x["start"]):
        titel = str(e.get("title") or "")
        if e.get("private") or e.get("follow") or KAL_PRIVAT.match(titel) or any(KAL_PRIVAT.match(str(x)) for x in e.get("cats") or []):
            continue
        key, kid = e["start"][:16] + "|" + titel, str(e.get("kid") or "") or None
        if e.get("allday"):
            tag = e["start"][:10]
            vor = offen.get(kid or titel)
            if vor and (dt.date.fromisoformat(vor["ende"]) + dt.timedelta(days=1)).isoformat() == tag:
                vor["ende"] = tag
                vor["keys"].append(key)
                continue
            beginn = ende = tag
        else:
            beginn, ende = e["start"][:16], str(e.get("end") or "")[:16]
        x = {"kid": kid, "titel": clean(titel, 120), "beginn": beginn, "ende": ende, "ort": clean_line(e.get("loc"), 300),
             "serie": bool(e.get("recurring")), "key": key, "keys": [key]}
        if len(x["titel"]) < 2:
            x["titel"] = "(ohne Titel)"
        if e.get("allday"):
            offen[kid or titel] = x
        if kid:
            anzahl[kid] = anzahl.get(kid, 0) + 1
        out.append(x)
    for x in out:
        if x["kid"] and anzahl[x["kid"]] > 1:       # Kennung gilt für mehrere Termine (Serie): taugt nicht zum Wiederfinden
            x["kid"] = None
    return out


def safe_file(name):
    n = clean(name, 120).strip() or "ohne Namen"      # Punkt am Ende bleibt („… e.V.“): mit .md dahinter ist das auch unter Windows gültig
    return n + "_" if n.split(".")[0].upper() in WIN_RESERVED else n


def _cell(v):
    """CSV-Zelle für Excel: Werte, die mit = + - @ beginnen, würde Excel als Formel ausführen."""
    v = str(v if v is not None else "")
    return "'" + v if v[:1] in ("=", "+", "-", "@", "\t", "\r") else v


def _uncell(v):
    return v[1:] if v[:1] == "'" and v[1:2] in ("=", "+", "-", "@") else v


def read_text(p):
    """Datei lesen, auch wenn sie nicht UTF-8 ist (z. B. in Windows-Kodierung gespeichert)."""
    try:
        raw = Path(p).read_bytes()
    except OSError:
        return None
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass
    return raw.decode("utf-8", "replace")


def _real_name(p):
    """Tatsächliche Schreibweise des Dateinamens (Windows unterscheidet Groß/Klein nicht)."""
    try:
        for x in p.parent.iterdir():
            if x.name.lower() == p.name.lower():
                return x.name
    except OSError:
        pass
    return p.name


def _norm(t):
    return re.sub(r"\s+", " ", t).strip()


def _write(p, text, rn=None):
    """Schreiben über eine Zwischendatei, mit kurzen Wiederholungen, falls Virenscanner oder Sync die Datei sperren.
    rn = tatsächliche Schreibweise einer vorhandenen Datei (Windows unterscheidet Groß/Klein nicht)."""
    p.parent.mkdir(parents=True, exist_ok=True)
    if rn and rn != p.name:     # nur Groß/Klein geändert: erst unter neuem Namen anlegen
        p.with_name(rn).replace(p.with_name(p.name + ".umbenennen"))
        p.with_name(p.name + ".umbenennen").replace(p)
    tmp = p.with_name(p.name + ".tmp")
    for i in range(4):
        try:
            tmp.write_bytes(text.encode("utf-8"))      # write_text würde unter Windows aus \n ein \r\n machen
            tmp.replace(p)
            return
        except PermissionError:
            if i == 3:
                raise
            time.sleep(0.25 * (i + 1))


def _hash(text):
    return hashlib.sha1(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()


def snapshot(src, dst):
    """Konsistente Kopie der Datenbank (auch während die App schreibt) – für die Sicherung."""
    s = sqlite3.connect(str(src), timeout=15)
    d = sqlite3.connect(str(dst))
    with d:
        s.backup(d)
    d.close()
    s.close()


# ======================================================================= Kommandozeile
def _fm(text):
    """Kleiner Frontmatter-Leser für die Kommandozeile (die App benutzt cockpit.frontmatter)."""
    sys.path.insert(0, str(Path(__file__).parent))
    import cockpit
    fm, body = cockpit.frontmatter(text)
    return fm, body


def _arg_json(a):
    """JSON direkt oder aus einer Datei (@datei.json): erspart Ärger mit Anführungszeichen in der Windows-Kommandozeile."""
    if a.startswith("@"):
        return json.loads(Path(a[1:]).read_text(encoding="utf-8-sig"))
    return json.loads(a)


ZUGANG = """---
typ: system
quelle: app
---
# Zugang für Claude zur Datenbank

> Diese Datei schreibt die App selbst (bei jedem Start neu). Sie zeigt, wie Claude den Kern ändert.

Organisationen, Personen, Projekte und Termine stehen in der Datenbank `System/kern.db`. Die Dateien in
`Organisationen/`, `Personen/`, `Termine/` und der Kopf der Projektnotizen sind ein Spiegel zum Lesen. Lesen geht direkt
dort. Ändern nur mit diesen Befehlen; jede Änderung wird geprüft und steht im Protokoll (Rückgängig in der App).
Jeder Eintrag hat eine feste Nummer (P-12 Projekt, O-3 Organisation, K-27 Person, T-5 Termin). Statt eines Namens
geht überall auch die Nummer, z. B. `zeigen projekt P-12`.

```
{py} "{kern}" "{root}" zeigen person "Vorname Nachname"
{py} "{kern}" "{root}" neu person '{{"name": "Vorname Nachname", "organisation": "Name der Organisation", "funktion": "…"}}'
{py} "{kern}" "{root}" neu organisation '{{"name": "…", "art": "kunde"}}'
{py} "{kern}" "{root}" neu projekt '{{"name": "…", "kunde": "Organisation", "phase": "Idee"}}'
{py} "{kern}" "{root}" aendern person "Vorname Nachname" '{{"funktion": "…"}}'
{py} "{kern}" "{root}" zuordnen "Vorname Nachname" "Name der Organisation" "Funktion dort"
{py} "{kern}" "{root}" beteiligen "Projekt" "Vorname Nachname"
{py} "{kern}" "{root}" loeschen person "Vorname Nachname"
```

Statt des JSON-Texts geht auch `@datei.json` (eine Datei mit dem JSON), wenn Anführungszeichen Ärger machen.

Auch der Projektplan steht in der Datenbank (Auftrag, Ziele, Meilensteine, Arbeitspakete, Messwerte). Zum Lesen liegt er nach jeder
Änderung als `Projektplan ….md` im Projektordner. Ändern nur so, auch hier mit Protokoll und Rückgängig:

```
{py} "{kern}" "{root}" plan zeigen "Projekt"
{py} "{kern}" "{root}" plan neu "Projekt" work_package '{{"name": "…", "result": "…", "responsible_id": "Vorname Nachname", "planned_days": 3, "ends_on": "2027-01-29"}}'
{py} "{kern}" "{root}" plan aendern "Projekt" work_package pkg-… '{{"status": "done"}}'
{py} "{kern}" "{root}" plan loeschen "Projekt" work_package pkg-…
```

Die IDs zeigt `plan zeigen`. Bereiche und Felder: {plan}

Eine Person steht nur einmal in der Datenbank und kann zu mehreren Organisationen gehören: `organisation` ist die
Hauptorganisation, `weitere` nennt die übrigen als „Organisation: Funktion“. `zuordnen` ergänzt, `zuordnen … --weg` löst.
Vor dem Anlegen einer Person mit `zeigen person "…"` nachsehen. Diktierte Namen sind oft falsch geschrieben: `neu person` lehnt
Namen ab, die einer vorhandenen Person ähneln oder in der App gelöscht wurden. Dann die vorhandene Person nehmen und im Text ihren
Namen schreiben. Nur auf ausdrücklichen Wunsch der Nutzerin oder des Nutzers mit `"trotzdem": true` anlegen.
Felder: {felder}
Termine aus dem Kalender behalten ihre Nummer auch nach dem Verschieben. Änderbar sind dort `projekt`, `teilnehmende` und `notiz`;
Titel, Zeit und Ort gibt der Kalender vor. Aufgaben (A-123) führt die Datenbank mit, geändert werden sie in ihrer Notizzeile; die
Kennung am Zeilenende (`🆔 A-123`) dabei nie ändern, kopieren oder löschen.
Arten einer Organisation: {arten}. Phasen eines Projekts: {phasen}.

## Vorschläge für das Aufgaben-Board

Aufgaben schlägt Claude vor, statt sie selbst in Notizen zu schreiben. Dafür eine Zeile je Vorschlag in
`System/Board-Vorschläge.md` anhängen (Datei anlegen, wenn sie fehlt):

```
- [ ] Text der Aufgabe [[Projektname]] → Diese Woche
  - Grund: warum das jetzt dran ist (optional)
```

Projekt und Spalte sind freiwillig. Workplace zeigt die Zeilen gestrichelt im Board. Erst wenn die Nutzerin oder der
Nutzer „Annehmen“ klickt, wird daraus eine Aufgabe in der Projektnotiz (ohne Projekt: in der heutigen Daily Note).
„Verwerfen“ entfernt die Zeile, eine Kopie liegt im Papierkorb. Verschieben, Abhaken und Löschen bleiben beim Menschen.
"""


def zugang_text(root, py, kern_file):
    felder = "; ".join("%s: %s" % (t, ", ".join(f for f, _, _, _ in FIELDS[t] if f not in ("id", "notiz_pfad"))) for t in TYPES)
    return ZUGANG.format(py=py, kern=kern_file, root=root, felder=felder, plan="; ".join("%s: %s" % (t, ", ".join(f)) for t, f in project_plan.TABLES.items()), arten=", ".join(ARTEN), phasen=", ".join(PHASES))


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    root, cmd, rest = Path(argv[0]), argv[1], argv[2:]
    if not (root / "Organisationen").is_dir():
        print("Kein Workplace-Ordner: %s" % root)
        return 2
    try:
        k = Kern(root, quelle="claude")
    except KernFehler as ex:
        print("Abgelehnt:", ex)
        return 1
    try:
        if cmd == "zeigen":
            types = [rest[0]] if rest and rest[0] in TYPES else list(TYPES)
            name = rest[1] if len(rest) > 1 else (rest[0] if rest and rest[0] not in TYPES else None)
            if name:
                t, r = k.find(name, types[0] if len(types) == 1 else None)
                print(json.dumps(k.view(t, r) | {"id": r["id"], "typ": t}, ensure_ascii=False, indent=1) if r else "Nicht gefunden")
            else:
                for t in types:
                    for r in k.rows(t):
                        print("%s\t%s\t%s" % (t, r["id"], r.get("name") or "%s %s" % (r["beginn"], r["titel"])))
        elif cmd == "neu":
            d = _arg_json(rest[1])
            if rest[0] == "person" and not d.pop("trotzdem", False):
                k.neu_pruefen(str(d.get("name") or ""))
            rid = k.save(rest[0], d)
            print("angelegt", rid)
        elif cmd == "aendern":
            t, r = k.find(rest[1], rest[0])
            if not r:
                raise KernFehler("Nicht gefunden: %s" % rest[1])
            k.save(t, _arg_json(rest[2]), r["id"])
            print("geändert", r["id"])
        elif cmd == "beteiligen":
            k.link(rest[0], rest[1], add="--weg" not in rest)
            print("ok")
        elif cmd == "zuordnen":
            a = [x for x in rest if x != "--weg"]
            k.zuordnen(a[0], a[1], a[2] if len(a) > 2 else None, add="--weg" not in rest)
            print("ok")
        elif cmd == "zusammenfuehren":
            k.zusammenfuehren(rest[0], rest[1])
            print("ok (Rückgängig in der App unter Einstellungen › Datenbank)")
        elif cmd == "loeschen":
            t, r = k.find(rest[1], rest[0])
            if not r:
                raise KernFehler("Nicht gefunden: %s" % rest[1])
            k.delete(t, r["id"])
            print("als gelöscht markiert (Rückgängig in der App unter Einstellungen › Datenbank)", r["id"])
        elif cmd == "plan" and len(rest) > 1 and rest[0] in ("zeigen", "neu", "aendern", "loeschen"):
            if rest[0] == "zeigen":
                print(json.dumps(project_plan.view(k, rest[1]), ensure_ascii=False, indent=1))
            elif rest[0] == "loeschen":
                project_plan.remove(k, rest[1], rest[2], rest[3])
                print("als gelöscht markiert (Rückgängig in der App unter Einstellungen › Datenbank)", rest[3])
            else:
                neu_ = rest[0] == "neu"
                rid = project_plan.save(k, rest[1], rest[2], _arg_json(rest[3 if neu_ else 4]), None if neu_ else rest[3])
                print("angelegt" if neu_ else "geändert", rid)
        elif cmd == "protokoll":
            for r in k.protokoll(50):
                print("%(nr)s\t%(zeit)s\t%(quelle)s\t%(aktion)s\t%(text)s" % r)
        elif cmd == "pruefen":
            for i in k.pruefen():
                print("%(art)s\t%(text)s" % i)
        elif cmd != "spiegeln":
            print(__doc__)
            return 2
        if cmd in ("neu", "aendern", "beteiligen", "zuordnen", "zusammenfuehren", "loeschen", "spiegeln") or (cmd == "plan" and rest[0] != "zeigen"):
            for n in k.mirror(trash=None):      # nichts wegräumen: das macht die App mit ihrem Papierkorb
                print("Hinweis:", n["text"])
        return 0
    except KernFehler as ex:
        print("Abgelehnt:", ex)
        return 1
    finally:
        k.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
