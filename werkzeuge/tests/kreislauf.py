"""Kreislauftest: Steht jede Angabe überall gleich, in der Datenbank, in den Notizen und in jeder Ansicht?

Aufruf: python werkzeuge/tests/teststand.py /tmp/stand --port 8801     (in einem zweiten Fenster)
        python werkzeuge/tests/kreislauf.py http://127.0.0.1:8801 /tmp/stand

Jeder Schritt ändert etwas auf einem Weg (Datenbankseite, Board, Projektseite, Kontakte, Kalender, Notiz in einem anderen
Programm) und vergleicht danach ALLE Wege: Datenbank, Notizdatei, Board, Projektseite, Kontakte, Kalender, Protokoll.
Nur gegen einen Teststand laufen lassen, nie gegen einen echten Ordner.
"""
import base64
import datetime as dt
import fnmatch
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.error
import urllib.request
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

B, STAND = sys.argv[1].rstrip("/"), Path(sys.argv[2])
V = STAND / "vault"
HEUTE = dt.date.today()
tag = lambda n: (HEUTE + dt.timedelta(days=n)).isoformat()
werktag = lambda n: [x for x in (HEUTE + dt.timedelta(days=i) for i in range(1, 9)) if x.weekday() < 5][n - 1].isoformat()      # Vorbereitungen und Hinweise hängen an Arbeitstagen
funde, gut, schritt = [], 0, ""


class Nein(Exception):
    """Der Server hat abgelehnt (mit Begründung)."""


benutzt, befehle = set(), set()      # für die Prüfung auf Vollständigkeit am Ende


def post(pfad, **d):
    benutzt.add(pfad)
    befehle.add(d.get("op"))
    r = urllib.request.Request(B + pfad, json.dumps(d).encode(), {"X-Cockpit": "1", "Content-Type": "application/json"})
    try:
        return json.load(urllib.request.urlopen(r, timeout=60))
    except urllib.error.HTTPError as e:
        raise Nein(json.loads(e.read().decode() or "{}").get("error", str(e)))


def ui(force=False):
    r = urllib.request.Request(B + "/api/ui" + ("?force=1" if force else ""), headers={"X-Cockpit": "1"})
    u = json.load(urllib.request.urlopen(r, timeout=60))
    benutzt.add("/api/ui")
    return dict(u.get("app") or {}, **u)


def ist(was, a, b):
    global gut
    if a == b:
        gut += 1
        return True
    if isinstance(a, list) and isinstance(b, list) and len(a) + len(b) > 6:        # bei langen Listen nur den Unterschied zeigen
        a, b = "nur links: %s" % [x for x in a if x not in b], "nur rechts: %s" % [x for x in b if x not in a]
    funde.append("%s · %s: %r statt %r" % (schritt, was, a, b))
    print("✗", funde[-1][:400])
    return False


def rows(typ, alle=False):
    return post("/api/v3/kern/rows", typ=typ, deleted=alle)["rows"]


def zeile(typ, wert, feld=None):
    feld = feld or {"aufgabe": "text", "termin": "titel"}.get(typ, "name")
    return next((r for r in rows(typ, True) if r[feld] == wert or r.get("nr") == wert), None)


def do(op, **d):
    return post("/api/v3/kern/do", op=op, **d)


def act(op, **d):
    return post("/api/v2/wp/act", op=op, **d)


def remove(p, seconds=10):
    """Löscht eine Datei. Liest die App sie gerade, verweigert Windows das kurz, deshalb mehrere Versuche."""
    end = time.time() + seconds
    while True:
        try:
            return p.unlink()
        except PermissionError:
            if time.time() > end:
                raise
            time.sleep(0.1)


def lies(rel):
    return (V / rel).read_text(encoding="utf-8")


def suggested(*words, op="take"):
    """Notizen ändern keine Daten: Zeilen von außerhalb sind Vorschläge. Erst dieser Aufruf (der Klick) übernimmt sie oder lehnt sie ab."""
    note_at_rest()
    L = [x for x in post("/api/v3/tasks/match", op="view")["notes"] if any(w in x["text"] for w in words)]
    ist("Vorschlag, noch keine Aufgabe", (len(L), [r["text"] for r in rows("aufgabe", True) if any(w in r["text"] for w in words)]), (len(words), []))
    post("/api/v3/tasks/match", op=op, keys=[x["key"] for x in L]); ui(True)


def aufgabe_in_notiz(nr):
    """(Pfad, Zeile) der Aufgabe mit dieser Nummer; mehr als eine Heimat ist ein Fehler."""
    L = [(p.relative_to(V).as_posix(), z) for p in V.rglob("*.md") if "Papierkorb" not in p.parts
         for z in p.read_text(encoding="utf-8").split("\n") if re.search(r"🆔 %s(?!\d)" % re.escape(nr), z) and re.match(r"\s*[-*] \[", z)]
    return L


glatt = lambda s: re.sub(r"\s+", " ", re.sub(r"\[\[([^\]|]*\|)?([^\]]*)\]\]", r"\2", str(s or ""))).strip()


def abgleich(U=None):
    """Alle Einträge auf allen Wegen vergleichen."""
    U = U or ui()
    # Aufgaben: Board gegen Datenbank gegen Notiz
    db = {r["nr"]: r for r in rows("aufgabe")}
    board = {t["tid"]: t for t in U["boardT"] if t.get("tid")}
    ist("offene Aufgaben Board und Zusagen/Datenbank", sorted(set(board) | {z["tid"] for z in U["zusall"]}), sorted(db))       # was andere schulden, steht nur unter „Heute“ und am Projekt
    offen = {}
    for p in V.rglob("*.md"):
        if {"Papierkorb", "Vorlagen"} & set(p.parts) or p.name.startswith("Protokoll"):
            continue
        for z in p.read_text(encoding="utf-8").split("\n"):
            m = re.match(r"\s*[-*] \[ \] .*🆔 (A-\d+)", z)
            if m and "#archiv" not in z:
                offen.setdefault(m.group(1), []).append(p.relative_to(V).as_posix())
    ist("offene Aufgaben Notizen/Datenbank", sorted(offen), sorted(db))
    for nr in sorted(set(db) & set(board)):
        d, b = db[nr], board[nr]
        ist(nr + " Text", glatt(b["text"]), glatt(d["text"]))
        ist(nr + " Frist", b.get("due") or "", d["frist"])
        ist(nr + " geplant", b.get("sched") or "", d["geplant"])
        ist(nr + " Ort", b["path"], d["pfad"])
        ist(nr + " Projekt", b.get("project") if d["projekt"] else "", d["projekt"])
        ist(nr + " Spalte", b["kb"], d["spalte"])
        ist(nr + " genau eine Zeile", len(offen.get(nr, [])), 1)
        for who in d["macht"] + d["bekommt"] + d["betrifft"]:
            k = post("/api/v3/person", name=who)
            ist(nr + " auf der Karte von " + who, any(nr in x["raw"] for x in k["aufgaben"] + k["zusagen"]), True)
    # Projekte
    P = {r["name"]: r for r in rows("projekt")}
    pip = {p["name"]: p for p in U["pipeline"]}
    ist("Projekte Pipeline/Datenbank", sorted(pip), sorted(P))
    liste = {p["name"]: p for p in post("/api/v2/wp/list")["projects"]}
    ist("Projekte Projektseite/Datenbank", sorted(liste), sorted(P))
    for n in set(P) & set(pip):
        r, p = P[n], pip[n]
        ist(n + " Kunde", p["kunde"], r["kunde"])
        ist(n + " Phase", p["status"], r["phase"])
        ist(n + " Pfad", p["path"], r["notiz_pfad"])
        w = post("/api/v2/wp/view", name=n)
        ist(n + " Projektseite Nummer, Kunde, Phase", (w["nr"], w["kunde"], w["status"]), (r["nr"], r["kunde"], r["phase"]))
        da = {x["name"] for x in w["people"]}
        ist(n + " Beteiligte auf der Projektseite", sorted(set(r["beteiligte"]) - da), [])
        ist(n + " Aufgaben auf der Projektseite", sorted([t["tid"] for t in w["todos"] if t.get("tid")] + [re.search(r"A-\d+", z["raw"]).group(0) for z in w["zus"] if "🆔" in z["raw"]]), sorted(k for k, d in db.items() if d["projekt"] == n))
        kopf = lies(r["notiz_pfad"]).split("---")[1]
        for x in [r["kunde"]] + r["beteiligte"]:
            ist(n + " Projektkopf nennt " + x, x in kopf, True)
    # Kontakte
    K = post("/api/v3/kontakte")
    for typ, L in (("person", K["people"]), ("organisation", K["orgs"])):
        A, D = {x["name"]: x for x in L}, {r["name"]: r for r in rows(typ)}
        ist(typ + " Kontakte/Datenbank", sorted(A), sorted(D))
        for n in set(A) & set(D):
            a, d = A[n], D[n]
            for f in (("funktion", "email", "telefon", "status") if typ == "person" else ("art", "kurz", "region", "ort", "adresse", "website", "telefon", "email")):
                ist("%s %s" % (n, f), a.get(f) or "", d[f])
            ist(n + " weitere Namen", sorted(a["alias"]), sorted(d["alias"]))
            if typ == "person":
                ist(n + " Organisation", a["org"] or "", d["organisation"])
                ist(n + " weitere Organisationen", sorted(o["name"] for o in a["orgs"] if not o.get("haupt")), sorted(x.split(":")[0].strip() for x in d["weitere"]))
                ist(n + " Projekte", sorted(x if isinstance(x, str) else x["name"] for x in a["projekte"]) if a["projekte"] and not isinstance(a["projekte"], int) else [],
                    sorted(p for p, r in P.items() if n in r["beteiligte"]))
            datei = V / a["rel"]
            ist(n + " Datei", datei.is_file() and all(str(d[f]) in datei.read_text(encoding="utf-8") for f in d if f in ("funktion", "email", "telefon", "ort", "adresse", "website") and d[f]), True)
    # Termine: alles, was in der Datenbank im Zeitraum liegt, steht im Kalender und umgekehrt
    ev = {}
    for L in list(U["weekev"].values()) + list(U["calev"].values()):
        for e in L:
            if e["title"] != "Privater Termin":        # private Termine kommen nie in die Datenbank
                ev[e.get("tnr") or e["title"]] = e
    for x in U["slots"]:        # eingeplante Zeiten sind Termine der Datenbank
        ev[x["nr"]] = {"title": x["title"], "start": x["date"] + "T" + x["start"], "end": x["date"] + "T" + x["end"], "loc": ""}
    T = {r["nr"]: r for r in rows("termin") if not r["entfallen"] and len(r["beginn"]) > 10}
    ist("Termine Kalender/Datenbank", sorted(ev), sorted(T))
    for nr in set(ev) & set(T):
        e, t = ev[nr], T[nr]
        ist(nr + " Titel, Beginn, Ort", (e["title"], e["start"], e["loc"] or ""), (t["titel"], t["beginn"], t["ort"]))
        if t["ende"]:
            ist(nr + " Ende", e["end"], t["ende"])
        if t["projekt"]:
            ist(nr + " Projekt", e["project"], t["projekt"])
        if t["teilnehmende"]:
            ist(nr + " Teilnehmende", sorted(e["persons"]), sorted(t["teilnehmende"]))
    with sqlite3.connect("file:%s?mode=ro" % (V / "System/kern.db"), uri=True) as k:
        ist("Datenbankdatei", (k.execute("PRAGMA integrity_check").fetchone()[0], k.execute("PRAGMA foreign_key_check").fetchall()), ("ok", []))


def fall(name):
    def deco(fn):
        global schritt
        schritt = name
        n = len(funde)
        try:
            fn()
            time.sleep(0.05)
            abgleich()
        except Nein as e:
            funde.append("%s · abgelehnt: %s" % (name, e)); print("✗", funde[-1])
        except Exception as e:
            funde.append("%s · %s" % (name, repr(e)[:200])); print("✗", funde[-1]); traceback.print_exc(limit=3)
        print("✓" if len(funde) == n else "✗ (%d)" % (len(funde) - n), name)
        return fn
    return deco


def brett(text):
    return next((t for t in ui()["boardT"] if glatt(t["text"]).startswith(text)), None)


def fresh():
    """The page is built in the background: the first answer may still be the one from before."""
    for _ in range(2):
        since, end = time.time() * 1000, time.time() + 15
        u = ui(True)
        while u["built_at"] < since and time.time() < end:
            time.sleep(.2)
            u = ui()
    return u


def note_at_rest():
    """New tasks are taken over once a note has been left alone for half a minute. The test does not wait, it dates the notes back."""
    old = time.time() - 60
    for p in V.rglob("*.md"):
        if p.stat().st_mtime > old:
            os.utime(p, (old, old))
    fresh()


def deviation(nr):
    """What „Prüfung“ says about the line of this task, None when note and task agree."""
    return next((i for i in post("/api/v3/pruefung")["issues"] if (i.get("tun") or {}).get("op") == "task_line" and i["tun"]["id"] == nr), None)


@fall("Jede offene Aufgabe hat eine Nummer")
def _():
    note_at_rest()
    ist("ohne Nummer", [t["text"] for t in ui()["boardT"] if not t["tid"]], [])


# ---------- Aufgaben: Datenbank → Funktionen
@fall("Aufgabe in der Datenbank anlegen")
def _():
    do("save", typ="aufgabe", data={"text": "Probe Kreislauf", "projekt": "Datenplattform", "bekommt": "Tom Schulz", "frist": tag(5)})
    ist("auf dem Board", bool(brett("Probe Kreislauf")), True)


@fall("Aufgabe in der Datenbank: Text, Frist, Person ändern")
def _():
    r = next(x for x in rows("aufgabe") if x["text"].startswith("Probe Kreislauf"))
    do("save", typ="aufgabe", id=r["id"], data={"text": "Probe Kreislauf geändert", "frist": tag(9), "bekommt": "Jan Hofmann"})
    p, z = aufgabe_in_notiz(r["nr"])[0]
    ist("Notizzeile", ("geändert" in z, tag(9) in z, "Jan Hofmann" in z, tag(5) in z), (True, True, True, False))
    ist("Person in Datenbank", zeile("aufgabe", r["nr"])["bekommt"], ["Jan Hofmann"])
    ist("Person in Kontakten", any(a["raw"] == z for a in post("/api/v3/person", name="Jan Hofmann")["aufgaben"] + post("/api/v3/person", name="Jan Hofmann")["zusagen"]), True)


@fall("Aufgabe in der Datenbank: Spalte ändern")
def _():
    r = next(x for x in rows("aufgabe") if x["text"].startswith("Probe Kreislauf"))
    cols = ui()["kanban"]["cols"]
    do("save", typ="aufgabe", id=r["id"], data={"spalte": cols[1]["id"]})
    ist("Spalte Board", brett("Probe Kreislauf")["kb"], cols[1]["id"])


@fall("Aufgabe in der Datenbank: Projekt wechseln")
def _():
    r = next(x for x in rows("aufgabe") if x["text"].startswith("Probe Kreislauf"))
    do("save", typ="aufgabe", id=r["id"], data={"projekt": "Förderantrag"})
    ist("Projekt", (zeile("aufgabe", r["nr"])["projekt"], len(aufgabe_in_notiz(r["nr"]))), ("Förderantrag", 1))


@fall("Aufgabe in der Datenbank erledigen und Rückgängig im Protokoll")
def _():
    r = next(x for x in rows("aufgabe") if x["text"].startswith("Probe Kreislauf"))
    do("save", typ="aufgabe", id=r["id"], data={"status": "erledigt"})
    ist("nicht mehr auf dem Board", brett("Probe Kreislauf"), None)
    ist("Haken in der Notiz", "[x]" in aufgabe_in_notiz(r["nr"])[0][1], True)
    abgleich()
    e = next(x for x in post("/api/v3/kern/status")["protokoll"] if x["geht"] and x["ref_id"] == r["nr"])
    do("undo", nr=e["nr"])
    ist("wieder offen", bool(brett("Probe Kreislauf")), True)


@fall("Spalte „Erledigt“ zeigt die abgehakte Aufgabe und öffnet sie wieder")
def _():
    r = next(x for x in rows("aufgabe") if x["text"].startswith("Probe Kreislauf"))
    do("save", typ="aufgabe", id=r["id"], data={"status": "erledigt"})
    L = [x for x in post("/api/v3/kern/erledigt")["rows"] if x["nr"] == r["nr"]]
    ist("in der Spalte", len(L), 1)
    post("/api/todo/wieder", nr=r["nr"])
    p, z = aufgabe_in_notiz(r["nr"])[0]
    ist("Notiz wieder offen", ("[ ]" in z, "✅" in z), (True, False))
    ist("auf dem Board", bool(brett("Probe Kreislauf")), True)
    ist("Status in der Datenbank", zeile("aufgabe", r["nr"])["status"], "offen")


@fall("Aufgabe in der Datenbank löschen und zurückholen")
def _():
    r = next(x for x in rows("aufgabe") if x["text"].startswith("Probe Kreislauf"))
    t = do("delete", typ="aufgabe", id=r["id"])["undo"]
    ist("weg", (brett("Probe Kreislauf"), aufgabe_in_notiz(r["nr"])), (None, []))
    abgleich()
    post("/api/todo/undo", undo=t)
    ist("wieder da", bool(brett("Probe Kreislauf")), True)


# ---------- Aufgaben: Funktionen → Datenbank
@fall("Board: abhaken, Rückgängig")
def _():
    t = brett("Probe Kreislauf")
    r = post("/api/todo", path=t["path"], line=t["line"], raw=t["raw"], target="done")
    ist("Status", zeile("aufgabe", t["tid"])["status"] if ui() else 0, "erledigt")
    post("/api/todo/undo", undo=r["undo"])
    ui()
    ist("Status", zeile("aufgabe", t["tid"])["status"], "offen")


for ziel in ("today", "tomorrow", "week", "nextweek"):
    @fall("Board: verschieben auf " + ziel)
    def _():
        t = brett("Probe Kreislauf")
        try:
            post("/api/todo", path=t["path"], line=t["line"], raw=t["raw"], target=ziel)
        except Nein as e:
            print("   (Ziel gibt es nicht: %s)" % e)


@fall("Board: Karte in andere Spalte")
def _():
    t = brett("Probe Kreislauf")
    c = ui()["kanban"]["cols"][-1]["id"]
    post("/api/v2/kanban", move=[{"tid": t["tid"], "col": c}])
    ist("Spalte in der Datenbank", zeile("aufgabe", t["tid"])["spalte"], c)


@fall("Board: Sammelaktion")
def _():
    t = brett("Offener Punkt ohne Datum")
    post("/api/v2/bulk", target="archiv", items=[{"path": t["path"], "line": t["line"], "raw": t["raw"]}])
    ui()
    ist("Status", zeile("aufgabe", t["tid"])["status"], "entfallen")


@fall("Projektseite: Aufgabe anlegen, ändern, löschen")
def _():
    act("task_add", project="Strategie 2030", text="Über die Projektseite", due=tag(3))
    t = brett("Über die Projektseite")
    ist("hat sofort eine Nummer", bool(t and t["tid"]), True)
    act("task_edit", path=t["path"], line=t["line"], raw=t["raw"], text="Über die Projektseite neu", due=tag(4))
    t = brett("Über die Projektseite neu")
    ist("Datenbank", [(r["text"], r["frist"], r["projekt"]) for r in rows("aufgabe") if r["nr"] == t["tid"]], [("Über die Projektseite neu", tag(4), "Strategie 2030")])
    abgleich()
    act("task_delete", path=t["path"], line=t["line"], raw=t["raw"])
    ui()
    ist("im Papierkorb der Datenbank", bool(zeile("aufgabe", t["tid"])["geloescht"]), True)


@fall("Festhalten: Aufgabe in die Daily Note")
def _():
    post("/api/capture", text="Festgehaltener Punkt")
    time.sleep(1)


@fall("Notiz in anderem Programm: Aufgabe geschrieben, abgehakt, geändert, verschoben")
def _():
    p = V / next(r["notiz_pfad"] for r in rows("projekt") if r["name"] == "Lenkungskreis Digitalisierung")
    p.write_text(p.read_text(encoding="utf-8").rstrip("\n") + "\n- [ ] Von Hand in der Notiz 📅 %s\n- [ ] Nur ein Gedanke\n" % tag(6), encoding="utf-8")
    suggested("Von Hand in der Notiz")
    suggested("Nur ein Gedanke", op="leave")
    ist("abgelehnt: keine Aufgabe, keine zweite Frage", (zeile("aufgabe", "Nur ein Gedanke"), [x for x in post("/api/v3/tasks/match", op="view")["notes"] if "Gedanke" in x["text"]]), (None, []))
    p.write_text(lies(p.relative_to(V)).replace("- [ ] Nur ein Gedanke\n", ""), encoding="utf-8"); fresh()
    t = brett("Von Hand in der Notiz")
    ist("auf dem Board mit Nummer", bool(t and t["tid"]), True)
    z = aufgabe_in_notiz(t["tid"])[0][1]
    p.write_text(lies(p.relative_to(V)).replace(z, z.replace("Von Hand", "Von Hand anders").replace(tag(6), tag(8))), encoding="utf-8")
    fresh()
    r = zeile("aufgabe", t["tid"])
    ist("die Aufgabe gilt weiter", (r["text"], r["frist"]), ("Von Hand in der Notiz", tag(6)))
    ist("Abweichung gemeldet", (deviation(t["tid"]) or {}).get("note"), {"text": "Von Hand anders in der Notiz", "frist": tag(8)})
    post("/api/v3/check/fix", op="task_line", id=t["tid"], keep="note"); fresh()
    r = zeile("aufgabe", t["tid"])
    ist("aus der Notiz übernommen", (r["text"], r["frist"], deviation(t["tid"])), ("Von Hand anders in der Notiz", tag(8), None))
    abgleich()
    z = aufgabe_in_notiz(t["tid"])[0][1]
    p.write_text(lies(p.relative_to(V)).replace(z + "\n", ""), encoding="utf-8")
    q = V / next(r["notiz_pfad"] for r in rows("projekt") if r["name"] == "Strategie 2030")
    q.write_text(q.read_text(encoding="utf-8").rstrip("\n") + "\n" + z + "\n", encoding="utf-8")
    fresh()
    r = zeile("aufgabe", t["tid"])
    ist("Zeile in einer anderen Notiz: der Ort folgt, das Projekt bleibt", (r["pfad"], r["projekt"]), (q.relative_to(V).as_posix(), "Lenkungskreis Digitalisierung"))
    abgleich()
    q.write_text(q.read_text(encoding="utf-8").replace(z, z.replace("[ ]", "[x]")), encoding="utf-8")
    fresh()
    ist("Haken in der Notiz", (zeile("aufgabe", t["tid"])["status"], (deviation(t["tid"]) or {}).get("note")), ("offen", {"status": "erledigt"}))
    post("/api/v3/check/fix", op="task_line", id=t["tid"], keep="task"); fresh()
    ist("Notiz angeglichen", (aufgabe_in_notiz(t["tid"])[0][1], deviation(t["tid"])), (z, None))


# ---------- Personen und Organisationen
@fall("Organisation in der Datenbank anlegen und ändern")
def _():
    i = do("save", typ="organisation", data={"name": "Stadt Beispielhausen", "art": "kunde", "kurz": "BH", "ort": "Beispielhausen", "adresse": "Musterweg 1", "website": "https://example.org", "telefon": "0000 1", "email": "stadt@example.org", "notiz": "Notiz eins"})["id"]
    do("save", typ="organisation", id=i, data={"ort": "Beispielhausen Nord", "notiz": "Notiz zwei"})
    o = post("/api/v3/org", name="Stadt Beispielhausen")
    ist("Karte", (o["ort"], o["notiz"].strip(), o["art"]), ("Beispielhausen Nord", "Notiz zwei", "kunde"))


@fall("Person in der Datenbank anlegen, zwei Organisationen")
def _():
    do("save", typ="person", data={"name": "Karla Kreis", "organisation": "Stadt Beispielhausen", "funktion": "Leitung", "weitere": "Stadt Musterstadt: Beirat", "email": "karla@example.org", "telefon": "0000 2", "notiz": "Erste Notiz"})
    p = post("/api/v3/person", name="Karla Kreis")
    ist("Karte", (p["org"], p["funktion"], sorted(o["name"] for o in p["orgs"])), ("Stadt Beispielhausen", "Leitung", ["Stadt Beispielhausen", "Stadt Musterstadt"]))
    ist("bei der Organisation", "Karla Kreis" in [x["name"] for x in post("/api/v3/org", name="Stadt Beispielhausen")["personen"]], True)


@fall("Kontakte: Person ändern")
def _():
    post("/api/v3/person/save", name="Karla Kreis", funktion="Referentin", organisation="Landkreis Beispiel", email="neu@example.org", telefon="0000 3", notiz="Neue Notiz", notiz_alt="Erste Notiz")
    r = zeile("person", "Karla Kreis")
    ist("Datenbank", (r["funktion"], r["organisation"], r["email"], r["telefon"], r["notiz"].strip()), ("Referentin", "Landkreis Beispiel", "neu@example.org", "0000 3", "Neue Notiz"))


@fall("Kontakte: früherer Arbeitgeber, Eintrag entfernen, Daten endgültig löschen")
def _():
    do("save", typ="person", data={"name": "Fiona Probe", "organisation": "Stadt Beispielhausen", "funktion": "Leitung"})
    k = sqlite3.connect(V / "System" / "kern.db"); k.execute("UPDATE person SET erstellt = ? WHERE name = 'Fiona Probe'", (tag(-9),)); k.commit(); k.close()      # am selben Tag wäre es eine Korrektur
    post("/api/v3/person/save", name="Fiona Probe", funktion="Beratung", organisation="Landkreis Beispiel")
    p = post("/api/v3/person", name="Fiona Probe")
    ist("früher", [(x["organisation"], x["funktion"], x["ends_on"]) for x in p["former"]], [("Stadt Beispielhausen", "Leitung", tag(0))])
    do("former_remove", typ="person", id=p["id"], entry=p["former"][0]["id"]); ist("entfernt", post("/api/v3/person", name="Fiona Probe")["former"], [])
    n = V / "Projekte" / "Probenotiz.md"; n.write_text("Gespräch mit [[Fiona Probe]]\n", encoding="utf-8")
    x = do("forget", typ="person", id=p["id"]); remove(n)
    ist("Name weg, Notiz genannt", (zeile("person", "Fiona Probe"), x["new"].startswith("Gelöschte Person"), "Probenotiz" in str(x["paths"]), list((V / "Personen").glob("Fiona Probe*"))), (None, True, True, []))


@fall("Person einem Projekt zuordnen (Projektseite)")
def _():
    act("person_add", kunde="", name="Karla Kreis", funktion="", project="Datenplattform")
    ist("Datenbank", "Karla Kreis" in zeile("projekt", "Datenplattform")["beteiligte"], True)


@fall("Aufgabe mit Person, danach Person umbenennen")
def _():
    do("save", typ="aufgabe", data={"text": "Aufgabe für Karla", "projekt": "Datenplattform", "macht": "Karla Kreis"})
    nr = zeile("aufgabe", "Aufgabe für Karla")["nr"]
    post("/api/v3/person/save", name="Karla Kreis", neuer_name="Karla Kreis-Beispiel", alias=[])
    ui()
    ist("Aufgabe zeigt die Person", zeile("aufgabe", nr)["macht"], ["Karla Kreis-Beispiel"])
    ist("Projekt zeigt die Person", "Karla Kreis-Beispiel" in zeile("projekt", "Datenplattform")["beteiligte"], True)
    p = post("/api/v3/person", name="Karla Kreis-Beispiel")
    ist("Karte zeigt die Aufgabe", any("Aufgabe für Karla" in a["text"] for a in p["aufgaben"] + p["zusagen"]), True)


@fall("Person in Datenbank umbenennen")
def _():
    r = zeile("person", "Karla Kreis-Beispiel")
    do("save", typ="person", id=r["id"], data={"name": "Karla Neu"})
    ist("alter Name findet die Person", post("/api/v3/person", name="Karla Kreis-Beispiel")["name"], "Karla Neu")
    ist("Aufgabe zeigt die Person", next(x["macht"] for x in rows("aufgabe") if x["text"].startswith("Aufgabe für")), ["Karla Neu"])


@fall("Zu ergänzen: Zeile speichern, danach zwei Schreibweisen zusammenführen und zurücknehmen")
def _():
    do("save", typ="person", data={"name": "Paula Probefeld", "funktion": "Referentin"})
    do("save", typ="person", data={"name": "Paula Probefelt"}, names_ok=["Paula Probefelt"])      # ähnlicher Name, bewusst als andere Person
    gut_, weg = zeile("person", "Paula Probefeld"), zeile("person", "Paula Probefelt")
    act("person_add", kunde="", name="Paula Probefelt", funktion="", project="Datenplattform")
    d = post("/api/v3/luecken")
    ist("als mögliche Doppelte genannt", [weg["id"], gut_["id"]] in [[x["weg"]["id"], x["bleibt"]["id"]] for x in d["doppelt"]], True)
    r = post("/api/v3/luecken/save", rows=[{"typ": "person", "id": gut_["id"], "data": {"email": "paula@example.org"}, "vorher": {"email": ""}, "vs": []}])
    ist("ohne Fehler", r["errors"], [])
    ist("Datenbank", zeile("person", "Paula Probefeld")["email"], "paula@example.org")
    ist("Notizdatei", "paula@example.org" in lies(post("/api/v3/person", name="Paula Probefeld")["rel"]), True)
    m = post("/api/v3/person/merge", weg=weg["id"], bleibt=gut_["id"])
    namen = [x["name"] for x in rows("person")]
    ist("nur noch ein Eintrag", ("Paula Probefeld" in namen, "Paula Probefelt" in namen), (True, False))
    b = zeile("projekt", "Datenplattform")["beteiligte"]
    ist("Projekt geht mit", ("Paula Probefeld" in b, "Paula Probefelt" in b), (True, False))
    ist("alte Schreibweise führt zur Person", post("/api/v3/person", name="Paula Probefelt")["name"], "Paula Probefeld")
    abgleich()
    do("undo", nr=m["nr"])
    b = zeile("projekt", "Datenplattform")["beteiligte"]
    ist("nach Rückgängig", ("Paula Probefeld" in b, "Paula Probefelt" in b), (False, True))
    post("/api/v3/person/anders", a=weg["id"], b=gut_["id"])
    ist("„Verschiedene Personen“ gemerkt", [weg["id"], gut_["id"]] in [[x["weg"]["id"], x["bleibt"]["id"]] for x in post("/api/v3/luecken")["doppelt"]], False)
    ist("Umfang der KI-Prüfung", post("/api/v2/stamm", op="plan")["gesamt"] > 0, True)
    ist("Anhalten ohne Auftrag", post("/api/v2/stamm", op="stop")["n"], 0)


@fall("Dieselbe Organisation unter zwei Namen: vorschlagen, zusammenführen, zurücknehmen")
def _():
    old, new = "Musteramt für Verkehr und Bauen", "Musteramt für Verkehr, Bauen und Digitales"
    do("save", typ="organisation", data={"name": old, "art": "kunde", "kurz": "MVB", "ort": "Musterstadt"})
    do("save", typ="organisation", data={"name": new, "art": "kunde", "website": "example.org"}, names_ok=[new])
    act("project_new", kunde=new, name="Fachverfahren Bauen", ziel="")
    pair = lambda: [(x["drop"]["name"], x["keep"]["name"]) for x in post("/api/v3/luecken")["duplicate_orgs"] if new in (x["drop"]["name"], x["keep"]["name"])]
    ist("als mögliche Doppelte genannt", len(pair()), 1)
    m = post("/api/v3/organisation/merge", a=old, b=new, name=new)
    namen = [x["name"] for x in rows("organisation")]
    ist("nur noch ein Eintrag", (new in namen, old in namen), (True, False))
    ist("Angaben beider Einträge", (zeile("organisation", new)["kurz"], zeile("organisation", new)["website"]), ("MVB", "example.org"))
    ist("Projekt gehört dazu", zeile("projekt", "Fachverfahren Bauen")["kunde"], new)
    ist("alter Name führt zur Organisation", post("/api/v3/org", name=old)["name"], new)
    abgleich()
    do("undo", nr=m["nr"])
    ist("nach Rückgängig", ({old, new} <= {x["name"] for x in rows("organisation")}, zeile("projekt", "Fachverfahren Bauen")["kunde"], zeile("organisation", old)["website"]), (True, new, ""))
    abgleich()
    post("/api/v3/person/anders", a=zeile("organisation", old)["id"], b=zeile("organisation", new)["id"])
    ist("„Verschiedene Organisationen“ gemerkt", pair(), [])


@fall("Zu ergänzen: viele Beteiligte auf einmal, darunter neue Personen")
def _():
    r = zeile("projekt", "Datenplattform")
    vor, neu = r["beteiligte"], ["Beate Beteiligt%02d" % i for i in range(22)]
    x = post("/api/v3/luecken/save", rows=[{"typ": "projekt", "id": r["id"], "data": {"beteiligte": vor + neu}, "vorher": {"beteiligte": vor}, "neu": neu, "vs": []}])
    ist("ohne Fehler", x["errors"], [])
    ist("Datenbank", zeile("projekt", "Datenplattform")["beteiligte"], sorted(vor + neu))
    ist("Vorschläge ohne Beteiligte", [n for n in next(p for p in post("/api/v3/luecken")["projekt"] if p["id"] == r["id"])["kand"] if n["name"] in vor + neu], [])
    x = post("/api/v3/luecken/save", rows=[{"typ": "projekt", "id": r["id"], "data": {"beteiligte": vor}, "vorher": {"beteiligte": vor}, "neu": [], "vs": []}])
    ist("veralteter Stand überschreibt nichts", (len(x["errors"]), len(zeile("projekt", "Datenplattform")["beteiligte"])), (1, len(vor + neu)))
    do("save", typ="projekt", id=r["id"], data={"beteiligte": vor})
    ist("wieder wie vorher", zeile("projekt", "Datenplattform")["beteiligte"], vor)


@fall("Organisation umbenennen: Kundenstatus und Projekte gehen mit")
def _():
    post("/api/v2/kunde/status", kunde="Landkreis Beispiel", status="ruht")
    r = zeile("organisation", "Landkreis Beispiel")
    do("save", typ="organisation", id=r["id"], data={"name": "Landkreis Neubeispiel"})
    U = ui()
    ist("Kundenstatus", U["kunde_status"].get("Landkreis Neubeispiel"), "ruht")
    ist("Projekt", zeile("projekt", "Förderantrag")["kunde"], "Landkreis Neubeispiel")
    ist("Kunde der Aufgabe", {t["kunde"] for t in U["boardT"] if t["project"] == "Förderantrag"}, {"Landkreis Neubeispiel"})


@fall("Person löschen und zurückholen")
def _():
    r = zeile("person", "Karla Neu")
    do("delete", typ="person", id=r["id"])
    ist("Kontakte", "Karla Neu" in [x["name"] for x in post("/api/v3/kontakte")["people"]], False)
    abgleich()
    do("restore", typ="person", id=r["id"])
    ist("Kontakte", "Karla Neu" in [x["name"] for x in post("/api/v3/kontakte")["people"]], True)


@fall("Personendatei in anderem Programm ergänzt")
def _():
    f = V / post("/api/v3/person", name="Tom Schulz")["rel"]
    f.write_text(f.read_text(encoding="utf-8").rstrip("\n") + "\n\nVon Hand ergänzter Satz.\n", encoding="utf-8")
    time.sleep(3.2); ui(True); do("sync")
    ist("Notiz in der Datenbank", "Von Hand ergänzter Satz." in zeile("person", "Tom Schulz")["notiz"], True)


# ---------- Projekte
@fall("Projekt über die Projektseite anlegen, Phase ändern")
def _():
    act("project_new", kunde="Stadt Beispielhausen", name="Kreislaufprojekt", ziel="Alles stimmt")
    ui()
    ist("Datenbank", (zeile("projekt", "Kreislaufprojekt") or {}).get("kunde"), "Stadt Beispielhausen")
    act("project_status", project="Kreislaufprojekt", status="Beauftragt")
    ui()
    ist("Phase", zeile("projekt", "Kreislaufprojekt")["phase"], "Beauftragt")


@fall("Projekt in der Datenbank: Phase, Kunde, Beteiligte")
def _():
    r = zeile("projekt", "Kreislaufprojekt")
    do("save", typ="projekt", id=r["id"], data={"phase": "Angebot", "kunde": "Stadt Musterstadt", "beteiligte": "Karla Neu; Tom Schulz"})


@fall("Projekt in der Datenbank umbenennen")
def _():
    act("task_add", project="Kreislaufprojekt", text="Aufgabe im Kreislaufprojekt")
    r = zeile("projekt", "Kreislaufprojekt")
    do("save", typ="projekt", id=r["id"], data={"name": "Kreislaufprojekt Neu"})
    ist("Aufgabe zeigt den Namen", next((x["projekt"] for x in rows("aufgabe") if x["text"] == "Aufgabe im Kreislaufprojekt"), None), "Kreislaufprojekt Neu")


def geschichte(name):
    w = post("/api/v2/wp/view", name=name)
    return {k: len(w[k]) for k in ("secs", "notes", "events", "todos", "zus", "people", "files", "vereinbart")}


@fall("Projekt mit Geschichte umbenennen: nichts geht verloren")
def _():
    act("daily_add", project="Datenplattform", text="Eintrag vor dem Umbenennen")
    act("pin_project", project="Datenplattform")
    ui()
    vor, r = geschichte("Datenplattform"), zeile("projekt", "Datenplattform")
    do("save", typ="projekt", id=r["id"], data={"name": "Plattform Daten Nord"})
    ui()
    ist("Projektseite vorher und nachher", geschichte("Plattform Daten Nord"), vor)
    ist("angeheftet", post("/api/v2/wp/list")["pinned"], ["Plattform Daten Nord"])
    act("daily_add", project="Plattform Daten Nord", text="Eintrag nach dem Umbenennen")
    act("note_new", project="Plattform Daten Nord", title="Gespräch danach", text="Inhalt", persons=["Anna Weber"])
    ui()
    n = geschichte("Plattform Daten Nord")
    ist("neue Notiz am Projekt, Tageseintrag im selben Abschnitt", (n["notes"], n["secs"]), (vor["notes"] + 1, vor["secs"]))
    ist("keine neuen Verweise ins Leere", [i["text"] for i in post("/api/v3/pruefung")["issues"] if i["art"] in ("leer", "abschnitt") and "Daten" in i["text"]], [])


@fall("Projektordner in anderem Programm umbenannt")
def _():
    r = zeile("projekt", "Strategie 2030")
    alt = V / r["notiz_pfad"]
    neu = alt.parent.with_name("Strategie 2031")
    alt.parent.rename(neu)
    (neu / alt.name).rename(neu / alt.name.replace("Strategie 2030", "Strategie 2031"))
    time.sleep(3.2); ui(True); do("sync"); ui(True)
    n = next(x for x in rows("projekt") if x["id"] == r["id"])
    ist("der Name bleibt, nur der Ort folgt", (n["name"], n["notiz_pfad"]), ("Strategie 2030", (neu / alt.name.replace("Strategie 2030", "Strategie 2031")).relative_to(V).as_posix()))


@fall("Projektkopf in anderem Programm geändert")
def _():
    r = next(x for x in rows("projekt") if x["name"].startswith("Kreislaufprojekt"))
    f = V / r["notiz_pfad"]; t = f.read_text(encoding="utf-8")
    m = re.search(r"(?m)^(status|phase): .*$", t)
    f.write_text(t.replace(m.group(0), m.group(1) + ": Gespräch", 1), encoding="utf-8")
    time.sleep(3.2); ui(True); do("sync")
    ist("die Datenbank gilt", next(x["phase"] for x in rows("projekt") if x["id"] == r["id"]), r["phase"])
    ist("die Notiz steht wieder wie vorher", re.search(r"(?m)^(status|phase): .*$", f.read_text(encoding="utf-8")).group(0), m.group(0))


@fall("Projekt mit Aufgaben löschen und zurückholen")
def _():
    n = next(x["name"] for x in rows("projekt") if x["name"].startswith("Kreislaufprojekt"))
    t = act("project_delete", project=n)
    ui()
    ist("Aufgabe nicht mehr offen", [x for x in rows("aufgabe") if x["text"] == "Aufgabe im Kreislaufprojekt"], [])
    abgleich()
    if t.get("id"):
        do("restore", typ="projekt", id=t["id"])
        ui(True)
        ist("Projekt wieder da", bool([x for x in rows("projekt") if x["name"] == n]), True)
        ist("Aufgabe wieder offen", len([x for x in rows("aufgabe") if x["text"] == "Aufgabe im Kreislaufprojekt"]), 1)
    else:
        ist("Rückweg vorhanden", sorted(t), "id")


# ---------- Termine
def termin(titel):
    return next((e for L in list(ui()["weekev"].values()) + list(ui()["calev"].values()) for e in L if e["title"].startswith(titel)), None)


@fall("Termin in der Datenbank anlegen: steht im Kalender")
def _():
    do("save", typ="termin", data={"titel": "Eigener Termin", "beginn": tag(1) + "T17:00", "ende": tag(1) + "T17:30", "projekt": "Datenplattform", "teilnehmende": "Anna Weber", "ort": "Raum 9"})
    ist("im Kalender", bool(termin("Eigener Termin")), True)


@fall("Termin in der Datenbank ändern: Kalender folgt")
def _():
    r = zeile("termin", "Eigener Termin")
    do("save", typ="termin", id=r["id"], data={"beginn": tag(1) + "T18:00", "ende": tag(1) + "T18:30", "teilnehmende": "Tom Schulz"})
    e = termin("Eigener Termin")
    ist("Kalender", e and (e["start"], e["persons"]), (tag(1) + "T18:00", ["Tom Schulz"]))


@fall("Kalendertermin zuordnen: Projektseite und Person zeigen ihn")
def _():
    e = termin("Workshop Quellen")
    r = zeile("termin", e["tnr"])
    do("save", typ="termin", id=r["id"], data={"projekt": "Strategie 2030", "teilnehmende": "Anna Weber; Tom Schulz", "notiz": "Unterlagen mitnehmen"})
    ist("Projektseite", "Workshop Quellen" in [x["title"] for x in post("/api/v2/wp/view", name="Strategie 2030")["events"]], True)
    ist("Karte der Person", any("Workshop Quellen" in (x["name"] or "") for x in post("/api/v3/person", name="Tom Schulz")["termine"]), True)


@fall("Termin ignorieren: nur die Anzeige ändert sich, Kalender, Projekt und Datenbank bleiben")
def _():
    e = termin("Workshop Quellen")
    old, here = zeile("termin", e["tnr"]), lambda: [x["ignored"] for x in post("/api/v2/wp/view", name="Strategie 2030")["events"] if x["title"] == "Workshop Quellen"]
    for off in (False, True):
        act("event_ignore", title="Workshop Quellen", off=off)
        ui(True)
        ist("Projektseite", here(), [not off])
        ist("Kalender", (termin("Workshop Quellen") or {}).get("project"), "Strategie 2030")
        ist("Datenbank", zeile("termin", e["tnr"]), old)


@fall("Kalender: Termin verschoben, Angaben bleiben")
def _():
    f = V / "System/calendar.ics"; t = f.read_text(encoding="utf-8")
    i = t.index("Workshop Quellen"); a = t.rindex("BEGIN:VEVENT", 0, i); b = t.index("END:VEVENT", i)
    alt = t[a:b]; neu = re.sub(r"T11(\d{4})", r"T13\1", alt).replace("T12", "T14")
    f.write_text(t[:a] + neu + t[b:], encoding="utf-8")
    post("/api/refresh"); time.sleep(3.2); ui(True)
    e = termin("Workshop Quellen")
    ist("neue Zeit und alte Angaben", (e["start"][11:], e["project"], sorted(e["persons"])), ("13:00", "Strategie 2030", ["Anna Weber", "Tom Schulz"]))


@fall("Folgetermin anlegen")
def _():
    post("/api/followup", project="Datenplattform", title="Folgetermin Kreislauf", date=tag(2), persons=["Anna Weber"])
    time.sleep(1)


@fall("Eigenen Termin löschen und zurückholen")
def _():
    r = zeile("termin", "Eigener Termin")
    do("delete", typ="termin", id=r["id"])
    ist("im Kalender", termin("Eigener Termin"), None)
    abgleich()
    do("restore", typ="termin", id=r["id"])
    ist("im Kalender", bool(termin("Eigener Termin")), True)


# ---------- Andere Wege: Kommandozeile der KI, CSV, Handy, zwei Änderungen zugleich, Sicherung
def ki(*a):
    r = subprocess.run([sys.executable, str(Path(__file__).resolve().parents[2] / "kern.py"), str(V)] + list(a), capture_output=True, text=True, encoding="utf-8",
                       env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    ist("kern.py " + a[0], r.returncode, 0) or print(r.stdout[-300:], r.stderr[-600:])
    time.sleep(3.2); ui(True)
    return r.stdout


@fall("KI über die Kommandozeile: Person, Projekt, Beteiligte, Termin")
def _():
    ki("neu", "person", json.dumps({"name": "Mira Probe", "organisation": "Landkreis Neubeispiel", "funktion": "Leitung"}, ensure_ascii=False))
    ki("aendern", "projekt", "Förderantrag", json.dumps({"phase": "Beauftragt"}))
    ki("beteiligen", "Förderantrag", "Mira Probe")
    ki("neu", "termin", json.dumps({"titel": "Termin der KI", "beginn": tag(2) + "T16:00", "projekt": "Förderantrag", "teilnehmende": "Mira Probe"}, ensure_ascii=False))
    ki("plan", "neu", "Förderantrag", "project_plan", json.dumps({"objective": "Antrag ist bewilligt"}))
    ki("stand", "Förderantrag", "Unterlagen liegen vor")
    ist("Ziel und Stand stehen in der Notiz", [x in lies(zeile("projekt", "Förderantrag")["notiz_pfad"]) for x in ("Antrag ist bewilligt", "Unterlagen liegen vor")], [True, True])
    ist("Protokoll nennt die KI", any(x["quelle"] == "claude" and "Mira Probe" in x["text"] for x in post("/api/v3/kern/status")["protokoll"]), True)
    ist("Termin auf der Karte der Person", any("Termin der KI" in (x["name"] or "") for x in post("/api/v3/person", name="Mira Probe")["termine"]), True)


@fall("KI schreibt eine Notiz mit Aufgaben ins Projekt")
def _():
    pf = Path(zeile("projekt", "Förderantrag")["notiz_pfad"])
    f = V / pf.parent / "Gespräche" / (tag(0) + " – Notiz der KI.md")
    f.parent.mkdir(exist_ok=True)
    f.write_text("---\ntyp: gespraech\ndatum: %s\nprojekt: \"[[%s]]\"\nteilnehmende: [\"[[Mira Probe]]\"]\n---\n\n# Notiz der KI\n\n- [ ] Aufgabe der KI 📅 %s\n- [ ] Unterlagen schicken #zusage an [[Mira Probe]]\n- [ ] \n" % (tag(0), pf.stem, tag(4)), encoding="utf-8")
    time.sleep(3.2); ui(True)
    suggested("Aufgabe der KI", "Unterlagen schicken")
    r = zeile("aufgabe", "Aufgabe der KI")
    ist("Aufgabe der KI", r and (r["projekt"], r["frist"], bool(re.match(r"A-\d+$", r["nr"]))), ("Förderantrag", tag(4), True))
    ist("Zusage unter Heute", any("Unterlagen schicken" in z["raw"] for z in ui()["zusall"]), True)
    ist("Zusage auf der Karte der Person", len(post("/api/v3/person", name="Mira Probe")["zusagen"]), 1)
    ist("leeres Kästchen bleibt leer", f.read_text(encoding="utf-8").rstrip(" \n").endswith("- [ ]"), True)


@fall("CSV: Ausgabe unverändert wieder einlesen, dann ändern")
def _():
    for typ in ("organisation", "person", "projekt", "termin"):
        p = Path(do("export", typ=typ)["abs"])
        t = p.read_text(encoding="utf-8-sig"); remove(p)
        b = do("import", typ=typ, text=t, apply=False)
        ist(typ + " unverändert", (b["neu"], b["geaendert"], b["fehler"], b["zeilen"][:3]), (0, 0, [], []))
        if typ == "person":
            b = do("import", typ=typ, text="name;funktion;email\nMira Probe;Amtsleitung;mira@example.org\nNeu Aus Tabelle;Beratung;\n", apply=True)
            ist("übernommen", (b["neu"], b["geaendert"]), (1, 1))
    ist("Funktion", zeile("person", "Mira Probe")["funktion"], "Amtsleitung")
    p = Path(do("export", typ="aufgabe")["abs"]); t = p.read_text(encoding="utf-8-sig"); remove(p)
    ist("alle offenen Aufgaben in der Tabelle", sum(1 for z in t.splitlines() if re.match(r"A-\d+;", z)), len(rows("aufgabe")))


@fall("Rückgängig im Protokoll für jede Art")
def _():
    for typ, name, feld, neu in (("organisation", "Stadt Musterstadt", "ort", "Anderswo"), ("person", "Tom Schulz", "funktion", "Neue Funktion"),
                                 ("projekt", "Förderantrag", "phase", "Gespräch"), ("termin", "Termin der KI", "ort", "Raum 9")):
        r = zeile(typ, name)
        do("save", typ=typ, id=r["id"], data={feld: neu})
        ist(typ + " geändert", zeile(typ, name)[feld], neu)
        abgleich()
        e = next(x for x in post("/api/v3/kern/status")["protokoll"] if x["geht"] and x["typ"] == typ)
        do("undo", nr=e["nr"])
        ist(typ + " zurück", zeile(typ, name)[feld], r[feld])
        abgleich()


@fall("Viele Änderungen zugleich: nichts geht verloren, keine Nummer doppelt")
def _():
    vor = len(rows("aufgabe"))
    ms = {n: zeile("person", n) for n in ("Anna Weber", "Tom Schulz", "Jan Hofmann", "Mira Probe")}
    jobs = [lambda i=i: do("save", typ="aufgabe", data={"text": "Zugleich Nummer %d" % i, "projekt": ("Datenplattform", "Förderantrag")[i % 2] if zeile("projekt", "Datenplattform") else "Förderantrag"}) for i in range(8)]
    jobs += [lambda n=n, r=r: do("save", typ="person", id=r["id"], data={"telefon": "0000 " + str(len(n))}) for n, r in ms.items()]
    jobs += [lambda i=i: act("task_add", project="Förderantrag", text="Projektseite zugleich %d" % i) for i in range(4)]
    with ThreadPoolExecutor(8) as ex:
        for f in [ex.submit(j) for j in jobs]:
            f.result()
    ui(True)
    L = rows("aufgabe")
    ist("alle Aufgaben da", len(L), vor + 12)
    ist("Nummern eindeutig", len({x["nr"] for x in L}), len(L))
    for n in ms:
        ist(n + " Telefon", zeile("person", n)["telefon"], "0000 " + str(len(n)))


@fall("Veraltete Ansicht: zweites Abhaken wird abgelehnt oder bleibt ohne Wirkung")
def _():
    t = brett("Zugleich Nummer 1")
    do("save", typ="aufgabe", id=t["tid"], data={"text": "Zugleich Nummer 1 neu"})
    try:
        post("/api/todo", path=t["path"], line=t["line"], raw=t["raw"], target="done")
    except Nein:
        pass
    ist("Text der neuen Version", glatt(zeile("aufgabe", t["tid"])["text"]), "Zugleich Nummer 1 neu")
    ist("eine Zeile", len(aufgabe_in_notiz(t["tid"])), 1)


@fall("Handy: Tagesansicht zeigt denselben Stand")
def _():
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    import unterwegs
    U = ui(True)
    now, names = dt.datetime.now(), [p["name"] for p in post("/api/v2/wp/list")["projects"] if p["group"] != "done"]
    cards = [unterwegs.project_card(post("/api/v2/wp/view", name=n), [], False, now) for n in names]
    s = json.dumps(unterwegs.spiegel(U, [], {}, [], [], now, prep_on=True, projects=cards), ensure_ascii=False)
    for r in rows("projekt"):
        ist("Projekt " + r["name"], r["name"] in s, True)
    for e in U["weekev"].get(HEUTE.isoformat(), []) + U["weekev"].get(tag(1), []):
        ist("Termin " + e["title"], e["title"] in s, True)


# ---------- Seite für Seite: jeder weitere Weg, auf dem etwas gespeichert wird (Liste: seiten.py)
@fall("Heute und Spickzettel: „Ich bringe ein“, „Ich erwarte“, Hinweis")
def _():
    e = termin("Workshop Quellen")
    post("/api/hint", key=e["key"], kind="bring", text="Liste der Quellen")
    post("/api/hint", key=e["key"], kind="expect", text="Eine Entscheidung")
    post("/api/hint", key=e["key"], text="An den Raum denken")
    f = lambda: tuple(zeile("termin", e["tnr"])[k] for k in ("mitbringen", "erwarten", "hinweise"))
    ist("in der Datenbank", f(), ("Liste der Quellen", "Eine Entscheidung", "An den Raum denken"))
    do("save", typ="termin", id=zeile("termin", e["tnr"])["id"], data={"mitbringen": "Neue Liste", "hinweise": "An den Raum denken\nBeamer"})
    h = lambda: next(x for L in ui(True)["weekev"].values() for x in L if x.get("tnr") == e["tnr"])["hints"]
    ist("zurück auf der Seite", sorted(x["text"] for x in h()), ["An den Raum denken", "Beamer", "Eine Entscheidung", "Neue Liste"])
    p = next(x for x in post("/api/v3/kern/status")["protokoll"] if x["geht"] and x["typ"] == "termin")
    do("undo", nr=p["nr"])
    ist("nach Rückgängig", (sorted(x["text"] for x in h()), f()[0]), (["An den Raum denken", "Eine Entscheidung", "Liste der Quellen"], "Liste der Quellen"))


@fall("Termin vorbereiten: Text und Projekt stehen genau einmal am Termin")
def _():
    do("save", typ="termin", data={"titel": "Gespräch Vorbereitung", "beginn": werktag(1) + "T13:00", "ende": werktag(1) + "T13:30"})
    e, p = termin("Gespräch Vorbereitung"), rows("projekt")[0]["name"]
    for _ in range(2):      # derselbe Text ein zweites Mal ändert nichts
        post("/api/prep/start", key=e["key"], text="Es geht um den\nZeitplan", briefing=True, project=p)
    z = lambda: zeile("termin", e["tnr"])
    ist("in der Datenbank", (z()["hinweise"], z()["projekt"]), ("Es geht um den · Zeitplan", p))
    n = termin("Gespräch Vorbereitung")
    ist("auf der Seite", ([h["text"] for h in n["hints"]], n["project"]), (["Es geht um den · Zeitplan"], p))
    ist("im Fenster", (lambda r: (r["project"], r["hints"]))(post("/api/prep/info", key=e["key"])), (p, ["Es geht um den · Zeitplan"]))


@fall("Selbst angelegter Termin mit Hinweis und Vorbereitung verschoben")
def _():
    i = do("save", typ="termin", data={"titel": "Gespräch Verschiebung", "beginn": werktag(1) + "T12:00", "ende": werktag(1) + "T12:30"})["id"]
    e = termin("Gespräch Verschiebung")
    post("/api/hint", key=e["key"], kind="bring", text="Vertrag")
    post("/api/v2/slot", action="add", date=werktag(1), start="07:00", end="07:30", title="Vorbereiten Verschiebung", for_key=e["key"])
    b = V / "Briefings" if (V / "Briefings").is_dir() else next((x for x in V.rglob("Briefings") if x.is_dir()), V / "System" / "Briefings")
    b.mkdir(parents=True, exist_ok=True)
    (b / (werktag(1) + " – Vorbereitung Verschiebung.md")).write_text("---\ntyp: terminvorbereitung\ntermin: %sT12:00\ndate: %s\n---\n\n## Gesprächspunkte\n\n1. Punkt eins\n" % (werktag(1), tag(0)), encoding="utf-8")
    ist("Vorbereitung vorher", bool(next(x for L in ui(True)["weekev"].values() for x in L if x["title"] == "Gespräch Verschiebung")["prep"]), True)
    do("save", typ="termin", id=i, data={"titel": "Gespräch Verschiebung neu", "beginn": werktag(2) + "T13:00", "ende": werktag(2) + "T13:30"})
    e2 = termin("Gespräch Verschiebung neu")
    ist("Feld geht mit", [x["text"] for x in e2["hints"]], ["Vertrag"])
    ist("Vorbereitung geht mit", bool(e2["prep"]), True)
    ist("eingeplante Zeit gehört noch dazu", next(x for x in ui()["slots"] if x["title"] == "Vorbereiten Verschiebung")["for_key"], e2["key"])
    ist("in der Datenbank", zeile("termin", e2["tnr"])["mitbringen"], "Vertrag")


@fall("Kalender: Zeit einplanen, in der Datenbank ändern, wieder wegnehmen")
def _():
    post("/api/v2/slot", action="add", date=tag(1), start="16:00", end="17:00", title="Arbeitsblock: Probe", for_key="")
    r = zeile("termin", "Arbeitsblock Probe") or zeile("termin", "Arbeitsblock: Probe")
    ist("in der Datenbank", r and (r["beginn"], r["ende"], r["quelle"]), (tag(1) + "T16:00", tag(1) + "T17:00", "block"))
    do("save", typ="termin", id=r["id"], data={"beginn": tag(1) + "T16:30"})
    s = lambda: next((x for x in ui()["slots"] if x["id"] == r["id"]), None)
    ist("Kalender folgt", s() and s()["start"], "16:30")
    abgleich()
    post("/api/v2/slot", action="drop", id=r["id"])
    ist("weg", (s(), next((x for x in rows("termin") if x["id"] == r["id"]), None)), (None, None))


@fall("Kunden: Status, Nebenprojekt, Wiedervorlage")
def _():
    n = "Landkreis Neubeispiel"
    r = lambda: next(x for x in rows("organisation") if x["name"] == n)
    A = lambda: ui(True)
    post("/api/v2/kunde/status", kunde=n, status="ruht")
    ist("ruht in der Datenbank", r()["kundenstatus"], "ruht")
    do("save", typ="organisation", id=r()["id"], data={"kundenstatus": "nebenprojekt"})
    u = A(); ist("zurück auf der Seite", (u.get("kunde_status") or {}).get(n), "nebenprojekt")
    post("/api/v2/kunde/status", kunde=n, status="aktiv")
    ist("wieder aktiv", r()["kundenstatus"], "")
    post("/api/v2/kunde/wv", kunde=n, tage=10)
    ist("Wiedervorlage", (r()["wiedervorlage"], bool(zeile("aufgabe", "Wiedervorlage: " + n))), (tag(10), True))
    do("save", typ="organisation", id=r()["id"], data={"wiedervorlage": ""})
    ist("Wiedervorlage weg", ((ui(True).get("kunde_wv") or {}).get(n), r()["wiedervorlage"]), (None, ""))
    do("import", typ="organisation", text="name;kundenstatus\n%s;ehemalig\n" % n, apply=True)
    ist("aus der Tabelle", (ui(True).get("kunde_status") or {}).get(n), "ehemalig")
    post("/api/v2/kunde/status", kunde=n, status="aktiv")


@fall("Kunden: neuer Kunde, Person dazu, ändern, entfernen")
def _():
    act("kunde_new", name="Kreis Probe", fields={"ort": "Probeort"})
    act("person_add", kunde="Kreis Probe", name="Pia Probe", funktion="Assistenz")
    r = zeile("person", "Pia Probe")
    ist("Person", (r["organisation"], r["funktion"]), ("Kreis Probe", "Assistenz"))
    act("person_edit", kunde="Kreis Probe", name="Pia Probe", funktion="Leitung")
    ist("Funktion", zeile("person", "Pia Probe")["funktion"], "Leitung")
    act("person_remove", kunde="Kreis Probe", name="Pia Probe")
    ist("Zuordnung weg", zeile("person", "Pia Probe")["organisation"], "")


@fall("Kontakte: Organisation über die Karte ändern und umbenennen")
def _():
    post("/api/v3/org/save", name="Kreis Probe", telefon="0000 77", kurz="KP")
    post("/api/v3/org/save", name="Kreis Probe", neuer_name="Kreis Probe Nord")
    r = zeile("organisation", "Kreis Probe Nord")
    ist("Datenbank", (r["telefon"], r["kurz"], "Kreis Probe" in r["alias"]), ("0000 77", "KP", True))
    tags = lambda: post("/api/v3/org", name="Kreis Probe Nord")["tags"]
    post("/api/v3/org/tags", name="Kreis Probe Nord", add=["Smart City", "haushalt"], drop=[])
    ist("Tags", (tags(), zeile("organisation", "Kreis Probe Nord")["tags"]), (["haushalt", "smart-city"],) * 2)
    post("/api/v3/org/tags", name="Kreis Probe Nord", add=[], drop=["haushalt"])
    ist("Tag entfernt", tags(), ["smart-city"])
    post("/api/v3/org/save", name="Verein Beispiel", art="partner", create=True)
    ist("neu", zeile("organisation", "Verein Beispiel")["art"], "partner")
    act("trash", path=post("/api/v3/org", name="Verein Beispiel")["rel"], label="weg")
    ist("gelöscht", [x for x in rows("organisation") if x["name"] == "Verein Beispiel"], [])


@fall("Projektseite: Kennzeichen, Rolle, Kurzinfo, Verweis, Person hinzufügen und entfernen")
def _():
    p = "Förderantrag"
    act("project_role", project=p, role="leitung"); act("project_label", project=p, label="intern")
    act("pin", project=p, ziel="Ziel Probe", kern="Kern Probe", notiz="Notiz Probe")
    act("link_add", project=p, title="Unterlagen", url="https://example.org/x")
    act("person_add", project=p, kunde="", name="Pia Probe", funktion="")
    ist("Beteiligte", "Pia Probe" in zeile("projekt", p)["beteiligte"], True)
    post("/api/v2/radar/rolle", project=p, person="Pia Probe", rolle="Entscheidung")
    act("person_remove", project=p, kunde="", name="Pia Probe")
    ist("entfernt", "Pia Probe" in zeile("projekt", p)["beteiligte"], False)
    t = lies(zeile("projekt", p)["notiz_pfad"])
    ist("steht in der Notiz", [x in t for x in ("Ziel Probe", "example.org/x", "Projektleitung")], [True] * 3)


@fall("Projektmanagement: Plan, Ziel, Person, Aufgabe, Vorschläge, Umbenennen, Rückgängig")
def _():
    p = "Strategie 2030"
    plan = lambda op, **d: post("/api/v3/plan", op=op, project=p, **d)
    datei = lambda: next((lies(str(f.relative_to(V))) for f in (V / zeile("projekt", p)["notiz_pfad"]).parent.glob("Projektplan *.md")), "")

    def steht(*woerter):       # die Datei schreibt work/place im Hintergrund
        for _i in range(60):
            t = datei()
            if all(w in t for w in woerter):
                return True
            time.sleep(0.25)
        return False
    ist("vorher kein Plan", plan("view")["exists"], False)
    m = plan("save", table="milestone", data={"name": "Bericht Probe", "due_on": tag(30)})["new"]
    post("/api/v3/person/save", create=True, name="Paula Probe", names_ok=["Paula Probe"])
    a = plan("save", table="work_package", data={"name": "Paket Probe", "milestone_id": m, "responsible_id": "Paula Probe", "planned_days": "2,5"})["new"]
    ist("neue Person im Verzeichnis", bool(zeile("person", "Paula Probe")), True)
    ist("und am Projekt", "Paula Probe" in zeile("projekt", p)["beteiligte"], True)
    ist("Datei nennt Paket und Person", steht("Paket Probe", "[[Paula Probe]]", "2,5"), True)
    t = plan("task_new", package=a, text="Aufgabe im Paket", due=tag(5))["new"]; ui(True)
    ist("Aufgabe im Verzeichnis", [zeile("aufgabe", t)[x] for x in ("projekt", "text")], [p, "Aufgabe im Paket"])
    aufgabe_in_notiz(t)
    plan("task_toggle", tid=t, done=True); ui(True)
    ist("abgehakt", zeile("aufgabe", t)["status"], "erledigt")
    plan("task_toggle", tid=t, done=False); ui(True)
    ist("wieder offen", zeile("aufgabe", t)["status"], "offen")
    plan("link", tid=t, package=""); ist("gelöst", plan("view")["packages"][0]["tasks"], [])
    act("pin", project=p, ziel="Ziel vom Schreibtisch", kern="", notiz="")
    ist("Ziel vom Schreibtisch im Plan", [plan("view")["plan"]["objective"], steht("Ziel vom Schreibtisch")], ["Ziel vom Schreibtisch", True])
    plan("save", table="project_plan", data={"objective": "Ziel aus dem Plan"})
    for _i in range(60):
        if "Ziel aus dem Plan" in lies(zeile("projekt", p)["notiz_pfad"]):
            break
        time.sleep(0.25)
    ist("Ziel aus dem Plan auf der Pinnwand", "- Ziel: Ziel aus dem Plan" in lies(zeile("projekt", p)["notiz_pfad"]), True)
    plan("save", table="work_package", id=a, data={"status": "done"})
    ist("Meilenstein folgt", bool(plan("view")["milestones"][0]["reached_on"]), True)
    v = plan("undo", nr=plan("view")["last"]["nr"])
    ist("Rückgängig", [v["packages"][0]["status"], v["milestones"][0]["reached_on"]], ["open", None])
    b = plan("save", table="work_package", data={"name": "Zweites Paket"})["new"]
    plan("order", table="work_package", ids=[b, a]); ist("Reihenfolge", [x["id"] for x in plan("view")["packages"]], [b, a])
    plan("remove", table="work_package", id=b); ist("gelöscht", [x["id"] for x in plan("view")["packages"]], [a])
    plan("voice", text="Wir brauchen Interviews und einen Bericht.")
    for _i in range(80):
        v = plan("view")
        if v["suggestions"]:
            break
        time.sleep(0.5)
    plan("job_seen")
    ist("Vorschläge ändern noch nichts", [len(v["packages"]), len(v["suggestions"]) > 2], [1, True])
    x = next(s for s in v["suggestions"] if s["target_table"] == "work_package")
    plan("accept", ids=[x["id"]]); v = plan("reject", ids=[s["id"] for s in v["suggestions"] if s["id"] != x["id"]])
    ist("übernommen und verworfen", [len(v["packages"]), len(v["suggestions"])], [2, 0])
    # Angebot, Aufwand, Logbuch, Auswertung und Ansichten
    plan("save", table="project_plan", data={"day_rate_cents": 90000}); f = plan("offer_fix")["new"]
    ist("Version als Word im Projektordner", (V / f["file"]).is_file(), True)
    ist("Stand der Version", [plan("offer_status", id=f["id"], status="sent") and None, plan("view")["versions"][0]["status"]], [None, "sent"])
    pid = plan("view")["packages"][0]["id"]
    plan("save", table="time_entry", data={"package_id": pid, "worked_on": tag(0), "days": "0,5", "activity": "Leitfaden Probe"})
    ist("Aufwand in der Datei", steht("Leitfaden Probe"), True)
    n = plan("save", table="log_entry", data={"kind": "change", "text": "Workshop Probe"})["new"]
    plan("change_package", id=n); ist("Änderung wird Paket", [x["name"] for x in plan("view")["packages"]][-1], "Workshop Probe")
    plan("save", table="evaluation", data={"kind": "interim", "goal_answer": "Antwort Probe"}); ist("Auswertung in der Datei", steht("Antwort Probe"), True)
    ist("Bericht als Word", (V / plan("report_word")["new"]["file"]).is_file(), True)
    plan("save", table="work_package", id=pid, data={"strand": "Strang Probe"})
    ist("Ansichten kennen den Strang", "Strang Probe" in [x[1] for x in post("/api/v3/picture", project=p)["lanes"]], True)
    plan("strand", entry="probe", strand="Strang Probe", hidden=True)
    # Reporting, Änderungsantrag, Rechnung und Nachweis (ab 2.3.0)
    con = plan("view")["contracts"][0]["id"]
    ist("Satz verstanden", {f: x for f, x in plan("time_parse", text="Zwei Stunden Workshop Probe heute")["parsed"].items() if f != "worked_on"}["minutes"], 120)
    e = plan("book", data={"package_id": pid, "worked_on": tag(-1), "minutes": "1:20", "person_id": "Paula Probe", "activity": "Buchung Probe"})["new"]
    ist("gerundet nach Vertrag", [t["minutes"] for t in plan("view")["entries"] if t["id"] == e["id"]], [75])
    e2 = plan("book_copy", id=e["id"], day=tag(0))["new"]; ist("letzte Buchung noch einmal", [t["worked_on"] for t in plan("view")["entries"] if t["id"] == e2["id"]], [tag(0)])
    post("/api/settings", app={"invoice_sender": {"name": "Alex Beispiel", "street": "Musterweg 1", "postcode": "12345", "city": "Musterstadt", "tax_number": "12/345", "phone": "1234567", "email": "alex@example.org", "iban": "DE89370400440532013000"}, "invoice_start": 7})
    plan("save", table="contract", id=con, data={"kind": "time", "bill_name": "Stadt Musterstadt", "bill_street": "Rathausplatz 1", "bill_postcode": "12345", "bill_city": "Musterstadt", "bill_email": "rechnung@example.org"})
    L = plan("invoice_propose", contract=con, source="time")["lines"]; i = plan("invoice_new", contract=con, source="time", keys=[x["key"] for x in L])["new"]["id"]
    x = plan("invoice_line", id=i, data={"text": "Nachlass", "quantity": -1, "price_cents": 1000})["new"]["line"]; plan("invoice_drop", id=i, line=x)
    plan("invoice_edit", id=i, data={"note": "Danke Probe"}); r = plan("invoice_show", id=i)
    ist("Vorschau ohne Lücke", [r["gaps"], r["content"]["note"]], [[], "Danke Probe"])
    n = plan("invoice_issue", id=i, number=r["content"]["number"])["new"]
    ist("Rechnung, E-Rechnung und Nachweis liegen im Ordner", [(V / n[f]).is_file() for f in ("file_path", "xml_path", "sheet_path")], [True] * 3)
    ist("Nummer beginnt beim Startwert", r["content"]["number"][-3:], "007"); remove(V / n["xml_path"]); plan("invoice_files", id=i)
    ist("verlorene E-Rechnung kommt wieder", (V / plan("view")["invoices"][0]["files"]["xml"]).is_file(), True)
    plan("invoice_sent", id=i); plan("invoice_pay", id=i); ist("bezahlt", plan("view")["invoices"][0]["state"], "paid")
    ist("Übersicht kennt die Rechnung", post("/api/v3/contracts")["billing"]["figures"]["open"], 0)
    plan("invoice_cancel", id=i, reason="Probe"); ist("storniert", sorted(x["state"] for x in plan("view")["invoices"]), ["cancellation", "cancelled"])
    q = plan("request_new", title="Mehr Probe", contract=con)["new"]["id"]; plan("request_edit", id=q, table="work_package", target=pid, data={"planned_days": 9})
    z = plan("request_new", title="Verworfen Probe", contract=con)["new"]["id"]; plan("request_drop", id=z)
    ist("Änderungsantrag mit Vergleich als Word", (V / plan("request_word", id=q)["new"]["file"]).is_file() and bool(plan("request_show", id=q)["blocks"]), True)
    plan("request_status", id=q, status="accepted", person="Paula Probe"); ist("Zustimmung ändert den Plan", [a["planned_days"] for a in plan("view")["packages"] if a["id"] == pid], [9])
    plan("request_withdraw", id=q); ist("und zurück", plan("view")["changes"][0]["status"], "draft")
    n = plan("evidence_save", data={"name": "Haftpflicht Probe", "kind": "insurance", "valid_until": tag(20)}, contract=con)["new"]
    ist("Nachweis am Auftrag", plan("view")["evidence"][0]["here"], [con]); plan("evidence_use", id=n, contract=con, on=False)
    post("/api/v3/contracts", op="evidence_save", id=n, data={"name": "Haftpflicht neu"}); ist("Nachweis in der Übersicht", [x["name"] for x in post("/api/v3/contracts")["proof"]["evidence"]], ["Haftpflicht neu"])
    plan("evidence_remove", id=n)
    ist("Rechnung im Projektplan", steht("Buchung Probe", "Stornorechnung"), True)
    do("save", typ="person", id=zeile("person", "Paula Probe")["id"], data={"name": "Paula Probe-Neu"})
    ist("umbenannte Person", [plan("view")["packages"][0]["responsible"], steht("[[Paula Probe-Neu]]")], ["Paula Probe-Neu", True])
    # Einstellungen › Datenbank › Prüfung: doppelter Strang wird gemeldet und mit einem Klick zusammengelegt
    plan("save", table="strand", data={"name": "Strang Proben"})
    funde_strang = lambda: [i for i in post("/api/v3/pruefung")["issues"] if i["art"] == "strang" and "Strang Proben" in i["text"]]
    f = funde_strang(); ist("Prüfung nennt den doppelten Strang", len(f), 1)
    post("/api/v3/check/fix", **f[0]["tun"]); ui(True)
    ist("zusammengelegt", [len(funde_strang()), len([x for x in plan("view")["strands"] if x["name"].startswith("Strang Probe")])], [0, 1])


@fall("Inbox: Brain Dump, News merken, Zeile wird Aufgabe, Daily Note oder verworfen")
def _():
    post("/api/capture", text="Gedanke aus dem Spickzettel eins"); post("/api/capture", text="Gedanke zwei"); post("/api/capture", text="Gedanke drei")
    post("/api/news/merken", title="Meldung Probe", source="Beispiel", date=tag(0), link="https://example.org/n")
    z = lambda w: next(l for l in lies("Inbox/Brain Dump.md").split("\n") if w in l).strip()
    post("/api/v2/eingang/zeile", op="aufgabe", text=z("Spickzettel eins"), project="Förderantrag")
    post("/api/v2/eingang/zeile", op="aufgabe", text=z("Gedanke zwei")); post("/api/v2/eingang/zeile", op="daily", text=z("Gedanke drei"))
    post("/api/v2/eingang/zeile", op="weg", text=z("Meldung Probe")); ui(True)
    r = next((x for x in rows("aufgabe") if "Spickzettel eins" in x["text"]), None)
    ist("Aufgabe am Projekt", r and r["projekt"], "Förderantrag")
    ist("Aufgabe von heute", bool([x for x in rows("aufgabe") if "Gedanke zwei" in x["text"]]), True)


@fall("Einsprechen: Daily Note, Projekt, Kontakt, Kunde, Termin, Brain Dump, Hinweis, Nachbereitung")
def _():
    e = termin("Workshop Quellen")
    pf = "Diktat Probe %s"
    for z, m in (("daily", {}), ("projekt", {"project": "Förderantrag"}), ("kontakt", {"person": "Mira Probe"}), ("kunde", {"kunde": "Landkreis Neubeispiel"}),
                 ("termin", {"title": e["title"], "path": next(p.relative_to(V).as_posix() for p in V.rglob("*Notiz der KI.md"))}), ("nach", {"title": e["title"]}),
                 ("braindump", {}), ("hint", {"key": e["key"]})):
        post("/api/rec/assign", target=z, text=pf % z, meta=m)
    post("/api/rec/reset"); ui(True)
    ist("am Projekt", any("Diktat Probe projekt" in json.dumps(x, ensure_ascii=False) for x in post("/api/v2/wp/view", name="Förderantrag")["secs"]), True)
    ist("am Kontakt", "Diktat Probe kontakt" in json.dumps(post("/api/v3/person", name="Mira Probe"), ensure_ascii=False) or bool(post("/api/v3/person", name="Mira Probe").get("nennungen")), True)
    ist("Hinweis am Termin in der Datenbank", "Diktat Probe hint" in zeile("termin", e["tnr"])["hinweise"], True)


@fall("Aufgaben: Vorschläge fürs Board annehmen und verwerfen")
def _():
    (V / "System/Board-Vorschläge.md").write_text("# Vorschläge\n\n- [ ] Vorschlag Probe [[Förderantrag]]\n  - Grund: Beispiel\n- [ ] Vorschlag weg\n", encoding="utf-8")
    L = post("/api/v2/kanban/sug")["sug"]
    ist("zwei Vorschläge", len(L), 2)
    post("/api/v2/kanban/sug", op="drop", line=L[1]["line"], raw=L[1]["raw"])
    post("/api/v2/kanban/sug", op="accept", line=L[0]["line"], raw=L[0]["raw"], col=ui()["kanban"]["cols"][1]["id"]); ui()
    r = zeile("aufgabe", "Vorschlag Probe")
    ist("in der Datenbank", r and (r["projekt"], r["spalte"]), ("Förderantrag", ui()["kanban"]["cols"][1]["id"]))


@fall("Heute: Vorschläge von work/place annehmen")
def _():
    f = STAND / "data/state.json"
    v = lambda i, art, daten: {"id": i, "art": art, "key": i, "titel": "Probe " + i, "beleg": "", "daten": daten, "quelle": "Test", "status": "offen", "at": tag(0) + "T08:00"}
    L = [v("p1", "region", {"org": "Kreis Probe Nord", "land": "Bayern", "ort": ""}), v("p2", "aufgabe", {"text": "Aufgabe aus Vorschlag", "project": "Förderantrag"}),
                         v("p3", "kontakt", {"person": "Neu Aus Tabelle", "org": "Kreis Probe Nord", "funktion": ""}),
                         v("p4", "kapazitaet", {"beginn": tag(3) + "T08:00", "ende": tag(3) + "T09:00"}), v("p5", "aufgabe", {"text": "Abgelehnt"})]
    for _ in range(20):         # die App schreibt dieselbe Datei: warten, bis sie ruht, im Ganzen ersetzen und nachsehen
        while post("/api/v2/stand")["building"]:
            time.sleep(0.2)
        try:
            tmp = f.with_name("state.kreislauf.tmp")
            tmp.write_text(json.dumps(dict(json.loads(f.read_text(encoding="utf-8")), vorschlaege=L), ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, f)
        except (OSError, ValueError):
            continue
        time.sleep(0.5)
        if len(post("/api/v2/vorschlag").get("items", [])) == 5:
            break
    r = post("/api/v2/vorschlag/set", mode="ok", ids=["p1", "p2", "p3", "p4"])
    ist("übernommen", (r.get("n"), r.get("errors")), (4, []))
    post("/api/v2/vorschlag/set", mode="no", ids=["p5"]); ui(True)
    ist("Datenbank", (zeile("organisation", "Kreis Probe Nord")["region"], (zeile("aufgabe", "Aufgabe aus Vorschlag") or {}).get("projekt"), zeile("person", "Neu Aus Tabelle")["organisation"],
                      (zeile("termin", "Schreibzeit (geblockt)") or {}).get("beginn"), zeile("aufgabe", "Abgelehnt")), ("Bayern", "Förderantrag", "Kreis Probe Nord", tag(3) + "T08:00", None))


@fall("Aufgaben: Zusage erledigen, Rückgängig")
def _():
    z = next(x for x in ui()["zusall"] if "Unterlagen schicken" in x["raw"])
    r = post("/api/zusage", path=z["path"], line=z["line"], raw=z["raw"], target="done"); ui()
    ist("Zusage erledigt", zeile("aufgabe", re.search(r"A-\d+", z["raw"]).group(0))["status"], "erledigt")
    post("/api/todo/undo", undo=r["undo"]); ui()
    ist("Zusage wieder offen", zeile("aufgabe", re.search(r"A-\d+", z["raw"]).group(0))["status"], "offen")


@fall("Aufgaben: eine Zeile mit mehreren Aufgaben aufteilen, Rückgängig")
def _():
    z = next(x for x in ui()["zusall"] if "Unterlagen schicken" in x["raw"]); nr, wer = re.search(r"A-\d+", z["raw"]).group(0), re.search(r"#zusage an \[\[[^\]]+\]\]", z["raw"]).group(0)
    ist("Eine Aufgabe, nichts zu teilen", (post("/api/v2/task/parts", raw=z["raw"])["parts"], z["tasks"]), ([z["title"]], 0))
    r = post("/api/v2/task/split", path=z["path"], line=z["line"], raw=z["raw"], parts=["Unterlagen schicken", "Raum für Mira buchen"]); ui()
    neue = next((r for r in rows("aufgabe", True) if r["text"].startswith("Raum für Mira buchen")), {})
    ist("Zweite Aufgabe in der Datenbank", (neue.get("nr") not in (None, "", nr), neue.get("status"), neue.get("projekt"), neue.get("frist")), (True, "offen", zeile("aufgabe", nr)["projekt"], zeile("aufgabe", nr)["frist"]))
    ist("Person steht in beiden Zeilen", [wer in aufgabe_in_notiz(x)[0][1] for x in r["tids"]], [True, True])
    post("/api/todo/undo", undo=r["undo"]); ui()
    ist("Rückgängig: wieder eine Zeile", ([all(x in l for x in ("Unterlagen schicken", wer)) for _, l in aufgabe_in_notiz(nr)], aufgabe_in_notiz(neue.get("nr", "A-0"))), ([True], []))
    ist("Rückgängig: zweite Aufgabe gilt als gelöscht", bool((zeile("aufgabe", neue["nr"]) or {}).get("geloescht")), True)


@fall("Radar und Themen: Aufgabe aus einem Fund, Region")
def _():
    post("/api/v2/radar/task", text="Aufgabe aus dem Radar", project="Förderantrag"); post("/api/v2/radar/task", text="Radar ohne Projekt", project=""); ui(True)      # the project follows with the next reading of the notes
    ist("Projekt", (zeile("aufgabe", "Aufgabe aus dem Radar") or {}).get("projekt"), "Förderantrag")
    post("/api/v2/radar/region", items=[{"org": "Kreis Probe Nord", "region": "Niedersachsen"}])
    ist("Region", zeile("organisation", "Kreis Probe Nord")["region"], "Niedersachsen")


@fall("Notiz in der App bearbeiten: Aufgabe ergänzt und abgehakt")
def _():
    rel = zeile("projekt", "Förderantrag")["notiz_pfad"]
    n = post("/api/v2/note/read", path=rel)
    post("/api/v2/note/save", path=rel, text=n["text"].rstrip("\n") + "\n- [ ] Im Editor geschrieben\n", mtime=n["mtime"]); ui(True)
    note_at_rest()
    t = zeile("aufgabe", "Im Editor geschrieben")
    ist("Datenbank", t and t["projekt"], "Förderantrag")
    n = post("/api/v2/note/read", path=rel)
    post("/api/v2/note/save", path=rel, text=re.sub(r"- \[ \] (Im Editor geschrieben)", r"- [x] \1", n["text"]), mtime=n["mtime"]); fresh()
    ist("Haken wird gemeldet", (zeile("aufgabe", t["nr"])["status"], (deviation(t["nr"]) or {}).get("note")), ("offen", {"status": "erledigt"}))
    post("/api/v3/check/fix", op="task_line", id=t["nr"], keep="note"); fresh()
    ist("nach dem Klick erledigt", (zeile("aufgabe", t["nr"])["status"], deviation(t["nr"])), ("erledigt", None))


@fall("Papierkorb: gelöschte Notiz mit Aufgabe zurückholen")
def _():
    f = next(V.rglob("*Notiz der KI.md")); rel = f.relative_to(V).as_posix()
    t = zeile("aufgabe", "Aufgabe der KI")["nr"]
    r = act("trash", path=rel, label="Notiz weg"); fresh()
    ist("Aufgabe bleibt, Prüfung nennt sie", (zeile("aufgabe", t)["status"], (deviation(t) or {}).get("note")), ("offen", {"gone": "note"}))
    post("/api/v2/undo", id=r["trash"]); fresh()
    ist("wieder da", (f.is_file(), zeile("aufgabe", t)["status"], deviation(t)), (True, "offen", None))


@fall("Prüfung: Verweis setzen und ins Leere zeigenden Verweis ersetzen")
def _():
    f = V / Path(zeile("projekt", "Förderantrag")["notiz_pfad"]).parent / "Verweisprobe.md"
    f.write_text("Gespräch mit Lea Kraus zum Plan.\n\nRückfrage an [[Lea Kraxx]].\n", encoding="utf-8"); ui(True)
    rel = f.relative_to(V).as_posix()
    post("/api/v3/link", rel=rel, line=lies(rel).split("\n").index("Gespräch mit Lea Kraus zum Plan."), name="Lea Kraus")
    post("/api/v3/link", rel=rel, name="Lea Kraxx", ersatz="Lea Kraus"); ui(True)
    t = lies(rel)
    ist("beide Verweise", (t.count("[[Lea Kraus]]"), "Kraxx" in t), (2, False))


@fall("Prüfung: Zeile einer Aufgabe ist verschwunden: wieder einfügen oder Aufgabe löschen")
def _():
    r = zeile("aufgabe", "Aufgabe der KI")
    for keep, there in (("task", True), ("note", False)):
        f = V / aufgabe_in_notiz(r["nr"])[0][0]
        f.write_text("\n".join(z for z in lies(f.relative_to(V)).split("\n") if "🆔 %s" % r["nr"] not in z), encoding="utf-8")
        fresh()
        ist("Aufgabe bleibt, Prüfung nennt sie", (zeile("aufgabe", r["nr"])["status"], (deviation(r["nr"]) or {}).get("note")), ("offen", {"gone": "line"}))
        post("/api/v3/check/fix", op="task_line", id=r["nr"], keep=keep); fresh()
        ist("nach dem Klick", (len(aufgabe_in_notiz(r["nr"])) == 1, not zeile("aufgabe", r["nr"])["geloescht"], deviation(r["nr"])), (there, there, None))
    do("clear_notes")


@fall("Datenbankseite: Datei aus einem anderen Programm übernehmen")
def _():
    (V / "Personen" / "Nele Neuland.md").write_text("---\ntyp: person\norganisation: \"[[Stadt Musterstadt]]\"\nfunktion: Leitung\n---\n# Nele Neuland\n", encoding="utf-8")
    ui(True)
    post("/api/v3/kern/adopt"); ui(True)
    r = zeile("person", "Nele Neuland")
    ist("in der Datenbank", (r["organisation"], r["funktion"]), ("Stadt Musterstadt", "Leitung"))
    ist("auf der Kontaktseite", any(p["name"] == "Nele Neuland" for p in post("/api/v3/kontakte")["people"]), True)
    post("/api/v3/import/look")      # nur lesen, ändert nichts
    ist("Lesen ändert nichts", len([x for x in rows("person") if x["name"] == "Nele Neuland"]), 1)


@fall("Kontakte aus dem Adressbuch: nur Bestätigtes, überall sichtbar, ganz zurücknehmbar")
def _():
    import base64
    karte = lambda name, org, mail: "BEGIN:VCARD\r\nVERSION:3.0\r\nFN:%s\r\nN:%s;%s;;;\r\nORG:%s\r\nEMAIL:%s\r\nEND:VCARD\r\n" % (name, name.split()[1], name.split()[0], org, mail)
    datei = karte("Imke Import", "Stadt Musterstadt", "imke@example.org") + karte("Paul Privat", "", "paul@example.org")
    gelesen = post("/api/v3/contacts/read", name="adressbuch.vcf", data=base64.b64encode(datei.encode()).decode())
    ist("Lesen speichert nichts", [x for x in rows("person") if x["name"] in ("Imke Import", "Paul Privat")], [])
    ist("Gruppen", {i["name"]: i["group"] for i in gelesen["items"]}, {"Imke Import": "new", "Paul Privat": "private"})
    key = next(i["key"] for i in gelesen["items"] if i["name"] == "Imke Import")
    fertig = post("/api/v3/contacts/apply", token=gelesen["token"], take={key: {"same": "no", "organisation": "Stadt Musterstadt", "fields": {"email": "imke@example.org"}}}, no=[])
    ist("übernommen", (fertig["new"], fertig["left"]), (["Imke Import"], []))
    r = zeile("person", "Imke Import")
    ist("in der Datenbank", (r["organisation"], r["email"]), ("Stadt Musterstadt", "imke@example.org"))
    ist("auf der Kontaktseite", [p["name"] for p in post("/api/v3/kontakte")["people"] if p["name"] in ("Imke Import", "Paul Privat")], ["Imke Import"])
    ist("zurückgenommen", post("/api/v3/contacts/undo", log=fertig["log"])["left"], 0)
    ist("wieder weg", [x for x in rows("person") if x["name"] == "Imke Import" and not x.get("geloescht")], [])


@fall("Kontakte aus der Nextcloud: der Abgleich ändert nichts in der Datenbank, erst das Übernehmen")
def _():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import cloud_stand_in
    karte = lambda funktion: "BEGIN:VCARD\r\nVERSION:3.0\r\nUID:nk1\r\nFN:Nora Netz\r\nN:Netz;Nora;;;\r\nORG:Stadt Musterstadt\r\nTITLE:%s\r\nEND:VCARD\r\n" % funktion
    sync = lambda op, **d: post("/api/v3/contacts/sync", op=op, **d)
    alle = lambda: {t: rows(t) for t in ("person", "organisation", "projekt", "termin")}
    cloud = cloud_stand_in.Cloud()
    threading.Thread(target=cloud.serve_forever, daemon=True).start()
    vorher = alle()
    try:
        cloud.book([karte("Einkauf")])
        ist("wartet auf die Anmeldung", bool(sync("connect", address=cloud.url)["login"]), True)
        ist("Anmeldung abgebrochen", sync("cancel")["login"], "")
        sync("connect", address=cloud.url)
        cloud.confirmed = True
        for _i in range(100):
            if sync("status")["at"]:
                break
            time.sleep(0.2)
        ist("ein Vorschlag", sync("status")["n"], 1)
        ist("Abgleich ändert nichts", alle(), vorher)
        gelesen = sync("open")
        key = next(i["key"] for i in gelesen["items"] if i["name"] == "Nora Netz")
        fertig = post("/api/v3/contacts/apply", token=gelesen["token"], take={key: {"organisation": "Stadt Musterstadt", "fields": {"funktion": "Einkauf"}}}, no=[])
        ist("übernommen", (zeile("person", "Nora Netz")["organisation"], sync("status")["n"]), ("Stadt Musterstadt", 0))
        danach = alle()
        cloud.book([karte("Vergabe")])
        ist("Änderung im Adressbuch ist nur ein Vorschlag", (sync("now")["n"], alle()), (1, danach))
        cloud.book([])
        ist("im Adressbuch gelöscht, in der Datenbank unverändert", (sync("now")["n"], alle()), (0, danach))
        ist("zurückgenommen", post("/api/v3/contacts/undo", log=fertig["log"])["left"], 0)
        ist("am Server wurde nur gelesen", sorted({x[0] for x in cloud.log if "/dav/" in x[1]}), ["PROPFIND", "REPORT"])
    finally:
        ende = sync("disconnect")
        cloud.shutdown()
        cloud.server_close()
    ist("getrennt, Zugang beendet", (ende["revoked"], cloud.password, sync("status")["on"]), (True, "", False))


@fall("Sicherung enthält die Datenbank mit allen Einträgen und die Einstellungen")
def _():
    vor = {t: len(rows(t)) for t in ("organisation", "person", "projekt", "termin")}
    alt = set((STAND / "sicher").rglob("*.zip"))
    post("/api/v2/backup/now")
    for _i in range(60):
        time.sleep(0.5)
        if not post("/api/v2/backup/status").get("running"):
            break
    z = sorted(set((STAND / "sicher").rglob("*.zip")) - alt)
    ist("eine neue Sicherung", len(z), 1)
    with zipfile.ZipFile(z[0]) as a, tempfile.TemporaryDirectory() as d:
        n = next(x for x in a.namelist() if x.endswith("System/kern.db"))
        k = sqlite3.connect(a.extract(n, d))
        try:
            ist("unbeschädigt", k.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            ist("alle Einträge", {t: k.execute("SELECT count(*) FROM %s WHERE geloescht IS NULL" % t).fetchone()[0] for t in vor}, vor)
            ist("alle offenen Aufgaben", k.execute("SELECT count(*) FROM aufgabe WHERE geloescht IS NULL AND status IN ('offen','in Arbeit','wartet')").fetchone()[0], len(rows("aufgabe")))
        finally:
            k.close()
        ist("Einstellungen dabei", any(x.endswith("state.json") for x in a.namelist()), True)


@fall("Zeitreise: Momente einordnen, markieren, weiterdenken")
def _():
    f = V / "Tage" / HEUTE.strftime("%Y/%Y-%m") / (tag(0) + ".md")
    post("/api/v2/landmarks/thought", text="Das ließe sich übertragen.", question="Was wäre heute anders?", title="Pilot [mit] einer Abteilung", note="Projekte/Beispiel/Beispiel.md")
    t = f.read_text(encoding="utf-8")
    ist("Gedanke steht in der Daily Note", all(x in t for x in ("## Gedanke aus der Zeitreise", "Was wäre heute anders?", "[[Projekte/Beispiel/Beispiel|Pilot mit einer Abteilung]]", "Das ließe sich übertragen.")), True)
    L = post("/api/v2/landmarks/open")
    ist("Öffnen der Zeitreise meldet den Stand der KI-Prüfung", (L["error"], isinstance(L["open"], int)), ("", True))
    f.write_text(t.rstrip("\n") + "\n\n## Notizen\n\nTestmoment: Der Vorstand entscheidet sich nächste Woche.\n", encoding="utf-8", newline="\n")
    for _i in range(60):
        post("/api/v2/analyse", force=not _i)
        L = post("/api/v2/landmarks/start")
        M = [m for m in (post("/api/v2/analyse").get("bilanz") or {}).get("marks") or [] if m[3] == "Testmoment statt Zufall"]
        if M:
            break
        time.sleep(1)
    ist("Moment eingeordnet", [(m[0], m[2], m[6], m[7]) for m in M], [(tag(0), "fork", 3, 0)])
    if not M:
        print(L)
        return
    key = M[0][5]
    post("/api/v2/landmarks/mark", key=key, mark="shaped")
    ist("Zeile bleibt eingeordnet", post("/api/v2/landmarks")["error"], "")
    for _i in range(40):
        r = post("/api/v2/landmarks/path", key=key, title="Testmoment statt Zufall", project="", date=tag(0))
        if not r.get("running"):
            break
        time.sleep(0.5)
    ist("Der andere Weg", r.get("text", "")[:31], "Du hättest auch den anderen Weg")
    try:
        post("/api/v2/landmarks/mark", key="../x", mark="shaped")
        ist("falscher Schlüssel wird abgelehnt", False, True)
    except Nein:
        ist("falscher Schlüssel wird abgelehnt", True, True)


@fall("Gemeinsame Ordner: entstehen auf Klick, ein zweiter Klick ändert nichts")
def _():
    L = lambda: [(x["key"], x["exists"], (V / x["path"]).is_dir(), len(x["files"])) for x in post("/api/v3/contracts")["folders"]["of"]]
    keys = [x[0] for x in L()]
    ist("vorher keiner da", [x[1:] for x in L()], [(False, False, 0)] * len(keys))
    post("/api/v3/contracts", op="folders")
    ist("alle angelegt", L(), [(x, True, True, 0) for x in keys])
    d = V / post("/api/v3/contracts")["folders"]["of"][0]["path"]
    (d / "Probe.txt").write_text("bleibt", encoding="utf-8")
    post("/api/v3/contracts", op="folders")
    ist("vorhandene Datei bleibt", (d / "Probe.txt").read_text(encoding="utf-8"), "bleibt")
    remove(d / "Probe.txt")


@fall("Veranstaltung: Status aus einem Kalender-Feed merken und ändern")
def _():
    e = {"von": tag(20), "title": "Fachtag Beispiel", "link": ""}
    r = post("/api/event", op="status", event=e, status="geplant")
    ist("dieselbe Veranstaltung, kein zweiter Eintrag", post("/api/event", op="status", event=e, status="dabei")["id"], r["id"])
    post("/api/event", op="delete", id=r["id"])


@fall("Aufgaben ordnen: Projekt bestätigen, doppelte zusammenlegen, verschiedene merken")
def _():
    for text in ("Vergleichsangebot Druckerei einholen", "Vergleichsangebot Druckerei einholen", "Einladung Ortsrat Beispielhausen verschicken", "Einladung Ortsrat Beispielhausen verschicken"):
        do("save", typ="aufgabe", data={"text": text})
    pair = lambda word: next(({x["keep"]["tid"], x["drop"]["tid"]} for x in post("/api/v3/tasks/match")["same"] if word in x["keep"]["text"]), None)
    a, b = sorted(x["nr"] for x in rows("aufgabe") if "Druckerei" in x["text"])
    ist("beide Paare genannt", (pair("Druckerei"), len(pair("Ortsrat") or ())), ({a, b}, 2))
    r = post("/api/v3/tasks/match", op="merge", keep=a, drop=b)
    ist("eine Aufgabe bleibt", (sorted(x["nr"] for x in rows("aufgabe") if "Druckerei" in x["text"]), pair("Druckerei")), ([a], None))
    post("/api/todo/undo", undo=r["undo"])
    ist("zurückgenommen", pair("Druckerei"), {a, b})
    post("/api/v3/tasks/match", op="different", keep=a, drop=b)
    ist("verschieden: nicht noch einmal fragen", (pair("Druckerei"), sorted(x["nr"] for x in rows("aufgabe") if "Druckerei" in x["text"])), (None, [a, b]))
    r = post("/api/v3/tasks/match", op="assign", items=[{"tid": a, "project": next(p["id"] for p in post("/api/v3/tasks/match")["running"])}]); ui()
    ist("Projekt zugeordnet", (bool(zeile("aufgabe", a)["projekt"]), len(aufgabe_in_notiz(a))), (True, 1))
    post("/api/todo/undo", undo=r["undo"])
    ist("Zuordnung zurückgenommen", zeile("aufgabe", a)["projekt"] or "", "")
    view = lambda: post("/api/v3/tasks/match")
    c, d = sorted(x["nr"] for x in rows("aufgabe") if "Ortsrat" in x["text"])
    r = post("/api/v3/tasks/match", op="different", pairs=[{"keep": c, "drop": d}])
    ist("„verschieden“ gemerkt", pair("Ortsrat"), None)
    post("/api/v3/tasks/match", op="again", said=r["said"])
    ist("„Rückgängig“ stellt die Frage wieder", pair("Ortsrat"), {c, d})
    pid = next(p["id"] for p in view()["running"])
    name = next(p["name"] for p in view()["running"] if p["id"] == pid)
    do("save", typ="aufgabe", data={"text": "%s: Aushang prüfen" % name})
    t = next(x["nr"] for x in rows("aufgabe") if "Aushang prüfen" in x["text"])
    asked = lambda: next((x["projekt_id"] for x in view()["projects"] if x["tid"] == t), "")
    ist("Projekt vorgeschlagen", asked(), pid)
    r = post("/api/v3/tasks/match", op="refuse", items=[{"tid": t, "project": pid}])
    ist("abgelehnt, die Aufgabe bleibt", (asked() == pid, bool(zeile("aufgabe", t))), (False, True))
    post("/api/v3/tasks/match", op="again", said=r["said"])
    ist("Vorschlag wieder da", asked(), pid)
    ist("Umfeld zeigt die Zeile aus der Notiz", any(x["own"] and "Aushang prüfen" in x["text"] for x in post("/api/v3/tasks/match", op="context", tid=t, path=next(x["path"] for x in view()["projects"] if x["tid"] == t))["lines"]), True)
    for op in ("delete", "done"):
        r = post("/api/v3/tasks/match", op=op, tids=[c, d])
        ist(op + ": beide weg", [x["nr"] for x in rows("aufgabe") if x["nr"] in (c, d) and x["status"] == "offen"], [])
        post("/api/todo/undo", undo=r["undo"])
        ist(op + ": zurückgenommen", sorted(x["nr"] for x in rows("aufgabe") if x["nr"] in (c, d) and x["status"] == "offen"), [c, d])


@fall("Dateien: Favorit und Farbe, neuer Ordner, umbenennen, leerer Ordner in den Papierkorb")
def _():
    marks = lambda: {m["rel"]: (m["dir"], m["fav"], m["color"]) for m in post("/api/v2/files/marks")["marks"]}
    top = next(d["rel"] for d in post("/api/v2/place/level", dir="Projekte/Stadt Musterstadt/Datenplattform")["dirs"] if d["name"] == "Dokumente")
    d = post("/api/v2/file/folder", dir=top, name="Probe Mappe")["rel"]
    (V / d / "Blatt.txt").write_text("x", encoding="utf-8")
    post("/api/v2/file/mark", path=d, color="teal")
    post("/api/v2/file/mark", path=d + "/Blatt.txt", fav=True)
    ist("gemerkt", marks(), {d: (True, False, "teal"), d + "/Blatt.txt": (False, True, "")})
    new = post("/api/v2/file/rename", path=d, name="Probe neu")["rel"]
    ist("Ordner umbenannt", (new, (V / new / "Blatt.txt").is_file(), (V / d).exists()), (top + "/Probe neu", True, False))
    ist("Favorit und Farbe ziehen mit", marks(), {new: (True, False, "teal"), new + "/Blatt.txt": (False, True, "")})
    leaf = post("/api/v2/file/rename", path=new + "/Blatt.txt", name="Seite")["rel"]
    ist("Datei umbenannt, Endung bleibt", (leaf, (V / leaf).is_file()), (new + "/Seite.txt", True))
    post("/api/v2/file/mark", path=leaf, fav=False)
    post("/api/v2/file/mark", path=new, color="")
    ist("wieder weg", marks(), {})
    empty = post("/api/v2/file/folder", dir=new, name="Leer")["rel"]
    post("/api/v2/file/folder_trash", path=empty)
    ist("leerer Ordner im Papierkorb", (V / empty).exists(), False)


@fall("Darstellung: eigenes Hintergrundbild speichern, Unbrauchbares ablehnen, wieder entfernen")
def _():
    raw = b"\xff\xd8\xff\xe0" + b"Probe"      # der Server prüft nur die Kennung eines JPEG, das Bild rechnet vorher die Oberfläche
    look = lambda: {k: ui()[k] for k in ("glass_background", "picture")}
    before = look()
    r = post("/api/v3/background", data="data:image/jpeg;base64," + base64.b64encode(raw).decode())
    ist("gewählt", look(), {"glass_background": "own", "picture": r["picture"]})
    ist("dasselbe Bild kommt zurück", urllib.request.urlopen(urllib.request.Request(B + "/api/v3/background", headers={"X-Cockpit": "1"}), timeout=60).read() == raw, True)
    try:
        post("/api/v3/background", data="data:image/png;base64," + base64.b64encode(b"kein Bild").decode())
        ist("Unbrauchbares abgelehnt", False, True)
    except Nein:
        ist("das gute Bild bleibt", look()["picture"], r["picture"])
    post("/api/v3/background", data="")
    ist("entfernt", look(), {"glass_background": "morning", "picture": 0})
    post("/api/settings", app={"glass_background": before["glass_background"]})


# Alles, was die Oberfläche aufrufen kann, ist entweder oben geprüft oder steht hier mit dem Grund, warum es keinen Eintrag der
# Datenbank ändert. Kommt ein neuer Aufruf dazu, schlägt der Test an, bis er geprüft oder begründet ist.
OHNE_EINTRAG = {
    "Einstellungen, Einrichtung und Technik": """/api/app /api/settings /api/status /api/update /api/update/apply /api/dnd /api/open /api/float /api/claude/*
        /api/routine/run /api/v2/aktiv /api/v2/analyse /api/v2/stand /api/v2/avatar /api/v2/face /api/v2/firmenlogo /api/v3/org-logo /api/v2/release_notes /api/v2/release_notes/seen /api/v2/pick_folder /api/v2/setup/* /api/v2/struct/*
        /api/v2/ws/* /api/v2/backup/clean /api/v2/backup/plan /api/v2/quellen/* /api/v2/tpl/status /api/prep/info /api/v2/inbox/desktop /api/rec/start /api/rec/stop""",
    "Zeigt nur an oder sucht": "/api/v3/entry /api/v2/files/* /api/v2/place/* /api/v2/talk/list /api/v3/daily/suche /api/v3/daily/today /api/v2/trash /api/v2/aufgaben/plan /api/v2/hinweis /api/v3/ids /api/v2/landmarks/document",
    "Dateien und Dokumente, keine Einträge": "/api/v2/office/* /api/v2/file /api/v2/export /api/v2/pdf /api/v2/werk/* /api/v2/inbox/upload /api/v2/eingang/* /api/v2/trash/archive",
    "Handy: Kopplung und Übertragung (Inhalt oben im Fall „Handy“ geprüft)": "/api/v2/mobil/* /api/v2/unterwegs/*",
    "Texte ohne eigenen Eintrag: abgehakte Vorbereitung, Beiträge, News, Veranstaltungen, Tageshinweis": """/api/v2/focus /api/v2/beitraege* /api/v2/social/* /api/news/refresh
        /api/event /api/v2/hinweis/set""",
    "Eigene Tests mit derselben Datenbank (conversationtest, dictationtest, foresighttest, foresightpagetest)": "/api/v2/talk/* /api/v2/dictation/* /api/v2/foresight",
    "Braucht die echte KI, Ergebnis wird erst mit einem oben geprüften Klick übernommen": "/api/v2/radar/frage* /api/v2/radar/linkedin /api/v2/vorschlag/regionen",
}


@fall("Vollständig: jeder Aufruf der Oberfläche ist geprüft oder begründet")
def _():
    web = Path(__file__).resolve().parents[2] / "web"
    q = "".join((web / f).read_text(encoding="utf-8") for f in ("cockpit.html", "shared.js", "people-picker.js", "parts.js", "entry-windows.js", "float.html", "zeitreise.js", "spiel.js", "project-window.js", "project-picture.js", "project-desk.js", "project-actions.js", "project-board.js", "document-order.js", "conversation.js", "dictation.js", "folders.js", "files-page.js", "foresight.js", "meeting-prep.js", "templates.js", "billing.js", "reporting.js", "contracts.js", "contacts-import.js"))
    frei = [x for s in OHNE_EINTRAG.values() for x in s.split()]
    teil = tuple(benutzt)      # im Quelltext steht manchmal nur der Anfang eines Wegs, der Rest wird angehängt
    wege = {p.rstrip("/") for p in re.findall(r"[\"'`](/api/[A-Za-z0-9/_-]+)", q)}
    ist("Meldung schließen", post("/api/msg/dismiss", id="gibt-es-nicht") is not None, True)
    ist("Wege ohne Prüfung", sorted(p for p in wege if p not in benutzt and not any(b.startswith(p + "/") for b in teil) and not any(fnmatch.fnmatch(p, f) or f == p + "/*" for f in frei)), [])
    frei_op = {"open_vault", "open_tpl", "search", "offer_show",      # öffnet oder sucht nur
               "pin_project",                           # angeheftete Projekte: Ansicht, gemerkt in den Einstellungen
               "history", "history_text",               # Logbuch: rechnet nur aus dem, was schon da ist
               "fill_all",                              # stellt nur KI-Läufe an, Vorschläge gelten erst nach einem Klick (projectfilltest.js)
               "proposals", "ask_again", "record", "settings", "switch", "confirm", "dismiss", "restore", "study_search", "study_state", "study_weekly", "ideas", "ideas_state", "idea_task", "idea_no", "merge", "unmerge", "folders", "words", "words_state", "words_no", "extend", "take_back",   # Foresight: foresighttest.py und foresightpagetest.js
               "add", "alt", "vor"}                     # Beiträge für Social Media
    ist("Aktionen ohne Prüfung", sorted(set(re.findall(r"\bop: ?\"([a-z_]+)\"", q)) - befehle - frei_op), [])


@fall("Konsistenzprüfung am Ende")
def _():
    p = post("/api/v3/pruefung")
    ist("Datenbankfunde", [i["text"] for i in p["issues"] if i["art"] in ("db", "ids", "weg", "entfallen", "kern", "kalender")], [])


print("\nVergleiche gut: %d, Funde: %d" % (gut, len(funde)))
for x in sorted(set(re.sub(r"^.*? · ", "", f) for f in funde)):
    print(" -", x[:260])
sys.exit(1 if funde else 0)
