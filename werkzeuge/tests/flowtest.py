"""Rules of the project flow (from 2.4.0) without a user interface: one status, agreed scope and rates, conversion of older databases.

    python werkzeuge/tests/flowtest.py            all cases
    python werkzeuge/tests/flowtest.py status     one case

Everything runs on throw-away databases. All names are invented.
"""
import json
import sqlite3
import sys
import tempfile
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import change_requests as C  # noqa: E402
import contracts  # noqa: E402
import daten  # noqa: E402
import kern as K  # noqa: E402
import offer  # noqa: E402
import project_plan as P  # noqa: E402
import project_status as S  # noqa: E402
from billingtest import SENDER, Case, day, raises  # noqa: E402

OLD = "'Idee','Gespräch','Angebot','Beauftragt','pausiert','abgeschlossen','aktiv'"


def offer_of(w):
    """The offer as it is now becomes a version. Returns its id."""
    v = w.view()
    n = v["offer"]
    return P.add_version(w.k, w.p, "offer", n["number"], offer.snapshot(v, SENDER, n["version"]), v["costs"]["net"])


def status():
    """The status follows from what happens, only forward, and stands in one place."""
    w = Case()
    k, pid = w.k, w.view()["project"]["id"]
    now = lambda: k.get("projekt", pid)
    k.save("projekt", {"phase": "Idee"}, pid)
    a = w.set("work_package", {"name": "Analyse", "planned_days": 5})
    w.set("project_plan", {"day_rate_cents": 90000})
    x = offer_of(w)
    assert P.set_version_status(k, w.p, x, "sent") == "Angebot" == now()["phase"]
    assert P.set_version_status(k, w.p, x, "accepted") == "Beauftragt" == now()["phase"]
    v = w.view()
    c = v["contracts"][0]
    assert c["status"] == "Beauftragt" and c["step"] is None and c["ordered_on"] == day(0) and c["locked"], c
    # agreed rates stay, a new price is a new rate
    raises(k, "vereinbart", w.set, "rate", {"cents": 95000}, c["rates"][0]["id"])
    raises(k, "vereinbart", P.remove, k, w.p, "rate", c["rates"][0]["id"])
    raises(k, "vereinbart", w.set, "project_plan", {"day_rate_cents": 95000})
    w.set("rate", {"contract_id": c["id"], "unit": "day", "cents": 95000, "valid_from": day(30)})
    # agreed scope: only a change request moves it
    for bad in ({"planned_days": 6}, {"price_cents": 1}, {"optional": 1}):
        raises(k, "Änderungen", w.set, "work_package", bad, a)
    raises(k, "Änderungen", w.set, "work_package", {"name": "Zusatz"})
    raises(k, "Änderungen", P.remove, k, w.p, "work_package", a)
    w.set("work_package", {"name": "Eigene Vorbereitung", "billing": "none"})
    w.set("work_package", {"description": "Genauer", "status": "active", "ends_on": day(9)}, a)
    # first booking
    t = w.book(a, 60)
    assert now()["phase"] == "In Arbeit" and w.view()["contracts"][0]["status"] == "In Arbeit"
    P.remove(k, w.p, "time_entry", t)
    assert now()["phase"] == "In Arbeit"                      # never back on its own
    # paused: a switch, the status stays
    k.save("projekt", {"phase": "Pausiert"}, pid)
    assert (now()["phase"], now()["paused"]) == ("In Arbeit", 1) and k.view("projekt", now())["phase"] == "Pausiert"
    assert w.view()["contracts"][0]["status"] == "Pausiert" and daten.project_records(k.root)[pid]["status"] == "Pausiert"
    k.save("projekt", {"phase": "Abgenommen"}, pid)
    assert (now()["phase"], now()["paused"]) == ("Abgenommen", 0)
    k.save("projekt", {"phase": "abgeschlossen"}, pid)      # the word of an older version
    assert now()["phase"] == "Abgeschlossen" and k.phase_vor_archiv(pid) == "Abgenommen"
    # taking the acceptance back brings everything back
    w = Case()
    k, pid = w.k, w.view()["project"]["id"]
    k.save("projekt", {"phase": "Gespräch"}, pid)
    a = w.set("work_package", {"name": "Analyse", "planned_days": 5})
    w.set("project_plan", {"day_rate_cents": 90000})
    P.set_version_status(k, w.p, offer_of(w), "accepted")
    k.undo(k.protokoll(1)[0]["nr"])
    assert k.get("projekt", pid)["phase"] == "Gespräch"
    w.set("project_plan", {"day_rate_cents": 95000})
    w.set("work_package", {"planned_days": 6}, a)


def call_offs():
    """A call-off has a status of its own, the framework contract that of the project."""
    w = Case()
    k, c = w.k, w.main(kind="framework")
    w.set("rate", {"contract_id": c, "unit": "day", "cents": 80000})
    b = w.set("contract", {"name": "Abruf 1", "parent_id": c, "kind": "time", "step": "order"})
    a = w.set("work_package", {"name": "Beratung", "contract_id": b, "planned_days": 3})
    one = lambda: {x["name"]: x["status"] for x in w.view()["contracts"]}["Abruf 1"]
    assert one() == "Beauftragt"
    w.book(a, 60)
    assert one() == "In Arbeit"
    w.set("contract", {"step": "closed"}, b)
    assert one() == "Abgeschlossen" and w.view()["project"]["status"] == "In Arbeit"
    raises(k, "Status", w.set, "contract", {"step": "invoice"}, b)


def undo_of_an_undo():
    """Acceptance of A taken back, B accepted, then the taking back of A taken back: a clear answer instead of a broken rule of the database."""
    w = Case()
    k = w.k
    a = w.set("work_package", {"name": "Analyse", "planned_days": 5})
    w.set("project_plan", {"day_rate_cents": 90000})
    x = offer_of(w)
    P.set_version_status(k, w.p, x, "accepted")
    k.undo(k.protokoll(1)[0]["nr"])
    back = k.protokoll(1)[0]["nr"]
    w.set("work_package", {"planned_days": 6}, a)
    P.set_version_status(k, w.p, offer_of(w), "accepted")
    raises(k, "Inzwischen ist etwas anderes vereinbart", k.undo, back)
    assert len(w.view()["contracts"][0]["baselines"]) == 1


def _old_database(folder):
    """A database as 2.3.0 left it: the old CHECK, no column paused, every combination of the two old values."""
    k = K.Kern(folder, create=True)
    k.save("organisation", {"name": "Stadt Musterstadt", "art": "kunde"})
    ids = {}
    for name in ("Idee", "Laufend", "Verschickt", "Uneinig", "Ruht", "Ruht ohne Spur", "Fertig"):
        ids[name] = k.save("projekt", {"name": "Projekt " + name, "kunde": "Stadt Musterstadt", "phase": "Idee"})
    k.close()
    db = sqlite3.connect(str(folder / "System" / "kern.db"), isolation_level=None)
    sql = db.execute("SELECT sql FROM sqlite_master WHERE name = 'projekt'").fetchone()[0]
    a, b = sql.index("CHECK (phase IN (") + len("CHECK (phase IN ("), sql.index(")", sql.index("CHECK (phase IN ("))
    sql = sql[:a] + OLD + sql[b:]
    cols = [r[1] for r in db.execute("PRAGMA table_info(projekt)") if r[1] != "paused"]
    db.execute("ALTER TABLE projekt DROP COLUMN paused")
    sql = sql.replace(sql[sql.index(", paused"):sql.index("(0,1))") + 6], "") if ", paused" in sql else sql
    db.execute(sql.replace("projekt", "projekt_x", 1))
    db.execute("INSERT INTO projekt_x (%s) SELECT %s FROM projekt" % (", ".join(cols), ", ".join(cols)))
    db.execute("DROP TABLE projekt")
    db.execute("ALTER TABLE projekt_x RENAME TO projekt")
    db.execute("DELETE FROM meta WHERE k = ?", (S.CASES,))
    for name, phase, step in (("Idee", "Idee", None), ("Laufend", "aktiv", "delivery"), ("Verschickt", "Angebot", "offer"), ("Uneinig", "Beauftragt", "closed"), ("Ruht", "pausiert", "offer"),
                              ("Ruht ohne Spur", "pausiert", None), ("Fertig", "abgeschlossen", "closed")):
        db.execute("UPDATE projekt SET phase = ? WHERE id = ?", (phase, ids[name]))
        if step:
            db.execute("INSERT INTO contract (id, projekt_id, name, step) VALUES (?, ?, 'Hauptauftrag', ?)", ("con-" + ids[name], ids[name], step))
    db.execute("INSERT INTO protokoll (zeit, quelle, typ, ref_id, aktion, text, vorher, nachher) VALUES ('2026-12-01T10:00:00', 'app', 'projekt', ?, 'geändert', 'Phase', ?, ?)",
               (ids["Ruht"], json.dumps({"id": ids["Ruht"], "phase": "Gespräch"}), json.dumps({"id": ids["Ruht"], "phase": "pausiert"})))
    db.close()
    return ids


def conversion():
    """A database of 2.3.0: copy first, nothing lost, differing values become a case for people. 2.3.0 may write again afterwards."""
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        ids = _old_database(d)
        with K.Kern(d) as k:
            assert (d / "System" / "kern vor 2.4.0.db").is_file()
            old = sqlite3.connect(str(d / "System" / "kern vor 2.4.0.db"))
            assert "paused" not in [r[1] for r in old.execute("PRAGMA table_info(projekt)")]
            old.close()
            got = {n: (k.get("projekt", i)["phase"], k.get("projekt", i)["paused"]) for n, i in ids.items()}
            assert got == {"Idee": ("Idee", 0), "Laufend": ("In Arbeit", 0), "Verschickt": ("Angebot", 0), "Uneinig": ("Beauftragt", 0), "Ruht": ("Gespräch", 1), "Ruht ohne Spur": ("Beauftragt", 1), "Fertig": ("Abgeschlossen", 0)}, got
            assert {(x["name"], x["phase"], x["other"]) for x in S.cases(k)} == {("Projekt Uneinig", "Beauftragt", "Abgeschlossen"), ("Projekt Ruht ohne Spur", "Beauftragt", "")}, S.cases(k)
            assert not k.db.execute("PRAGMA foreign_key_check").fetchall() and k.db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            assert k.db.execute("PRAGMA foreign_keys").fetchone()[0] == 1
            names = {r[0] for r in k.db.execute("SELECT name FROM sqlite_master WHERE tbl_name = 'projekt' AND type = 'index'")}
            assert {"u_projekt_nr"} <= names, names
            S.settle(k, ids["Uneinig"])
            assert len(S.cases(k)) == 1
            # an older version writes its own words
            k.db.execute("UPDATE projekt SET phase = 'pausiert' WHERE id = ?", (ids["Laufend"],))
            k.db.execute("UPDATE projekt SET phase = 'abgeschlossen' WHERE id = ?", (ids["Idee"],))
        with K.Kern(d) as k:
            assert k.get("projekt", ids["Laufend"])["paused"] == 1 and k.get("projekt", ids["Laufend"])["phase"] == "In Arbeit" and k.get("projekt", ids["Idee"])["phase"] == "Abgeschlossen"
            assert len(S.cases(k)) == 1


CASES = (status, call_offs, undo_of_an_undo, conversion)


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
