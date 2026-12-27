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


class Finder:
    """Finds words as a whole, but not inside a longer name that belongs to somebody else ("Mustermann" in "Mustermann GmbH")."""

    def __init__(self, words, others=()):
        words = sorted(words, key=len, reverse=True)
        low = [w.casefold() for w in words]
        longer = sorted({o for o in others if any(w in o.casefold() for w in low)}, key=len, reverse=True)
        one = lambda w: (r"(?<![\w.+@-])%s(?![\w@]|[.-]\w)" if re.search(r"[@\d]", w) else r"(?<!\w)%s(?!\w)") % re.escape(w)      # address and number: no part of a longer one
        self.words = words
        self.find = re.compile("(%s)|(?:%s)" % ("|".join(one(o) for o in longer) or "(?!)", "|".join(one(w) for w in words) or "(?!)"), re.I)

    def sub(self, new, x):
        return self.find.sub(lambda m: m[0] if m[1] is not None else new, x)

    def search(self, x):
        return any(m[1] is None for m in self.find.finditer(x))


def _words(k, p, aliases):
    """(words, unsure, others). words mean only this person: the full name, further names of several parts, address and number, as long as no
    other contact has the same. unsure may mean somebody else as well and is only counted. others: the names of all other entries."""
    rid = p["id"]
    names = {x.strip() for x in [p["name"], *aliases] if len((x or "").strip()) >= 3}
    known, rest = {x.casefold() for x in names}, []
    same = [p]                                           # and the entries that were merged into this one
    for r in k.db.execute("SELECT name, email, telefon, geloescht FROM person WHERE id <> ? UNION ALL SELECT name, email, telefon, NULL FROM organisation", (rid,)):
        (same if r["geloescht"] and r["name"].casefold() in known else rest).append(r)
    others = {r["name"] for r in rest} | {r[0] for r in k.db.execute("SELECT name FROM projekt UNION SELECT name FROM alias WHERE ref_id <> ?", (rid,))}
    taken = {str(x).strip().casefold() for r in rest for x in (r["name"], r["email"], r["telefon"]) if x} | {o.strip().casefold() for o in others}
    direct = {x.strip() for r in same for x in (r["email"], r["telefon"]) if len((x or "").strip()) >= 5}
    words = {x for x in names if len(x.split()) > 1 and x.casefold() not in taken} | {x for x in direct if x.casefold() not in taken}
    return words, names - words, others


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
    """Returns {"name", "new", "find", "frozen", "unsure", "places", "kept"}: the replaced name, what stands there now, the Finder, how many issued documents
    keep the name, because the database refuses to change them, and the names that stayed, because they may mean somebody else, with their number of places.
    kept: projects and organisations that carry the full name, because their folders and files are called like that."""
    p = k.get("person", rid)
    if not p:
        raise k.Error("Person nicht gefunden")
    open_work = [n for a, n in k.users("person", rid) if a == "Arbeitspaket"]
    if open_work:
        raise k.Error("„%s“ ist noch für offene Arbeitspakete verantwortlich: %s. Bitte sie zuerst im Fenster „Projektmanagement“ jemand anderem geben." % (p["name"], ", ".join("„%s“" % n for n in open_work[:6])))
    words, unsure, others = _words(k, p, k.aliases(rid))
    new, find, maybe, own = "%s %d" % (NAME, p["nr"]), Finder(words, others), Finder(unsure, others), Finder(words | unsure)
    now = dt.datetime.now().isoformat(timespec="seconds")
    k.db.execute("PRAGMA secure_delete = ON")            # overwrites the old bytes in the file as well
    with k.lock, k._tx():
        for t in ("alias", "zugehoerig", "teilnahme", "absence"):
            k.db.execute("DELETE FROM %s WHERE %s = ?" % (t, "ref_id" if t == "alias" else "person_id"), (rid,))
        k.db.execute("UPDATE aufgabe SET person_id = NULL WHERE person_id = ?", (rid,))
        k.db.execute("UPDATE person SET name = ?, email = '', telefon = '', notiz = '', status = 'ehemalig', geloescht = coalesce(geloescht, ?), geaendert = ? WHERE id = ?", (new, now, now, rid))
        # the log of the person itself, and merging with another entry, hold every field: only the line stays
        k.db.execute("UPDATE protokoll SET vorher = NULL, nachher = NULL, zurueck = coalesce(zurueck, ?) WHERE typ = 'person' AND (ref_id = ? OR (aktion = 'zusammengeführt' AND instr(vorher, ?) > 0))", (now, rid, rid))
        for r in k.db.execute("SELECT nr, text FROM protokoll WHERE typ = 'person' AND ref_id = ?", (rid,)).fetchall():
            k.db.execute("UPDATE protokoll SET text = ? WHERE nr = ?", (own.sub(new, r["text"] or ""), r["nr"]))
        frozen = places = 0
        for t in [r[0] for r in k.db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'").fetchall()]:
            cols = _columns(k, t)
            if not cols:
                continue
            for r in k.db.execute("SELECT rowid AS rowid_, %s FROM %s" % (", ".join(cols), t)).fetchall():
                places += sum(1 for c in cols if r[c] and unsure and maybe.search(r[c]))
                hit = {c: r[c] for c in cols if r[c] and find.search(r[c])}
                if not hit:
                    continue
                try:
                    k.db.execute("UPDATE %s SET %s WHERE rowid = ?" % (t, ", ".join("%s = ?" % c for c in hit)), [_clean(find, new, x) for x in hit.values()] + [r["rowid_"]])
                except sqlite3.IntegrityError:          # issued or agreed
                    frozen += t in ("document_version", "invoice")
        k._log("person", rid, P.FINAL[2], "Daten einer Person endgültig gelöscht", None, None)
    return {"name": p["name"], "new": new, "find": find, "frozen": frozen, "unsure": sorted(unsure), "places": places,
            "kept": sorted({r[0] for r in k.db.execute("SELECT name FROM projekt WHERE geloescht IS NULL UNION SELECT name FROM organisation WHERE geloescht IS NULL") if Finder(words).search(r[0])})}


def _clean(find, new, x):
    if x[:1] in "{[":
        try:
            return json.dumps(replace(find, new, json.loads(x)), ensure_ascii=False)
        except ValueError:
            pass
    return find.sub(new, x)
