"""Alle Feldtests nacheinander oder gleichzeitig, jeder mit eigenem frischem Teststand, danach die Prüfliste aller Knöpfe und Felder.

    python werkzeuge/tests/fields/run.py <ergebnisordner>                      alle, drei gleichzeitig
    python werkzeuge/tests/fields/run.py <ergebnisordner> today billing -j 2   nur diese Tests (Anfang des Namens genügt)

Je Test entstehen <name>.log (Ausgabe), <name>.json (bediente Elemente) und <name>.log.json (alle Prüfungen). documents-phone braucht php sowie die
Python-Pakete cryptography, segno und av, sonst wird der Test übersprungen und genannt. Ein Test gilt nur als bestanden, wenn er bis zum Ende lief.
"""
import argparse
import importlib.util
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
HELPERS = ("kit.js", "analysis-seed.js", "management-kit.js")
SEEDS = {"project-4": ("project-setup.py", "alt"), "project-5": ("project-setup.py", "null"), "contacts-4-alt": ("contacts-setup.py", "alt"), "contacts-4-leer": ("contacts-setup.py", "leer"),
         "contacts-4-ohnedb": ("contacts-setup.py", "ohnedb")}       # test: (script that makes the seeds, folder)
LIMIT = 900
HOUR = time.gmtime().tm_hour
ZONE = "Etc/GMT%+d" % (HOUR - 12)                      # noon for the tests with meetings before and after now


def cases():
    names = sorted(f.stem for f in HERE.glob("*.js") if f.name not in HELPERS and not f.stem.endswith(("-lib", "-base")))
    names.remove("contacts-4")
    names.remove("documents-phone")
    return names + [n for n in SEEDS if n.startswith("contacts-4")] + ["documents-phone-1", "documents-phone-2"]


def prepare(name, out):
    """(script, arguments of the stand, environment) of a test, or a reason why it cannot run here. watch.py uses this, too."""
    env, stand, script = dict(os.environ, **({"TZ": ZONE} if name.startswith("today") else {})), [], name
    if name in SEEDS:
        maker, folder = SEEDS[name]
        seeds = out / ("seeds-" + name)
        subprocess.run([sys.executable, str(HERE / maker), str(seeds)], check=True, capture_output=True)
        stand = ["--vorlage", str(seeds / folder)]
    if name.startswith("contacts-4"):
        script, env["MODE"] = "contacts-4", name.rsplit("-", 1)[1]
    if name.startswith("documents-phone"):
        script, env["HALF"] = "documents-phone", name[-1]
        if not shutil.which("php") or not all(importlib.util.find_spec(m) for m in ("cryptography", "segno", "av")):
            return "übersprungen, php oder ein Python-Paket fehlt"
    if name == "settings-6":
        stand = ["--neu"]
    return script, stand, env


def run(name, port, out):
    work = out / ("w-" + name)
    shutil.rmtree(work, ignore_errors=True)
    ready = prepare(name, out)
    if isinstance(ready, str):
        return name, None, ready
    script, stand, env = ready
    with open(out / (name + ".stand.log"), "w") as slog, open(out / (name + ".log"), "w", encoding="utf-8") as log:
        s = subprocess.Popen([sys.executable, str(HERE.parent / "teststand.py"), str(work), "--port", str(port), *stand], stdout=slog, stderr=slog, env=env)
        (out / ("w-" + name + ".pid")).write_text(str(s.pid))
        try:
            for _ in range(120):
                try:
                    urllib.request.urlopen("http://127.0.0.1:%d/" % port, timeout=1)
                    break
                except OSError:
                    time.sleep(.5)
            t = time.time()
            try:
                code = subprocess.run(["node", str(HERE / (script + ".js")), "http://127.0.0.1:%d" % port, str(work), str(out)], stdout=log, stderr=log, env=env, timeout=LIMIT).returncode
            except subprocess.TimeoutExpired:
                code = "Zeitgrenze"
        finally:
            pid = int((out / ("w-" + name + ".pid")).read_text())     # settings.js starts its server again
            for p in {pid, s.pid}:
                try:
                    os.kill(p, 15)
                except OSError:
                    pass
    last = (out / (name + ".log")).read_text(encoding="utf-8").strip().split("\n")[-1]
    return name, code, "%s (%d s)" % (last[:160], time.time() - t)


def cover(out):
    """(report of the check list, is something open)"""
    folder = out / "cover"
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir()
    for f in out.glob("*.json"):
        if not f.name.endswith(".log.json"):
            shutil.copy(f, folder)
    shutil.copy(HERE / "exempt.json", folder)
    r = subprocess.run(["node", str(HERE.parent / "coverage.js"), str(folder)], capture_output=True, text=True, encoding="utf-8")
    return (r.stdout.strip() or r.stderr.strip()), r.returncode != 0 or "\noffen " in r.stdout


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("out")
    a.add_argument("tests", nargs="*")
    a.add_argument("-j", type=int, default=3)
    a.add_argument("--port", type=int, default=9000)
    o = a.parse_args()
    out = Path(o.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    todo = [n for n in cases() if not o.tests or any(n.startswith(t) for t in o.tests)]
    bad = 0
    with ThreadPoolExecutor(o.j) as pool:
        for name, code, text in pool.map(lambda x: run(x[1], o.port + 10 * x[0], out), enumerate(todo)):
            bad += code not in (0, None)
            print("%-9s %-20s %s" % ("ok" if code == 0 else "offen" if code is None else "FEHLER", name, text), flush=True)
    if not o.tests:
        text, is_open = cover(out)
        print(text[:6000])
        bad += is_open
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
