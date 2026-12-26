"""Change request and final report of a project (from 2.1.17). Pure functions: a plan (project_plan.view) goes in, blocks for the
preview and the Word file come out, in the form described in offer.blocks().

The final report goes to the client: no fee, no days worked, no risks, and lessons only when somebody switched them on.
"""
import datetime as dt

import offer
from offer import day, days, money, num

QUESTIONS = (("goal_answer", "Wurden die Ziele erreicht?"), ("effect_answer", "Was hat sich dadurch verändert?"),
             ("economy_answer", "Stehen Aufwand und Nutzen in einem guten Verhältnis?"), ("lasting_answer", "Was bleibt nach dem Projekt bestehen?"))
KINDS = {"interim": "Zwischenbericht", "final": "Abschlussbericht", "follow_up": "Nachbetrachtung"}


def _head(v, sender, title, lines):
    left = [x for x in (v["project"]["kunde"], v["plan"].get("contact")) if x]
    return [["two", left, [x for x in (sender.get("name"), sender.get("company")) if x] + lines], ["title", title], ["subtitle", v["project"]["name"]]]


def change_request(v, entry, sender, today=None):
    """An addition to the order for one change of the log: what, why, days and price. Follows the calculation of the accepted offer."""
    c = (v["accepted"] or {}).get("costs") or v["costs"]
    extra, cents = entry["extra_days"], entry["extra_cents"]
    if cents is None and extra and c["rate"]:
        cents = offer.whole(offer._dec(extra) * c["rate"])
    ref = (v["accepted"] or {}).get("number") or v["plan"].get("order_number")
    B = _head(v, sender, "Änderungsantrag", ["Änderung %d" % entry["number"], day((today or dt.date.today()).isoformat())])
    if ref:
        B.append(["p", "Zum Angebot %s." % ref if v["accepted"] else "Auftragsnummer: %s" % ref])
    B += [["h1", "Änderung"], ["p", entry["text"]]]
    if entry["action"]:
        B += [["h1", "Umsetzung"], ["p", entry["action"]]]
    B.append(["h1", "Auswirkung"])
    facts = [["Aufwand", ("%s zusätzlich" if extra > 0 else "%s weniger") % days(abs(extra)) if extra else "unverändert" if extra == 0 else ""]]
    if cents is not None:
        vat = offer.whole(offer._dec(cents) * offer._dec(c["vat_percent"]) / 100)
        facts += [["Preis netto", money(cents)]] + ([["Umsatzsteuer %s %%" % num(c["vat_percent"]), money(vat)], ["Preis gesamt", money(cents + vat)]] if vat else [])
    if entry["due_on"]:
        facts.append(["Entscheidung bis", day(entry["due_on"])])
    B.append(["facts", [x for x in facts if x[1]]])
    if extra is None:
        B.append(["gap", "Die Auswirkung auf die Tage fehlt noch."])
    if cents is None and extra != 0:
        B.append(["gap", "Der Preis fehlt noch."])
    B += [["p", "Alle übrigen Vereinbarungen bleiben unverändert. Die Arbeiten beginnen nach der Bestätigung."], ["sign", "Ort, Datum, Auftragnehmer", "Ort, Datum, Auftraggeber"]]
    return B


def goal_state(g, reached):
    """One line per goal: reached, open, or nothing measured yet."""
    I = [i for i in g["indicators"] if i["target"] is not None]
    if not I or not any(i["values"] for i in I):
        return "noch nicht gemessen"
    return "erreicht" if all(reached(i) for i in I) else "teilweise erreicht" if any(reached(i) for i in I) else "noch nicht erreicht"


def interim_title(ev):
    """Name of an interim report. The period tells several of them apart."""
    p = " bis ".join(day(ev[f]) for f in ("period_from", "period_to") if ev.get(f))
    return KINDS["interim"] + (" " + p if p else " vom " + day(ev["evaluated_on"]) if ev.get("evaluated_on") else "")


def of_period(v, a, b):
    """The same plan as it concerns a period: values up to its end, and what was finished, reached and decided in it."""
    a, b = a or "", b or "9"
    into, done = (lambda d: bool(d) and a <= d <= b), lambda p: p["status"] in ("done", "approved") and (p["done_on"] or p["approved_on"] or "") <= b
    return dict(v, goals=[dict(g, indicators=[dict(i, values=[w for w in i["values"] if w["measured_on"] <= b]) for i in g["indicators"]]) for g in v["goals"]],
                packages=[p if done(p) else dict(p, status="active") for p in v["packages"] if not done(p) or into(p["done_on"] or p["approved_on"]) or not (p["done_on"] or p["approved_on"])],
                milestones=[m if m["reached_on"] and m["reached_on"] <= b else dict(m, reached_on=None) for m in v["milestones"] if not m["reached_on"] or m["reached_on"] >= a],
                log=[x for x in v["log"] if x["kind"] == "decision" and into(x["confirmed_on"] or x["recorded_on"])])


def final_report(v, ev, sender, reached, today=None):
    """Goals with measured values, results, milestones, decisions and the answers of the evaluation. An interim report comes from the same data."""
    ev = ev or {}
    interim = ev.get("kind") == "interim"
    if interim and (ev.get("period_from") or ev.get("period_to")):
        v = of_period(v, ev.get("period_from"), ev.get("period_to"))
    when = ev.get("evaluated_on") or (today or dt.date.today()).isoformat()
    B = _head(v, sender, KINDS[ev.get("kind") or "final"], ["Stand " + day(when)] + (["Zeitraum " + " bis ".join(day(ev[f]) for f in ("period_from", "period_to") if ev.get(f))] if interim and (ev.get("period_from") or ev.get("period_to")) else []))
    if v["plan"].get("background") or v["plan"].get("objective"):
        B.append(["h1", "Ausgangslage und Ziel"])
        B += [["p", v["plan"][f]] for f in ("background", "objective") if v["plan"].get(f)]
    B.append(["h1", "Ziele und Messwerte"])
    rows = []
    for g in v["goals"]:
        for i in g["indicators"] or [None]:
            u = " " + i["unit"] if i and i["unit"] else ""
            val = lambda x: num(x) + u if x is not None else "–"
            last = i["values"][-1] if i and i["values"] else None
            rows.append([g["text"] + ("\n" + i["name"] if i and i["name"] else ""), val(i["baseline"]) if i else "–", val(i["target"]) if i else "–",
                         "%s\n%s" % (val(last["value"]), day(last["measured_on"])) if last else "–", goal_state(dict(g, indicators=[i] if i else []), reached)])
    B.append(["table", ["Ziel und Messgröße", "Ausgangswert", "Zielwert", "Letzter Wert", "Stand"], rows, 0, [1, 2, 3]] if rows else ["gap", "Es gibt noch keine Ziele."])
    done = [a for a in v["packages"] if a["status"] in ("done", "approved")]
    rest = [a for a in v["packages"] if a not in done and not a["optional"]]
    if done:
        B += [["h1", "Ergebnisse"], ["table", ["Arbeitspaket", "Ergebnis", "Fertig am"], [[a["name"], a["result"] or "–", day(a["done_on"] or a["approved_on"]) or "–"] for a in done], 0, [2]]]
    if rest:
        B.append(["p", "Noch nicht abgeschlossen: %s." % ", ".join(a["name"] for a in rest)])
    if v["milestones"]:
        B += [["h1", "Meilensteine"], ["table", ["Meilenstein", "Geplant", "Erreicht"], [[m["name"], day(m["original_due_on"] or m["due_on"]) or "–", day(m["reached_on"]) or "offen"] for m in v["milestones"]], 0, [1, 2]]]
    dec = [x for x in v["log"] if x["kind"] == "decision" and x["status"] == "closed"]
    if dec:
        B += [["h1", "Entscheidungen"], ["table", ["Datum", "Entscheidung"], [[day(x["confirmed_on"] or x["recorded_on"]), x["text"]] for x in sorted(dec, key=lambda x: x["confirmed_on"] or x["recorded_on"])], 0, []]]
    for f, q in QUESTIONS:
        if ev.get(f) or not interim:            # an interim report shows only what somebody answered
            B += [["h1", q], ["p", ev[f]] if ev.get(f) else ["gap", "Antwort fehlt noch."]]
    if ev.get("show_lessons") and ev.get("lessons_answer"):
        B += [["h1", "Erfahrungen aus dem Projekt"], ["p", ev["lessons_answer"]]]
    return B


def review_facts(v, reached):
    """What the plan already knows about each question, in short sentences for the page „Auswertung“. Nothing is judged."""
    out = {f: [] for f, _ in QUESTIONS}
    G = [(g, goal_state(g, reached)) for g in v["goals"]]
    if G:
        out["goal_answer"].append("%d von %s erreicht." % (sum(s == "erreicht" for _, s in G), "1 Ziel" if len(G) == 1 else "%d Zielen" % len(G)))
    out["goal_answer"] += ["%s: %s." % (g["text"], s) for g, s in G]
    for g in v["goals"]:
        for i in g["indicators"]:
            if g["level"] != "output" and len(i["values"]) + (i["baseline"] is not None) > 1:
                first = i["baseline"] if i["baseline"] is not None else i["values"][0]["value"]
                out["effect_answer"].append("%s: von %s auf %s%s." % (i["name"] or g["text"], num(first), num(i["values"][-1]["value"]), " " + i["unit"] if i["unit"] else ""))
    late = [m for m in v["milestones"] if m["reached_on"] and (m["original_due_on"] or m["due_on"]) and m["reached_on"] > (m["original_due_on"] or m["due_on"])]
    met = [m for m in v["milestones"] if m["reached_on"]]
    if met:
        out["economy_answer"].append("%s, davon %d später als geplant." % ("1 Meilenstein erreicht" if len(met) == 1 else "%d Meilensteine erreicht" % len(met), len(late)))
    if v["plan"].get("client_budget_cents"):
        out["economy_answer"].append("Projektbudget des Kunden: %s." % money(v["plan"]["client_budget_cents"]))
    out["lasting_answer"] += ["Offene Frage: " + x["text"] for x in v["log"] if x["kind"] == "question" and x["status"] != "closed"]
    return out


def own_facts(v):
    """The own effort, for the lessons only. Never part of a document for the client."""
    ef = v["effort"]
    out = ["Geplant oder vereinbart: %s, geleistet: %s." % (days(ef["agreed"]), days(ef["spent"]))] if ef["spent"] and ef["agreed"] else []
    out += ["„%s“ hat %s gebraucht, geplant waren %s." % (r["name"], days(r["spent"]), num(r["planned"])) for r in ef["rows"] if r["planned"] and r["spent"] > r["planned"]]
    n = [x for x in v["log"] if x["kind"] == "change"]
    return out + (["%s im Logbuch, davon %d bestätigt." % ("1 Änderung" if len(n) == 1 else "%d Änderungen" % len(n), sum(bool(x["confirmed_on"]) for x in n))] if n else [])
