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
        assert cents("PayableAmount") == o["gross_cents"] == o["net_cents"] + o["vat_cents"], "Betrag in der E-Rechnung"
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
    assert [(x["text"], x["net_cents"], x["chosen"]) for x in p["lines"]] == [("Analyse", 450000, False)], p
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


STORIES = (words, numbers, by_hours, fixed_price, by_packages, framework, proofs, crash)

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
