"""Board of a project (from 2.2.0): packages or tasks as cards in five columns.

The column is no field of its own. It follows from the state the package or task has anyway, so board, plan, overview and note always agree.
Dragging a card changes this state. For a task "finished" means the check mark of its line in the note; the server sets it there.
"""
COLUMNS = (("open", "Offen"), ("active", "In Arbeit"), ("waiting", "Wartet"), ("done", "Fertig"), ("approved", "Freigegeben"))
TASK_FIELDS = ("state", "board_position", "priority")          # what the board itself keeps for a task (table aufgabe)
RANK = {"high": 0, "medium": 1, "low": 2, "": 3}


def package_column(a):
    return "waiting" if a["waiting"] and a["status"] in ("open", "active") else a["status"]


def task_column(status, state, column):
    """status and column come from the note, state from the board. "hold" is the column "Wartet" of the list of all tasks."""
    if status == "erledigt":
        return "approved" if state == "approved" else "done"
    if state in ("open", "active", "waiting"):
        return state
    return "waiting" if column == "hold" else "open"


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
        out["packages"][package_column(a)].append({"id": a["id"], "number": a["number"], "text": a["name"], "person": a["responsible"], "due": a["ends_on"] or "", "priority": a["priority"], "strand": names.get(a["strand_id"], ""),
                                                   "position": a["board_position"], "tasks": [sum(t["done"] for t in a["tasks"]), len(a["tasks"])], "criteria": [sum(1 for x in c if x), len(c)], "waiting_for": a["waiting_for"],
                                                   "blocked": any(b["id"] in a["after"] and b["status"] not in ("done", "approved") for b in v["packages"]) and a["status"] == "open"})
    of = {t["tid"]: a for a in v["packages"] for t in a["tasks"]}
    direct = {r[0]: r[1] for r in k.db.execute("SELECT aufgabe_nr, strand_id FROM task_strand")}
    for r in k.db.execute("SELECT a.*, p.name AS person FROM aufgabe a LEFT JOIN person p ON p.id = a.person_id AND p.geloescht IS NULL WHERE a.status IN ('offen','erledigt') AND (a.projekt_id = ? OR a.nr IN "
                          "(SELECT t.aufgabe_nr FROM package_task t JOIN work_package w ON w.id = t.package_id WHERE w.projekt_id = ? AND w.deleted IS NULL)) ORDER BY a.nr", (pid, pid)):
        a = of.get("A-%d" % r["nr"])
        col = task_column(r["status"], r["state"], r["spalte"])
        out["tasks"][col].append({"id": "A-%d" % r["nr"], "number": r["nr"], "text": r["text"], "person": r["person"] or "", "due": r["frist"], "priority": r["priority"], "position": r["board_position"],
                                  "strand": names.get(a["strand_id"] if a else direct.get(r["nr"]), ""), "package": a["name"] if a else "", "done_on": (r["erledigt"] or "")[:10], "path": r["pfad"]})
    for kind in ("packages", "tasks"):
        for c in out[kind]:
            out[kind][c] = _sorted(out[kind][c])
    out["tasks"]["done"].sort(key=lambda c: c["done_on"], reverse=True)          # finished tasks add up over the years
    out["more_done"] = max(0, len(out["tasks"]["done"]) - 30)
    out["tasks"]["done"] = out["tasks"]["done"][:30]
    return out


def package_values(column):
    """What a package gets when its card is dropped in a column. Waiting keeps the state it had."""
    return {"waiting": 1} if column == "waiting" else {"status": column, "waiting": 0}


def markdown(b):
    L = []
    for c, title in b["columns"]:
        if b["packages"][c]:
            L.append("- %s: %s" % (title, ", ".join("%d. %s" % (x["number"], x["text"]) for x in b["packages"][c])))
    return L
