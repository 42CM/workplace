"""Probe einer neuen Version mit einer Kopie der echten Daten. Liest den Workplace-Ordner und den Datenordner, schreibt nur in den Arbeitsordner.

    python werkzeuge/tests/trialrun.py <Programm> <Workplace-Ordner> <Datenordner> <leerer Arbeitsordner>

Kopiert werden Notizen und Datenbank, andere Dateien nur als leere Platzhalter. Dann startet die neue Version auf der Kopie ohne Netz, ohne KI und ohne
Mikrofon. report.txt enthält nur Zahlen und Gründe. details.json enthält Inhalte und bleibt auf diesem Rechner."""
import hashlib, json, os, shutil, sqlite3, sys
from collections import Counter
from pathlib import Path

CODE, VAULT, DATA, OUT = (Path(a).resolve() for a in sys.argv[1:5])
sys.path.insert(0, str(CODE / "werkzeuge" / "tests"))
sys.dont_write_bytecode = True
import updatetest as U  # noqa: E402

for a in (VAULT, DATA):
    if OUT == a or a in OUT.parents or OUT in a.parents:
        sys.exit("Der Arbeitsordner muss außerhalb des Workplace-Ordners und des Datenordners liegen")
if OUT.exists() and any(OUT.iterdir()):
    sys.exit("Der Arbeitsordner ist nicht leer: %s" % OUT)
OUT.mkdir(parents=True, exist_ok=True)
lines, bad = [], 0


def say(s):
    lines.append(s)
    print(s, flush=True)


def ok(name, good, detail=""):
    global bad
    bad += not good
    say(("ok      " if good else "FEHLER  ") + name + ("" if good or not detail else " (%s)" % detail))


def real():
    """Fingerabdruck der echten Dateien, die eine neue Version ändern würde."""
    L = [VAULT / "System" / "kern.db"] + [DATA / f for f in ("config.json", "state.json", "aliases.json", "hints.json")]
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in L if p.is_file()}


first = real()
tpl = OUT / "vorlage"
TEXT = (".md", ".txt", ".csv", ".json", ".ics", ".canvas")
n = Counter()
for f in VAULT.rglob("*"):
    rel = f.relative_to(VAULT)
    if any(p in (".git", ".trash", "node_modules") for p in rel.parts):
        continue
    t = tpl / "vault" / rel
    try:
        if f.is_dir():
            t.mkdir(parents=True, exist_ok=True)
        elif f.suffix.lower() in (".db", ".db-journal", ".db-wal", ".db-shm"):
            continue
        else:
            t.parent.mkdir(parents=True, exist_ok=True)
            if f.suffix.lower() in TEXT:
                shutil.copy2(f, t); n["Textdateien"] += 1
            else:
                when = f.stat().st_mtime
                t.touch(); os.utime(t, (when, when)); n["Platzhalter"] += 1
    except OSError:          # Windows without long paths, or a link without a target
        n["ohne Ziel" if f.is_symlink() and not f.exists() else "zu lang" if max(len(str(f)), len(str(t))) > 247 else "nicht lesbar"] += 1
src = sqlite3.connect((VAULT / "System" / "kern.db").as_uri() + "?mode=ro", uri=True)
dst = sqlite3.connect(str(tpl / "vault" / "System" / "kern.db"))
src.backup(dst); src.close(); dst.close()
(tpl / "data").mkdir()
for f in ("config.json", "state.json", "aliases.json", "hints.json"):
    if (DATA / f).is_file():
        shutil.copy2(DATA / f, tpl / "data" / f)
say("Kopiert: %d Textdateien, %d Platzhalter, Datenbank" % (n["Textdateien"], n["Platzhalter"]))
skipped = {k: n[k] for k in ("zu lang", "ohne Ziel", "nicht lesbar") if n[k]}
if skipped:
    say("Nicht in der Probe: " + ", ".join("%d %s" % (k, {"zu lang": "Pfad zu lang", "ohne Ziel": "Verweis ohne Ziel"}.get(w, w)) for w, k in skipped.items()))

os.environ["LOCALAPPDATA"] = str(OUT / "local")          # auch hier findet die Probe keine echte KI
work = OUT / "stand"
before, whole = U.database(tpl)
ok("Datenbank vor der Umstellung unversehrt", whole)
files = U.files(tpl)
S = U.Stand(CODE, work, 8877, OUT / "stand.log", "--vorlage", str(tpl), "--fence", str(VAULT), str(DATA))
try:
    S.ready(); S.settle()
    ui = S.post("/api/ui")
finally:
    S.stop()
after, whole = U.database(work)
ok("Datenbank nach der Umstellung unversehrt", whole)
diff = U.compare(before, after)
why = [(U.planned(d, before, after), d) for d in diff]
open_ = [d for w, d in why if not w]
say("\nEinträge je Tabelle, vorher und nachher")
for t in sorted(set(before) | set(after)):
    a, b = len(before.get(t, {})), len(after.get(t, {}))
    if a or b:
        say("  %-20s %6s %6s" % (t, a if t in before else "–", b if t in after else "–"))
say("\nGeplante Änderungen")
for w, k in Counter(w for w, _ in why if w).most_common():
    say("  %5d  %s" % (k, w))
say("")
ok("jede Änderung in der Datenbank ist geplant", not open_, "%d offen" % len(open_))
for (t, c, kind), k in Counter((d[0], d[2], "neu" if d[3] is None else "weg" if d[4] is None else "anders") for d in open_).most_common():
    say("  %5d  %s.%s %s" % (k, t, c, kind))

now = U.files(work)
gone = [f for f in files if f not in now]
other = [f for f in files if f in now and not U.file_kept(files[f], now[f])]
new = [f for f in now if f not in files]
ok("keine Datei verschwunden", not gone, "%d" % len(gone))
top = lambda L: ", ".join("%s: %d" % x for x in Counter(f.split("/")[0] for f in L).most_common()) or "keine"
say("  geänderte Dateien nach Ordner: " + top(other))
say("  neue Dateien nach Ordner:      " + top(new))

db = sqlite3.connect((work / "vault" / "System" / "kern.db").as_uri() + "?mode=ro", uri=True)
notes = {name: json.loads((db.execute("SELECT v FROM meta WHERE k = ?", (key,)).fetchone() or ["{}"])[0]) for name, key in (("Datenbank", "upgrade_270"), ("Dateien", "files_taken_over"))}
db.close()
for name, note in notes.items():
    say("\nBericht der Umstellung: %s (Zahlen)" % name)
    for k, v in note.items():
        if isinstance(v, dict):
            say("  %s: %s" % (k, ", ".join("%s %s" % x for x in v.items() if not isinstance(x[1], (list, dict)))))
        else:
            say("  %s: %s" % (k, len(v) if isinstance(v, (list, str)) else v))
    for x, k in Counter(x["what"] for x in note.get("left", [])).items():
        say("     %d × %s" % (k, x))

S = U.Stand(CODE, work, 8877, OUT / "stand.log", "--keep", "--fence", str(VAULT), str(DATA))
try:
    S.ready(); S.settle()
finally:
    S.stop()
again = [d for d in U.compare(after, U.database(work)[0]) if not U.planned(d, after, after)]
ok("ein zweiter Start ändert nichts", not again, "%d Unterschiede" % len(again))
ok("die echten Dateien sind unverändert", real() == first, "oder work/place hat währenddessen gespeichert")
say("\n%s" % ("Alles in Ordnung" if not bad else "%d Punkte offen" % bad))
(OUT / "report.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
(OUT / "details.json").write_text(json.dumps({"offen": open_, "geplant": why, "verschwunden": gone, "geändert": other, "neu": new, "umstellung": notes, "zweiter Start": again}, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
