"""Prüft den Aufpasser (watch.py) selbst: mit kleinen Tests, die absichtlich hängen, und einem Teststand, der angehalten wird.

    python werkzeuge/tests/watchtest.py        unter einer Minute, Linux oder macOS mit Node.js
"""
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATUS = json.dumps(str(HERE / "status.js"))
JS = "(() => { const s = require(%s), fs = require('fs'), first = !fs.existsSync('MARK'); fs.appendFileSync('MARK', ''); for(const n of ['A', 'B', 'C']){ if(s.skip(n)){ console.log('ohne ' + n); continue } s.beat(n); fs.appendFileSync('MARK', n); if(n === 'B' && (%s)){ setInterval(() => {}, 1000); return } s.done(n) } console.log('Ende') })()" % (STATUS, "%s")
errors = 0


def ok(name, good, detail=""):
    global errors
    print(("ok      " if good else "FEHLER  ") + name + ("" if good else "  " + str(detail)[:600]))
    errors += not good


def main():
    with tempfile.TemporaryDirectory(prefix="wp-watchtest-") as d:
        d = Path(d)
        js = lambda mark, when: {"cmd": ["node", "-e", (JS % when).replace("MARK", str(d / mark))], "stand": None}
        jobs = {"good": js("m1", "false"), "once": js("m2", "first"), "always": js("m3", "true"),
                "mute": {"cmd": [sys.executable, "-c", "import time; print('Punkt eins', flush=True); time.sleep(999)"], "stand": None},
                "bad": {"cmd": [sys.executable, "-c", "print('1 Fehler'); raise SystemExit(1)"], "stand": None},
                "frozen": {"cmd": [sys.executable, "-c", "import time\nfor i in range(20): print('Punkt', i, flush=True); time.sleep(1)"], "stand": []}}
        (d / "jobs.json").write_text(json.dumps(jobs), encoding="utf-8")
        out = d / "out"
        cmd = [sys.executable, str(HERE / "watch.py"), str(out), "--jobs", str(d / "jobs.json"), "-j", "6", "--idle", "4", "--silent", "5", "--every", "0.5", "--port", "9950"]
        status, froze, w = out / "status.json", False, subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
        t = time.time()
        while w.poll() is None and time.time() - t < 40 and not froze:         # stop the server as soon as its test runs
            time.sleep(.3)
            r = next((x for x in json.loads(status.read_text(encoding="utf-8"))["running"] if x["test"] == "frozen"), None) if status.exists() else None
            if r and r["step"].startswith("Punkt") and len(r["pids"]) > 1:
                os.kill(int(list(r["pids"])[1]), signal.SIGSTOP)
                froze = True
        c = subprocess.run(cmd[:3] + ["--check"], capture_output=True, text=True, encoding="utf-8")
        ok("Kontrolle von außen, während er läuft", c.returncode == 0 and "Lebenszeichen" in c.stdout, c.stdout)
        text = w.communicate(timeout=100)[0]
        R = {n: json.loads((out / n / "result.json").read_text(encoding="utf-8")) for n in jobs}
        ok("Alle Tests haben ein Ergebnis, Rückgabe 1 wegen der Funde", w.returncode == 1, text)
        ok("Ein guter Test bleibt gut", R["good"]["state"] == "ok" and not R["good"]["restarts"], R["good"])
        ok("Fehler im Test ist ein Fund ohne Neustart", R["bad"]["state"] == "Fund" and not R["bad"]["restarts"], R["bad"])
        ok("Einmal hängen: Neustart, kein Fund", R["once"]["state"] == "ok", R["once"])
        a = R["always"]
        ok("Zweimal am selben Punkt: Fund, der Punkt wird übersprungen, der Rest läuft", a["state"] == "Fund" and len(a["restarts"]) == 2 and a["text"] == "Ende" and "„B“" in a["found"][0] and (d / "m3").read_text(encoding="utf-8") == "ABBC", a)
        ok("Beim Neustart beginnt der Test am offenen Punkt", (d / "m2").read_text(encoding="utf-8") == "ABBC", (d / "m2").read_text(encoding="utf-8"))
        ok("Ein Test ohne Statusdatei: zweiter Hänger beendet ihn mit Fund", R["mute"]["state"] == "Fund" and len(R["mute"]["restarts"]) == 2, R["mute"])
        ok("Der Teststand wurde angehalten und der Test danach neu gestartet", froze and R["frozen"]["state"] == "ok", R["frozen"])
        text = (out / "report.md").read_text(encoding="utf-8")
        ok("Der Bericht nennt Neustarts mit Uhrzeit und Grund", "## Neustarts" in text and "Kein Fortschritt" in text, text)
        # break off the supervisor itself: --check reports it, the same call goes on without repeating finished tests
        jobs = {"good": js("n1", "false"), "slow": js("n2", "first")}
        (d / "jobs.json").write_text(json.dumps(jobs), encoding="utf-8")
        out = d / "out2"
        cmd[2], status = str(out), out / "status.json"
        w, t, s = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL), time.time(), {}
        while time.time() - t < 20 and not (s.get("done") and s["running"][0]["step"] == "B"):
            time.sleep(.2)
            s = json.loads(status.read_text(encoding="utf-8")) if status.exists() else {}
        w.kill()
        w.wait()
        left = list(s["running"][0]["pids"])
        status.write_text(json.dumps(dict(s, time="2020-01-01T00:00:00+00:00")), encoding="utf-8")
        ok("Der stehende Aufpasser wird gemeldet", subprocess.run(cmd[:3] + ["--check"], capture_output=True).returncode == 1)
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=60)
        ok("Derselbe Aufruf setzt fort, Fertiges läuft nicht noch einmal", p.returncode == 0 and (d / "n1").read_text(encoding="utf-8") == "ABC" and (d / "n2").read_text(encoding="utf-8") == "ABABC", p.stdout + p.stderr)
        state = lambda x: subprocess.run(["ps", "-o", "stat=", "-p", str(x)], capture_output=True, text=True).stdout.strip()[:1]
        ok("Reste des abgebrochenen Laufs sind beendet", all(state(x) in ("", "Z") for x in left), left)
    print("%d Fehler" % errors if errors else "Alles in Ordnung")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
