"""Invoices of a project (from 2.3.0): from what was agreed and done to an issued invoice, its cancellation and its payment.

Rules, most of them also enforced by triggers in the database (project_schema.py):
- A draft can be changed and deleted. It has no number.
- Issuing gives the next number and freezes the whole content (snapshot) and the electronic invoice (xml). Both stay in the database as they
  were sent, whatever happens to contacts, settings or files later. Nothing deletes an issued invoice.
- A mistake is corrected by a cancellation with a number of its own. Bookings, packages and payments are free again afterwards.
- A line from bookings always equals the sum of its bookings. Every booking, package and payment is billed once.
Tax number and bank details come in as "sender" from the settings of this computer and are only stored in issued invoices.
"""
import copy
import datetime as dt
import json
import re

import contracts
import e_invoice
import offer
import project_plan as P
import project_schema as schema
import time_booking

STATUS = {"draft": "Entwurf", "issued": "Gestellt", "paid": "Bezahlt", "cancelled": "Storniert"}
SOURCES = ("time", "packages", "payments")
UNIT = {"hour": ("Std.", "Std."), "day": ("Tag", "Tage"), "piece": ("Stück", "Stück")}
SMALL_BUSINESS = "Gemäß § 19 UStG wird keine Umsatzsteuer berechnet."
PAYMENT_DAYS = 30                                   # without an agreement a payment is late after 30 days (§ 286 BGB)
DEFAULT_FORMAT = "JJJJ-NNN"
SENDER = ("name", "company", "street", "postcode", "city", "tax_number", "vat_id", "phone", "email", "account_holder", "iban", "bic", "bank", "small_business", "footer")
COUNTS = "l.deleted IS NULL AND i.deleted IS NULL AND i.status <> 'cancelled' AND i.cancels_id IS NULL"       # lines of invoices that count, drafts included


# ------------------------------------------------------------------ settings
def iban_ok(s):
    s = re.sub(r"\s", "", str(s or "")).upper()
    return bool(re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", s)) and int("".join(str(int(x, 36)) for x in s[4:] + s[:4])) % 97 == 1


def clean_sender(d):
    """The own details as they come from the settings. Raises ValueError with a text for people."""
    out = {f: re.sub(r"\s+", " ", str(d.get(f) or "")).strip()[:200] for f in SENDER if f != "small_business"}
    out["small_business"] = d.get("small_business") in (True, 1, "1", "true")
    out["iban"], out["bic"], out["vat_id"] = re.sub(r"\s", "", out["iban"]).upper(), re.sub(r"\s", "", out["bic"]).upper(), re.sub(r"\s", "", out["vat_id"]).upper()
    if out["iban"] and not iban_ok(out["iban"]):
        raise ValueError("Die IBAN stimmt nicht. Bitte noch einmal prüfen.")
    if out["vat_id"] and not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{2,12}", out["vat_id"]):
        raise ValueError("Die Umsatzsteuer-ID beginnt mit dem Länderkennzeichen, zum Beispiel DE und neun Ziffern.")
    if out["email"] and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", out["email"]):
        raise ValueError("Die E-Mail-Adresse ist nicht lesbar.")
    return out


def check_format(fmt):
    fmt = str(fmt or "").strip() or DEFAULT_FORMAT
    if len(re.findall(r"N+", fmt)) != 1 or len(fmt) > 30 or not re.fullmatch(r"[A-Za-z0-9ÄÖÜäöü/_.\- ]+", fmt):
        raise ValueError("Das Muster braucht genau eine Gruppe N für die laufende Nummer, zum Beispiel JJJJ-NNN oder RE-JJ-NNNN.")
    return fmt


def number(used, fmt=DEFAULT_FORMAT, start=1, start_year=None, today=None):
    """The next number: one higher than the highest used one of the same pattern, at least the start value. With a year in the pattern the count
    begins again every year, and the start value only counts for the year it was entered in."""
    today = today or dt.date.today()
    fmt = check_format(fmt)
    m = re.search(r"N+", fmt)
    fill = lambda s: s.replace("JJJJ", "%04d" % today.year).replace("JJ", "%02d" % (today.year % 100)).replace("MM", "%02d" % today.month)
    a, b = fill(fmt[:m.start()]), fill(fmt[m.end():])
    have = [int(x.group(1)) for x in (re.fullmatch(re.escape(a) + r"(\d+)" + re.escape(b), str(n)) for n in used) if x]
    first = int(start or 1) if "J" not in fmt or start_year in (None, today.year) else 1
    return "%s%0*d%s" % (a, len(m.group(0)), max(max(have or [0]) + 1, first), b)


def next_number(k, numbering, today=None):
    return number([r[0] for r in k.db.execute("SELECT number FROM invoice WHERE number <> ''")], numbering.get("format"), numbering.get("start"), numbering.get("start_year"), today)


# ------------------------------------------------------------------ what can be billed
def _contract(k, pid, cid):
    c = P._row(k, "contract", {"id": cid}) if cid else contracts.main(k, pid)
    if not c or c["deleted"] or c["projekt_id"] != pid:
        raise k.Error("Auftrag nicht gefunden. Bitte neu laden.")
    return c


def _packages(v, c):
    main = (v["main"] or {}).get("id")
    return [a for a in v["packages"] if (a["contract_id"] or main) == c["id"]]


def line_cents(quantity, price):
    return offer.whole(offer._dec(quantity) * price)


def _net(v, c):
    """What is agreed for a contract in total."""
    x = next(x for x in v["contracts"] if x["id"] == c["id"])
    if x["main"]:
        return x["net_cents"] or 0
    L = [offer.price(a, 0) for a in _packages(v, c) if not a["optional"]]
    return x["cap_cents"] if x["cap_cents"] is not None else sum(L)


def ways(c):
    """Which kinds of invoice fit a contract, the usual one first."""
    return {"fixed": ("payments", "packages", "time"), "packages": ("packages", "time", "payments"), "time": ("time", "packages"), "framework": ("time", "packages")}[c["kind"]]


def propose(k, v, contract, source, first="", last="", small=False):
    """Lines that could stand in the next invoice, each with where it comes from. Nothing is stored.
    source: time (open bookings of a period), packages (finished packages at their price), payments (payment plan by milestones)."""
    c, out, missing = _contract(k, v["project"]["id"], contract), [], []
    if source not in ways(c):
        raise k.Error("Das passt nicht zur Art dieses Auftrags.")
    vat, by_price = 0 if small else c["vat_percent"], c["kind"] in contracts.BY_FIXED_PRICE

    def add(key, src, text, quantity, unit, price, origin, chosen=True, **more):
        out.append(dict({"key": key, "source": src, "text": text, "quantity": quantity, "unit": unit, "price_cents": price, "vat_percent": vat, "net_cents": line_cents(quantity, price), "origin": origin, "chosen": chosen,
                         "package_id": None, "milestone_id": None, "rate_id": None, "entries": []}, **more))
    done = {r[0] for r in k.db.execute("SELECT l.package_id FROM invoice_line l JOIN invoice i ON i.id = l.invoice_id WHERE l.source = 'package' AND " + COUNTS)}
    paid = P._rows(k, "SELECT l.* FROM invoice_line l JOIN invoice i ON i.id = l.invoice_id WHERE i.contract_id = ? AND l.source = 'payment' AND " + COUNTS, c["id"])
    if source == "time":
        billing, groups = {}, {}
        for a in v["packages"] + v["categories"]:
            for x in [a] + a["children"]:
                billing[x["id"]] = x["billing"] or a["billing"] or ("fixed" if by_price else "time")
        for t in sorted(v["entries"], key=lambda t: (t["worked_on"], t["started_at"] or "", t["created"] or "")):
            if t["contract_id"] != c["id"] or not t["billable"] or t["invoice_line_id"] or billing.get(t["package_id"]) != "time" or (first and t["worked_on"] < first) or (last and t["worked_on"] > last):
                continue
            if not t["rate"] or not t["rate"]["cents"]:
                missing.append({"id": t["id"], "day": t["worked_on"], "text": t["package"], "person": t["person"]})
                continue
            groups.setdefault((t["package_id"], t["rate"]["id"]), []).append(t)
        for (package, rate), L in groups.items():
            r, n = L[0]["rate"], sum(t["minutes"] for t in L)
            text = L[0]["package"] if L[0]["top"] == package else "%s: %s" % (L[0]["top_name"], L[0]["package"])
            add("%s|%s" % (package, rate), "time", text + (" (%s)" % r["label"] if r["label"] else ""), time_booking.quantity(n, r["unit"], c["minutes_per_day"]), r["unit"], r["cents"],
                "%d %s, %s" % (len(L), "Buchung" if len(L) == 1 else "Buchungen", " bis ".join(dict.fromkeys(offer.day(t["worked_on"]) for t in (L[0], L[-1])))), package_id=package, rate_id=rate,
                entries=[{f: t[f] for f in ("id", "worked_on", "person", "activity", "minutes", "started_at", "ended_at")} for t in L])
    if source == "packages":
        agreed, rate = {a["id"]: a for a in (v["accepted"] or {}).get("packages") or []}, (contracts.day_rate(k, c["id"]) or {"cents": 0})["cents"]
        for a in _packages(v, c):
            way = a["billing"] or ("fixed" if by_price else "time")
            if a["status"] not in ("done", "approved") or a["id"] in done or way != "fixed":
                continue
            ag = agreed.get(a["id"])
            price = ag["sum"] if ag and not ag.get("optional") and a["price_cents"] is None else offer.price(a, rate)
            add(a["id"], "package", a["name"], 1, "piece", price, "freigegeben am " + offer.day(a["approved_on"]) if a["status"] == "approved" else "fertig seit %s, noch nicht freigegeben" % offer.day(a["done_on"]),
                a["status"] == "approved" and price > 0, package_id=a["id"])
        side = v["costs"]["side"] if (v["main"] or {}).get("id") == c["id"] and by_price else 0
        if side and not any(not l["milestone_id"] for l in paid):
            add("side", "payment", "Nebenkosten laut Vereinbarung", 1, "piece", side, "vereinbarte Nebenkosten", False)
    if source == "payments":
        net, shares = _net(v, c), [m for m in v["milestones"] if m["payment_percent"]] if (v["main"] or {}).get("id") == c["id"] else []
        billed = {l["milestone_id"]: line_cents(l["quantity"], l["price_cents"]) for l in paid if l["milestone_id"]}
        whole_plan, given = round(sum(m["payment_percent"] for m in shares), 2) == 100, 0
        order = sorted(shares, key=lambda m: m["id"] not in billed)         # the last open share takes what is left, also after an agreed change
        for i, m in enumerate(order):
            part = billed[m["id"]] if m["id"] in billed else net - given if whole_plan and i == len(order) - 1 else offer.whole(offer._dec(net) * offer._dec(m["payment_percent"]) / 100)
            given += part
            if m["id"] not in billed:
                add(m["id"], "payment", "Teilzahlung „%s“ (%s %%)" % (m["name"], offer.num(m["payment_percent"])), 1, "piece", part,
                    "Meilenstein erreicht am " + offer.day(m["reached_on"]) if m["reached_on"] else "Meilenstein noch nicht erreicht", bool(m["reached_on"]) and part > 0, milestone_id=m["id"])
        if not shares and net and not paid:
            before = k.db.execute("SELECT 1 FROM invoice_line l JOIN invoice i ON i.id = l.invoice_id WHERE i.contract_id = ? AND l.source = 'package' AND " + COUNTS, (c["id"],)).fetchone()
            if not before:
                L = [a for a in _packages(v, c) if not a["optional"]]
                add("total", "payment", "Leistungen laut Vereinbarung, Festpreis", 1, "piece", net, "vereinbarter Gesamtpreis", bool(L) and all(a["status"] in ("done", "approved") for a in L))
    return {"contract": c["id"], "source": source, "lines": out, "missing": missing, "net_cents": sum(x["net_cents"] for x in out if x["chosen"]), "from": first, "to": last}


def _cap_note(k, v, c, extra=0):
    """Agreed limit, billed so far and what is left, for contracts by effort."""
    if c["kind"] in contracts.BY_FIXED_PRICE:
        return None
    x = next(x for x in v["contracts"] if x["id"] == c["id"])
    cap = ((v["accepted"] or {}).get("costs") or v["costs"])["cap"] if x["main"] and (c["cap_cents"] is not None or v["accepted"]) else c["cap_cents"]
    if cap is None:
        return None
    used = sum(line_cents(l["quantity"], l["price_cents"]) for l in P._rows(k, "SELECT l.* FROM invoice_line l JOIN invoice i ON i.id = l.invoice_id WHERE i.contract_id = ? AND " + COUNTS, c["id"]))
    return {"cap_cents": cap, "used_cents": used, "left_cents": cap - used - extra}


# ------------------------------------------------------------------ drafts
def _invoice(k, pid, rid, *states):
    r = P._row(k, "invoice", {"id": rid})
    if not r or r["deleted"] or P._owner(k, "invoice", r) != pid:
        raise k.Error("Rechnung nicht gefunden. Bitte neu laden.")
    if states and r["status"] not in states:
        raise k.Error(schema.REFUSED["issued invoices are frozen"] if "draft" in states else "Diese Rechnung ist %s." % STATUS[r["status"]].lower())
    return r


def _lines(k, rid):
    return P._rows(k, "SELECT * FROM invoice_line WHERE invoice_id = ? AND deleted IS NULL ORDER BY position, created, rowid", rid)


def create(k, project, contract, source, first="", last="", keys=None, small=False):
    """A draft from the proposal. keys: the chosen lines. Bookings, packages and payments in it cannot get into a second invoice."""
    pid = P.project_id(k, project)
    with k.lock, k._tx():
        v, e = P.view(k, pid), P._Edit(k)
        p = propose(k, v, contract, source, first, last, small)
        L = [x for x in p["lines"] if (x["key"] in keys if keys is not None else x["chosen"])]
        if keys is not None and len(L) != len(set(keys)):
            raise k.Error("Inzwischen hat sich etwas geändert. Die Liste ist jetzt neu geladen, bitte noch einmal prüfen.")
        if not L:
            raise k.Error("Es ist keine Position ausgewählt.")
        c, rid = _contract(k, pid, contract), schema.new_id("inv")
        days = [t["worked_on"] for x in L for t in x["entries"]]
        packs = [a for a in v["packages"] if a["id"] in {x["package_id"] for x in L}]
        if source == "packages":
            days = [d for a in packs for d in (a["starts_on"], a["done_on"], a["approved_on"]) if d]
        if source == "payments":
            days = [d for m in v["milestones"] if m["id"] in {x["milestone_id"] for x in L} for d in (m["reached_on"],) if d]
            days += [c["starts_on"]] if c["starts_on"] and days else []
        e.put("invoice", {"id": rid}, {"contract_id": c["id"], "period_from": min(days) if days else None, "period_to": max(days) if days else None})
        for i, x in enumerate(L, 1):
            lid = schema.new_id("lin")
            e.put("invoice_line", {"id": lid}, dict({f: x[f] for f in ("source", "package_id", "milestone_id", "rate_id", "text", "quantity", "unit", "price_cents", "vat_percent")}, invoice_id=rid, position=i))
            for t in x["entries"]:
                e.put("time_entry", {"id": t["id"]}, {"invoice_line_id": lid, "rate_id": x["rate_id"]})
        no_double(k)
        e.log(pid, "angelegt", "Rechnungsentwurf angelegt: " + v["project"]["name"])
    return rid


def edit(k, project, rid, data):
    """Period and note of a draft."""
    pid = P.project_id(k, project)
    with k.lock, k._tx():
        r, e, v = _invoice(k, pid, rid, "draft"), P._Edit(k), {}
        for f in ("period_from", "period_to"):
            if f in data:
                v[f] = P._check(k, pid, "contract", {"starts_on": data[f]})["starts_on"]
        if "note" in data:
            v["note"] = str(data["note"] or "").strip()[:2000]
        new = dict(r, **v)
        if new["period_from"] and new["period_to"] and new["period_to"] < new["period_from"]:
            raise k.Error("Das Ende liegt vor dem Beginn.")
        e.put("invoice", {"id": rid}, v)
        e.log(pid, "geändert", "Rechnungsentwurf geändert: " + k.name_of("projekt", pid))


def edit_line(k, project, rid, line, data):
    """Change a line, or add one (line=""). Lines from bookings, packages and payments keep their amount, only the text is free.
    A reduction is an own line with a negative quantity."""
    pid = P.project_id(k, project)
    with k.lock, k._tx():
        _invoice(k, pid, rid, "draft")
        e, old = P._Edit(k), next((x for x in _lines(k, rid) if x["id"] == line), None) if line else None
        if line and not old:
            raise k.Error("Position nicht gefunden. Bitte neu laden.")
        v = {}
        if "text" in data or not old:
            v["text"] = P._line(data.get("text"), 500)
            if len(v["text"]) < 2:
                raise k.Error("Bitte einen Text eintragen.")
        numbers = {f: data[f] for f in ("quantity", "price_cents", "vat_percent", "unit") if f in data}
        if numbers and old and old["source"] != "manual":
            raise k.Error("Menge und Preis dieser Position folgen aus Buchungen oder Vereinbarung. Für einen Nachlass bitte eine eigene Position anlegen.")
        for f in ("quantity", "price_cents", "vat_percent"):
            if f in numbers or not old:
                x = numbers.get(f, {"quantity": 1, "vat_percent": None}.get(f))
                if f == "vat_percent" and x in (None, ""):
                    x = _contract(k, pid, P._row(k, "invoice", {"id": rid})["contract_id"])["vat_percent"]
                try:
                    x = round(float(str(x).replace(",", ".")), 4)
                except (TypeError, ValueError):
                    raise k.Error("%s: Bitte eine Zahl eintragen" % {"quantity": "Menge", "price_cents": "Preis", "vat_percent": "Umsatzsteuer in %"}[f])
                if x != x or abs(x) > 1e10 or (f != "quantity" and x < 0) or (f == "vat_percent" and x > 100) or (f == "quantity" and not x):
                    raise k.Error("Der Preis ist nie negativ. Für einen Nachlass die Menge als -1 eintragen." if f == "price_cents" else "Diese Zahl passt hier nicht.")
                v[f] = int(round(x)) if f == "price_cents" else int(x) if x == int(x) else x
        if "unit" in numbers or not old:
            v["unit"] = numbers.get("unit") if numbers.get("unit") in UNIT else "piece"
        if old:
            e.put("invoice_line", {"id": line}, v)
        else:
            line = schema.new_id("lin")
            pos = max([x["position"] for x in _lines(k, rid)] or [0]) + 1
            e.put("invoice_line", {"id": line}, dict(v, invoice_id=rid, position=pos, source="manual"))
        e.log(pid, "geändert", "Rechnungsentwurf geändert: " + v.get("text", (old or {}).get("text", "")))
    return line


def _free(k, e, line):
    for t in P._rows(k, "SELECT id FROM time_entry WHERE invoice_line_id = ?", line):
        e.put("time_entry", {"id": t["id"]}, {"invoice_line_id": None})


def drop(k, project, rid, line=""):
    """Take a line out of a draft, or delete the draft. Its bookings can be billed again."""
    pid = P.project_id(k, project)
    with k.lock, k._tx():
        _invoice(k, pid, rid, "draft")
        e, L = P._Edit(k), _lines(k, rid)
        if line and line not in [x["id"] for x in L]:
            raise k.Error("Position nicht gefunden. Bitte neu laden.")
        for x in L:
            if not line or x["id"] == line:
                _free(k, e, x["id"])
                e.put("invoice_line", {"id": x["id"]}, {"deleted": P._now()})
        if not line:
            e.put("invoice", {"id": rid}, {"deleted": P._now()})
        e.log(pid, "geändert" if line else "gelöscht", "Position aus dem Rechnungsentwurf genommen" if line else "Rechnungsentwurf gelöscht: " + k.name_of("projekt", pid))


def no_double(k):
    """Nothing is billed twice. Raises otherwise; every way that adds lines ends here, also taking something back."""
    for col, what in (("package_id", "Das Arbeitspaket"), ("milestone_id", "Die Teilzahlung")):
        r = k.db.execute("SELECT max(l.text) FROM invoice_line l JOIN invoice i ON i.id = l.invoice_id WHERE l.%s IS NOT NULL AND l.source <> 'time' AND %s GROUP BY l.%s HAVING count(*) > 1 LIMIT 1" % (col, COUNTS, col)).fetchone()
        if r:
            raise k.Error("%s steht schon in einer anderen Rechnung: %s" % (what, r[0]))
    if k.db.execute("SELECT 1 FROM invoice_line l JOIN invoice i ON i.id = l.invoice_id WHERE l.source = 'payment' AND l.milestone_id IS NULL AND %s GROUP BY i.contract_id HAVING count(*) > 1" % COUNTS).fetchone():
        raise k.Error("Der vereinbarte Betrag steht schon in einer anderen Rechnung.")
    r = k.db.execute("SELECT max(l.text), max(l.invoice_id) FROM time_entry t JOIN invoice_line l ON l.id = t.invoice_line_id JOIN invoice i ON i.id = l.invoice_id WHERE l.deleted IS NOT NULL OR i.deleted IS NOT NULL").fetchone()
    if r and r[1]:
        raise k.Error("Eine Buchung gehört zu einer Position, die es nicht mehr gibt: %s" % r[0])


# ------------------------------------------------------------------ content
def split_address(text):
    """„Marktplatz 1, 12345 Musterstadt“ → parts. Unreadable parts stay empty."""
    m = re.search(r"^\s*(.*?)[,\n;\s]*\b(\d{5})\s+([^,\n;]+)", str(text or ""), re.S)
    return {"street": re.sub(r"\s*\n\s*", ", ", m[1]).strip(" ,"), "postcode": m[2], "city": m[3].strip()} if m else {"street": "", "postcode": "", "city": ""}


def buyer(k, c):
    """Who gets the invoice: the details in the contract, then those of the framework contract, then the contact."""
    up = P._row(k, "contract", {"id": c["parent_id"]}) if c["parent_id"] else None
    get = lambda f: c[f] or (up or {}).get(f) or ""
    client = c["client_id"] or (up or {}).get("client_id") or k.get("projekt", c["projekt_id"])["kunde_id"]
    o = k.get("organisation", client) if client else None
    a, plan = split_address((o or {}).get("adresse")), P._row(k, "project_plan", {"projekt_id": c["projekt_id"]}) or {}
    who = c["contact_id"] or (up or {}).get("contact_id") or plan.get("contact_id")
    own = bool(get("bill_street") or get("bill_postcode") or get("bill_city"))        # never half of one address and half of the other
    pick = lambda f: get("bill_" + f) if own else a[f]
    return {"name": get("bill_name") or (o or {}).get("name") or "", "unit": get("bill_unit"), "street": pick("street"), "postcode": pick("postcode"), "city": pick("city"),
            "email": get("bill_email") or (o or {}).get("email") or "", "vat_id": get("bill_vat_id"), "reference": get("buyer_reference"), "contact": k.name_of("person", who) or ""}


def content(k, r, sender, number="", today=""):
    """Everything the invoice says. For a draft it is the preview, when it is issued it is frozen."""
    c, L = P._row(k, "contract", {"id": r["contract_id"]}), []
    issued = r["issued_on"] or today or P._today()
    for x in _lines(k, r["id"]):
        percent = 0 if sender.get("small_business") else x["vat_percent"]
        L.append({f: x[f] for f in ("id", "source", "text", "quantity", "unit", "price_cents", "package_id")} | {"vat_percent": percent, "net_cents": line_cents(x["quantity"], x["price_cents"]),
                 "entries": [dict({f: t[f] for f in ("id", "worked_on", "minutes", "activity", "started_at", "ended_at")}, person=k.name_of("person", t["person_id"]) or "")
                             for t in P._rows(k, "SELECT * FROM time_entry WHERE invoice_line_id = ? AND deleted IS NULL ORDER BY worked_on, started_at, created", x["id"])]})
    days = c["payment_days"] if c["payment_days"] is not None else PAYMENT_DAYS
    due = (dt.date.fromisoformat(issued) + dt.timedelta(days=days)).isoformat()
    o = {"number": number or r["number"], "issued_on": issued, "due_on": due, "payment_days": days, "period_from": r["period_from"] or "", "period_to": r["period_to"] or "", "note": r["note"], "seller": {f: sender.get(f) or "" for f in SENDER},
         "buyer": buyer(k, c), "project": k.name_of("projekt", c["projekt_id"]), "contract": c["name"], "order_number": c["order_number"], "funding_code": c["funding_code"], "minutes_per_day": c["minutes_per_day"], "lines": L,
         "exempt": SMALL_BUSINESS if sender.get("small_business") else c["vat_note"] or "", "terms": "Zahlbar ohne Abzug bis zum %s." % offer.day(due)}
    return summed(o)


def summed(o):
    """Sums per tax rate. The tax is calculated from the sum of the lines, not line by line."""
    rates = sorted({l["vat_percent"] for l in o["lines"]}, reverse=True)
    o["taxes"] = [{"percent": p, "net_cents": n, "vat_cents": offer.whole(offer._dec(n) * offer._dec(p) / 100)} for p in rates for n in [sum(l["net_cents"] for l in o["lines"] if l["vat_percent"] == p)]]
    o["net_cents"], o["vat_cents"] = (sum(t[f] for t in o["taxes"]) for f in ("net_cents", "vat_cents"))
    o["gross_cents"] = o["net_cents"] + o["vat_cents"]
    return o


EMPTY = {"buyer": {f: "" for f in ("name", "unit", "street", "postcode", "city", "email", "vat_id", "reference", "contact")}, "lines": [], "period_from": "", "period_to": "", "exempt": "", "gross_cents": 0}


def gaps(o):
    """What is still missing for a complete invoice. [{"text", "at"}], at: sender (settings), buyer (contract), draft."""
    s, b, out = o["seller"], o["buyer"], []
    need = lambda ok, text, at: None if ok else out.append({"text": text, "at": at})
    need(s["name"], "Dein Name", "sender")
    for f, t in (("street", "Straße"), ("postcode", "Postleitzahl"), ("city", "Ort"), ("phone", "Telefon"), ("email", "E-Mail"), ("iban", "IBAN")):
        need(s[f], t, "sender")
    need(s["tax_number"] or s["vat_id"], "Steuernummer oder Umsatzsteuer-ID", "sender")
    need(b["name"], "Rechnungsempfänger", "buyer")
    for f, t in (("street", "Straße des Empfängers"), ("postcode", "Postleitzahl des Empfängers"), ("city", "Ort des Empfängers")):
        need(b[f], t, "buyer")
    need(b["email"] or b["reference"], "E-Mail des Empfängers oder Leitweg-ID", "buyer")
    need(o["period_from"] and o["period_to"], "Leistungszeitraum", "draft")
    need(o["lines"], "Mindestens eine Position", "draft")
    need(not o["lines"] or o["gross_cents"] > 0, "Die Summe muss größer als null sein", "draft")
    need(not o["lines"] or all(l["vat_percent"] for l in o["lines"]) or o["exempt"], "Grund, warum keine Umsatzsteuer berechnet wird", "buyer")
    return out


# ------------------------------------------------------------------ issue, cancel, payment
def issue(k, project, rid, sender, numbering, today=None):
    """Draft → invoice: number, date, frozen content and electronic invoice in one step. There is no way back except the cancellation."""
    pid, today = P.project_id(k, project), today or dt.date.today()
    with k.lock, k._tx():
        r, e = _invoice(k, pid, rid, "draft"), P._Edit(k)
        no_double(k)
        o = content(k, r, sender, next_number(k, numbering, today), today.isoformat())
        G = gaps(o)
        if G:
            raise k.Error("Vor dem Stellen ergänzen: %s." % ", ".join(g["text"] for g in G))
        for l in o["lines"]:                    # a small business shows no tax, also when the contract says otherwise
            e.put("invoice_line", {"id": l["id"]}, {"vat_percent": l["vat_percent"]})
        _match(k, o)
        e.put("invoice", {"id": rid}, {"number": o["number"], "status": "issued", "issued_on": o["issued_on"], "due_on": o["due_on"], "snapshot": json.dumps(o, ensure_ascii=False), "xml": e_invoice.build(o)})
        c = P._row(k, "contract", {"id": r["contract_id"]})
        if c["parent_id"] is None and list(contracts.STEPS).index(c["step"]) < list(contracts.STEPS).index("delivery"):
            e.put("contract", {"id": c["id"]}, {"step": "delivery"})
        e.log(pid, P.FINAL[0], "Rechnung %s gestellt: %s" % (o["number"], o["project"]))
    return o["number"]


def _match(k, o):
    """Last look before the content is frozen: every line from bookings is exactly the sum of them."""
    for l in o["lines"]:
        if l["source"] == "time":
            n = sum(t["minutes"] for t in l["entries"])
            if not n or time_booking.quantity(n, l["unit"], o["minutes_per_day"]) != l["quantity"]:
                raise k.Error("Die Position „%s“ passt nicht zu ihren Buchungen. Nimm sie heraus und füge sie neu hinzu." % l["text"])


def cancel(k, project, rid, reason, sender, numbering, today=None):
    """Cancellation: an invoice of its own with the same lines as negative quantities. What was billed is open again."""
    pid, today, reason = P.project_id(k, project), today or dt.date.today(), P._line(reason, 300)
    if len(reason) < 2:
        raise k.Error("Bitte den Grund für die Stornierung eintragen.")
    with k.lock, k._tx():
        r, e = _invoice(k, pid, rid, "issued", "paid"), P._Edit(k)
        if r["cancels_id"]:
            raise k.Error("Eine Stornorechnung lässt sich nicht stornieren. Stell bei Bedarf eine neue Rechnung.")
        old, new = json.loads(r["snapshot"]), schema.new_id("inv")
        o = copy.deepcopy(old)
        o.update(number=next_number(k, numbering, today), issued_on=today.isoformat(), due_on="", terms="", note="", reason=reason, cancels={"number": old["number"], "issued_on": old["issued_on"]})
        for l in o["lines"]:
            l.update(quantity=-l["quantity"], net_cents=-l["net_cents"])
        for t in o["taxes"]:
            t.update(net_cents=-t["net_cents"], vat_cents=-t["vat_cents"])
        o.update({f: -o[f] for f in ("net_cents", "vat_cents", "gross_cents")})
        e.put("invoice", {"id": new}, {"contract_id": r["contract_id"], "period_from": r["period_from"], "period_to": r["period_to"], "cancels_id": rid, "note": reason})
        for i, x in enumerate(_lines(k, rid), 1):
            e.put("invoice_line", {"id": schema.new_id("lin")}, dict({f: x[f] for f in ("source", "package_id", "milestone_id", "rate_id", "text", "unit", "price_cents", "vat_percent")}, quantity=-x["quantity"], invoice_id=new, position=i))
        e.put("invoice", {"id": new}, {"number": o["number"], "status": "issued", "issued_on": o["issued_on"], "snapshot": json.dumps(o, ensure_ascii=False), "xml": e_invoice.build(o)})
        e.put("invoice", {"id": rid}, {"status": "cancelled"})
        for x in _lines(k, rid):
            _free(k, e, x["id"])
        e.log(pid, P.FINAL[1], "Rechnung %s storniert mit %s: %s" % (r["number"], o["number"], o["project"]))
    return new


def pay(k, project, rid, day="", cents=None):
    """Money came in. cents: everything received so far, None is the whole amount, 0 takes the payment back."""
    pid = P.project_id(k, project)
    with k.lock, k._tx():
        r, e = _invoice(k, pid, rid, "issued", "paid"), P._Edit(k)
        gross = json.loads(r["snapshot"])["gross_cents"]
        if r["cancels_id"]:
            raise k.Error("Zu einer Stornorechnung gehört kein Zahlungseingang.")
        cents = gross if cents is None else P._check(k, pid, "contract", {"cap_cents": cents})["cap_cents"]
        day = P._check(k, pid, "contract", {"starts_on": day or P._today()})["starts_on"]
        if cents and (day > P._today() or day < r["issued_on"]):
            raise k.Error("Der Zahlungstag liegt zwischen dem Rechnungsdatum und heute.")
        e.put("invoice", {"id": rid}, {"status": "paid" if cents and cents >= gross else "issued", "paid_on": day if cents else None, "paid_cents": cents or None})
        e.log(pid, "geändert", "Rechnung %s: %s" % (r["number"], "bezahlt" if cents and cents >= gross else "%s eingegangen" % offer.money(cents) if cents else "Zahlung zurückgenommen"))


def sent(k, project, rid, day=""):
    pid = P.project_id(k, project)
    with k.lock, k._tx():
        r, e = _invoice(k, pid, rid, "issued", "paid"), P._Edit(k)
        e.put("invoice", {"id": rid}, {"sent_on": None if r["sent_on"] else P._check(k, pid, "contract", {"starts_on": day or P._today()})["starts_on"]})
        e.log(pid, "geändert", "Rechnung %s: %s" % (r["number"], "noch nicht verschickt" if r["sent_on"] else "verschickt"))


def set_files(k, project, rid, **paths):
    """Where the files lie. Only hints for the buttons: the original stays in the database, so no entry in the log."""
    r = _invoice(k, P.project_id(k, project), rid)
    with k.lock, k._tx():
        for f in ("file_path", "xml_path", "pdf_path", "sheet_path"):
            if f in paths:
                k.db.execute("UPDATE invoice SET %s = ? WHERE id = ?" % f, (paths[f], r["id"]))


# ------------------------------------------------------------------ reading
def state_of(r, gross, today):
    """What people want to know first: draft, open, partly paid, late, paid, cancelled, or a cancellation."""
    if r["cancels_id"]:
        return "cancellation"
    if r["status"] != "issued":
        return r["status"]
    return "late" if r["due_on"] and r["due_on"] < today else "part" if r["paid_cents"] else "open"


def of_project(k, pid, today=None):
    """All invoices of a project, the newest first, with their sums."""
    today, out = today or P._today(), []
    for r in P._rows(k, "SELECT i.*, c.name AS contract FROM invoice i JOIN contract c ON c.id = i.contract_id WHERE c.projekt_id = ? AND i.deleted IS NULL ORDER BY i.status = 'draft' DESC, i.issued_on DESC, i.created DESC, i.rowid DESC", pid):
        snap, _ = r.pop("snapshot"), r.pop("xml")
        if snap:
            o = json.loads(snap)
            net, vat, small = o["net_cents"], o["vat_cents"], bool(o["seller"].get("small_business"))
        else:
            o = summed({"lines": [{"vat_percent": x["vat_percent"], "net_cents": line_cents(x["quantity"], x["price_cents"])} for x in _lines(k, r["id"])]})
            net, vat, small = o["net_cents"], o["vat_cents"], False
        r.update(net_cents=net, gross_cents=net + (0 if small else vat), lines=len(o["lines"]), state=state_of(r, net + vat, today), time=any(x["source"] == "time" for x in _lines(k, r["id"])))
        r["open_cents"] = r["gross_cents"] - (r["paid_cents"] or 0) if r["status"] == "issued" and not r["cancels_id"] else 0
        r["cancelled_by"] = (k.db.execute("SELECT number FROM invoice WHERE cancels_id = ? AND deleted IS NULL", (r["id"],)).fetchone() or [""])[0]
        out.append(r)
    return out


def show(k, project, rid, sender, numbering):
    """One invoice for the window: content, lines, gaps, blocks of the document and of the timesheet."""
    pid = P.project_id(k, project)
    r = _invoice(k, pid, rid)
    draft = r["status"] == "draft"
    o = content(k, r, sender, next_number(k, numbering)) if draft else json.loads(r["snapshot"])
    head = next(x for x in of_project(k, pid) if x["id"] == rid)
    c = P._row(k, "contract", {"id": r["contract_id"]})
    return {"invoice": head, "content": o, "gaps": gaps(o) if draft else [], "blocks": blocks(o), "sheet": sheet(o), "limit": _cap_note(k, P.view(k, pid), c) if draft else None,
            "hint": draft and not o["buyer"]["reference"], "contract_id": c["id"]}


def _quantity(n):
    return ("%f" % n).rstrip("0").rstrip(".").replace(".", ",") or "0"


def blocks(o):
    """The invoice as a document, in the blocks of offer.py."""
    s, b, tax = o["seller"], o["buyer"], len(o["taxes"]) > 1
    place = lambda x: ("%s %s" % (x["postcode"], x["city"])).strip()
    back = bool(o.get("cancels"))
    head = [["Rechnungsnummer", o["number"]], ["Rechnungsdatum", offer.day(o["issued_on"])], ["Leistungszeitraum", " bis ".join(offer.day(x) for x in dict.fromkeys((o["period_from"], o["period_to"])) if x)],
            ["Zu Rechnung", "%s vom %s" % (o["cancels"]["number"], offer.day(o["cancels"]["issued_on"])) if back else ""], ["Grund", o.get("reason") or ""], ["Auftragsnummer", o["order_number"]], ["Förderkennzeichen", o["funding_code"]],
            ["Leitweg-ID", b["reference"]], ["Steuernummer", s["tax_number"]], ["Umsatzsteuer-ID", s["vat_id"]], ["Umsatzsteuer-ID des Empfängers", b["vat_id"]]]
    B = [["two", [x for x in (b["name"], b["unit"], b["contact"], b["street"], place(b)) if x], [x for x in (s["company"], s["name"], s["street"], place(s), s["phone"], s["email"]) if x]],
         ["title", "Stornorechnung" if back else "Rechnung"], ["subtitle", o["project"]], ["facts", [x for x in head if x[1]]]]
    rows = [[str(i), l["text"], "%s %s" % (_quantity(l["quantity"]), UNIT[l["unit"]][l["quantity"] != 1])] + ([offer.num(l["vat_percent"]) + " %"] if tax else []) + [offer.money(l["price_cents"]), offer.money(l["net_cents"])] for i, l in enumerate(o["lines"], 1)]
    wide = lambda t, x: ["", t, ""] + ([""] if tax else []) + ["", offer.money(x)]
    foot = [wide("Summe netto", o["net_cents"])] + [wide("Umsatzsteuer %s %% auf %s" % (offer.num(t["percent"]), offer.money(t["net_cents"])) if tax else "Umsatzsteuer %s %%" % offer.num(t["percent"]), t["vat_cents"]) for t in o["taxes"] if t["percent"]] + [wide("Gesamtbetrag", o["gross_cents"])]
    B.append(["table", ["Nr.", "Leistung", "Menge"] + (["USt."] if tax else []) + ["Einzelpreis", "Netto"], rows + foot, len(foot), [2, 3, 4, 5][:3 + tax]])
    if any(not t["percent"] for t in o["taxes"]) and o["exempt"]:
        B.append(["p", o["exempt"]])
    if o["note"]:
        B.append(["p", o["note"]])
    if not back:
        B.append(["p", "%s Bitte bei der Überweisung die Rechnungsnummer angeben." % o["terms"]])
        iban = " ".join(re.findall(".{1,4}", s["iban"]))
        B.append(["facts", [x for x in (["Kontoinhaber", s["account_holder"] or s["company"] or s["name"]], ["IBAN", iban], ["BIC", s["bic"]], ["Bank", s["bank"]]) if x[1]]])
    if any(l["entries"] for l in o["lines"]) and not back:
        B.append(["p", "Der Leistungsnachweis liegt als Anlage bei."])
    if s["footer"]:
        B.append(["small", s["footer"]])
    return B


def sheet(o):
    """Timesheet of an invoice, from the same bookings as its lines. Without prices."""
    L, B = [l for l in o["lines"] if l["entries"]], []
    if not L:
        return []
    s, b = o["seller"], o["buyer"]
    B = [["two", [x for x in (b["name"], b["unit"], b["contact"]) if x], [x for x in (s["company"], s["name"]) if x] + ["Anlage zur Rechnung " + o["number"]]], ["title", "Leistungsnachweis"], ["subtitle", o["project"]]]
    if o["order_number"]:
        B.append(["p", "Auftragsnummer: " + o["order_number"]])
    total = 0
    for l in L:
        n = sum(t["minutes"] for t in l["entries"])
        total += n
        rows = [[offer.day(t["worked_on"]), t["activity"] or "", t["person"], time_booking.hours(t["minutes"])] for t in l["entries"]]
        q = abs(l["quantity"])
        B += [["h2", l["text"]], ["table", ["Datum", "Tätigkeit", "Person", "Zeit"], rows + [["Summe", "entspricht %s %s in der Rechnung" % (_quantity(q), UNIT[l["unit"]][q != 1]), "", time_booking.hours(n)]], 1, [3]]]
    B += [["facts", [["Zeit insgesamt", time_booking.hours(total)]]], ["sign", "Ort, Datum, Auftragnehmer", "Ort, Datum, Auftraggeber"]]
    return B


def overview(k, today=None):
    """All invoices of all projects for the page in the menu."""
    out = []
    for p in P._rows(k, "SELECT DISTINCT p.id, p.name FROM invoice i JOIN contract c ON c.id = i.contract_id JOIN projekt p ON p.id = c.projekt_id WHERE i.deleted IS NULL AND p.geloescht IS NULL"):
        out += [dict(r, project=p["name"]) for r in of_project(k, p["id"], today)]
    out.sort(key=lambda r: (r["status"] == "draft", r["issued_on"] or "", r["number"]), reverse=True)
    year = (today or P._today())[:4]
    count = [r for r in out if r["status"] in ("issued", "paid") and not r["cancels_id"]]
    return {"invoices": out, "figures": {"open_cents": sum(r["open_cents"] for r in count), "open": sum(r["status"] == "issued" for r in count), "late_cents": sum(r["open_cents"] for r in count if r["state"] == "late"),
                                         "late": sum(r["state"] == "late" for r in count), "year": year, "year_cents": sum(r["net_cents"] for r in count if r["issued_on"][:4] == year), "drafts": sum(r["status"] == "draft" for r in out)}}
