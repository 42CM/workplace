"""Hours, plan and actual, change requests, invoices and evidence (from 2.3.0): whole stories with sums that were worked out by hand.

python werkzeuge/tests/billingtest.py [--rules <EN16931-UBL-validation.xslt> <XRechnung-UBL-validation.xslt>] [--only <part of a name>]

Works on throwaway databases only. With --rules (needs the package saxonche) every electronic invoice is also checked against the official
Schematron rules, and an invoice broken on purpose shows that the check notices something.
"""
import argparse
import datetime as dt
import json
import sys
import tempfile
import traceback
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import change_requests as C  # noqa: E402
import consistency  # noqa: E402
import contracts  # noqa: E402
import controlling  # noqa: E402
import evidence as N  # noqa: E402
import invoices as I  # noqa: E402
import kern as K  # noqa: E402
import offer  # noqa: E402
import project_plan as P  # noqa: E402
import time_booking as T  # noqa: E402

TODAY = dt.date.today()
SENDER = I.clean_sender({"name": "Alex Beispiel", "company": "Beispiel Beratung", "street": "Musterweg 1", "postcode": "12345", "city": "Musterstadt", "tax_number": "12/345/67890", "vat_id": "DE 123456789", "phone": "1234567",
                         "email": "alex@example.org", "iban": "DE89 370400440532013000", "bic": "COBADEFFXXX", "bank": "Beispielbank"})
NUMBERS = {"format": "JJJJ-NNN", "start": 41, "start_year": TODAY.year}
XML = []


def day(n):
    return (TODAY + dt.timedelta(days=n)).isoformat()


def raises(k, text, f, *a, **b):
    try:
        f(*a, **b)
    except (k.Error, ValueError) as x:
        assert text in str(x), "Andere Meldung: %s" % x
        return
    raise AssertionError("Nicht abgelehnt: %s" % text)


class Case:
    p = "Datenplattform"

    def __init__(self):
        self.dir = tempfile.TemporaryDirectory()
        self.k = k = K.Kern(Path(self.dir.name), create=True)
        k.save("organisation", {"name": "Stadt Musterstadt", "art": "kunde", "adresse": "Rathausplatz 1, 12345 Musterstadt", "email": "rechnung@example.org"})
        for n in ("Erika Musterfrau", "Alex Beispiel", "Kim Muster"):
            k.save("person", {"name": n, "organisation": "Stadt Musterstadt" if n.startswith("Erika") else ""})
        k.save("projekt", {"name": self.p, "kunde": "Stadt Musterstadt", "phase": "Beauftragt"})

    def set(self, table, data, rid=None):
        return P.save(self.k, self.p, table, data, rid)

    def view(self):
        return P.view(self.k, self.p)

    def main(self, **data):
        """The main contract with other values."""
        c = contracts.main(self.k, self.view()["project"]["id"])
        return self.set("contract", dict({} if c else {"name": "Auftrag"}, **data), c and c["id"])

    def book(self, package, minutes, on=0, person="Alex Beispiel", **more):
        v, note = T.values(self.k, package, dict({"worked_on": day(on), "minutes": minutes, "person_id": person}, **more))
        return self.set("time_entry", dict(v, package_id=package))

    def issue(self, rid, **more):
        n = I.issue(self.k, self.p, rid, dict(SENDER, **more), NUMBERS)
        x = P._row(self.k, "invoice", {"id": rid})
        XML.append((n, x["xml"]))
        o = json.loads(x["snapshot"])
        root = ET.fromstring(x["xml"])
        cents = lambda tag: round(sum(float(e.text) for e in root.iter("{%s}%s" % (I.e_invoice.CBC, tag))) * 100)
        assert o["gross_cents"] == o["net_cents"] + o["vat_cents"] and cents("PayableAmount") == I.due(o) == o["gross_cents"] - o.get("prepaid_cents", 0) and cents("PrepaidAmount") == o.get("prepaid_cents", 0), "Betrag in der E-Rechnung"
        assert o["net_cents"] == sum(l["net_cents"] for l in o["lines"])
        return n, o

    def good(self):
        assert not list(self.k.db.execute("PRAGMA foreign_key_check"))
        found = [x["text"] for x in consistency.run(self.k) if x["art"] in ("verweis", "buchung", "rechnung")]
        assert not found, "Prüfung findet: %s" % found
        P.markdown(self.k, self.view()["project"]["id"], "[[x]]")
        P.short(self.k, self.p)
        contracts.overview(self.k, P.view)
        I.overview(self.k)


# ------------------------------------------------------------------ stories
def words():
    """What people say and type becomes the right fields."""
    t = dt.date(2026, 3, 4)             # a Wednesday
    places = [("a", "Betriebskonzept", ""), ("b", "Betrieb", "Aufbau"), ("c", "Betrieb", "Schulung"), ("d", "Workshops vorbereiten", "")]
    for text, want in {
        "Zwei Stunden Betriebskonzept heute Vormittag": {"minutes": 120, "package_id": "a", "worked_on": "2026-03-04"},
        "gestern 1,5 h Workshops vorbereiten mit Erika Musterfrau": {"minutes": 90, "package_id": "d", "worked_on": "2026-03-03", "person": "Erika Musterfrau"},
        "Montag eine halbe Stunde Betrieb Schulung": {"minutes": 30, "package_id": "c", "worked_on": "2026-03-02"},
        "am 27.2. von 9 bis 11:30 Uhr Betriebskonzept: Gliederung abgestimmt": {"start": "09:00", "end": "11:30", "package_id": "a", "worked_on": "2026-02-27", "activity": "Gliederung abgestimmt"},
        "eine dreiviertel Stunde Telefonat nicht abrechenbar": {"minutes": 45, "billable": 0, "activity": "Telefonat"},
        "1 Stunde 20 Minuten Betriebskonzept": {"minutes": 80, "package_id": "a"},
        "anderthalb Stunden Betriebskonzept": {"minutes": 90},
        "ein halber Tag Betriebskonzept": {"minutes": 240},
        "zwei und eine halbe Stunde Betriebskonzept": {"package_id": "a"},
        "Betrieb": {},                      # two places have this name: nothing is guessed
        "1:45 h Betriebskonzept": {"minutes": 105},
        "two hours Betriebskonzept yesterday": {"minutes": 120, "worked_on": "2026-03-03", "package_id": "a"},
        "": {}}.items():
        got = T.understand(text, places, ["Erika Musterfrau", "Alex Beispiel"], t)
        assert all(got.get(f) == x for f, x in want.items()), "%s → %s, erwartet %s" % (text, got, want)
        assert want or "package_id" not in got, got
    for text, n in {"1:30": 90, "1,5": 90, "1.25": 75, "90 min": 90, "2 h": 120, "1 Std 20 min": 80, "halber Tag": 240, "½": None, "abc": None, "0": None, "1:75": None, "8": 480, "1 Tag": 480, "2 Tage": 960}.items():
        assert T.minutes_in(text) == n, (text, T.minutes_in(text))
    assert [T.rounded(m, s) for m, s in ((7, 15), (8, 15), (1, 15), (22, 15), (23, 15), (90, 60), (89, 60), (13, 1))] == [15, 15, 15, 15, 30, 120, 60, 13]


def numbers():
    """The number follows the pattern, the start value and the highest number so far."""
    d = dt.date(2027, 2, 3)
    for used, fmt, start, year, want in (([], "JJJJ-NNN", 1, None, "2027-001"), ([], "JJJJ-NNN", 41, 2027, "2027-041"), (["2027-041"], "JJJJ-NNN", 41, 2027, "2027-042"), (["2026-099"], "JJJJ-NNN", 41, 2026, "2027-001"),
                                         (["7", "8"], "NNNN", 5, 2026, "0009"), ([], "RE-JJ-NN", 3, 2027, "RE-27-03"), (["2027-999"], "JJJJ-NNN", 1, None, "2027-1000"), (["2027-010", "2027-003"], "JJJJ-NNN", 2, 2027, "2027-011"),
                                         (["2027-01-9"], "JJJJ-MM-N", 1, None, "2027-02-1")):
        assert I.number(used, fmt, start, year, d) == want, (used, fmt, I.number(used, fmt, start, year, d))
    for bad in ("JJJJ", "NN-NN", "<N>"):
        try:
            I.check_format(bad)
        except ValueError:
            continue
        raise AssertionError(bad)
    assert I.iban_ok("DE89370400440532013000") and not I.iban_ok("DE89370400440532013001") and not I.iban_ok("")
    assert I.split_address("Rathausplatz 1, 12345 Musterstadt") == {"street": "Rathausplatz 1", "postcode": "12345", "city": "Musterstadt"}


def by_hours():
    """Time and material: rates per hour and day, a rise in between, a booking over midnight, two invoices, a cancellation."""
    w = Case()
    k, c = w.k, w.main(kind="time", rounding_minutes=15, cap_cents=1000000)
    a, b = w.set("work_package", {"name": "Betriebskonzept", "planned_days": 5}), w.set("work_package", {"name": "Einführung"})
    s = w.set("work_package", {"name": "Schulung", "parent_id": b})
    cat = w.set("work_package", {"name": "Abstimmung", "kind": "category"})
    t0 = w.book(cat, "1:00", -20)
    raises(k, "keine Position", I.create, k, w.p, c, "time")
    assert len(I.propose(k, w.view(), c, "time")["missing"]) == 1
    w.set("rate", {"contract_id": c, "unit": "hour", "cents": 12000, "valid_until": day(-6)})
    w.set("rate", {"contract_id": c, "unit": "hour", "cents": 13000, "valid_from": day(-5)})
    w.set("rate", {"contract_id": c, "unit": "day", "cents": 100000, "person_id": "Kim Muster"})
    raises(k, "Gebucht wird auf die unterste Ebene", w.book, b, 60)
    raises(k, "Zukunft", w.book, a, 60, 1)
    raises(k, "Diesen Satz gibt es", w.set, "rate", {"contract_id": c, "unit": "hour", "cents": 1, "valid_from": day(-5)})
    t1 = w.book(a, "1:20", -8)                                                  # rounds to 1:15 → 1.25 × 120
    t2 = w.book(a, "2", -2)                                                     # 2 × 130
    t3 = w.set("time_entry", dict(T.values(k, s, {"worked_on": day(-3), "start": "23:00", "end": "01:30", "person_id": "Alex Beispiel"})[0], package_id=s))      # 2.5 × 130
    t4 = w.book(a, "halber Tag", -4, "Kim Muster")                              # 0.5 × 1000
    t5 = w.book(a, "3", -4, billable=0)
    v = w.view()
    E = {t["id"]: t for t in v["entries"]}
    assert (E[t1]["minutes"], E[t1]["cents"]) == (75, 15000) and E[t2]["cents"] == 26000 and E[t3]["cents"] == 32500 and E[t4]["cents"] == 50000 and E[t5]["cents"] == 0 and E[t0]["cents"] == 12000, E
    assert E[t3]["worked_on"] == day(-3) and E[t3]["ended_at"].startswith(day(-2))
    L = T.look(v, day(-4))
    assert L["week"]["minutes"] == sum(L["week"]["sums"]) == sum(t["minutes"] for t in E.values() if t["worked_on"] in L["week"]["columns"])
    f = v["finance"]["contracts"][0]
    assert f["worked_cents"] == 135500 and f["billed_cents"] == 0 and f["unbilled_cents"] == 135500, f
    p = I.propose(k, v, c, "time", day(-9), day(0))
    assert p["net_cents"] == 123500 and len(p["lines"]) == 4, p                 # without the category three weeks ago
    keys = [x["key"] for x in p["lines"]]
    i1 = I.create(k, w.p, c, "time", day(-9), day(0), keys[:-1])
    raises(k, "neu geladen", I.create, k, w.p, c, "time", day(-9), day(0), keys)        # another window with the old list
    e = [t for t in w.view()["entries"] if t["invoice"] == i1][0]
    raises(k, "steht in einer Rechnung", w.set, "time_entry", {"minutes": 30}, e["id"])
    raises(k, "steht in einer Rechnung", P.remove, k, w.p, "time_entry", e["id"])
    raises(k, "Menge und Preis", I.edit_line, k, w.p, i1, P._rows(k, "SELECT id FROM invoice_line WHERE invoice_id = ?", i1)[0]["id"], {"price_cents": 1})
    I.edit_line(k, w.p, i1, "", {"text": "Nachlass", "quantity": -1, "price_cents": 5000})
    before = I.show(k, w.p, i1, SENDER, NUMBERS)
    assert not before["gaps"], before["gaps"]
    n, o = w.issue(i1)
    assert n == "%d-041" % TODAY.year and o["net_cents"] == before["content"]["net_cents"] and o["vat_cents"] == round(o["net_cents"] * .19), o
    sheet = I.sheet(o)
    assert sum(t["minutes"] for l in o["lines"] for t in l["entries"]) and any(b[0] == "table" for b in sheet)
    for sql in ("UPDATE invoice SET snapshot = '{}' WHERE id = ?", "UPDATE invoice SET number = 'x' WHERE id = ?", "DELETE FROM invoice WHERE id = ?", "UPDATE invoice SET deleted = 'x' WHERE id = ?", "UPDATE invoice SET status = 'draft' WHERE id = ?"):
        try:
            k.db.execute(sql, (i1,))
        except Exception:
            continue
        raise AssertionError("Gestellte Rechnung veränderbar: " + sql)
    k.db.rollback() if k.db.in_transaction else None
    i2 = I.create(k, w.p, c, "time")
    raises(k, "", I.drop, k, w.p, i1)
    n2, o2 = w.issue(i2)
    assert n2.endswith("042") and o["net_cents"] + 5000 + o2["net_cents"] == 135500
    w.good()
    # payment and cancellation
    I.pay(k, w.p, i2, "", 100)
    assert [r["state"] for r in w.view()["invoices"] if r["id"] == i2] == ["part"]
    I.pay(k, w.p, i2)
    assert w.view()["finance"]["contracts"][0]["open_cents"] == o["gross_cents"]
    raises(k, "Grund", I.cancel, k, w.p, i1, "", SENDER, NUMBERS)
    st = I.cancel(k, w.p, i1, "Falscher Zeitraum", SENDER, NUMBERS)
    x = P._row(k, "invoice", {"id": st})
    XML.append((x["number"], x["xml"]))
    assert x["number"].endswith("043") and json.loads(x["snapshot"])["gross_cents"] == -o["gross_cents"]
    raises(k, "", I.cancel, k, w.p, i1, "noch einmal", SENDER, NUMBERS)
    raises(k, "nicht stornieren", I.cancel, k, w.p, st, "noch einmal", SENDER, NUMBERS)
    assert I.propose(k, w.view(), c, "time")["net_cents"] == o["net_cents"] + 5000          # open again
    i3 = I.create(k, w.p, c, "time")
    assert w.issue(i3)[0].endswith("044")
    raises(k, "", k.undo, k.db.execute("SELECT max(nr) FROM protokoll").fetchone()[0])
    w.good()


def fixed_price():
    """Fixed price with payment plan: accepted offer, change request, invoices by milestones that add up to the agreed amount to the cent."""
    w = Case()
    k, c = w.k, w.main(kind="fixed")
    w.set("rate", {"contract_id": c, "unit": "day", "cents": 99900})
    m1, m2, m3 = (w.set("milestone", {"name": n, "due_on": day(d), "payment_percent": p}) for n, d, p in (("Konzept", 10, 33.33), ("Aufbau", 40, 33.33), ("Abnahme", 80, 33.34)))
    a, b = w.set("work_package", {"name": "Konzept", "planned_days": 7, "milestone_id": m1}), w.set("work_package", {"name": "Aufbau", "planned_days": 13.5, "milestone_id": m2, "ends_on": day(40)})
    o = w.set("work_package", {"name": "Zusatz", "planned_days": 2, "optional": 1})
    v = w.view()
    net = v["costs"]["net"]
    assert net == round(20.5 * 99900)
    x = P.add_version(k, w.p, "offer", v["offer"]["number"], offer.snapshot(v, SENDER, 1), net)
    P.set_version_status(k, w.p, x, "sent")
    P.set_version_status(k, w.p, x, "accepted")
    v = w.view()
    assert [b["version"] for b in v["contracts"][0]["baselines"]] == [1] and v["contracts"][0]["baselines"][0]["net_cents"] == net, v["contracts"][0]["baselines"]
    # change: more days, a new package, the optional one included, a later milestone
    r = C.create(k, w.p, "Zweite Schnittstelle", c, "Der Kunde möchte ein zweites Verfahren anbinden.")
    raises(k, "noch keine Änderung", C.set_status, k, w.p, r, "sent")
    C.change(k, w.p, r, "work_package", b, {"planned_days": 15.5, "ends_on": day(50)})
    C.change(k, w.p, r, "work_package", "new", {"name": "Schnittstelle", "planned_days": 3, "ends_on": day(55)})
    C.change(k, w.p, r, "work_package", o, {"optional": 0})
    C.change(k, w.p, r, "milestone", m3, {"due_on": day(90)})
    C.change(k, w.p, r, "team_member", "Kim Muster", {"joins": 1})
    C.change(k, w.p, r, "work_package", a, {"planned_days": 7})                 # the same value: no change
    q = w.view()["changes"][0]
    assert len(q["items"]) == 8 and (q["before"]["days"], q["after"]["days"]) == (20.5, 27.5) and q["after"]["net_cents"] == round(27.5 * 99900), q
    assert w.view()["costs"]["net"] == net                                       # nothing happened yet
    C.blocks(w.view(), q, SENDER)
    C.set_status(k, w.p, r, "sent")
    raises(k, "Kontakten", C.set_status, k, w.p, r, "accepted")
    raises(k, "schon", C.change, k, w.p, r, "work_package", b, {"planned_days": 1})
    raises(k, "Änderungen", w.set, "work_package", {"planned_days": 14}, b)    # agreed: only a change request moves the days
    raises(k, "Änderungen", w.set, "work_package", {"name": "Nebenbei"})
    w.set("work_package", {"ends_on": day(41)}, b)                              # the plan moves while the client thinks
    raises(k, "Der Plan hat sich", C.set_status, k, w.p, r, "accepted", "", "Erika Musterfrau")
    w.set("work_package", {"ends_on": day(40)}, b)
    C.set_status(k, w.p, r, "accepted", "", "Erika Musterfrau")
    v = w.view()
    B = v["contracts"][0]["baselines"]
    assert [x["version"] for x in B] == [1, 2] and B[1]["net_cents"] == round(27.5 * 99900) == v["contracts"][0]["net_cents"], (B, v["contracts"][0]["net_cents"])
    assert {x["name"] for x in v["packages"]} == {"Konzept", "Aufbau", "Zusatz", "Schnittstelle"} and any(t["name"] == "Kim Muster" for t in v["people"])
    q = v["changes"][0]
    assert q["decided_by"] == "Erika Musterfrau" and q["after"]["net_cents"] == B[1]["net_cents"] and q["before"]["net_cents"] == net
    C.withdraw(k, w.p, r)
    v = w.view()
    assert v["contracts"][0]["net_cents"] == net and [x["version"] for x in v["contracts"][0]["baselines"]] == [1] and v["changes"][0]["status"] == "sent" and len(v["packages"]) == 3
    # first payment before the change is agreed, the others after it
    raises(k, "keine Position", I.create, k, w.p, c, "payments")
    w.set("work_package", {"status": "approved"}, a)
    i1 = I.create(k, w.p, c, "payments")
    first = w.issue(i1)[1]["net_cents"]
    assert first == offer.whole(offer._dec(net) * offer._dec(33.33) / 100)
    raises(k, "bleibt deshalb erhalten", P.remove, k, w.p, "milestone", m1)
    C.set_status(k, w.p, r, "accepted", "", "Erika Musterfrau")
    keys = [m2, m3]
    i2 = I.create(k, w.p, c, "payments", keys=keys)
    raises(k, "schon eine Rechnung", C.withdraw, k, w.p, r)
    total = first + I.show(k, w.p, i2, SENDER, NUMBERS)["content"]["net_cents"]
    assert total == round(27.5 * 99900), total
    raises(k, "Leistungszeitraum", w.issue, i2)
    I.edit(k, w.p, i2, {"period_from": day(-30), "period_to": day(0)})
    w.issue(i2)
    f = w.view()["finance"]["contracts"][0]
    assert f["billed_cents"] == f["agreed_cents"] == round(27.5 * 99900), f
    assert not I.propose(k, w.view(), c, "payments")["lines"]
    w.good()


def by_packages():
    """Price per package, one package by effort next to it, small business without tax."""
    w = Case()
    k, c = w.k, w.main(kind="packages", vat_percent=19)
    w.set("rate", {"contract_id": c, "unit": "day", "cents": 80000})
    a = w.set("work_package", {"name": "Analyse", "price_cents": 450000, "starts_on": day(-20)})
    b = w.set("work_package", {"name": "Beratung nach Bedarf", "billing": "time"})
    d = w.set("work_package", {"name": "Intern", "billing": "none"})
    w.book(b, 480, -1)
    w.book(d, 480, -1)
    w.set("work_package", {"status": "done"}, a)
    p = I.propose(k, w.view(), c, "packages")
    assert [(x["text"], x["net_cents"], x["chosen"]) for x in p["lines"]] == [("Analyse", 450000, True)], p
    w.set("work_package", {"status": "approved"}, a)
    i1 = I.create(k, w.p, c, "packages", small=True)
    n, o = w.issue(i1, small_business=True)
    assert o["vat_cents"] == 0 and o["gross_cents"] == 450000 and any(x[0] == "p" and "§ 19" in x[1] for x in I.blocks(o)), o
    p = I.propose(k, w.view(), c, "time")
    assert [(x["quantity"], x["net_cents"]) for x in p["lines"]] == [(1, 80000)], p
    raises(k, "steht in einer Rechnung", P.remove, k, w.p, "work_package", a)
    w.good()


def framework():
    """Framework contract with two call-offs: rates come from above, each call-off has its own invoice and address."""
    w = Case()
    k, c = w.k, w.main(kind="framework", bill_name="Zentrale Vergabestelle", bill_street="Amtsweg 2", bill_postcode="12345", bill_city="Musterstadt", buyer_reference="99-MUSTER-01")
    w.set("rate", {"contract_id": c, "unit": "day", "cents": 96000, "label": "Senior"})
    w.set("rate", {"contract_id": c, "unit": "day", "cents": 72000, "label": "Junior"})
    x, y = (w.set("contract", {"name": n, "kind": "time", "parent_id": c, "cap_cents": 500000, "order_number": n}) for n in ("Abruf 1", "Abruf 2"))
    a, b = w.set("work_package", {"name": "Erstes", "contract_id": x}), w.set("work_package", {"name": "Zweites", "contract_id": y})
    junior = [r["id"] for r in P._rows(k, "SELECT id FROM rate WHERE label = 'Junior'")][0]
    w.book(a, 480, -1)
    w.book(b, 240, -1, "Kim Muster", rate_id=junior)
    v = w.view()
    assert {t["package"]: t["cents"] for t in v["entries"]} == {"Erstes": 96000, "Zweites": 36000}, v["entries"]
    assert [r["agreed_cents"] for r in controlling.plan_actual(contracts.overview(k, P.view))] == [1000000]         # the sums of the call-offs
    i1 = I.create(k, w.p, x, "time")
    s = I.show(k, w.p, i1, SENDER, NUMBERS)
    assert s["content"]["buyer"]["name"] == "Zentrale Vergabestelle" and s["content"]["order_number"] == "Abruf 1" and s["limit"]["left_cents"] == 404000, s
    w.issue(i1)
    assert I.propose(k, w.view(), y, "time")["net_cents"] == 36000
    w.good()


def proofs():
    """Evidence: one record for several contracts, validity, taking back."""
    w = Case()
    k, c = w.k, w.main(kind="fixed")
    e = N.save(k, {"name": "Berufshaftpflicht", "kind": "insurance", "valid_until": day(30), "amount_cents": 300000000})
    f = N.save(k, {"name": "Eigenerklärung", "kind": "declaration", "valid_until": day(-1)})
    N.use(k, w.p, e, c)
    o = N.overview(k)
    assert (o["expired"], o["soon"]) == (1, 1) and [r["uses"][0]["project"] for r in o["evidence"] if r["id"] == e] == [w.p]
    raises(k, "Ende liegt vor", N.save, k, {"issued_on": day(0), "valid_until": day(-5)}, e)
    N.remove(k, e)
    assert not [r for r in w.view()["evidence"] if r["id"] == e]
    k.undo(k.db.execute("SELECT max(nr) FROM protokoll").fetchone()[0])
    assert [r for r in w.view()["evidence"] if r["id"] == e][0]["here"] == [c] and f
    last = lambda text: k.db.execute("SELECT max(nr) FROM protokoll WHERE text LIKE ?", (text,)).fetchone()[0]
    N.use(k, w.p, e, c, False)
    off = last("Nachweis gehört nicht mehr%")
    N.remove(k, e)
    k.undo(off)                     # the evidence is gone by now, so its link stays away
    w.good()
    g = N.save(k, {"name": "Bürgschaft", "kind": "guarantee"})
    N.use(k, w.p, g, c)
    k.undo(last("Nachweis angelegt: Bürgschaft"))
    w.good()


def _final(w, c, ids, source, expected, open_=0):
    """Final invoice after interim ones, worked out by hand: the whole service, minus what was paid, and the turnover counted once."""
    k = w.k
    f = I.create(k, w.p, c, source, kind="final")
    if any(not x["period_from"] for x in P._rows(k, "SELECT * FROM invoice WHERE id = ?", f)):
        I.edit(k, w.p, f, {"period_from": day(-60), "period_to": day(0)})
    s = I.show(k, w.p, f, SENDER, NUMBERS)
    assert not s["gaps"] and not s["unbilled"], s
    raises(k, "schon eine Schlussrechnung", I.create, k, w.p, c, source, kind="final")
    o = w.issue(f)[1]
    vat = offer.whole(offer._dec(expected) * 19 / 100)
    paid = sum(P._row(k, "invoice", {"id": i})["paid_cents"] or 0 for i in ids)
    assert (o["net_cents"], o["vat_cents"], o["gross_cents"]) == (expected, vat, expected + vat), (o["net_cents"], expected)
    assert [d["paid_cents"] for d in o["deductions"]] == [P._row(k, "invoice", {"id": i})["paid_cents"] or 0 for i in ids] and o["due_cents"] == expected + vat - paid, o["deductions"]
    assert all(d["paid_net_cents"] + d["paid_vat_cents"] == d["paid_cents"] for d in o["deductions"])
    text = json.dumps(I.blocks(o), ensure_ascii=False)
    assert all(d["number"] in text for d in o["deductions"]) and "Schlussrechnung" in text and ("nicht zusätzlich zu zahlen" in text) == bool(open_)
    x = w.view()["finance"]["contracts"]
    assert next(y for y in x if y["id"] == c)["billed_cents"] == expected, (x, expected)
    L = {r["id"]: r for r in w.view()["invoices"]}
    assert L[f]["open_cents"] == o["due_cents"] and all(L[i]["open_cents"] == 0 for i in ids), L
    assert sum(r["paid_cents"] or 0 for r in L.values() if r["status"] != "cancelled") + L[f]["open_cents"] == expected + vat
    assert I.overview(k)["figures"]["year_cents"] == sum(r["net_cents"] for r in L.values() if r["status"] in ("issued", "paid") and not r["cancels_id"])
    return f, o


def final_by_hours():
    """Three interim invoices over bookings, single bookings left out, one interim invoice paid in part, then the final invoice."""
    w = Case()
    k, c = w.k, w.main(kind="time", rounding_minutes=15)
    w.set("rate", {"contract_id": c, "unit": "hour", "cents": 11333})
    a, b = (w.set("work_package", {"name": n}) for n in ("Konzept", "Aufbau"))
    ids, sum_ = [], 0
    for r in range(3):
        for i, m in enumerate((75, 105, 225)):
            w.book(a if i else b, m, -40 + 10 * r + i)
        p = I.propose(k, w.view(), c, "time", kind="interim")
        skip = p["lines"][0]["entries"][0]["id"]
        i = I.create(k, w.p, c, "time", kind="interim", entries=[t["id"] for x in p["lines"] for t in x["entries"] if t["id"] != skip])
        n, o = w.issue(i)
        assert o["ordinal"] == r + 1 and "<cbc:InvoiceTypeCode>326<" in XML[-1][1] and any(x[:2] == ["title", "%d. Zwischenrechnung" % (r + 1)] for x in I.blocks(o)), o
        assert skip not in json.dumps(o)
        ids.append(i)
        sum_ += o["net_cents"]
    I.pay(k, w.p, ids[0])
    I.pay(k, w.p, ids[1], cents=20000)
    rest = I.propose(k, w.view(), c, "time", kind="final")["net_cents"]
    f, o = _final(w, c, ids, "time", sum_ + rest, open_=1)
    raises(k, "steht in der Schlussrechnung", I.pay, k, w.p, ids[2])
    raises(k, "schon eine Schlussrechnung", I.create, k, w.p, c, "time", kind="interim")
    I.pay(k, w.p, f)
    assert next(r for r in w.view()["invoices"] if r["id"] == f)["state"] == "paid"
    w.good()


def final_by_packages():
    """Packages in parts: 33.33 %, 33.33 % and the rest add up to the price, with a package by effort and one that is finished at once."""
    w = Case()
    k, c = w.k, w.main(kind="packages")
    w.set("rate", {"contract_id": c, "unit": "day", "cents": 80000})
    a = w.set("work_package", {"name": "Analyse", "price_cents": 1000001, "starts_on": day(-50), "status": "active"})
    b = w.set("work_package", {"name": "Schulung", "price_cents": 250000, "starts_on": day(-10)})
    h = w.set("work_package", {"name": "Nach Aufwand", "billing": "time"})
    w.book(h, 240, -1)
    p = I.propose(k, w.view(), c, "all", kind="interim")
    assert {x["text"]: (x["chosen"], x["ready"]) for x in p["lines"]} == {"Analyse": (False, False), "Schulung": (False, False), "Nach Aufwand": (True, True)}, p
    raises(k, "Anteil", I.create, k, w.p, c, "all", keys=[a], kind="interim")
    raises(k, "zwischen 0 und 100", I.create, k, w.p, c, "all", keys=[a], shares={a: 101}, kind="interim")
    ids = [I.create(k, w.p, c, "all", keys=[a], shares={a: "33,33"}, kind="interim")]
    assert w.issue(ids[0])[1]["net_cents"] == 333300
    w.set("work_package", {"status": "done"}, b)
    p = I.propose(k, w.view(), c, "all", kind="interim")
    ids.append(I.create(k, w.p, c, "all", keys=[a, b] + [x["key"] for x in p["lines"] if x["source"] == "time"], shares={a: 33.33}, kind="interim"))
    assert w.issue(ids[1])[1]["net_cents"] == 333300 + 250000 + 40000
    w.book(h, 480, 0)
    w.set("work_package", {"status": "approved"}, a)
    p = I.propose(k, w.view(), c, "packages", kind="interim")
    assert [(x["share"], x["price_cents"], x["chosen"]) for x in p["lines"]] == [(33.34, 333401, True)], p
    ids.append(I.create(k, w.p, c, "all", keys=[a], shares={a: 33}, kind="interim"))
    w.issue(ids[2])
    raises(k, "Entwurf", _with_draft, w, c, h)
    for i in ids:
        I.pay(k, w.p, i)
    f, o = _final(w, c, ids, "all", 1000001 + 250000 + 120000)
    assert o["lines"][-2]["text"].startswith("Analyse, restlicher Anteil") or o["lines"][-1]["text"].startswith("Analyse, restlicher Anteil"), o["lines"]
    w.good()


def _with_draft(w, c, h):
    """No final invoice while an interim draft waits."""
    k = w.k
    d = I.create(k, w.p, c, "time", kind="interim")
    f = I.create(k, w.p, c, "packages", kind="final")
    try:
        w.issue(f)
    finally:
        I.drop(k, w.p, f)
        I.drop(k, w.p, d)


def final_fixed_price():
    """Fixed price with a payment plan: three payments, the final invoice closes with the last share and names the services."""
    w = Case()
    k, c = w.k, w.main(kind="fixed")
    w.set("rate", {"contract_id": c, "unit": "day", "cents": 99900})
    M = [w.set("milestone", {"name": n, "due_on": day(-9), "payment_percent": p}) for n, p in (("Start", 14.29), ("Konzept", 28.57), ("Aufbau", 28.57), ("Abnahme", 28.57))]
    w.set("work_package", {"name": "Plattform", "planned_days": 17.5})
    ids = []
    for m in M[:3]:
        ids.append(I.create(k, w.p, c, "payments", keys=[m], kind="interim"))
        I.edit(k, w.p, ids[-1], {"period_from": day(-60), "period_to": day(0)})
        w.issue(ids[-1])
        I.pay(k, w.p, ids[-1])
    f, o = _final(w, c, ids, "payments", round(17.5 * 99900))
    assert o["services"] == ["Plattform"]
    w.good()


def final_call_off():
    """Framework contract: the call-off has its interim and final invoices, the other call-off is not touched."""
    w = Case()
    k, c = w.k, w.main(kind="framework")
    w.set("rate", {"contract_id": c, "unit": "day", "cents": 96000})
    x, y = (w.set("contract", {"name": n, "kind": "time", "parent_id": c, "cap_cents": 900000}) for n in ("Abruf 1", "Abruf 2"))
    a, b = w.set("work_package", {"name": "Erstes", "contract_id": x}), w.set("work_package", {"name": "Zweites", "contract_id": y})
    ids = []
    for r in range(3):
        w.book(a, 420, -20 + r)
        w.book(b, 480, -20 + r)
        ids.append(I.create(k, w.p, x, "time", kind="interim"))
        w.issue(ids[-1])
        I.pay(k, w.p, ids[-1])
    w.book(a, 60, -1)
    _final(w, x, ids, "time", 3 * 84000 + 12000)
    assert I.propose(k, w.view(), y, "time")["net_cents"] == 3 * 96000
    I.create(k, w.p, y, "time", kind="interim")
    w.good()


def cancel_interim():
    """An interim invoice is cancelled before the final one, and after it: then the final one has to go first."""
    w = Case()
    k, c = w.k, w.main(kind="time")
    w.set("rate", {"contract_id": c, "unit": "hour", "cents": 10000})
    a, ids = w.set("work_package", {"name": "Arbeit"}), []
    for r in range(3):
        w.book(a, 60 * (r + 1), -10 + r)
        ids.append(I.create(k, w.p, c, "time", kind="interim"))
        w.issue(ids[-1])
    I.pay(k, w.p, ids[0])
    f = I.create(k, w.p, c, "time", kind="final")                        # everything is billed already: no line of its own
    I.cancel(k, w.p, ids[1], "Falscher Zeitraum", SENDER, NUMBERS)       # before: the draft of the final one follows and says what is missing now
    s = I.show(k, w.p, f, SENDER, NUMBERS)
    assert len(s["content"]["deductions"]) == 2 and s["content"]["net_cents"] == 40000 and [x["net_cents"] for x in s["unbilled"]] == [20000], s
    I.drop(k, w.p, f)
    good = [ids[0], ids[2]]
    f, o = _final(w, c, good, "time", 60000, open_=1)
    raises(k, "Storniere zuerst die Schlussrechnung", I.cancel, k, w.p, ids[2], "Fehler", SENDER, NUMBERS)     # after
    n = I.cancel(k, w.p, f, "Fehler im Zeitraum", SENDER, NUMBERS)
    b = json.loads(P._row(k, "invoice", {"id": n})["snapshot"])
    XML.append((b["number"], P._row(k, "invoice", {"id": n})["xml"]))
    assert b["due_cents"] == -o["due_cents"] and b["net_cents"] == -60000 and any(x[1] == "Storno der Schlussrechnung" for x in I.blocks(b)), b
    L = {r["id"]: r for r in w.view()["invoices"]}
    assert L[ids[2]]["open_cents"] == 35700 and L[ids[2]]["state"] == "open", L[ids[2]]       # is due on its own again
    I.cancel(k, w.p, ids[2], "Fehler", SENDER, NUMBERS)
    _final(w, c, ids[:1], "time", 60000)
    w.good()


def draft_follows():
    """A draft reads names and tax from the project. An amount that changed there is reported and taken over with one click; an issued invoice stays."""
    w = Case()
    k, c = w.k, w.main(kind="packages", bill_name="Stadt Musterstadt", bill_street="Rathausplatz 1", bill_postcode="12345", bill_city="Musterstadt", bill_email="rechnung@example.org")
    r = w.set("rate", {"contract_id": c, "unit": "day", "cents": 80000})
    a = w.set("work_package", {"name": "Analyse", "planned_days": 5, "starts_on": day(-9), "status": "done"})
    b = w.set("work_package", {"name": "Beratung", "billing": "time"})
    t = w.book(b, 480, -3)
    one = I.create(k, w.p, c, "packages", kind="interim", shares={a: 40})
    two = I.create(k, w.p, c, "time", day(-5), day(0), kind="interim")
    show = lambda i: I.show(k, w.p, i, SENDER, NUMBERS)
    text = lambda i: [l["text"] for l in show(i)["content"]["lines"]]
    assert text(one) == ["Analyse, Anteil 40 %"] and not show(one)["gaps"] and show(one)["content"]["net_cents"] == 160000
    w.set("work_package", {"name": "Bestandsaufnahme"}, a)
    w.set("contract", {"vat_percent": 7}, c)
    assert text(one) == ["Bestandsaufnahme, Anteil 40 %"] and show(one)["content"]["vat_cents"] == 11200
    w.set("work_package", {"planned_days": 6}, a)
    w.set("rate", {"cents": 90000}, r)
    assert [g["at"] for g in show(one)["gaps"]] == ["amounts"] == [g["at"] for g in show(two)["gaps"]], show(one)["gaps"]
    raises(k, "Neuer Betrag", I.issue, k, w.p, one, SENDER, NUMBERS)
    for i, net in ((one, 216000), (two, 90000)):
        I.take_over(k, w.p, i)
        assert not show(i)["gaps"] and show(i)["content"]["net_cents"] == net
    line = show(two)["content"]["lines"][0]["id"]
    I.edit_line(k, w.p, two, line, {"text": "Beratung vor Ort"})
    w.set("work_package", {"name": "Begleitung"}, b)
    assert text(two) == ["Beratung vor Ort"]              # people wrote it, it stays
    _, said = w.issue(one)
    w.set("work_package", {"name": "Anders"}, a)
    assert json.loads(P._row(k, "invoice", {"id": one})["snapshot"]) == said and [x["text"] for x in I._lines(k, one)] == ["Bestandsaufnahme, Anteil 40 %"]
    w.good()


def crash():
    """Something breaks in the middle of issuing: no number is used and the draft is unchanged."""
    w = Case()
    k, c = w.k, w.main(kind="time")
    w.set("rate", {"contract_id": c, "unit": "hour", "cents": 10000})
    w.book(w.set("work_package", {"name": "Arbeit"}), 60)
    i = I.create(k, w.p, c, "time")
    real = I.e_invoice.build
    I.e_invoice.build = lambda o: 1 / 0
    try:
        I.issue(k, w.p, i, SENDER, NUMBERS)
        raise AssertionError
    except ZeroDivisionError:
        pass
    finally:
        I.e_invoice.build = real
    r = P._row(k, "invoice", {"id": i})
    assert r["status"] == "draft" and r["number"] == "" and w.issue(i)[0].endswith("041")
    raises(k, "nicht gefunden", I.drop, k, w.p, "gibt es nicht")
    w.good()


def one_amount():
    """Payments and packages are two ways to bill one fixed price: together they never exceed the agreed amount, neither in a draft nor when issued."""
    w = Case()
    k, c = w.k, w.main(kind="fixed")
    a = w.set("work_package", {"name": "Analyse", "price_cents": 1000000, "status": "done"})
    w.set("work_package", {"name": "Konzept", "price_cents": 1000000, "status": "done"})
    w.set("work_package", {"name": "Schulung", "price_cents": 100000, "status": "done", "optional": True})
    for n in ("Zwischenstand", "Abnahme"):
        w.set("milestone", {"name": n, "due_on": day(0), "payment_percent": 50, "reached_on": day(0)})
    offered = lambda source: sum(x["price_cents"] for x in I.propose(k, w.view(), c, source)["lines"])
    draft = I.create(k, w.p, c, "packages", keys=[a])
    pay = I.create(k, w.p, c, "payments")
    line = I._lines(k, pay)[0]
    assert line["price_cents"] == 1000000 and offered("payments") == 0 and offered("packages") == 100000, (line, offered("payments"), offered("packages"))
    w.issue(draft)
    k.db.execute("UPDATE invoice_line SET price_cents = 2000000 WHERE id = ?", (line["id"],))   # as an older version could have stored it
    raises(k, "10.000,00 € statt 20.000,00 €", I.issue, k, w.p, pay, SENDER, NUMBERS)
    k.db.execute("UPDATE invoice_line SET price_cents = 1000000 WHERE id = ?", (line["id"],))
    w.issue(pay)
    assert offered("payments") == 0 and offered("packages") == 100000
    w.good()


def draft_opens_with_tiny_price():
    """The price becomes so small that nothing is left for the billed share: the draft still opens, says so and can take the amount over."""
    w = Case()
    k, c = w.k, w.main(kind="fixed")
    a = w.set("work_package", {"name": "Konzept", "price_cents": 500000, "status": "done"})
    i = I.create(k, w.p, c, "packages", keys=[a], shares={a: 20})
    w.set("work_package", {"price_cents": 1}, a)
    assert [cents for _, cents in I.moved(k, w.view(), P._row(k, "invoice", {"id": i}))] == [0]
    assert I.show(k, w.p, i, SENDER, NUMBERS)["gaps"]
    I.take_over(k, w.p, i)
    assert I._lines(k, i)[0]["price_cents"] == 0
    raises(k, "bleibt kein Betrag", I.create, k, w.p, c, "packages", keys=[a], shares={a: 20})


def one_amount_changed():
    """After all payments are billed the client agrees to one more package: exactly this one is offered, the others only instead of it."""
    w = Case()
    k, c = w.k, w.main(kind="fixed")
    P.save(k, w.p, "project_plan", {"expenses_cents": 50000})
    old = [w.set("work_package", {"name": n, "price_cents": 500000, "status": "done"}) for n in ("Analyse", "Konzept")]
    part = I.create(k, w.p, c, "packages", keys=[old[0], "side"])
    assert not I.moved(k, w.view(), P._row(k, "invoice", {"id": part})), "Nebenkosten für den Gesamtpreis gehalten"
    I.drop(k, w.p, part)
    for n in ("Zwischenstand", "Abnahme"):
        w.set("milestone", {"name": n, "due_on": day(0), "payment_percent": 50, "reached_on": day(0)})
    w.issue(I.create(k, w.p, c, "payments"))
    assert not I.propose(k, w.view(), c, "all")["lines"]          # nothing left, neither packages nor extra costs
    r = C.create(k, w.p, "Zweite Schnittstelle", c)
    C.change(k, w.p, r, "work_package", "new", {"name": "Schnittstelle", "price_cents": 80000})
    C.set_status(k, w.p, r, "accepted", "", "Erika Musterfrau")
    new = next(a["id"] for a in w.view()["packages"] if a["name"] == "Schnittstelle")
    w.set("work_package", {"status": "done"}, new)
    L = {x["key"]: x for x in I.propose(k, w.view(), c, "packages")["lines"]}
    assert [i for i, x in L.items() if x["chosen"]] == [new] and L[new]["price_cents"] == 80000 and L[old[0]]["price_cents"] == 80000, L
    raises(k, "800,00 € mehr als vereinbart", I.create, k, w.p, c, "packages", keys=[old[0], new])
    w.issue(I.create(k, w.p, c, "packages"))
    assert not I.propose(k, w.view(), c, "packages")["lines"] and w.view()["finance"]["contracts"][0]["billed_cents"] == 1130000
    # a contract of its own with a rate per hour only: a day costs its hours, in the proposal and in a change request
    d = w.set("contract", {"name": "Zweiter Auftrag", "kind": "packages"})
    w.set("rate", {"contract_id": d, "unit": "hour", "cents": 10000})
    a = w.set("work_package", {"name": "Workshop", "planned_days": 2, "status": "done", "contract_id": d})
    C.create(k, w.p, "Mehr Tage", d)
    assert I.propose(k, w.view(), d, "packages")["net_cents"] == 160000 == next(x for x in w.view()["changes"] if x["title"] == "Mehr Tage")["before"]["net_cents"] and a
    # booked days of 8 hours do not get into a contract with days of 7 hours, not by way of a package above either
    w.set("contract", {"minutes_per_day": 420}, d)
    b = w.set("work_package", {"name": "Einzeln", "billing": "none"})
    w.book(b, 240)
    raises(k, "Arbeitstag anders lang", w.set, "work_package", {"parent_id": a}, b)
    w.good()


STORIES = (one_amount, one_amount_changed, draft_opens_with_tiny_price, words, numbers, by_hours, fixed_price, by_packages, framework, proofs, final_by_hours, final_by_packages, final_fixed_price, final_call_off, cancel_interim, draft_follows, crash)

if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--rules", nargs="*", default=[])
    a.add_argument("--only", default="")
    a = a.parse_args()
    bad = 0
    for f in STORIES:
        if a.only in f.__name__:
            try:
                f()
                print("ok     " + f.__name__)
            except Exception:
                bad += 1
                print("FEHLER %s\n%s" % (f.__name__, traceback.format_exc()[-1800:]))
    if a.rules:
        from saxonche import PySaxonProcessor
        S = "{http://purl.oclc.org/dsdl/svrl}"
        with PySaxonProcessor() as proc:
            rules = [proc.new_xslt30_processor().compile_stylesheet(stylesheet_file=x) for x in a.rules]
            broken = XML[0][1].replace("<cbc:PayableAmount currencyID=\"EUR\">", "<cbc:PayableAmount currencyID=\"EUR\">1").replace("cbc:BuyerReference>", "cbc:AccountingCost>")
            for n, x in XML + [("absichtlich falsch", broken)]:
                L = []
                for r in rules:
                    out = ET.fromstring(r.transform_to_string(xdm_node=proc.parse_xml(xml_text=x)))
                    L += ["%s: %s" % (e.get("id"), e.findtext(S + "text", "").strip()[:200]) for e in out.iter(S + "failed-assert") if e.get("flag") != "information"]
                bad += bool(L) != (n == "absichtlich falsch")
                print("E-Rechnung %s: %s" % (n, L or "ohne Fund"))
    print("%d Fehler" % bad if bad else "Alles ohne Fund")
    sys.exit(1 if bad else 0)
