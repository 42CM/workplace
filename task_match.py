"""Suggestions for tasks (from 2.7.0): the project of a task that has none, and two tasks that are probably the same.

Everything is worked out when somebody looks, from what the database and the notes say, without the AI. Nothing changes until it is confirmed.
Stored in the table suggestion are only a „no“ (status „rejected“), so that the same question does not come back, and what the upgrade to 2.7.0
found when it took over the promises (status „open“).
"""
import json
import re
import uuid

import project_status
import tasks
import tasks_note
from take_over import COMMON, LIKE, fold, words

STRONG, WEAK = 2, 1                     # from STRONG on a project is ticked in advance
PLACE = re.compile(r"^(?:stadt|landkreis|kreis|region|gemeinde|samtgemeinde|verbandsgemeinde|hansestadt|landeshauptstadt|lk)\s+")
MAX = 500


def _refused(k):
    """What the user has said no to: {(number, project or "")} and {frozenset of two numbers}."""
    projects, pairs = set(), set()
    for r in k.db.execute("SELECT target_id, payload FROM suggestion WHERE %s AND status = 'rejected' AND deleted IS NULL" % tasks.ABOUT_EXISTING):
        p = json.loads(r["payload"])
        if p.get("same_as"):
            pairs.add(frozenset((tasks.number(r["target_id"]), int(p["same_as"]))))
        else:
            projects.add((r["target_id"], p.get("projekt_id") or ""))
    return projects, pairs


# ---------------------------------------------------------------- import assistant (vault_import.py)
IMPORT = "import"                       # payload: {"import": key of the proposal}


def refused_imports(k):
    """Keys of the proposals from existing notes that were turned down."""
    return {json.loads(r[0]).get(IMPORT) for r in k.db.execute("SELECT payload FROM suggestion WHERE projekt_id IS NULL AND target_id IS NULL AND status = 'rejected' AND deleted IS NULL")} - {None}


def refuse_imports(k, no, taken=()):
    """no: [(key, table, name)], they are not proposed again. taken: keys that were turned down once and are wanted after all."""
    now, have = tasks.now(), refused_imports(k)
    for key, table, name in no:
        if key not in have:
            k.db.execute("INSERT INTO suggestion (id, projekt_id, target_table, target_id, payload, text, status, created, changed) VALUES (?,NULL,?,NULL,?,?,'rejected',?,?)",
                         ("sug-" + uuid.uuid4().hex[:8], table, json.dumps({IMPORT: key}, ensure_ascii=False), name, now, now))
    for key in have & set(taken):
        k.db.execute("UPDATE suggestion SET deleted = ?, changed = ? WHERE projekt_id IS NULL AND target_id IS NULL AND status = 'rejected' AND payload = ?", (now, now, json.dumps({IMPORT: key}, ensure_ascii=False)))


def refuse_topic(k, name):
    """Foresight does not propose this topic again. Returns the id for ask_again()."""
    now, rid, name = tasks.now(), "sug-" + uuid.uuid4().hex[:8], " ".join(str(name).split())[:200]
    if len(name) < 2:
        raise k.Error("Bitte einen Namen eintragen.")
    with k.lock, k._tx():
        k.db.execute("INSERT INTO suggestion (id, projekt_id, target_table, target_id, payload, text, status, created, changed) VALUES (?,NULL,'topic',NULL,?,?,'rejected',?,?)",
                     (rid, json.dumps({"name": name}, ensure_ascii=False), name, now, now))
    return rid


def refused_topics(k):
    return [r[0] for r in k.db.execute("SELECT text FROM suggestion WHERE target_table = 'topic' AND target_id IS NULL AND status = 'rejected' AND deleted IS NULL")]


def put_ideas(k, topic, ideas):
    """Ideas of the AI for a topic (topic_ideas.py) take the place of those nobody answered. ideas: [(text, payload)]. Inside a transaction."""
    now = tasks.now()
    k.db.execute("DELETE FROM suggestion WHERE target_table = 'topic' AND target_id = ? AND status = 'open'", (topic,))
    for text, payload in ideas:
        k.db.execute("INSERT INTO suggestion (id, projekt_id, target_table, target_id, payload, text, status, created, changed) VALUES (?,NULL,'topic',?,?,?,'open',?,?)",
                     ("sug-" + uuid.uuid4().hex[:8], topic, json.dumps(payload), text, now, now))


def answer_idea(k, rid, status):
    k.db.execute("UPDATE suggestion SET status = ?, changed = ? WHERE id = ? AND target_table = 'topic' AND target_id IS NOT NULL", (status, tasks.now(), rid))


def answered_lines(k):
    """Keys of the lines in notes the user has decided about (note_findings.py)."""
    return {json.loads(r[0]).get("line") for r in k.db.execute("SELECT payload FROM suggestion WHERE projekt_id IS NULL AND target_id IS NULL AND status <> 'open' AND deleted IS NULL")} - {None}


def answer_line(k, item, status):
    """Keep the answer, so that the same question does not come back."""
    now, rid = tasks.now(), "sug-" + uuid.uuid4().hex[:8]
    k.db.execute("INSERT INTO suggestion (id, projekt_id, target_table, target_id, payload, text, source_path, status, created, changed) VALUES (?,NULL,?,NULL,?,?,?,?,?,?)",
                 (rid, "aufgabe" if item["kind"] == "task" else "projekt", json.dumps({"line": item["key"]}), item["text"], item["path"], status, now, now))
    return rid


def ask_again(k, said):
    """„Rückgängig“ after a no: the question comes back. said: what refuse() and answer_line() returned."""
    now = tasks.now()
    with k.lock, k._tx():
        k.db.executemany("UPDATE suggestion SET deleted = ?, changed = ? WHERE id = ? AND status = 'rejected' AND deleted IS NULL", [(now, now, x) for x in said])


def _projects(k):
    """Running projects with everything they can be recognised by."""
    out = []
    for p in k.rows("projekt"):
        if project_status.group(project_status.label(p)) == "done":
            continue
        names = {fold(n) for n in [p["name"]] + k.aliases(p["id"]) if len(fold(n)) >= 4}
        team = {r[0] for r in k.db.execute("SELECT person_id FROM team_member WHERE projekt_id = ? AND ends_on IS NULL", (p["id"],))}
        out.append({"id": p["id"], "name": p["name"], "names": names, "client": p["kunde_id"], "team": team})
    return out


def _named(names, text):
    return any(re.search(r"\b%s\b" % re.escape(n), text) for n in names)


def projects_for(k, L, rows):
    """Tasks without a project: [{tid, text, frist, path, projekt_id, projekt, sure, why}], the clear ones first. rows: lines of the notes (aufgaben.scan)."""
    refused, P, places = _refused(k)[0], _projects(k), tasks_note.Places(k)
    known, line = {p["id"]: p for p in P}, {t["tid"]: t for t in rows if t["tid"]}
    clients = {}
    for p in P:
        if p["client"] and k.name_of("organisation", p["client"]):
            clients.setdefault(p["client"], []).append(p)
    called = {o: {n for n in {fold(x) for x in [k.name_of("organisation", o)] + k.aliases(o)} | {PLACE.sub("", fold(k.name_of("organisation", o)))} if len(n) >= 4} for o in clients}
    works_at = {}
    for r in k.db.execute("SELECT person_id, organisation_id FROM zugehoerig WHERE ends_on IS NULL AND organisation_id IS NOT NULL"):
        works_at.setdefault(r[0], set()).add(r[1])
    out = []
    for t in L:
        tid = "A-%d" % t["nr"]
        if t["projekt_id"] or (tid, "") in refused:
            continue
        found, text = {}, fold(t["text"])

        def hit(p, points, why):
            if (tid, p["id"]) not in refused:
                e = found.setdefault(p["id"], [0, []])
                e[0] += points
                e[1].append(why)
        at = line.get(tid)
        over = places.project(at) if at else None
        if over in known:
            hit(known[over], STRONG, "Die Notiz nennt das Projekt an dieser Stelle.")
        for p in P:
            if _named(p["names"], text):
                hit(p, STRONG if max(len(n) for n in p["names"] if _named([n], text)) >= 8 else WEAK, "Der Text nennt das Projekt.")
        for o, L_ in clients.items():
            if _named(called[o], text):
                near = [p for p in L_ if words(p["name"]) & words(t["text"])] if len(L_) > 1 else L_
                if len(near) == 1:
                    hit(near[0], WEAK, "Der Text nennt den Kunden %s." % k.name_of("organisation", o))
        for who in t["people"]:
            mine = [p for p in P if who["person_id"] in p["team"]] or [p for o in works_at.get(who["person_id"], ()) for p in clients.get(o, ())]
            if len(mine) == 1:
                hit(mine[0], WEAK, "%s gehört zu diesem Projekt." % who["name"])
        best = sorted(found.items(), key=lambda x: -x[1][0])
        clear = bool(best) and (len(best) == 1 or best[0][1][0] > best[1][1][0])
        pid, (points, why) = best[0] if clear else (None, (0, []))
        out.append({"tid": tid, "text": t["text"], "frist": t["frist"], "path": t["pfad"], "people": [p["name"] for p in t["people"]], "projekt_id": pid, "projekt": known[pid]["name"] if pid else "", "sure": points >= STRONG,
                    "why": " ".join(dict.fromkeys(why)) or ("Mehrere Projekte kommen infrage: %s." % ", ".join(known[x]["name"] for x, _ in best[:3]) if best else "")})
    return sorted(out, key=lambda x: (not x["sure"], not x["projekt_id"], x["projekt"].casefold(), x["frist"] or "9999", tasks.number(x["tid"])))


def _keep(k, a, b):
    """Which of the two stays: the one that is part of a plan or of the log, then the one with a project, then the older one. None: both are tied, so neither may go."""
    tied = lambda t: bool(t["package_id"] or t["log_id"] or t["strand_id"] or t["parent_nr"] or k.db.execute("SELECT 1 FROM aufgabe WHERE parent_nr = ? AND geloescht IS NULL", (t["nr"],)).fetchone()
                          or k.db.execute("SELECT 1 FROM criterion WHERE aufgabe_nr = ? AND deleted IS NULL", (t["nr"],)).fetchone())
    if tied(a) and tied(b):
        return None
    return min((a, b), key=lambda t: (not tied(t), not t["projekt_id"], t["nr"]))


def same_tasks(k, L):
    """Pairs of open tasks that probably mean the same: [{keep: {…}, drop: {…}}]. Two projects or two different people doing it: never the same."""
    refused, bag, at = _refused(k)[1], {t["nr"]: words(t["text"]) for t in L}, {}
    for t in L:
        for w in bag[t["nr"]]:
            at.setdefault(w, []).append(t["nr"])
    by, seen = {t["nr"]: t for t in L}, {}
    for w, nrs in at.items():
        if len(nrs) <= 40:                      # a word nearly every task has says nothing
            for i, a in enumerate(nrs):
                for b in nrs[i + 1:]:
                    seen[(a, b)] = seen.get((a, b), 0) + 1
    out, gone = [], set()
    for (x, y), n in sorted(seen.items(), key=lambda e: (-e[1], e[0])):
        a, b = by[x], by[y]
        share = n / max(1, min(len(bag[x]), len(bag[y])))
        if not (fold(a["text"]) == fold(b["text"]) or n >= COMMON and share >= LIKE and n / len(bag[x] | bag[y]) >= .4):
            continue
        does = [set(tasks.names(t, "does")) for t in (a, b)]
        if a["projekt_id"] and b["projekt_id"] and a["projekt_id"] != b["projekt_id"] or does[0] != does[1] or frozenset((x, y)) in refused or {x, y} & gone:
            continue
        keep = _keep(k, a, b)
        if keep:
            drop = b if keep is a else a
            gone.add(drop["nr"])
            out.append((keep, drop))
    for r in k.db.execute("SELECT target_id, payload FROM suggestion WHERE %s AND status = 'open' AND deleted IS NULL ORDER BY created, rowid" % tasks.ABOUT_EXISTING):
        a, b = by.get(tasks.number(r["target_id"])), tasks.get(k, "A-%d" % json.loads(r["payload"])["same_as"])
        if not a or not b or b["geloescht"] or {a["nr"], b["nr"]} & gone or frozenset((a["nr"], b["nr"])) in refused:
            continue
        keep = b if b["status"] in tasks.CLOSED else _keep(k, a, b) if b["nr"] in by else None
        if keep:
            drop = b if keep is a else a
            gone.add(drop["nr"])
            out.append((keep, drop))
    show = lambda t: {"tid": "A-%d" % t["nr"], "text": t["text"], "frist": t["frist"], "path": t["pfad"], "projekt": t["projekt"], "projekt_id": t["projekt_id"], "people": [p["name"] for p in t["people"]], "done": t["status"] in tasks.CLOSED}
    return [{"keep": show(a), "drop": show(b)} for a, b in out]


def running(k):
    """Projects to choose from, each with its client and the client's short name."""
    short = {o["id"]: o["kurz"] or "" for o in k.rows("organisation")}
    return sorted(({"id": p["id"], "name": p["name"], "client": k.name_of("organisation", p["client"]) if p["client"] else "", "short": short.get(p["client"], "")} for p in _projects(k)), key=lambda p: p["name"].casefold())


def view(k, rows):
    L = tasks.rows(k)
    A, B = projects_for(k, L, rows), same_tasks(k, L)
    return {"projects": A[:MAX], "all": len(A), "same": B[:MAX], "running": running(k)}


def count(k, rows):
    """How many suggestions wait: tasks with a project to confirm, and pairs."""
    L = tasks.rows(k)
    return sum(1 for x in projects_for(k, L, rows) if x["projekt_id"]) + len(same_tasks(k, L))


def assign(vault, cfg, k, items):
    """items: [(task, project)], all in one step. Returns the entries for undo."""
    return tasks_note.change(vault, cfg, k, [(tid, {"projekt_id": pid}) for tid, pid in items])


def merge(vault, cfg, k, keep, drop):
    """One task out of two: the one that stays takes over what it does not have yet, the other one goes into the bin. Is the one that stays finished
    already, the other one is finished as well."""
    a, b = tasks.get(k, keep), tasks.get(k, drop)
    if not a or not b or a["nr"] == b["nr"] or a["geloescht"] or b["geloescht"] or b["status"] not in tasks.OPEN or a["status"] == "entfallen":
        raise k.Error("Eine der beiden Aufgaben ist nicht mehr offen. Bitte neu laden.")
    if a["status"] in tasks.CLOSED:
        return tasks_note.change(vault, cfg, k, [(drop, {"status": "erledigt"})])
    if _keep(k, a, b) is None:
        raise k.Error("Beide Aufgaben gehören zu einem Arbeitspaket oder zum Logbuch. Bitte dort klären.")
    if _keep(k, a, b) is b:
        a, b, keep, drop = b, a, drop, keep
    gain = {f: b[f] for f in ("frist", "geplant", "projekt_id") if b[f] and not a[f]}
    folk = {r: list(dict.fromkeys(p["person_id"] for p in a["people"] + b["people"] if p["role"] == r)) for r in tasks.ROLES}

    def run():
        tasks.save(k, dict(gain, people=folk), keep)
        tasks.delete(k, drop)
    return tasks_note.recorded(vault, cfg, k, run)


def refuse(k, tid, project=None, same_as=None):
    """Do not ask again: this project for this task, no project at all (project=""), or these two as one. Returns the id of the answer for ask_again()."""
    t = tasks.get(k, tid)
    if not t:
        raise k.Error("Aufgabe nicht gefunden. Bitte neu laden.")
    now, rid, payload = tasks.now(), "sug-" + uuid.uuid4().hex[:8], {"same_as": tasks.number(same_as)} if same_as else {"projekt_id": project or ""}
    with k.lock, k._tx():
        k.db.execute("INSERT INTO suggestion (id, projekt_id, target_table, target_id, payload, text, status, created, changed) VALUES (?,?,'aufgabe',?,?,?,'rejected',?,?)",
                     (rid, project or None, tid, json.dumps(payload), t["text"], now, now))
    return rid
