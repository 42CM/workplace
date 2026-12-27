"""Deleting the data of a person for good, when somebody asks for it (GDPR, article 17).

The record stays without a name, because booked hours and meetings still point to it. Every place in the database that holds the name gets
"Gelöschte Person <number>" instead, also the change log. This cannot be undone. Issued documents are frozen and must be kept by law, so they
are only counted. The notes belong to the person using the app and are only counted as well.
"""
import datetime as dt
import json
import re
import sqlite3

import project_plan as P

OUTSIDE = {"aufgabe": None, "spiegel": None, "termin": ("titel", "ort", "kal_key", "frueher")}          # come out of notes, files or the calendar and would return from there
NAME = "Gelöschte Person"


def _words(p, aliases):
    """What identifies the person, the longest first, so that no half of a name stays."""
    return sorted({x.strip() for x in [p["name"], p["email"], p["telefon"], *aliases] if len((x or "").strip()) >= 5}, key=len, reverse=True)


def pattern(words):
    """Finds the words as a whole. In stored JSON letters like ü may be written as \\u00fc, but this app never writes them that way."""
    return re.compile("|".join(r"(?<!\w)%s(?!\w)" % re.escape(w) for w in words), re.I)


def replace(find, new, x):
    """The same value with the name replaced, in texts, lists and dictionaries."""
    if isinstance(x, str):
        return find.sub(new, x)
    if isinstance(x, list):
        return [replace(find, new, y) for y in x]
    return {replace(find, new, f): replace(find, new, y) for f, y in x.items()} if isinstance(x, dict) else x


def _columns(k, table):
    if OUTSIDE.get(table, ()) is None:
        return []
    return [c["name"] for c in k.db.execute("PRAGMA table_info(%s)" % table)
            if c["type"] == "TEXT" and not c["pk"] and c["name"] != "id" and not c["name"].endswith("_id") and c["name"] not in OUTSIDE.get(table, ())]


def forget(k, rid):
    """Returns {"name", "new", "words", "frozen"}: the replaced name, what stands there now, all replaced words, and how many issued documents keep it, because the database refuses to change them."""
    p = k.get("person", rid)
    if not p:
        raise k.Error("Person nicht gefunden")
    open_work = [n for a, n in k.users("person", rid) if a == "Arbeitspaket"]
    if open_work:
        raise k.Error("„%s“ ist noch für offene Arbeitspakete verantwortlich: %s. Bitte sie zuerst im Fenster „Projektmanagement“ jemand anderem geben." % (p["name"], ", ".join("„%s“" % n for n in open_work[:6])))
    words, new = _words(p, k.aliases(rid)), "%s %d" % (NAME, p["nr"])
    find, now = pattern(words), dt.datetime.now().isoformat(timespec="seconds")
    k.db.execute("PRAGMA secure_delete = ON")            # overwrites the old bytes in the file as well
    with k.lock, k._tx():
        for t in ("alias", "zugehoerig", "teilnahme", "absence"):
            k.db.execute("DELETE FROM %s WHERE %s = ?" % (t, "ref_id" if t == "alias" else "person_id"), (rid,))
        k.db.execute("UPDATE aufgabe SET person_id = NULL WHERE person_id = ?", (rid,))
        k.db.execute("UPDATE person SET name = ?, email = '', telefon = '', notiz = '', status = 'ehemalig', geloescht = coalesce(geloescht, ?), geaendert = ? WHERE id = ?", (new, now, now, rid))
        # the log of the person itself, and merging with another entry, hold every field: only the line stays
        k.db.execute("UPDATE protokoll SET vorher = NULL, nachher = NULL, zurueck = coalesce(zurueck, ?) WHERE typ = 'person' AND (ref_id = ? OR (aktion = 'zusammengeführt' AND instr(vorher, ?) > 0))", (now, rid, rid))
        frozen = 0
        for t in [r[0] for r in k.db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'").fetchall()]:
            cols = _columns(k, t)
            if not cols:
                continue
            for r in k.db.execute("SELECT rowid AS rowid_, %s FROM %s" % (", ".join(cols), t)).fetchall():
                hit = {c: r[c] for c in cols if r[c] and find.search(r[c])}
                if not hit:
                    continue
                try:
                    k.db.execute("UPDATE %s SET %s WHERE rowid = ?" % (t, ", ".join("%s = ?" % c for c in hit)), [_clean(find, new, x) for x in hit.values()] + [r["rowid_"]])
                except sqlite3.IntegrityError:          # issued or agreed
                    frozen += t in ("document_version", "invoice")
        k._log("person", rid, P.FINAL[2], "Daten einer Person endgültig gelöscht", None, None)
    return {"name": p["name"], "new": new, "words": words, "frozen": frozen}


def _clean(find, new, x):
    if x[:1] in "{[":
        try:
            return json.dumps(replace(find, new, json.loads(x)), ensure_ascii=False)
        except ValueError:
            pass
    return find.sub(new, x)
