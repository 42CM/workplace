"""Offer and costs of a project (from 2.1.17): calculates, freezes and describes. Nothing here reads or writes the database or a file.

The work packages of the project plan are the only list anybody maintains. Costs, the offer document, the effort during the project and the
timesheet are derived from it. project_plan.py stores the results, word_file.py turns the blocks into a Word file, the window shows the
same blocks as a preview, so preview and file cannot differ.

All amounts are whole cents. The own fee stays internal: checks and report() in project_plan.py never mention an amount of money.
"""
import datetime as dt
import re
from decimal import ROUND_HALF_UP, Decimal

PARTS = ("prices", "schedule", "optional", "team")      # parts of the document that can be hidden (project_plan.offer_hide)
STATUS = {"draft": "Festgehalten", "sent": "Verschickt", "accepted": "Angenommen", "rejected": "Abgelehnt"}
WARN_SHARE = 75                                         # per cent of the agreed effort from which the app gives notice


def _dec(x):
    return Decimal(str(x or 0))


def whole(x):
    """Round to a whole cent, half a cent upwards."""
    return int(_dec(x).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def money(cents):
    s = "{:,.2f}".format(_dec(cents) / 100)
    return s.replace(",", "_").replace(".", ",").replace("_", ".") + " €"


def num(n):
    return "" if n is None else ("%.12g" % round(n, 2)).replace(".", ",")


def typed(x):
    """A number as people type it, for float(): „1.234,5“ means 1234.5 and „1.000“ a thousand, like in the fields for amounts."""
    x = str(x).strip() if not isinstance(x, str) else re.sub(r"\s", "", x)
    return (x.replace(".", "") if re.fullmatch(r"[-+]?[1-9]\d{0,2}(\.\d{3})+(,\d*)?", x) else x).replace(",", ".")


def days(n):
    return "%s %s" % (num(n), "Tag" if n == 1 else "Tage")


def day(iso):
    return "%s.%s.%s" % (iso[8:10], iso[5:7], iso[:4]) if iso else ""


def total(L):
    """Sum of days without the noise of binary fractions."""
    return float(sum((_dec(x) for x in L), Decimal(0)))


# ------------------------------------------------------------------ calculation
def of_main(v):
    """Packages the main contract covers. Packages of a call-off or another contract are calculated there."""
    m = v.get("main") or {}
    return [a for a in v["packages"] if a.get("contract_id") in (None, "", m.get("id"))]


def price(a, rate):
    """What a package costs: its agreed price, otherwise days at the rate plus expenses."""
    return a["price_cents"] if a.get("price_cents") is not None else whole(_dec(a["planned_days"]) * rate) + (a["expenses_cents"] or 0)


def side(v):
    """Extra costs of the whole project: as agreed with the client, before that as calculated."""
    return ((v["accepted"] or {}).get("costs") or v["costs"])["side"] or 0


def costs(v):
    """Calculation from the packages of the plan. Optional packages are listed, but not part of the sum."""
    p, rate = v["plan"], int(v["plan"].get("day_rate_cents") or 0)
    rows = [{"id": a["id"], "number": a["number"], "name": a["name"], "days": a["planned_days"], "fee": whole(_dec(a["planned_days"]) * rate),
             "expenses": a["expenses_cents"] or 0, "optional": bool(a["optional"]), "price": a.get("price_cents"), "sum": price(a, rate)} for a in of_main(v)]
    main, side = [r for r in rows if not r["optional"]], int(p.get("expenses_cents") or 0)
    vat_percent = p.get("vat_percent") if p.get("vat_percent") is not None else 19
    net = sum(r["sum"] for r in main) + side
    vat = whole(_dec(net) * _dec(vat_percent) / 100)
    fixed = p.get("billing_type") == "fixed"
    shares = [m for m in v["milestones"] if m["payment_percent"]] if fixed else []
    pay, given = [], 0
    for i, m in enumerate(shares):
        whole_plan = round(sum(x["payment_percent"] for x in shares), 2) == 100
        part = net - given if whole_plan and i == len(shares) - 1 else whole(_dec(net) * _dec(m["payment_percent"]) / 100)
        given += part
        pay.append({"id": m["id"], "name": m["name"], "due_on": m["due_on"], "percent": m["payment_percent"], "sum": part})
    return {"rate": rate, "rows": rows, "days": total(r["days"] for r in main), "expenses": sum(r["expenses"] for r in main) + side, "side": side, "net": net, "vat_percent": vat_percent,
            "vat": vat, "gross": net + vat, "fixed": fixed, "cap": None if fixed else (p.get("cap_cents") if p.get("cap_cents") is not None else net), "payments": pay,
            "payment_percent": round(sum(m["payment_percent"] for m in shares), 2)}


def effort(v):
    """Agreed, done and still needed days. Agreed is the accepted offer, before that the plan."""
    ok = v.get("accepted") or {}
    agreed = {a["id"]: a for a in ok.get("packages") or []}
    mine = v["packages"] if (v.get("main") or {}).get("kind") == "framework" else of_main(v)       # a framework contract shows all its call-offs
    other = {x for a in v["packages"] if a not in mine for x in [a["id"]] + [c["id"] for c in a["children"]]}
    rows, spent_all = [], [t for t in v["entries"] if t["package_id"] not in other]
    for a in mine:
        if a["optional"] and not a["spent_days"]:
            continue
        ready = a["status"] in ("done", "approved")
        planned = a["planned_days"] or 0
        base = agreed[a["id"]]["days"] or 0 if a["id"] in agreed else 0 if ok else planned
        left = 0 if ready else a["remaining_days"] if a["remaining_days"] is not None else max(0, total([planned, -a["spent_days"]]))
        rows.append({"id": a["id"], "number": a["number"], "name": a["name"], "status": a["status"], "agreed": base, "planned": planned, "spent": total([a["spent_days"]]), "left": left,
                     "forecast": total([a["spent_days"], left]), "extra": bool(ok) and a["id"] not in agreed})
    c, rate = ok.get("costs") or v["costs"], (ok.get("costs") or v["costs"])["rate"]
    bill = total(t["days"] for t in spent_all if t["billable"])
    limit = c["days"]
    if not c["fixed"] and rate and c["cap"] is not None:       # a cap below or above the sum of the packages also moves the number of days
        limit = float((_dec(max(0, c["cap"] - c["expenses"])) / rate).quantize(Decimal("0.01")))
    spent, left = total(t["days"] for t in spent_all), total(r["left"] for r in rows)
    return {"rows": rows, "agreed": limit, "spent": spent, "billable": bill, "left": left, "forecast": total([spent, left]), "share": int(100 * _dec(bill) / _dec(limit)) if limit else 0, "rate": rate,
            "earned": sum(t["cents"] if "cents" in t else whole(_dec(t["days"]) * rate) for t in spent_all if t["billable"]), "missing": max(0, total([bill, left, -limit])) if limit else 0, "accepted": bool(ok), "fixed": c["fixed"]}


def difference(content, v):
    """What has changed in the plan since a version was fixed? None when nothing that matters for the scope did. Without amounts of money."""
    old = {a["id"]: a for a in content.get("packages") or [] if not a["optional"]}
    new = {a["id"]: a for a in of_main(v) if not a["optional"]}
    more, less = [a["name"] for i, a in new.items() if i not in old], [a["name"] for i, a in old.items() if i not in new]
    delta = total([a["planned_days"] for a in new.values()] + [-(a["days"] or 0) for a in old.values()])
    moved = [a["name"] for i, a in new.items() if i in old and (a["planned_days"] or 0) != (old[i]["days"] or 0)]
    if not (more or less or moved):
        return None
    return {"days": delta, "more": more, "less": less, "changed": moved}


def difference_text(d):
    parts = [("%s mehr" if d["days"] > 0 else "%s weniger") % days(abs(d["days"]))] if d["days"] else []
    parts += ["neu: " + ", ".join("„%s“" % n for n in d["more"][:3])] if d["more"] else []
    parts += ["entfallen: " + ", ".join("„%s“" % n for n in d["less"][:3])] if d["less"] else []
    return ", ".join(parts) or "andere Verteilung der Tage"


def next_number(used, today=None):
    """A-2027-01, A-2027-02 … Numbers in another form are left alone."""
    year = (today or dt.date.today()).year
    have = [int(m.group(1)) for m in (re.fullmatch(r"A-%d-(\d+)" % year, str(n or "").strip()) for n in used) if m]
    return "A-%d-%02d" % (year, max(have or [0]) + 1)


# ------------------------------------------------------------------ the offer as fixed content
def gaps(v):
    """What the client will ask for. [(text, page, id of the field)]"""
    p, out = v["plan"], []
    for f, t in (("background", "Ausgangslage"), ("objective", "Ziel des Projekts"), ("client_input", "Beitrag des Kunden"), ("out_of_scope", "Was nicht dazugehört")):
        if not p.get(f):
            out.append([t, "order", "f-plan-" + f])
    if not p.get("day_rate_cents"):
        out.append(["Tagessatz", "costs", "f-plan-day_rate_cents"])
    if not p.get("offer_valid_until") and not VALID_DAYS:
        out.append(["Gültig bis", "tender", "f-plan-offer_valid_until"])
    elif p.get("offer_valid_until") and p["offer_valid_until"] < (p.get("offer_date") or dt.date.today().isoformat()):
        out.append(["„Gültig bis“ liegt vor dem Angebotsdatum", "tender", "f-plan-offer_valid_until"])
    for f, t in (("planned_days", "Personentage"), ("result", "Ergebnis"), ("done_when", "„Fertig, wenn“")):
        L = [a for a in v["packages"] if not a[f]]
        if L:
            out.append(["%s bei %s" % (t, "einem Paket" if len(L) == 1 else "%d Paketen" % len(L)), "packages", "f-%s-%s" % (L[0]["id"], f)])
    c = v["costs"]
    if c["fixed"] and c["payments"] and c["payment_percent"] != 100:
        out.append(["Zahlungen ergeben %s %%" % num(c["payment_percent"]), "costs", "payments"])
    return out


VALID_DAYS = 0              # how long a new offer counts when the project says nothing, from Einstellungen › Controlling (controlling.apply)


def valid_until(day):
    return (dt.date.fromisoformat(day) + dt.timedelta(days=VALID_DAYS)).isoformat() if VALID_DAYS else ""


def snapshot(v, sender, version, today=None):
    """Everything the document says, copied out of the plan. Later changes to the plan do not reach it."""
    p, who = v["plan"], {}
    for a in v["packages"]:
        for n in [a["responsible"]] + a["members"]:
            if n:
                who.setdefault(n, next((x["role"] or x["position"] or "" for x in v["people"] if x["name"] == n), ""))
    keep = ("id", "number", "name", "description", "result", "done_when", "client_input", "out_of_scope", "starts_on", "ends_on")
    price = {r["id"]: r for r in v["costs"]["rows"]}
    return {"number": p.get("offer_number") or v["offer"]["number"], "version": version, "date": p.get("offer_date") or (today or dt.date.today()).isoformat(), "valid_until": p.get("offer_valid_until") or valid_until(p.get("offer_date") or (today or dt.date.today()).isoformat()),
            "sender": sender, "client": v["project"]["kunde"], "contact": p.get("contact") or "", "project": v["project"]["name"], "hide": [x for x in str(p.get("offer_hide") or "").split(",") if x in PARTS],
            "contract_type": p.get("contract_type") or "service", "billing_type": p.get("billing_type") or "effort", "team": [{"name": n, "role": r} for n, r in who.items()],
            "packages": [dict({f: a[f] for f in keep}, optional=bool(a["optional"]), days=a["planned_days"], sum=price[a["id"]]["sum"]) for a in of_main(v)],
            "milestones": [{"id": m["id"], "name": m["name"], "due_on": m["due_on"], "percent": m["payment_percent"]} for m in v["milestones"]], "costs": v["costs"]} | \
        {f: p.get(f) or "" for f in ("background", "objective", "out_of_scope", "client_input", "assumptions")}


def blocks(o):
    """The offer as a list of simple blocks: ["title"|"h1"|"h2"|"p"|"small"|"gap", text], ["facts", [[label, text]]], ["two", left lines, right lines],
    ["table", head, rows, number of closing lines, columns with numbers], ["sign", left, right]. "gap" marks what is still missing."""
    c, B, work = o["costs"], [], o["contract_type"] == "work"
    main, extra = [a for a in o["packages"] if not a["optional"]], [a for a in o["packages"] if a["optional"]]
    show = lambda part: part not in o["hide"]
    need = lambda t, missing: ["p", t] if t else ["gap", missing]
    B += [["two", [x for x in (o["client"], o["contact"]) if x], [x for x in (o["sender"].get("name"), o["sender"].get("company")) if x] +
           ["Angebot %s, Version %d" % (o["number"], o["version"]), day(o["date"])]], ["title", "Angebot"], ["subtitle", o["project"]]]
    B += [["h1", "Ausgangslage und Ziel"], need(o["background"], "Ausgangslage fehlt noch."), need(o["objective"], "Ziel des Projekts fehlt noch.")]

    def package(a):
        yield ["h2", "%d. %s" % (a["number"], a["name"])]
        if a["description"]:
            yield ["p", a["description"]]
        time_ = " bis ".join(day(x) for x in (a["starts_on"], a["ends_on"]) if x)
        facts = [["Ergebnis", a["result"]], ["Fertig, wenn", a["done_when"]], ["Beitrag des Auftraggebers", a["client_input"]], ["Nicht enthalten", a["out_of_scope"]], ["Zeitraum", time_ if show("schedule") else ""]]
        if any(t for _, t in facts):
            yield ["facts", [x for x in facts if x[1]]]
    B.append(["h1", "Leistungen"])
    if not main:
        B.append(["gap", "Es gibt noch keine Arbeitspakete."])
    for a in main:
        B += package(a)
    if extra and show("optional"):
        B += [["h1", "Optionale Leistungen"], ["p", "Diese Leistungen sind nicht Teil des Gesamtpreises und können zusätzlich beauftragt werden."]]
        for a in extra:
            B += package(a)
    if o["milestones"] and show("schedule"):
        B += [["h1", "Zeitplan"], ["table", ["Meilenstein", "Termin"], [[m["name"], day(m["due_on"]) or "nach Absprache"] for m in o["milestones"]], 0, [1]]]
    B.append(["h1", "Aufwand und Preis"])
    prices = show("prices")
    rows = [["%d. %s" % (a["number"], a["name"]), num(a["days"])] + ([money(a["sum"])] if prices else []) for a in main]
    if c["side"]:
        rows.append(["Nebenkosten", ""] + ([money(c["side"])] if prices else []))
    if not prices:
        rows = [[r[0], r[1], ""] for r in rows]
    foot = [["Summe netto", num(c["days"]), money(c["net"])], ["Umsatzsteuer %s %%" % num(c["vat_percent"]), "", money(c["vat"])] if c["vat"] else None, ["Gesamt", "", money(c["gross"])] if c["vat"] else None]
    foot = [x for x in foot if x]
    B.append(["table", ["Leistung", "Personentage", "Betrag"], rows + foot, len(foot), [1, 2]])
    if not c["vat"]:
        B.append(["small", "Umsatzsteuer wird nicht berechnet."])
    if extra and show("optional"):
        B.append(["table", ["Optionale Leistung, netto", "Personentage", "Betrag"], [["%d. %s" % (a["number"], a["name"]), num(a["days"]), money(a["sum"])] for a in extra], 0, [1, 2]])
    if c["fixed"]:
        B.append(["p", "Der angegebene Preis ist ein Festpreis."])
        if c["payments"]:
            B.append(["table", ["Zahlung mit dem Meilenstein", "Anteil", "Betrag netto"], [[m["name"], num(m["percent"]) + " %", money(m["sum"])] for m in c["payments"]], 0, [1, 2]])
        else:
            B.append(["p", "Die Rechnung wird nach Abschluss der Leistungen gestellt."])
    elif c["rate"]:
        B.append(["p", "Der Tagessatz beträgt %s netto. Abgerechnet werden die geleisteten Tage mit Leistungsnachweis. Die Obergrenze beträgt %s netto. Sie wird nur nach vorheriger Vereinbarung überschritten." % (money(c["rate"]), money(c["cap"]))])
    else:
        B.append(["gap", "Tagessatz fehlt noch."])
    B += [["h1", "Rahmenbedingungen"], ["facts", [x for x in (
        ["Beitrag des Auftraggebers", o["client_input"]], ["Nicht enthalten", o["out_of_scope"]], ["Annahmen", o["assumptions"]],
        ["Team", ", ".join(x["name"] + (" (%s)" % x["role"] if x["role"] else "") for x in o["team"]) if show("team") else ""],
        ["Abnahme" if work else "Freigabe", "Die Ergebnisse werden je Arbeitspaket zur %s vorgelegt. Maßstab ist die Angabe unter „Fertig, wenn“." % ("Abnahme" if work else "Freigabe")],
        ["Änderungen", "Änderungen am Umfang werden vor Beginn der Arbeiten schriftlich vereinbart."]) if x[1]]]]
    B.append(["p", "Dieses Angebot gilt bis zum %s." % day(o["valid_until"])] if o["valid_until"] else ["gap", "Bis wann das Angebot gilt, fehlt noch."])
    B.append(["sign", "Ort, Datum, Auftragnehmer", "Ort, Datum, Auftraggeber"])
    return B


def timesheet(v, first, last, sender):
    """Days worked in a period, for the client. Without entries marked as not billable, without prices."""
    L = sorted((t for t in v["entries"] if t["billable"] and first <= t["worked_on"] <= last), key=lambda t: (t["worked_on"], t["created"] or ""))
    head = [x for x in (v["project"]["kunde"], v["plan"].get("contact")) if x]
    B = [["two", head, [x for x in (sender.get("name"), sender.get("company")) if x] + ["%s bis %s" % (day(first), day(last))]], ["title", "Leistungsnachweis"], ["subtitle", v["project"]["name"]]]
    if v["plan"].get("order_number"):
        B.append(["p", "Auftragsnummer: " + v["plan"]["order_number"]])
    rows = [[day(t["worked_on"]), t["package"] + (": " + t["activity"] if t["activity"] else ""), t["person"] or "", num(t["days"]), "%d:%02d Std." % divmod(t["minutes"], 60)] for t in L]
    B += [["table", ["Datum", "Leistung", "Person", "Tage", "Zeit"], rows + [["Summe", "", "", num(total(t["days"] for t in L)), "%d:%02d Std." % divmod(sum(t["minutes"] for t in L), 60)]], 1, [3, 4]], ["sign", "Ort, Datum, Auftragnehmer", "Ort, Datum, Auftraggeber"]]
    return B, len(L)


def plain(B):
    """The blocks as text for the AI."""
    out = []
    for b in B:
        k = b[0]
        if k in ("title", "h1", "h2"):
            out += ["", "%s %s" % ({"title": "#", "h1": "##", "h2": "###"}[k], b[1])]
        elif k == "gap":
            out.append("[offen: %s]" % b[1])
        elif k == "facts":
            out += ["- %s: %s" % (a, re.sub(r"\s*\n\s*", " ", t)) for a, t in b[1]]
        elif k == "two":
            out += ["Auftraggeber: " + ", ".join(b[1]), "Auftragnehmer: " + ", ".join(b[2])]
        elif k == "table":
            out += ["| " + " | ".join(re.sub(r"\s*\n\s*", " ", str(x)).replace("|", "/") for x in r) + " |" for r in [b[1], ["---"] * len(b[1])] + b[2]]
        elif k != "sign":
            out.append(b[1])
    return "\n".join(out).strip()
