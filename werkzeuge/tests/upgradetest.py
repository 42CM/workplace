"""Moving older databases to 2.7.0 (upgrade.py, upgrade_tasks.py, take_over.py) without a user interface: is everything still there, and does a failed move change nothing?

    python werkzeuge/tests/upgradetest.py            all cases
    python werkzeuge/tests/upgradetest.py values     one case

The older databases are built here from the frozen tables of upgrade.py and filled with invented records. How databases of published versions
fare, filled by their own click tests, is shown by updatetest.py.
"""
import contextlib
import datetime as dt
import json
import re
import sqlite3
import sys
import tempfile
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import kern as K  # noqa: E402
import project_status as S  # noqa: E402
import schema  # noqa: E402
import take_over  # noqa: E402
import upgrade  # noqa: E402
import upgrade_tasks  # noqa: E402

NOW = "2026-12-01T10:00:00"
WORDS_23 = "'Idee','Gespräch','Angebot','Beauftragt','pausiert','abgeschlossen','aktiv'"
FIRST = ("meta", "organisation", "person", "projekt", "termin", "zugehoerig", "beteiligt", "teilnahme", "alias", "protokoll", "spiegel")          # all there was in 2.0


def put(db, table, **v):
    db.execute("INSERT INTO %s (%s) VALUES (%s)" % (table, ", ".join(v), ", ".join("?" * len(v))), list(v.values()))


def tables(db, only=None, without=None):
    """The tables of 2.5, or only some of them, or some of them without the columns that came later."""
    for sql in upgrade.statements(upgrade.OLD_SCHEMA):
        t = sql.split("(")[0].split()[-1]
        if only and t not in only:
            continue
        gone = (without or {}).get(t, ())
        if gone:
            body = [p for p in upgrade.parts(sql[sql.index("(") + 1:sql.rindex(")")]) if p.split()[0] not in gone]
            sql = "CREATE TABLE %s (%s)" % (t, ", ".join(body))
        db.execute(sql)


def contacts(db):
    put(db, "organisation", id="org-1", name="Stadt Musterstadt", art="kunde", erstellt=NOW)
    put(db, "organisation", id="org-2", name="Verein Beispiel", art="netzwerk", erstellt=NOW)
    put(db, "person", id="per-1", name="Erika Musterfrau", organisation_id="org-1", funktion="Leitung", erstellt=NOW)
    put(db, "person", id="per-2", name="Alex Beispiel", funktion="Freie Beratung", erstellt=NOW)
    put(db, "person", id="per-3", name="Kim Beispiel", erstellt=NOW)
    put(db, "zugehoerig", person_id="per-1", organisation_id="org-1", funktion="Vorstand")
    put(db, "zugehoerig", person_id="per-1", organisation_id="org-2", funktion="Beirat")
    put(db, "projekt", id="prj-1", name="Projekt Beispiel", kunde_id="org-1", phase="Beauftragt", erkennung="Beispiel; Musterrunde", erstellt=NOW)
    put(db, "projekt", id="prj-2", name="Projekt Zweites", kunde_id="org-1", phase="Idee", erkennung="Beispiel", erstellt=NOW)
    put(db, "beteiligt", projekt_id="prj-1", person_id="per-1", rolle="Auftraggeberin")
    put(db, "beteiligt", projekt_id="prj-1", person_id="per-2", rolle="")
    put(db, "alias", name="Beispielprojekt", typ="projekt", ref_id="prj-1")


def sample(db):
    """A database of 2.5 in which every step of the move has something to do."""
    tables(db)
    contacts(db)
    put(db, "project_plan", projekt_id="prj-1", objective="Ein Ziel", objective_note="Ein Ziel", day_rate_cents=90000, order_number="A-17", billing_type="effort", created=NOW)
    put(db, "contract", id="con-1", projekt_id="prj-1", position=1, name="Hauptauftrag", step="order", order_number="A-18", created=NOW)
    put(db, "rate", id="rat-1", contract_id="con-1", cents=90000, created=NOW)
    put(db, "team_member", projekt_id="prj-1", person_id="per-1", available_days=3)
    put(db, "team_member", projekt_id="prj-1", person_id="per-3", level="Senior")                   # left the project in the app
    put(db, "strand", id="str-1", projekt_id="prj-1", name="Dialog", created=NOW)
    put(db, "work_package", id="pkg-1", projekt_id="prj-1", name="Analyse", strand="dialog", waiting=1, waiting_for="Daten der Stadt", planned_days=5, created=NOW)
    put(db, "work_package", id="pkg-2", projekt_id="prj-1", name="Bericht", strand="Netzwerk", status="done", waiting=1, created=NOW)
    put(db, "time_entry", id="tim-1", package_id="pkg-1", worked_on="2026-11-02", days=.5, created=NOW)
    put(db, "time_entry", id="tim-2", package_id="pkg-1", worked_on="2026-11-03", days=1, minutes=450, created=NOW)
    log = lambda n, kind, text, **v: put(db, "log_entry", id="log-%d" % n, projekt_id="prj-1", number=n, kind=kind, text=text, recorded_on="2026-11-0%d" % n, created=NOW, **v)
    log(1, "decision", "Die Umfrage kommt zuerst", confirmed_on="2026-11-20", status="closed")
    log(2, "change", "Zusätzlicher Termin", extra_days=2, extra_cents=180000)
    log(3, "change", "Zusätzliche Auswertung", extra_days=1, confirmed_on="2026-11-21", status="closed")
    log(4, "risk", "Daten fehlen", confirmed_on="2026-11-22", status="closed")
    fact = lambda n, kind, text, **v: put(db, "valid_fact", id="fac-%d" % n, projekt_id="prj-1", kind=kind, text=text, position=n, created=NOW, **v)
    fact(1, "decision", "Die Umfrage kommt zuerst.", strand_id="str-1")
    fact(2, "question", "Wer moderiert?")
    fact(3, "role", "Presse liegt bei der Stadt", valid_from="2026-10-01")
    fact(4, "document", "Leitfaden 2026", ended_on="2026-11-30")
    put(db, "meta", k="kopf_prj-1", v=json.dumps({"status": "Beauftragt"}))
    put(db, "protokoll", zeit=NOW, quelle="app", typ="person", ref_id="per-1", aktion="geändert", text="Funktion", vorher='{"funktion": "Referat"}', nachher='{"funktion": "Leitung"}')


@contextlib.contextmanager
def folder(fill):
    """A throw-away vault whose database was made by fill()."""
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "System").mkdir()
        db = sqlite3.connect(str(Path(d) / "System" / "kern.db"), isolation_level=None)
        fill(db)
        db.close()
        yield Path(d)


def content(path):
    db = sqlite3.connect(str(path))
    try:
        return list(db.iterdump()) + [db.execute("PRAGMA user_version").fetchone()[0]]
    finally:
        db.close()


def shape(db):
    """Every table with its columns and rules, every index, trigger and view, without the order of the columns."""
    out = {}
    for kind, name, sql in db.execute("SELECT type, name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchall():
        if kind == "table":
            out[name] = (sorted(tuple(map(str, c[1:])) for c in db.execute("PRAGMA table_info(%s)" % name)), sorted(re.sub(r"\W+", "", p) for p in upgrade.parts(sql[sql.index("(") + 1:sql.rindex(")")])))
        else:
            out[name] = re.sub(r"\s+", " ", sql)
    return out


def values():
    """Each value stands afterwards where it belongs, and what has no place any more is named."""
    with folder(sample) as d, K.Kern(d) as k:
        q = lambda sql, *a: [tuple(r) for r in k.db.execute(sql, a)]
        assert q("SELECT person_id, organisation_id, funktion, main FROM zugehoerig ORDER BY id") == [("per-1", "org-1", "Leitung, Vorstand", 1), ("per-1", "org-2", "Beirat", 0), ("per-2", None, "Freie Beratung", 1)]
        assert set(q("SELECT name, ref_id, kind FROM alias")) == {("Beispielprojekt", "prj-1", "name"), ("Beispiel", "prj-1", "keyword"), ("Musterrunde", "prj-1", "keyword"), ("Beispiel", "prj-2", "keyword")}
        assert q("SELECT person_id, role, available_days FROM team_member ORDER BY person_id") == [("per-1", "Auftraggeberin", 3.0), ("per-2", "", None)]
        assert q("SELECT name, status, waiting_for FROM work_package ORDER BY id") == [("Analyse", "waiting", "Daten der Stadt"), ("Bericht", "done", "")]
        assert sorted(q("SELECT s.name, w.name FROM work_package w JOIN strand s ON s.id = w.strand_id")) == [("Dialog", "Analyse"), ("Netzwerk", "Bericht")]
        assert q("SELECT id, minutes FROM time_entry ORDER BY id") == [("tim-1", 240), ("tim-2", 450)]
        got = q("SELECT id, kind, text, recorded_on, ended_on, status, strand_id FROM log_entry ORDER BY number")
        assert got == [("log-1", "decision", "Die Umfrage kommt zuerst", "2026-11-20", None, "closed", "str-1"),
                       ("log-2", "change", "Zusätzlicher Termin", "2026-11-02", None, "open", None),
                       ("log-3", "change", "Zusätzliche Auswertung (1 Tag, bestätigt am 21.11.2026)", "2026-11-03", None, "closed", None),
                       ("log-4", "risk", "Daten fehlen", "2026-11-04", "2026-11-22", "closed", None),
                       ("fac-2", "question", "Wer moderiert?", NOW[:10], None, "open", None),
                       ("fac-3", "frame", "Zuständigkeit: Presse liegt bei der Stadt", "2026-10-01", None, "closed", None),
                       ("fac-4", "frame", "Dokument: Leitfaden 2026", "2026-11-30", "2026-11-30", "closed", None)], got
        assert q("SELECT title, status FROM change_request") == [("Zusätzlicher Termin", "draft")]
        assert set(q("SELECT field, new_value FROM change_item")) == {("name", '"Zusätzlicher Termin"'), ("planned_days", "2.0"), ("price_cents", "180000")}
        assert q("SELECT objective FROM project_plan") == [("Ein Ziel",)]
        rep = upgrade.note(k.db)
        assert rep["double"] == {"employer": 1, "decision": 1, "change": 0} and rep["new"]["change_request"] == 1 and rep["copy"] == "kern vor 2.7.0.db", rep
        assert {(x["of"], json.dumps(x["value"])) for x in rep["left"]} == {("Kim Beispiel", '{"level": "Senior"}'), ("Projekt Beispiel", '{"order_number": "A-17"}')}, rep["left"]
        assert len([h for h in k.hinweise() if h["art"] == "umstellung"]) == 2
        look = json.loads(q("SELECT v FROM meta WHERE k = 'look_prj-1'")[0][0])
        assert look["head"] == {"status": "Beauftragt"} and look["goal"] == "Ein Ziel"
        try:
            k.undo(1)
            raise AssertionError("ein Eintrag von vor dem Umzug lässt sich zurücknehmen")
        except K.KernFehler:
            pass


def two_states():
    """The same sentence in the log and in the old list "what counts now", with different states: one state is left, and the report names it."""
    def fill(db):
        sample(db)
        log = lambda n, kind, text, status: put(db, "log_entry", id="log-%d" % n, projekt_id="prj-1", number=n, kind=kind, text=text, recorded_on="2026-11-05", status=status, created=NOW)
        fact = lambda n, kind, text, end=None: put(db, "valid_fact", id="fac-%d" % n, projekt_id="prj-1", kind=kind, text=text, position=n, ended_on=end, created=NOW)
        log(11, "question", "Wer zahlt den Raum?", "closed"), fact(11, "question", "Wer zahlt den Raum?")
        log(12, "question", "Wer lädt ein?", "open"), fact(12, "question", "Wer lädt ein?", "2026-11-28")
        log(13, "decision", "Der Dialog beginnt im Mai", "open"), fact(13, "decision", "Der Dialog beginnt im Mai")
        log(14, "question", "Wer schreibt mit?", "active"), fact(14, "question", "Wer schreibt mit?")
        db.execute("UPDATE log_entry SET confirmed_on = '2026-11-20' WHERE id = 'log-11'")
        put(db, "contract_duty", id="dut-1", contract_id="con-1", text="Protokoll liefern", owner_id="per-1", due_on="2026-12-15", created=NOW)
    with folder(fill) as d, K.Kern(d) as k:
        got = [tuple(r) for r in k.db.execute("SELECT id, status, ended_on FROM log_entry WHERE number > 10 AND id LIKE 'log-%' ORDER BY number")]
        assert got == [("log-11", "open", None), ("log-12", "closed", "2026-11-28"), ("log-13", "closed", None), ("log-14", "active", None)], got
        left = [str(x["value"]) for x in upgrade.note(k.db)["left"]]
        assert [x in left for x in ("Wer zahlt den Raum?", "Wer lädt ein?", "Der Dialog beginnt im Mai", "Wer schreibt mit?")] == [True, True, True, False], left
        duty = k.db.execute("SELECT a.text, a.frist, a.projekt_id, t.person_id, t.role FROM aufgabe a JOIN task_person t ON t.aufgabe_nr = a.nr").fetchall()
        assert [tuple(r) for r in duty] == [("Protokoll liefern", "2026-12-15", "prj-1", "per-1", "does")], [tuple(r) for r in duty]


def same_shape():
    """A moved database has the same tables, columns and rules as a new one, whichever version it comes from. A second start does nothing."""
    new = sqlite3.connect(":memory:", isolation_level=None)
    schema.build(new)
    want = shape(new)

    def first(db):
        tables(db, FIRST, {"projekt": ("paused", "nr"), "person": ("nr",), "organisation": ("nr", "kundenstatus", "wiedervorlage"), "termin": ("nr", "hinweise", "fuer")})
        contacts(db)
    for name, fill in (("2.6", as_260), ("2.5", sample), ("2.0", first), ("leer", tables)):
        with folder(fill) as d:
            K.Kern(d).close()
            p = d / "System" / "kern.db"
            db = sqlite3.connect(str(p))
            got = shape(db)
            assert got == want, (name, [x for x in set(got) | set(want) if got.get(x) != want.get(x)])
            assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok" and not db.execute("PRAGMA foreign_key_check").fetchall()
            n = db.execute("SELECT count(*) FROM person WHERE nr IS NULL").fetchone()[0]
            db.close()
            assert not n, name
            before = content(p)
            K.Kern(d).close()
            assert content(p) == before and len(list((d / "System").glob("kern vor*"))) == 1, name


def way_back():
    """The copy holds exactly what was there before. A move that fails changes nothing and says so. The older program does not write into a moved database."""
    with folder(sample) as d:
        p = d / "System" / "kern.db"
        before = content(p)
        K.Kern(d).close()
        assert content(d / "System" / "kern vor 2.7.0.db") == before
        db = sqlite3.connect(str(p), isolation_level=None)
        for sql in ("CREATE TABLE IF NOT EXISTS beteiligt (projekt_id TEXT)", "CREATE INDEX IF NOT EXISTS i_beteiligt ON beteiligt(person_id)", "INSERT INTO valid_fact (id) VALUES ('x')"):
            try:
                db.execute(sql)
                refused = False
            except sqlite3.Error:
                refused = True
            assert refused or "CREATE TABLE" in sql, sql
        db.execute("PRAGMA user_version = %d" % (schema.VERSION + 1))
        db.close()
        newer = content(p)
        try:
            K.Kern(d)
            raise AssertionError("eine neuere Datenbank wird geöffnet")
        except K.KernFehler as ex:
            assert "neueren Version" in str(ex)
        assert content(p) == newer

    def broken(db):
        sample(db)
        put(db, "beteiligt", projekt_id="prj-1", person_id="per-404", rolle="")          # a person that does not exist
    with folder(broken) as d:
        p = d / "System" / "kern.db"
        before = content(p)
        try:
            K.Kern(d)
            raise AssertionError("ein Verweis ins Leere wird übernommen")
        except K.KernFehler as ex:
            assert "per-404" in str(ex) or "nichts geändert" in str(ex) or "Leere" in str(ex), ex
        assert content(p) == before
    for mod, step in [(upgrade, x) for x in ("employers", "team", "log", "packages")] + [(upgrade_tasks, x) for x in ("documents", "meetings", "tasks", "measures")]:      # an error at any step
        with folder(sample if mod is upgrade else as_260) as d:
            p, kept = d / "System" / "kern.db", getattr(mod, step)
            before = content(p)

            def fail(*a):
                kept(*a)
                raise ValueError("Probe")
            setattr(mod, step, fail)
            try:
                K.Kern(d)
                raise AssertionError("der Fehler bleibt unbemerkt")
            except K.KernFehler as ex:
                assert "nichts geändert" in str(ex), ex
            finally:
                setattr(mod, step, kept)
            assert content(p) == before, step
            K.Kern(d).close()                                           # and afterwards it works


def old_words():
    """A database of 2.3: the older words for the status. Where project and contract said something different, people decide."""
    ids = {n: "prj-%d" % i for i, n in enumerate(("Idee", "Laufend", "Verschickt", "Uneinig", "Ruht", "Ruht ohne Spur", "Fertig"))}

    def fill(db):
        tables(db, without={"projekt": ("paused", "phase")})
        db.execute("ALTER TABLE projekt ADD COLUMN phase TEXT NOT NULL DEFAULT 'Idee' CHECK (phase IN (%s))" % WORDS_23)
        put(db, "organisation", id="org-1", name="Stadt Musterstadt", art="kunde", erstellt=NOW)
        for name, phase, step in (("Idee", "Idee", None), ("Laufend", "aktiv", "delivery"), ("Verschickt", "Angebot", "offer"), ("Uneinig", "Beauftragt", "closed"), ("Ruht", "pausiert", "offer"),
                                  ("Ruht ohne Spur", "pausiert", None), ("Fertig", "abgeschlossen", "closed")):
            put(db, "projekt", id=ids[name], name="Projekt " + name, kunde_id="org-1", phase=phase, erstellt=NOW)
            if step:
                put(db, "contract", id="con-" + ids[name], projekt_id=ids[name], name="Hauptauftrag", step=step)
        put(db, "protokoll", zeit=NOW, quelle="app", typ="projekt", ref_id=ids["Ruht"], aktion="geändert", text="Phase", vorher=json.dumps({"id": ids["Ruht"], "phase": "Gespräch"}), nachher=json.dumps({"id": ids["Ruht"], "phase": "pausiert"}))
    with folder(fill) as d, K.Kern(d) as k:
        got = {n: (k.get("projekt", i)["phase"], k.get("projekt", i)["paused"]) for n, i in ids.items()}
        assert got == {"Idee": ("Idee", 0), "Laufend": ("In Arbeit", 0), "Verschickt": ("Angebot", 0), "Uneinig": ("Beauftragt", 0), "Ruht": ("Gespräch", 1), "Ruht ohne Spur": ("Beauftragt", 1),
                       "Fertig": ("Abgeschlossen", 0)}, got
        assert {(x["name"], x["phase"], x["other"]) for x in S.cases(k)} == {("Projekt Uneinig", "Beauftragt", "Abgeschlossen"), ("Projekt Ruht ohne Spur", "Beauftragt", "")}, S.cases(k)
        S.settle(k, ids["Uneinig"])
        assert len(S.cases(k)) == 1


def with_tasks(db):
    """Tasks in every state 2.5 and 2.6 knew, in packages, strands and columns, a measure in the log, a meeting and a file."""
    sample(db)
    task = lambda nr, text, **v: put(db, "aufgabe", nr=nr, text=text, **{"erstellt": NOW, "gesehen": NOW, **v})
    log = lambda n, **v: put(db, "log_entry", id="log-%d" % n, projekt_id="prj-1", number=n, recorded_on="2026-11-01", created=NOW, **v)
    log(20, kind="risk", text="Personal fehlt", action="Vertretung klären", owner_id="per-1", due_on="2026-12-20", status="active")
    log(21, kind="question", text="Wer prüft den Bericht?", due_on="2026-12-22")
    db.execute("UPDATE projekt SET notiz_pfad = 'Projekte/A.md' WHERE id = 'prj-1'")
    task(1, "Offen", pfad="Daily/a.md")
    task(2, "In Arbeit", pfad="Projekte/A.md", projekt_id="prj-1", state="active", person_id="per-1")
    task(3, "Wartet", spalte="wartet")
    task(4, "Freigegeben", status="erledigt", erledigt=NOW, projekt_id="prj-1", state="approved")
    task(5, "Fertig ohne Tag", status="erledigt")
    task(6, "Verschwunden", status="fehlt")
    task(7, "Ersetzt", status="ersetzt")
    task(8, "Archiv", status="archiviert")
    task(9, "Im Paket eines anderen Projekts", projekt_id="prj-2")
    task(10, "Unteraufgabe", projekt_id="prj-1")
    task(11, "Am Strang", projekt_id="prj-1", frist="2026-12-30", geplant="2026-12-28")
    task(12, "Diese Woche", spalte="woche")
    task(13, "Angebot liefern")
    task(14, "Steckbriefe zur Verstetigung an die Stadt liefern", projekt_id="prj-1")
    task(15, "#zusage an %s: Protokoll schicken" % "Erika Musterfrau", person_id="per-1")
    task(16, "#zusage von %s Zahlen liefern" % "Erika Musterfrau", person_id="per-1")
    put(db, "package_task", aufgabe_nr=9, package_id="pkg-1", position=1)
    put(db, "package_task", aufgabe_nr=10, package_id="pkg-1", position=2, parent_nr=9)
    put(db, "task_strand", aufgabe_nr=11, strand_id="str-1")
    put(db, "meta", k="nr_aufgabe", v="30")
    put(db, "termin", id="ter-1", titel="Jour fixe", beginn="2026-12-28T10:00", projekt_id="prj-1", erstellt=NOW)
    put(db, "evidence", id="evi-1", name="Haftpflicht", file_path="Nachweise/Haftpflicht.pdf")


def as_260(db):
    """The same database as 2.6.0 left it."""
    db.row_factory = sqlite3.Row
    with_tasks(db)
    db.execute("PRAGMA legacy_alter_table = ON")
    upgrade.older(db)
    upgrade.foundation(db)
    db.execute("PRAGMA legacy_alter_table = OFF")
    db.execute("PRAGMA user_version = 260")


def tasks():
    """One state for each task, package and strand at the task, measures of the log as tasks, every path once."""
    for fill in (with_tasks, as_260):
        with folder(fill) as d, K.Kern(d) as k:
            q = lambda sql: [tuple(r) for r in k.db.execute(sql)]
            got = {r[0]: r[1:] for r in q("SELECT nr, status, projekt_id, package_id, strand_id, parent_nr, geloescht IS NOT NULL FROM aufgabe")}
            none = (None, None, None, None)
            assert got == {1: ("offen", *none, 0), 2: ("in Arbeit", "prj-1", None, None, None, 0), 3: ("wartet", *none, 0), 4: ("freigegeben", "prj-1", None, None, None, 0), 5: ("erledigt", *none, 0),
                           6: ("offen", *none, 0), 7: ("offen", *none, 1), 8: ("entfallen", *none, 0), 9: ("offen", "prj-1", "pkg-1", None, None, 0), 10: ("offen", "prj-1", "pkg-1", None, 9, 0),
                           11: ("offen", "prj-1", None, "str-1", None, 0), 12: ("offen", *none, 0), 13: ("offen", *none, 0), 14: ("offen", "prj-1", None, None, None, 0),
                           15: ("offen", *none, 0), 16: ("wartet", *none, 0),
                           31: ("in Arbeit", "prj-1", None, None, None, 0), 32: ("offen", "prj-1", None, None, None, 0)}, got
            assert q("SELECT text, frist, log_id FROM aufgabe WHERE log_id IS NOT NULL ORDER BY nr") == [("Vertretung klären", "2026-12-20", "log-20"), ("", "2026-12-22", "log-21")]
            assert q("SELECT * FROM task_person ORDER BY aufgabe_nr") == [(2, "per-1", "about"), (15, "per-1", "gets"), (16, "per-1", "does"), (31, "per-1", "does")]
            assert q("SELECT text FROM aufgabe WHERE nr IN (15, 16) ORDER BY nr") == [("Protokoll schicken",), ("Zahlen liefern",)]
            assert q("SELECT * FROM meeting_project") == [("ter-1", "prj-1", 1)]
            assert q("SELECT path FROM document ORDER BY path") == [("Daily/a.md",), ("Nachweise/Haftpflicht.pdf",), ("Projekte/A.md",)]
            assert q("SELECT d.path FROM projekt p JOIN document d ON d.id = p.document_id") == q("SELECT d.path FROM aufgabe a JOIN document d ON d.id = a.document_id WHERE a.nr = 2") == [("Projekte/A.md",)]
            left = {x["of"].split()[0] for x in upgrade.note(k.db)["left"]}
            assert {"A-6", "A-9"} <= left, left
            try:
                k.db.execute("UPDATE aufgabe SET projekt_id = 'prj-2' WHERE nr = 9")
                raise AssertionError("eine Aufgabe verlässt das Projekt ihres Pakets")
            except sqlite3.IntegrityError:
                pass


PROMISES = """## Du hast zugesagt
- [ ] **Ich → Erika Musterfrau:** Steckbriefe der Verstetigung für die Stadt liefern · bis 30.12. · seit 01.12. · [[Daily/2026-12-01]]
- [ ] **Ich → Firma Unbekannt:** Termin nennen
- [ ] **Ich → Alex Beispiel und Kim Beispiel:** Angebot liefern · bis 05.01.
- [x] **Ich → Alex Beispiel:** Altes erledigen
## Du wartest auf
- [ ] **Kim Beispiel → ich:** Zahlen schicken · seit 03.12. · Hinweis: Haushalt
## Zurückgestellt
- **Alex Beispiel → ich:** Idee ausarbeiten
"""
EVENTS = """## Veranstaltungen

| Von | Bis | Veranstaltung | Ort | Veranstalter | Bezug | Status | Link | Notiz |
|---|---|---|---|---|---|---|---|---|
| 2027-03-02 | 2027-03-04 | Beispielmesse | Musterstadt | Verein | | geplant | https://example.org/a\\|b | |
| 2027-05 | | Kongress | | | | | | |

## Feeds
- https://example.org/x.ics
"""
TALKS = """## Geplant
| Datum | Titel | Ort |
|---|---|---|
| 02.03.2027 | Beispielmesse | Musterstadt |
| Herbst 2027 | Vortrag Daten | |
"""
POSTS = """Stand: 2026-12-20

## Erste Idee
- id: 20261220-1
- status: gemerkt
- bild: System/b.png | Ein Bild | ki

Text eins

- Punkt
"""


def files():
    """What stood in files is read once: same wording joins, similar wording asks, nothing disappears without a word."""
    with folder(with_tasks) as d, K.Kern(d) as k:
        key = "2026-12-28T10:00|Jour fixe"
        src = {"promises": PROMISES, "events": EVENTS, "talks": TALKS, "posts": POSTS, "lines": [{"tid": "A-1", "open": False}], "columns": [], "keys": {key: "ter-1"},
               "hints": {key: [{"text": "Laptop", "kind": "bring"}, {"text": "Eins"}, {"text": "Zwei"}], "2025-01-01T10:00|Alt": [{"text": "weg"}]}, "words": [["Musterdialog", "Projekt Beispiel"], ["x", "Fehlt"]]}
        find = lambda name, typ: k.find(name, typ)[1]
        rep = take_over.run(k.db, find, src, dt.date(2026, 12, 27))
        q = lambda sql: [tuple(r) for r in k.db.execute(sql)]
        assert q("SELECT status FROM aufgabe WHERE nr = 1") == [("erledigt",)] and q("SELECT geplant, spalte FROM aufgabe WHERE nr = 12") == [("2027-01-01", "")]
        assert q("SELECT text, status, frist FROM aufgabe WHERE nr > 32 ORDER BY nr") == [
            ("Steckbriefe der Verstetigung für die Stadt liefern", "offen", "2026-12-30"), ("Für Firma Unbekannt: Termin nennen", "offen", ""), ("Altes erledigen", "erledigt", ""),
            ("Zahlen schicken (Haushalt)", "wartet", ""), ("Idee ausarbeiten", "wartet", "")]
        assert q("SELECT aufgabe_nr, person_id, role FROM task_person WHERE aufgabe_nr = 13 OR aufgabe_nr > 32 ORDER BY 1, 2") == [
            (13, "per-2", "gets"), (13, "per-3", "gets"), (33, "per-1", "gets"), (35, "per-2", "gets"), (36, "per-3", "does"), (37, "per-2", "does")]
        assert q("SELECT frist FROM aufgabe WHERE nr = 13") == [("2027-01-05",)]
        assert [json.loads(x[0]) for x in q("SELECT payload FROM suggestion")] == [{"same_as": 14}]
        assert q("SELECT title, starts_on, ends_on, status, link FROM event ORDER BY title") == [
            ("Beispielmesse", "2027-03-02", "2027-03-04", "vortrag", "https://example.org/a|b"), ("Kongress", "2027-05", None, "", ""), ("Vortrag Daten", None, None, "vortrag", "")]
        assert q("SELECT id, status, text FROM post") == [("20261220-1", "gemerkt", "Text eins\n\n- Punkt")] and q("SELECT alt, by_ai FROM post_image") == [("Ein Bild", 1)]
        assert q("SELECT mitbringen, hinweise FROM termin") == [("Laptop", "Eins\nZwei")] and q("SELECT ref_id FROM alias WHERE name = 'Musterdialog'") == [("prj-1",)]
        assert len(rep["left"]) == 5, rep["left"]
        before = q("SELECT count(*) FROM aufgabe")
        assert take_over.run(k.db, find, src) is None and q("SELECT count(*) FROM aufgabe") == before


def without_added(db, tables=upgrade.ADDED):
    for t in reversed(tables):
        db.execute("DROP TABLE " + t)


def marks():
    """From 2.7.0 on only two columns (2.28.0) and the tables of Foresight (2.39.0) and the tags (2.40.0) are added. Records, log and the report of the big move stay, so earlier changes can still be taken back."""
    with folder(sample) as d:
        p = d / "System" / "kern.db"
        with K.Kern(d) as k:
            k.document("Projekte/Beispiel/Plan.docx")
            k.save("person", {"notiz": "Neu"}, "per-1")
            note, last = upgrade.note(k.db), k.db.execute("SELECT max(nr) FROM protokoll").fetchone()[0]
        db = sqlite3.connect(str(p), isolation_level=None)
        db.execute("ALTER TABLE document DROP COLUMN favorite")
        db.execute("ALTER TABLE document DROP COLUMN color")
        without_added(db)
        db.execute("PRAGMA user_version = 270")
        db.close()
        before = content(p)
        with K.Kern(d) as k:
            assert content(d / "System" / "kern vor 2.40.0.db") == before, "die Kopie ist der Stand vorher"
            assert upgrade.note(k.db) == note and k.marks() == {}
            assert [tuple(r) for r in k.db.execute("SELECT path, favorite, color FROM document WHERE path LIKE '%Plan.docx'")] == [("Projekte/Beispiel/Plan.docx", 0, "")]
            k.undo(last)
            assert (k.get("person", "per-1")["notiz"] or "") != "Neu", "eine Änderung von vor der Umstellung lässt sich zurücknehmen"
            new = sqlite3.connect(":memory:", isolation_level=None)
            schema.build(new)
            assert shape(k.db) == shape(new)
        K.Kern(d).close()
        assert len(list((d / "System").glob("kern vor 2.40.0*"))) == 1


def foresight():
    """2.39.0 and 2.40.0 add empty tables to a database of 2.28.0. Every other record stays, and an error in between changes nothing."""
    with folder(sample) as d:
        p = d / "System" / "kern.db"
        with K.Kern(d) as k:
            k.document("Projekte/Beispiel/Plan.docx")
            k.db.execute("UPDATE document SET favorite = 1, color = 'teal'")
        db = sqlite3.connect(str(p), isolation_level=None)
        without_added(db)
        db.execute("PRAGMA user_version = 280")
        db.close()
        before, lock = content(p), schema.lock

        def broken(db):
            raise sqlite3.OperationalError("disk is full")
        schema.lock = broken
        try:
            K.Kern(d).close()
            raise AssertionError("der Fehler wird nicht gemeldet")
        except K.KernFehler as ex:
            assert "nichts geändert" in str(ex), ex
        finally:
            schema.lock = lock
        assert content(p) == before, "ein Fehler hat etwas geändert"
        with K.Kern(d) as k:
            new = sqlite3.connect(":memory:", isolation_level=None)
            schema.build(new)
            assert shape(k.db) == shape(new)
            assert not any(k.db.execute("SELECT count(*) FROM " + t).fetchone()[0] for t in upgrade.ADDED)
        assert content(d / "System" / "kern vor 2.40.0.db") == before, "die Kopie ist der Stand vorher"
        gone = set(before) - set(content(p))
        assert gone <= {280}, gone


def tags():
    """2.40.0 adds one empty table to a database of 2.39.0. The topics in it stay."""
    with folder(sample) as d:
        p = d / "System" / "kern.db"
        with K.Kern(d) as k:
            k.db.execute("INSERT INTO topic (id, name) VALUES ('top-1', 'Hafenlogistik')")
        db = sqlite3.connect(str(p), isolation_level=None)
        without_added(db, ("organisation_tag",))
        db.execute("PRAGMA user_version = 290")
        db.close()
        before = content(p)
        with K.Kern(d) as k:
            new = sqlite3.connect(":memory:", isolation_level=None)
            schema.build(new)
            assert shape(k.db) == shape(new)
            assert [r[0] for r in k.db.execute("SELECT name FROM topic")] == ["Hafenlogistik"] and not k.db.execute("SELECT count(*) FROM organisation_tag").fetchone()[0]
        assert content(d / "System" / "kern vor 2.40.0.db") == before, "die Kopie ist der Stand vorher"


CASES = (values, two_states, same_shape, way_back, old_words, tasks, files, marks, foresight, tags)


if __name__ == "__main__":
    bad = 0
    for f in CASES:
        if len(sys.argv) > 1 and f.__name__ not in sys.argv[1:]:
            continue
        try:
            f()
            print("ok    ", f.__name__)
        except Exception:
            bad += 1
            print("FEHLER", f.__name__)
            traceback.print_exc()
    print("Alle Fälle ohne Fund" if not bad else "%d Fehler" % bad)
    sys.exit(1 if bad else 0)
