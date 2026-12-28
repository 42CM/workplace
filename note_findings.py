"""What notes say and the database does not (from 2.12.0). Notes never change a value by themselves, they only lead to suggestions.

  tasks      new lines with a box that were written outside work/place (tasks_note.read returns them as „asks“)
  values     lines of the AI under „Unklar (bitte prüfen)“ in a daily note: „In work/place eintragen: [[Project]], Status: …“ (workplace.HEAD_RULE)

Nothing of it is stored. The table suggestion keeps only the answer of the user, so that the same question does not come back.
"""
import datetime as dt
import hashlib
import json
import re
import uuid

import cockpit as c
import project_plan
import project_status as ps
import tasks
import tasks_note

DAYS = 60               # daily notes older than this are not asked again
VALUE = re.compile(r"^\s*[-*+]\s+In work/place eintragen:\s*\[\[([^\]]+)\]\]\s*,?\s*([^:]{2,40}):\s*(.+?)\s*$")
FIELDS = {"status": "phase", "phase": "phase", "ziel": "objective", "stand": "state"}          # what one click can take over


def key(kind, rel, words):
    return hashlib.sha1(json.dumps([kind, rel, tasks_note.same(words)], ensure_ascii=False).encode("utf-8")).hexdigest()[:20]


def answered(k):
    """Keys of the lines the user has decided about."""
    return {json.loads(r[0]).get("line") for r in k.db.execute("SELECT payload FROM suggestion WHERE projekt_id IS NULL AND target_id IS NULL AND status <> 'open' AND deleted IS NULL")} - {None}


def answer(k, item, status):
    now = tasks.now()
    k.db.execute("INSERT INTO suggestion (id, projekt_id, target_table, target_id, payload, text, source_path, status, created, changed) VALUES (?,NULL,?,NULL,?,?,?,?,?,?)",
                 ("sug-" + uuid.uuid4().hex[:8], "aufgabe" if item["kind"] == "task" else "projekt", json.dumps({"line": item["key"]}), item["text"], item["path"], status, now, now))


def task_items(k, asks):
    """asks: lines of tasks_note.read"""
    places, name, out = tasks_note.Places(k), {p["id"]: p["name"] for p in k.rows("projekt")}, []
    for t in asks:
        v = tasks_note.said(t["raw"])
        out.append({"kind": "task", "key": key("task", t["path"], v["text"]), "path": t["path"], "line": t["line"], "text": v["text"], "frist": v["frist"], "geplant": v["geplant"], "projekt": name.get(places.project(t)) or ""})
    return out


def value_items(vault, k, today=None):
    """What the AI has noticed about a project. The line of the note stays as it is."""
    first, out = ((today or dt.date.today()) - dt.timedelta(days=DAYS)).isoformat(), []
    root = vault / c.PATHS["daily"]
    places, name = None, {p["id"]: p["name"] for p in k.rows("projekt")}
    for f in sorted(root.rglob("*.md")) if root.is_dir() else []:
        if not re.match(r"\d{4}-\d{2}-\d{2}", f.name) or f.name[:10] < first:
            continue
        text = c.read(f)
        if "In work/place eintragen:" not in text:
            continue
        places, rel = places or tasks_note.Places(k), f.relative_to(vault).as_posix()
        for i, line in enumerate(text.splitlines()):
            m = VALUE.match(line)
            pid = m and next((places.name[n] for n in (tasks_note.same(re.sub(r"^!\s*", "", x.split("#")[0].rsplit("/", 1)[-1])) for x in m.group(1).split("|")) if n in places.name), None)
            if not pid:
                continue
            field, value = FIELDS.get(m.group(2).strip().casefold(), ""), c.clean_md(m.group(3)).strip()
            if field == "phase" and ps.read(value) == (None, None):
                field = ""
            if value and value != now_is(k, pid, field):
                out.append({"kind": "value", "key": key("value", rel, line), "path": rel, "line": i + 1, "text": value, "label": m.group(2).strip(), "field": field, "now": now_is(k, pid, field), "projekt_id": pid, "projekt": name[pid]})
    return out


def now_is(k, pid, field):
    if field == "phase":
        return ps.label(k.get("projekt", pid))
    return project_plan.objective(k, pid) if field == "objective" else project_plan.state(k, pid) if field == "state" else ""


def open_items(vault, k, asks):
    done, out = answered(k), {}
    for x in task_items(k, asks) + value_items(vault, k):
        if x["key"] not in done:
            out.setdefault(x["key"], x)
    return list(out.values())


def take_value(k, item):
    """One click on a value the AI has noticed."""
    pid = item["projekt_id"]
    if item["field"] == "phase":
        k.save("projekt", {"phase": item["text"]}, pid, "Status: " + (ps.read(item["text"])[0] or ps.PAUSED))
        ps.settle(k, pid)
    elif item["field"] == "objective":
        project_plan.save(k, pid, "project_plan", {"objective": item["text"]}, text="Ziel des Projekts geändert: " + item["projekt"])
    elif item["field"] == "state":
        project_plan.set_state(k, pid, item["text"], source="note")
    else:
        raise k.Error("Diese Angabe bitte auf der Projektseite eintragen.")
