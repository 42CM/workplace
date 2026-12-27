#!/usr/bin/env python3
"""Checks the app against the data catalog (werkzeuge/data_catalog.json): every value has one place, and nothing new appears unnoticed.

    python werkzeuge/catalog_check.py                 all checks, exit code 1 with a finding
    python werkzeuge/catalog_check.py --near "words"  which fields already mean something like this
    python werkzeuge/catalog_check.py --approve "what was approved"   records the owner's approval of the changed catalog

schema      the real database has exactly the fields of the catalog
meaning     every field says what it means; no two fields say the same; a new field says how it differs from its neighbors
stores      state.json, config.json, the data folder and the browser hold only what the catalog lists
writers     only the listed modules write a table, only the listed modules open a database
old_paths   places that are being replaced may become fewer, never more
unused      no function that nothing calls
approval    the catalog is the one the owner approved

What it cannot see: files in the vault, and two fields that mean the same but are described in different words. For that there is the list
of neighbors, which a person reads before the approval. Needs only Python and Git.
"""
import ast
import datetime as dt
import difflib
import functools
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CATALOG = Path(__file__).resolve().parent / "data_catalog.json"
KINDS = ("fact", "link", "technical", "frozen")
PLANS = ("keep", "move", "drop")
NO_APP = ("werkzeuge/", "website/", "docs/")
WRITE = re.compile(r"\b(?:INSERT(?:\s+OR\s+\w+)?\s+INTO|UPDATE|DELETE\s+FROM|REPLACE\s+INTO)\s+(\w+|%s)")
MEMBERS = ("get", "setdefault", "pop")


def fingerprint(catalog):
    body = {k: v for k, v in catalog.items() if k != "approval"}
    return hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def sources():
    """{path: text} of all tracked Python, JavaScript and HTML files."""
    names = subprocess.run(["git", "ls-files", "-z", "*.py", "*.js", "*.html"], cwd=ROOT, capture_output=True, check=True).stdout.decode("utf-8").split("\0")
    return {n: (ROOT / n).read_text(encoding="utf-8", errors="replace") for n in names if n and (ROOT / n).is_file()}


def app(files, ending=".py"):
    return {n: t for n, t in files.items() if n.endswith(ending) and not n.startswith(NO_APP)}


def real_schema():
    sys.path.insert(0, str(ROOT))
    import kern
    k = kern.Kern(ROOT, path=":memory:")
    tables = [r[0] for r in k.db.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    return {t: [r[1] for r in k.db.execute("PRAGMA table_info(%s)" % t)] for t in tables}


# ---------------------------------------------------------------- what the code uses
def _text(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _called(node):
    return getattr(node.func, "attr", getattr(node.func, "id", "")) if isinstance(node, ast.Call) else ""


def _keys(tree, name):
    """Keys used on the dictionary called name: x["key"], x.get("key"), x.update(key=…), "key" in x."""
    is_it = lambda n: isinstance(n, ast.Name) and n.id == name
    for n in ast.walk(tree):
        if isinstance(n, ast.Subscript) and is_it(n.value) and _text(n.slice):
            yield _text(n.slice)
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and is_it(n.func.value):
            if n.func.attr in MEMBERS and n.args and _text(n.args[0]):
                yield _text(n.args[0])
            elif n.func.attr == "update":
                yield from (w.arg for w in n.keywords if w.arg)
                yield from (_text(x) for a in n.args if isinstance(a, ast.Dict) for x in a.keys if x is not None and _text(x))
        elif isinstance(n, ast.Compare) and _text(n.left) and any(is_it(c) for c in n.comparators):
            yield _text(n.left)


@functools.lru_cache(maxsize=None)
def parsed(text):
    return ast.parse(text)


@functools.lru_cache(maxsize=None)
def state_keys(text):
    tree, found = parsed(text), set()
    for f in ast.walk(tree):
        if not isinstance(f, (ast.FunctionDef, ast.Lambda)):
            continue
        if any(a.arg == "st" for a in f.args.args):                       # all functions that receive the state call it st
            found |= set(_keys(f, "st"))
        for n in ast.walk(f):
            if isinstance(n, ast.Assign) and _called(n.value) == "state_get" and isinstance(n.targets[0], ast.Name):
                found |= set(_keys(f, n.targets[0].id))
    named = {f.name: f for f in ast.walk(tree) if isinstance(f, ast.FunctionDef)}
    for n in ast.walk(tree):
        if _called(n) == "state_update" and n.args:
            f = n.args[0] if isinstance(n.args[0], ast.Lambda) else named.get(getattr(n.args[0], "id", ""))
            if f is not None and f.args.args:
                found |= set(_keys(f, f.args.args[0].arg))
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "get" and _called(n.func.value) == "state_get" and n.args and _text(n.args[0]):
            found.add(_text(n.args[0]))
        elif isinstance(n, ast.Subscript) and _called(n.value) == "state_get" and _text(n.slice):
            found.add(_text(n.slice))
    return found


def setting_keys(files):
    found = set()
    for path, name in (("cockpit.py", "DEFAULT_CONFIG"), ("server.py", "APP_DEFAULTS")):
        for n in parsed(files[path]).body:
            if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == name:
                found |= {_text(k) for k in n.value.keys}
    return found


def data_files(files):
    """First name below the data folder: DATA_DIR / "name"."""
    return {m for t in app(files).values() for m in re.findall(r'DATA_DIR\s*/\s*\(?\s*"([^"]+)"', t)}


def browser_keys(files):
    return {m for e in (".js", ".html") for t in app(files, e).values() for m in re.findall(r'(?:local|session)Storage\.setItem\(\s*["\'`]([^"\'`]+)', t)}


def writers(files, tables):
    out = {}
    for path, text in app(files).items():
        got = {"*" if t == "%s" else t for t in WRITE.findall(text) if t == "%s" or t in tables}
        if got:
            out[path] = got
    return out


def openers(files):
    return {p for p, t in app(files).items() if re.search(r"\bsqlite3\.connect\(", t)}


def old_path_counts(files, patterns):
    return {name: sum(len(re.findall(p["pattern"], t)) for t in app(files).values()) for name, p in patterns.items()}


def unused(files):
    """Module functions whose name stands only once in the whole repository."""
    words = Counter(w for t in files.values() for w in re.findall(r"[A-Za-z_]\w*", t))
    return {"%s:%s" % (p, n.name) for p, t in app(files).items() for n in parsed(t).body if isinstance(n, ast.FunctionDef) and words[n.name] == 1}


# ---------------------------------------------------------------- checks: each returns a list of findings
def fields(catalog):
    return {"%s.%s" % (t, f): dict(x, table=t) for t, d in catalog["tables"].items() for f, x in d["fields"].items()}


def near(catalog, words, count=5, but=""):
    """The fields whose name or meaning is closest to the words."""
    def score(name, x):
        mine, his = words.casefold(), "%s %s %s" % (name.split(".")[1].replace("_", " "), catalog["tables"][x["table"]]["name"], x["meaning"])
        a, b = set(re.findall(r"\w{3,}", mine)), set(re.findall(r"\w{3,}", his.casefold()))
        return len(a & b) + difflib.SequenceMatcher(None, mine, x["meaning"].casefold()).ratio()
    rows = [(score(n, x), n, x) for n, x in fields(catalog).items() if n != but and x["kind"] in ("fact", "frozen")]
    return ["%s: %s, %s" % (n, catalog["tables"][x["table"]]["name"], x["meaning"]) for _, n, x in sorted(rows, key=lambda r: (-r[0], r[1]))[:count]]


def check_schema(catalog, files, schema):
    have, known = {"%s.%s" % (t, c) for t, cs in schema.items() for c in cs}, set(fields(catalog))
    out = ["Feld fehlt im Datenkatalog: %s. Gibt es die Angabe schon? Am nächsten liegen:\n      %s" % (n, "\n      ".join(near(catalog, n.split(".")[1].replace("_", " ")))) for n in sorted(have - known)]
    return out + ["Steht im Datenkatalog, aber nicht in der Datenbank: " + n for n in sorted(known - have)]


def check_meaning(catalog, files, schema):
    out, seen, old = [], {}, 0
    for n, x in fields(catalog).items():
        if x["kind"] not in KINDS or x["plan"] not in PLANS or len(x["meaning"].strip()) < 3:
            out.append("Unvollständig im Datenkatalog: " + n)
        if x["plan"] == "move" and not x.get("to"):
            out.append("Zieht um, nennt aber keinen neuen Ort: " + n)
        if "since" not in x:
            old += 1
        elif x["kind"] == "fact" and len(x.get("differs", "")) < 15:
            out.append("Neues Feld ohne „differs“: %s. Bitte sagen, worin es sich von diesen unterscheidet:\n      %s" % (n, "\n      ".join(near(catalog, x["meaning"], but=n))))
        if x["kind"] in ("fact", "frozen"):
            key = (catalog["tables"][x["table"]]["name"].casefold(), x["meaning"].casefold())
            if key in seen:
                out.append("Zweimal dieselbe Bedeutung: %s und %s" % (seen[key], n))
            seen[key] = n
    if old > catalog["baseline"]["fields"]:
        out.append("%d Felder ohne „since“, erlaubt sind %d. Neue Felder nennen die Version, in der sie dazukommen." % (old, catalog["baseline"]["fields"]))
    return out


def _compare(what, used, listed):
    return ["%s nicht im Datenkatalog: %s" % (what, x) for x in sorted(used - listed)] + ["%s steht im Datenkatalog, wird aber nicht mehr benutzt: %s" % (what, x) for x in sorted(listed - used)]


def check_stores(catalog, files, schema):
    s, state = catalog["stores"], set()
    for t in app(files).values():
        state |= state_keys(t)
    return (_compare("Eintrag in state.json", state, set(s["state"])) + _compare("Einstellung", setting_keys(files), {k for g in s["settings"].values() for k in g})
            + _compare("Datei im Datenordner", data_files(files), set(s["data_folder"])) + _compare("Speicher im Browser", browser_keys(files), set(s["browser"])))


def check_writers(catalog, files, schema):
    listed = {p: set(t) for p, t in catalog["writers"].items()}
    out = ["%s schreibt in die Tabelle %s, ist dafür aber nicht zuständig" % (p, "nach Wahl" if t == "*" else t) for p, ts in sorted(writers(files, schema).items()) for t in sorted(ts - listed.get(p, set()))]
    return out + ["%s öffnet eine eigene Datenbank" % p for p in sorted(openers(files) - set(catalog["open_database"]))]


def check_old_paths(catalog, files, schema):
    out, now = [], old_path_counts(files, catalog["old_paths"])
    for name, p in catalog["old_paths"].items():
        if now[name] > p["most"]:
            out.append("Alter Weg wächst: %s, %d statt höchstens %d Stellen (%s)" % (name, now[name], p["most"], p["ends"]))
        elif now[name] < p["most"]:
            out.append("Alter Weg ist kürzer geworden: %s, bitte „most“ auf %d senken" % (name, now[name]))
    return out


def check_unused(catalog, files, schema):
    return _compare("Ungenutzte Funktion", unused(files), set(catalog["unused"]))


def check_approval(catalog, files, schema):
    if catalog["approval"]["fingerprint"] == fingerprint(catalog):
        return []
    return ["Der Datenkatalog hat sich seit der Freigabe vom %s geändert. Der Inhaber muss die Änderung freigeben, danach: python werkzeuge/catalog_check.py --approve \"…\"" % catalog["approval"]["date"]]


CHECKS = (check_schema, check_meaning, check_stores, check_writers, check_old_paths, check_unused, check_approval)


def load():
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def dump(catalog):
    """JSON with one line per field, so that a change is easy to read."""
    text = json.dumps(catalog, ensure_ascii=False, indent=1)
    return re.sub(r"(\{|\[)\n\s+([^{}\[\]]*?)\n\s+(\}|\])", lambda m: m[1] + re.sub(r"\n\s+", " ", m[2]) + m[3], text) + "\n"


def main(args):
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    catalog = load()
    if args[:1] == ["--near"]:
        print("\n".join(near(catalog, " ".join(args[1:]), 10)))
        return 0
    if args[:1] == ["--approve"]:
        if len(" ".join(args[1:])) < 10:
            print("Bitte in Worten sagen, was freigegeben wurde.")
            return 2
        catalog["approval"] = {"date": dt.date.today().isoformat(), "what": " ".join(args[1:]), "fingerprint": fingerprint(catalog)}
        CATALOG.write_text(dump(catalog), encoding="utf-8", newline="\n")
        return 0
    files, schema, bad = sources(), real_schema(), 0
    for f in CHECKS:
        found = f(catalog, files, schema)
        bad += len(found)
        print("%-8s %s" % ("FEHLER" if found else "ok", f.__name__[6:]))
        for x in found:
            print("   ", x)
    print("Datenkatalog: %d Tabellen, %d Felder, %d Funde" % (len(schema), sum(map(len, schema.values())), bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
