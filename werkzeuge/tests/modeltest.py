"""Random test of the project data (from 2.2.0): thousands of random actions, after each of them the references must still be right.

python werkzeuge/tests/modeltest.py [--runs 6] [--steps 350] [--seed 1]

Works on throwaway databases only. A refusal in plain words is a good answer, any other error is a finding. At the end of a run everything is
taken back step by step, and the database must look as it did before.
"""
import argparse
import datetime as dt
import json
import random
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import board  # noqa: E402
import change_requests  # noqa: E402
import consistency  # noqa: E402
import contracts  # noqa: E402
import evidence  # noqa: E402
import invoices  # noqa: E402
import kern as K  # noqa: E402
import project_plan as P  # noqa: E402
import tasks  # noqa: E402
import time_booking  # noqa: E402

PEOPLE = ("Erika Musterfrau", "Alex Beispiel", "Kim Muster", "Toni Probe")
TABLES = [t for t in P.KEYS if t not in ("project_plan", "aufgabe")] + list(P.PREFIX)
FIELDS = {t: f for t, f in P.TABLES.items() if t not in P.OWN_MODULES}
SENDER = invoices.clean_sender({"name": "Alex Beispiel", "street": "Musterweg 1", "postcode": "12345", "city": "Musterstadt", "tax_number": "12/345", "phone": "030", "email": "alex@example.org", "iban": "DE89370400440532013000"})
OF_PROJECT = ("milestone", "work_package", "goal", "strand", "contract", "log_entry")


def rows(k, sql, *a):
    return [dict(r) for r in k.db.execute(sql, a)]


class World:
    def __init__(self, seed):
        self.r = random.Random(seed)
        self.dir = tempfile.TemporaryDirectory()
        self.k = k = K.Kern(Path(self.dir.name), create=True)
        k.save("organisation", {"name": "Stadt Musterstadt", "art": "kunde", "adresse": "Rathausplatz 1, 12345 Musterstadt", "email": "rechnung@example.org"})
        k.save("organisation", {"name": "Beispiel Partner GmbH", "art": "partner"})
        for i, n in enumerate(PEOPLE):
            k.save("person", {"name": n, "organisation": ("Stadt Musterstadt", "Beispiel Partner GmbH")[i % 2]})
        self.projects = ["Datenplattform", "Bürgerportal"]
        for n in self.projects:
            k.save("projekt", {"name": n, "kunde": "Stadt Musterstadt", "phase": "Beauftragt"})
        self.tasks = []
        for i, n in enumerate(self.projects * 5):
            self.tasks.append(tasks.save(k, {"text": "Aufgabe %d vorbereiten" % i, "pfad": n + ".md", "projekt_id": k.find(n, "projekt")[1]["id"]}))

    def one(self, table, project, but=None):
        pid = P.project_id(self.k, project)
        L = [r["id"] for r in rows(self.k, "SELECT * FROM %s WHERE deleted IS NULL" % table) if P._owner(self.k, table, r) == pid and r["id"] != but and self.visible(table, r)]
        return self.r.choice(L) if L and self.r.random() > 0.05 else ""

    def visible(self, table, r):
        """What hangs on something deleted is shown nowhere, so nobody can click on it."""
        up = [(kind[4:], r[f]) for f, kind in P.TABLES.get(table, {}).items() if kind.startswith("ref:") and f in P.NEEDED.get(table, ())]
        for t, i in up:
            x = P._row(self.k, t, {"id": i})
            if not x or x["deleted"] or not self.visible(t, x):
                return False
        return True

    def day(self):
        return (dt.date.today() + dt.timedelta(days=self.r.randint(-60, 90))).isoformat() if self.r.random() > 0.2 else ""

    def value(self, table, f, kind, project, rid):
        r = self.r
        if kind in ("line", "text"):
            return r.choice(["Betrieb", "betrieb ", "Aufbau", "Konzept 1", "Konzept 2", "", "Prüfung", "Übergabe"])
        if kind == "date":
            return self.day()
        if kind == "bool":
            return r.random() < 0.3
        if kind == "person":
            return r.choice(PEOPLE + ("",))
        if kind == "organisation":
            return r.choice(["Stadt Musterstadt", "Beispiel Partner GmbH", ""])
        if kind == "meeting":
            return ""
        if kind.startswith("choice:"):
            return r.choice(kind[7:].split("|"))
        if kind.startswith("ref:"):
            return self.one(kind[4:], project if r.random() > 0.03 else r.choice(self.projects), rid)
        return {"minutes_per_day": r.choice([480, 480, 450, 5]), "rounding_minutes": r.choice([1, 15, 30, 60, 7]), "minutes": r.choice([15, 30, 60, 90, 0]), "days": r.choice(["0,33", 0.5, 1, 1.25, ""])}.get(f, r.choice([0, 1, 2.5, 40, 100000, ""]))

    def step(self):
        k, r, p = self.k, self.r, self.r.choice(self.projects)
        what = r.choices(["new", "change", "remove", "board", "task", "link", "merge", "order", "undo", "note", "version", "entry", "person", "book", "invoice", "request", "evidence"], [22, 26, 8, 14, 5, 6, 2, 3, 6, 6, 2, 3, 1, 14, 16, 10, 2])[0]
        if what in ("new", "change"):
            t = r.choices(list(FIELDS), [9 if x in ("work_package", "time_entry", "strand") else 3 for x in FIELDS])[0]
            rid = self.one(t, p) if what == "change" and t in P.PREFIX and t != "absence" else None
            must = [f for f in ("name", "text", "package_id", "goal_id", "indicator_id", "contract_id", "due_on", "days") if f in P.TABLES[t]] if not rid else []
            fields = set(must) | {f for f in P.TABLES[t] if r.random() < 0.18}
            d = {f: self.value(t, f, P.TABLES[t][f], p, rid) for f in fields}
            if t == "work_package" and r.random() < 0.3:
                d["after"] = [x for x in [self.one("work_package", p, rid)] if x]
                d["members"] = r.sample(PEOPLE, 2)
            P.save(k, p, t, d, rid or None)
            return "%s %s %s" % (what, t, d)
        if what == "remove":
            t = r.choice([x for x in list(P.PREFIX) + ["team_member"] if x not in ("suggestion", "document_version", "current_state", "absence", "change_item", "invoice_line")])
            rid = self.k.find(r.choice(PEOPLE), "person")[1]["id"] if t == "team_member" else self.one(t, p)
            P.remove(k, p, t, rid)
        elif what == "board":
            kind = r.choice(["packages", "tasks"])
            v = P.view(k, p)["board"][kind]
            cards = [x["id"] for c in v for x in v[c]]
            if not cards:
                return ""
            col, rid = r.choice(board.COLUMNS)[0], r.choice(cards)
            before = r.choice([x["id"] for x in v[col]] + [""])
            P.put_on_board(k, p, kind, rid, col, before)
            now = P.view(k, p)["board"][kind]
            assert rid in [x["id"] for x in now[col]] or (kind == "tasks" and col == "done"), "Karte %s liegt nicht in %s" % (rid, col)
            assert sum(rid == x["id"] for c in now for x in now[c]) <= 1, "Karte doppelt"
        elif what == "task":
            P.set_task(k, p, r.choice(self.tasks), self.one("strand", p), r.choice(["", "low", "high", None]))
        elif what == "link":
            P.link_task(k, p, r.choice(self.tasks), self.one("work_package", p), r.choice(self.tasks) if r.random() < 0.2 else "")
        elif what == "merge":
            P.merge_strands(k, p, self.one("strand", p), self.one("strand", p))
        elif what == "order":
            t = r.choice(["milestone", "work_package", "goal", "strand", "log_entry"])
            L = [x["id"] for x in rows(k, "SELECT id FROM %s WHERE deleted IS NULL" % t)]
            r.shuffle(L)
            P.order(k, p, t, L)
        elif what == "undo":
            L = rows(k, "SELECT nr FROM protokoll WHERE zurueck IS NULL AND typ IN (?, 'aufgabe') ORDER BY nr DESC LIMIT 12", P.LOG_TYPE)
            if L:
                k.undo(r.choice(L)["nr"])
        elif what == "note":                # somebody changes a task on a list, away from the project
            person = k.find(r.choice(PEOPLE), "person")[1]["id"]
            tasks.save(k, r.choice([{"status": r.choice(tasks.STATES)}, {"text": "Aufgabe %d klären" % r.randint(1, 99)}, {"frist": self.day()}, {"geplant": self.day()}, {"people": {r.choice(tasks.ROLES): [person]}},
                                    {"projekt_id": P.project_id(k, r.choice(self.projects))}]), r.choice(self.tasks))
        elif what == "version":
            v = P.view(k, p)
            rid = P.add_version(k, p, "offer", v["offer"]["number"], {"version": v["offer"]["version"], "costs": v["costs"], "packages": [], "fees": []}, v["costs"]["net"])
            P.set_version_status(k, p, rid, r.choice(["draft", "sent", "accepted", "rejected"]))
        elif what == "entry":
            P.assign_entry(k, p, "Gespräch|%d" % r.randint(1, 5), r.choice(["Betrieb", "Neuer Strang", "", None]), r.choice([True, False, None]))
        elif what == "book":
            a = self.one("work_package", p)
            v, _ = time_booking.values(k, a, dict({"worked_on": (dt.date.today() - dt.timedelta(days=r.randint(0, 40))).isoformat(), "person_id": r.choice(PEOPLE), "billable": r.random() < .8, "rate_id": self.one("rate", p) if r.random() < .3 else ""},
                                                  **r.choice([{"minutes": r.choice(["1:20", "0,5", "90 min", "halber Tag"])}, {"start": "22:30", "end": "00:10"}])))
            P.save(k, p, "time_entry", dict(v, package_id=a))
        elif what == "invoice":
            self.invoice(p)
        elif what == "request":
            self.request(p)
        elif what == "evidence":
            L = rows(k, "SELECT id FROM evidence WHERE deleted IS NULL")
            if L and r.random() < .7:
                x = r.choice(L)["id"]
                r.choice([lambda: evidence.remove(k, x), lambda: evidence.use(k, p, x, self.one("contract", p), r.random() < .7), lambda: evidence.save(k, {"valid_until": self.day()}, x)])()
            else:
                evidence.save(k, {"name": "Erklärung", "kind": "declaration", "valid_until": self.day()})
        elif what == "person":              # a contact is deleted or merged: nothing may point into the void silently
            a = k.save("person", {"name": "Doppelt %d" % r.randint(1, 10 ** 6)})
            P.save(k, p, "team_member", {"person_id": a, "role": "Probe"})
            if not rows(k, "SELECT 1 FROM work_package WHERE responsible_id = ?", a):
                P.save(k, p, "work_package", {"name": "Paket von Doppelt", "responsible_id": a})
            k.zusammenfuehren(a, k.find(r.choice(PEOPLE), "person")[1]["id"])
            assert not [1 for t, cols in P.PERSON_COLUMNS.items() for c in cols if rows(k, "SELECT 1 FROM %s WHERE %s = ?" % (t, c), a)], "Verweis auf zusammengeführte Person"
        return what

    def invoice(self, p):
        k, r, pid = self.k, self.r, P.project_id(self.k, p)
        L = rows(k, "SELECT i.* FROM invoice i JOIN contract c ON c.id = i.contract_id WHERE c.projekt_id = ? AND i.deleted IS NULL", pid)
        drafts, out = [x["id"] for x in L if x["status"] == "draft"], [x["id"] for x in L if x["status"] in ("issued", "paid")]
        numbers = {"format": "JJ-NNN", "start": 1}
        do = r.choice(["new", "new", "new", "issue", "issue", "line", "drop", "edit", "pay", "cancel", "sent"])
        if do == "new":
            c = self.one("contract", p)
            row = P._row(k, "contract", {"id": c}) or {"kind": "time"}
            kind, way = r.choice(["single", "interim", "interim", "interim", "final"]), r.choice(invoices.ways(row) + ("all",))
            lines = invoices.propose(k, P.view(k, p), c, way, kind=kind)["lines"]
            invoices.create(k, p, c, way, kind=kind, keys=[x["key"] for x in lines] if r.random() < .5 else None, shares={x["key"]: r.choice([20, 33.33, 50, x["share_max"]]) for x in lines if x["share_max"]})
        elif do in ("issue", "line", "drop", "edit") and drafts:
            x = r.choice(drafts)
            lines = [l["id"] for l in invoices._lines(k, x)]
            {"issue": lambda: (invoices.edit(k, p, x, {"period_from": "2026-01-01", "period_to": "2026-01-31"}), invoices.issue(k, p, x, SENDER, numbers)), "line": lambda: invoices.edit_line(k, p, x, "", {"text": "Pauschale", "quantity": r.choice([1, 2.5, -1]), "price_cents": r.choice([100, 33333])}),
             "drop": lambda: invoices.drop(k, p, x, r.choice(lines + [""])), "edit": lambda: invoices.edit(k, p, x, {"note": "Danke", "period_from": self.day()})}[do]()
        elif do in ("pay", "cancel", "sent") and out:
            x = r.choice(out)
            {"pay": lambda: invoices.pay(k, p, x, "", r.choice([None, 0, 500])), "cancel": lambda: invoices.cancel(k, p, x, "Probe", SENDER, numbers), "sent": lambda: invoices.sent(k, p, x)}[do]()

    def request(self, p):
        k, r, pid = self.k, self.r, P.project_id(self.k, p)
        L = rows(k, "SELECT q.* FROM change_request q JOIN contract c ON c.id = q.contract_id WHERE c.projekt_id = ? AND q.deleted IS NULL", pid)
        if not L or r.random() < .2:
            return change_requests.create(k, p, "Mehr Umfang", self.one("contract", p))
        x = r.choice(L)
        if x["status"] == "accepted":
            return change_requests.withdraw(k, p, x["id"])
        do = r.choice(["change"] * 4 + ["status"] * 3 + ["drop"])
        if do == "change":
            t = r.choice(["work_package", "work_package", "work_package", "milestone", "contract", "team_member"])
            target = r.choice(PEOPLE) if t == "team_member" else "new" if t == "work_package" and r.random() < .3 else self.one(t, p)
            new = target == "new"
            f = {"work_package": [{"planned_days": 3}, {"price_cents": 50000}, {"ends_on": "2027-05-01"}, {"optional": 1}, {"deleted": 1}, {"name": "Umbenannt"}], "milestone": [{"due_on": "2027-04-01"}], "contract": [{"cap_cents": 900000}, {"ends_on": "2027-12-31"}], "team_member": [{"joins": 1}, {"leaves": 1}]}[t]
            change_requests.change(k, p, x["id"], t, target, dict(r.choice(f[:4] if new else f), **({"name": "Neues Paket"} if new else {})))
        elif do == "status":
            change_requests.set_status(k, p, x["id"], r.choice(["sent", "accepted", "accepted", "rejected", "draft"]), "", r.choice(PEOPLE))
        else:
            change_requests.drop(k, p, x["id"])

    def check(self):
        """What must always be true."""
        k = self.k
        bad = rows(k, "PRAGMA foreign_key_check")
        assert not bad, "Verweis ins Leere: %s" % bad
        found = [x["text"] for x in consistency.run(k) if x["art"] in ("verweis", "buchung", "rechnung") and "ohne Satz" not in x["text"]]
        assert not found, "Prüfung findet: %s" % found
        for t in OF_PROJECT:                # a reference never leaves the project
            for f, kind in P.TABLES[t].items():
                if kind.startswith("ref:"):
                    x = kind[4:]
                    b = rows(k, "SELECT a.id FROM %s a JOIN %s b ON b.id = a.%s WHERE a.deleted IS NULL AND a.projekt_id <> b.projekt_id" % (t, x, f))
                    assert not b, "%s.%s zeigt in ein anderes Projekt" % (t, f)
        for a in rows(k, "SELECT w.*, s.name AS s FROM work_package w LEFT JOIN strand s ON s.id = w.strand_id WHERE w.deleted IS NULL"):
            assert a["status"] == "waiting" or not a["waiting_for"], "Paket wartet nicht und nennt doch, worauf: %s" % a["name"]
            assert bool(a["done_on"]) == (a["status"] in ("done", "approved")), "Datum und Status passen nicht: %s" % a["name"]
        for t in rows(k, "SELECT a.*, w.projekt_id AS of_package, w.deleted, s.projekt_id AS of_strand, l.projekt_id AS of_entry, b.package_id AS above FROM aufgabe a LEFT JOIN work_package w ON w.id = a.package_id"
                         " LEFT JOIN strand s ON s.id = a.strand_id LEFT JOIN log_entry l ON l.id = a.log_id LEFT JOIN aufgabe b ON b.nr = a.parent_nr"):
            who = "Aufgabe A-%d" % t["nr"]
            assert t["status"] in tasks.STATES and (bool(t["erledigt"]) == (t["status"] in tasks.CLOSED) or t["status"] == "entfallen"), "%s: Stand und Datum passen nicht: %s" % (who, t)
            assert all(x in (None, t["projekt_id"]) for x in (t["of_package"], t["of_strand"], t["of_entry"])), "%s hängt an einem anderen Projekt: %s" % (who, t)
            assert not (t["package_id"] and t["strand_id"]), "%s hat Paket und eigenen Strang" % who
            assert not t["parent_nr"] or t["above"] == t["package_id"], "%s liegt nicht im Paket der Aufgabe darüber" % who
        for p in self.projects:
            v = P.view(k, p)
            assert len(v["packages"]) == sum(len(x) for x in v["board"]["packages"].values()), "Board und Plan zählen verschieden"
            in_strands = [t["tid"] for s in v["strands"] for t in s["tasks"]] + [t["tid"] for t in v["open_tasks"]]
            on_board = [t["id"] for c in ("open", "active", "waiting") for t in v["board"]["tasks"][c]]
            assert sorted(in_strands) == sorted(on_board), "Offene Aufgaben: Stränge %s, Board %s" % (sorted(in_strands), sorted(on_board))
            spent = sum(r["minutes"] for r in rows(k, "SELECT t.minutes FROM time_entry t JOIN work_package w ON w.id = t.package_id WHERE w.projekt_id = ? AND t.deleted IS NULL", v["project"]["id"]))
            shown = sum(a["spent_days"] for a in v["packages"] + v["categories"])
            assert abs(shown * 480 - spent) < 480 * 0.2 + spent * 0.1, "Aufwand %s Tage, gebucht %s Minuten" % (shown, spent)
            P.markdown(k, v["project"]["id"], "[[%s]]" % p)
            P.short(k, p)
            for c in v["contracts"]:
                for b in c["baselines"]:
                    assert b["version"] == c["baselines"].index(b) + 1, "Lücke in den Versionen des Plans"
            for i in v["invoices"]:
                invoices.show(k, p, i["id"], SENDER, {"format": "JJ-NNN", "start": 1})
        numbers = [x["number"] for x in rows(k, "SELECT number FROM invoice WHERE number <> '' ORDER BY rowid")]
        assert len(numbers) == len(set(numbers)), "Rechnungsnummer doppelt"
        contracts.overview(k, P.view)
        invoices.overview(k)

    def state(self):
        """Everything visible, without days and marks of the bookkeeping."""
        skip, gone = ("changed", "created", "id"), {r["id"] for r in rows(self.k, "SELECT id FROM rate WHERE deleted IS NOT NULL")}

        def seen(t, r):
            # An open booking may still name a rate that was deleted while it was invoiced. contracts.pick_rate only knows existing rates, so this counts like none, and undo leaves it out.
            hide = t == "time_entry" and not r["invoice_line_id"] and r["rate_id"] in gone
            return json.dumps({c: None if hide and c == "rate_id" else v for c, v in r.items() if c not in skip}, sort_keys=True, ensure_ascii=False)
        return {t: sorted(seen(t, r) for r in rows(self.k, "SELECT * FROM " + t) if not r.get("deleted")) for t in TABLES if t not in ("suggestion", "current_state")}


def run(args):
    seed, steps = args
    w, refused, done, last = World(seed), 0, 0, []
    try:
        for i in range(steps):
            try:
                last.append(w.step())
                done += 1
            except (K.KernFehler, ValueError) as x:
                assert "übrigen Daten" not in str(x), str(x)         # the database had to refuse what the rules should have caught
                last.append("abgelehnt: %s" % x)
                refused += 1
            w.check()
        # take everything back that still can be, newest first: nothing may break on the way
        back = 0
        for r in rows(w.k, "SELECT nr FROM protokoll WHERE zurueck IS NULL AND typ = ? AND aktion <> 'zurückgenommen' ORDER BY nr DESC", P.LOG_TYPE):
            try:
                w.k.undo(r["nr"])
                back += 1
            except K.KernFehler:
                pass
        w.check()
        # an undo right after an action leads exactly to the state before
        exact = 0
        for i in range(60):
            top, before = w.k.db.execute("SELECT max(nr) FROM protokoll").fetchone()[0] or 0, w.state()
            try:
                last.append(w.step())
            except (K.KernFehler, ValueError):
                continue
            new = rows(w.k, "SELECT nr, typ, aktion FROM protokoll WHERE nr > ?", top)
            if len(new) == 1 and new[0]["typ"] == P.LOG_TYPE and new[0]["aktion"] not in ("zurückgenommen",) + P.FINAL and not str(last[-1]).startswith("note"):
                w.k.undo(new[0]["nr"])
                now = w.state()
                diff = {t: (set(before[t]) ^ set(now[t])) for t in before if before[t] != now[t]}
                assert not diff, "Zurücknehmen stellt nicht alles her: %s" % str(diff)[:900]
                exact += 1
        return "Lauf %d: %d Schritte, %d abgelehnt, %d zurückgenommen, %d genau verglichen" % (seed, done, refused, back, exact), None
    except Exception as x:
        import traceback
        return "Lauf %d" % seed, "%s: %s\nletzte Schritte: %s\n%s" % (type(x).__name__, x, last[-3:], traceback.format_exc()[-900:])


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--runs", type=int, default=6)
    a.add_argument("--steps", type=int, default=350)
    a.add_argument("--seed", type=int, default=1)
    a = a.parse_args()
    bad = 0
    with ProcessPoolExecutor() as pool:
        for text, error in pool.map(run, [(a.seed + i, a.steps) for i in range(a.runs)]):
            print(text if not error else text + " FEHLER\n" + error)
            bad += bool(error)
    print("Fehler in %d von %d Läufen" % (bad, a.runs) if bad else "Alle %d Läufe ohne Fund" % a.runs)
    sys.exit(1 if bad else 0)
