"""Workplace-Kern (ab 2.0): Organisationen, Personen, Projekte, Termine und ihre Beziehungen in einer SQLite-Datei.

Warum eine Datenbank für den Kern: Jeder Datensatz hat eine feste ID, Namen sind eindeutig, Verweise zeigen nie ins
Leere und alles, was sich ändert, steht im Protokoll (mit Rückgängig). Notizen, Daily Notes, Dokumente und Anweisungen
bleiben Markdown.

Aus der Datenbank erzeugt die App lesbare Markdown-Dateien (Spiegel) in Organisationen/, Personen/, Termine/ und im
Frontmatter der Projektnotizen. Damit funktionieren [[Verweise]] in Obsidian und Claude kann alles lesen. Geändert wird
der Kern nur über die App oder über diese Datei als Kommandozeile (siehe unten), nie direkt in den Spiegel-Dateien.

Die Datenbank liegt im Workplace-Ordner unter System/kern.db und wandert so mit jeder Sicherung mit.
Löschen setzt nur „geloescht“ und lässt sich zurücknehmen. Einzige Ausnahme sind die Daten einer Person auf deren Wunsch (privacy.py).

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
  python kern.py <Workplace-Ordner> stand <Projekt> '<Text>'         neuer Stand, der bisherige bleibt mit seinem Datum erhalten
  python kern.py <Workplace-Ordner> aufgabe zeigen [A-12|Projekt]
  python kern.py <Workplace-Ordner> aufgabe neu '<JSON>'
  python kern.py <Workplace-Ordner> aufgabe aendern A-12 '<JSON>'
  python kern.py <Workplace-Ordner> aufgabe loeschen A-12
  python kern.py <Workplace-Ordner> veranstaltung|beitrag zeigen
  python kern.py <Workplace-Ordner> veranstaltung|beitrag neu '<JSON>'
  python kern.py <Workplace-Ordner> veranstaltung|beitrag aendern <ID> '<JSON>'
  python kern.py <Workplace-Ordner> protokoll
  python kern.py <Workplace-Ordner> spiegeln
  python kern.py <Workplace-Ordner> pruefen
Jede Änderung wird geprüft (Pflichtfelder, eindeutige Namen, gültige Verweise) und erst dann geschrieben.
"""
import csv
import datetime as dt
import difflib
import functools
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

import project_basics
import project_plan
import project_status
import schema
import events_posts
import tasks
import upgrade
import upgrade_tasks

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
NOT_BINNED = "%s ließ sich nicht in den Papierkorb legen (%s). Nächster Versuch beim nächsten Abgleich."
HINT = "> Diese Datei erzeugt Workplace aus der Datenbank. Den Notiztext unter diesem Hinweis kannst du hier ergänzen, er wird übernommen. Name und Felder oben bitte im Workplace ändern (Kontakte, Kunden, Einstellungen › Datenbank); Änderungen dort oben gehen sonst beim nächsten Abgleich verloren (die alte Fassung landet dann im Papierkorb)."

# Spalten je Typ: (Name, Typ, Pflicht, Beschreibung). Gilt für Formulare, CSV-Export und CSV-Import.
FIELDS = {
    "organisation": [("id", "id", False, "feste ID, leer = neu"), ("name", "text", True, "eindeutiger Name"),
                     ("art", "auswahl:" + "|".join(ARTEN), True, "Beziehung"), ("kurz", "text", False, "Kürzel"),
                     ("alias", "liste", False, "weitere Namen, mit ; getrennt"), ("region", "text", False, ""),
                     ("ort", "text", False, ""), ("adresse", "text", False, ""), ("website", "text", False, ""),
                     ("telefon", "text", False, ""), ("email", "email", False, ""), ("kundenstatus", "auswahl:aktiv|nebenprojekt|ruht|ehemalig", False, ""), ("tags", "liste", False, "Tags, mit ; getrennt"),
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
               ("weitere_projekte", "verweisliste:projekt", False, "weitere Projekte, um die es geht, mit ; getrennt"),
               ("teilnehmende", "verweisliste:person", False, "Personen, mit ; getrennt"), ("ort", "text", False, ""),
               ("kalender_id", "text", False, "ID im Kalender, wenn bekannt"), ("mitbringen", "text", False, ""), ("erwarten", "text", False, ""),
               ("hinweise", "text", False, "Hinweise für die Vorbereitung, einer je Zeile"), ("notiz", "text", False, "")],
}

TYPE_LABELS = {"organisation": "Organisation", "person": "Person", "projekt": "Projekt", "termin": "Termin"}
LABELS = {"id": "ID", "name": "Name", "art": "Beziehung", "kurz": "Kürzel", "alias": "Weitere Namen", "region": "Region", "ort": "Ort",
          "adresse": "Adresse", "website": "Website", "telefon": "Telefon", "email": "E-Mail", "notiz": "Notiz", "organisation": "Organisation",
          "funktion": "Funktion", "status": "Status", "kunde": "Kunde", "phase": "Status", "beteiligte": "Beteiligte", "erkennung": "Termin-Stichwörter",
          "notiz_pfad": "Projektnotiz", "titel": "Titel", "beginn": "Beginn", "ende": "Ende", "projekt": "Projekt", "teilnehmende": "Teilnehmende",
          "kalender_id": "Kalender-ID", "nr": "Nr.", "weitere": "Weitere Organisationen", "weitere_projekte": "Weitere Projekte", "text": "Aufgabe", "frist": "Frist", "geplant": "Geplant für",
          "macht": "Macht", "bekommt": "Bekommt", "betrifft": "Betrifft", "spalte": "Spalte", "kundenstatus": "Kundenstatus", "wiedervorlage": "Wiedervorlage", "mitbringen": "Ich bringe ein",
          "erwarten": "Ich erwarte", "hinweise": "Hinweise für die Vorbereitung", "tags": "Tags"}
MEHRZEILIG = ("notiz", "adresse", "mitbringen", "erwarten", "hinweise")
ART_LABELS = {"kunde": "Kunde", "interessent": "Interessent", "partner": "Partner", "netzwerk": "Netzwerk", "kontakt": "Kontakt", "intern": "Eigene Organisation"}

# Was bei einem Kalendertermin der Kalender vorgibt. In work/place änderbar sind Projekt, Teilnehmende und Notiz.
KAL_FELDER = ("titel", "beginn", "ende", "ort", "kalender_id")
KAL_NEBEN = KAL_FELDER + ("kal_key", "frueher", "entfallen", "quelle")

# How a record is read. The employer of a person stands in zugehoerig, the words that recognize the meetings of a project in alias, the path of
# its note in document, the project of a meeting in meeting_project. They come
# along with the record, so that everything else can use them like a field of it. Writing goes through save() only.
READ = {
    "organisation": "SELECT x.* FROM organisation x",
    "termin": "SELECT x.*, m.projekt_id FROM termin x LEFT JOIN meeting_project m ON m.termin_id = x.id AND m.main = 1",
    "person": "SELECT x.*, z.organisation_id, coalesce(z.funktion, '') AS funktion FROM person x LEFT JOIN zugehoerig z ON z.person_id = x.id AND z.main = 1",
    "projekt": "SELECT x.*, (SELECT coalesce(group_concat(name, '; '), '') FROM (SELECT name FROM alias WHERE ref_id = x.id AND kind = 'keyword' ORDER BY rowid)) AS erkennung, "
               "d.path AS notiz_pfad FROM projekt x LEFT JOIN document d ON d.id = x.document_id"}
READ_ONLY = {"person": ("organisation_id", "funktion"), "projekt": ("erkennung", "notiz_pfad"), "termin": ("projekt_id",)}       # these come from the other tables
MEMBER = "(ends_on IS NULL OR ends_on >= date('now','localtime'))"                       # team_member: belongs to the project today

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


def tag(s):
    """A tag as Obsidian writes it: small letters, no hash, words joined by a hyphen. Empty if nothing useful is left."""
    s = re.sub(r"[^\w/-]", "", re.sub(r"\s+", "-", str(s if s is not None else "").strip().lstrip("#").strip())).strip("-/_").lower()[:40]
    return s if len(s) >= 2 and not s.isdigit() else ""


def as_list(v):
    if v is None:
        return []
    if isinstance(v, (list, tuple)):
        return [str(x).strip() for x in v if str(x).strip()]
    return [x.strip() for x in re.split(r"[;\n]", str(v)) if x.strip()]


def link_name(s):
    m = re.match(r"^\s*\[\[([^\]|#]+)(?:[#|][^\]]*)?\]\]\s*$", str(s or ""))
    return (m.group(1) if m else str(s or "")).strip()


fold = project_basics.fold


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
        self._open(p)
        if p != ":memory:":
            self.db.execute("PRAGMA journal_mode=DELETE")   # eine Datei, gut für Sicherung und Sync
        self._sp = 0

    def _open(self, p):
        """Neue Datenbank anlegen oder eine ältere einmal auf den heutigen Stand bringen (upgrade.py)."""
        self.db.create_function("fold", 1, fold, deterministic=True)
        self.db.execute("PRAGMA foreign_keys = ON")
        with _lock:
            try:
                if not self.db.execute("SELECT count(*) FROM sqlite_master").fetchone()[0]:
                    schema.build(self.db)
                    return
                rep = upgrade.run(self.db, "" if p == ":memory:" else p)
            except upgrade.Failed as ex:
                self.db.close()
                raise KernFehler(str(ex))
            if rep and rep["left"]:
                self.hinweise_add([{"art": "umstellung", "text": "Umstellung auf 2.7.0, %s: %s (%s)" % (x["of"], x["what"], _said(x["value"])), "rel": ""} for x in rep["left"]])

    def _next_nr(self, typ):
        m = self.db.execute("SELECT v FROM meta WHERE k = ?", ("nr_" + typ,)).fetchone()
        hi = self.db.execute("SELECT max(nr) FROM %s" % typ).fetchone()[0] or 0
        n = max(int(m[0]) if m and str(m[0]).isdigit() else 0, hi) + 1
        self.db.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", ("nr_" + typ, str(n)))
        return n

    def remember(self, key, value):
        """Keeps the report of a step that runs only once per database."""
        self.db.execute("INSERT INTO meta (k, v) VALUES (?, ?)", (key, json.dumps(value, ensure_ascii=False)))

    # ------------------------------------------------------------------ Dateien
    def document(self, path):
        """Kennung eines Pfads. Jeder Pfad steht einmal in document, alle anderen Tabellen verweisen darauf."""
        return upgrade_tasks.document(self.db, str(path or "").replace("\\", "/"), now())

    def path_of(self, document_id):
        r = self.db.execute("SELECT path FROM document WHERE id = ?", (document_id,)).fetchone() if document_id else None
        return r[0] if r else ""

    def moved(self, old, new):
        """Eine Datei oder ein Ordner liegt jetzt woanders: Alle Verweise stimmen damit wieder."""
        with _lock, self._tx():
            for r in self.db.execute("SELECT id, path FROM document WHERE path = ? OR substr(path, 1, ?) = ?", (old, len(old) + 1, old + "/")).fetchall():
                path = new + r["path"][len(old):]
                there = self.db.execute("SELECT id FROM document WHERE path = ?", (path,)).fetchone()
                if there:                   # den neuen Pfad gab es schon: ein Eintrag bleibt, Favorit und Farbe gehen auf ihn über
                    self.db.execute("UPDATE document SET favorite = max(favorite, (SELECT favorite FROM document WHERE id = ?1)), color = coalesce(nullif((SELECT color FROM document WHERE id = ?1), ''), color) WHERE id = ?2", (r["id"], there["id"]))
                    for table in ("projekt", "aufgabe", "evidence", "post_image"):
                        self.db.execute("UPDATE %s SET document_id = ? WHERE document_id = ?" % table, (there["id"], r["id"]))
                    self.db.execute("DELETE FROM document WHERE id = ?", (r["id"],))
                else:
                    self.db.execute("UPDATE document SET path = ? WHERE id = ?", (path, r["id"]))
            project_plan.source_moved(self, old, new)

    def marks(self):
        """{path: (favourite, colour)} of every file and folder that has one of the two."""
        return {r["path"]: (bool(r["favorite"]), r["color"]) for r in self.db.execute("SELECT path, favorite, color FROM document WHERE favorite = 1 OR color <> ''")}

    def mark(self, path, favorite=None, color=None):
        """Favourite or colour of a file or folder. What is None stays as it is."""
        with _lock, self._tx():
            rid = self.document(path)
            if favorite is not None:
                self.db.execute("UPDATE document SET favorite = ? WHERE id = ?", (int(bool(favorite)), rid))
            if color is not None:
                self.db.execute("UPDATE document SET color = ? WHERE id = ?", (color, rid))

    def first_favorites(self, folders):
        """Each of the usual folders starts as a favourite, once. The note in meta says which had their turn, so one that was taken out stays out."""
        r = self.db.execute("SELECT v FROM meta WHERE k = 'folder_favorites'").fetchone()
        had = json.loads(r[0]) if r else []
        new = [f for f in folders if f not in had]
        if not new:
            return
        with _lock, self._tx():
            for f in new:
                self.db.execute("UPDATE document SET favorite = 1 WHERE id = ?", (self.document(f),))
            self.db.execute("INSERT OR REPLACE INTO meta (k, v) VALUES ('folder_favorites', ?)", (json.dumps(had + new, ensure_ascii=False),))

    # ------------------------------------------------------------------ Kalender
    # Jeder Termin aus dem Kalender bekommt eine Zeile mit fester Nummer (T-…). Zeit, Titel und Ort gibt der Kalender vor,
    # Projekt, Teilnehmende und Notiz bleiben auch nach dem Verschieben am Termin. Private Termine bleiben draußen.
    def kalender_sync(self, events, von, bis, frisch=True):
        """events: [{start, end, title, loc, allday, recurring, kid}] im Fenster von..bis (JJJJ-MM-TT). frisch=False (alter
        Zwischenstand): nur nachschlagen, nichts ändern. Gibt (zuordnung, bericht); zuordnung: „Beginn|Titel“ → Angaben."""
        E = kal_vorbereiten(events)
        rows = [dict(x) for x in self.db.execute(READ["termin"] + " WHERE x.geloescht IS NULL AND x.quelle <> 'block'")]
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
                 "status": "eingeplant"} for r in self.db.execute(READ["termin"] + " WHERE x.quelle = 'block' AND x.geloescht IS NULL AND length(x.beginn) > 10 ORDER BY x.beginn")]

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
            k._open(":memory:")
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
        sql = "%s%s ORDER BY x.%s COLLATE NOCASE" % (READ[typ], "" if deleted else " WHERE x.geloescht IS NULL", "beginn" if typ == "termin" else "name")
        return [dict(r) for r in self.db.execute(sql)]

    def get(self, typ, rid):
        self._typ(typ)
        r = self.db.execute(READ[typ] + " WHERE x.id = ?", (rid,)).fetchone()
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
                r = self.db.execute(READ[t] + " WHERE x.nr = ?", (int(mn.group(2)),)).fetchone()
                if r and (deleted or not r["geloescht"]):
                    return t, dict(r)
        for t in types:
            r = self.get(t, name)
            if r and (deleted or not r["geloescht"]):
                return t, r
        for t in types:
            col = "titel" if t == "termin" else "name"
            r = self.db.execute("%s WHERE fold(x.%s) = ? %s ORDER BY x.geloescht IS NOT NULL" % (READ[t], col, "" if deleted else "AND x.geloescht IS NULL"),
                                (fold(name),)).fetchone()
            if r:
                return t, dict(r)
        for t in types:
            a = self.db.execute("SELECT ref_id FROM alias WHERE fold(name) = ? AND typ = ? AND kind = 'name'", (fold(name), t)).fetchone()
            if a:
                r = self.get(t, a["ref_id"])
                if r and (deleted or not r["geloescht"]):
                    return t, r
        return None, None

    def aliases(self, rid):
        return [r["name"] for r in self.db.execute("SELECT name FROM alias WHERE ref_id = ? AND kind = 'name' ORDER BY name", (rid,))]

    def tags(self, rid, refused=0):
        return [r["tag"] for r in self.db.execute("SELECT tag FROM organisation_tag WHERE organisation_id = ? AND refused = ? ORDER BY tag", (rid, refused))]

    def _put_tags(self, rid, add=(), drop=()):
        for L, refused in ((drop, 1), (add, 0)):
            for t in L:
                self.db.execute("INSERT INTO organisation_tag (organisation_id, tag, refused) VALUES (?,?,?) ON CONFLICT (organisation_id, tag) DO UPDATE SET refused = excluded.refused", (rid, t, refused))

    def change_tags(self, rid, add=(), drop=()):
        """Give an organisation tags and take some away. drop also refuses a suggestion. Gives the number in the log for undo."""
        add, drop = ([t for t in dict.fromkeys(tag(x) for x in L) if t] for L in (add, drop))
        if not add and not drop:
            raise KernFehler("Ein Tag braucht mindestens zwei Zeichen, darunter einen Buchstaben.")
        with _lock, self._tx():
            old = self._snapshot("organisation", rid)
            if not old or old["geloescht"]:
                raise KernFehler("Organisation nicht gefunden")
            self._put_tags(rid, add, drop)
            self._log("organisation", rid, "geändert", "Tags von %s" % old["name"], old, self._snapshot("organisation", rid))
            return self.db.execute("SELECT max(nr) FROM protokoll").fetchone()[0]

    def name_of(self, typ, rid, deleted=False):
        r = self.get(typ, rid) if rid else None
        return (r["titel"] if typ == "termin" else r["name"]) if r and (deleted or not r["geloescht"]) else ""

    def beteiligte(self, pid):
        """Wer heute zum Projekt gehört. Wer ausgeschieden ist, behält seine Zeile mit dem letzten Tag."""
        return [r["person_id"] for r in self.db.execute(
            "SELECT b.person_id FROM team_member b JOIN person p ON p.id = b.person_id WHERE b.projekt_id = ? AND p.geloescht IS NULL AND %s ORDER BY p.name" % MEMBER, (pid,))]

    def rollen(self, pid):
        """{Person: Rolle im Projekt}, nur wo eine eingetragen ist."""
        return dict(self.db.execute("SELECT person_id, role FROM team_member WHERE projekt_id = ? AND role <> '' AND " + MEMBER, (pid,)).fetchall())

    def teilnehmende(self, tid):
        return [r["person_id"] for r in self.db.execute(
            "SELECT t.person_id FROM teilnahme t JOIN person p ON p.id = t.person_id WHERE t.termin_id = ? AND p.geloescht IS NULL ORDER BY p.name", (tid,))]

    def other_projects(self, tid):
        """Weitere Projekte eines Termins neben dem Hauptprojekt."""
        return [r["projekt_id"] for r in self.db.execute(
            "SELECT m.projekt_id FROM meeting_project m JOIN projekt p ON p.id = m.projekt_id WHERE m.termin_id = ? AND m.main = 0 AND p.geloescht IS NULL ORDER BY p.name", (tid,))]

    def _meeting_projects(self, tid, main, others):
        self.db.execute("DELETE FROM meeting_project WHERE termin_id = ?", (tid,))
        for i, x in enumerate(dict.fromkeys([main] + list(others))):
            if x and self.get("projekt", x):
                self.db.execute("INSERT INTO meeting_project (termin_id, projekt_id, main) VALUES (?,?,?)", (tid, x, int(x == main)))

    def weitere(self, pid):
        """Weitere Organisationen einer Person neben der Hauptorganisation: [(organisation_id, name, funktion)]."""
        return [(r["organisation_id"], r["name"], r["funktion"]) for r in self.db.execute(
            "SELECT z.organisation_id, o.name, z.funktion FROM zugehoerig z JOIN organisation o ON o.id = z.organisation_id "
            "WHERE z.person_id = ? AND z.main = 0 AND z.ends_on IS NULL AND o.geloescht IS NULL ORDER BY o.name COLLATE NOCASE", (pid,))]

    def former_of(self, pid):
        """Frühere Arbeitgeber einer Person mit Zeitraum, der jüngste zuerst."""
        return [dict(r) for r in self.db.execute("SELECT z.id, o.name AS organisation, z.funktion, z.starts_on, z.ends_on FROM zugehoerig z LEFT JOIN organisation o ON o.id = z.organisation_id "
                                                 "WHERE z.person_id = ? AND z.ends_on IS NOT NULL ORDER BY z.ends_on DESC, z.id", (pid,))]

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
            elif f == "tags":
                out[f] = self.tags(row["id"])
            elif f == "organisation":
                out[f] = self.name_of("organisation", row.get("organisation_id"))
            elif f == "weitere":
                out[f] = [n + (": " + fu if fu else "") for _, n, fu in self.weitere(row["id"])]
            elif f == "kunde":
                out[f] = self.name_of("organisation", row.get("kunde_id"))
            elif f == "projekt":
                out[f] = self.name_of("projekt", row.get("projekt_id"))
            elif f == "weitere_projekte":
                out[f] = [self.name_of("projekt", x) for x in self.other_projects(row["id"])]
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
        for a in self.db.execute("SELECT typ, ref_id FROM alias WHERE fold(name) = ? AND kind = 'name' AND ref_id IS NOT ?", (fold(name), own_id)).fetchall():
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
            elif f == "weitere_projekte":
                cols[f] = [x for x in (self._ref("projekt", y, f) for y in as_list(v)) if x]
            elif kind.startswith("verweisliste:"):
                links = [self._ref("person", x, f) for x in as_list(v)]
            elif f == "alias":
                al = [clean(x, 120) for x in as_list(v) if clean(x, 120)]
            elif f == "tags":
                cols[f] = [t for t in dict.fromkeys(tag(x) for y in as_list(v) for x in y.split(",")) if t]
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
        if typ == "organisation":
            marks = {"set": self.tags(rid), "refused": self.tags(rid, 1)}
            if any(marks.values()):         # entries of the log from before 2.40.0 do not know it
                r["_tags"] = marks
        if typ == "person":
            r["_orgs"] = [dict(x) for x in self.db.execute("SELECT id, organisation_id, funktion, main, starts_on, ends_on FROM zugehoerig WHERE person_id = ? ORDER BY id", (rid,))]
        if typ == "projekt":
            r["_links"] = [dict(x) for x in self.db.execute("SELECT person_id, role, ends_on FROM team_member WHERE projekt_id = ? ORDER BY person_id", (rid,))]
        if typ == "termin":
            r["_links"] = [x["person_id"] for x in self.db.execute("SELECT person_id FROM teilnahme WHERE termin_id = ?", (rid,))]
            r["_projects"] = [x["projekt_id"] for x in self.db.execute("SELECT projekt_id FROM meeting_project WHERE termin_id = ? AND main = 0 ORDER BY projekt_id", (rid,))]
        return r

    def _restore(self, typ, snap):
        rid = snap["id"]
        cols = {k: v for k, v in snap.items() if not k.startswith("_") and k not in READ_ONLY.get(typ, ())}
        if self.get(typ, rid):
            self.db.execute("UPDATE %s SET %s WHERE id = ?" % (typ, ", ".join("%s = ?" % k for k in cols)), list(cols.values()) + [rid])
        else:
            self.db.execute("INSERT INTO %s (%s) VALUES (%s)" % (typ, ", ".join(cols), ", ".join("?" * len(cols))), list(cols.values()))
        self.db.execute("DELETE FROM alias WHERE ref_id = ?", (rid,))
        for a in snap.get("_alias") or []:
            self.db.execute("INSERT OR IGNORE INTO alias (name, typ, ref_id) VALUES (?,?,?)", (a, typ, rid))
        if typ == "organisation":
            self.db.execute("DELETE FROM organisation_tag WHERE organisation_id = ?", (rid,))
            marks = snap.get("_tags") or {}
            self._put_tags(rid, marks.get("set") or (), marks.get("refused") or ())
        if typ == "person":
            self.db.execute("DELETE FROM zugehoerig WHERE person_id = ?", (rid,))
            for x in snap.get("_orgs") or []:
                self.db.execute("INSERT INTO zugehoerig (id, person_id, organisation_id, funktion, main, starts_on, ends_on) VALUES (?,?,?,?,?,?,?)",
                                (x["id"], rid, x["organisation_id"], x["funktion"], x["main"], x["starts_on"], x["ends_on"]))
        if typ == "projekt":
            self._keywords(rid, as_list(snap.get("erkennung")))
            then = {x["person_id"]: x for x in snap.get("_links") or [] if self.get("person", x["person_id"])}
            for x in [x[0] for x in self.db.execute("SELECT person_id FROM team_member WHERE projekt_id = ?", (rid,)).fetchall()]:
                if x not in then:
                    self._team_leave(rid, x)
            for i, x in then.items():
                self.db.execute("INSERT INTO team_member (projekt_id, person_id, role, ends_on) VALUES (?,?,?,?) ON CONFLICT (projekt_id, person_id) DO UPDATE SET role = excluded.role, ends_on = excluded.ends_on",
                                (rid, i, x["role"], x["ends_on"]))
            self._bloecke_benennen(typ, rid)
        if typ == "termin":
            self.db.execute("DELETE FROM teilnahme WHERE termin_id = ?", (rid,))
            for x in snap.get("_links") or []:
                if self.get("person", x):
                    self.db.execute("INSERT OR IGNORE INTO teilnahme VALUES (?,?)", (rid, x))
            self._meeting_projects(rid, snap.get("projekt_id"), snap.get("_projects") or [])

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
            more = {f: cols.pop(f) for f in READ_ONLY.get(typ, ()) + ("weitere_projekte", "tags") if f in cols}      # they belong in other tables
            if "notiz_pfad" in more:
                cols["document_id"] = self.document(more.pop("notiz_pfad"))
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
                    self.db.execute("DELETE FROM alias WHERE ref_id = ? AND kind = 'name'", (rid,))
                    for a in al:
                        self.db.execute("INSERT OR IGNORE INTO alias (name, typ, ref_id) VALUES (?,?,?)", (a, typ, rid))
                if "tags" in more:
                    self._put_tags(rid, more["tags"], [t for t in self.tags(rid) if t not in more["tags"]])
                if typ == "person":
                    self._employ(rid, more, links)
                elif typ == "projekt":
                    if "erkennung" in more:
                        self._keywords(rid, as_list(more["erkennung"]))
                    if links is not None:
                        links = [x for x in dict.fromkeys(links) if x]
                        for x in self.beteiligte(rid):
                            if x not in links:
                                self._team_leave(rid, x)
                        for x in links:
                            self._team_join(rid, x)
                else:
                    if links is not None:
                        self.db.execute("DELETE FROM teilnahme WHERE termin_id = ?", (rid,))
                        for x in dict.fromkeys(x for x in links if x):
                            self.db.execute("INSERT OR IGNORE INTO teilnahme (termin_id, person_id) VALUES (?,?)", (rid, x))
                    if "projekt_id" in more or "weitere_projekte" in more:
                        self._meeting_projects(rid, more.get("projekt_id", (old or {}).get("projekt_id")), more.get("weitere_projekte", (old or {}).get("_projects") or []))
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
        for i, t in self.db.execute("SELECT t.id, t.titel FROM termin t JOIN meeting_project m ON m.termin_id = t.id AND m.main = 1 WHERE t.quelle = 'block' AND m.projekt_id = ? AND t.titel LIKE 'Arbeitsblock %'", (rid,)).fetchall():
            rest = t.split(" · ", 1)[1] if " · " in t else ""
            self.db.execute("UPDATE termin SET titel = ? WHERE id = ?", ("Arbeitsblock " + name + (" · " + rest if rest else ""), i))

    def _keywords(self, rid, words):
        self.db.execute("DELETE FROM alias WHERE ref_id = ? AND kind = 'keyword'", (rid,))
        for w in dict.fromkeys(words):
            self.db.execute("INSERT OR IGNORE INTO alias (name, typ, ref_id, kind) VALUES (?, 'projekt', ?, 'keyword')", (w, rid))

    def _team_join(self, rid, person):
        """Zum Projekt hinzufügen. Wer schon einmal dabei war, bekommt keine zweite Zeile, das Ende fällt weg."""
        self.db.execute("INSERT INTO team_member (projekt_id, person_id) VALUES (?,?) ON CONFLICT (projekt_id, person_id) DO UPDATE SET ends_on = CASE WHEN %s THEN ends_on END" % MEMBER, (rid, person))

    def _team_leave(self, rid, person):
        """Aus dem Projekt nehmen. Stehen in der Zeile weitere Angaben oder hat die Person hier gebucht, bleibt sie mit dem letzten Tag erhalten."""
        r = self.db.execute("SELECT * FROM team_member WHERE projekt_id = ? AND person_id = ?", (rid, person)).fetchone()
        if not r:
            return
        known = any(v not in (None, "") for f, v in dict(r).items() if f not in ("projekt_id", "person_id", "role", "ends_on"))
        if known or self.db.execute("SELECT 1 FROM time_entry t JOIN work_package a ON a.id = t.package_id WHERE a.projekt_id = ? AND t.person_id = ? AND t.deleted IS NULL LIMIT 1", (rid, person)).fetchone():
            last = (dt.date.today() - dt.timedelta(days=1)).isoformat()
            self.db.execute("UPDATE team_member SET ends_on = ? WHERE projekt_id = ? AND person_id = ? AND (ends_on IS NULL OR ends_on > ?)", (last, rid, person, last))
        else:
            self.db.execute("DELETE FROM team_member WHERE projekt_id = ? AND person_id = ?", (rid, person))

    def _employ(self, rid, haupt=None, weitere=None):
        """Organisationen einer Person setzen. haupt: {"organisation_id", "funktion"}, was fehlt, bleibt. weitere: {Organisation: Funktion} oder None.
        Jede Person hat höchstens eine Hauptorganisation, ohne sie rückt die erste weitere nach. Endet eine Zugehörigkeit, bleibt sie mit
        ihrem letzten Tag stehen. Nur was heute erst eingetragen wurde, verschwindet ganz: Das war eine Korrektur."""
        today, haupt = dt.date.today().isoformat(), haupt or {}
        p = self.get("person", rid)
        now_ = {r["organisation_id"]: dict(r) for r in self.db.execute("SELECT * FROM zugehoerig WHERE person_id = ? AND ends_on IS NULL", (rid,))}
        org, fu = haupt.get("organisation_id", p["organisation_id"]), haupt.get("funktion", p["funktion"])
        rest = dict(weitere) if weitere is not None else {o: r["funktion"] for o, r in now_.items() if not r["main"] and o}
        rest.pop(org, None)
        if not org:
            first = next(iter(sorted((o for o in rest if self.name_of("organisation", o)), key=lambda o: fold(self.name_of("organisation", o)))), None)
            if first:
                org, fu = first, rest.pop(first) or fu
        want = {o: (f, 0) for o, f in rest.items()}
        if org or fu:
            want[org] = (fu, 1)
        fresh = str(p["erstellt"] or "")[:10] == today
        moved = False
        self.db.execute("UPDATE zugehoerig SET main = 0 WHERE person_id = ? AND organisation_id IS NOT NULL", (rid,))
        for o, r in now_.items():
            if o in want:
                continue
            if fresh or r["starts_on"] == today or not o:
                self.db.execute("DELETE FROM zugehoerig WHERE id = ?", (r["id"],))
            else:
                self.db.execute("UPDATE zugehoerig SET ends_on = ? WHERE id = ?", (today, r["id"]))
                moved = moved or bool(r["main"])
        for o, (f, main) in want.items():
            if o in now_:
                self.db.execute("UPDATE zugehoerig SET funktion = ?, main = ? WHERE id = ?", (f, main, now_[o]["id"]))
            else:
                self.db.execute("INSERT INTO zugehoerig (id, person_id, organisation_id, funktion, main, starts_on) VALUES (?,?,?,?,?,?)",
                                (project_basics.new_id("bel"), rid, o, f, main, today if main and moved else None))

    def former_remove(self, rid, zid):
        """Einen früheren Arbeitgeber aus der Liste nehmen, weil er nie einer war."""
        with _lock, self._tx():
            old = self._snapshot("person", rid)
            if not old or not any(x["id"] == zid and x["ends_on"] for x in old["_orgs"]):
                raise KernFehler("Eintrag nicht gefunden")
            self.db.execute("DELETE FROM zugehoerig WHERE id = ?", (zid,))
            self._log("person", rid, "geändert", "Frühere Organisation von %s entfernt" % old["name"], old, self._snapshot("person", rid))
            return self.db.execute("SELECT max(nr) FROM protokoll").fetchone()[0]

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

    def link(self, projekt, person, add=True):
        _, p = self.find(projekt, "projekt")
        _, pe = self.find(person, "person")
        if not p or not pe:
            raise KernFehler("Projekt oder Person nicht gefunden")
        with _lock, self._tx():
            old = self._snapshot("projekt", p["id"])
            if add:
                self._team_join(p["id"], pe["id"])
            else:
                self._team_leave(p["id"], pe["id"])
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
            self._team_join(p["id"], pe["id"])
            self.db.execute("UPDATE team_member SET role = ? WHERE projekt_id = ? AND person_id = ?", (rolle, p["id"], pe["id"]))
            self.db.execute("UPDATE projekt SET geaendert = ? WHERE id = ?", (now(), p["id"]))
            self._log("projekt", p["id"], "geändert", "Rolle von %s in %s: %s" % (pe["name"], p["name"], rolle or "aus der Funktion"),
                      old, self._snapshot("projekt", p["id"]))
        return p["id"]

    def users(self, typ, rid):
        """Wer verweist noch auf diesen Datensatz? Für die Warnung vor dem Löschen."""
        if typ == "organisation":
            return ([("Projekt", r["name"]) for r in self.db.execute("SELECT name FROM projekt WHERE kunde_id = ? AND geloescht IS NULL ORDER BY name", (rid,))] +
                    [("Person", r["name"]) for r in self.db.execute("SELECT name FROM person WHERE geloescht IS NULL AND id IN "
                                                                     "(SELECT person_id FROM zugehoerig WHERE organisation_id = ? AND ends_on IS NULL) ORDER BY name", (rid,))] +
                    [("Auftrag", r["name"]) for r in self.db.execute("SELECT c.name FROM contract c JOIN projekt p ON p.id = c.projekt_id WHERE c.client_id = ? AND c.deleted IS NULL "
                                                                     "AND p.geloescht IS NULL ORDER BY c.name", (rid,))] +
                    [("Nachweis", r["name"]) for r in self.db.execute("SELECT name FROM evidence WHERE organisation_id = ? AND deleted IS NULL ORDER BY name", (rid,))])
        if typ == "projekt":
            return ([("Termin", r["titel"]) for r in self.db.execute("SELECT t.titel FROM termin t JOIN meeting_project m ON m.termin_id = t.id WHERE m.projekt_id = ? AND t.geloescht IS NULL", (rid,))] +
                    [("Arbeitspaket", r["name"]) for r in self.db.execute("SELECT name FROM work_package WHERE projekt_id = ? AND deleted IS NULL ORDER BY position", (rid,))])
        if typ == "person":
            return [("Arbeitspaket", n) for n in project_plan.packages_of(self, rid)] + [("Buchung", n) for n in project_plan.booked_in(self, rid)]
        return []

    def _not_in_use(self, typ, old):
        """Verständliche Meldung, wenn an einer Organisation, einer Person oder einem Projekt noch etwas hängt."""
        if typ == "projekt":
            booked = self.db.execute("SELECT coalesce(sum(t.minutes), 0) FROM time_entry t JOIN work_package w ON w.id = t.package_id WHERE w.projekt_id = ? AND t.deleted IS NULL", (old["id"],)).fetchone()[0]
            bills = self.db.execute("SELECT count(*) FROM invoice i JOIN contract c ON c.id = i.contract_id WHERE c.projekt_id = ? AND i.deleted IS NULL AND i.status <> 'draft'", (old["id"],)).fetchone()[0]
            if booked or bills:
                raise KernFehler("„%s“ hat %s und bleibt deshalb erhalten. Mit dem Status „%s“ verschwindet es aus den laufenden Projekten." % (
                    old["name"], " und ".join(x for x, n in (("gebuchte Stunden", booked), ("gestellte Rechnungen", bills)) if n), project_status.STATES[-1]))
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
            if typ == "person" and self.db.execute("SELECT 1 FROM protokoll WHERE typ = 'person' AND ref_id = ? AND aktion = ?", (rid, project_plan.FINAL[2])).fetchone():
                raise KernFehler("Die Daten dieser Person wurden endgültig gelöscht und lassen sich nicht zurückholen.")
            if typ != "termin" and self._name_taken(old["name"], rid):
                raise KernFehler("Der Name „%s“ ist inzwischen anders vergeben." % old["name"])
            self._aliases_free(old.get("_alias"), rid)
            self.db.execute("UPDATE %s SET geloescht = NULL, geaendert = ? WHERE id = ?" % typ, (now(), rid))
            self._log(typ, rid, "wiederhergestellt", self._label(typ, rid), old, self._snapshot(typ, rid))

    def _aliases_free(self, names, rid):
        for a in names or []:
            if self._name_taken(a, rid):
                raise KernFehler("Der weitere Name „%s“ gehört inzwischen zu einem anderen Datensatz." % a)

    def _before_upgrade(self, r):
        """Einträge von vor der letzten Umstellung beschreiben Felder, die es so nicht mehr gibt."""
        return r["nr"] <= upgrade.note(self.db).get("last", 0) and r["typ"] != "organisation"

    def undo(self, nr):
        with _lock:
            r = self.db.execute("SELECT * FROM protokoll WHERE nr = ?", (int(nr),)).fetchone()
            if not r:
                raise KernFehler("Eintrag nicht gefunden")
            if r["zurueck"]:
                raise KernFehler("Schon zurückgenommen")
            if self._before_upgrade(r):
                raise KernFehler("Dieser Eintrag stammt aus der Zeit vor der Umstellung auf 2.7.0. Er bleibt lesbar, lässt sich aber nicht mehr zurücknehmen.")
            if r["typ"] == project_plan.LOG_TYPE and r["vorher"]:
                return project_plan.undo(self, r)
            if r["typ"] == "aufgabe":
                return tasks.undo(self, r)
            if r["typ"] in ("event", "post", "topic", "source", "study", "finding", "topic_event"):
                return events_posts.undo(self, r)
            if r["typ"] not in TYPES or not r["ref_id"] or r["aktion"] in project_plan.FINAL:
                raise KernFehler("Dieser Eintrag lässt sich hier nicht zurücknehmen")
            cur = self._snapshot(r["typ"], r["ref_id"])
            after = json.loads(r["nachher"]) if r["nachher"] else None
            neben = ("geaendert", "notiz_pfad", "document_id", "frueher")      # den Pfad pflegt der Abgleich, er ist keine Änderung des Menschen
            if r["typ"] == "termin" and cur and aus_kalender(cur):
                neben += KAL_NEBEN                    # seitdem im Kalender verschoben: das stört das Zurücknehmen nicht
            # Einträge aus älteren Versionen kennen neue Spalten nicht: fehlend und leer ist dasselbe
            sicht = lambda d: {k: v for k, v in dict(d, **({"phase": project_status.label(d), "paused": ""} if "phase" in d else {})).items() if k not in neben and v not in (None, "")}
            if after and cur and sicht(cur) != sicht(after):
                raise KernFehler("Seitdem hat sich der Datensatz wieder geändert. Nimm zuerst die späteren Änderungen zurück.")
            with self._tx():
                if r["aktion"] == "zusammengeführt":
                    (self._split_orgs if r["typ"] == "organisation" else self._trennen)(json.loads(r["vorher"]))
                elif r["vorher"]:
                    before = json.loads(r["vorher"])
                    if cur and "document_id" in cur:
                        before["document_id"] = cur["document_id"]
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
            job = {"organisation_id": haupt or haupt_w, "funktion": b["funktion"] or (w["funktion"] if haupt in (None, haupt_w) else "")}
            notiz = [x.strip() for x in (b["notiz"], w["notiz"]) if x.strip()]
            if len(notiz) == 2 and notiz[1] in notiz[0]:
                notiz.pop()
            neu["notiz"] = "\n\n".join(notiz)
            neu["geaendert"] = now()
            self.db.execute("UPDATE person SET %s WHERE id = ?" % ", ".join("%s = ?" % f for f in neu), list(neu.values()) + [b["id"]])
            weitere = {oid: fu for oid, _, fu in self.weitere(w["id"])}
            if haupt and haupt_w and haupt_w != haupt:
                weitere[haupt_w] = w["funktion"]
            weitere.update({oid: fu or weitere.get(oid, "") for oid, _, fu in self.weitere(b["id"])})
            self.db.execute("DELETE FROM zugehoerig WHERE person_id = ? AND ends_on IS NULL", (w["id"],))
            self.db.execute("UPDATE zugehoerig SET person_id = ? WHERE person_id = ?", (b["id"], w["id"]))
            self._employ(b["id"], job, weitere)
            zog = {"team": [], "teilnahme": [], "aufgabe": []}
            for x in [dict(x) for x in self.db.execute("SELECT * FROM team_member WHERE person_id = ?", (w["id"],))]:
                da = self.db.execute("SELECT * FROM team_member WHERE projekt_id = ? AND person_id = ?", (x["projekt_id"], b["id"])).fetchone()
                da = dict(da) if da else None
                zog["team"].append([x, da])
                self.db.execute("DELETE FROM team_member WHERE projekt_id = ? AND person_id IN (?, ?)", (x["projekt_id"], w["id"], b["id"]))
                both = x | {f: v for f, v in (da or {}).items() if v not in (None, "")}
                self._team_row(both | {"person_id": b["id"], "ends_on": both["ends_on"] if x["ends_on"] and (not da or da["ends_on"]) else None})
            for x in self.db.execute("SELECT termin_id FROM teilnahme WHERE person_id = ?", (w["id"],)).fetchall():
                da = self.db.execute("SELECT 1 FROM teilnahme WHERE termin_id = ? AND person_id = ?", (x["termin_id"], b["id"])).fetchone()
                zog["teilnahme"].append([x["termin_id"], bool(da)])
                self.db.execute("INSERT OR IGNORE INTO teilnahme VALUES (?,?)", (x["termin_id"], b["id"]))
            zog["aufgabe"] = tasks.move_person(self, w["id"], b["id"])
            zog["plan"] = project_plan.move_person(self, w["id"], b["id"])
            self.db.execute("DELETE FROM teilnahme WHERE person_id = ?", (w["id"],))
            self.db.execute("DELETE FROM alias WHERE ref_id = ?", (w["id"],))
            self.db.execute("UPDATE person SET geloescht = ?, geaendert = ? WHERE id = ?", (now(), now(), w["id"]))
            for a in [w["name"]] + alt_w["_alias"]:
                if fold(a) != fold(b["name"]):
                    self.db.execute("INSERT OR IGNORE INTO alias (name, typ, ref_id) VALUES (?,?,?)", (a, "person", b["id"]))
            self._log("person", b["id"], "zusammengeführt", "%s mit %s zusammengeführt" % (w["name"], b["name"]),
                      dict(alt_b, _merge={"weg": alt_w, "zog": zog}), self._snapshot("person", b["id"]))
        return b["id"]

    def _team_row(self, x):
        self.db.execute("INSERT OR REPLACE INTO team_member (%s) VALUES (%s)" % (", ".join(x), ", ".join("?" * len(x))), list(x.values()))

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
        for mine, his in zog["team"]:
            if not self.get("projekt", mine["projekt_id"]):
                continue
            self.db.execute("DELETE FROM team_member WHERE projekt_id = ? AND person_id = ?", (mine["projekt_id"], b))
            for x in (mine, his):
                if x:
                    self._team_row(x)
        for tid, da in zog["teilnahme"]:
            if not self.get("termin", tid):
                continue
            if not da:
                self.db.execute("DELETE FROM teilnahme WHERE termin_id = ? AND person_id = ?", (tid, b))
            self.db.execute("INSERT OR IGNORE INTO teilnahme VALUES (?,?)", (tid, w))
        tasks.move_person_back(self, zog["aufgabe"], w, b)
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

    # ------------------------------------------------------------------ Duplicate organisations
    def org_views(self):
        """Every organisation with its other names, the way orgs_alike compares them."""
        more = {}
        for a in self.db.execute("SELECT name, ref_id FROM alias WHERE typ = 'organisation' AND kind = 'name'"):
            more.setdefault(a["ref_id"], []).append(a["name"])
        return [dict(o, alias=more.get(o["id"], [])) for o in self.rows("organisation")]

    def like_org(self, name):
        """Names of the organisations a new name probably means. Empty if the name is known."""
        if self.find(name, "organisation")[1]:
            return []
        new = {"name": link_name(name), "kurz": "", "alias": []}
        return [o["name"] for o in self.org_views() if orgs_alike(new, o)]

    def fuller_org(self, a, b):
        """(drop, keep): the entry with more projects, people and fields stays."""
        def weight(o):
            one = lambda sql: self.db.execute(sql, (o["id"],)).fetchone()[0]
            return (one("SELECT count(*) FROM projekt WHERE kunde_id = ? AND geloescht IS NULL"),
                    sum(bool(str(o[f] or "").strip()) for f in ORG_FILL + ("notiz",)),
                    one("SELECT count(*) FROM zugehoerig WHERE organisation_id = ? AND ends_on IS NULL"), -(o["nr"] or 0))
        return (a, b) if weight(a) < weight(b) else (b, a)

    def duplicate_orgs(self):
        """Organisations that probably are one and the same: [(drop, keep, reason)]. The own organisations stay out."""
        L = [o for o in self.org_views() if o["art"] != "intern"]
        return [self.fuller_org(a, b) + (why,) for i, a in enumerate(L) for b in L[i + 1:] for why in [orgs_alike(a, b)] if why]

    def merge_orgs(self, one, other, name=""):
        """Two entries mean the same organisation. Projects, people, contracts and evidence go to the fuller entry, empty fields are filled,
        what is there stays. The logo comes along if the fuller entry has none; otherwise it stays with the deleted entry. name says which of the two names holds, the other one becomes a further name, so old [[links]] keep working.
        One entry in the log, "undo" takes all of it back."""
        a, b = (self.find(x, "organisation")[1] for x in (one, other))
        if not a or not b:
            raise KernFehler("Organisation nicht gefunden: %s" % (other if a else one))
        if a["id"] == b["id"]:
            raise KernFehler("Das ist schon derselbe Eintrag.")
        if "intern" in (a["art"], b["art"]):
            raise KernFehler("Die eigene Organisation lässt sich nicht zusammenführen.")
        w, b = self.fuller_org(a, b)
        name = link_name(name) or b["name"]
        if name not in (w["name"], b["name"]):
            raise KernFehler("Bitte einen der beiden Namen wählen.")
        with _lock, self._tx():
            old_b, old_w = self._snapshot("organisation", b["id"]), self._snapshot("organisation", w["id"])
            new = {f: w[f] for f in ORG_FILL if not str(b[f] or "").strip() and str(w[f] or "").strip()}
            if b["art"] == "kontakt" or (w["art"] == "kunde" and b["art"] == "interessent"):
                new["art"] = w["art"]
            marks = [x.get("_tags") or {"set": [], "refused": []} for x in (old_b, old_w)]
            tags = {f: list(dict.fromkeys(marks[0][f] + marks[1][f])) for f in ("set", "refused")}          # a tag one of them has stays, _put_tags writes those last
            notes = [x.strip() for x in (b["notiz"], w["notiz"]) if x.strip()]
            if len(notes) == 2 and notes[1] in notes[0]:
                notes.pop()
            new.update(notiz="\n\n".join(notes), name=name, geaendert=now())
            moved = {"projekt": [], "evidence": [], "people": []}
            for t, col in (("projekt", "kunde_id"), ("evidence", "organisation_id")):
                moved[t] = [r[0] for r in self.db.execute("SELECT id FROM %s WHERE %s = ?" % (t, col), (w["id"],)).fetchall()]
                self.db.execute("UPDATE %s SET %s = ? WHERE %s = ?" % (t, col, col), (b["id"], w["id"]))
            moved["contract"] = project_plan.move_client(self, w["id"], b["id"])
            for x in [dict(r) for r in self.db.execute("SELECT * FROM zugehoerig WHERE organisation_id = ? ORDER BY id", (w["id"],))]:
                y = None if x["ends_on"] else self.db.execute("SELECT * FROM zugehoerig WHERE person_id = ? AND organisation_id = ? AND ends_on IS NULL", (x["person_id"], b["id"])).fetchone()
                if not y:
                    moved["people"].append([x, None, None])
                    self.db.execute("UPDATE zugehoerig SET organisation_id = ? WHERE id = ?", (b["id"], x["id"]))
                    continue
                first, second = (x, y) if x["main"] else (y, x)          # stood at both: the main one names the function
                after = {"funktion": first["funktion"] or second["funktion"], "main": max(x["main"], y["main"])}
                moved["people"].append([x, dict(y), after])
                self.db.execute("DELETE FROM zugehoerig WHERE id = ?", (x["id"],))
                self.db.execute("UPDATE zugehoerig SET funktion = ?, main = ? WHERE id = ?", (after["funktion"], after["main"], y["id"]))
            self._restore("organisation", dict(old_w, geloescht=now(), geaendert=now(), _alias=[]))
            self._restore("organisation", dict(old_b, _tags=tags, _alias=[n for n in dict.fromkeys(old_b["_alias"] + [b["name"], w["name"]] + old_w["_alias"]) if fold(n) != fold(name)], **new))
            src, dst = self._logo(w["id"]), self._logo(b["id"])
            if src.is_file() and not dst.exists():
                moved["logo"] = hashlib.sha256(src.read_bytes()).hexdigest()
            self._log("organisation", b["id"], "zusammengeführt", "%s und %s zusammengeführt" % (w["name"], b["name"]),
                      dict(old_b, _merge={"weg": old_w, "moved": moved}), self._snapshot("organisation", b["id"]))
            if "logo" in moved:
                self._move_logo(src, dst)
        return b["id"]

    def _logo(self, oid):
        import org_logos                          # only needed here, it brings the whole web part along
        return org_logos.path(self.root, oid)

    def _move_logo(self, src, dst):
        """The picture is named after the entry it belongs to, so it moves with it. Last step of a change: if the move refuses, nothing is changed."""
        import einsortieren
        einsortieren.verschieben(src, dst.parent, dst.name)

    def _split_orgs(self, before):
        """Take a merge of organisations back. What was changed since then stays the way it is."""
        m = before.pop("_merge")
        b, w, moved = before["id"], m["weg"]["id"], m["moved"]
        if not (self.get("organisation", w) or {}).get("geloescht"):
            raise KernFehler("Der zusammengeführte Eintrag wurde inzwischen wiederhergestellt.")
        self._restore("organisation", before)
        for n in [m["weg"]["name"]] + list(m["weg"].get("_alias") or []):
            if self._name_taken(n, w):
                raise KernFehler("Der Name „%s“ ist inzwischen anders vergeben." % n)
        self._restore("organisation", m["weg"])
        for t, col in (("projekt", "kunde_id"), ("evidence", "organisation_id")):
            for i in moved[t]:
                self.db.execute("UPDATE %s SET %s = ? WHERE id = ? AND %s = ?" % (t, col, col), (w, i, b))
        project_plan.move_client_back(self, moved["contract"])
        for x, y, after in moved["people"]:
            if not y:
                self.db.execute("UPDATE zugehoerig SET organisation_id = ? WHERE id = ? AND organisation_id = ?", (w, x["id"], b))
                continue
            if not self.db.execute("UPDATE zugehoerig SET funktion = ?, main = ? WHERE id = ? AND funktion = ? AND main = ? AND ends_on IS NULL",
                                   (y["funktion"], y["main"], y["id"], after["funktion"], after["main"])).rowcount:
                continue
            self.db.execute("INSERT INTO zugehoerig (%s) VALUES (%s)" % (", ".join(x), ", ".join("?" * len(x))), list(x.values()))
        src, dst = self._logo(b), self._logo(w)
        if moved.get("logo") and src.is_file() and not dst.exists() and hashlib.sha256(src.read_bytes()).hexdigest() == moved["logo"]:
            self._move_logo(src, dst)

    def neu_pruefen(self, name, typ="person"):
        """Vor dem Anlegen durch die KI: Gab es den Namen schon (gelöscht), oder gibt es eine fast gleich geschriebene Person oder Organisation?"""
        if typ == "organisation":
            like = self.like_org(name)
            if like:
                raise KernFehler("Es gibt schon „%s“. Gemeint ist vermutlich diese Organisation. Ist es wirklich eine andere, dann mit \"trotzdem\": true." % like[0])
            return
        r = self.db.execute("SELECT id FROM person WHERE fold(name) = ? AND geloescht IS NOT NULL", (fold(link_name(name)),)).fetchone()
        if r:
            raise KernFehler("„%s“ wurde in der App gelöscht und wird nicht von selbst neu angelegt. Hat die Nutzerin oder der Nutzer "
                             "ausdrücklich darum gebeten, dann mit \"trotzdem\": true." % name)
        for p in self.rows("person"):
            if namen_aehnlich(name, p["name"], leer=True):
                raise KernFehler("Es gibt schon „%s“. Gemeint ist vermutlich diese Person (Hörfehler oder Tippfehler). Ist es wirklich "
                                 "jemand anderes, dann mit \"trotzdem\": true." % p["name"])

    def hinweise_add(self, notes):
        """Hinweise aus Abgleichen dauerhaft merken (die Datenprüfung zeigt sie). Ältere Hinweise fallen erst bei mehr als 500 weg, damit eine Umstellung keine verdrängt."""
        if not notes:
            return
        old = self.hinweise()
        stamp = now()[:16].replace("T", " ")
        new = [dict(n, zeit=stamp) for n in notes]
        keep = [o for o in old if not any(o.get("text") == n.get("text") for n in new)]
        self.db.execute("INSERT OR REPLACE INTO meta VALUES ('hinweise', ?)", (json.dumps((keep + new)[-500:], ensure_ascii=False),))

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
        for r in self.db.execute("SELECT nr, zeit, quelle, typ, ref_id, aktion, text, zurueck FROM protokoll ORDER BY nr DESC LIMIT ?", (limit,)):
            r = dict(r)
            r["geht"] = r["typ"] in TYPES + (project_plan.LOG_TYPE, "aufgabe") and bool(r["ref_id"]) and not self._before_upgrade(r) and r["aktion"] not in ("zurückgenommen",) + project_plan.FINAL
            out.append(r)
        return out

    def protokoll_eintrag(self, nr):
        r = self.db.execute("SELECT * FROM protokoll WHERE nr = ?", (nr,)).fetchone()
        return dict(r, vorher=json.loads(r["vorher"]) if r["vorher"] else None) if r else None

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
            if v["tags"]:        # only if there are any, other files stay as they are
                fm.append("tags: " + json.dumps(v["tags"], ensure_ascii=False))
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
            if r["notiz_pfad"] and "/" in r["notiz_pfad"] and project_plan.exists(self, r["id"]) and (self.root / r["notiz_pfad"]).is_file():       # fehlt der Ordner, legt der Plan keinen neuen an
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
        """Notiztexte aus Obsidian jetzt übernehmen (vor dem Speichern aus der Karte)."""
        with _lock:
            self._adopt({r["pfad"]: dict(r) for r in self.db.execute("SELECT * FROM spiegel")}, [])

    def _adopt(self, known, notes):
        """Der freie Text unter dem Hinweis kommt in die Datenbank, sonst nichts. Ein umbenannter Dateiname ändert keinen Namen:
        work/place meldet ihn, mirror() schreibt die Datei unter dem richtigen Namen neu."""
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
                notes.append({"art": "hand", "text": "Die Datei von %s wurde in „%s“ umbenannt. In work/place gilt weiter %s. Soll der neue Name gelten, ändere ihn unter Kontakte." % (row["name"], p.stem, row["name"]), "rel": old_rel})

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

            def binned(rel, why):       # eine Datei, die sich nicht wegräumen lässt, hält die anderen nicht auf
                try:
                    trash(rel, why)
                    return True
                except OSError as ex:
                    notes.append({"art": "kern", "text": NOT_BINNED % (rel, ex.strerror or ex), "rel": rel})
                    return False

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
                        # Datei von vor der Datenbank (oder gleichnamige fremde Datei): Original aufheben
                        if trash and not binned(rel, "Vor Übernahme in die Datenbank: " + Path(rel).stem):
                            continue
                        notes.append({"art": "hand", "text": "%s gab es schon als eigene Datei. Sie liegt im Papierkorb, die Datenbank gilt." % rel, "rel": rel})
                    elif not k or _hash(cur) != k["hash"]:
                        if trash and not binned(rel, "Kern-Datei von Hand geändert: " + Path(rel).stem):
                            continue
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
                        binned(rel, "Kern-Datei ohne Datensatz: " + p.stem)
            for rel, k in known.items():
                if rel in want:
                    continue
                p = self.root / rel
                twin = next((self.root / w for w in want if w.lower() == rel.lower()), None)
                same = twin is not None and twin.exists() and p.exists() and os.path.samefile(p, twin)
                if p.is_file() and not same and trash and not binned(rel, "Kern-Datei ersetzt: " + Path(rel).stem):
                    continue        # umbenannt oder gelöscht: alte Spiegel-Datei aus dem Weg, sonst beim nächsten Abgleich noch einmal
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
    def import_files(self, frontmatter_fn, apply=True, types=TYPES, pick=None):
        """Baut den Kern aus vorhandenen Markdown-Dateien (Organisationen/, Personen/, Projekte/, Termine/).
        Gibt einen Bericht. Mit apply=False nur Probelauf (alles in einer Transaktion, danach zurückgerollt).
        pick(typ, pfad): nur diese Dateien."""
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
            if t in types and (pick is None or pick(t, rel)):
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


# Filled from the other entry when two organisations are merged. The status of a client is not: empty means "active" there.
ORG_FILL = ("kurz", "region", "ort", "adresse", "website", "telefon", "email", "wiedervorlage")
ORG_KINDS = {"stadt": "stadt", "landeshauptstadt": "stadt", "hansestadt": "stadt", "kreisstadt": "stadt", "stadtverwaltung": "stadt", "landkreis": "kreis", "kreis": "kreis", "kreisverwaltung": "kreis",
             "lk": "kreis", "gemeinde": "gemeinde", "samtgemeinde": "samtgemeinde", "verbandsgemeinde": "samtgemeinde", "region": "region", "metropolregion": "metropolregion", "bezirk": "bezirk", "land": "land"}
ORG_FILLERS = {"gmbh", "ggmbh", "mbh", "ag", "kg", "co", "ug", "ohg", "gbr", "se", "ev", "eg", "e", "v", "g", "kgaa", "aoer", "inc", "ltd", "partner", "und", "u", "fuer", "der", "die", "das", "des", "dem", "den", "im", "in", "am", "an", "zu", "zur", "von", "vom", "haftungsbeschraenkt"}


@functools.lru_cache(maxsize=8192)
def org_words(name):
    """(words that carry the name, kinds of municipality) of an organisation, without legal form and small words."""
    s = fold(name)
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        s = s.replace(a, b)
    words = re.findall(r"[a-z0-9]+", s)
    kinds = frozenset(ORG_KINDS[w] for w in words if w in ORG_KINDS)
    return tuple(w for w in words if w not in ORG_KINDS and w not in ORG_FILLERS), kinds


def _joined(s):
    """Letters and digits only, umlauts written out: „Region-Musterstadt“ and „regionmusterstadt“ are the same."""
    s = fold(s)
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        s = s.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "", s)


def name_tags(tags, orgs, people=()):
    """Which of the tags only name an organisation or a person? They are no topic. orgs: [{name, kurz, alias}], people: full names.
    „Landkreis Musterberg-Beispielau“ also stands for „musterberg“, a name without a kind of municipality only counts as a whole."""
    names = {_joined(p) for p in people if len(str(p).split()) > 1}
    for o in orgs:
        names.add(_joined(o.get("kurz") or ""))
        for n in [o.get("name") or ""] + list(o.get("alias") or []):
            words, _ = org_words(n)
            names |= {_joined(n), "".join(words)}
            if fold(n).split(" ")[0] in ORG_KINDS:
                names |= {w for w in words if len(w) >= 4}
    names.discard("")
    return {t for t in tags if _joined(t) in names or "".join(org_words(t)[0]) in names}


def org_names_alike(a, b):
    """Do two names mean the same organisation? The same words, one word with a slip of the pen, or one name that holds all of a long other one.
    Stadt, Landkreis and Region of the same name are different organisations."""
    (wa, ka), (wb, kb) = org_words(a), org_words(b)
    if not wa or not wb or (ka and kb and ka != kb):
        return False
    sa, sb = set(wa), set(wb)
    if sa == sb or "".join(wa) == "".join(wb):
        return True
    if min(len(sa), len(sb)) >= 3 and (sa <= sb or sb <= sa):
        return True
    if len(wa) != len(wb):
        return False
    odd = [(x, y) for x, y in zip(wa, wb) if x != y]
    return len(odd) == 1 and min(map(len, odd[0])) >= 6 and difflib.SequenceMatcher(None, *odd[0]).ratio() >= .87


def orgs_alike(a, b):
    """Why two organisations are probably one: "name", "short" (the same short form) or "" if nothing speaks for it. a, b: {name, kurz, alias}."""
    if any(org_names_alike(x, y) for x in [a["name"]] + a["alias"] for y in [b["name"]] + b["alias"]):
        return "name"
    ka, kb = org_words(a["name"])[1], org_words(b["name"])[1]
    if ka and kb and ka != kb:
        return ""
    short = [{fold(x) for x in [o["kurz"]] + [n for n in [o["name"]] + o["alias"] if " " not in n.strip()] if len(str(x).strip()) >= 2} for o in (a, b)]
    return "short" if any(o["kurz"] and fold(o["kurz"]) in s for o, s in ((a, short[1]), (b, short[0]))) else ""


def csv_text(cols, rows):
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", quoting=csv.QUOTE_MINIMAL)
    w.writerow(cols)
    for r in rows:
        w.writerow([_cell(r.get(x) or "") for x in cols])
    return "\ufeff" + buf.getvalue()


def _said(v):
    """Ein übrig gebliebener Wert der Umstellung in Worten."""
    return ", ".join("%s: %s" % (project_plan.FIELD_LABELS.get(f, f), x) for f, x in v.items()) if isinstance(v, dict) else str(v)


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
{py} "{kern}" "{root}" plan neu "Projekt" project_plan '{{"objective": "Ziel des Projekts in einem Satz"}}'
{py} "{kern}" "{root}" stand "Projekt" "Wo das Projekt gerade steht"
```

Die IDs zeigt `plan zeigen`. Bereiche und Felder: {plan}

Eine Person steht nur einmal in der Datenbank und kann zu mehreren Organisationen gehören: `organisation` ist die
Hauptorganisation, `weitere` nennt die übrigen als „Organisation: Funktion“. `zuordnen` ergänzt, `zuordnen … --weg` löst.
Vor dem Anlegen einer Person mit `zeigen person "…"` nachsehen. Diktierte Namen sind oft falsch geschrieben: `neu person` lehnt
Namen ab, die einer vorhandenen Person ähneln oder in der App gelöscht wurden. Dann die vorhandene Person nehmen und im Text ihren
Namen schreiben. Dasselbe gilt für `neu organisation`, wenn es die Organisation unter ähnlichem Namen oder mit gleichem Kürzel schon gibt. Nur auf ausdrücklichen Wunsch der Nutzerin oder des Nutzers mit `"trotzdem": true` anlegen.
Felder: {felder}
Termine aus dem Kalender behalten ihre Nummer auch nach dem Verschieben. Änderbar sind dort `projekt`, `teilnehmende` und `notiz`;
Titel, Zeit und Ort gibt der Kalender vor.
Arten einer Organisation: {arten}. Phasen eines Projekts: {phasen}.

## Aufgaben und Zusagen

Aufgaben (A-123) stehen in der Datenbank. Die Zeile in der Notiz ist eine Ausgabe davon. Eine neue Zeile `- [ ] …` von außerhalb der App
ist nur ein Vorschlag: Erst wenn die Nutzerin oder der Nutzer ihn annimmt, bekommt sie die Kennung `🆔 A-123`. Danach zieht die Zeile bei jeder Änderung nach. Kennungen nie ändern, kopieren
oder löschen. Ändern geht so:

```
{py} "{kern}" "{root}" aufgabe zeigen "Projekt"
{py} "{kern}" "{root}" aufgabe aendern A-123 '{{"frist": "2027-01-29", "projekt": "Projekt"}}'
{py} "{kern}" "{root}" aufgabe neu '{{"text": "Bericht senden", "projekt": "Projekt", "bekommt": "Vorname Nachname", "frist": "2027-01-29"}}'
```

Felder: text, status ({states}), frist, geplant, projekt, macht, bekommt, betrifft (Personen, mehrere mit Semikolon). Eine Zusage ist eine
Aufgabe mit einer Person unter „bekommt“ (selbst zugesagt) oder „macht“ (jemand anderes hat zugesagt). Neue Aufgaben, Haken und Löschungen
nur auf ausdrücklichen Wunsch, sonst als Vorschlag wie unten.

Veranstaltungen und Beiträge für Social Media: `veranstaltung` und `beitrag`, jeweils `zeigen`, `neu '{{…}}'` und `aendern <ID> '{{…}}'`.
Felder einer Veranstaltung: {events}. Felder eines Beitrags: {posts}.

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
    return ZUGANG.format(states=", ".join(tasks.STATES), events=", ".join(events_posts.EVENT_FIELDS), posts=", ".join(events_posts.POST_FIELDS), py=py, kern=kern_file, root=root, felder=felder, plan="; ".join("%s: %s" % (t, ", ".join(f)) for t, f in project_plan.TABLES.items()), arten=", ".join(ARTEN), phasen=", ".join(PHASES))


def _task_command(k, root, rest):
    """aufgabe zeigen|neu|aendern|loeschen: the database first, then the line in the note follows."""
    import cockpit
    import tasks_note
    show = lambda t: {"id": "A-%d" % t["nr"], "text": t["text"], "status": t["status"], "frist": t["frist"], "geplant": t["geplant"], "projekt": t["projekt"], "notiz": t["pfad"],
                      **{word: tasks.names(t, role) for word, role in (("macht", "does"), ("bekommt", "gets"), ("betrifft", "about"))}}
    if rest[0] == "zeigen":
        one = tasks.get(k, rest[1]) if len(rest) > 1 and tasks.number(rest[1]) else None
        L = [one] if one else [t for t in tasks.rows(k) if len(rest) < 2 or t["projekt"].casefold() == rest[1].casefold()]
        return print(json.dumps([show(t) for t in L], ensure_ascii=False, indent=1))
    cockpit.PATHS.update(cockpit.wp_paths(root, cockpit.chosen_paths(root)))
    cockpit.WORKPLACE = True
    cfg = {"app": {}, "vault_path": str(root)}
    if rest[0] == "neu":
        new = []
        tasks_note.recorded(root, cfg, k, lambda: new.append(tasks.save(k, tasks.from_names(k, _arg_json(rest[1])))))
        print("angelegt", new[0])
    elif rest[0] == "aendern":
        tasks_note.change(root, cfg, k, [(rest[1], tasks.from_names(k, _arg_json(rest[2])))])
        print("geändert", rest[1])
    elif rest[0] == "loeschen":
        tasks_note.delete(root, cfg, k, [rest[1]])
        print("gelöscht (Rückgängig in der App unter Einstellungen › Datenbank)", rest[1])
    else:
        raise KernFehler("Unbekannter Befehl: aufgabe " + rest[0])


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
            if not d.pop("trotzdem", False) and rest[0] in ("person", "organisation"):
                k.neu_pruefen(str(d.get("name") or ""), rest[0])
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
        elif cmd == "stand" and len(rest) == 2 and rest[1].strip():
            print("ok" if project_plan.set_state(k, project_plan.project_id(k, rest[0]), rest[1], source="claude") else "unverändert")
        elif cmd == "aufgabe" and rest:
            _task_command(k, root, rest)
        elif cmd in ("veranstaltung", "beitrag") and rest:
            table = {"veranstaltung": "event", "beitrag": "post"}[cmd]
            if rest[0] == "zeigen":
                print(json.dumps(events_posts.rows(k, table), ensure_ascii=False, indent=1))
            else:
                print("geändert" if rest[0] == "aendern" else "angelegt", events_posts.save(k, table, _arg_json(rest[-1]), rest[1] if rest[0] == "aendern" else None))
        elif cmd == "protokoll":
            for r in k.protokoll(50):
                print("%(nr)s\t%(zeit)s\t%(quelle)s\t%(aktion)s\t%(text)s" % r)
        elif cmd == "pruefen":
            for i in k.pruefen():
                print("%(art)s\t%(text)s" % i)
        elif cmd != "spiegeln":
            print(__doc__)
            return 2
        if cmd in ("neu", "aendern", "beteiligen", "zuordnen", "zusammenfuehren", "loeschen", "stand", "spiegeln") or (cmd == "plan" and rest[0] != "zeigen"):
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
