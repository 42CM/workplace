"""Volltest unter Aufsicht: startet alle Testprogramme, merkt, wenn eines hängt, und startet nur dieses neu.

    python werkzeuge/tests/watch.py <ergebnisordner>                     alle Tests, vier gleichzeitig
    python werkzeuge/tests/watch.py <ergebnisordner> fields klick -j 2   nur diese (Anfang des Namens genügt)
    python werkzeuge/tests/watch.py <ergebnisordner> --list              zeigt die Namen
    python werkzeuge/tests/watch.py <ergebnisordner> --check             Stand von außen ansehen, Rückgabe 1, wenn der Aufpasser selbst steht

Jeder Test bekommt einen eigenen frischen Teststand. Als Lebenszeichen gelten die Statusdatei (status.js) und jede neue Zeile der Ausgabe.
Zehn Minuten ohne Fortschritt oder zwei Minuten ohne Antwort des Teststands sind ein Hänger. Dann endet nur dieser Lauf, ein neuer Teststand
entsteht und der Test läuft noch einmal; der Klicktest und der Darstellungstest setzen beim offenen Prüfpunkt fort, die Feldtests beginnen von
vorn, weil ihre Teile aufeinander aufbauen. Bleibt ein Test zweimal am selben Prüfpunkt stehen, ist das ein Fund, und der Punkt wird übersprungen.

Derselbe Aufruf mit demselben Ordner setzt einen abgebrochenen Volltest fort: Fertige Tests laufen nicht noch einmal (--again wiederholt die
genannten). Mit --times <früherer ergebnisordner> gilt für Tests, die lange still sind, die damals gemessene Pause plus die Hälfte.

Im Ordner: status.json (aktueller Stand), report.md (Ergebnis mit allen Neustarts), je Test ein Ordner mit log.txt. Läuft auf Linux und macOS.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE / "fields"))
import run as fields  # noqa: E402

IDLE, STAND_SILENT, START_LIMIT, MAX_RESTARTS = 600, 120, 90, 8          # seconds, seconds, seconds, times
PLAIN = ("regeltest", "modeltest", "billingtest", "flowtest", "storagetest", "filestest", "foresighttest", "sourcetest", "sharedtest", "catalogtest", "upgradetest", "importtest", "calendartest", "mailtest", "contactstest", "conversationtest", "contactssynctest", "orglogotest", "linktest", "nighttest")
WITH_STAND = ("rueckfalltest", "aufgabentest", "seitentest", "zahlentest", "quellentest", "zeitreisetest", "journeytest", "foresightpagetest", "praesentationstest", "projecttest", "projectdesktest", "projectfilltest", "projectboardtest", "projectlinktest",
              "projectoffertest", "projectbillingtest", "controllingtest", "projectpicturetest", "todaytest", "todaylinktest", "selecttest", "taskordertest", "checkbatchtest", "crosstest", "dictationtest", "zoomtest", "inboxtest", "contactsimporttest", "contactscloudtest", "tagtest", "gapnotestest")
CLICK = {"settings": ["--seite", "einstellungen"], "manual": ["--seite", "handbuch"], "projects": ["--seite", "wp,board"], "today": ["--seite", "heute,eingang,woche,tage"],
         "contacts": ["--seite", "kontakte,kunden"], "rest": ["--ohne", "einstellungen,handbuch,wp,board,heute,eingang,woche,tage,kontakte,kunden"]}


def jobs():
    """name: dict(cmd, stand, env, after). Placeholders in cmd: {url} {work} {out}. stand is None for tests without a server."""
    J = {}
    for n in PLAIN:
        J[n] = {"cmd": [sys.executable, str(HERE / (n + ".py"))], "stand": None}
    for n in ("kreislauf", "inboxlauf"):
        J[n] = {"cmd": [sys.executable, str(HERE / (n + ".py")), "{url}", "{work}"], "stand": []}
    for n in WITH_STAND:
        J[n] = {"cmd": ["node", str(HERE / (n + ".js")), "{url}", "{work}", "{out}"], "stand": []}
    J["meetingpreptest"] = {"cmd": ["node", str(HERE / "meetingpreptest.js"), "{url}", "{work}", "{out}"], "stand": []}
    J["conversationtest-window"] = {"cmd": ["node", str(HERE / "conversationtest.js"), "{url}", "{work}", "{out}"], "stand": []}
    J["orglogotest-window"] = {"cmd": ["node", str(HERE / "orglogotest.js"), "{url}", "{work}", "{out}"], "stand": []}
    J["releasetest"] = {"cmd": ["node", str(HERE / "releasetest.js"), "{url}", "{work}", "{out}"], "stand": ["--seen", "2.2.0"]}
    J["ersterstart"] = {"cmd": ["node", str(HERE / "ersterstart.js"), "{url}", "{work}", "{out}"], "stand": ["--neu"]}
    J["vaultimporttest"] = {"cmd": ["node", str(HERE / "vaultimporttest.js"), "{url}", "{work}", "{out}"], "stand": ["--neu"]}
    J["updatetest"] = {"cmd": [sys.executable, str(HERE / "updatetest.py"), "{out}"], "stand": None}
    click = lambda *a: {"cmd": ["node", str(HERE / "klicktest.js"), "{url}", "{out}", *a], "stand": []}
    J["klick-ways"], J["klick-random"] = click("--teil", "wege"), click("--teil", "zufall")
    for n, a in CLICK.items():
        J["klick-" + n] = click("--teil", "knoepfe", "--limit", "0", *a)
    for n in ("contacts", "projects", "today"):            # the same clicks in a vault that has grown, with numbered folders and links in every form
        J["klick-grown-" + n] = dict(click("--teil", "knoepfe", "--limit", "0", *CLICK[n]), stand=["--vorlage", "grown"])
    for n in ("design", "size", "english"):
        J["display-" + n] = {"cmd": ["node", str(HERE / "displaytest.js"), "{url}", "{out}", "--part", n], "stand": []}
    for n in fields.cases():
        J["fields-" + n] = {"field": n, "after": "fields-documents-phone-1" if n == "documents-phone-2" else ""}
    return J


def now():
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def read(f, default=None):
    try:
        return json.loads(Path(f).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write(f, v):
    f = Path(f)
    t = f.with_name(f.name + ".tmp")
    t.write_text(v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(t, f)


def code_state():
    """Fingerprint of the tested state: a full test only counts when it stays the same from start to end."""
    g = lambda *a: subprocess.run(["git", *a], cwd=ROOT, capture_output=True).stdout
    h = hashlib.sha256(g("rev-parse", "HEAD") + g("diff", "HEAD", "--binary"))
    for f in sorted(g("ls-files", "-o", "--exclude-standard").decode("utf-8", "replace").splitlines()):
        h.update(f.encode() + (ROOT / f).read_bytes() if (ROOT / f).is_file() else b"")
    return h.hexdigest()[:16]


def born(pid):
    """Start time of a process, empty when it is gone. Together with the number it says for sure which process is meant."""
    return subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True, env=dict(os.environ, LC_ALL="C")).stdout.strip()


def stop(pid):
    """End a run with everything it started. Every run is the head of its own process group."""
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(pid, sig)
        except OSError:
            return
        for _ in range(20):
            time.sleep(.1)
            try:
                os.killpg(pid, 0)
            except OSError:
                return


class Run:
    """One test with its stand, from the start to the result."""

    def __init__(self, name, job, port, out, idle):
        self.name, self.job, self.port, self.dir, self.all, self.idle = name, job, port, out / name, out, idle
        self.status, self.test, self.stand = self.dir / "progress.json", None, None
        self.births, self.attempt, self.hangs, self.found, self.longest = {}, 0, [], [], 0
        shutil.rmtree(self.dir, ignore_errors=True)
        self.dir.mkdir(parents=True)
        self.t0 = time.time()
        self.start()

    def start(self):
        self.attempt += 1
        self.work, self.log = self.dir / "stand", self.dir / "log.txt"
        self.phase, self.since, self.sign, self.answer = "stand", time.time(), None, time.time()
        self.cmd, stand, self.env, self.skipped = self.job.get("cmd"), self.job.get("stand"), dict(os.environ), ""
        self.results = self.dir / ("results" if self.attempt == 1 else "results-%d" % self.attempt)
        if self.job.get("field"):
            self.results = self.all / "fields"
            self.results.mkdir(exist_ok=True)
            ready = fields.prepare(self.job["field"], self.results)
            if isinstance(ready, str):
                self.skipped = ready
                return
            script, stand, self.env = ready
            self.cmd = ["node", str(HERE / "fields" / (script + ".js")), "{url}", "{work}", "{out}"]
        self.results.mkdir(exist_ok=True)
        self.env["WP_STATUS"] = str(self.status)
        if stand is None:
            self.begin()
        else:
            shutil.rmtree(self.work, ignore_errors=True)
            with open(self.dir / "stand.log", "a", encoding="utf-8") as f:
                self.stand = subprocess.Popen([sys.executable, str(HERE / "teststand.py"), str(self.work), "--port", str(self.port), *stand], stdout=f, stderr=f, env=self.env, start_new_session=True)
            self.pidfile = Path(str(self.work) + ".pid")
            self.pidfile.write_text(str(self.stand.pid))                     # settings.js starts its server again and leaves the new number here

    def begin(self):
        part = {"url": "http://127.0.0.1:%d" % self.port, "work": str(self.work), "out": str(self.results)}
        with open(self.log, "w", encoding="utf-8") as f:
            self.test = subprocess.Popen([x.format(**part) if x in ("{url}", "{work}", "{out}") else x for x in self.cmd], stdout=f, stderr=f, env=self.env, start_new_session=True, cwd=ROOT)
        self.phase, self.since, self.answer = "test", time.time(), time.time()

    def alive(self):
        try:
            urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:%d/api/ping" % self.port, headers={"X-Cockpit": "1"}), timeout=4).read()
            return True
        except OSError:
            return False

    def step(self):
        """Last checkpoint and number of signs of life: from the status file, else from the output."""
        s = read(self.status, {})
        if s.get("step"):
            return s["step"], s.get("count", 0)
        lines = self.log.read_text(encoding="utf-8", errors="replace").strip().split("\n") if self.test and self.log.exists() else [""]
        return lines[-1][:160], len(lines)

    def pids(self):
        """Number and start time of every process group that belongs to this run."""
        P = [p.pid for p in (self.test, self.stand) if p]
        try:
            P.append(int(self.pidfile.read_text()))
        except (AttributeError, OSError, ValueError):
            pass
        for pid in P:
            if pid not in self.births:
                self.births[pid] = born(pid)
        return {str(pid): self.births[pid] for pid in P}

    def close(self):
        for pid, birth in self.pids().items():
            if birth and born(pid) == birth:
                stop(int(pid))
        for p in (self.test, self.stand):
            p and p.wait()
        self.test = self.stand = None

    def look(self):
        """Look once. Returns the result when the test has ended, else None."""
        if self.skipped:
            return self.result("offen", self.skipped)
        if self.phase == "stand":
            if self.alive():
                self.begin()
            elif self.stand.poll() is not None or time.time() - self.since > START_LIMIT:
                return self.hang("Der Teststand startet nicht", "Start des Teststands")
            return None
        code = self.test.poll()
        if code is not None:
            last = self.log.read_text(encoding="utf-8", errors="replace").strip().split("\n")[-1][:200]
            self.close()
            return self.result("Fund" if code or self.found else "ok", last, code)
        sign = (self.status.stat().st_mtime if self.status.exists() else 0, self.log.stat().st_size)
        if sign != self.sign:
            self.longest = max(self.longest, time.time() - self.since)
            self.sign, self.since = sign, time.time()
        if self.stand and self.alive():
            self.answer = time.time()
        if self.stand and time.time() - self.answer > STAND_SILENT:
            return self.hang("Der Teststand antwortet seit %d Sekunden nicht" % STAND_SILENT)
        if time.time() - self.since > self.idle:
            return self.hang("Kein Fortschritt seit %d Sekunden" % self.idle)
        return None

    def hang(self, why, at=""):
        at = at or self.step()[0]
        known, again = read(self.status) is not None, any(h["at"] == at for h in self.hangs)
        self.hangs.append({"time": now(), "test": self.name, "at": at, "why": why})
        print("NEUSTART  %s: %s, zuletzt „%s“" % (self.name, why, at), flush=True)
        self.close()
        for f in (self.log, self.dir / "stand.log"):
            if f.exists():
                os.replace(f, f.with_name("%s-%d.txt" % (f.stem, self.attempt)))
        if again:
            self.found.append("Zweimal hängen geblieben bei „%s“ (%s)" % (at, why))
            if not known:                                                   # this test cannot leave out a checkpoint
                return self.result("Fund", self.found[-1])
            s = read(self.status)
            s["skip"] = s.get("skip", []) + [at]
            write(self.status, s)
        if len(self.hangs) > MAX_RESTARTS:
            return self.result("Fund", "Nach %d Neustarts aufgegeben" % MAX_RESTARTS)
        self.start()
        return None

    def result(self, state, text, code=None):
        return {"state": state, "text": text, "code": code, "seconds": round(time.time() - self.t0), "quiet": round(self.longest), "restarts": self.hangs, "found": self.found, "ended": now()}


def report(out, R, todo, code, cover=""):
    S = {k: sum(r["state"] == k for r in R.values()) for k in ("ok", "Fund", "offen")}
    hangs = [h for r in R.values() for h in r["restarts"]]
    L = ["# Volltest work/place " + (ROOT / "version.txt").read_text(encoding="utf-8").strip(), "", "Stand %s, geprüfter Code %s" % (now(), code), "",
         "- %d Tests: %d bestanden, %d mit Funden, %d nicht prüfbar, %d noch nicht gelaufen" % (len(todo), S["ok"], S["Fund"], S["offen"], len(todo) - len(R)),
         "- %d Neustarts durch den Aufpasser" % len(hangs), "", "| Test | Ergebnis | Dauer | Letzte Meldung |", "|---|---|---|---|"]
    cell = lambda s: str(s).replace("|", "\\|").replace("\n", " ")
    L += ["| %s | %s | %d s | %s |" % (n, r["state"], r["seconds"], cell("; ".join(r["found"]) or r["text"])) for n, r in R.items()]
    if hangs:
        L += ["", "## Neustarts", "", "| Zeit | Test | Grund | Prüfpunkt |", "|---|---|---|---|"] + ["| %s | %s | %s | %s |" % (h["time"], h["test"], h["why"], cell(h["at"])) for h in hangs]
    if cover:
        L += ["", "## Prüfliste", "", "```", cover, "```"]
    write(out / "report.md", "\n".join(L) + "\n")
    return S


def check(out):
    s = read(out / "status.json")
    if not s:
        print("Noch kein Volltest in " + str(out))
        return 1
    age = (dt.datetime.now().astimezone() - dt.datetime.fromisoformat(s["time"])).total_seconds()
    print("Stand vor %d s · %d von %d fertig, %d mit Funden, %d Neustarts%s" % (age, s["done"], s["total"], s["findings"], s["restarts"], " · beendet" if s["finished"] else ""))
    for r in s["running"]:
        print("  %-28s %4d s still  %6d Lebenszeichen  %s" % (r["test"], r["quiet"], r["count"], r["step"][:100]))
    if not s["finished"] and age > 120:
        print("Der Aufpasser steht. Derselbe Aufruf ohne --check setzt den Volltest fort.")
        return 1
    return 0


def main():
    global STAND_SILENT
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("out")
    a.add_argument("tests", nargs="*")
    a.add_argument("-j", type=int, default=4)
    a.add_argument("--port", type=int, default=12100)     # browsers refuse some ports below 10100, among them 10080
    a.add_argument("--idle", type=float, default=IDLE, help="Sekunden ohne Fortschritt bis zum Neustart")
    a.add_argument("--silent", type=float, default=STAND_SILENT, help="Sekunden ohne Antwort des Teststands bis zum Neustart")
    a.add_argument("--every", type=float, default=2, help="Sekunden zwischen zwei Kontrollen")
    a.add_argument("--times", help="früherer Ergebnisordner mit gemessenen Pausen")
    a.add_argument("--jobs", help="JSON-Datei mit eigenen Tests, siehe watchtest.py")
    a.add_argument("--again", action="store_true")
    a.add_argument("--check", action="store_true")
    a.add_argument("--list", action="store_true")
    o = a.parse_args()
    out = Path(o.out).resolve()
    if o.check:
        sys.exit(check(out))
    J = read(o.jobs) if o.jobs else jobs()
    todo = [n for n in J if not o.tests or any(n.startswith(t) for t in o.tests)]
    todo = [n for n in J if n in todo or n in [J[t].get("after") for t in todo]]    # a second half needs its first half
    if o.list or not todo:
        print("\n".join(J))
        sys.exit(0 if o.list else 2)
    STAND_SILENT = o.silent
    out.mkdir(parents=True, exist_ok=True)
    old = read(out / "status.json", {})
    if old and not old.get("finished"):                                     # leftovers of a run that broke off
        for pid, birth in [x for r in old.get("running", []) for x in r["pids"].items()]:
            if birth and born(pid) == birth:
                stop(int(pid))
    code = code_state()
    known = {f.parent.name: read(f) for f in out.glob("*/result.json")}
    if known and old.get("code") not in (None, code):
        sys.exit("Der Code hat sich seit dem Beginn dieses Volltests geändert. Bitte einen neuen Ergebnisordner nehmen.")
    R = {} if o.again else {n: known[n] for n in todo if known.get(n)}
    times = {f.parent.name: read(f, {}).get("quiet", 0) for f in Path(o.times).glob("*/result.json")} if o.times else {}
    wait, live, port = [n for n in todo if n not in R], {}, {n: o.port + 10 * i for i, n in enumerate(J)}
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))

    def state(finished=False):
        run = []
        for n, r in live.items():
            step, count = r.step()
            run.append({"test": n, "step": step, "count": count, "quiet": round(time.time() - r.since), "attempt": r.attempt, "pids": r.pids()})
        write(out / "status.json", {"time": now(), "code": code, "finished": finished, "total": len(todo), "done": len(R), "findings": sum(x["state"] == "Fund" for x in R.values()),
                                    "restarts": sum(len(x["restarts"]) for x in R.values()) + sum(len(r.hangs) for r in live.values()), "running": run})
    try:
        while wait or live:
            for n in list(wait):
                before = J[n].get("after", "")
                if len(live) < o.j and before not in wait and before not in live:
                    wait.remove(n)
                    live[n] = Run(n, J[n], port[n], out, max(o.idle, 1.5 * times.get(n, 0)))
            for n, r in list(live.items()):
                e = r.look()
                if e:
                    del live[n]
                    R[n] = e
                    write(out / n / "result.json", e)
                    shutil.rmtree(r.work, ignore_errors=True) if e["state"] == "ok" else None
                    print("%-7s %-28s %4d s  %s" % (e["state"], n, e["seconds"], ("; ".join(e["found"]) or e["text"])[:160]), flush=True)
                    report(out, R, todo, code)
            state()
            time.sleep(o.every)
    finally:
        for r in live.values():
            r.close()
    cover, is_open = fields.cover(out / "fields") if all("fields-" + n in R for n in fields.cases()) and not o.jobs else ("", False)
    S = report(out, R, todo, code, cover)
    state(True)
    if code_state() != code:
        print("ACHTUNG: Der Code hat sich während des Volltests geändert, das Ergebnis gilt nicht.")
        S["Fund"] += 1
    print("%d bestanden, %d mit Funden, %d nicht prüfbar · %s" % (S["ok"], S["Fund"], S["offen"], out / "report.md"))
    if cover:
        print(cover.split("\n")[0])
    sys.exit(1 if S["Fund"] or is_open else 0)


if __name__ == "__main__":
    main()
