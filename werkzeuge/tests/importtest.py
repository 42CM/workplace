"""Taking over an existing vault (vault_import.py) without a user interface: sources, questions, a second run without duplicates, rejected and
deleted entries, and a failed run that leaves nothing behind.

    python werkzeuge/tests/importtest.py             all cases
    python werkzeuge/tests/importtest.py again       one case
"""
import sys
import tempfile
import traceback
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import cockpit as c  # noqa: E402
import kern as K  # noqa: E402
import vault_import as V  # noqa: E402

CFG = {"app": {"user_name": "Alex Beispiel", "company": "Beispiel Beratung"}}
NOTES = {
    "Contacts/Musterfrau, Erika.md": "---\ncompany: \"[[Stadt Musterstadt]]\"\nrole: Leitung\nemail: erika@example.org\n---\nText",
    "Contacts/Peter.md": "",
    "Clients/Muster GmbH.md": "---\ncity: Musterstadt\n---\n",
    "Clients/Muster AG.md": "",
    "Kim Beispiel.md": "---\ntags: [person]\n---\n",
    "Alex Beispiel.md": "---\ntags: [person]\n---\n",
    "Rezepte/Suppe.md": "# Suppe\nMit Erika Musterfrau gekocht.\n",
    "03 Projekte/Musterstadt (Stadt)/Datenplattform/! Datenplattform.md": "---\nstatus: aktiv\n---\n- [ ] Termin abstimmen\n",
    "03 Projekte/Ohne Kunde.md": "---\nstatus: beauftragt\n---\n",
    "03 Projekte/Verein Beispiel/Lose Notiz.md": "Text",
    "03 Projekte/Landkreis Beispiel/Radweg/Radweg.md": "---\nstatus: irgendwie\n---\n",
}
CASES = []


def case(f):
    CASES.append(f)
    return f


def same(what, got, want):
    if got != want:
        raise AssertionError("%s: %r statt %r" % (what, got, want))


def vault(d, notes=NOTES):
    v = Path(d)
    for n in ("00 Cockpit", "01 Daily Notes", "02 Inbox", "03 Projekte"):
        (v / n).mkdir(parents=True, exist_ok=True)
    for f, t in notes.items():
        (v / f).parent.mkdir(parents=True, exist_ok=True)
        (v / f).write_text(t, encoding="utf-8", newline="\n")
    c.PATHS.update(c.wp_paths(v))
    return v


def state(v):
    return {str(p.relative_to(v)): p.read_bytes() for p in v.rglob("*") if p.is_file()}


def items(d):
    return {(i["kind"], i["name"]): i for i in d["items"]}


def names(v, kind):
    k = K.Kern.probe(v, K.db_path(v))
    try:
        return sorted(r["name"] for r in k.rows(kind))
    finally:
        k.close()


def first(v):
    """Look, take what is certain, answer some questions."""
    d = V.look(v, CFG)
    it = items(d)
    ans = {it["projekt", "Ohne Kunde"]["key"]: {"client": V.OWN}, it["person", "Peter"]["key"]: {"name": "Peter Klein"}}
    ans.update({i["key"]: {"same": "new"} for i in d["items"] if any(a["what"] == "same" for a in i["ask"])})
    return d, V.apply(v, CFG, [i["key"] for i in d["items"] if i["take"]] + list(ans), [], ans)


@case
def look(v):
    """Reading changes nothing, every proposal has its source, unclear things are questions."""
    before = state(v)
    d = V.look(v, CFG)
    same("Notizen nach dem Lesen", state(v) == before, True)
    it = items(d)
    same("Quelle fehlt", [i["name"] for i in d["items"] if not i["sources"]], [])
    p = it["person", "Erika Musterfrau"]
    same("Angaben aus dem Kopf", (p["fields"]["organisation"], p["fields"]["funktion"], p["fields"]["email"], p["take"]), ("Stadt Musterstadt", "Leitung", "erika@example.org", True))
    same("Kunde aus dem Ordner", it["projekt", "Datenplattform"]["fields"]["kunde"], "Stadt Musterstadt")
    same("Rückfragen", {n: [a["what"] for a in it[n]["ask"]] for n in (("projekt", "Ohne Kunde"), ("projekt", "Radweg"), ("person", "Peter"))},
         {("projekt", "Ohne Kunde"): ["client"], ("projekt", "Radweg"): ["status"], ("person", "Peter"): ["name"]})
    same("ähnliche Firmen", sum(any(a["what"] == "same" for a in i["ask"]) for i in d["items"]), 1)
    same("nur am Schlagwort erkannt", it["person", "Kim Beispiel"]["take"], False)
    same("der Nutzer selbst", ("person", "Alex Beispiel") in it, False)
    same("Text einer anderen Notiz", any("Suppe" in s for i in d["items"] for s in i["sources"]), False)
    same("Hinweis auf lose Notizen", [n["path"] for n in d["notes"]], ["03 Projekte/Verein Beispiel"])
    same("offene Aufgaben", d["rest"].get("tasks"), 1)


@case
def take(v):
    """Only what was confirmed is in the database. What was left open is named."""
    before = state(v)
    _, r = first(v)
    same("nicht übernommen", r["left"], [])
    same("Personen", names(v, "person"), ["Erika Musterfrau", "Peter Klein"])
    same("Projekte", names(v, "projekt"), ["Datenplattform", "Ohne Kunde"])
    same("Organisationen", names(v, "organisation"), ["Beispiel Beratung", "Landkreis Beispiel", "Muster AG", "Muster GmbH", "Stadt Musterstadt"])
    now = state(v)
    same("Notizen, die es nicht mehr gibt", sorted(set(before) - set(now)), [])
    same("fremde Notizen verändert", [f for f in before if not f.startswith("03 Projekte") and now[f] != before[f]], [])


@case
def again(v):
    """A second run creates nothing twice and still asks what was left open."""
    first(v)
    d = V.look(v, CFG)
    it = items(d)
    same("noch offen", sorted(it), [("person", "Kim Beispiel"), ("projekt", "Radweg")])
    n = {t: names(v, t) for t in V.KINDS}
    r = V.apply(v, CFG, [i["key"] for i in d["items"] if i["take"]])
    same("neu beim zweiten Mal", r["new"], {t: [] for t in V.KINDS})
    same("Bestand", {t: names(v, t) for t in V.KINDS}, n)


@case
def rejected(v):
    """A no is remembered, and so is an entry that was deleted in the app. Both can still be taken over later."""
    d = V.look(v, CFG)
    it = items(d)
    kim = it["person", "Kim Beispiel"]["key"]
    V.apply(v, CFG, [i["key"] for i in d["items"] if i["take"]], [kim])
    k = K.Kern(v)
    k.delete("person", k.find("Erika Musterfrau", "person")[1]["id"])
    k.close()
    it = items(V.look(v, CFG))
    same("abgelehnt und gelöscht", [(it["person", n]["no"], it["person", n]["take"]) for n in ("Kim Beispiel", "Erika Musterfrau")], [(True, False)] * 2)
    V.apply(v, CFG, [kim])
    same("doch übernommen", "Kim Beispiel" in names(v, "person"), True)


@case
def additions(v):
    """New details in a note become an addition. What is entered in the app stays."""
    first(v)
    p = v / "Contacts/Musterfrau, Erika.md"
    p.write_text("---\ncompany: Muster AG\nrole: Vorstand\nphone: \"555\"\n---\n", encoding="utf-8")
    i = items(V.look(v, CFG))["person", "Erika Musterfrau"]
    same("nur leere Felder", (i["more"], i["fields"]), (True, {"telefon": "555"}))
    V.apply(v, CFG, [i["key"]])
    k = K.Kern.probe(v, K.db_path(v))
    r = k.find("Erika Musterfrau", "person")[1]
    k.close()
    same("Funktion bleibt", (r["funktion"], r["telefon"]), ("Leitung", "555"))


@case
def merged(v):
    """The same entry under two names becomes one with a second spelling."""
    d = V.look(v, CFG)
    i = next(i for i in d["items"] if any(a["what"] == "same" for a in i["ask"]))
    twin = i["ask"][0]["options"][0]
    V.apply(v, CFG, [x["key"] for x in d["items"] if x["take"]] + [i["key"]], [], {i["key"]: {"same": twin}})
    n = names(v, "organisation")
    same("ein Eintrag", (twin in n, i["name"] in n), (True, False))
    same("beim nächsten Lesen", ("organisation", i["name"]) in items(V.look(v, CFG)), False)


@case
def broken(v):
    """A failed first run leaves no database behind."""
    d = V.look(v, CFG)
    with mock.patch.object(V._Writer, "run", side_effect=RuntimeError("Abbruch")):
        try:
            V.apply(v, CFG, [i["key"] for i in d["items"] if i["take"]])
        except RuntimeError:
            pass
    same("Datenbank nach dem Abbruch", K.exists(v), False)
    first(v)
    same("danach geht es", len(names(v, "person")), 2)


@case
def restored(_):
    """A folder of the app without its database: everything comes back, a faulty file becomes a question."""
    with tempfile.TemporaryDirectory() as d:
        v = vault(d, {"Organisationen/Stadt Musterstadt.md": "---\ntyp: organisation\nart: kunde\n---\n", "Organisationen/Verein Beispiel.md": "---\ntyp: organisation\nart: netzwerk\n---\n",
                      "Personen/Erika Musterfrau.md": "---\ntyp: person\norganisation: \"[[Stadt Musterstadt]]\"\nweitere_organisationen: [\"[[Verein Beispiel]]\"]\nweitere_funktionen: [Beirat]\n---\n# Erika Musterfrau\n\nMag kurze Termine.\n%s\n" % K.HINT,
                      "Personen/Einname.md": "---\ntyp: person\n---\n"})
        d = V.look(v, CFG)
        same("Frage zum Namen", [a["what"] for a in items(d)["person", "Einname"]["ask"]], ["name"])
        r = V.apply(v, CFG, [i["key"] for i in d["items"] if i["take"]])
        same("übernommen", {t: len(x) for t, x in r["new"].items()}, {"organisation": 2, "projekt": 0, "person": 1})
        k = K.Kern.probe(v, K.db_path(v))
        p = k.find("Erika Musterfrau", "person")[1]
        same("weitere Organisation und Notiz", (k.db.execute("SELECT count(*) FROM zugehoerig WHERE person_id = ?", (p["id"],)).fetchone()[0] >= 1, p["notiz"]), (True, "Mag kurze Termine."))
        k.close()


@case
def foreign(v):
    """Only a folder that work/place wrote itself may get a database without asking."""
    same("fremder Ordner", V.own_format(v), False)
    with tempfile.TemporaryDirectory() as d:
        same("leerer Ordner", V.own_format(vault(d, {})), True)


def main():
    bad = 0
    for f in [f for f in CASES if len(sys.argv) < 2 or f.__name__ in sys.argv[1:]]:
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(c.PATHS), mock.patch.object(c, "SELF_NAMES", ["Alex Beispiel"]), mock.patch.object(c, "WORKPLACE", c.WORKPLACE):
            try:
                f(vault(d))
                print("ok    ", f.__name__)
            except Exception:
                bad += 1
                print("FEHLER", f.__name__)
                traceback.print_exc()
    print("%d Fälle mit Fund" % bad if bad else "Alle Fälle ohne Fund")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
