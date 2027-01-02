"""Test des Nachtlaufs ohne KI: Ein Platzhalter spielt die Agenten, einer bricht ab, einer bleibt stehen.

    python werkzeuge/tests/nighttest.py

Geprüft wird, dass die Aufsicht beide neu startet, die Nacht weiterläuft, Funde eines abgebrochenen Agenten erhalten bleiben, widerlegte Funde wegfallen,
bekannte beim zweiten Lauf fehlen, die Obergrenze hält und die Sperre der Test-App Zugriffe nach außen verhindert.
"""
import json
import os
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
FAKE = r'''#!/usr/bin/env python3
import json, os, subprocess, sys, time
a = sys.argv; prompt = sys.stdin.read()
cfg = json.load(open(a[a.index("--mcp-config") + 1], encoding="utf-8"))["mcpServers"]["app"]
assert "ANTHROPIC_API_KEY" not in os.environ and a[a.index("--tools") + 1] == ""
p, n = subprocess.Popen([cfg["command"], *cfg["args"]], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8"), 0
def ask(method, **params):
    global n; n += 1
    p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": n, "method": method, "params": params}) + "\n"); p.stdin.flush()
    return json.loads(p.stdout.readline())["result"]
def use(tool, **k):
    r = ask("tools/call", name=tool, arguments=k); return r["content"][0].get("text", "Bild"), r["isError"]
ask("initialize", protocolVersion="2025-06-18", capabilities={}); names = [t["name"] for t in ask("tools/list")["tools"]]
def walk(name):
    text, bad = use("look", find=name); nr = [int(l.split(":")[0]) for l in text.split("KLICKBAR")[1].splitlines() if l.split(": ", 1)[-1].split(" ↓")[0].startswith(name)]
    if nr: use("click", n=nr[0])
mode, again = cfg["args"][1], "Ein früherer Versuch brach ab" in prompt
find = lambda t: dict(title=t, where="Kunden", steps="Kunden öffnen", expected="Inhalt", kind="app", weight=1)
if mode == "app":
    text, bad = use("look"); assert not bad and "KLICKBAR" in text, text
    text, bad = use("look", find="Kontakte"); nr = next(int(l.split(":")[0]) for l in text.split("KLICKBAR")[1].splitlines() if ": Kontakte" in l)
    text, bad = use("click", n=nr); assert not bad and "NEU ZU SEHEN" in text, text
    assert use("picture")[0] == "Bild" and use("click", n=99999)[1]
    early = use("done", summary="Zu früh"); assert early[1] and "Noch nicht fertig" in early[0], early
    for page in ("Heute", "Kalender", "Board", "Inbox", "Projekte", "Daily Notes", "Kontakte", "Personen"): walk(page)
    if "Querdenker" in prompt or "ungeduldig" in prompt:
        if not again: use("report", **find("Fund vor dem Abbruch")); sys.exit(3)
        assert "Fund vor dem Abbruch" in prompt
    elif "Arbeitstag" in prompt:
        if not again: time.sleep(600)
        use("report", **find("Fund nach dem Stillstand"))
    elif "Kundengespräche" in prompt: use("report", **find("Harmloser Fund"))
elif mode == "data":
    assert "<<<MATERIAL" in prompt and "report" not in names
    use("suggest", title="Person doppelt", record="Person", correction="Zusammenlegen", evidence="Wortlaut", certain=1)
elif mode == "check":
    early = use("verdict", id="clients-1", holds=True, why="Ohne Nachsehen"); assert early[1] and "selbst in der App" in early[0], early
    for x in ("clients-1", "contrary-1", "morning-1"):
        use("look"); use("look", find="Kunden"); use("verdict", id=x, holds=x != "clients-1", why="Nachgestellt")
else: use("verdict", id="data-1", holds=True, why="Belegt")
use("done", summary="Alles angesehen."); p.stdin.close(); p.wait()
print(json.dumps({"subtype": "success", "total_cost_usd": 0.5, "usage": {"input_tokens": 10, "output_tokens": 5, "cache_read_input_tokens": 100}}))
'''


def main():
    bad = 0

    def ok(name, good, detail=""):
        nonlocal bad
        bad += not good
        print(("ok      " if good else "FEHLER  ") + name + ("" if good else "  %s" % (detail,)), flush=True)
    with tempfile.TemporaryDirectory(prefix="n", ignore_cleanup_errors=True) as t:
        t = Path(t)
        (t / "bin").mkdir()
        f = t / "bin" / "claude"
        f.write_text(FAKE, encoding="utf-8")
        f.chmod(f.stat().st_mode | stat.S_IXUSR)
        if os.name == "nt":
            (t / "bin" / "claude.cmd").write_text('@"%s" "%%~dp0claude" %%*\r\n' % sys.executable, encoding="utf-8")
        env = dict(os.environ, PATH=str(t / "bin") + os.pathsep + os.environ["PATH"], NIGHT_IDLE="45", ANTHROPIC_API_KEY="erfunden", PYTHONUTF8="1")
        night = lambda *a: subprocess.run([sys.executable, str(HERE / "night.py"), str(t / "o"), "--grown", "--only", "agents", "--steps", "8", *a], env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1500)
        r = night()
        st = json.loads((t / "o" / "status.json").read_text(encoding="utf-8"))
        S, page = st["steps"], (t / "o" / "report.html").read_text(encoding="utf-8")
        ok("alle Schritte kommen ans Ende", all(x["state"] == "fertig" for x in S.values()), (S, r.stderr[-400:]))
        ok("abgebrochener und stehender Agent wurden einmal neu gestartet", (S["contrary"].get("attempt"), S["morning"].get("attempt"), S["clients"].get("attempt")) == (2, 2, 1), S)
        ok("Fund vor dem Abbruch bleibt erhalten", "Fund vor dem Abbruch" in page and "Fund nach dem Stillstand" in page)
        ok("widerlegter Fund steht nur bei den widerlegten", "Harmloser Fund" in page.split("Widerlegte Funde")[-1] and "Harmloser Fund" not in page.split("Widerlegte Funde")[0])
        ok("Vorschlag zu den Daten mit Beleg", "Person doppelt" in page and "Wortlaut" in page)
        ok("Bilder sind im Bericht", "data:image/png" in page)
        r = night("--budget", "0.6", "--roles", "clients,contrary,morning")
        st, page = json.loads((t / "o" / "status.json").read_text(encoding="utf-8")), (t / "o" / "report.html").read_text(encoding="utf-8")
        ok("Obergrenze hält", any("Obergrenze" in x["state"] for x in st["steps"].values()) and "Nicht vollständig" in page, st)
        ok("bekannte Funde fehlen beim zweiten Lauf", "Fund vor dem Abbruch" not in page and "Person doppelt" not in page)
        import night as program
        n = program.Night(type("O", (), {"ordner": str(t / "p"), "hours": 1})())
        n.fixed("crash", [sys.executable, "-c", "raise SystemExit(1)"], 1, "Ergebnis")
        n.fixed("found", [sys.executable, "-c", "print('Ergebnis'); raise SystemExit(1)"], 1, "Ergebnis")
        n.copy.rmdir()
        ok("abgestürztes Programm gilt nicht als fertig, eines mit Funden schon", "gescheitert" in n.steps["crash"]["state"] and n.steps["found"]["state"] == "fertig", n.steps)
        # the fence, tried from inside the same program
        code = ("import sys,os,sqlite3,subprocess;sys.path.insert(0,%r);import teststand as s;from pathlib import Path\n"
                "h,v=Path(%r),Path(%r);h.mkdir();v.mkdir();(v/'a.md').write_text('x');s.fence(h,[v]);(h/'b').write_text('y');n=0\n"
                "for f in (lambda:(v/'a.md').read_text(),lambda:(v/'a.md').unlink(),lambda:(v/'c').write_text('z'),lambda:(v/'a.md').rename(h/'a'),lambda:os.listdir(v),lambda:sqlite3.connect(str(v/'k.db')),"
                "lambda:(v.parent/'frei').write_text('z'),lambda:subprocess.Popen(['git','--version'])):\n"
                " try: f()\n"
                " except PermissionError: n+=1\n"
                "print(n)" % (str(HERE), str(t / "home"), str(t / "closed")))
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
        ok("Sperre verhindert alle acht Zugriffe nach außen", r.stdout.strip() == "8" and (t / "closed" / "a.md").exists(), (r.stdout, r.stderr[-300:]))
    print("\n%s" % ("Alles in Ordnung" if not bad else "%d Punkte offen" % bad))
    return bad


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
