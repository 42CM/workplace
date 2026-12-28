"""Rules of the project flow (from 2.4.0) without a user interface: one status, agreed scope and rates.

    python werkzeuge/tests/flowtest.py            all cases
    python werkzeuge/tests/flowtest.py status     one case

Everything runs on throw-away databases. All names are invented.
"""
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import daten  # noqa: E402
import offer  # noqa: E402
import project_plan as P  # noqa: E402
from billingtest import SENDER, Case, day, raises  # noqa: E402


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


def undo_keeps_the_lowest_level():
    """Undo must not bring back what saving refuses: a package with subpackages and booked time of its own."""
    def fresh():
        w = Case()
        return w, w.set("work_package", {"name": "Analyse"}), lambda: w.k.protokoll(1)[0]["nr"]

    def refused(w, nr, a):
        raises(w.k, "unterste Ebene", w.k.undo, nr)
        assert not (P._booked(w.k, a) and P._children(w.k, a))

    w, a, last = fresh()                        # booking deleted, then a subpackage
    P.remove(w.k, w.p, "time_entry", w.book(a, 60))
    nr = last()
    b = w.set("work_package", {"name": "Teil", "parent_id": a})
    refused(w, nr, a)
    P.remove(w.k, w.p, "work_package", b)       # without the subpackage the booking may come back
    w.k.undo(nr)
    assert P._booked(w.k, a)
    w, a, last = fresh()                        # booking moved, then a subpackage
    t, other = w.book(a, 60), w.set("work_package", {"name": "Anderes"})
    w.set("time_entry", {"package_id": other}, t)
    nr = last()
    w.set("work_package", {"name": "Teil", "parent_id": a})
    refused(w, nr, a)
    for gone in (lambda x: P.remove(w.k, w.p, "work_package", x), lambda x: w.set("work_package", {"parent_id": ""}, x)):
        w, a, last = fresh()                    # subpackage deleted or moved out, then a booking
        gone(w.set("work_package", {"name": "Teil", "parent_id": a}))
        nr = last()
        w.book(a, 60)
        refused(w, nr, a)


CASES = (status, call_offs, undo_of_an_undo, undo_keeps_the_lowest_level)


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
