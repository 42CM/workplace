"""Events and posts for social media (from 2.7.0: tables event, post and post_image).

Until 2.6 both stood in notes. The notes „Veranstaltungen.md“, „Workplace Beiträge.md“ and „Zusagen.md“ are written from the database now
(publish) and are never read for facts. What the AI hands over for posts comes in a file of its own, once (take_new).
"""
import datetime as dt
import json
import re

import project_basics
import take_over

EVENT_STATUS = ("vortrag", "dabei", "geplant", "interessant", "nein")
POST_STATUS = ("offen", "gemerkt", "verworfen", "gepostet")
EVENT_FIELDS = ("title", "starts_on", "ends_on", "place", "organizer", "relation", "kind", "status", "link", "note")
POST_FIELDS = ("title", "status", "occasion", "topic", "format", "reason", "check_first", "text")
POST_LINES = (("status", "status"), ("anlass", "occasion"), ("thema", "topic"), ("format", "format"), ("warum", "reason"), ("pruefen", "check_first"))
WHAT = {"event": "Veranstaltung", "post": "Beitrag"}


def _now():
    return dt.datetime.now().isoformat(timespec="seconds")


def _line(s, n=500):
    return re.sub(r"\s+", " ", str(s or "")).strip()[:n]


def get(k, table, rid):
    r = k.db.execute("SELECT * FROM %s WHERE id = ?" % table, (rid,)).fetchone()
    if not r:
        return None
    r = dict(r)
    if table == "post":
        r["images"] = [{"path": k.path_of(x["document_id"]), "alt": x["alt"], "by_ai": x["by_ai"]} for x in k.db.execute("SELECT * FROM post_image WHERE post_id = ? ORDER BY position", (rid,))]
    return r


def rows(k, table):
    order = "coalesce(starts_on, '9999'), title" if table == "event" else "created DESC, id DESC"
    return [get(k, table, r[0]) for r in k.db.execute("SELECT id FROM %s WHERE deleted IS NULL ORDER BY %s" % (table, order)).fetchall()]


def _day(k, s, what):
    s = _line(s)
    d = take_over.date_of(s, dt.date.today())
    if s and not d:
        raise k.Error("%s: Datum bitte als JJJJ-MM-TT, oder JJJJ-MM, wenn der Tag noch offen ist." % what)
    return d or None


def _check(k, table, v):
    if len(v.get("title") or "") < 2:
        raise k.Error("Bitte einen Titel eintragen.")
    if table == "event":
        if v.get("status", "") not in EVENT_STATUS + ("",):
            raise k.Error("Unbekannter Status")
        if v.get("ends_on") and (not v.get("starts_on") or v["ends_on"] < v["starts_on"]):
            raise k.Error("Das Ende liegt vor dem Beginn.")
        if v.get("link") and not re.match(r"https?://", v["link"], re.I):
            raise k.Error("Der Link beginnt mit http:// oder https://.")
    elif v.get("status", "offen") not in POST_STATUS:
        raise k.Error("Unbekannter Status")


def _write(k, table, rid, v):
    """The whole row, new or not. v may hold images of a post."""
    images = v.pop("images", None)
    cols = list(v)
    if k.db.execute("SELECT 1 FROM %s WHERE id = ?" % table, (rid,)).fetchone():
        k.db.execute("UPDATE %s SET %s WHERE id = ?" % (table, ", ".join(c + " = ?" for c in cols)), [v[c] for c in cols] + [rid])
    else:
        k.db.execute("INSERT INTO %s (id, %s) VALUES (?%s)" % (table, ", ".join(cols), ", ?" * len(cols)), [rid] + [v[c] for c in cols])
    if images is not None:
        k.db.execute("DELETE FROM post_image WHERE post_id = ?", (rid,))
        for i, b in enumerate(images, 1):
            k.db.execute("INSERT INTO post_image (post_id, position, document_id, alt, by_ai) VALUES (?,?,?,?,?)", (rid, i, k.document(b["path"]), _line(b.get("alt")), int(bool(b.get("by_ai")))))


def save(k, table, data, rid=None):
    """A new row or changed fields of one. Returns its id."""
    fields = EVENT_FIELDS if table == "event" else POST_FIELDS
    with k.lock, k._tx():
        old = get(k, table, rid) if rid else None
        if rid and (not old or old["deleted"]):
            raise k.Error("%s nicht gefunden. Bitte neu laden." % WHAT[table])
        v = {f: (str(data[f] or "").strip() if f == "text" else _line(data[f])) for f in fields if f in data}
        for f, what in (("starts_on", "Von"), ("ends_on", "Bis")):
            if f in v:
                v[f] = _day(k, v[f], what)
        if "images" in data and table == "post":
            v["images"] = [dict(b) for b in data["images"]]
        full = dict(old or ({"status": "offen"} if table == "post" else {}), **v)
        if full.get("ends_on") and full["ends_on"] == full.get("starts_on"):
            v["ends_on"] = full["ends_on"] = None
        _check(k, table, full)
        if old and all(old.get(f) == x for f, x in v.items()):
            return rid
        new = rid or project_basics.new_id("evt" if table == "event" else "pst")
        _write(k, table, new, dict(v, changed=_now(), **({} if old else {"created": _now()})))
        k._log(table, new, "geändert" if old else "angelegt", "%s %s: %s" % (WHAT[table], "geändert" if old else "eingetragen", full["title"]), old, get(k, table, new))
    return new


def delete(k, table, rid):
    with k.lock, k._tx():
        old = get(k, table, rid)
        if not old or old["deleted"]:
            raise k.Error("%s nicht gefunden. Bitte neu laden." % WHAT[table])
        k.db.execute("UPDATE %s SET deleted = ? WHERE id = ?" % table, (_now(), rid))
        k._log(table, rid, "gelöscht", "%s gelöscht: %s" % (WHAT[table], old["title"]), old, get(k, table, rid))


def undo(k, r):
    """Takes back one entry of the change log (called by Kern.undo)."""
    table, rid = r["typ"], r["ref_id"]
    seen = lambda d: {f: x for f, x in (d or {}).items() if f != "changed"}
    with k.lock, k._tx():
        cur, before = get(k, table, rid), json.loads(r["vorher"]) if r["vorher"] else None
        if seen(cur) != seen(json.loads(r["nachher"])):
            raise k.Error("Seitdem hat sich der Datensatz wieder geändert. Nimm zuerst die späteren Änderungen zurück.")
        if before:
            before.pop("id")
            _write(k, table, rid, dict(before, changed=_now()))
        else:
            k.db.execute("UPDATE %s SET deleted = ? WHERE id = ?" % table, (_now(), rid))
        k.db.execute("UPDATE protokoll SET zurueck = ? WHERE nr = ?", (_now(), r["nr"]))
        k._log(table, rid, "zurückgenommen", "Zurückgenommen: " + r["text"], cur, get(k, table, rid))


def mark_event(k, ev, status):
    """Status of an event. One out of a feed has no id yet: it is entered with its status, unless the same event is there already."""
    if ev.get("id"):
        return save(k, "event", {"status": status}, str(ev["id"]))
    link = _line(ev.get("link")).rstrip("/")
    day = str(ev.get("von") or "")
    same = next((r for r in rows(k, "event") if (link and link == r["link"].rstrip("/")) or (not link and r["starts_on"] == day and take_over.fold(r["title"]) == take_over.fold(ev.get("title")))), None)
    if same:
        return save(k, "event", {"status": status}, same["id"])
    if not status:
        raise k.Error("Unbekannter Status")
    return save(k, "event", {"title": ev.get("title"), "starts_on": day, "ends_on": ev.get("bis"), "place": ev.get("ort"), "organizer": ev.get("veranstalter"), "relation": ", ".join(ev.get("themes") or []),
                             "status": status, "link": link, "note": "%s Uhr" % ev["zeit"] if ev.get("zeit") else ""})


def take_new(k, text):
    """Ideas for posts as the AI hands them over. The same title a second time is no new idea. Returns the number of new ones."""
    have, n = {take_over.fold(r[0]) for r in k.db.execute("SELECT title FROM post")}, 0
    for p in take_over.posts(text):
        if take_over.fold(p["title"]) in have or not p["text"]:
            continue
        have.add(take_over.fold(p["title"]))
        save(k, "post", dict({f: p.get(f, "") for f in POST_FIELDS}, status="offen", images=[b for b in p["images"][:4]]))
        n += 1
    return n


# ------------------------------------------------------------------ the notes, written from the database
NOTE = "> Diese %s schreibt work/place aus der Datenbank, bei jeder Änderung neu. Einträge änderst du in work/place unter %s."


def events_table(k):
    cell = lambda s: _line(s).replace("|", "\\|")
    head = ["Von", "Bis", "Veranstaltung", "Ort", "Veranstalter", "Bezug", "Art", "Status", "Link", "Notiz"]
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    return out + ["| " + " | ".join(cell(r[f]) for f in ("starts_on", "ends_on", "title", "place", "organizer", "relation", "kind", "status", "link", "note")) + " |" for r in rows(k, "event")]


def events_note(k, old):
    """The note with the table replaced. Everything else in it stays as it is, the feeds are written by source_list.py."""
    lines = old.split("\n")
    at = next((i for i, l in enumerate(lines) if re.match(r"##\s+Veranstaltungen\s*$", l)), None)
    body = ["", NOTE % ("Tabelle", "Events"), ""] + events_table(k) + [""]
    if at is None:
        return "\n".join(lines).rstrip("\n") + "\n\n## Veranstaltungen\n" + "\n".join(body)
    end = next((i for i in range(at + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    mine = lambda l: not l.strip() or l.strip().startswith("|") or l.startswith("> Diese Tabelle schreibt work/place")
    kept = [l for l in lines[at + 1:end] if not mine(l)]
    return "\n".join(lines[:at + 1] + body + (kept + [""] if kept else []) + lines[end:])


def posts_note(k):
    out = ["# Beitrags-Ideen", "", NOTE % ("Liste", "Social Media"), ""]
    for p in rows(k, "post"):
        out += ["## " + p["title"], "- id: " + p["id"]] + ["- %s: %s" % (word, p[f]) for word, f in POST_LINES if p[f]]
        out += ["- bild: %s | %s%s" % (b["path"], b["alt"].replace("|", "/"), " | ki" if b["by_ai"] else "") for b in p["images"]]
        out += ["", p["text"], ""]
    return "\n".join(out)


def promises_note(k):
    import tasks
    day = lambda s: "%s.%s.%s" % (s[8:10], s[5:7], s[:4])
    out = ["---", "typ: zusagen", "---", "", "# Zusagen und Warten auf", "", NOTE % ("Liste", "Aufgaben"), ""]
    L = [t for t in tasks.rows(k) if tasks.is_promise(t)]
    for title, mine in (("Du hast zugesagt", True), ("Du wartest auf", False)):
        out += ["## " + title, ""]
        for t in sorted((t for t in L if tasks.is_mine(t) == mine), key=lambda t: (t["frist"] or "9999", t["nr"])):
            who = ", ".join(tasks.names(t, "gets" if mine else "does"))
            out.append("- **%s:** %s%s%s%s (A-%d)" % ("Ich → " + who if mine else who + " → Ich", t["text"], " · bis " + day(t["frist"]) if t["frist"] else "", " · seit " + day(t["erstellt"]) if t["erstellt"] else "",
                                                     " · [[%s]]" % re.sub(r"\.md$", "", t["pfad"]) if t["pfad"] else "", t["nr"]))
        out.append("")
    return "\n".join(out)


def publish(vault, k, cockpit, posts_rel):
    """Writes the four notes when they are out of date. A copy of the former one is kept."""
    import cockpit as c
    import source_list
    own = source_list.taken(k)              # before the move the sources still stand in the notes
    files = [(cockpit + "/Quellen.md", lambda old: source_list.note_news(k, old) if own else ""),
             (cockpit + "/Veranstaltungen.md", lambda old: source_list.note_events(k, events_note(k, old)) if own else events_note(k, old)), (posts_rel, lambda old: posts_note(k) if old or rows(k, "post") else ""), (cockpit + "/Briefings/Zusagen.md", lambda old: promises_note(k))]
    for rel, make in files:
        p = c.safe_path(vault, rel)
        try:
            old = c.read(p) if p.is_file() else ""
            new = make(old.replace("\r\n", "\n"))
            if not new or new == old.replace("\r\n", "\n") or (rel.endswith(("Veranstaltungen.md", "Quellen.md")) and not old):
                continue
            with c._write_lock:
                p.parent.mkdir(parents=True, exist_ok=True)
                if old:
                    c.backup(p, vault)
                c.write_text(p, new, False)
        except (OSError, UnicodeDecodeError) as ex:
            print("Notiz aus der Datenbank:", rel, ex)
