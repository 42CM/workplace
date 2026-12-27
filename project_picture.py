"""
Projektbild: One project as four pictures (line plan, matrix, network, relief). Reads the overview of the work (bilanz.py) and the project plan
(project_plan.py) and puts them together for web/project-picture.js. Nothing is estimated here: What is not written down does not appear.

An entry is what has a fixed day: a moment, a talk, a note, a document, a finished task, a reached milestone, a finished package.
A strand is a topic of the project ("Arbeitsstrang"). The user names it at the work package. Entries find their strand
  1. by the choice of the user in the picture, 2. by the work package they belong to, 3. by the words of the packages,
and end up in "Übergreifend" otherwise. The user can change that for every entry.
"""
import re

import project_plan
import project_reports

MAX_STRANDS, MAX_NODES = 5, 18
REST = ("*", "Übergreifend")
LEVELS = [["board", "Gremium"], ["lead", "Leitung"], ["team", "Projektteam"], ["unit", "Fachbereiche"], ["outside", "Außerhalb"]]
TYPES = {"t": "note", "n": "note", "g": "talk", "e": "task"}
# Concern people, money or trouble: never in the presentation (the same list as PRIVATE in web/landmarks.js)
PRIVATE = {"jetty", "rockfall", "barrier", "winter", "fog", "bottle", "well", "key"}
# Words that say nothing about the topic of an entry
_COMMON = {"arbeit", "arbeitspaket", "projekt", "projekte", "erstellen", "fertig", "abstimmung", "besprechung", "termin", "gespräch", "ergebnis", "ergebnisse", "phase",
           "notiz", "führen", "schreiben", "planen", "planung", "prüfen", "vorbereiten", "vorbereitung", "durchführen", "umsetzen", "umsetzung", "weitere", "neuen", "stand"}


def words(text):
    return {w for w in re.findall(r"[^\W\d_]{5,}", str(text or "").lower()) if w not in _COMMON}


def _same(a, b):
    """„Interviews“ and „Interview“ are the same word, „Bericht“ and „Berichtswesen“ as well."""
    n = min(len(a), len(b))
    return n >= 5 and a[:max(5, n - 2)] == b[:max(5, n - 2)]


def strands(v):
    """(strands [id, name], {package id: strand id}). Without strands at the packages: the packages or milestones themselves, as long as there are few."""
    packs = v["packages"]
    named = list(dict.fromkeys(a["strand"] for a in packs if a.get("strand")))
    if named:
        keep = named[:MAX_STRANDS]
        return [[s, s] for s in keep], {a["id"]: a["strand"] if a.get("strand") in keep else REST[0] for a in packs}
    if 1 < len(packs) <= MAX_STRANDS:
        return [[a["id"], a["name"]] for a in packs], {a["id"]: a["id"] for a in packs}
    miles = [m for m in v["milestones"] if any(a["milestone_id"] == m["id"] for a in packs)]
    if 1 < len(miles) <= MAX_STRANDS:
        ids = {m["id"] for m in miles}
        return [[m["id"], m["name"]] for m in miles], {a["id"]: a["milestone_id"] if a["milestone_id"] in ids else REST[0] for a in packs}
    return [], {a["id"]: REST[0] for a in packs}


class _Finder:
    """Finds the strand of a text by words that belong to one strand only."""

    def __init__(self, v, lanes, of):
        self.by, seen = {}, {}
        for lane, name in lanes:
            text = [name] + [x for a in v["packages"] if of[a["id"]] == lane for x in [a["name"], a["result"]] + [t["text"] for t in a["tasks"]]]
            for w in words(" ".join(text)) - words(v["project"]["name"] + " " + v["project"]["kunde"]):
                seen.setdefault(w, set()).add(lane)
        self.by = {w: next(iter(L)) for w, L in seen.items() if len(L) == 1 and not any(_same(w, x) and M != L for x, M in seen.items() if x != w)}

    def __call__(self, text):
        hits = {}
        for w in words(text):
            for x, lane in self.by.items():
                if _same(w, x):
                    hits[lane] = hits.get(lane, 0) + 1
                    break
        best = sorted(hits.values(), reverse=True)
        return max(hits, key=hits.get) if best and (len(best) == 1 or best[0] > best[1]) else ""


def _level(p, client, company):
    """The choice of the user on the page „Team“. Without one: people of the client are „Fachbereiche“, own people and those with a work package „Projektteam“."""
    org = str(p.get("organisation") or "").lower()
    if p.get("level"):
        return p["level"]
    if client and org == client.lower():
        return "unit"
    return "team" if p.get("packages") or company and org == company.lower() else "outside"


def build(v, bilanz, choice, contacts, me="", company="", today=""):
    """v: project_plan.view. bilanz: bilanz.build or None. choice: {entry: {"strand", "hidden"}}. contacts: {name: {"position", "organisation"}}."""
    p, today = v["project"], today or v["today"]
    lanes, of = strands(v)
    find, known = _Finder(v, lanes, of), {x[0] for x in lanes}
    task_of = {t["text"].strip().lower(): of[a["id"]] for a in v["packages"] for t in a["tasks"]}
    meet_of = {(m["start"][:10], m["title"].strip().lower()): of[a["id"]] for a in v["packages"] for m in a["meetings"]}
    entries, seen = [], set()
    mine = str(me or "").strip().lower()

    def add(key, kind, day, text, lane="", people=(), **more):
        key, text = str(key)[:400], str(text or "").strip()
        if not day or not text or day > today or key in seen:
            return
        seen.add(key)
        c = choice.get(key) or {}
        lane = c.get("strand") or lane
        entries.append(dict({"key": key, "type": kind, "iso": day, "t": text, "lane": lane if lane in known or lane == REST[0] else find(text) or REST[0],
                             "own": bool(c.get("strand")), "hidden": bool(c.get("hidden")) or not more.get("shown", True), "kept": bool(c.get("hidden")), "who": [n for n in people if n and n.lower() != mine]}, **more))

    # What the plan says
    for m in v["milestones"]:
        L = sorted({of[a["id"]] for a in v["packages"] if a["milestone_id"] == m["id"]} - {REST[0]}, key=[x[0] for x in lanes].index)
        m["lanes"] = L
        add("plan:" + m["id"], "mark", m["reached_on"], m["name"], L[0] if L else "", [m["decided_by"]], k="milestone", w=3, lanes=L)
    for a in v["packages"]:
        if a["status"] in ("done", "approved"):
            add("plan:" + a["id"], "mark", a["done_on"] or a["approved_on"], a["name"], of[a["id"]], [a["responsible"]] + a["members"], k="package", w=2)
        for m in a["meetings"]:
            add("meeting:" + m["id"], "talk", m["start"][:10], m["title"], of[a["id"]])
    goals = []
    for g in v["goals"]:
        L = [of[x] for x in g["packages"] if of[x] != REST[0]]
        state = project_reports.goal_state(g, _reached)
        goals.append({"id": g["id"], "t": g["text"], "s": state, "done": state == "erreicht", "due": g["due_on"] or "", "lane": max(set(L), key=L.count) if L else REST[0]})
    for x in v["log"]:
        if x["kind"] == "decision" and x["status"] == "closed":
            add("log:" + x["id"], "mark", x["confirmed_on"] or x["recorded_on"], x["text"], "", [x["owner"]], k="fork", w=3, shown=bool(x["shown"]))
        elif x["kind"] == "change" and x["confirmed_on"]:
            add("log:" + x["id"], "mark", x["confirmed_on"], x["text"], "", [x["owner"]], k="compass", w=2, shown=bool(x["shown"]))

    # What the notes say
    B = bilanz or {}
    nr = next((i for i, x in enumerate(B.get("proj") or []) if x.get("n") == p["name"]), -1)
    if nr >= 0:
        who = lambda L: [B["leute"][i] for i in L]
        said = {(e["iso"], e["t"].lower()) for e in entries}
        for m in B["marks"]:
            if m[1] == nr and len(m) <= 13 and (m[0], m[3].lower()) not in said:       # those with 14 fields come out of the plan, see above
                add("mark:" + m[5], "mark", m[0], m[3], "", who(m[8]), k=m[2], w=m[6], rel=m[4], priv=m[2] in PRIVATE)
        for d, i, art, text, rel, people in B["items"]:
            if i == nr and art in TYPES:
                t = text.strip().lower()
                if art == "g" and (d, t) in meet_of:        # the note replaces the bare appointment
                    entries[:] = [e for e in entries if not (e["key"].startswith("meeting:") and (e["iso"], e["t"].lower()) == (d, t))]
                add("%s:%s|%s|%s" % (art, rel, d, text if art == "e" else ""), TYPES[art], d, text, task_of.get(t) or meet_of.get((d, t)) or "", who(people), rel=rel)
        for d in B["docs"]:
            if d["p"] == nr:
                add("doc:" + d["r"], "doc", d["d"], d["t"], rel=d["r"], x=d["x"])
    entries.sort(key=lambda e: (e["iso"], e["key"]))
    if not lanes or any(e["lane"] == REST[0] for e in entries) or any(g["lane"] == REST[0] for g in goals) or any(not m["lanes"] for m in v["milestones"] if not m["reached_on"]) \
            or any((choice.get("log:" + x["id"]) or {}).get("strand") == REST[0] for x in v["log"]):
        lanes = lanes + [[REST[0], REST[1] if lanes else p["name"]]]

    # Open risks and questions of the log
    hints = []
    for x in v["log"]:
        if x["kind"] in ("risk", "question") and x["status"] != "closed":
            key = "log:" + x["id"]
            lane = (choice.get(key) or {}).get("strand") or find(x["text"] + " " + x["action"])
            hints.append({"id": x["id"], "key": key, "kind": x["kind"], "t": x["text"], "action": x["action"], "due": x["due_on"] or "", "owner": x["owner"], "iso": min(x["recorded_on"], today),
                          "lane": lane if lane in {i for i, _ in lanes} else lanes[-1][0], "shown": bool(x["shown"])})

    # People: everybody of the project, then those who stand in most entries
    team, count = {x["name"]: x for x in v["people"]}, {}
    for e in entries:
        for n in e["who"]:
            count[n] = count.get(n, 0) + 1
    names = sorted((n for n in {**team, **count} if n.lower() != mine), key=lambda n: (-count.get(n, 0), n not in team, n))
    people = []
    for n in names[:MAX_NODES]:
        x = team.get(n) or dict(contacts.get(n) or {})
        people.append({"name": n, "role": x.get("role") or x.get("position") or "", "level": _level(x, p["kunde"], company), "org": x.get("organisation") or ""})
    keep = {x["name"]: i for i, x in enumerate(people)}
    level = {n: _level(team.get(n) or contacts.get(n) or {}, p["kunde"], company) for n in names}
    for e in entries:
        e["levels"] = sorted({level[n] for n in e["who"]}, key=[x[0] for x in LEVELS].index) or ["team"]
        e["people"] = sorted(keep[n] for n in e["who"] if n in keep)
    s = v["summary"]
    first = min([e["iso"] for e in entries] + [x for x in [s["starts_on"]] if x and x < today] or [today])
    ahead = [{"id": m["id"], "t": m["name"], "due": m["due_on"], "first": m["original_due_on"] if m["original_due_on"] and m["original_due_on"] != m["due_on"] else "", "lanes": m["lanes"] or [REST[0]]}
             for m in v["milestones"] if not m["reached_on"] and m["due_on"]]
    # Whoever the texts could name, also people outside the project and the user: the presentation puts their role there
    said = " ".join([p["name"]] + [str(t or "") for x in v["log"] for t in (x["text"], x["action"], x["owner"])] + [x["t"] for x in entries + ahead + goals] + [n for _, n in lanes])
    named = [n for n in {*names, *contacts, *([me.strip()] if me else [])} if len(n) > 1 and n.split()[-1] in said]
    roles = {n: (team.get(n) or {}).get("role") or (team.get(n) or contacts.get(n) or {}).get("position") or "" for n in named}
    return {"name": p["name"], "client": p["kunde"], "phase": p["phase"], "today": today, "start": first, "end": max([x["due"] for x in ahead] + [s["ends_on"] or "", today]),
            "lanes": lanes, "named": any(a.get("strand") for a in v["packages"]), "strands": [x for x in lanes if x[0] != REST[0]], "rest": list(REST), "levels": LEVELS, "entries": entries, "ahead": ahead, "goals": goals, "hints": hints,
            "people": people, "more_people": max(0, len(names) - len(people)), "decision": v["decision"], "decision_shown": project_plan.next_decision(v, True), "texts": sorted(named, key=len, reverse=True), "roles": roles, "empty": not (entries or ahead or goals)}


def _reached(i):
    return project_plan.reached(i)
