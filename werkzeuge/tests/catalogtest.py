"""Does werkzeuge/catalog_check.py notice what it is meant to notice? Every case builds one mistake in memory and expects a finding.

    python werkzeuge/tests/catalogtest.py

Nothing is written to the repository. Needs only Python and Git.
"""
import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import catalog_check as C  # noqa: E402

CATALOG, FILES, SCHEMA = C.load(), C.sources(), C.real_schema()
CASES = []


def case(check, expect):
    return lambda f: CASES.append((f.__doc__, check, expect, f))


def code(files, path, text):
    files[path] = files.get(path, "") + "\n" + text + "\n"


def entry(catalog, table, field, **more):
    catalog["tables"][table]["fields"][field] = dict({"meaning": "Beginn", "kind": "fact", "plan": "keep"}, **more)


@case(C.check_schema, "aufgabe.deadline")
def new_field(cat, files, schema):
    "Ein neues Feld in der Datenbank ohne Eintrag"
    schema["aufgabe"].append("deadline")


@case(C.check_schema, "promise.text")
def new_table(cat, files, schema):
    "Eine neue Tabelle ohne Eintrag"
    schema["promise"] = ["text"]


@case(C.check_schema, "aber nicht in der Datenbank: aufgabe.frist")
def field_gone(cat, files, schema):
    "Ein Feld verschwindet aus der Datenbank"
    schema["aufgabe"].remove("frist")


@case(C.check_meaning, "Zweimal dieselbe Bedeutung")
def same_meaning(cat, files, schema):
    "Zwei Felder mit derselben Bedeutung"
    entry(cat, "aufgabe", "deadline", meaning="frist", since="9.9.9", differs="steht hier nur für die Probe")


@case(C.check_meaning, "ohne „differs“")
def no_difference(cat, files, schema):
    "Ein neues Feld sagt nicht, worin es sich unterscheidet"
    entry(cat, "aufgabe", "deadline", meaning="spätester Tag", since="9.9.9")


@case(C.check_meaning, "Felder ohne „since“")
def as_if_old(cat, files, schema):
    "Ein neues Feld gibt sich als altes aus"
    cat["baseline"]["fields"] = sum("since" not in x for t in cat["tables"].values() for x in t["fields"].values())
    entry(cat, "aufgabe", "deadline", meaning="spätester Tag")


@case(C.check_stores, "state.json nicht im Datenkatalog: open_tasks")
def new_state(cat, files, schema):
    "Eine Liste landet in state.json statt in der Datenbank"
    code(files, "server.py", "def keep_tasks(tasks):\n    state_update(lambda s: s.update(open_tasks=tasks))")


@case(C.check_stores, "state.json nicht im Datenkatalog: open_tasks")
def new_state_read(cat, files, schema):
    "Eine Liste wird aus state.json gelesen"
    code(files, "server.py", "def read_tasks():\n    return state_get().get(\"open_tasks\")")


@case(C.check_stores, "Datenordner nicht im Datenkatalog: tasks.json")
def new_file(cat, files, schema):
    "Eine neue Datei im Datenordner"
    code(files, "server.py", "TASKS = DATA_DIR / \"tasks.json\"")


@case(C.check_stores, "Browser nicht im Datenkatalog: tasks")
def new_browser_store(cat, files, schema):
    "Daten im Speicher des Browsers"
    code(files, "web/cockpit.html", "localStorage.setItem(\"tasks\", x)")


@case(C.check_stores, "Einstellung nicht im Datenkatalog: customer_list")
def new_setting(cat, files, schema):
    "Eine neue Einstellung ohne Eintrag"
    files["server.py"] = files["server.py"].replace("APP_DEFAULTS = {", "APP_DEFAULTS = {\n    \"customer_list\": [],", 1)


@case(C.check_writers, "server.py schreibt in die Tabelle aufgabe")
def wrong_writer(cat, files, schema):
    "Ein Modul schreibt an der zuständigen Stelle vorbei"
    code(files, "server.py", "SQL = \"UPDATE aufgabe SET status = 'erledigt'\"")


@case(C.check_writers, "mobil.py öffnet eine eigene Datenbank")
def second_database(cat, files, schema):
    "Eine zweite Datenbank"
    code(files, "mobil.py", "db = sqlite3.connect(\"more.db\")")


@case(C.check_old_paths, "Alter Weg wächst: Zusagen.md lesen")
def old_path_again(cat, files, schema):
    "Neuer Code nutzt einen alten Weg"
    code(files, "server.py", "X = c.load_zusagen(1)")


@case(C.check_unused, "server.py:" + "_".join(("nobody", "calls", "me")))
def dead_code(cat, files, schema):
    "Eine Funktion, die niemand aufruft"
    code(files, "server.py", "def %s():\n    pass" % "_".join(("nobody", "calls", "me")))          # the name must not stand here


@case(C.check_approval, "muss die Änderung freigeben")
def not_approved(cat, files, schema):
    "Der Datenkatalog ändert sich ohne Freigabe"
    entry(cat, "aufgabe", "deadline", meaning="spätester Tag", since="9.9.9", differs="steht hier nur für die Probe")


def main():
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    bad, before = 0, {check: check(CATALOG, FILES, SCHEMA) for _, check, _, _ in CASES}
    for name, check, expect, build in CASES:
        cat, files, schema = copy.deepcopy(CATALOG), dict(FILES), copy.deepcopy(SCHEMA)
        build(cat, files, schema)
        after = [x for x in check(cat, files, schema) if x not in before[check]]
        ok = any(expect in x for x in after)
        bad += not ok
        print("%-8s %s" % ("ok" if ok else "FEHLER", name) + ("" if ok else ": nicht bemerkt, gemeldet wurde %s" % after))
    print("%d Fälle, %d Fehler" % (len(CASES), bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
