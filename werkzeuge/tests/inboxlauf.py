"""Ende-zu-Ende: echte Dateien in die Inbox legen, „Aufräumen“ auslösen und im Dateisystem nachsehen.

    python werkzeuge/tests/inboxlauf.py http://127.0.0.1:8801 <arbeitsordner des Teststands>

Geprüft wird immer der Ordner selbst, nicht nur die Antwort der App: Datei am Ziel, Datei weg aus der Inbox, Zähler gleich
Ordnerinhalt, Notizen eingetragen, Unsicheres mit Vorschlag, Übernehmen, Rückgängig, Abbruch der KI.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import inbox_dateien as D  # noqa: E402

URL, STAND = sys.argv[1], Path(sys.argv[2])
V = STAND / "vault"
IB, UP = V / "Inbox", V / "Inbox" / "Inbox Upload"
fehler, gut = [], 0


def ruf(pfad, daten=None):
    r = urllib.request.Request(URL + pfad, data=None if daten is None else json.dumps(daten).encode(), headers={"X-Cockpit": "1", "Content-Type": "application/json"})
    try:
        return json.load(urllib.request.urlopen(r, timeout=90))
    except urllib.error.HTTPError as ex:
        return {"error": json.loads(ex.read() or b"{}").get("error") or str(ex)}


def ist(was, a, b=True):
    global gut
    if a == b:
        gut += 1
        print("✓ " + was)
    else:
        fehler.append(was)
        print("✗ %s: %r statt %r" % (was, a, b))


def ordner():
    """Was wirklich in der Inbox liegt, ohne _to_delete."""
    return sorted(p.name for p in UP.iterdir() if p.name != "_to_delete")


def seite():
    return ruf("/api/ui?force=1")["eingang"]


def aufraeumen(was="alles", until=lambda run: True):
    """Startet das Aufräumen und liefert den ersten Lauf, der until erfüllt, spätestens nach zwei Minuten den neuesten."""
    vorher = (json.loads((STAND / "data" / "state.json").read_text(encoding="utf-8")).get("inbox_log") or [{}])[0]
    r = ruf("/api/v2/eingang", {"what": was})
    for _ in range(240):
        time.sleep(0.5)
        L = json.loads((STAND / "data" / "state.json").read_text(encoding="utf-8")).get("inbox_log") or [{}]
        if L[0] != vorher and any(x.get("art") == "dateien" for x in L[:2]):
            ruhe = 0
            while ruhe < 2:             # work/place versucht Ausgelassenes einmal von selbst nach
                time.sleep(0.4)
                ruhe = 0 if ruf("/api/ui")["ampel"].get("jobs") else ruhe + 1
            L = json.loads((STAND / "data" / "state.json").read_text(encoding="utf-8"))["inbox_log"]
            lauf = next(x for x in L if x.get("art") == "dateien")
            if until(lauf):
                return r, lauf
    if L[0] != vorher:
        return r, lauf
    raise SystemExit("Der Lauf ist nicht fertig geworden: %s" % r)


def finde(name):
    return sorted(p.relative_to(V).as_posix() for p in (V / "Projekte").rglob(name))


def text_von(projekt):
    return next(p for p in (V / "Projekte").rglob("*.md") if p.stem in (projekt, "! " + projekt)).read_text(encoding="utf-8")


def tag():
    return "\n".join(p.read_text(encoding="utf-8") for p in (V / "Tage").rglob(time.strftime("%Y-%m-%d") + ".md"))


UP.mkdir(parents=True, exist_ok=True)         # work/place legt den Ordner erst beim ersten Blick in die Inbox an
for p in UP.iterdir():
    p.unlink() if p.is_file() else None
(IB / "Brain Dump.md").write_text("# Brain Dump\n", encoding="utf-8")
(IB / "Sprachnotizen.md").write_text("# Sprachnotizen\n", encoding="utf-8")
D.anlegen(UP)
alle = ordner()
ist("Zähler vor dem Aufräumen = Ordner", sorted(seite()["upload"]), alle)

# 1. Aufräumen: Sicheres liegt danach wirklich im Projekt
r, lauf = aufraeumen()
ist("Nur der Datei-Auftrag startet", r["los"], ["dateien"])
ist("Lauf ohne Fehler", (lauf["ok"], lauf["fehler"]), (True, ""))
for name, projekt in D.SICHER.items():
    z = finde(name)
    ist("%s liegt in %s/Dokumente" % (name, projekt), len(z) == 1 and z[0].endswith("/%s/Dokumente/%s" % (projekt, name)))
    ist("%s ist aus der Inbox weg" % name, (UP / name).exists(), False)
    ist("%s steht in der Projektnotiz, mit Notizen" % name, name in text_von(projekt) and "\t- Erste Notiz aus dem Inhalt" in text_von(projekt))
    ist("%s steht in der Daily Note" % name, name in tag())
ist("Notizen legen keine Aufgabe an", "- [ ] Zweite Notiz" in text_von("Förderantrag"), False)
ist("Ordner als Ganzes abgelegt", finde("Tagesordnung.txt")[0].endswith("/Lenkungskreis Digitalisierung/Dokumente/Unterlagen Lenkung/Tagesordnung.txt"))
ist("_to_delete bleibt unberührt", (UP / "_to_delete" / "alt.txt").exists())
ist("Es liegt nur noch Unsicheres da", ordner(), sorted(D.UNSICHER))

# 2. Zähler, Liste und Vorschläge zeigen denselben Stand wie der Ordner
E = seite()
ist("Zähler nach dem Aufräumen = Ordner", sorted(E["upload"]), ordner())
ist("Jede liegende Datei hat einen Vorschlag mit Ziel und Grund", {k: bool(v["ziel"] and v["grund"]) for k, v in E["vorschlag"].items()}, {k: True for k in D.UNSICHER})
ist("Ergebnis nennt Frage zur Frist", next(x["frage"] for x in lauf["abgelegt"] if x["name"] == "Bericht.pdf") != "")
ist("Noch ein Klick startet nichts Doppeltes", ruf("/api/v2/eingang", {"what": "alles"})["los"], [])

# 3. Übernehmen, ändern, Fehler
a = ruf("/api/v2/eingang/ablegen", {"dinge": [{"name": "Vorlage.pptx", "projekt": "Datenplattform", "notizen": ["Von Hand geändert"]}, {"name": "Gibt es nicht.pdf"}]})
ist("Anderes Projekt gewählt: Datei liegt dort", finde("Vorlage.pptx")[0].endswith("/Datenplattform/Dokumente/Vorlage.pptx"))
ist("Geänderte Notiz steht im Projekt", "Von Hand geändert" in text_von("Datenplattform"))
ist("Fehlende Datei wird gemeldet, hält andere nicht auf", [x["name"] for x in a["fehler"]], ["Gibt es nicht.pdf"])
ist("Antwort enthält schon den neuen Zähler", a["inbox"]["upload"], ["Artikel.pdf"])
a = ruf("/api/v2/eingang/ablegen", {"dinge": [{"name": n} for n in a["inbox"]["vorschlag"]]})
ist("Alle Vorschläge übernommen: Inbox leer", (ordner(), a["inbox"]["upload"], a["fehler"]), ([], [], []))
ist("Zähler ist null", seite()["upload"], [])

# 4. Rückgängig: Datei zurück, Zeilen wieder weg, Vorschlag wieder da
ident = a["abgelegt"][0]["id"]
z = ruf("/api/v2/eingang/zurueck", {"id": ident})
ist("Rückgängig: Datei liegt wieder in der Inbox", ordner(), ["Artikel.pdf"])
ist("Rückgängig: Notizzeile ist weg", "Artikel.pdf" in tag(), False)
ist("Rückgängig: Vorschlag ist wieder da", list(z["inbox"]["vorschlag"]), ["Artikel.pdf"])
ist("Zweimal Rückgängig wird abgelehnt", "Schon zurückgenommen" in str(ruf("/api/v2/eingang/zurueck", {"id": ident}).get("error")))

# 5. Gleicher Name, neuer Inhalt: Der alte Vorschlag gilt nicht mehr. Am Ziel wird nie überschrieben
alt = (V / finde("Bericht.pdf")[0]).read_bytes()
D.pdf(UP / "Artikel.pdf", ["Jetzt geht es um den Förderantrag, neue Version."])
D.pdf(UP / "Bericht.pdf", ["Neue Version zum Förderantrag."])
ist("Geänderte Datei verliert den alten Vorschlag", seite()["vorschlag"], {})
aufraeumen()
ist("Gleicher Name bekommt (2), nichts überschrieben", (len(finde("Bericht (2).pdf")), (V / finde("Bericht.pdf")[0]).read_bytes() == alt), (1, True))
ist("Inbox leer", ordner(), [])

# 6. KI lässt etwas aus, nennt nur den Kunden oder bricht ab: Die Datei bleibt sichtbar, mit ehrlicher Meldung
(UP / "Vergessen.txt").write_text("OHNEANTWORT", encoding="utf-8")
(UP / "Nur Kunde.txt").write_text("NURKUNDE", encoding="utf-8")
D.pdf(UP / "Gescannt.pdf", [])
aufraeumen()
E = seite()
ist("Alles liegt noch da und ist gezählt", sorted(E["upload"]), ["Gescannt.pdf", "Nur Kunde.txt", "Vergessen.txt"])
ist("Von der KI vergessene Datei ist gekennzeichnet", (E["vorschlag"]["Vergessen.txt"]["gelesen"], "nichts zurückgemeldet" in E["vorschlag"]["Vergessen.txt"]["grund"]), (False, True))
ist("Nur der Kunde reicht nicht als Ziel, die Alternative ist ein Projekt", bool(E["vorschlag"]["Nur Kunde.txt"]["projekt"]))
(UP / "Vergessen.txt").write_text("TESTABBRUCH", encoding="utf-8")
# Auf langsamen Rechnern endet hier zuerst noch der selbst gestartete zweite Versuch von oben. Gemeint ist der Lauf mit dem Abbruch
_, lauf = aufraeumen(until=lambda run: not run["ok"])
ist("Abbruch wird als Fehler gemeldet, Dateien unverändert", (lauf["ok"], bool(lauf["fehler"]), len(ordner())), (False, True, 3))

# 7. Unter Windows gesperrte Datei: verständliche Meldung, keine Kopie am Ziel
if os.name == "nt":
    with open(UP / "Nur Kunde.txt", "rb"):
        a = ruf("/api/v2/eingang/ablegen", {"dinge": [{"name": "Nur Kunde.txt", "projekt": "Datenplattform"}]})
    ist("Geöffnete Datei: Meldung statt halber Kopie", ("geöffnet" in str(a["fehler"]), (UP / "Nur Kunde.txt").exists(), finde("Nur Kunde.txt")), (True, True, []))
ist("Pfade außerhalb werden abgelehnt", bool(ruf("/api/v2/eingang/ablegen", {"dinge": [{"name": "../Brain Dump.md", "projekt": "Datenplattform"}]})["fehler"]) and (IB / "Brain Dump.md").exists())
print("\n%d geprüft, %d Fehler" % (gut + len(fehler), len(fehler)))
sys.exit(1 if fehler else 0)
