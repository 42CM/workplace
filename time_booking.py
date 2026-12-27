"""Booking of hours (from 2.3.0), the page "Reporting" of a project.

A booking belongs to a package or a category, on the lowest level. That is the same list the offer and the board use, so nothing has to be
mapped. Whole minutes are stored, the rounding agreed in the contract is applied once, when the time is entered, and shown right away.
What a booking is worth follows from the rates of its contract on that day and is calculated here only.
The functions take an open kern.Kern as first argument and never import kern.
"""
import datetime as dt
import re

import contracts
import offer
import project_basics as basics

DAY_MINUTES = 1440
WORDS = {"ein": 1, "eine": 1, "einen": 1, "einem": 1, "einer": 1, "one": 1, "a": 1, "an": 1, "zwei": 2, "two": 2, "drei": 3, "three": 3, "vier": 4, "four": 4, "fünf": 5, "five": 5,
         "sechs": 6, "six": 6, "sieben": 7, "seven": 7, "acht": 8, "eight": 8, "neun": 9, "nine": 9, "zehn": 10, "ten": 10, "elf": 11, "zwölf": 12, "fünfzehn": 15, "zwanzig": 20,
         "dreißig": 30, "thirty": 30, "vierzig": 40, "fünfundvierzig": 45, "fünfzig": 50,
         "halbe": .5, "halben": .5, "halber": .5, "half": .5, "anderthalb": 1.5, "eineinhalb": 1.5, "zweieinhalb": 2.5, "dreieinhalb": 3.5, "viereinhalb": 4.5, "fünfeinhalb": 5.5,
         "viertel": .25, "dreiviertel": .75}
WEEKDAYS = (("montag", "monday"), ("dienstag", "tuesday"), ("mittwoch", "wednesday"), ("donnerstag", "thursday"), ("freitag", "friday"), ("samstag", "saturday"), ("sonntag", "sunday"))
_NUMBER = r"\d+(?:[.,]\d+)?|" + "|".join(sorted(WORDS, key=len, reverse=True))
_CLOCK = r"(\d{1,2})(?:[:.](\d{2}))?"


def _rows(k, sql, *args):
    return [dict(r) for r in k.db.execute(sql, args)]


def _number(s):
    s = s.casefold()
    return WORDS[s] if s in WORDS else float(s.replace(",", "."))


# ------------------------------------------------------------------ reading what people enter
def minutes_in(text, per_day=basics.MINUTES_PER_DAY):
    """„1:30“, „1,5 h“, „90 min“, „1 Std 20 min“, „halber Tag“, „1,5“ (hours) → minutes. None when it is no duration."""
    s = re.sub(r"\s+", " ", str(text or "")).strip().casefold()
    m = re.fullmatch(r"(\d{1,2}):(\d{2})(?: ?(?:h|std\.?|stunden?|hours?))?", s)
    if m:
        return int(m[1]) * 60 + int(m[2]) if int(m[2]) < 60 else None
    if re.fullmatch(r"\d+(?:[.,]\d+)?", s):
        return int(offer.whole(offer._dec(s.replace(",", ".")) * 60)) or None
    n, span = _find_duration(s, per_day)
    return n if n and not (s[:span[0]] + s[span[1]:]).strip(" ,.") else None


def _find_duration(s, per_day):
    """First duration in a text and where it stands."""
    unit = r"(stunden?|std\.?|h\b|hours?|minuten?|min\.?|minutes?|(?:arbeits)?tage?n?\b|days?)"
    pat = re.compile(r"(?<![\w.,:])(?:(%s) (?=dreiviertel|viertel|halbe|half))?(%s) ?(?:an? )?%s" % (_NUMBER, _NUMBER, unit))
    total, cut, pos = 0.0, None, 0
    while True:
        m = pat.search(s, pos)
        if not m or (cut and s[cut[1]:m.start()].strip(" ,") not in ("", "und", "and")):
            break
        n = _number(m[2])
        if m[1] and _number(m[1]) != 1:          # „zwei viertel Stunden“, but not „eine halbe Stunde“
            n *= _number(m[1])
        u = m[3]
        total += n * (per_day if re.match(r"arb|tag|day", u) else 1 if u.startswith("m") else 60)
        cut, pos = (cut[0] if cut else m.start(), m.end()), m.end()
        if u.startswith("m"):
            break
    if not cut:
        m = re.search(r"(?<!\d)(\d{1,2}):(\d{2}) ?(?:h\b|std\.?|stunden?|hours?)", s)
        return (int(m[1]) * 60 + int(m[2]), m.span()) if m else (None, (0, 0))
    return int(offer.whole(total)) or None, cut


def understand(text, places, people=(), today=None, per_day=basics.MINUTES_PER_DAY):
    """One spoken or typed sentence → the fields of a booking, without the AI. Only fills the form, a person books.
    places: [(id, name, name of the parent)] of everything that can be booked on. Returns what was understood; missing parts stay out."""
    today = today or dt.date.today()
    s = " " + re.sub(r"\s+", " ", str(text or "")).strip().rstrip(".") + " "
    fold = str.casefold if len(s.casefold()) == len(s) else str.lower       # „ß“ folds to two letters, the positions have to fit
    out, low = {}, fold(s)

    def cut(a, b):
        nonlocal s, low
        s = s[:a] + " " + s[b:]
        low = fold(s)
    m = re.search(r"\b(?:nicht|not) (?:abrechenbar|billable)\b", low)
    if m:
        out["billable"] = 0
        cut(*m.span())
    m = re.search(r"\b(vorgestern|gestern|heute|yesterday|today)\b", low)
    if m:
        out["worked_on"] = (today - dt.timedelta(days={"vorgestern": 2, "gestern": 1, "yesterday": 1}.get(m[1], 0))).isoformat()
        cut(*m.span())
    m = re.search(r"\b(?:am |on )?(\d{1,2})\.(\d{1,2})\.(\d{4}|\d{2})?(?!\d)", low)
    if m and "worked_on" not in out:
        try:
            y = int(m[3]) + (2000 if len(m[3]) == 2 else 0) if m[3] else today.year
            d = dt.date(y, int(m[2]), int(m[1]))
            out["worked_on"] = (d if m[3] or d <= today else d.replace(year=y - 1)).isoformat()
            cut(*m.span())
        except ValueError:
            pass
    for i, names in enumerate(WEEKDAYS):
        m = re.search(r"\b(?:am |on |letzten |last )*(?:%s)\b" % "|".join(names), low)
        if m and "worked_on" not in out:
            out["worked_on"] = (today - dt.timedelta(days=(today.weekday() - i) % 7)).isoformat()
            cut(*m.span())
    m = re.search(r"\b(?:von |from )?%s ?(?:uhr )?(?:bis|to|until|-|–) ?%s ?(uhr\b)?" % (_CLOCK, _CLOCK), low)
    if m and (m[5] or m[2] or m[4] or m[0].strip().startswith(("von", "from"))) and int(m[1]) < 24 and int(m[3]) <= 24 and int(m[2] or 0) < 60 and int(m[4] or 0) < 60:
        out["start"], out["end"] = "%02d:%02d" % (int(m[1]), int(m[2] or 0)), "%02d:%02d" % (int(m[3]) % 24, int(m[4] or 0))
        cut(*m.span())
    else:
        n, span = _find_duration(low, per_day)
        if n:
            out["minutes"] = n
            cut(*span)
    for name in sorted(people, key=len, reverse=True):
        i = low.find(fold(name))
        if i >= 0:
            out["person"] = name
            cut(i, i + len(name))
            break
    best = _best_place(low, places)
    if best:
        out["package_id"] = best[0]
        i = low.find(fold(best[1]))
        if i >= 0:
            cut(i, i + len(best[1]))
    s = re.sub(r"(?i)\b(?:vormittags?|nachmittags?|morgens?|abends?|mittags?|früh|this morning|this afternoon|am|an|für|for|on|bei|gearbeitet|gebucht|buche|ich habe|habe)\b", " ", s)
    s = re.sub(r"\s+", " ", s).strip(" ,.:;-–")
    if len(s) > 2:
        out["activity"] = s[0].upper() + s[1:]
    return out


def _best_place(low, places):
    """The place whose name appears in the text: the longest complete name, otherwise the one most of whose words appear."""
    full = [p for p in places if len(p[1]) > 2 and re.search(r"(?<!\w)%s(?!\w)" % re.escape(p[1].casefold()), low)]
    if full:
        top = max(len(p[1]) for p in full)
        full = [p for p in full if len(p[1]) == top]
        if len(full) > 1:               # „Betrieb“ exists below two packages: the name above decides
            full = [p for p in full if p[2] and p[2].casefold() in low] or full
        return full[0] if len(full) == 1 else None
    words, best = set(re.findall(r"\w{4,}", low)), []
    for p in places:
        mine = [w for w in re.findall(r"\w{4,}", p[1].casefold())]
        hit = sum(any(w == x or (len(w) > 5 and (x.startswith(w[:-1]) or w.startswith(x) and len(x) > 5)) for x in words) for w in mine)
        if mine and hit / len(mine) > .5:
            best.append((hit / len(mine), hit, p))
    best.sort(key=lambda x: (-x[0], -x[1]))
    return best[0][2] if best and (len(best) == 1 or best[0][:2] != best[1][:2]) else None


def rounded(minutes, step):
    """To the nearest step of the contract, at least one step. Half a step counts upwards."""
    return minutes if step <= 1 else max(step, int((minutes + step / 2) // step) * step)


def _clock(k, s):
    m = re.fullmatch(r"(\d{1,2})[:.]?(\d{2})", str(s or "").strip())
    if not m or int(m[1]) > 23 or int(m[2]) > 59:
        raise k.Error("Uhrzeit bitte als 09:30 eintragen.")
    return "%02d:%02d" % (int(m[1]), int(m[2]))


def values(k, package, d, today=None):
    """The entered fields of a booking, checked and turned into the columns of time_entry. Returns (values, note for people)."""
    c, note, out = (contracts.of_package(k, package) if package else None) or {}, "", {f: d[f] for f in ("person_id", "activity", "billable", "rate_id", "termin_id") if f in d}
    today, step, per_day = today or dt.date.today().isoformat(), c.get("rounding_minutes") or 15, c.get("minutes_per_day") or basics.MINUTES_PER_DAY
    day = str(d.get("worked_on") or today)[:10]
    try:
        day = dt.date.fromisoformat(day).isoformat()
    except ValueError:
        raise k.Error("Datum: Datum nicht lesbar (%s)" % day)
    if day > today:
        raise k.Error("Gebucht wird, was schon geleistet ist. Der %s liegt in der Zukunft." % offer.day(day))
    if d.get("start") or d.get("end"):
        a, b = _clock(k, d.get("start")), _clock(k, d.get("end"))
        first = dt.datetime.fromisoformat(day + "T" + a)
        last = dt.datetime.fromisoformat(day + "T" + b)
        if last <= first:               # over midnight: the booking belongs to the day it began
            last += dt.timedelta(days=1)
        real = int((last - first).total_seconds() // 60)
        out.update(started_at=first.isoformat(timespec="minutes"), ended_at=last.isoformat(timespec="minutes"))
    else:
        x = d.get("minutes")
        real = x if isinstance(x, int) and not isinstance(x, bool) else minutes_in(x, per_day)
        out.update(started_at=None, ended_at=None)
        if not real or real < 1:
            raise k.Error("Bitte die Dauer eintragen, zum Beispiel 1:30, 1,5 oder 90 min.")
    if real > DAY_MINUTES:
        raise k.Error("Eine Buchung umfasst höchstens 24 Stunden.")
    n = rounded(real, step)
    if n != real:
        note = "Auf %s gerundet, wie im Auftrag vereinbart." % hours(n)
    out.update(worked_on=day, minutes=n)
    return out, note


def hours(minutes):
    """90 → „1:30 Std.“"""
    return "%d:%02d Std." % divmod(int(minutes or 0), 60)


def quantity(minutes, unit, per_day):
    """Minutes as number of hours or days with four decimals, the number that also stands in the invoice."""
    return float((offer._dec(minutes) / (60 if unit == "hour" else per_day)).quantize(offer.Decimal("0.0001"), rounding=offer.ROUND_HALF_UP))


# ------------------------------------------------------------------ reading
def places(k, pid):
    """Everything that can be booked on, in the order of the plan: packages and categories, on the lowest level."""
    L = _rows(k, "SELECT id, name, parent_id, kind, contract_id, status, position FROM work_package WHERE projekt_id = ? AND deleted IS NULL ORDER BY kind = 'category', position, created", pid)
    kids = {}
    for a in L:
        kids.setdefault(a["parent_id"], []).append(a)
    out = []
    for a in kids.get(None, []):
        for x in kids.get(a["id"]) or [a]:
            out.append({"id": x["id"], "name": x["name"], "top": a["id"], "top_name": a["name"], "sub": x is not a, "kind": a["kind"], "status": x["status"], "contract_id": x["contract_id"] or a["contract_id"]})
    return out


def enrich(k, v):
    """Adds to every booking of the plan its contract, rate, value and whether it stands in an invoice."""
    rates, day = {}, {c["id"]: c["minutes_per_day"] for c in _rows(k, "SELECT id, minutes_per_day FROM contract WHERE projekt_id = ?", v["project"]["id"])}
    where = {p["id"]: p for p in places(k, v["project"]["id"])}
    main = contracts.main(k, v["project"]["id"])
    bills = {r["id"]: r for r in _rows(k, "SELECT l.id, i.id AS invoice, i.number, i.status FROM invoice_line l JOIN invoice i ON i.id = l.invoice_id JOIN contract c ON c.id = i.contract_id WHERE c.projekt_id = ? AND l.deleted IS NULL AND i.deleted IS NULL", v["project"]["id"])}
    for t in v["entries"]:
        p = where.get(t["package_id"]) or {}
        cid = p.get("contract_id") or (main or {}).get("id")
        if cid not in rates:
            rates[cid] = contracts.rates_of(k, cid) if cid else []
        r = contracts.pick_rate(rates[cid], t["person_id"], t["worked_on"], t["rate_id"])
        per_day = day.get(cid) or basics.MINUTES_PER_DAY
        b = bills.get(t["invoice_line_id"]) or {}
        t.update(contract_id=cid, top=p.get("top") or t["package_id"], top_name=p.get("top_name") or t["package"], rate=r and {f: r[f] for f in ("id", "label", "unit", "cents")},
                 cents=offer.whole(offer._dec(quantity(t["minutes"], r["unit"], per_day)) * r["cents"]) if r and t["billable"] else 0,
                 invoice=b.get("invoice") or "", invoice_number=b.get("number") or "", invoice_status=b.get("status") or "")
    return v


def look(v, day="", person="", today=None):
    """The week and the month around a day for the page: minutes per place and day, per person, and the sums. person: name, "" is everybody."""
    today = today or v.get("today") or dt.date.today().isoformat()
    try:
        d = dt.date.fromisoformat(day)
    except (TypeError, ValueError):
        d = dt.date.fromisoformat(today)
    first = d - dt.timedelta(days=d.weekday())
    week = [(first + dt.timedelta(days=i)).isoformat() for i in range(7)]
    month, out = d.isoformat()[:7], {}
    mine = [t for t in v["entries"] if not person or t["person"] == person]

    def table(L, columns, key):
        rows = {}
        for t in L:
            r = rows.setdefault(t["package_id"], {"id": t["package_id"], "name": t["package"], "top": t["top_name"] if t["top"] != t["package_id"] else "", "cells": [0] * len(columns), "minutes": 0, "billable": 0, "cents": 0})
            r["cells"][columns.index(key(t))] += t["minutes"]
            r["minutes"] += t["minutes"]
            r["billable"] += t["minutes"] if t["billable"] else 0
            r["cents"] += t["cents"]
        L = sorted(rows.values(), key=lambda r: ((r["top"] or r["name"]).casefold(), r["name"].casefold()))
        return {"rows": L, "columns": columns, "sums": [sum(r["cells"][i] for r in L) for i in range(len(columns))], "minutes": sum(r["minutes"] for r in L), "billable": sum(r["billable"] for r in L), "cents": sum(r["cents"] for r in L)}
    in_month = [t for t in mine if t["worked_on"][:7] == month]
    people = sorted({t["person"] or "" for t in in_month})
    out["week"] = table([t for t in mine if t["worked_on"] in week], week, lambda t: t["worked_on"])
    out["month"] = dict(table(in_month, people, lambda t: t["person"] or ""), month=month)
    out["entries"] = [t["id"] for t in mine if t["worked_on"] in week]
    out.update(day=d.isoformat(), person=person, people=sorted({t["person"] for t in v["entries"] if t["person"]}))
    return out


def unbooked(v, today=None, now=None):
    """Appointments of the last 14 days without a booking. Only a hint: an appointment never books itself."""
    today = dt.date.fromisoformat(today) if today else dt.date.today()
    now, have, out = now or dt.datetime.now().isoformat(timespec="minutes"), {t["termin_id"] for t in v["entries"]}, []
    at = {t["started_at"][:16] for t in v["entries"] if t["started_at"]}         # booked by hand or from a suggestion for exactly this time
    for m, a in [(m, a) for a in v["packages"] for m in a["meetings"]] + [(m, None) for m in v["meetings"]]:
        if len(m["start"]) < 16 or not m["end"] or m["id"] in have or m["start"][:16] in at or m["end"][:16] > now[:16] or m["start"][:10] < (today - dt.timedelta(days=14)).isoformat():
            continue
        n = int((dt.datetime.fromisoformat(m["end"][:16]) - dt.datetime.fromisoformat(m["start"][:16])).total_seconds() // 60)
        if 0 < n <= DAY_MINUTES:
            out.append({"id": m["id"], "title": m["title"], "day": m["start"][:10], "start": m["start"][11:16], "end": m["end"][11:16], "minutes": n, "package_id": a["id"] if a else ""})
    return sorted(out, key=lambda x: (x["day"], x["start"]), reverse=True)[:12]


def overlaps(v, entry):
    """Other bookings of the same person at the same time, for a hint."""
    t = next((t for t in v["entries"] if t["id"] == entry), None)
    if not t or not t["started_at"] or not t["person_id"]:
        return []
    return [x for x in v["entries"] if x is not t and x["person_id"] == t["person_id"] and x["started_at"] and x["started_at"] < t["ended_at"] and t["started_at"] < x["ended_at"]]
