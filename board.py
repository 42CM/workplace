"""Board of a project (from 2.2.0): packages or tasks as cards in five columns.

The column is no field of its own. It follows from the state the package or task has anyway, so board, plan, overview and note always agree.
Dragging a card changes this state, for a task the field "status" of the table aufgabe.
"""
import tasks

COLUMNS = (("open", "Offen"), ("active", "In Arbeit"), ("waiting", "Wartet"), ("done", "Fertig"), ("approved", "Freigegeben"))
OF_STATE = {"offen": "open", "in Arbeit": "active", "wartet": "waiting", "erledigt": "done", "freigegeben": "approved"}
RANK = {"high": 0, "medium": 1, "low": 2, "": 3}


def _sorted(cards):
    return sorted(cards, key=lambda c: (c["position"] or 9999, RANK.get(c["priority"], 3), c["due"] or "9", c["number"]))


def view(k, v):
    """Both boards of a project: {"columns": …, "packages": {column: cards}, "tasks": {column: cards}}."""
    pid, names = v["project"]["id"], {s["id"]: s["name"] for s in v["strands"]}
    out = {"columns": [list(c) for c in COLUMNS], "packages": {c: [] for c, _ in COLUMNS}, "tasks": {c: [] for c, _ in COLUMNS}}
    crit = {}
    for r in k.db.execute("SELECT c.* FROM criterion c JOIN work_package w ON w.id = c.package_id WHERE w.projekt_id = ? AND c.deleted IS NULL ORDER BY c.position, c.created", (pid,)):
        crit.setdefault(r["package_id"], []).append(r["done_on"])
    for a in v["packages"]:
        c = crit.get(a["id"], [])
        out["packages"][a["status"]].append({"id": a["id"], "number": a["number"], "text": a["name"], "person": a["responsible"], "due": a["ends_on"] or "", "priority": a["priority"], "strand": names.get(a["strand_id"], ""),
                                                   "position": a["board_position"], "tasks": [sum(t["done"] for t in a["tasks"]), len(a["tasks"])], "criteria": [sum(1 for x in c if x), len(c)], "waiting_for": a["waiting_for"],
                                                   "blocked": any(b["id"] in a["after"] and b["status"] not in ("done", "approved") for b in v["packages"]) and a["status"] == "open"})
    of = {t["tid"]: a for a in v["packages"] for t in a["tasks"]}
    for r in tasks.rows(k, True, "a.projekt_id = ? AND a.status <> 'entfallen'", (pid,)):
        a = of.get("A-%d" % r["nr"])
        out["tasks"][OF_STATE[r["status"]]].append({"id": "A-%d" % r["nr"], "number": r["nr"], "text": r["text"], "person": ", ".join(tasks.names(r, "does")), "due": r["frist"], "priority": r["priority"],
                                                    "position": r["board_position"], "strand": names.get(a["strand_id"] if a else r["strand_id"], ""), "package": a["name"] if a else "",
                                                    "done_on": (r["erledigt"] or "")[:10], "path": r["pfad"]})
    for kind in ("packages", "tasks"):
        for c in out[kind]:
            out[kind][c] = _sorted(out[kind][c])
    out["tasks"]["done"].sort(key=lambda c: c["done_on"], reverse=True)          # finished tasks add up over the years
    out["more_done"] = max(0, len(out["tasks"]["done"]) - 30)
    out["tasks"]["done"] = out["tasks"]["done"][:30]
    return out


def cards(k, me=()):
    """Open packages of running projects for the board with all tasks (page "Board" and "Heute"). A package with an open task is left out,
    there its tasks stand for it. Read from work_package, nothing is copied. me: names of the user, who has no need to wait for themselves."""
    out = []
    for r in k.db.execute("""SELECT w.id, w.name, w.status, w.starts_on, w.ends_on, w.waiting_for, w.responsible_id, p.name AS project, p.kunde_id FROM work_package w JOIN projekt p ON p.id = w.projekt_id
            WHERE w.deleted IS NULL AND p.geloescht IS NULL AND coalesce(p.paused, 0) = 0 AND w.kind = 'package' AND w.status IN ('open', 'active', 'waiting')
            AND NOT EXISTS (SELECT 1 FROM aufgabe a WHERE a.geloescht IS NULL AND a.status IN ('offen', 'in Arbeit', 'wartet')
                            AND (a.package_id = w.id OR a.package_id IN (SELECT s.id FROM work_package s WHERE s.parent_id = w.id AND s.deleted IS NULL)))
            AND NOT EXISTS (SELECT 1 FROM work_package s WHERE s.parent_id = w.id AND s.deleted IS NULL AND s.kind = 'package' AND s.status IN ('open', 'active', 'waiting'))
            ORDER BY p.name, w.position, w.created"""):
        who = k.name_of("person", r["responsible_id"]) if r["responsible_id"] else ""
        other = who if who and who not in me else ""
        out.append({"id": r["id"], "text": r["name"], "status": r["status"], "due": r["ends_on"] or "", "who": r["waiting_for"] or other if r["status"] == "waiting" else other,
                    "wait": r["status"] == "waiting" or bool(other), "project": r["project"], "kunde": k.name_of("organisation", r["kunde_id"]) if r["kunde_id"] else ""})
    return out


def markdown(b):
    L = []
    for c, title in b["columns"]:
        if b["packages"][c]:
            L.append("- %s: %s" % (title, ", ".join("%d. %s" % (x["number"], x["text"]) for x in b["packages"][c])))
    return L
