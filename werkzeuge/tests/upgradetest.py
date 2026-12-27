"""Moving older databases to 2.6.0 (upgrade.py) without a user interface: is everything still there, and does a failed move change nothing?

    python werkzeuge/tests/upgradetest.py            all cases
    python werkzeuge/tests/upgradetest.py values     one case

The older databases are built here from the frozen tables of upgrade.py and filled with invented records. How databases of published versions
fare, filled by their own click tests, is shown by updatetest.py.
"""
import contextlib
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
import upgrade  # noqa: E402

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
        assert rep["double"] == {"employer": 1, "decision": 1, "change": 0} and rep["new"]["change_request"] == 1 and rep["copy"] == "kern vor 2.6.0.db", rep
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
        assert any(x.startswith("Protokoll liefern, zuständig ") and x.endswith("bis 2026-12-15") for x in left), left


def same_shape():
    """A moved database has the same tables, columns and rules as a new one, whichever version it comes from. A second start does nothing."""
    new = sqlite3.connect(":memory:", isolation_level=None)
    schema.build(new)
    want = shape(new)

    def first(db):
        tables(db, FIRST, {"projekt": ("paused", "nr"), "person": ("nr",), "organisation": ("nr", "kundenstatus", "wiedervorlage"), "termin": ("nr", "hinweise", "fuer")})
        contacts(db)
    for name, fill in (("2.5", sample), ("2.0", first), ("leer", tables)):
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
        assert content(d / "System" / "kern vor 2.6.0.db") == before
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
    for step in ("employers", "team", "log", "packages"):               # an error at any step
        with folder(sample) as d:
            p, kept = d / "System" / "kern.db", getattr(upgrade, step)
            before = content(p)

            def fail(*a):
                kept(*a)
                raise ValueError("Probe")
            setattr(upgrade, step, fail)
            try:
                K.Kern(d)
                raise AssertionError("der Fehler bleibt unbemerkt")
            except K.KernFehler as ex:
                assert "nichts geändert" in str(ex), ex
            finally:
                setattr(upgrade, step, kept)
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


CASES = (values, two_states, same_shape, way_back, old_words)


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
