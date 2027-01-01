"""Update mit Daten älterer Versionen und Rückspielen einer Sicherung: geht dabei etwas verloren?

    python werkzeuge/tests/updatetest.py <ergebnisordner>                      von den letzten beiden veröffentlichten Versionen
    python werkzeuge/tests/updatetest.py <ergebnisordner> --from v2.1.20 v2.4.0

Je Version: Der alte Programmstand (aus git, Marke v…) startet auf einem Teststand und füllt ihn mit seinen eigenen Klicktests, also so, wie ein
Mensch es mit dieser Version getan hätte. Dann übernimmt der neue Stand denselben Ordner. Geprüft wird:

  1. Jeder Eintrag der Datenbank ist noch da, jedes Feld hat denselben Wert. Was eine Umstellung absichtlich ändert, steht mit Grund in planned().
  2. Jede Notiz und jede Datei ist unverändert, jede Einstellung hat denselben Wert.
  3. Ein zweiter Start ändert nichts mehr.
  4. Wird die App beim ersten Start nach dem Update hart beendet, kommt danach dasselbe heraus.
  5. Eine Sicherung der neuen und eine der alten Version, in einen leeren Ordner zurückgespielt, enthält alles.

Unterschiede stehen vollständig in <ergebnisordner>/<version>/<test>/differences.json. Rund fünf Minuten, vier Fälle gleichzeitig.
Neue Umstellungen brauchen eine Zeile in planned().
"""
import argparse
import hashlib
import io
import json
import os
import re
import shutil
import signal
import sqlite3
import subprocess
import sys
import tarfile
import time
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
# Tests of the old version that fill the stand, each on a stand of its own, and the table that must have entries afterwards
FILL = {"controllingtest": "invoice", "projectbillingtest": "time_entry", "projectoffertest": "log_entry", "projectboardtest": "strand", "projecttest": "work_package"}
SETTINGS = {"remind_before_min": 25, "quiet_in_meetings": False, "backup_keep_min": 5}
SETTINGS_DIR = "_work-place-Einstellungen"
KILL_AFTER = (.4, .8, 1.3, 2)             # seconds after the start of the program
LOGS = ("System/Briefings/Protokoll Routinen.md",)          # every start may add lines, none may go
OPEN_FILES = {"System/Claude-Zugang.md": "nennt den Ort des Programms"}


def planned(d, old, new):
    """Reason why the update may change this, or "". Where a value moves to another place, it must stand there."""
    t, key, col, a, b = d
    why = tasks_270(d, old, new)
    if why:
        return why
    row, now = old.get(t, {}).get(key, {}), new.get(t, {}).get(key, {})
    rows = lambda table, **w: [r for r in new.get(table, {}).values() if all(r.get(k) == v for k, v in w.items())]
    before = lambda table, **w: [r for r in old.get(table, {}).values() if all(r.get(k) == v for k, v in w.items())]
    find = lambda table, **w: next(iter(rows(table, **w)), {})
    if col == "*" and a is None:                      # new row
        if t == "meta":
            return "Merker der Umstellung"
        if t == "team_member" and before("beteiligt", projekt_id=b["projekt_id"], person_id=b["person_id"]):
            return "Beteiligte stehen im Team"
        if t == "zugehoerig" and (before(t, person_id=b["person_id"], organisation_id=b["organisation_id"]) or
                                  any((r.get("organisation_id"), r.get("funktion") or "") == (b["organisation_id"], b["funktion"]) for r in before("person", id=b["person_id"]))):
            return "Arbeitgeber und Funktion stehen bei den Organisationen der Person"
        if t == "alias" and b["kind"] == "keyword" and any(b["name"] in (r.get("erkennung") or "") for r in before("projekt", id=b["ref_id"])):
            return "Stichwort für Termine"
        if t == "log_entry" and any(fold(r["text"]) == fold(b["text"]) for r in before("valid_fact", projekt_id=b["projekt_id"])):
            return "Festlegung steht im Logbuch"
        if t == "alias" and before(t, name=b["name"], typ=b["typ"], ref_id=b["ref_id"]):
            return "Weiterer Name mit seiner Art"
        if t == "project_plan" and not any(v for f, v in b.items() if f not in ("projekt_id", "objective", "created", "changed")):
            return "Ziel aus der Projektnotiz, einmal gelesen"
        if t == "protokoll" and b["quelle"] == "app" and b["text"].startswith("Ziel des Projekts geändert"):
            return "Ziel aus der Projektnotiz, einmal gelesen"
        if not old.get("source") and (t == "source" or t == "protokoll" and b["typ"] == "source"):
            return "Quellen aus den Notizen, einmal gelesen"
        if t in ("change_request", "change_item") and any(r["extra_days"] or r["extra_cents"] for r in old.get("log_entry", {}).values()):
            return "Mehraufwand steht im Änderungsantrag"
        return ""
    if col == "*" and b is None:                      # the row is gone
        if t == "beteiligt" and (a["rolle"] or "") in ("", find("team_member", projekt_id=a["projekt_id"], person_id=a["person_id"]).get("role")):
            return "Beteiligte stehen im Team"
        if t == "valid_fact" and any(fold(r["text"]) == fold(a["text"]) for r in rows("log_entry", projekt_id=a["projekt_id"])):
            return "Festlegung steht im Logbuch"
        if t == "alias" and rows(t, name=a["name"], typ=a["typ"], ref_id=a["ref_id"]):
            return "Weiterer Name mit seiner Art"
        if t == "meta" and (a["k"].startswith("kopf_") or a["k"] in ("project_model", "status_model")):
            return "Merker älterer Versionen"
        if t == "zugehoerig" and (a["funktion"] or "") in ("", *(r["funktion"] for r in rows(t, person_id=a["person_id"], organisation_id=a["organisation_id"]))):
            return "Eintrag mit eigener Nummer"
        return ""
    if (t, col) == ("meta", "v") and key == '["hinweise"]' and all(x in json.loads(b) for x in json.loads(a)):
        return "Neuer Hinweis in der Datenprüfung"
    if (t, col) == ("aufgabe", "gesehen"):
        return "Zeitpunkt des letzten Abgleichs"
    if t == "person" and col in ("organisation_id", "funktion") and (not a or any(r[col] == a for r in rows("zugehoerig", person_id=row["id"]))):
        return "Arbeitgeber und Funktion stehen bei den Organisationen der Person"
    if (t, col) == ("projekt", "erkennung") and {fold(x) for x in re.split("[;,]", a or "") if x.strip()} <= {fold(r["name"]) for r in new["alias"].values()} | {fold(row["name"])}:
        return "Stichwörter stehen bei den Namen"
    if (t, col) == ("team_member", "role") and a in (None, "") and before("beteiligt", projekt_id=row["projekt_id"], person_id=row["person_id"], rolle=b):
        return "Rolle kommt von den Beteiligten"
    if (t, col) == ("team_member", "ends_on") and not a and not before("beteiligt", projekt_id=row["projekt_id"], person_id=row["person_id"]):
        return "Hatte das Projekt schon verlassen"
    if t in ("work_package", "picture_entry") and col == "strand" and (not a or fold(find("strand", id=now.get("strand_id")).get("name")) == fold(a)):
        return "Strang ist ein eigener Eintrag"
    if (t, col) == ("work_package", "waiting") and (not a or now.get("status") == "waiting"):
        return "„Wartet“ ist ein Status"
    if (t, col) == ("work_package", "status") and b == "waiting" and row.get("waiting"):
        return "„Wartet“ ist ein Status"
    if (t, col) == ("time_entry", "days") and now.get("minutes") and (row.get("minutes") is not None or abs(now["minutes"] - a * 480) <= 1):
        return "Tage werden aus den Minuten gerechnet"
    if t == "log_entry" and col == "confirmed_on" and (not a or a in (now.get("recorded_on"), now.get("ended_on")) or a in (now.get("text") or "")):
        return "Tag der Entscheidung ist das Datum des Eintrags"
    if t == "log_entry" and col == "recorded_on" and b == row.get("confirmed_on"):
        return "Tag der Entscheidung ist das Datum des Eintrags"
    if t == "log_entry" and col in ("extra_days", "extra_cents") and (not a or rows("change_item", change_id="chr-" + row["id"], new_value=json.dumps(a)) or now.get("text") != row["text"]):
        return "Mehraufwand steht im Änderungsantrag"
    if t == "project_plan" and col not in now:        # moved to the contract with 2.2.0, a second value was kept until 2.5
        same = {"day_rate_cents": "cents", "billing_type": "kind", "contract_type": "kind"}.get(col, col)
        if not a or any(r.get(same) == a for r in rows("contract", projekt_id=row["projekt_id"]) + rows("rate")) or col in ("billing_type", "contract_type", "vat_percent", "offer_hide", "offer_template", "objective_note"):
            return "Angabe steht beim Auftrag"
    if (t, col) == ("spiegel", "hash") and derived(json.loads(key)[0]):
        return "Ausgabe der Datenbank neu geschrieben"
    return ""


def tasks_270(d, old, new):
    """The same for 2.7.0: tasks, promises, meetings, files, events and posts."""
    if "task_person" in old or "task_person" not in new:
        return ""
    sys.path.insert(0, str(ROOT))
    import upgrade_tasks as T
    t, key, col, a, b = d
    row, now = old.get(t, {}).get(key, {}), new.get(t, {}).get(key, {})
    value = lambda k: json.loads(next((r["v"] for r in new["meta"].values() if r["k"] == k), "null") or "null") or {}
    taken, left = value("files_taken_over"), json.dumps(value("upgrade_270").get("left", []), ensure_ascii=False)
    got = taken.get("new", {})
    where = lambda: next((r["path"] for r in new["document"].values() if r["id"] == now.get("document_id")), "")
    if col == "*" and a is None:
        if t == "document" and any(r.get("document_id") == b["id"] for x in ("aufgabe", "projekt", "evidence", "post_image") for r in new[x].values()):
            return "Datei steht im Verzeichnis"
        if t == "meeting_project" and any(r["id"] == b["termin_id"] and r["projekt_id"] == b["projekt_id"] for r in old["termin"].values()):
            return "Projekt eines Termins"
        if t == "aufgabe":
            if b["log_id"]:
                return "Maßnahme aus dem Logbuch ist eine Aufgabe" if any(r["id"] == b["log_id"] for r in old["log_entry"].values()) else ""
            if any(fold(r["text"]) == fold(b["text"]) for r in old.get("contract_duty", {}).values()):
                return "Pflicht aus einem Auftrag ist eine Aufgabe"
            if any(r["typ"] == "aufgabe" and r["ref_id"] == "A-%d" % b["nr"] for r in new["protokoll"].values()):
                return "Neue Aufgabe aus einer Notiz"
            return "Zusage ist eine Aufgabe" if got.get("promise") else ""
        if t == "protokoll" and b["typ"] == "aufgabe" and b["ref_id"] not in {"A-%d" % r["nr"] for r in old["aufgabe"].values()}:
            return "Neue Aufgabe aus einer Notiz"
        if t == "task_person":
            was = next((r for r in old["aufgabe"].values() if r["nr"] == b["aufgabe_nr"]), None)
            return "Person einer Aufgabe mit ihrer Rolle" if (was or {}).get("person_id") == b["person_id"] or not was or got.get("promise") or taken.get("joined") else ""
        if t == "suggestion" and got.get("same") and "same_as" in b["payload"]:
            return "Vielleicht dieselbe Aufgabe, zur Bestätigung"
        if t in ("event", "post", "post_image") and any(got.get(x) for x in ("event", "post", "image", "post_image")):
            return "Veranstaltungen und Beiträge aus ihren Notizen"
        if t == "alias" and b["kind"] == "keyword" and got.get("keyword"):
            return "Stichwort aus aliases.json"
        return ""
    if col == "*" and b is None:
        task = lambda nr: next((r for r in new["aufgabe"].values() if r["nr"] == nr), {})
        if t == "package_task" and task(a["aufgabe_nr"]).get("package_id") == a["package_id"]:
            return "Paket steht an der Aufgabe"
        if t == "task_strand" and (task(a["aufgabe_nr"]).get("strand_id") == a["strand_id"] or task(a["aufgabe_nr"]).get("package_id")):
            return "Strang steht an der Aufgabe"
        if t == "contract_duty" and any(fold(r["text"]) == fold(a["text"]) for r in new["aufgabe"].values()):
            return "Pflicht aus einem Auftrag ist eine Aufgabe"
        return ""
    if t == "meta" and key == '["nr_aufgabe"]' and int(b) >= int(a):
        return "Nächste freie Nummer"
    if (t, col) == ("termin", "projekt_id") and (not a or any((r["termin_id"], r["projekt_id"]) == (row["id"], a) for r in new["meeting_project"].values())):
        return "Projekt eines Termins"
    if (t, col) in (("projekt", "notiz_pfad"), ("evidence", "file_path"), ("aufgabe", "pfad")) and (a or "") == where():
        return "Ort der Datei steht im Verzeichnis"
    if t == "log_entry" and col in ("action", "due_on") and (not a or any(r["log_id"] == row["id"] and (r["text"] == a.strip() or r["frist"] == a) for r in new["aufgabe"].values())):
        return "Maßnahme aus dem Logbuch ist eine Aufgabe"
    if (t, col, a, b) == ("suggestion", "target_table", "package_task", "aufgabe"):
        return "Vorschlag gehört zur Aufgabe, das Paket steht dort"
    if t != "aufgabe":
        return ""
    state, binned = T.state_of(row)
    ticked = got.get("ticked") and now.get("status") == "erledigt"
    role = got.get("columns") or row.get("spalte") in T.OF_COLUMN                 # a column of one's own with a role sets the state
    if col in ("status", "state", "erledigt"):
        good = now.get("status") == state and (not binned or now.get("geloescht")) or ticked or role or (now.get("status") == "wartet" and "#zusage" in row["text"])
        return "Ein Stand je Aufgabe" if good else ""
    if col in ("note_text", "note_due", "note_status"):
        return "Vergleich mit der Notiz wird gerechnet"
    if col == "conflict" and (not a or "Verschiedenes" in left or binned):
        return "Abweichung steht in der Datenprüfung"
    if col == "person_id" and (not a or any((r["aufgabe_nr"], r["person_id"]) == (row["nr"], a) for r in new["task_person"].values())):
        return "Person einer Aufgabe mit ihrer Rolle"
    if col == "spalte" and not b and (a in ("arbeit", "wartet", "hold", "woche", "next_week", "heute", "backlog") or now.get("status") in T.CLOSED or role):
        return "Spalte folgt aus Stand und Datum"
    if col == "geplant" and not a and row.get("spalte") == "woche":
        return "„Diese Woche“ ist ein geplanter Tag"
    if col == "frist" and not a and taken.get("joined"):
        return "Frist kommt von der Zusage"
    if col == "text" and "#zusage" in a and fold(b) in fold(a):
        return "Zusage ist eine Aufgabe mit Person"
    if col == "board_position" and any(r["aufgabe_nr"] == row["nr"] and r["position"] == b for r in old.get("package_task", {}).values()):
        return "Platz im Paket"
    if col == "projekt_id" and any(r["aufgabe_nr"] == row["nr"] for r in old.get("package_task", {}).values()):
        return "Projekt des Pakets"
    return ""


def fold(s):
    return re.sub(r"[\W_]+", " ", str(s or "").casefold()).strip()


def derived(path):
    """These notes are written out of the database, their layout may change with a version."""
    return Path(path).name.startswith("Projektplan ") or Path(path).name in ("Zusagen.md", "Veranstaltungen.md", "Quellen.md", "Workplace Beiträge.md")


def git(*a):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, check=True).stdout


def releases():
    """The last two published versions before this one."""
    num = lambda s: tuple(int(x) for x in re.findall(r"\d+", s))
    own = num((ROOT / "version.txt").read_text(encoding="utf-8"))
    tags = sorted((t for t in git("tag", "-l", "v*").decode().split() if re.fullmatch(r"v\d+\.\d+\.\d+", t)), key=num)
    return [t for t in tags if num(t) < own][-2:]


class Stand:
    def __init__(self, code, work, port, log, *args):
        self.url, self.work = "http://127.0.0.1:%d" % port, work
        self.log = open(log, "a", encoding="utf-8")
        self.p = subprocess.Popen([sys.executable, str(code / "werkzeuge" / "tests" / "teststand.py"), str(work), "--port", str(port), *args], stdout=self.log, stderr=self.log)

    def ready(self):
        for _ in range(180):
            try:
                self.post("/api/ui")
                return self
            except OSError:
                if self.p.poll() is not None:
                    break
                time.sleep(.5)
        self.stop()
        raise RuntimeError("Der Teststand startet nicht, siehe " + self.log.name)

    def post(self, path, data=None):
        body = None if data is None else json.dumps(data).encode()
        with urllib.request.urlopen(urllib.request.Request(self.url + path, body, {"X-Cockpit": "1", "Content-Type": "application/json"}), timeout=60) as r:
            return json.loads(r.read())

    def settle(self):
        """Wait until the app has nothing left to write: note files and database stay the same for two seconds."""
        look = lambda: {f: f.stat().st_mtime_ns for f in (self.work / "vault").rglob("*") if f.is_file()}
        last, since, t = look(), time.time(), time.time()
        while time.time() - since < 2 and time.time() - t < 30:
            time.sleep(.4)
            now = look()
            if now != last:
                last, since = now, time.time()

    def backup(self, work):
        """Make a backup in the app and return the file."""
        self.post("/api/v2/backup/now", {})
        for _ in range(120):
            time.sleep(.5)
            if not self.post("/api/v2/backup/status", {})["running"]:
                break
        return max((work / "sicher").glob("*.zip"), key=lambda f: f.stat().st_mtime)

    def stop(self, sig=signal.SIGTERM):
        if self.p.poll() is None:
            self.p.send_signal(sig)
        self.p.wait()
        self.log.close()


def database(work):
    """{table: {key: row}} without changing the file."""
    db = sqlite3.connect((work / "vault" / "System" / "kern.db").as_uri() + "?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    out = {}
    for (t,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'").fetchall():
        info = db.execute("PRAGMA table_info(%s)" % t).fetchall()
        key = [c["name"] for c in sorted(info, key=lambda c: c["pk"]) if c["pk"]] or [c["name"] for c in info]
        out[t] = {json.dumps([r[k] for k in key], ensure_ascii=False, default=repr): dict(r) for r in db.execute("SELECT * FROM %s" % t)}
    ok = [r[0] for r in db.execute("PRAGMA integrity_check")] == ["ok"] and not db.execute("PRAGMA foreign_key_check").fetchall()
    db.close()
    return out, ok


def files(work):
    v = work / "vault"
    out = {f.relative_to(v).as_posix(): f for f in v.rglob("*") if f.is_file() and f.suffix not in (".db", ".db-journal")}
    return {n: f.read_text(encoding="utf-8").splitlines() if n in LOGS else hashlib.sha256(f.read_bytes()).hexdigest() for n, f in out.items()}


def file_kept(old, new):
    return old == new if isinstance(old, str) or new is None else set(old) <= set(new)


def settings(work):
    return json.loads((work / "data" / "config.json").read_text(encoding="utf-8-sig"))


def compare(old, new):
    """Every difference as (table, key, column, old value, new value). A new table or column is no difference, a missing one is."""
    D = []
    for t, rows in old.items():
        if t not in new:
            D += [(t, k, "*", r, None) for k, r in rows.items()]
            continue
        for k, r in rows.items():
            n = new[t].get(k)
            D += [(t, k, "*", r, None)] if n is None else [(t, k, c, v, n.get(c)) for c, v in r.items() if n.get(c) != v or c not in n]
    for t, rows in new.items():
        D += [(t, k, "*", None, r) for k, r in rows.items() if k not in old.get(t, {})]
    return D


def snapshot(work):
    db, whole = database(work)
    return {"db": db, "whole": whole, "files": files(work), "settings": settings(work)}


class Case:
    """One old version, filled by one of its tests."""

    def __init__(self, tag, fill, port, out):
        self.tag, self.fill, self.port, self.dir, self.log, self.bad = tag, fill, port, out / tag / fill, [], 0
        self.code = out / tag / "code"
        self.dir.mkdir(parents=True)
        self.differences = {}

    def ok(self, name, good, detail=""):
        self.log.append(("ok      " if good else "FEHLER  ") + name + ("" if good else "  " + str(detail)[:900]))
        self.bad += not good
        return good

    def start(self, work, code=ROOT, *args):
        return Stand(code, work, self.port, self.dir / "stand.log", *args)

    def same(self, name, a, b, update=False):
        """Compare two snapshots. update: changes with a reason in planned() are fine."""
        D = [(d, planned(d, a["db"], b["db"]) if update or d[2] == "gesehen" else "") for d in compare(a["db"], b["db"])]
        self.differences[name] = [dict(zip(("table", "key", "column", "old", "new", "reason"), (*d, r))) for d, r in D]
        left = [d for d, r in D if not r]
        self.ok("%s: Datenbank unversehrt" % name, b["whole"])
        self.ok("%s: jeder Eintrag und jedes Feld (%d Einträge, %d geplante Änderungen)" % (name, sum(map(len, a["db"].values())), len(D) - len(left)), not left, "%d Abweichungen: %s" % (len(left), left[:4]))
        F = [f for f, h in a["files"].items() if not file_kept(h, b["files"].get(f)) and f not in OPEN_FILES and not (update and derived(f) and f in b["files"])]
        self.ok("%s: jede Datei (%d)" % (name, len(a["files"])), not F, F[:8])
        flat = lambda c: {**{k: v for k, v in c.items() if k not in ("app", "vault_path", "port")}, **{"app." + k: v for k, v in c.get("app", {}).items() if k != "backup_dir"}}
        x, y = flat(a["settings"]), flat(b["settings"])
        if update:      # the design sets are gone, appearance.py replaces their entries
            x = {k: v for k, v in x.items() if k not in ("app.theme", "app.theme_dark", "app.theme_farben")}
        self.ok("%s: jede Einstellung (%d)" % (name, len(x)), all(y.get(k) == v for k, v in x.items()), {k: (v, y.get(k)) for k, v in x.items() if y.get(k) != v})

    def once(self, work):
        """Start the new version, let it settle, end it."""
        s = self.start(work, ROOT, "--keep").ready()
        s.settle()
        s.stop()
        return snapshot(work)

    def restore(self, archive, name, want, update):
        """Unpack a backup into an empty folder, as LIESMICH.txt in the archive says, and open it with the new version."""
        work = self.dir / name
        for x in ("vault", "data", "sicher", "tmp", "home"):
            (work / x).mkdir(parents=True)
        shutil.copytree(self.dir / "work" / "bin", work / "bin")
        (work / "teststand.txt").write_text("Wegwerf-Ordner von updatetest.py\n", encoding="utf-8")
        with zipfile.ZipFile(archive) as z:
            z.extractall(work / "vault")
        shutil.copytree(work / "vault" / SETTINGS_DIR, work / "data", dirs_exist_ok=True)
        shutil.rmtree(work / "vault" / SETTINGS_DIR)
        c = settings(work)
        c.update(vault_path=str(work / "vault"), port=self.port)
        c["app"]["backup_dir"] = str(work / "sicher")
        (work / "data" / "config.json").write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
        self.same("Sicherung der %s Version zurückgespielt" % ("alten" if update else "neuen"), want, self.once(work), update)

    def run(self):
        try:
            self.steps()
        except Exception as ex:
            self.ok("Ablauf", False, "%s: %s" % (type(ex).__name__, ex))
        (self.dir / "differences.json").write_text(json.dumps(self.differences, ensure_ascii=False, indent=1, default=repr), encoding="utf-8")
        return self

    def steps(self):
        work, js = self.dir / "work", self.code / "werkzeuge" / "tests" / (self.fill + ".js")
        s = self.start(work, self.code).ready()
        try:
            if '"/api/v2/aufgaben/aufraeumen"' in (self.code / "server.py").read_text(encoding="utf-8"):          # until 2.6.0 a task got its number and record this way
                s.post("/api/v2/aufgaben/aufraeumen", {})
            r = subprocess.run(["node", str(js), s.url, str(work), str(self.dir / "fill")], capture_output=True, text=True, encoding="utf-8", timeout=400)
            (self.dir / "fill.log").write_text(r.stdout + r.stderr, encoding="utf-8")
            s.post("/api/settings", {"app": SETTINGS})
            s.settle()
            logs = {n: x for n, x in files(work).items() if n in LOGS}          # the note about the backup itself comes after it
            before_backup = s.backup(work)
        finally:
            s.stop()
        old = snapshot(work)
        n = len(old["db"].get(FILL[self.fill], {}))
        self.ok("Alte Version hat Testdaten angelegt (%s: %d)" % (FILL[self.fill], n), n and len(old["db"]["projekt"]) > 3 and len(old["db"].get("aufgabe", {"": 1})) and all(old["settings"]["app"].get(k) == v for k, v in SETTINGS.items()), (self.dir / "fill.log").read_text(encoding="utf-8")[-600:])
        shutil.copytree(work, self.dir / "broken")
        new = self.once(work)
        self.same("Update", old, new, True)
        # hard end during the first start after the update, several times at different moments
        broken = self.dir / "broken"
        c = settings(broken)
        c["vault_path"] = str(broken / "vault")
        (broken / "data" / "config.json").write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
        for t in KILL_AFTER:
            s = self.start(broken, ROOT, "--keep")
            time.sleep(t)
            s.stop(signal.SIGKILL)
        self.same("Update nach viermal hartem Beenden", old, self.once(broken), True)
        s = self.start(work, ROOT, "--keep").ready()
        try:
            s.settle()
            archive = s.backup(work)
        finally:
            s.stop()
        self.same("Zweiter Start", new, snapshot(work))
        self.restore(archive, "restored", new, False)
        self.restore(before_backup, "restored-old", dict(old, files={**old["files"], **logs}), True)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("out")
    a.add_argument("--from", dest="tags", nargs="*", help="Marken wie v2.4.0")
    a.add_argument("--fill", nargs="*", default=list(FILL), help="nur diese Tests zum Füllen: " + ", ".join(FILL))
    a.add_argument("-j", type=int, default=4)
    a.add_argument("--port", type=int, default=11100)
    o = a.parse_args()
    out = Path(o.out).resolve()
    try:
        git("fetch", "-q", "--tags")
    except subprocess.CalledProcessError:
        pass                                          # without a network the tags at hand count
    tags = o.tags or releases()
    if not tags:
        sys.exit("Keine frühere Version gefunden (git tag -l „v*“).")
    cases = []
    for tag in tags:
        shutil.rmtree(out / tag, ignore_errors=True)
        (out / tag / "code").mkdir(parents=True)
        with tarfile.open(fileobj=io.BytesIO(git("archive", tag))) as t:
            t.extractall(out / tag / "code", filter="data")
        for f in o.fill:
            if (out / tag / "code" / "werkzeuge" / "tests" / (f + ".js")).exists():
                cases.append(Case(tag, f, o.port + 10 * len(cases), out))
    print("Versionen: %s · %d Fälle" % (", ".join(tags), len(cases)), flush=True)
    bad = 0
    with ThreadPoolExecutor(o.j) as pool:
        for f in as_completed([pool.submit(c.run) for c in cases]):
            c = f.result()
            bad += c.bad
            print("\n%s, gefüllt mit %s\n%s" % (c.tag, c.fill, "\n".join(c.log)), flush=True)
            if not c.bad:                             # the folders are only needed to look at a finding
                for x in ("work", "broken", "restored", "restored-old"):
                    shutil.rmtree(c.dir / x, ignore_errors=True)
    print("\n%d Prüfungen, %d Fehler" % (sum(len(c.log) for c in cases), bad))
    sys.exit(1 if bad or not cases else 0)


if __name__ == "__main__":
    main()
