"""The page „Dateien“ (from 2.20.0), without the interface: what counts as new, what happened to a file, questions in one's own words, a big vault.

    python werkzeuge/tests/filestest.py            all cases
    python werkzeuge/tests/filestest.py asked      one case

Everything runs on throw-away folders. All names are invented.
"""
import datetime as dt
import hashlib
import os
import random
import sys
import tempfile
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import cockpit as c  # noqa: E402
import file_history as H  # noqa: E402

c.PATHS.update(c.WP_PATHS)
CFG = {"app": {}, "paths": {}}
NOW = dt.datetime.now().replace(second=0, microsecond=0)
P = "Projekte/Stadt Musterstadt/Datenplattform/"
ago = lambda **k: (NOW - dt.timedelta(**k)).timestamp()
stamp = lambda t: dt.datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M")


def vault(files):
    root = Path(tempfile.mkdtemp(prefix="files-"))
    for rel, t in files.items():
        f = root / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"x")
        os.utime(f, (t, t))
    return root


def look(root, days=1, folder="", q="", log="", chat=None, group="", today=None, news=None):
    return H.recent(H.scan(root, H.skipped(root, CFG)), H.events(log, chat), days, folder, q, today, group, news)


def names(r):
    return [x["name"] for x in r["items"]]


def counted():
    """Folders show what is new below them. Copies, own files and hidden ones do not count."""
    r = vault({P + "Dokumente/Bericht.docx": ago(minutes=5), P + "Dokumente/Tief/Unten/Plan.xlsx": ago(minutes=9), P + "Alt.md": ago(days=20), "Projekte/Gemeinde Probe/Neu.pdf": ago(minutes=3),
               "Personen/Erika Musterfrau.md": ago(minutes=1), "Termine/2026/Runde.md": ago(minutes=1), "System/Quellen.md": ago(minutes=1), "System/Papierkorb/x/Alt.docx": ago(minutes=1), "System/Papierkorb-Archiv/y/Alt.docx": ago(minutes=1),
               ".obsidian/a.json": ago(minutes=1), P + "~$Bericht.docx": ago(minutes=1), "System/Briefings/Protokoll Routinen.md": ago(minutes=1), "System/Briefings/Zusagen.md": ago(minutes=1), "System/Briefings/Morgen.md": ago(minutes=2)})
    x = look(r)
    assert names(x) == ["Morgen.md", "Neu.pdf", "Bericht.docx", "Plan.xlsx"], names(x)
    assert x["counts"]["Projekte"] == 3 and x["counts"][P + "Dokumente"] == 2 and x["counts"][P + "Dokumente/Tief"] == 1 and x["all"] == 4, x["counts"]
    assert names(look(r, folder=P + "Dokumente")) == ["Bericht.docx", "Plan.xlsx"]
    assert names(look(r, 30, P.strip("/"))) == ["Bericht.docx", "Plan.xlsx", "Alt.md"]
    assert names(look(r, 0, P.strip("/"), group="t")) == ["Bericht.docx"]
    assert look(r, 0)["all"] == 4, "„Alle“ zählt weiter seit gestern"
    assert names(look(r, folder="Personen")) == ["Erika Musterfrau.md"], "wer den Ordner ansieht, sieht auch die Dateien von work/place"
    assert not look(r, folder="Projekte/Stadt")["items"], "ein halber Name ist kein Ordner"


def happened():
    """Only what the log or an order proves. Everything else is „Geändert“. A moved file keeps its story."""
    a, b, d, e, f = (P + "Dokumente/" + n for n in ("Folien (V2).pptx", "Notiz.md", "Bericht.docx", "Eingang.pdf", "Von Hand.docx"))
    r = vault({a: ago(hours=2), b: ago(hours=1), d: ago(days=9), e: ago(hours=4), f: ago(minutes=10)})
    log = "\n".join("- %s · %s" % (stamp(t), s) for t, s in (
        (ago(hours=30), "Dokument fertig: " + a), (ago(hours=2), "KI-Änderung fertig: %s (Folie 3 gekürzt (zwei Punkte))" % a), (ago(hours=5), "Früherer Stand wiederhergestellt: " + b),
        (ago(days=9), "Dokument fertig: Projekte/Alt/Bericht.docx"), (ago(hours=3), "Verschoben: Projekte/Alt/Bericht.docx → " + d), (ago(hours=4), "Inbox Upload: „Scan.pdf“ abgelegt in %s; „Weg.pdf“ abgelegt in Projekte/Weg.pdf" % e),
        (ago(days=2), "KI-Änderung fehler: %s (nichts)" % f), (ago(hours=1), "kein bekannter Satz: " + f))) + "\nunlesbar\n- 2026-99-99 10:00 · Dokument fertig: x.docx\n"
    chat = {a: [{"at": dt.datetime.fromtimestamp(ago(hours=2)).isoformat(), "modus": "aendern", "status": "fertig", "text": "Kürze Folie 3"}, {"at": "kaputt", "modus": "frage", "status": "antwort", "text": "Worum geht es?"}]}
    x = {i["name"]: i["what"] for i in look(r, 7, log=log, chat=chat)["items"]}
    assert x == {"Folien (V2).pptx": "Von der KI geändert", "Notiz.md": "Geändert", "Bericht.docx": "Verschoben", "Eingang.pdf": "Aus der Inbox abgelegt", "Von Hand.docx": "Geändert"}, x
    known = H.events(log, chat)
    S = [(e["what"], e["note"]) for e in H.story(a, ago(hours=2), known)]
    assert S == [("Von der KI geändert", "Kürze Folie 3"), ("Von der KI erstellt", "")], S
    S = [e["what"] for e in H.story(d, ago(days=9), known)]
    assert S == ["Verschoben", "Von der KI erstellt"], S
    S = [(e["what"], e["note"]) for e in H.story(b, ago(hours=1), known, [{"when": dt.datetime.fromtimestamp(ago(hours=8)).isoformat(), "label": "Notiz bearbeitet: Notiz", "ai": False}])]
    assert S == [("Geändert", ""), ("Früherer Stand wiederhergestellt", ""), ("Geändert", "Notiz bearbeitet: Notiz")], S


def transfer():
    """Hundreds of files at once are one transfer with a sentence, single changes stay visible beside it."""
    files = {"Projekte/Kopie/%d/Datei %d.md" % (i % 5, i): ago(minutes=30) + i * .2 for i in range(400)}
    r = vault(dict(files, **{P + "Mein Text.docx": ago(minutes=2), P + "Zwei.docx": ago(minutes=60)}))
    x = look(r)
    assert names(x) == ["Mein Text.docx", "Zwei.docx"] and x["all"] == 2 and "Projekte/Kopie" not in x["counts"], (names(x), x["all"])
    assert len(x["bulk"]) == 1 and x["bulk"][0]["n"] == 400 and x["bulk"][0]["dir"] == "Projekte/Kopie" and len(x["bulk"][0]["items"]) == H.SHOW_BULK, x["bulk"][0]["n"]
    assert look(r, folder="Projekte/Kopie/3")["bulk"][0]["n"] == 80 and not look(r, folder=P.strip("/"))["bulk"]
    assert look(r, 0, "Projekte/Kopie")["total"] == 400, "„Alle“ zeigt jede Datei"


def asked():
    """Spoken questions: kind, day and words are taken apart, the rest has to stand in name or place."""
    day = dt.date(2026, 12, 23)          # a Wednesday
    def u(q):
        x = H.understand(q, day)
        return x["kind"], x["since"] and x["since"].isoformat(), x["until"] and x["until"].isoformat(), " ".join(x["words"])
    for q, want in (("die Präsentation von gestern zur Datenplattform", ("pres", "2026-12-22", "2026-12-22", "datenplattform")), ("Wo liegt das Word-Dokument von heute?", ("text", "2026-12-23", "2026-12-23", "")),
                    ("Folien vom Montag", ("pres", "2026-12-21", "2026-12-21", "")), ("Tabellen vom Mittwoch", ("table", "2026-12-16", "2026-12-16", "")), ("pdf aus der letzten Woche", ("pdf", "2026-12-14", "2026-12-20", "")),
                    ("Notizen diese Woche Musterstadt", ("note", "2026-12-21", "2026-12-23", "musterstadt")), ("Bericht letzten Monat", ("", "2026-11-01", "2026-11-30", "bericht")), ("vorgestern", ("", "2026-12-21", "2026-12-21", "")),
                    ("the presentation from yesterday about data", ("pres", "2026-12-22", "2026-12-22", "data")), ("Heuteplan", ("", None, None, "heuteplan")), ("Angebot 2026", ("", None, None, "angebot 2026")), ("???", ("", None, None, ""))):
        assert u(q) == want, (q, u(q))
    r = vault({P + "Dokumente/Lenkungskreis_Folien.pptx": ago(hours=1), P + "Dokumente/Übersicht Straßen.docx": ago(days=200), "Projekte/Gemeinde Probe/Plan.pptx": ago(hours=1), "Personen/Alex Beispiel.md": ago(hours=1)})
    assert names(look(r, q="Präsentation Datenplattform")) == ["Lenkungskreis_Folien.pptx"]
    assert names(look(r, q="uebersicht strassen")) == ["Übersicht Straßen.docx"], "die Suche geht über den ganzen Vault, nicht nur über den Zeitraum"
    x = look(r, q="Präsentation Lenkungskreis Radweg")
    assert names(x) == ["Lenkungskreis_Folien.pptx"] and x["asked"]["part"]
    x = look(r, folder="Projekte/Gemeinde Probe", q="Lenkungskreis")
    assert not x["items"] and x["elsewhere"] == 1
    assert not look(r, q="Alex Beispiel")["items"], "Kontakte stehen unter Kontakte"


def reads_only():
    """Looking changes nothing: no file is written, moved or touched, neither in the vault nor in the data folder."""
    r = vault({P + "Dokumente/%d.docx" % i: ago(hours=i) for i in range(40)})
    data = vault({"state.json": ago(days=1)})
    c.DATA_DIR = data
    see = lambda: [(f.as_posix(), f.stat().st_mtime_ns, hashlib.sha1(f.read_bytes()).hexdigest()) for d in (r, data) for f in sorted(d.rglob("*")) if f.is_file()]
    before, F = see(), H.Files()
    L, busy, _ = F.get(r, CFG)
    assert len(L) == 40 and not busy
    H.recent(L, H.events(H.log_tail(r)), 30, "", "docx")
    assert see() == before


def follows():
    """A new, a deleted and a moved file show after the next look, another vault starts with an empty list."""
    r, F = vault({P + "Eins.docx": ago(hours=1)}), H.Files()
    assert len(F.get(r, CFG)[0]) == 1
    (r / P / "Zwei.docx").write_bytes(b"x")
    assert len(F.get(r, CFG)[0]) == 1, "innerhalb weniger Sekunden gilt die Liste"
    F.stale()
    assert len(F.get(r, CFG)[0]) == 2
    (r / P / "Eins.docx").unlink()
    F.stale()
    assert [x[0] for x in F.get(r, CFG)[0]] == [P + "Zwei.docx"]
    assert F.get(vault({"Inbox/a.md": ago(hours=1)}), CFG)[0][0][0] == "Inbox/a.md"


def big():
    """13,250 files on up to 17 levels: reading and answering stay far below a second, asking again costs nothing."""
    random.seed(1)
    r = Path(tempfile.mkdtemp(prefix="files-big-"))
    dirs = [r / "Projekte"]
    for i in range(1500):
        d = random.choice(dirs[-300:])
        dirs.append((dirs[0] if len(d.relative_to(r).parts) >= 17 else d) / ("O%d" % i))
        dirs[-1].mkdir(parents=True, exist_ok=True)
    for i in range(13250):
        f = random.choice(dirs) / ("Datei %d.%s" % (i, random.choice(("md", "docx", "pptx", "pdf"))))
        f.write_bytes(b"")
        t = ago(days=random.uniform(0, 700))
        os.utime(f, (t, t))
    F, t = H.Files(), time.time()
    while F.get(r, CFG)[0] is None and time.time() - t < 30:
        time.sleep(.05)
    first, L = time.time() - t, F.get(r, CFG)[0]
    t = time.time()
    x = H.recent(L, {}, 30, "", "")
    y = H.recent(L, {}, 1, "", "die Präsentation von gestern zu Datei 12")
    took = time.time() - t
    print("         %d Dateien, bis %d Ebenen: gelesen in %.2f s, beantwortet in %.2f s" % (len(L), max(f.count("/") for f, _ in L), first, took))
    assert len(L) == 13250 and x["items"] and y["asked"] and first < 30 and took < 3, (first, took)


def whole():
    """A folder shows everything it holds, old files and those of work/place too. The numbers keep their own period."""
    r = vault({P + "Neu.docx": ago(hours=1), P + "Dokumente/Alt.pdf": ago(days=200), P + "Dokumente/Woche.pdf": ago(days=4), P + "Zusagen.md": ago(days=50), "Projekte/Anderswo.txt": ago(hours=2)})
    x = look(r, 0, P, news=1)
    assert names(x) == ["Neu.docx", "Woche.pdf", "Zusagen.md", "Alt.pdf"] and x["total"] == 4, names(x)
    assert x["new"] == [P + "Neu.docx", "Projekte/Anderswo.txt"] and x["all"] == 2, x["new"]
    x = look(r, 0, P, news=7)
    assert x["counts"][P[:-1]] == 2 and P + "Dokumente/Woche.pdf" in x["new"], x
    x = look(r, 1, P, news=30)
    assert names(x) == ["Neu.docx"] and x["counts"][P[:-1]] == 2, (names(x), x["counts"])


CASES = (whole, counted, happened, transfer, asked, reads_only, follows, big)
if __name__ == "__main__":
    bad = 0
    for f in CASES:
        if len(sys.argv) > 1 and f.__name__ not in sys.argv[1:]:
            continue
        try:
            f()
            print("ok      ", f.__name__)
        except Exception:
            bad += 1
            print("FEHLER  ", f.__name__)
            traceback.print_exc()
    print("%d Fälle, %d Fehler" % (len(CASES), bad))
    sys.exit(1 if bad else 0)
