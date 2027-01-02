"""Do the pages show what stands in the notes? Compares work/place with a second count that uses no code of the app (link_reader.py).

    python werkzeuge/tests/linktest.py                                   invented vault in the numbered layout, with the test of the test
    python werkzeuge/tests/linktest.py --program <folder>                the same with another version of work/place
    python werkzeuge/tests/linktest.py --real <vault> <data> <out>       a copy of a real vault in <out>. On the screen only numbers, everything else in <out>/report.md
      [--old <folder>]        also show the vault with this older version and list what changes
      [--browser]             also click through the pages in a browser, needs node and Playwright
      [--control <file>]      control list confirmed by the user, a JSON file outside the repository: {client: {"last": "2026-12-01", "people": [...], "projects": [...], "tasks": 3}}

Three kinds of results: errors of the program, doubts about the data (link_doubts.py, only suggestions) and deviations from the control list.
--real reads the vault and the data folder and writes only into <out>. Folders named in PRIVATE and projects marked as private are not copied.
"""
import argparse
import collections
import copy
import json
import os
import re
import shutil
import sqlite3
import string
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
CODE = HERE.parents[1]
sys.path.insert(0, str(HERE))
import link_doubts  # noqa: E402
import link_reader as R  # noqa: E402

PRIVATE = ("profil", "privat", "persönlich", "tagebuch", "finanz", "gesundheit", "familie")          # a folder whose name starts like this
CLIENT_MAX, PROJECT_MAX, PERSON_MAX = 30, 40, 20          # how many sections a page shows
RANK = ["last contact", "empty box", "foreign person", "foreign section", "foreign tag", "tasks", "missing person", "missing section", "missing conversation", "missing project", "script error"]
WORDS = {"last contact": "Letzter Kontakt falsch oder je Seite verschieden", "empty box": "Kasten leer, obwohl es Notizen dazu gibt", "foreign person": "Person einer anderen Organisation beim Kunden",
         "foreign section": "Abschnitt steht auf einer Seite, zu der er nicht gehört", "foreign tag": "Tag stammt aus einem anderen Abschnitt", "tasks": "Offene Aufgaben weichen von der Datenbank ab",
         "missing person": "Person fehlt", "missing section": "Abschnitt aus den Daily Notes fehlt", "missing conversation": "Gespräch fehlt", "missing project": "Projekt fehlt", "script error": "Fehlermeldung im Browser"}


class Finding:
    def __init__(self, kind, page, name, text, source=""):
        self.kind, self.page, self.name, self.text, self.source = kind, page, name, text, source

    def key(self):
        return "|".join((self.kind, self.page, self.name, self.source or self.text))


def plain(s):
    """Text without the signs of Markdown, for recognizing a section on a page."""
    s = R.LINK.sub(lambda m: m.group(1).split("|")[-1], unicodedata.normalize("NFC", s))
    return re.sub(r"[\W_]+", " ", s).strip().casefold()


def finder(entries):
    """page section {path, h, p} -> entry. A page shortens texts and shows the name of a project instead of its link, so heading, target and text count."""
    by = collections.defaultdict(list)
    for e in entries:
        m = R.LINK.search(e.head)
        by[e.path].append((e, {plain(e.head), plain(R.target(m.group(1)).rsplit("/", 1)[-1]) if m else plain(e.head)}, plain(e.head + " " + e.text)))

    def find(s):
        h, points = plain(s["h"]), [plain(re.sub(r"…$", "", p))[:60] for p in s["p"]]
        points = [p for p in points if len(p) > 2]
        best, score = None, 0
        for e, heads, text in by.get(s["path"], ()):
            n = 2 * (h in heads or len(h) > 20 and any(x.startswith(h) for x in heads)) + sum(3 for p in points if p in text)
            if n > score:
                best, score = e, n
        return best
    return find


def compare(names, entries, met, pages):
    """Errors of the program."""
    out, find, today = [], finder(entries), pages["today"]
    add = lambda *a: out.append(Finding(*a))
    org = {o["name"]: i for i, o in names.orgs.items()}
    project = {p["name"]: i for i, p in names.projects.items()}
    person = {p["name"]: i for i, p in names.people.items()}
    dailies, talks = [e for e in entries if e.kind == "daily" and e.date <= today], [e for e in entries if e.kind == "talk"]
    self_ = {i for o, x in names.orgs.items() if x["art"] == "intern" for i in names.staff[o]}

    def boxes(page, name, shown, wanted, limit, allowed):
        """The sections a page shows against those that belong there."""
        got = [find(s) for s in shown]
        for s, e in zip(shown, got):
            if e is not None and e not in allowed:
                add("foreign section", page, name, "%s „%s“" % (e.date, e.head[:80]), e.path + "#" + e.head)
        if len(shown) >= limit:          # a full page ends somewhere
            oldest = min((e.date for e in got if e), default="")
            wanted = [e for e in wanted if e.date > oldest]
        missing = [e for e in wanted if e not in got]
        if missing and not shown:
            add("empty box", page, name, "%d Abschnitte erwartet, der jüngste vom %s" % (len(missing), max(e.date for e in missing)))
        for e in missing if shown else ():
            add("missing section", page, name, "%s „%s“" % (e.date, e.head[:80] or e.text[:80]), e.path + "#" + e.head)

    def last(page, name, want, shown):
        for where, day in shown.items():
            if day != want:
                add("last contact", where, name, "%s statt %s" % (day or "nichts", want or "nichts"))

    for name, o in pages["orgs"].items():
        i = org.get(name)
        if i is None:
            continue
        last("Kunde", name, R.last_contact(names, entries, met, i, today), o["last"])
        if not o.get("client"):
            continue
        # a person of the client named somewhere belongs to the client, other people of a project do not
        wanted = [e for e in dailies if i in e.orgs]
        boxes("Kundenseite", name, o["sections"], wanted, CLIENT_MAX, wanted)
        for p in o["people"]:
            if person.get(p["name"]) not in names.staff[i] and not p["other"]:
                add("foreign person", "Kundenseite", name, p["name"])
        for p in o.get("phone_people") or []:
            if person.get(p) not in names.staff[i]:
                add("foreign person", "Handy", name, p)
        for p in names.staff[i] - {person.get(x["name"]) for x in o["people"]}:
            add("missing person", "Kundenseite", name, names.people[p]["name"])
        own = {plain(t) for e in wanted for t in e.tags} | {plain(t) for p in o["projects"] for t in (pages["projects"].get(p) or {}).get("tags", [])}
        for t in o["tags"]:
            if plain(t) not in own:
                add("foreign tag", "Kundenseite", name, "#" + t)
        for e in talks:
            if i in {names.projects[p]["kunde_id"] for p in e.projects if e.path.startswith(str(Path(names.projects[p]["note"]).parent.as_posix()) + "/")} and e.path not in map(nfc, o["talks"]) and any(names.projects[p]["name"] in o["projects"] for p in e.projects):
                add("missing conversation", "Kundenseite", name, e.head[:80], e.path)
    for name, p in pages["projects"].items():
        i = project.get(name)
        if i is None:
            continue
        wanted = [e for e in dailies if i in e.projects]
        boxes("Projektseite", name, p["sections"], wanted, PROJECT_MAX, wanted)
        for x in names.team[i] - {person.get(x) for x in p["people"]}:
            add("missing person", "Projektseite", name, names.people[x]["name"])
        home = Path(names.projects[i]["note"]).parent.as_posix() + "/"
        for e in talks:
            if nfc(e.path).startswith(nfc(home)) and nfc(e.path) not in map(nfc, p["talks"]):
                add("missing conversation", "Projektseite", name, e.head[:80], e.path)
        for where, L in p["tasks"].items():
            a, b = collections.Counter(map(plain, L)), collections.Counter(map(plain, names.tasks[i]))
            if a != b and not (where != "Projektseite" and p["group"] == "done"):
                add("tasks", where, name, "%d gezeigt, %d in der Datenbank offen (%d fehlen, %d zu viel)" % (sum(a.values()), sum(b.values()), sum((b - a).values()), sum((a - b).values())))
    for name, p in pages["people"].items():
        i = person.get(name)
        if i is None:
            continue
        if i not in self_:                # the user meets nobody else when writing a note
            last("Person", name, max((d for d in met.get(i, ()) if d <= today), default=""), p["last"])
        wanted = [e for e in dailies if i in e.there]
        boxes("Kontaktkarte", name, p["sections"], wanted if i not in self_ else [], PERSON_MAX, [e for e in dailies if i in e.people])
        for e in talks if i not in self_ else ():
            if i in e.there and e.path not in map(nfc, p["talks"]):
                add("missing conversation", "Kontaktkarte", name, e.head[:80], e.path)
        for x in {x for x, team in names.team.items() if i in team} - {project.get(x) for x in p["projects"]}:
            add("missing project", "Kontaktkarte", name, names.projects[x]["name"])
    return sorted(out, key=lambda f: (RANK.index(f.kind), f.page, f.name, f.text))


nfc = lambda s: unicodedata.normalize("NFC", s)


def control(file, names, entries, pages):
    """Deviations from the list the user has confirmed."""
    out = []
    for client, want in json.loads(Path(file).read_text(encoding="utf-8")).items():
        o = pages["orgs"].get(client)
        if not o:
            out.append(Finding("control list", "Kundenseite", client, "gibt es in der App nicht"))
            continue
        have = {"people": sorted(p["name"] for p in o.get("people") or [] if not p["other"]), "projects": sorted(o.get("projects") or []),
                "tasks": sum(len((pages["projects"].get(p) or {"tasks": {"Projektseite": []}})["tasks"]["Projektseite"]) for p in o.get("projects") or [])}
        for f in ("people", "projects", "tasks"):
            if f in want and have[f] != (sorted(want[f]) if isinstance(want[f], list) else want[f]):
                out.append(Finding("control list", "Kundenseite", client, "%s: %s statt %s" % (f, have[f], want[f])))
        for where, d in o["last"].items():
            if want.get("last") and d < want["last"]:          # a later note may have been added since
                out.append(Finding("control list", where, client, "letzter Kontakt %s, bestätigt war %s" % (d or "nichts", want["last"])))
    return out


def template(names, entries, met, today, busy=8, quiet=2):
    """Control list to fill in: the clients with the most entries and two with few, counted from the notes."""
    n = collections.Counter(o for e in entries for o in e.orgs)
    L = [o for o, _ in n.most_common() if names.orgs[o]["art"] in ("kunde", "interessent")]
    return {names.orgs[o]["name"]: {"last": R.last_contact(names, entries, met, o, today), "people": sorted(names.people[p]["name"] for p in names.staff[o]),
                                    "projects": sorted(p["name"] for p in names.projects.values() if p["kunde_id"] == o), "entries": n[o], "confirmed": False} for o in L[:busy] + L[busy:][-quiet:]}


def material(names, lost, doubts_):
    """What the data checker of night.py reads: the records in short, the doubts of the fixed rules and the entries without a place."""
    N = lambda table, ids: sorted(table[i]["name"] for i in ids if i in table)
    return {"organisations": [{"name": o["name"], "short": o.get("kurz") or "", "kind": o["art"], "also": o["also"], "people": N(names.people, names.staff[i])} for i, o in names.orgs.items()],
            "people": [{"name": p["name"], "also": p["also"], "organisations": sorted(o["name"] for i, o in names.orgs.items() if k in names.staff[i])} for k, p in names.people.items()],
            "projects": [{"name": p["name"], "client": (names.orgs.get(p["kunde_id"]) or {}).get("name", ""), "people": N(names.people, names.team[i])} for i, p in names.projects.items()],
            "doubts": [{k: d[k] for k in ("text", "suggestion", "evidence")} for d in doubts_],
            "entries without a place": [{"note": e.path, "head": e.head, "text": e.text[:500]} for e in lost]}


def differences(old, new):
    """What an update changes on the pages for the same vault."""
    out = []
    for group in ("orgs", "projects", "people"):
        for name in sorted(set(old[group]) | set(new[group])):
            a, b = old[group].get(name), new[group].get(name)
            if a is None or b is None:
                out.append("%s: %s" % (name, "neu" if a is None else "fehlt"))
                continue
            for f in sorted(set(a) & set(b)):
                x, y = a[f], b[f]
                if x == y:
                    continue
                if f == "last":
                    out += ["%s, letzter Kontakt (%s): %s, vorher %s" % (name, w, y[w] or "nichts", x[w] or "nichts") for w in y if w in x and x[w] != y[w]]
                elif isinstance(y, dict):
                    out += ["%s, %s (%s): %d, vorher %d" % (name, f, w, len(y[w]), len(x[w])) for w in y if w in x and x[w] != y[w]]
                elif isinstance(y, list):
                    out.append("%s, %s: %d, vorher %d" % (name, f, len(y), len(x or [])))
                else:
                    out.append("%s, %s: %s, vorher %s" % (name, f, y, x))
    return out


def quiet_config(cfg, vault):
    """Settings without anything that reaches beyond the copy."""
    cfg.update(vault_path=str(vault), calendar_html_url="", calendar_folder_id="", calendar_url="", calendar_file="")
    cfg.setdefault("app", {}).update(mobil_on=False, mobil_dir="", unterwegs_on=False, unterwegs_url="", backup_on=False, backup_dir="", update_source="", update_every="off", prep_auto=False, stamm_web=False, workspaces=[], contacts_sync={})
    return cfg


ABSOLUTE = re.compile(r"(?:[A-Za-z]:[\\/]|\\\\|/(?:home|Users|mnt|Volumes|tmp)/|file:)")


def only_inside(x, vault, copy_):
    """Settings and states with every path into the copy. Paths to other places are emptied."""
    if isinstance(x, dict):
        return {only_inside(k, vault, copy_) if ABSOLUTE.match(k) else k: only_inside(v, vault, copy_) for k, v in x.items()}
    if isinstance(x, list):
        return [y for y in (only_inside(v, vault, copy_) for v in x) if y != ""] if any(isinstance(v, str) and ABSOLUTE.match(v) for v in x) else [only_inside(v, vault, copy_) for v in x]
    if isinstance(x, str) and ABSOLUTE.match(x):
        same = x.replace("\\", "/").casefold()
        root = str(vault).replace("\\", "/").casefold()
        return str(copy_) + x[len(root):] if same == root or same.startswith(root + "/") else ""
    return x


def show(program, vault, data, out):
    """The pages of one version, in an own process and on an own copy, because the app writes into the vault."""
    with tempfile.TemporaryDirectory(prefix="w") as t:          # short, because Windows allows only 260 characters for a path
        shutil.copytree(vault, Path(t) / "vault")
        count = lambda d: sum(1 for _ in Path(d).rglob("*.md"))
        if count(vault) != count(Path(t) / "vault"):
            raise RuntimeError("Nicht alle Notizen ließen sich kopieren, das Ergebnis wäre falsch")
        shutil.copytree(data, Path(t) / "data")
        (Path(t) / "copy.txt").write_text("", encoding="utf-8")
        f = Path(t) / "data" / "config.json"
        cfg = json.loads(f.read_text(encoding="utf-8-sig"))
        quiet_config(cfg, Path(t) / "vault")
        f.write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")
        r = subprocess.run([sys.executable, str(HERE / "link_pages.py"), str(program), str(Path(t) / "vault"), str(Path(t) / "data"), str(out)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800)
    if r.returncode:
        raise RuntimeError("Die Seiten ließen sich nicht berechnen: " + r.stderr.strip().splitlines()[-1][:200] if r.stderr.strip() else "ohne Meldung")
    return json.loads(Path(out).read_text(encoding="utf-8"))


def numbers(findings):
    return "\n".join("  %4d  %s (%s)" % (n, WORDS.get(k, "Abweichung von der Kontrollliste"), page) for (k, page), n in sorted(collections.Counter((f.kind, f.page) for f in findings).items(), key=lambda x: (RANK + ["control list"]).index(x[0][0])))


def plain(t):
    """One spelling per tag, whether a project says „Digitale Strategie“ or a note says „#digitale-strategie“."""
    return "".join(ch for ch in "-".join(nfc(t).split()).lower() if ch.isalnum() or ch in "_/-").strip("-/_")[:40]


def expected(names, entries, met, pages):
    """What the browser part must find written on the screen."""
    today, out = pages["today"], {"clients": {}, "people": {}}
    self_ = {i for o, x in names.orgs.items() if x["art"] == "intern" for i in names.staff[o]}
    for i, o in names.orgs.items():
        page = pages["orgs"].get(o["name"]) or {}
        if not page.get("client"):
            continue
        L = [e for e in entries if e.kind == "daily" and e.date <= today and i in e.orgs]
        own = {p for p in names.projects if names.projects[p]["kunde_id"] == i and names.projects[p]["name"] in page["projects"]}
        out["clients"][o["name"]] = {"last": R.last_contact(names, entries, met, i, today), "people": [names.people[p]["name"] for p in names.staff[i]], "sections": len(L),
                                     "talks": len({e.path for e in entries if e.kind == "talk" and any(nfc(e.path).startswith(nfc(Path(names.projects[p]["note"]).parent.as_posix()) + "/") for p in own)}),
                                     "tags": sorted({plain(t) for e in L for t in e.tags} | {plain(t) for p in page["projects"] for t in (pages["projects"].get(p) or {}).get("tags", [])})}
    for i, p in names.people.items():
        if i not in self_ and p["name"] in pages["people"]:
            out["people"][p["name"]] = {"last": max((d for d in met.get(i, ()) if d <= today), default="")}
    return out


def browse(program, template_, want, out, port=8871):
    """Starts a throwaway server with a copy of the vault and lets the browser part click through it. Returns the findings."""
    out.mkdir(parents=True, exist_ok=True)
    (out / "expected.json").write_text(json.dumps(want, ensure_ascii=False), encoding="utf-8")
    url, work = "http://127.0.0.1:%d" % port, Path(tempfile.mkdtemp(prefix="w"))          # short paths for Windows
    with open(out / "stand.log", "w", encoding="utf-8") as log:
        # the server of this folder, because older versions do not know all arguments; the program is the one under test
        srv = subprocess.Popen([sys.executable, str(Path(program) / "werkzeuge" / "tests" / "teststand.py"), str(work), "--port", str(port), "--vorlage", str(template_)], stdout=log, stderr=log)
    try:
        for _ in range(240):
            try:
                urllib.request.urlopen(url, timeout=2).read(1)
                break
            except OSError:
                if srv.poll() is not None:
                    raise RuntimeError("Der Teststand ist nicht gestartet, siehe stand.log")
                time.sleep(0.5)
        r = subprocess.run(["node", str(HERE / "linktest.js"), url, str(out / "expected.json"), str(out)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800)
    finally:
        srv.terminate()
        srv.wait(20)
        shutil.rmtree(work, ignore_errors=True)
    print("\nIm Browser: " + (r.stdout.strip() or r.stderr.strip()[:300]))
    if r.returncode > 1 or not (out / "findings.json").exists():
        raise RuntimeError("Der Browser-Teil ist abgebrochen")
    return [Finding(f["kind"], "Bildschirm: " + f["page"], f["name"], f["text"]) for f in json.loads((out / "findings.json").read_text(encoding="utf-8"))]


# ---------------------------------------------------------------------------------------------------------------- invented vault
def invented(program, browser=True):
    import link_world
    bad = 0

    def ok(name, good, detail=""):
        nonlocal bad
        bad += not good
        print(("ok      " if good else "FEHLER  ") + name + ("" if good or not detail else " (%s)" % detail), flush=True)
    with tempfile.TemporaryDirectory(prefix="wp-link-") as t:
        t = Path(t) / "world"
        truth = link_world.build(t)
        names, entries, met = R.read(t / "vault", "01 Daily Notes")
        # the second count itself against what was written down by hand
        N = lambda table, ids: sorted(table[i]["name"] for i in ids)
        wrong = []
        for s in truth["sections"]:
            hit = [e for e in entries if s["mark"] in e.head + e.text]
            if len(hit) != 1 or (N(names.projects, hit[0].projects), N(names.orgs, hit[0].orgs), N(names.people, hit[0].people)) != (sorted(s["projects"]), sorted(s["orgs"]), sorted(s["people"])):
                wrong.append(s["form"])
        ok("Zweitzählung stimmt bei allen %d Abschnitten mit der Vorgabe überein" % len(truth["sections"]), not wrong, ", ".join(wrong))
        ids = {o["name"]: i for i, o in names.orgs.items()}
        for o, day in truth["last"].items():
            got = R.last_contact(names, entries, met, ids[o], truth["today"])
            ok("Zweitzählung, letzter Kontakt: " + o, got == day, "%s statt %s" % (got, day))
        pages = show(program, t / "vault", t / "data", t / "pages.json")
        ok("alle Seiten lassen sich berechnen", not pages["errors"], ", ".join(pages["errors"]))
        found = compare(names, entries, met, pages)
        form = {s["mark"]: s["form"] for s in truth["sections"]}
        for kind in RANK[:-1]:
            L = [f for f in found if f.kind == kind]
            ok(WORDS[kind].replace(" falsch oder je Seite verschieden", " stimmt auf jeder Seite") if kind == "last contact" else "nicht gefunden: " + WORDS[kind], not L, "%d Mal" % len(L))
            for f in L:
                marks = [form[m] for m in re.findall(r"Merkwort\d{3}", f.source + f.text) if m in form]
                print("          %s, %s: %s%s" % (f.page, f.name, f.text, " [%s]" % marks[0] if marks else ""))
        if browser and shutil.which("node"):
            L = browse(program, t, dict(expected(names, entries, met, pages), invented=True), t / "browser")
            ok("am Bildschirm steht dasselbe wie in den Notizen", not L, "%d Abweichungen" % len(L))
            for f in L:
                print("          %s, %s: %s" % (f.page, f.name, f.text))
        selftest(ok, names, entries, met, pages, found)
        doubts(ok)
    print("\n%s" % ("Alles in Ordnung" if not bad else "%d Punkte offen" % bad))
    return bad


def selftest(ok, names, entries, met, pages, found):
    """The test of the test: an error built into the pages on purpose must be reported."""
    before = {f.key() for f in found}
    full = max((n for n, o in pages["orgs"].items() if o.get("client")), key=lambda n: len(pages["orgs"][n]["sections"]))
    proj = max(pages["projects"], key=lambda n: len(pages["projects"][n]["sections"]))
    other = next(n for n in pages["orgs"] if n != full and pages["orgs"][n].get("client") and pages["orgs"][n]["sections"])
    who = max(pages["people"], key=lambda n: len(pages["people"][n]["sections"]))
    cases = {
        "last contact": lambda p: p["orgs"][full]["last"].update(Kontakte="2001-01-01"),
        "empty box": lambda p: p["orgs"][full].update(sections=[]),
        "foreign person": lambda p: p["orgs"][full]["people"].append({"name": "Olaf Erfunden", "other": False, "last": ""}),
        "foreign section": lambda p: p["projects"][proj]["sections"].append({"path": "01 Daily Notes/%s.md" % quiet.date, "h": quiet.head, "p": [quiet.text]}),
        "foreign tag": lambda p: p["orgs"][full]["tags"].append("erfunden"),
        "tasks": lambda p: p["projects"][proj]["tasks"]["Projektseite"].append("Gibt es nicht"),
        "missing person": lambda p: p["projects"][proj].update(people=[]),
        "missing section": lambda p: p["projects"][proj]["sections"].pop(0),
        "missing conversation": lambda p: p["projects"][proj].update(talks=[]),
        "missing project": lambda p: p["people"]["Pia Platzhalter"].update(projects=[]),
    }
    quiet = next(e for e in entries if e.head.endswith("Einkauf"))
    for kind, harm in cases.items():
        p = copy.deepcopy(pages)
        harm(p)
        new = {f.kind for f in compare(names, entries, met, p) if f.key() not in before}
        ok("eingebauter Fehler wird gemeldet: " + WORDS[kind], kind in new, "gemeldet: " + (", ".join(new) or "nichts"))


def doubts(ok):
    for name, good, detail in link_doubts.selftest():
        ok(name, good, detail)


# ---------------------------------------------------------------------------------------------------------------- copy of a real vault
def private_dirs(vault, projects):
    """Folders of private projects: marked as private in the head of their note."""
    out = set()
    for f in (vault / projects).rglob("*.md") if (vault / projects).is_dir() else ():
        if f.stem.lstrip("! ") == f.parent.name:
            fm, _ = R.head_of(f.read_text(encoding="utf-8", errors="replace"))
            if "privat" in {x.casefold() for k in ("kennzeichen", "label", "tags") for x in fm.get(k) or []}:
                out.add(f.parent)
    return out


def take_copy(vault, data, out):
    """Notes of the folders the pages need and the database. Nothing is written outside of <out>."""
    dirs = {d.name.casefold(): d.name for d in vault.iterdir() if d.is_dir()}
    pick = lambda *L: next((dirs[x.casefold()] for x in L if x.casefold() in dirs), L[0])
    daily, projects = pick("01 Daily Notes", "Tage"), pick("03 Projekte", "Projekte")
    hidden, n = private_dirs(vault, projects), collections.Counter()
    for top in (pick("00 Cockpit", "System"), daily, pick("02 Inbox", "Inbox"), projects, "Organisationen", "Personen", "Termine", "System"):
        (out / "vault" / top).mkdir(parents=True, exist_ok=True)
        for base, sub, files in os.walk(vault / top):
            b = Path(base)
            keep = [d for d in sub if not d.startswith(".") and not nfc(d).casefold().lstrip(string.digits + " ").startswith(PRIVATE) and b / d not in hidden]
            n["Ordner ausgelassen"] += len(sub) - len(keep)
            sub[:] = keep
            if top in ("System",) or top.endswith("Cockpit"):      # only what the app needs to start, no briefings and no logs
                sub[:] = []
                continue
            for name in files:
                to = out / "vault" / (b / name).relative_to(vault)
                try:
                    to.parent.mkdir(parents=True, exist_ok=True)
                    if name.lower().endswith(".md"):
                        shutil.copy2(b / name, to)
                        n["Notizen"] += 1
                    else:
                        to.touch()
                        n["leere Platzhalter"] += 1
                except OSError:
                    n["Notizen nicht lesbar" if name.lower().endswith(".md") else "Platzhalter ausgelassen"] += 1
    src = sqlite3.connect((vault / "System" / "kern.db").as_uri() + "?mode=ro", uri=True)
    dst = sqlite3.connect(str(out / "vault" / "System" / "kern.db"))
    src.backup(dst)
    src.close()
    dst.close()
    (out / "data").mkdir()
    for f in ("config.json", "state.json", "aliases.json"):
        if (data / f).is_file():
            x = json.loads((data / f).read_text(encoding="utf-8-sig"))
            (out / "data" / f).write_text(json.dumps(only_inside(x, vault, out / "vault"), ensure_ascii=False), encoding="utf-8")
    f = out / "data" / "config.json"
    f.write_text(json.dumps(quiet_config(json.loads(f.read_text(encoding="utf-8-sig")), out / "vault"), ensure_ascii=False), encoding="utf-8")
    return daily, n


def real(o):
    vault, data, out = (Path(x).resolve() for x in o.real)
    for a in (vault, data):
        if out == a or a in out.parents or out in a.parents:
            sys.exit("Der Arbeitsordner muss außerhalb des Notizordners und des Datenordners liegen")
    if (out / "vault").exists():
        if not (out / "copy.txt").exists():
            sys.exit("Der Arbeitsordner enthält etwas anderes: %s" % out)
        shutil.rmtree(out / "vault")
        shutil.rmtree(out / "data", ignore_errors=True)
    out.mkdir(parents=True, exist_ok=True)
    (out / "copy.txt").write_text("Kopie für linktest.py, kann gelöscht werden\n", encoding="utf-8")
    daily, n = take_copy(vault, data, out)
    if n["Notizen nicht lesbar"]:
        sys.exit("%d Notizen ließen sich nicht kopieren, vermutlich ist der Pfad zu lang. Nimm einen kürzeren Arbeitsordner, zum Beispiel C:\\wp" % n["Notizen nicht lesbar"])
    print("Kopiert: " + ", ".join("%d %s" % (x, k) for k, x in n.items()))
    names, entries, met = R.read(out / "vault", daily)
    print("Gezählt: %d Kunden und Organisationen, %d Personen, %d Projekte, %d Einträge" % (len(names.orgs), len(names.people), len(names.projects), len(entries)))
    pages = show(o.program, out / "vault", out / "data", out / "pages.json")
    found = compare(names, entries, met, pages) + (control(o.control, names, entries, pages) if o.control else [])
    broken = ""
    if o.browser:
        try:
            found += browse(o.program, out, expected(names, entries, met, pages), out / "browser")
        except (RuntimeError, subprocess.TimeoutExpired) as e:          # what was counted is kept, the night goes on with it
            broken = str(e)[:200]
    data_ = link_doubts.look(names, entries, met, pages["today"])
    change = differences(show(o.old, out / "vault", out / "data", out / "pages-old.json"), pages) if o.old else []
    seen_file = out / "seen.json"
    seen = set(json.loads(seen_file.read_text(encoding="utf-8"))) if seen_file.exists() else set()
    now = {f.key() for f in found} | {d["key"] for d in data_}
    fresh, fresh_data = [f for f in found if f.key() not in seen], [d for d in data_ if d["key"] not in seen]
    seen_file.write_text(json.dumps(sorted(now), ensure_ascii=False), encoding="utf-8")
    if not o.control:
        (out / "control-list.json").write_text(json.dumps(template(names, entries, met, pages["today"]), ensure_ascii=False, indent=1), encoding="utf-8")
    L = ["# Prüfung vom %s, Version %s" % (pages["today"], pages["version"]), "", "Neu: %d Fehler der App, %d Auffälligkeiten in den Daten. Schon bekannt: %d." % (len(fresh), len(fresh_data), len(now & seen)), ""]
    L += ["Der Browser-Teil ist abgebrochen, Abweichungen am Bildschirm fehlen hier.", ""] if broken else []
    L += ["## Fehler der App", ""]
    for kind in RANK + ["control list"]:
        X = [f for f in fresh if f.kind == kind]
        if X:
            L += ["### %s (%d)" % (WORDS.get(kind, "Abweichung von der Kontrollliste"), len(X)), ""] + ["- %s, %s: %s%s" % (f.page, f.name, f.text, " (`%s`)" % f.source.split("#")[0] if f.source else "") for f in X] + [""]
    L += ["## Vorschläge zu den Daten", "", "Geändert wurde nichts. Jeder Vorschlag gilt erst, wenn du ihn bestätigst.", ""]
    L += ["- %s %s Beleg: %s" % (d["text"], d["suggestion"], d["evidence"]) for d in fresh_data] + [""]
    if o.old:
        L += ["## Was sich gegenüber der Vorversion ändert (%d)" % len(change), ""] + ["- " + x for x in change]
    (out / "report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    lost = [e for e in entries if not (e.projects or e.orgs or e.people)]
    (out / "without.json").write_text(json.dumps([{"path": e.path, "head": e.head} for e in lost], ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "found.json").write_text(json.dumps([{"page": f.page, "name": f.name, "text": f.text} for f in found], ensure_ascii=False), encoding="utf-8")
    (out / "data.json").write_text(json.dumps(material(names, lost, data_), ensure_ascii=False, indent=0), encoding="utf-8")
    print("Ohne Zuordnung, von App und Zweitzählung gleich gesehen: %d" % len(lost))
    print("\nFehler der App: %d, davon neu %d\n%s" % (len(found), len(fresh), numbers(found)))
    print("\nAuffälligkeiten in den Daten: %d, davon neu %d" % (len(data_), len(fresh_data)))
    for k, x in collections.Counter(d["kind"] for d in data_).most_common():
        print("  %4d  %s" % (x, k))
    if o.old:
        print("\nÄnderungen gegenüber der Vorversion: %d" % len(change))
    if pages["errors"]:
        print("\nSeiten mit Programmfehler: %d" % len(pages["errors"]))
    if broken:
        sys.exit(broken)
    print("\nEinzelheiten stehen nur in report.md im Arbeitsordner.")
    return len(found)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--program", default=str(CODE))
    ap.add_argument("--real", nargs=3, metavar=("VAULT", "DATA", "OUT"))
    ap.add_argument("--old")
    ap.add_argument("--control")
    ap.add_argument("--browser", action="store_true", help="with --real: also click through the pages")
    ap.add_argument("--no-browser", action="store_true", help="invented vault without the browser part")
    a = ap.parse_args()
    sys.exit(1 if (real(a) if a.real else invented(a.program, not a.no_browser)) else 0)
