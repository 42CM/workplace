"""Contracts of the projects (from 2.2.0): what is agreed with the client, on which step it stands and which deadlines apply.

A contract belongs to one project. The first contract without a parent is the main contract: it holds the values the pages "Angebot"
and "Vertrag" show (number of the offer, rate, cap …). Until 2.1.20 these stood in project_plan, which is no longer read for them.
Amounts leave this module only through view() and overview(), which the pages for the own use show.
"""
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


def day_rate(k, contract, on=None):
    """The rate per day that counts for everybody on a day."""
    on = on or _today()
    L = _rows(k, "SELECT * FROM rate WHERE contract_id = ? AND deleted IS NULL AND person_id IS NULL AND unit = 'day' ORDER BY coalesce(valid_from, '') DESC, created, id", contract)
    return next((r for r in L if (r["valid_from"] or "") <= on <= (r["valid_until"] or "9")), None)


def overlay(k, pid, plan):
    """The plan of a project with the values of its main contract under the names the offer uses."""
    c, out = main(k, pid), dict(plan or {})
    if plan is None and not c:
        return {}
    for f, col in schema.MOVED.items():
        out[f] = c[col] if c else schema.EMPTY.get(f, 0 if f == "expenses_cents" else None if f in ("cap_cents", "offer_date", "offer_valid_until") else "")
    r = day_rate(k, c["id"]) if c else None
    out["billing_type"] = "fixed" if c and c["kind"] in BY_FIXED_PRICE else "effort"
    out["day_rate_cents"] = r["cents"] if r else 0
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
    r = _rows(k, "SELECT projekt_id, contract_id FROM work_package WHERE id = ?", package)
    c = next(iter(_rows(k, "SELECT minutes_per_day FROM contract WHERE id = ?", r[0]["contract_id"])), None) if r and r[0]["contract_id"] else main(k, r[0]["projekt_id"]) if r else None
    return (c or {}).get("minutes_per_day") or schema.MINUTES_PER_DAY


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
        c["deadlines"] = _rows(k, "SELECT * FROM contract_deadline WHERE contract_id = ? AND deleted IS NULL ORDER BY done_on IS NOT NULL, due_on, due_time", c["id"])
        c["net_cents"] = net(v) if c["main"] else c["cap_cents"]
        out.append(c)
    return out


def net(v):
    """Agreed amount of the main contract: the accepted offer, before that the calculation of the plan. None when nothing is calculated yet."""
    c = (v.get("accepted") or {}).get("costs") or v["costs"]
    return c["net"] or None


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
