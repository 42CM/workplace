"""Strands (from 2.2.0): lines of work inside a project, each with its own role, state and open points.

A package belongs to a strand by id. A task belongs to the strand of its package, or directly to one (task_strand) when it stands in no package.
Progress is calculated in project_metrics.py. Contract and invoices are no strand, they stand in contracts.py.
"""
import project_metrics
import project_schema as schema

ROLES = {"lead": "Verantwortung", "contribute": "Mitarbeit", "advise": "Beratung", "observe": "Beobachtung"}
STATUS = {"active": "läuft", "waiting": "wartet", "paused": "Pause", "done": "fertig"}


def _rows(k, sql, *args):
    return [dict(r) for r in k.db.execute(sql, args)]


def by_name(k, e, pid, name):
    """Id of the strand with this name, created when there is none. Case, spaces and punctuation make no difference."""
    name = " ".join(str(name or "").split())[:120]
    if not name:
        return None
    for r in _rows(k, "SELECT id, name FROM strand WHERE projekt_id = ? AND deleted IS NULL", pid):
        if schema.fold_name(r["name"]) == schema.fold_name(name):
            return r["id"]
    if len(name) < 2:
        raise k.Error("Bitte einen Namen eintragen.")
    pos = (k.db.execute("SELECT max(position) FROM strand WHERE projekt_id = ? AND deleted IS NULL", (pid,)).fetchone()[0] or 0) + 1
    sid = schema.new_id("str")
    e.put("strand", {"id": sid}, {"projekt_id": pid, "name": name, "position": pos})
    return sid


def names(k, pid):
    return {r["id"]: r["name"] for r in _rows(k, "SELECT id, name FROM strand WHERE projekt_id = ? AND deleted IS NULL", pid)}


def release(k, e, sid):
    """A strand goes away: packages, tasks and entries stay and belong to no strand."""
    for r in _rows(k, "SELECT id FROM work_package WHERE strand_id = ? AND deleted IS NULL", sid):
        e.put("work_package", {"id": r["id"]}, {"strand_id": None, "strand": ""})
    for r in _rows(k, "SELECT projekt_id, entry, hidden FROM picture_entry WHERE strand_id = ?", sid):
        key = {"projekt_id": r["projekt_id"], "entry": r["entry"]}
        e.put("picture_entry", key, {"strand_id": None, "strand": ""} if r["hidden"] else None)
    for r in _rows(k, "SELECT aufgabe_nr FROM task_strand WHERE strand_id = ?", sid):
        e.put("task_strand", {"aufgabe_nr": r["aufgabe_nr"]}, None)
    for t in ("current_state", "valid_fact"):
        for r in _rows(k, "SELECT id FROM %s WHERE strand_id = ?" % t, sid):
            e.put(t, {"id": r["id"]}, {"strand_id": None})


def move(k, e, old, new, name):
    """Two strands are the same: everything of the first one goes to the second one."""
    for r in _rows(k, "SELECT id FROM work_package WHERE strand_id = ?", old):
        e.put("work_package", {"id": r["id"]}, {"strand_id": new, "strand": name})
    for r in _rows(k, "SELECT projekt_id, entry FROM picture_entry WHERE strand_id = ?", old):
        e.put("picture_entry", {"projekt_id": r["projekt_id"], "entry": r["entry"]}, {"strand_id": new, "strand": name})
    for r in _rows(k, "SELECT aufgabe_nr FROM task_strand WHERE strand_id = ?", old):
        e.put("task_strand", {"aufgabe_nr": r["aufgabe_nr"]}, {"strand_id": new})
    for t in ("current_state", "valid_fact"):
        for r in _rows(k, "SELECT id FROM %s WHERE strand_id = ?" % t, old):
            e.put(t, {"id": r["id"]}, {"strand_id": new})


def similar(k, pid=None):
    """Pairs of strands of one project whose names are nearly the same: [(project, a, b)]. Nobody merges them without a click."""
    out, by = [], {}
    for r in _rows(k, "SELECT s.*, p.name AS project FROM strand s JOIN projekt p ON p.id = s.projekt_id WHERE s.deleted IS NULL AND p.geloescht IS NULL ORDER BY s.position"):
        if pid in (None, r["projekt_id"]):
            by.setdefault(r["projekt_id"], []).append(r)
    for L in by.values():
        for i, a in enumerate(L):
            out += [(a["project"], a, b) for b in L[i + 1:] if _near(schema.fold_name(a["name"]), schema.fold_name(b["name"]))]
    return out


def _near(a, b):
    """One or two different letters in a longer name. Different numbers mean different strands ("Phase 1", "Phase 2")."""
    if a == b:
        return True
    if [c for c in a if c.isdigit()] != [c for c in b if c.isdigit()] or min(len(a), len(b)) < 5 or abs(len(a) - len(b)) > 2:
        return False
    before, row = [], list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        now = [i]
        for j, y in enumerate(b, 1):
            best = min(row[j] + 1, now[j - 1] + 1, row[j - 1] + (x != y))
            swapped = i > 1 and j > 1 and x == b[j - 2] and a[i - 2] == y          # two letters the wrong way round are one mistake
            now.append(min(best, before[j - 2] + 1) if swapped else best)
        before, row = row, now
    return row[-1] <= (2 if min(len(a), len(b)) >= 10 else 1)


def view(k, v, today):
    """Strands with their packages, open tasks and progress. v: project_plan.view without strands. "loose" are open tasks in no strand."""
    pid = v["project"]["id"]
    people = {r["id"]: r["name"] for r in _rows(k, "SELECT id, name FROM person")}
    direct = {r["aufgabe_nr"]: r["strand_id"] for r in _rows(k, "SELECT t.* FROM task_strand t JOIN strand s ON s.id = t.strand_id WHERE s.projekt_id = ? AND s.deleted IS NULL", pid)}
    home = {t["tid"]: a for a in v["packages"] for t in a["tasks"]}
    tasks = []
    for r in _rows(k, "SELECT * FROM aufgabe WHERE status = 'offen' AND (projekt_id = ? OR nr IN (SELECT t.aufgabe_nr FROM package_task t JOIN work_package w ON w.id = t.package_id WHERE w.projekt_id = ? AND w.deleted IS NULL)) "
                      "ORDER BY frist = '', frist, nr", pid, pid):
        tid = "A-%d" % r["nr"]
        a = home.get(tid)
        tasks.append({"tid": tid, "text": r["text"], "due": r["frist"], "path": r["pfad"], "person": people.get(r["person_id"], ""), "waiting": r["state"] == "waiting" or r["spalte"] == "hold",
                      "package": a["id"] if a else "", "strand": (a["strand_id"] if a else direct.get(r["nr"])) or ""})
    out = []
    for s in _rows(k, "SELECT * FROM strand WHERE projekt_id = ? AND deleted IS NULL ORDER BY status = 'done', position, created", pid):
        P, T = [a for a in v["packages"] if a["strand_id"] == s["id"]], [t for t in tasks if t["strand"] == s["id"]]
        open_ = [a for a in P if a["status"] in ("open", "active") and not a["optional"]]
        s.update(packages=[a["id"] for a in P], tasks=T, share=project_metrics.done_share(P), planned=project_metrics.planned_share(P, today), open=len(open_) + len(T),
                 next_due=min([d for d in [a["ends_on"] for a in open_] + [t["due"] for t in T] if d] or [None], key=lambda x: x or ""))
        out.append(s)
    return out, [t for t in tasks if not t["strand"]]
