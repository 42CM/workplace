"""Controlling (from 2.4.0): the figures over all projects, the documents by year and client, and the settings for both.

Nothing is stored here. Every figure is calculated from the records of the projects, invoices and bookings, by one function each, and carries
the records it consists of, so the page can open them. A figure without data is None and never 0.
The settings stand in config.json under "controlling". They are start values for new projects: a running contract keeps its own values.
"""
import datetime as dt

import contracts
import offer
import project_status

# ------------------------------------------------------------------ settings
# Areas of Einstellungen › Controlling in the order of the page. A new setting is one line here, a new area one more entry:
# (field, kind, default, name, explanation, options). Kinds: money, number, choice, switch, roles, texts, blocks, folder. "page" areas are drawn by the page itself.
BLOCKS = {"offers": "Offene Angebote", "backlog": "Auftragsbestand", "unbilled": "Geleistet, noch nicht abgerechnet", "open": "Offene und überfällige Rechnungen", "revenue": "Umsatz je Monat und Kunde",
          "plan": "Plan und Ist je Projekt", "payments": "Erwartete Zahlungen", "dates": "Fristen, Verträge und Nachweise", "hours": "Auslastung"}
AREAS = (
    ("rates", "Sätze und Rollen", "Startwerte für neue Projekte. Laufende Verträge behalten ihre Sätze.", (
        ("day_rate_cents", "money", 0, "Tagessatz netto", "gilt für alle ohne eigene Rolle; leer heißt: im Projekt eintragen", None),
        ("hour_rate_cents", "money", 0, "Stundensatz netto", "nur nötig, wenn du nach Stunden abrechnest", None),
        ("roles", "roles", [], "Weitere Rollen", "zum Beispiel Projektleitung oder Assistenz, jede mit eigenem Satz", None))),
    ("hours", "Stunden und Rundung", "Startwerte für neue Projekte.", (
        ("minutes_per_day", "hours", 480, "Stunden je Tag", "so viele Stunden zählen als ein Personentag", None),
        ("rounding_minutes", "choice", 15, "Buchungen runden", "Jede Buchung wird auf den nächsten Schritt gerundet, mindestens auf einen.", {1: "Auf die Minute", 15: "Auf 15 Minuten", 30: "Auf 30 Minuten", 60: "Auf volle Stunden"}))),
    ("offers", "Angebote", "Startwerte für neue Angebote. Eine festgehaltene Version ändert sich nicht.", (
        ("valid_days", "number", 0, "Gültigkeit in Tagen", "ab dem Angebotsdatum; leer heißt: im Projekt eintragen", None),)),
    ("contracts", "Verträge und AGB", "Startwerte für neue Verträge. Die AGB liegen unter Controlling › Dokumente.", (
        ("kind", "choice", "time", "Abgerechnet wird meistens", "", contracts.KINDS),
        ("legal_form", "choice", "service", "Vertragsart", "Dienstvertrag oder Werkvertrag. Eine Rechtsberatung ersetzt die Auswahl nicht", {"service": "Dienstvertrag", "work": "Werkvertrag"}),
        ("notice_days", "number", 60, "An das Vertragsende erinnern", "so viele Tage vorher steht ein auslaufender Vertrag im Controlling", None))),
    ("invoices", "Rechnungen", "", (
        ("payment_days", "number", 30, "Zahlungsziel in Tagen", "Startwert für neue Projekte", None),)),
    ("texts", "Vorlagen und Textbausteine", "Textbausteine lassen sich im Projekt unter Konzept › Umfang mit einem Klick einsetzen und dort anpassen.", (
        ("texts", "texts", [], "Textbausteine", "", None),)),
    ("reports", "Berichte", "", (
        ("interim_months", "number", 0, "Zwischenbericht alle … Monate", "work/place erinnert bei laufenden Aufträgen daran; leer heißt: keine Erinnerung", None),)),
    ("dashboard", "Dashboard", "Welche Übersichten unter Controlling stehen und womit die Auslastung verglichen wird.", (
        ("month_hours", "number", 0, "Abrechenbare Stunden je Monat", "dein Ziel für die Auslastung; leer heißt: nur die gebuchten Stunden zeigen", None),
        ("hidden", "blocks", [], "Übersichten", "", BLOCKS))),
    ("folders", "Ordner", "Hier liegen AGB, Vorlagen und Nachweise für alle Projekte gemeinsam.", (
        ("folder", "folder", "", "Gemeinsamer Ordner", "Ordner im Vault; leer heißt: work/place nimmt den Ordner „Controlling“ neben deinen Projekten", None),)),
)
DEFAULTS = {f[0]: f[2] for a in AREAS for f in a[3]}
LIMITS = {"valid_days": 730, "notice_days": 730, "payment_days": 365, "interim_months": 24, "month_hours": 744}


def clean(values):
    """Settings as they are kept. Raises ValueError with a sentence people can read."""
    out = dict(DEFAULTS)
    for _, _, _, fields in AREAS:
        for f, kind, default, name, _, options in fields:
            v = (values or {}).get(f, default)
            if kind in ("money", "number", "hours"):
                try:
                    v = round(float(str(v if v not in (None, "") else 0).replace(",", ".")))
                except ValueError:
                    raise ValueError("„%s“ braucht eine Zahl." % name)
                if v < 0 or v > LIMITS.get(f, 10 ** 8) or (kind == "hours" and not 60 <= v <= 1440):
                    raise ValueError("„%s“ hat einen Wert, der nicht passt." % name)
            elif kind == "choice":
                v = next((o for o in options if str(o) == str(v)), default)
            elif kind == "roles":
                if any(not str(x.get("cents") or 0).replace(".", "", 1).isdigit() for x in _dicts(v) if _text(x.get("label"), 80)):
                    raise ValueError("„%s“: Jeder Satz braucht eine Zahl." % name)
                v = [{"label": _text(x.get("label"), 80), "unit": "hour" if x.get("unit") == "hour" else "day", "cents": max(0, round(float(x.get("cents") or 0)))} for x in _dicts(v) if _text(x.get("label"), 80)][:20]
            elif kind == "texts":
                v = [{"title": _text(x.get("title"), 80) or _text(x.get("text"), 40), "text": str(x.get("text") or "").strip()[:4000]} for x in _dicts(v) if str(x.get("text") or "").strip()][:50]
            elif kind == "folder":
                v = str(v or "").replace("\\", "/").strip().strip("/")
                if ".." in v.split("/") or ":" in v:
                    raise ValueError("„%s“ muss im Vault liegen (Pfad relativ zum Vault, ohne „..“)." % name)
            elif kind == "blocks":
                v = [x for x in options if x in (v if isinstance(v, list) else [])]
            out[f] = v
    return out


def _dicts(v):
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def _text(v, n):
    return " ".join(str(v or "").split())[:n]


def settings(cfg):
    """The settings as they count now. A value somebody broke in the file counts as not set."""
    try:
        return clean((cfg.get("app") or {}).get("controlling"))
    except (ValueError, TypeError):
        return dict(DEFAULTS)


def form(cfg):
    """The areas with their fields for the page of the settings."""
    now = settings(cfg)
    return [{"id": a, "title": t, "intro": i, "fields": [{"field": f, "kind": k, "name": n, "hint": h, "value": now[f], "options": [[x, y] for x, y in o.items()] if o else []} for f, k, _, n, h, o in F]} for a, t, i, F in AREAS]


def apply(cfg):
    """Hand the start values to the modules that create contracts and offers."""
    s = settings(cfg)
    if dict(s, folder="") == DEFAULTS:                       # nobody has set anything: the values of the database count, as before 2.4.0
        contracts.START, contracts.START_RATES, offer.VALID_DAYS = {}, [], 0
        return s
    contracts.START = {f: s[f] for f in ("kind", "legal_form", "minutes_per_day", "rounding_minutes", "payment_days")}
    contracts.START_RATES = [{"label": "", "unit": u, "cents": s[f]} for f, u in (("day_rate_cents", "day"), ("hour_rate_cents", "hour")) if s[f]] + [dict(x) for x in s["roles"]]
    offer.VALID_DAYS = s["valid_days"]
    return s


# ------------------------------------------------------------------ figures
def _sum(L, f="cents"):
    return sum(x[f] or 0 for x in L)


def _rec(p, text, cents, at, **more):
    return dict({"project": p["project"], "client": p["client"], "text": text, "cents": cents, "at": at}, **more)


def open_offers(r):
    """Sent offers without an answer, the newest version each."""
    return [_rec(o, "%s, Version %d" % (o["number"], o["version"]), o["total_cents"], "versions", due_on=o["valid_until"]) for o in r["offers"] if o["newest"] and o["status"] == "sent"]


def _agreed(finance, x):
    """What is agreed for a contract that has none above it. A framework contract without a sum of its own counts its call-offs."""
    return x["agreed_cents"] or _sum([y for y in finance if y["parent_id"] == x["id"]], "agreed_cents") or None


def backlog(r):
    """Agreed and not yet billed, per running main contract. Call-offs count with their framework contract. Contracts without a sum stand in the list without an amount."""
    out = []
    for p in r["projects"]:
        if not p["ordered"]:
            continue
        for x in p["finance"]:
            if x["parent_id"]:
                continue
            subs = [y for y in p["finance"] if y["parent_id"] == x["id"]]
            agreed = _agreed(p["finance"], x)
            billed = x["billed_cents"] + _sum(subs, "billed_cents")
            out.append(_rec(p, x["name"], max(0, agreed - billed) if agreed else None, "finance", agreed_cents=agreed, billed_cents=billed))
    return out


def unbilled(r):
    """Work that is finished or booked and not on an issued invoice."""
    return [_rec(p, x["name"], x["unbilled_cents"], "invoices") for p in r["projects"] for x in p["finance"] if x["unbilled_cents"]]


def open_invoices(r):
    return [_rec(x, x["number"], x["open_cents"], x["id"], due_on=x["due_on"], late=x["state"] == "late") for x in r["billing"]["invoices"] if x["open_cents"] > 0]


def counted(r):
    """Invoices that count as revenue: issued and not cancelled."""
    return [x for x in r["billing"]["invoices"] if x["status"] in ("issued", "paid") and not x["cancels_id"]]


def revenue(r, year):
    """Net revenue of a year by month and by client, from the date of the invoices."""
    L = [_rec(x, x["number"], x["net_cents"], x["id"], month=int(x["issued_on"][5:7]), issued_on=x["issued_on"]) for x in counted(r) if x["issued_on"][:4] == year]
    clients = {}
    for x in L:
        clients[x["client"]] = clients.get(x["client"], 0) + x["cents"]
    return {"records": L, "months": [_sum([x for x in L if x["month"] == m]) for m in range(1, 13)], "clients": sorted(([a, b] for a, b in clients.items()), key=lambda x: -x[1])}


def payments(r, today):
    """Open amounts by the month they are due in. What is overdue stands first."""
    out = {}
    for x in open_invoices(r):
        out.setdefault("" if x["late"] else (x["due_on"] or today)[:7], []).append(x)
    return [{"month": m, "cents": _sum(L), "records": L} for m, L in sorted(out.items())]


def plan_actual(r):
    """Days and money per project: agreed, so far, and what it will probably be."""
    out = []
    for p in r["projects"]:
        days, spent = offer.total(x["plan_days"] for x in p["finance"]), offer.total(x["days"] for x in p["finance"])
        agreed = sum(_agreed(p["finance"], x) or 0 for x in p["finance"] if not x["parent_id"])
        if p["ordered"] and (days or spent):
            out.append({"project": p["project"], "client": p["client"], "plan_days": days, "days": spent, "agreed_cents": agreed or None, "worked_cents": _sum(p["finance"], "worked_cents"), "billed_cents": _sum(p["finance"], "billed_cents"),
                        "forecast_cents": _sum(p["finance"], "forecast_cents"), "over": bool(days) and spent > days or any(x["over_cents"] for x in p["finance"])})
    return sorted(out, key=lambda x: (not x["over"], x["project"].casefold()))


def hours(r, year, target):
    """Booked minutes per month, in total and billable. target: billable hours somebody wants to reach in a month, 0 for none."""
    months = [{"minutes": 0, "billable": 0} for _ in range(12)]
    for p in r["projects"]:
        for m, x in p["hours"].items():
            if m[:4] == year:
                months[int(m[5:7]) - 1]["minutes"] += x[0]
                months[int(m[5:7]) - 1]["billable"] += x[1]
    for m in months:
        m["share"] = round(100 * m["billable"] / (target * 60)) if target else None
    per = [{"project": p["project"], "client": p["client"], "minutes": sum(x[0] for m, x in p["hours"].items() if m[:4] == year), "billable": sum(x[1] for m, x in p["hours"].items() if m[:4] == year)} for p in r["projects"]]
    return {"months": months, "records": sorted((x for x in per if x["minutes"]), key=lambda x: -x["minutes"]), "target": target or None}


def add_months(day, n):
    d = dt.date.fromisoformat(day)
    y, m = divmod(d.month - 1 + n, 12)
    last = (dt.date(d.year + y + (m == 11), (m + 1) % 12 + 1, 1) - dt.timedelta(days=1)).day
    return dt.date(d.year + y, m + 1, min(d.day, last)).isoformat()


def interim_due(r, months):
    """When the next interim report is due, counted from the last one, otherwise from the start of the contract."""
    return [{"project": p["project"], "client": p["client"], "kind": "report", "id": "", "text": "Zwischenbericht", "due_on": add_months(p["reported"] or p["starts_on"], months)}
            for p in r["projects"] if months and p["running"] and (p["reported"] or p["starts_on"])]


def dashboard(r, s, today, year="", client="", status=""):
    """All figures of the page for the chosen filters. r: contracts.overview with "billing"; s: settings()."""
    names = {p["project"]: p for p in r["projects"]}
    years = sorted({x["issued_on"][:4] for x in counted(r)} | {m[:4] for p in r["projects"] for m in p["hours"]} | {today[:4]}, reverse=True)
    year = year if year in years else today[:4]
    keep = lambda x: (not client or names.get(x["project"], x).get("client") == client) and (not status or names.get(x["project"], {}).get("status") == status)
    notice = (dt.date.fromisoformat(today) + dt.timedelta(days=s["notice_days"])).isoformat()
    f = dict(r, projects=[p for p in r["projects"] if keep(p)], offers=[x for x in r["offers"] if keep(x)],
             billing=dict(r["billing"], invoices=[dict(x, client=names.get(x["project"], {}).get("client", "")) for x in r["billing"]["invoices"] if keep(x)]))
    dates = [x for x in r["coming"] if (keep(x) if x["project"] else not client and not status) and x["kind"] != "invoice" and (x["kind"] != "end" or x["due_on"] <= notice)] + interim_due(f, s["interim_months"])
    offers, stock, work, bills = open_offers(f), backlog(f), unbilled(f), open_invoices(f)
    late = [x for x in bills if x["late"]]
    amount = lambda L: _sum(L) if any(x["cents"] is not None for x in L) else None
    return {"year": year, "years": years, "client": client, "clients": sorted({p["client"] for p in r["projects"] if p["client"]}, key=str.casefold), "status": status,
            "statuses": [x for x in project_status.CHOICES if any(p["status"] == x for p in r["projects"])], "hidden": s["hidden"],
            "offers": {"cents": amount(offers), "records": offers}, "backlog": {"cents": amount(stock), "records": stock, "without": sum(x["cents"] is None for x in stock)},
            "unbilled": {"cents": amount(work), "records": work}, "open": {"cents": amount(bills), "records": bills, "late_cents": _sum(late), "late": len(late), "any": bool(counted(f))},
            "revenue": revenue(f, year), "payments": payments(f, today), "plan": plan_actual(f), "dates": sorted(dates, key=lambda x: x["due_on"])[:40], "hours": hours(f, year, s["month_hours"])}


# ------------------------------------------------------------------ documents
FOLDERS = (("evidence", "Nachweise"), ("terms", "AGB"), ("offer_templates", "Angebotsvorlagen"), ("invoice_templates", "Rechnungsvorlagen"))


def documents(r):
    """Offers and invoices by year and client. A view of the files in the projects, nothing is copied: every entry points to the one file."""
    clients = {p["project"]: p["client"] for p in r["projects"]}
    L = [{"kind": "offer", "day": o["issued_on"], "name": "%s, Version %d" % (o["number"], o["version"]), "project": o["project"], "path": o["file_path"], "at": "versions", "status": o["status"]} for o in r["offers"] if o["file"]]
    for x in r["billing"]["invoices"]:
        for f, name in (("file", ""), ("pdf", "PDF"), ("xml", "E-Rechnung"), ("sheet", "Leistungsnachweis")):
            if x["files"].get(f):
                L.append({"kind": "invoice", "day": x["issued_on"], "name": x["number"] + (", " + name if name else ""), "project": x["project"], "path": x["files"][f], "at": x["id"], "status": x["state"]})
    out = {}
    for x in sorted(L, key=lambda x: (x["day"] or "", x["name"]), reverse=True):
        out.setdefault((x["day"] or "")[:4], {}).setdefault(clients.get(x["project"]) or "", []).append(x)
    return [{"year": y, "clients": [{"client": a, "files": b} for a, b in sorted(C.items(), key=lambda x: x[0].casefold())]} for y, C in out.items()]
