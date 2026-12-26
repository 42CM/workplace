"""The storage rule (from 2.4.0): every value stands in one field, every other view, document and export reads it from there.

    python werkzeuge/tests/storagetest.py            all cases
    python werkzeuge/tests/storagetest.py outputs    one case

outputs     changes every source once and compares all outputs: the new value arrives everywhere, the old one is gone everywhere
one_field   looks for the new value in the whole database: it stands in one cell (the log keeps old states and does not count)
no_reader   writes into columns that only older versions of the app use: no output changes
decided     every column of the project tables is either a source in SOURCES or listed below with its reason
documented  every source stands in docs/storage.md
frozen      a sent offer, agreed rates and an issued invoice keep what they said when the source changes

Duplicate files are searched by controllingtest.js, because files only appear with the app running. All names are invented.
"""
import datetime as dt
import json
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import contracts  # noqa: E402
import controlling  # noqa: E402
import evidence as N  # noqa: E402
import invoices as I  # noqa: E402
import offer  # noqa: E402
import project_plan as P  # noqa: E402
import project_schema  # noqa: E402
from billingtest import SENDER, Case, day  # noqa: E402

PAGE, OFFER, PLAN, REPORT, CONTROL, INVOICE, SHEET = "page", "offer", "plan", "report", "controlling", "invoice", "timesheet"
PROJECT_TABLES = ("project_plan", "work_package", "milestone", "goal", "indicator", "measurement", "log_entry", "evaluation", "strand", "contract", "rate", "contract_deadline", "criterion", "valid_fact", "current_state",
                  "time_entry", "team_member", "evidence", "invoice", "invoice_line", "change_request", "baseline", "baseline_package", "document_version")


class World:
    """One project with something in every table, and all outputs that show it."""
    def __init__(self):
        w = self.w = Case()
        k, s = w.k, w.set
        s("project_plan", {"background": "Start", "client_budget_cents": 5000000})
        self.id = {"projekt": w.view()["project"]["id"], "organisation": k.find("Stadt Musterstadt", "organisation")[1]["id"], "person": k.find("Erika Musterfrau", "person")[1]["id"], "me": k.find("Alex Beispiel", "person")[1]["id"]}
        i = self.id
        s("project_plan", {"contact_id": "Erika Musterfrau"})
        i["contract"] = w.main(kind="time", bill_name="Stadt Musterstadt", bill_street="Rathausplatz 1", bill_postcode="12345", bill_city="Musterstadt")
        i["rate"] = s("rate", {"contract_id": i["contract"], "unit": "day", "cents": 80000})
        i["milestone"] = s("milestone", {"name": "Übergabe", "due_on": day(40)})
        i["strand"] = s("strand", {"name": "Aufbau"})
        i["work_package"] = s("work_package", {"name": "Analyse", "planned_days": 5, "milestone_id": i["milestone"], "responsible_id": "Alex Beispiel", "strand_id": i["strand"], "starts_on": day(1), "ends_on": day(20)})
        i["goal"] = s("goal", {"text": "Alle nutzen dieselben Daten"})
        i["indicator"] = s("indicator", {"goal_id": i["goal"], "name": "Anteil", "unit": "Prozent"})
        i["measurement"] = s("measurement", {"indicator_id": i["indicator"], "measured_on": day(0), "value": 3})
        i["log_entry"] = s("log_entry", {"kind": "decision", "text": "Beschluss"})
        i["evaluation"] = s("evaluation", {"kind": "final", "evaluated_on": day(0), "goal_answer": "Ja"})
        i["criterion"] = s("criterion", {"package_id": i["work_package"], "text": "Liste liegt vor"})
        i["valid_fact"] = s("valid_fact", {"kind": "decision", "text": "Es gilt der Plan"})
        i["contract_deadline"] = s("contract_deadline", {"contract_id": i["contract"], "name": "Abgabe", "due_on": day(12)})
        i["time_entry"] = w.book(i["work_package"], 60, activity="Termin vorbereitet")
        with k.lock, k._tx():
            i["current_state"] = P.state_from_note(k, i["projekt"], "Der Stand ist gut") or k.db.execute("SELECT id FROM current_state").fetchone()[0]
        i["evidence"] = N.save(k, {"name": "Haftpflicht", "kind": "insurance", "valid_until": day(15)})
        N.use(k, w.p, i["evidence"], i["contract"])
        i["invoice"] = I.create(k, w.p, i["contract"], "time", day(-5), day(5))

    def outputs(self):
        k, w = self.w.k, self.w
        v, pid = w.view(), self.id["projekt"]
        r = contracts.overview(k, P.view)
        r.update(billing=I.overview(k), proof=N.overview(k))
        for x in r["billing"]["invoices"]:
            x["files"] = {}
        r["board"] = controlling.dashboard(r, dict(controlling.DEFAULTS), dt.date.today().isoformat(), "", "", "")
        o = I.content(k, P._row(k, "invoice", {"id": self.id["invoice"]}), SENDER, "ENTWURF")
        text = lambda B: offer.plain(B)
        return {PAGE: json.dumps(v, ensure_ascii=False), OFFER: text(offer.blocks(offer.snapshot(v, SENDER, 1))), PLAN: P.markdown(k, pid, "[[x]]"), REPORT: P.report(k, w.p),
                CONTROL: json.dumps(r, ensure_ascii=False), INVOICE: text(I.blocks(o)), SHEET: text(offer.timesheet(v, day(-30), day(30), SENDER)[0])}

    def put(self, table, field, value):
        k, rid = self.w.k, self.id.get(table)
        if table in ("projekt", "organisation", "person"):
            return k.save(table, {field: value}, rid)
        if table == "beteiligt":
            return self.w.set("team_member", {"person_id": "Alex Beispiel", "role": value})
        if table == "current_state":
            with k.lock, k._tx():
                return P.state_from_note(k, self.id["projekt"], value)
        if table == "evidence":
            return N.save(k, {field: value}, rid)
        if table == "time_entry":           # while it stands in a draft it cannot be changed
            I.drop(k, self.w.p, self.id["invoice"])
        if table == "invoice":
            return I.edit(k, self.w.p, rid, {field: value})
        return self.w.set(table, {field: value}, None if table == "project_plan" else rid)


def d(n):
    """A date as a source, and how pages and documents write it."""
    return day(n), offer.day(day(n))


M = "Kennwort-%s"           # a word that appears nowhere else
# what it is, table, field, outputs that have to show it. A number or date has its own value and the way each output writes it.
SOURCES = [
    ("Projektname", "projekt", "name", (PAGE, OFFER, PLAN, CONTROL, INVOICE, SHEET)),
    ("Name des Kunden", "organisation", "name", (PAGE, OFFER, PLAN, CONTROL, SHEET)),
    ("Name einer Person", "person", "name", (PAGE, OFFER, PLAN, SHEET)),
    ("Rolle im Projekt", "beteiligt", "rolle", (PAGE, OFFER, PLAN)),
    ("Ausgangslage", "project_plan", "background", (PAGE, OFFER, PLAN)),
    ("Ziel des Projekts", "project_plan", "objective", (PAGE, OFFER, PLAN, REPORT)),
    ("Nicht enthalten", "project_plan", "out_of_scope", (PAGE, OFFER, PLAN)),
    ("Beitrag des Kunden", "project_plan", "client_input", (PAGE, OFFER, PLAN)),
    ("Annahmen", "project_plan", "assumptions", (PAGE, OFFER, PLAN)),
    ("Erläuterung zum Projektbudget", "project_plan", "client_budget_note", (PAGE, PLAN, REPORT)),
    ("Arbeitspaket", "work_package", "name", (PAGE, OFFER, PLAN, REPORT, SHEET, INVOICE)),
    ("Beschreibung des Pakets", "work_package", "description", (PAGE, OFFER, PLAN)),
    ("Ergebnis des Pakets", "work_package", "result", (PAGE, OFFER, PLAN, REPORT)),
    ("Fertig, wenn", "work_package", "done_when", (PAGE, OFFER, PLAN)),
    ("Beitrag des Kunden zum Paket", "work_package", "client_input", (PAGE, OFFER, PLAN, REPORT)),
    ("Nicht im Paket enthalten", "work_package", "out_of_scope", (PAGE, OFFER, PLAN)),
    ("Personentage", "work_package", "planned_days", {None: 7.25, PAGE: "7.25", OFFER: "7,25", PLAN: "7,25"}),
    ("Beginn des Pakets", "work_package", "starts_on", {None: d(3)[0], PAGE: d(3)[0], OFFER: d(3)[1], PLAN: d(3)[1]}),
    ("Ende des Pakets", "work_package", "ends_on", {None: d(33)[0], PAGE: d(33)[0], OFFER: d(33)[1], PLAN: d(33)[1]}),
    ("Meilenstein", "milestone", "name", (PAGE, OFFER, PLAN, REPORT)),
    ("Termin des Meilensteins", "milestone", "due_on", {None: d(44)[0], PAGE: d(44)[0], OFFER: d(44)[1], PLAN: d(44)[1], REPORT: d(44)[1]}),
    ("Strang", "strand", "name", (PAGE, PLAN)),
    ("Ziel mit Messgröße", "goal", "text", (PAGE, PLAN, REPORT)),
    ("Messgröße", "indicator", "name", (PAGE, PLAN, REPORT)),
    ("Messwert", "measurement", "value", {None: 87.25, PAGE: "87.25", PLAN: "87,25", REPORT: "87,25"}),
    ("Logbuch", "log_entry", "text", (PAGE, PLAN, REPORT)),
    ("Auswertung", "evaluation", "goal_answer", (PAGE, PLAN, REPORT)),
    ("Kriterium", "criterion", "text", (PAGE,)),
    ("Was jetzt gilt", "valid_fact", "text", (PAGE, PLAN)),
    ("Stand", "current_state", "text", (PAGE,)),
    ("Bezeichnung des Auftrags", "contract", "name", (PAGE, CONTROL)),
    ("Auftragsnummer", "contract", "order_number", (PAGE, INVOICE, SHEET)),
    ("Förderkennzeichen", "contract", "funding_code", (PAGE,)),
    ("Rechnungsempfänger", "contract", "bill_name", (PAGE, INVOICE)),
    ("Straße des Rechnungsempfängers", "contract", "bill_street", (PAGE, INVOICE)),
    ("Leitweg-ID", "contract", "buyer_reference", (PAGE, INVOICE)),
    ("Vergabenummer", "contract", "tender_number", (PAGE,)),
    ("Umsatzsteuer", "contract", "vat_percent", {None: 7, OFFER: "Umsatzsteuer 7 %"}),
    ("Ende des Vertrags", "contract", "ends_on", {None: d(47)[0], PAGE: d(47)[0], CONTROL: d(47)[0]}),
    ("Frist", "contract_deadline", "name", (PAGE, CONTROL)),
    ("Tagessatz", "rate", "cents", {None: 81700, PAGE: "81700", OFFER: "817,00"}),
    ("Tätigkeit einer Buchung", "time_entry", "activity", (PAGE, SHEET)),
    ("Zeit einer Buchung", "time_entry", "minutes", {None: 435, PAGE: "435", SHEET: "7:15"}),
    ("Nachweis", "evidence", "name", (PAGE, CONTROL)),
    ("Hinweis auf der Rechnung", "invoice", "note", (PAGE, INVOICE)),
]
# Columns that are no source of a value of their own, with the reason
LINKS = "id projekt_id package_id contract_id milestone_id strand_id goal_id indicator_id person_id termin_id rate_id parent_id invoice_id invoice_line_id change_id baseline_id organisation_id responsible_id approved_by_id accepted_by_id " \
        "collected_by owner_id decided_by_id recipient_id contact_id client_id cancels_id".split()
TECH = "created changed deleted position board_position".split()
OWN = {     # shown on the project page only, or chosen from a list: one field, checked by the click tests of the pages
    "project_plan": "client_budget_cents objective_note", "work_package": "planned_is_estimate remaining_days expenses_cents optional status done_on approved_on kind billing price_cents priority progress_percent waiting waiting_for",
    "milestone": "original_due_on reached_on payment_percent", "goal": "level target_group due_on accepted_on", "indicator": "unit baseline target source rhythm", "measurement": "measured_on source note",
    "log_entry": "number kind recorded_on due_on action priority status probability impact extra_days extra_cents confirmed_on source shown", "strand": "note role status starts_on ends_on",
    "evaluation": "evaluated_on kind effect_answer economy_answer lasting_answer lessons_answer show_lessons period_from period_to",
    "contract": "kind legal_form step ordered_on starts_on cap_cents expenses_cents payment_days minutes_per_day rounding_minutes offer_number offer_date offer_valid_until offer_hide offer_template folder note bill_unit bill_postcode bill_city "
                "bill_email bill_vat_id vat_note tender_kind tender_url tender_note", "rate": "label unit valid_from valid_until fixed_on", "contract_deadline": "due_on due_time done_on note", "criterion": "aufgabe_nr done_on",
    "valid_fact": "kind valid_from ended_on source", "current_state": "stated_on source", "time_entry": "worked_on billable signed_on started_at ended_at", "team_member": "available_days internal_rate_cents level side starts_on ends_on",
    "evidence": "kind issued_on valid_until amount_cents file_path note", "invoice": "number status issued_on due_on paid_on paid_cents period_from period_to file_path xml_path pdf_path sheet_path sent_on kind",
    "invoice_line": "text quantity unit price_cents vat_percent source share_percent own_text", "change_request": "number title reason status sent_on decided_on"}
FROZEN = {  # dated states that never change again
    "document_version": "kind number version issued_on valid_until total_cents content file_path status", "invoice": "snapshot xml", "baseline": "version reason fixed_on", "baseline_package": "name starts_on ends_on days cents optional"}
RETIRED = dict({t: " ".join(c) for t, c in project_schema.RETIRED.items()}, project_plan=" ".join(project_schema.MOVED_ALL))


def _case(entry):
    """The new value, and how each output writes it."""
    what, table, field, where = entry
    if isinstance(where, dict):
        return where[None], {o: t for o, t in where.items() if o}
    word = M % (table[:3] + field).replace("_", "").title() if table != "person" else "Kim Kennwort"
    return word, {o: word for o in where}


def outputs(also_one_field=False):
    found = []
    for entry in SOURCES:
        try:
            _one(entry, also_one_field)
        except Exception as ex:
            found.append(str(ex) if isinstance(ex, AssertionError) else "%s: %r" % (entry[0], ex))
    assert not found, "\n" + "\n".join(found)


def _one(entry, also_one_field):
    what, table, field, _ = entry
    w = World()
    new, want = _case(entry)
    before = w.outputs()
    for o, t in want.items():
        assert isinstance(new, (int, float)) or t not in before[o], "%s: „%s“ steht schon vorher in %s" % (what, t, o)
    w.put(table, field, new)
    after = w.outputs()
    for o, t in want.items():
        assert t in after[o], "%s (%s.%s) kommt in %s nicht an: %s" % (what, table, field, o, t)
    old, k = OLD.get((table, field)), w.w.k
    for o, text in after.items():
        assert not old or old not in text, "%s: der alte Wert „%s“ steht noch in %s" % (what, old, o)
    if also_one_field and isinstance(new, str) and not new[:4].isdigit():
        cells = cells_with(k, new)
        assert cells == ["%s.%s" % (table, field)], "%s steht mehrfach in der Datenbank: %s" % (what, cells)


OLD = {("projekt", "name"): "Datenplattform", ("organisation", "name"): None, ("person", "name"): "Erika Musterfrau", ("work_package", "name"): "Analyse", ("milestone", "name"): "Übergabe", ("strand", "name"): "Aufbau",
       ("goal", "text"): "Alle nutzen dieselben Daten", ("log_entry", "text"): "Beschluss", ("criterion", "text"): "Liste liegt vor", ("valid_fact", "text"): "Es gilt der Plan", ("contract_deadline", "name"): "Abgabe",
       ("time_entry", "activity"): "Termin vorbereitet", ("evidence", "name"): "Haftpflicht", ("contract", "bill_street"): "Rathausplatz 1"}


def cells_with(k, text):
    """All columns of the database that hold this text. Left out: the log (old states for undo), the fingerprints of the exported files and the list of known spellings."""
    out = []
    for (t,) in k.db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite%'").fetchall():
        if t in ("protokoll", "spiegel", "alias"):
            continue
        for c in [r[1] for r in k.db.execute("PRAGMA table_info(%s)" % t)]:
            n = k.db.execute("SELECT count(*) FROM %s WHERE CAST(%s AS TEXT) LIKE ?" % (t, c), ("%" + text + "%",)).fetchone()[0]
            out += ["%s.%s" % (t, c)] * n
    return out


def one_field():
    outputs(also_one_field=True)


def no_reader():
    w = World()
    k, before = w.w.k, w.outputs()
    for table, columns in RETIRED.items():
        for c in columns.split():
            kind = {r[1]: r[2] for r in k.db.execute("PRAGMA table_info(%s)" % table)}[c]
            value = 987.0 if kind in ("REAL", "INTEGER") else {"contract_type": "work", "billing_type": "fixed", "offer_date": day(77), "offer_valid_until": day(78)}.get(c, "Altwert")
            k.db.execute("UPDATE %s SET %s = ?" % (table, c), (value,))
            now = w.outputs()
            for o in now:
                if now[o] != before[o]:
                    i = next(i for i, (a, b) in enumerate(zip(now[o], before[o])) if a != b)
                    raise AssertionError("%s.%s wird noch gelesen in %s: …%s…" % (table, c, o, now[o][max(0, i - 60):i + 60]))


def decided():
    k, known = Case().k, {}
    for _, t, f, _ in SOURCES:
        known.setdefault(t, set()).add(f)
    for more in (OWN, FROZEN, RETIRED):
        for t, f in more.items():
            double = known.setdefault(t, set()) & set(f.split())
            assert not double, "Zweimal eingeordnet: %s %s" % (t, double)
            known[t] |= set(f.split())
    for t in PROJECT_TABLES:
        have = {r[1] for r in k.db.execute("PRAGMA table_info(%s)" % t)}
        new = have - known.get(t, set()) - set(LINKS) - set(TECH)
        assert not new, "Neue Spalte in %s: %s. Ist es eine eigene Angabe? Dann gehört sie mit allen Ausgaben in SOURCES und docs/storage.md." % (t, ", ".join(sorted(new)))
        assert not known.get(t, set()) - have, "Spalte gibt es nicht: %s %s" % (t, known[t] - have)


def documented():
    text = (ROOT / "docs" / "storage.md").read_text(encoding="utf-8")
    missing = [what for what, t, f, _ in SOURCES if "| %s | `%s.%s` |" % (what, t, f) not in text]
    assert not missing, "Fehlt in docs/storage.md: %s" % ", ".join(missing)


def frozen():
    w = World()
    k, p, i = w.w.k, w.w.p, w.id
    v = w.w.view()
    x = P.add_version(k, p, "offer", v["offer"]["number"], offer.snapshot(v, SENDER, 1), v["costs"]["net"])
    P.set_version_status(k, p, x, "accepted")
    said = P.version_content(k, p, x)
    number, o = w.w.issue(i["invoice"])
    w.put("projekt", "name", M % "Neu")
    w.w.k.save("organisation", {"name": M % "Kunde"}, i["organisation"])
    w.put("contract", "bill_name", M % "Empfänger")
    assert P.version_content(k, w.w.view()["project"]["name"], x) == said
    snapshot = P._row(k, "invoice", {"id": i["invoice"]})["snapshot"]
    assert json.loads(snapshot) == o and M % "" not in snapshot
    for sql in ("UPDATE rate SET cents = 1", "UPDATE invoice SET snapshot = ''", "UPDATE invoice_line SET price_cents = 1", "UPDATE baseline_package SET cents = 1"):
        try:
            k.db.execute(sql)
        except Exception as ex:
            assert "frozen" in str(ex), ex
        else:
            raise AssertionError("Ließ sich ändern: " + sql)


CASES = (outputs, one_field, no_reader, decided, documented, frozen)
if __name__ == "__main__":
    bad = 0
    for f in CASES:
        if len(sys.argv) > 1 and f.__name__ not in sys.argv[1:]:
            continue
        try:
            f()
            print("ok      ", f.__name__)
        except Exception:
            bad += 1
            print("FEHLER  ", f.__name__)
            traceback.print_exc()
    print("%d Fälle, %d Fehler" % (len(CASES), bad))
    sys.exit(1 if bad else 0)
