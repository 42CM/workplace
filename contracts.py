"""Contracts of the projects (from 2.2.0): what is agreed with the client, on which step it stands and which deadlines apply.

A contract belongs to one project. The first contract without a parent is the main contract: it holds the values the pages "Angebot"
and "Vertrag" show (number of the offer, rate, cap …). Until 2.1.20 these stood in project_plan, which is no longer read for them.
Amounts leave this module only through view() and overview(), which the pages for the own use show.
"""
import copy
import datetime as dt

import offer
import project_schema as schema

PAGE_NAMES = ("Aufträge", "Auftrag")         # name in the menu and name of the tab in a project. Used everywhere from here, see /contract-name.js in server.py
PAGE_NAMES_EN = ("Contracts", "Contract")
KINDS = {"fixed": "Festpreis", "packages": "Nach Paketen", "time": "Nach Aufwand", "framework": "Rahmenvertrag"}
STEPS = {"tender": "Vergabe", "offer": "Angebot", "order": "Beauftragung", "delivery": "Leistung", "acceptance": "Abnahme", "invoice": "Rechnung", "closed": "Abschluss"}
BY_FIXED_PRICE = ("fixed", "packages")


def _rows(k, sql, *args):
    return [dict(r) for r in k.db.execute(sql, args)]


def _today():
    return dt.date.today().isoformat()


def main(k, pid):
    """The main contract of a project, or None."""
    return next(iter(_rows(k, "SELECT * FROM contract WHERE projekt_id = ? AND deleted IS NULL AND parent_id IS NULL ORDER BY position, created, id LIMIT 1", pid)), None)


def ensure(k, e, pid):
    """The main contract, created when somebody enters the first value for it."""
    c = main(k, pid)
    if c:
        return c
    phase = k.get("projekt", pid)["phase"]
    e.put("contract", {"id": schema.new_id("con")}, {"projekt_id": pid, "position": 1, "name": schema.MAIN_CONTRACT, "step": schema.STEP_OF_PHASE.get(phase, "offer")})
    return main(k, pid)


def of_package(k, package):
    """The contract a package or category belongs to: its own, that of the package above, otherwise the main contract."""
    r = next(iter(_rows(k, "SELECT a.projekt_id, coalesce(a.contract_id, p.contract_id) AS c FROM work_package a LEFT JOIN work_package p ON p.id = a.parent_id WHERE a.id = ?", package)), None)
    return None if not r else next(iter(_rows(k, "SELECT * FROM contract WHERE id = ? AND deleted IS NULL", r["c"])), None) if r["c"] else main(k, r["projekt_id"])


def rates_of(k, contract):
    """Rates of a contract. A call-off without own rates uses those of its framework contract."""
    c = next(iter(_rows(k, "SELECT id, parent_id FROM contract WHERE id = ?", contract)), None)
    L = _rows(k, "SELECT * FROM rate WHERE contract_id = ? AND deleted IS NULL ORDER BY created, rowid", contract)
    return L if L or not c or not c["parent_id"] else rates_of(k, c["parent_id"])


def pick_rate(rates, person=None, on=None, rate_id=None):
    """The rate that counts for a person on a day: the chosen one, then the one for this person, then the general one. Of several the
    one that began last. A chosen rate also stands for its later versions with the same name, so a rise in between is found."""
    on = on or _today()
    valid = [r for r in rates if (r["valid_from"] or "") <= on <= (r["valid_until"] or "9")]
    last = lambda L: max(L, key=lambda r: r["valid_from"] or "") if L else None
    chosen = next((r for r in rates if r["id"] == rate_id), None)
    if chosen:
        same = [r for r in valid if (r["label"], r["unit"], r["person_id"]) == (chosen["label"], chosen["unit"], chosen["person_id"])]
        return last(same) or chosen
    own = [r for r in valid if r["person_id"] and r["person_id"] == person]
    if own:
        return last(own)
    general = [r for r in valid if not r["person_id"]]
    name = "" if any(not r["label"] for r in general) else general[0]["label"] if general else ""
    return last([r for r in general if r["label"] == name])


def day_rate(k, contract, on=None):
    """The rate per day that counts for everybody on a day. The offer calculates with it."""
    return pick_rate([r for r in rates_of(k, contract) if r["unit"] == "day" and not r["person_id"]], None, on)


def day_cents(k, c):
    """What a day costs in the calculation. With a rate per hour only, a day costs its hours."""
    r = day_rate(k, c["id"])
    if r:
        return r["cents"]
    r = pick_rate([r for r in rates_of(k, c["id"]) if not r["person_id"]])
    return offer.whole(offer._dec(r["cents"]) * c["minutes_per_day"] / 60) if r else 0


def overlay(k, pid, plan):
    """The plan of a project with the values of its main contract under the names the offer uses."""
    c, out = main(k, pid), dict(plan or {})
    if plan is None and not c:
        return {}
    for f, col in schema.MOVED.items():
        out[f] = c[col] if c else schema.EMPTY.get(f, 0 if f == "expenses_cents" else None if f in ("cap_cents", "offer_date", "offer_valid_until") else "")
    out["billing_type"] = "fixed" if c and c["kind"] in BY_FIXED_PRICE else "effort"
    out["day_rate_cents"] = day_cents(k, c) if c else 0
    return out


def put_plan_fields(k, e, pid, values):
    """Values that came in under the names of the plan go into the main contract. Returns what stays in the plan."""
    rest = {f: v for f, v in values.items() if f not in schema.MOVED_ALL}
    mine = {f: v for f, v in values.items() if f in schema.MOVED_ALL}
    now = overlay(k, pid, {})
    if not mine or (not main(k, pid) and all((v or None) == (now.get(f, schema.EMPTY.get(f)) or None) or v == schema.EMPTY.get(f) for f, v in mine.items())):
        return rest                 # nothing to keep: no contract out of empty fields
    c = ensure(k, e, pid)
    new = {schema.MOVED[f]: v for f, v in mine.items() if f in schema.MOVED}
    if "billing_type" in mine:
        fixed = mine["billing_type"] == "fixed"
        if fixed != (c["kind"] in BY_FIXED_PRICE):
            new["kind"] = "fixed" if fixed else "time"
    if new:
        e.put("contract", {"id": c["id"]}, new)
    if "day_rate_cents" in mine:
        r, cents = day_rate(k, c["id"]), mine["day_rate_cents"] or 0
        if r:
            e.put("rate", {"id": r["id"]}, {"cents": cents})
        elif cents:
            e.put("rate", {"id": schema.new_id("rat")}, {"contract_id": c["id"], "unit": "day", "cents": cents})
    return rest


def minutes_per_day(k, package):
    """How long a day is, for the contract a package belongs to."""
    return (of_package(k, package) or {}).get("minutes_per_day") or schema.MINUTES_PER_DAY


def set_step(k, e, pid, step, only_forward=True):
    """The step follows from what happened (offer sent, accepted …) and never goes back on its own."""
    c, order = main(k, pid), list(STEPS)
    if c and (not only_forward or order.index(step) > order.index(c["step"])):
        e.put("contract", {"id": c["id"]}, {"step": step})


def view(k, v):
    """All contracts of a project for its pages. v: project_plan.view, for the sums of the main contract."""
    pid, name = v["project"]["id"], lambda x: k.name_of("person", x)
    out, first = [], main(k, pid)
    for c in _rows(k, "SELECT * FROM contract WHERE projekt_id = ? AND deleted IS NULL ORDER BY parent_id IS NOT NULL, position, created, id", pid):
        c["main"] = bool(first) and c["id"] == first["id"]
        c["contact"] = name(c["contact_id"]) or (v["plan"].get("contact") or "" if c["main"] else "")
        c["client"] = k.name_of("organisation", c["client_id"]) or v["project"]["kunde"]
        c["rates"] = [dict(r, person=name(r["person_id"])) for r in _rows(k, "SELECT * FROM rate WHERE contract_id = ? AND deleted IS NULL ORDER BY person_id IS NOT NULL, valid_from, created", c["id"])]
        c["day_cents"] = day_cents(k, c)
        c["deadlines"] = _rows(k, "SELECT * FROM contract_deadline WHERE contract_id = ? AND deleted IS NULL ORDER BY done_on IS NOT NULL, due_on, due_time", c["id"])
        c["baselines"] = [dict(b, days=offer.total(p["days"] for p in b["packages"] if not p["optional"]), net_cents=sum(p["cents"] or 0 for p in b["packages"] if not p["optional"])) for b in baselines(k, c["id"])]
        c["net_cents"] = net(v) if c["main"] else c["cap_cents"]
        out.append(c)
    return out


def net(v):
    """Agreed amount of the main contract: the accepted offer with all accepted changes, before that the calculation of the plan. None when nothing is calculated yet."""
    c = (v.get("accepted") or {}).get("costs") or v["costs"]
    return c["net"] or None


# ------------------------------------------------------------------ the agreed plan (baseline)
def baselines(k, contract):
    L = _rows(k, "SELECT * FROM baseline WHERE contract_id = ? ORDER BY version", contract)
    for b in L:
        b["packages"] = _rows(k, "SELECT * FROM baseline_package WHERE baseline_id = ? ORDER BY rowid", b["id"])
    return L


def fix_baseline(k, e, contract, reason, packages, change=None):
    """Keep the agreed plan as it is now. packages: [{"id", "name", "starts_on", "ends_on", "days", "sum", "optional"}]. Never changed later, a change adds the next version."""
    n = (k.db.execute("SELECT max(version) FROM baseline WHERE contract_id = ?", (contract,)).fetchone()[0] or 0) + 1
    rid = schema.new_id("bas")
    e.put("baseline", {"id": rid}, {"contract_id": contract, "version": n, "reason": reason[:300], "fixed_on": _today(), "change_id": change, "created": dt.datetime.now().isoformat(timespec="seconds")})
    for a in packages:
        if k.db.execute("SELECT 1 FROM work_package WHERE id = ?", (a["id"],)).fetchone():
            e.put("baseline_package", {"baseline_id": rid, "package_id": a["id"]}, {"name": a["name"], "starts_on": a["starts_on"] or None, "ends_on": a["ends_on"] or None, "days": a["days"], "cents": a["sum"], "optional": int(bool(a["optional"]))})
    return rid


def agreed(k, v, accepted):
    """What counts as agreed: the accepted offer, from the first accepted change on the latest baseline. The shape stays the one of the offer."""
    c = main(k, v["project"]["id"])
    b = (baselines(k, c["id"]) or [None])[-1] if c else None
    if not b or not b["change_id"]:
        return accepted
    out = copy.deepcopy(accepted) if accepted else {"costs": copy.deepcopy(v["costs"]), "packages": []}
    old, costs = {a["id"]: a for a in out["packages"]}, out["costs"]
    out["packages"] = [dict(old.get(p["package_id"]) or {}, id=p["package_id"], name=p["name"], starts_on=p["starts_on"], ends_on=p["ends_on"], days=p["days"], sum=p["cents"] or 0, optional=bool(p["optional"])) for p in b["packages"]]
    L = [a for a in out["packages"] if not a["optional"]]
    costs["net"] = sum(a["sum"] for a in L) + (costs.get("side") or 0)
    costs["days"] = offer.total(a["days"] for a in L)
    costs["vat"] = offer.whole(offer._dec(costs["net"]) * offer._dec(costs["vat_percent"]) / 100)
    costs["gross"] = costs["net"] + costs["vat"]
    if not costs["fixed"]:
        costs["cap"] = c["cap_cents"] if c["cap_cents"] is not None else costs["net"]
    return out


def overview(k, plan_view, today=None):
    """All contracts of all projects for the page in the menu, with figures, offers and what comes next.
    plan_view: project_plan.view, handed in because that module uses this one."""
    today = today or _today()
    contracts, offers, coming = [], [], []
    for r in _rows(k, "SELECT p.id, p.nr FROM projekt p WHERE p.geloescht IS NULL AND (p.id IN (SELECT projekt_id FROM contract WHERE deleted IS NULL) "
                      "OR p.id IN (SELECT projekt_id FROM document_version WHERE kind = 'offer' AND deleted IS NULL)) ORDER BY p.name COLLATE NOCASE"):
        v = plan_view(k, r["id"])
        p = {"project": v["project"]["name"], "project_nr": v["project"]["nr"]}
        for c in v["contracts"]:
            due = next((d for d in c["deadlines"] if not d["done_on"]), None)
            contracts.append(dict(p, **{f: c[f] for f in ("id", "name", "main", "parent_id", "kind", "step", "client", "contact", "starts_on", "ends_on", "net_cents", "order_number")},
                                  next={"name": due["name"], "due_on": due["due_on"]} if due else None, effort=v["effort"]["share"] if c["main"] else None))
            for d in c["deadlines"]:
                if not d["done_on"]:
                    coming.append(dict(p, kind="deadline", id=d["id"], text=d["name"], due_on=d["due_on"], late=d["due_on"] < today))
            if c["ends_on"] and c["step"] != "closed":
                coming.append(dict(p, kind="end", id=c["id"], text=c["name"], due_on=c["ends_on"], late=c["ends_on"] < today))
        latest = {}
        for x in v["versions"]:
            if x["kind"] != "offer":
                continue
            top = latest.setdefault(x["number"], x["version"])
            offers.append(dict(p, client=v["project"]["kunde"], newest=x["version"] == top, **{f: x[f] for f in ("id", "number", "version", "status", "issued_on", "valid_until", "total_cents", "file_path")}))
            if x["status"] == "sent" and x["valid_until"] and x["version"] == top:
                coming.append(dict(p, kind="offer", id=x["id"], text="%s, Fassung %d" % (x["number"], x["version"]), due_on=x["valid_until"], late=x["valid_until"] < today))
    now = [x for x in offers if x["newest"]]
    active = [c for c in contracts if c["step"] in ("order", "delivery", "acceptance", "invoice") and not c["parent_id"]]
    total = lambda L, f: sum(x[f] or 0 for x in L)
    return {"contracts": contracts, "offers": offers, "coming": sorted(coming, key=lambda x: x["due_on"])[:40], "today": today,
            "figures": {"active": len(active), "active_cents": total(active, "net_cents"), "sent": sum(x["status"] == "sent" for x in now), "sent_cents": total([x for x in now if x["status"] == "sent"], "total_cents"),
                        "late": sum(x["late"] for x in coming)}}


def markdown(v):
    """Lines for the exported plan. Internal: the file stays in the folder of the project and says so."""
    L = []
    for c in v["contracts"]:
        facts = ["Art: " + KINDS[c["kind"]], "Stand: " + STEPS[c["step"]], c["order_number"] and "Auftragsnummer: " + c["order_number"], c["net_cents"] and "Summe netto: " + offer.money(c["net_cents"]),
                 (c["starts_on"] or c["ends_on"]) and "Laufzeit: " + " bis ".join(offer.day(x) for x in (c["starts_on"], c["ends_on"]) if x)]
        L.append("- %s: %s" % (c["name"], ", ".join(x for x in facts if x)))
        L += ["  - Frist %s: %s%s" % (offer.day(d["due_on"]), d["name"], ", erledigt" if d["done_on"] else "") for d in c["deadlines"]]
    return L
