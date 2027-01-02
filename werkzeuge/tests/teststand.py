"""Startet work/place auf einer Wegwerf-Kopie, damit Klick- und Aufgabentests nie einen echten Ordner berühren.

Aufruf: python werkzeuge/tests/teststand.py <arbeitsordner> [--port 8801] [--vorlage <ordner>] [--neu] [--seen <version>] [--keep] [--fence <ordner> ...]

Ohne --vorlage entsteht der Beispiel-Workplace mit erfundenen Namen (workplace_demo.py) samt Zusatzdaten für die Tests.
Mit --vorlage wird <ordner>/vault und <ordner>/data (config.json, state.json, aliases.json) kopiert; die Vorlage bleibt unverändert.
Mit --vorlage grown entsteht der gewachsene Vault mit nummerierten Ordnern aus link_world.py.
Mit --seen gilt diese Version als zuletzt gezeigt, dann erscheint das Fenster mit den Neuerungen wie nach einem Update.
Mit --neu ist noch nichts eingerichtet, wie direkt nach der Installation (für ersterstart.js).

Mit --keep startet ein vorhandener Teststand noch einmal, ohne ihn neu aufzubauen: Neustart der App oder, von einer anderen Version aus, ein Update.

Mit --fence darf die App nur noch im Arbeitsordner schreiben, keine fremden Programme starten und die genannten Ordner (echter Vault, echte Daten)
auch nicht lesen. Jeder Versuch steht in <arbeitsordner>/fence.log. Pflicht, wenn die Vorlage eine Kopie echter Daten ist.

Im Teststand gilt immer: kein Netz, kein Mikrofon (Diktat liefert den Text aus <arbeitsordner>/diktat.txt), keine echte KI (ein Platzhalter-Programm antwortet), nichts wird in Word, Obsidian oder
im Browser geöffnet. Was geöffnet worden wäre, steht in <arbeitsordner>/geoeffnet.log.
"""
import argparse
import datetime as dt
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import url2pathname

HIER = Path(__file__).resolve().parent
CODE = HIER.parent.parent

KI = '''#!/usr/bin/env python3
import json, re, sys, time
a = sys.argv[1:]
if "--version" in a:
    print("2.0.0 (Claude Code)"); sys.exit(0)
if a[:1] == ["auth"]:
    print(json.dumps({"loggedIn": True, "authMethod": "claude.ai"})); sys.exit(0)
try:
    auftrag = sys.stdin.read() + " ".join(a)
except Exception:
    auftrag = ""
if "Meine Anweisung (oft diktiert" in auftrag or "- Abschnitt: `## Diktat" in auftrag or "Vorbereitung" in auftrag[:3000]:      # was die KI zu Dokumenten und Terminen wirklich bekommt, für meetingpreptest.js
    with open(__file__ + "-orders.txt", "a", encoding="utf-8") as f:
        f.write(auftrag + "\\n=====\\n")
time.sleep(1.5)
m = re.search("Ändere die bestehende Datei „([^“]+[.]pptx)“", auftrag)
if m and "TESTKÜRZUNG" in auftrag:      # echte Änderung an der Datei: Folie 3 behält nur den ersten Punkt
    from pptx import Presentation
    p = Presentation(m.group(1))
    tf = p.slides[2].placeholders[1].text_frame
    for x in list(tf.paragraphs)[1:]:
        x._p.getparent().remove(x._p)
    p.save(m.group(1))
    print("GEÄNDERT: Folie 3 gekürzt."); sys.exit(0)
m = re.search("Ändere die bestehende Datei „([^“]+[.]md)“", auftrag)
if m and ("TESTÄNDERUNG" in auftrag or "Übersetze den gesamten Text" in auftrag):      # Notiz wirklich ändern
    from pathlib import Path
    f = Path(m.group(1))
    f.write_text(f.read_text(encoding="utf-8").replace("Guten Morgen", "Good morning") + "Geändert." + chr(10), encoding="utf-8")
    print("GEÄNDERT: Testtext eingesetzt."); sys.exit(0)
m = re.search("Speichere unter `([^`]+[.]pptx)`", auftrag)
if m and "Erstelle daraus" in auftrag:      # Präsentation aus einer Notiz wirklich anlegen
    import os
    os.makedirs(os.path.dirname(m.group(1)), exist_ok=True)
    try:
        from pptx import Presentation
        p = Presentation()
        p.slides.add_slide(p.slide_layouts[0]).shapes.title.text = "Mit Vorlage" if "Nimm die Vorlage" in auftrag else "Ohne Vorlage"
        p.save(m.group(1))
    except ImportError:
        open(m.group(1), "wb").close()
    print("Fertig."); sys.exit(0)
m = re.search("Speichere unter `([^`]+[.]docx)`", auftrag)
if m and "Erstelle daraus" in auftrag:      # Textdokument aus einer Datei wirklich anlegen
    import os
    from docx import Document
    os.makedirs(os.path.dirname(m.group(1)), exist_ok=True)
    d = Document()
    d.add_paragraph("Erstellter Text")
    d.save(m.group(1))
    print("Fertig."); sys.exit(0)
if "STAMMDATEN:" in auftrag:      # Kontakte im Internet prüfen: feste Funde für Personen, eine verbotene und eine private Quelle dazu
    P, O = [], []
    for l in auftrag.splitlines():
        m = re.match("- id ([a-z]+-[0-9a-f]+): ([^|]+) [|] (.*)", l)
        if not m:
            continue
        i, n, st = m.groups()
        q = lambda w, u="https://www.beispiel.example.org/team", **k: dict(wert=w, quelle=u, **k)
        if i.startswith("org"):
            O.append({"id": i, "angaben": {"ort": q("Musterstadt"), "website": q("https://www.beispiel.example.org")}})
        elif "Niemand" in n:
            P.append({"id": i, "angaben": {}})
        else:
            mail = n.split()[-1].lower().replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss") + "@example.org"
            P.append({"id": i, "angaben": {"funktion": q("Leitung Testbereich", hinweis="laut Teamseite"), "email": q(mail),
                                           "organisation": q("Netzwerk Fremdquelle", "https://www.linkedin.com/in/x")}})
    print("Ich habe gesucht.")
    print("STAMMDATEN: " + json.dumps({"organisationen": O, "personen": P}, ensure_ascii=False)); sys.exit(0)
if "ERGAENZT:" in auftrag:      # Angaben aus eigenen Notizen: erste Stelle als Beleg, dazu Falsches, das die App aussortieren muss
    out = {}
    for teil in re.split("(?m)^### id ", auftrag.split("## Einträge")[1].split("## Schon vergebene Tags")[0])[1:]:
        i, want = teil.split(":")[0], teil.split("Gesucht: ")[1].splitlines()[0].split(", ")
        rows = [l[2:] for l in teil.splitlines() if l.startswith("- ")]
        proof, a = " ".join(rows[-1].split()[:6]) if rows else "", {}
        if "tags" in want:
            a["tags"] = {"wert": ["Breitband", "smart-city", "projekt"], "beleg": proof}
        if "art" in want:
            a["art"] = {"wert": "kunde", "beleg": proof}
        if "email" in want:
            a["email"] = {"wert": "erfunden@example.org", "beleg": proof}
        for l in rows:
            if l.startswith("Mögliche Beteiligte: "):
                a["beteiligte"] = {"wert": [l.split(": ", 1)[1].split("; ")[0], "Erfundene Person"], "beleg": proof}
        out[i] = a
    print("ERGAENZT: " + json.dumps(out, ensure_ascii=False)); sys.exit(0)
if "EINSORTIERT:" in auftrag:      # Dateien aus der Inbox: Zuordnung allein nach dem ausgelesenen Inhalt, damit der Test merkt, wenn eine Dateiart nicht lesbar ist
    if "TESTABBRUCH" in auftrag:
        print("Testabbruch"); sys.exit(1)
    projekte = re.findall("(?m)^- (.+?)(?: [(][^|]*[)])? [|] ", auftrag.split("## Projekte")[1].split("## Andere Ordner")[0])
    ordner = re.findall("(?m)^- (.+)$", auftrag.split("## Andere Ordner")[1].split("## Antwort")[0])
    out = []
    for teil in re.split("(?m)^### ", auftrag.split("## Einträge")[1])[1:]:
        name, inhalt = teil.splitlines()[0].split(": ", 1)[1], teil[len(teil.splitlines()[0]):]
        if "OHNEANTWORT" in inhalt:
            continue
        p = next((x for x in projekte if x in inhalt), "")
        o = {"name": name, "titel": "Beispielinhalt zu " + (p or "einem allgemeinen Thema"), "notizen": ["Erste Notiz aus dem Inhalt", "- [ ] Zweite Notiz mit Kästchen"], "projekt": p, "ziel": "", "sicher": bool(p), "grund": "Der Inhalt nennt das Projekt."}
        if not p:
            o.update(ziel=ordner[0] if ordner and "NURKUNDE" not in inhalt else "Projekte", alternativen=projekte[:1], grund="Der Inhalt nennt kein Projekt.")
        if "ARBEITSPAKET: " in inhalt:
            o["projektplan"] = {"packages": [{"name": x.strip(), "planned_days": 2} for x in re.findall("ARBEITSPAKET: (.+)", inhalt)]}
        if "Frist" in inhalt:
            o["frage"] = "Soll die Frist als Aufgabe ins Projekt?"
        out.append(o)
    print("Ich habe alles gelesen."); print("EINSORTIERT:"); print(json.dumps(out, ensure_ascii=False)); sys.exit(0)
if "ordnest einzelne Zeilen aus Arbeitsnotizen" in auftrag:      # Zeitreise: Nur Zeilen mit dem Wort „Testmoment“ sind ein Moment
    Z = [json.loads(l) for l in auftrag.split("Zeilen:")[-1].splitlines() if l.startswith('{"nr"')]
    print(json.dumps([{"nr": z["nr"], "muster": "fork", "titel": "Testmoment statt Zufall", "gewicht": 3} for z in Z if "Testmoment" in z["text"]])); sys.exit(0)
if "Gedankenspiel zu einer früheren Entscheidung" in auftrag:
    print("Du hättest auch den anderen Weg nehmen können. Was davon wäre heute noch nützlich?"); sys.exit(0)
if "in einen Projektplan. Das Projekt heißt" in auftrag:      # Projektmanagement: fester Vorschlag, „Fertig: <Paket>“ meldet ein vorhandenes Paket fertig
    stoff = auftrag.split("<<<TEXT")[-1].split("TEXT>>>")[0]
    text = (auftrag.split("## Auftrag")[1].split("## Regeln")[0] if "## Auftrag" in auftrag else "") + stoff
    m = re.search(r"Fertig: (.+)", text)
    if "Übertrage den Bestand" in text:         # Bestand aus dem Vault: nur mit dem, was im Material steht
        offen = re.findall("(?m)^- (.+?)(?: [(]bis [^)]*[)])?$", stoff.split("### Offene Aufgaben")[1].split("### ")[0]) if "### Offene Aufgaben" in stoff else []
        konzept = next((t for t in re.findall("(?m)^### (.+)$", stoff) if "Konzept" in t), "Projektnotiz")
        P = {"plan": {"background": "Der Bestand steht in Notizen."}, "contract": {"ordered_on": "2026-11-02", "starts_on": "2026-12-01", "ends_on": "2027-06-30", "contact": "Erika Musterfrau", "funding_code": "BSP-1"},
             "strands": [{"name": "Technik", "role": "lead", "status": "active", "origin": "Projektnotiz"}, {"name": "Beteiligung", "status": "waiting"}],
             "people": [{"name": "Erika Musterfrau", "role": "Auftraggeberin", "side": "client"}, {"name": "Niemand Bekannt"}],
             "milestones": [{"name": "Betrieb beginnt", "due_on": "2027-03-31", "origin": "Projektnotiz"}],
             "packages": [{"name": "Datenkatalog aufbauen", "strand": "Technik", "result": "Katalog mit allen Quellen", "origin": konzept, "tasks": offen[:2]}, {"name": "Fachbereiche einbinden", "strand": "Beteiligung", "origin": "Erfundene Quelle"}],
             "tasks": [{"text": "Raum für den Auftakt buchen", "strand": "Beteiligung", "origin": "Projektnotiz"}] + ([{"text": offen[-1]}] if offen else []),
             "log": [{"kind": "decision", "text": "Pilot mit drei Fachbereichen", "status": "closed", "date": "2026-11-16", "origin": "Projektnotiz"}, {"kind": "question", "text": "Wer betreibt die Plattform?"}],
             "goals": [{"text": "Alle Quellen sind auffindbar"}], "state": {"text": "Der Pilot läuft mit drei Fachbereichen.", "date": "2026-11-30"}, "time": [{"package": "Datenkatalog aufbauen", "days": 1}]}
    elif "Entwürfe für alle Felder von „evaluation“" in text:
        P = {"evaluation": {"goal_answer": "Der Leitfaden liegt vor.", "lasting_answer": "Der Leitfaden bleibt in Gebrauch."}}
    elif "Ziele dieses Projekts messbar" in text:         # ein Ziel ergänzen, eins neu, ein Wert mit Datum
        P = {"goals": [{"text": "Alle Fachbereiche melden ihre Daten", "indicator": {"name": "Meldende Fachbereiche", "unit": "Fachbereiche", "target": 12, "source": "Datenkatalog", "rhythm": "monatlich"}},
                       {"text": "Datensätze sind auffindbar", "level": "outcome", "indicator": {"name": "Auffindbare Datensätze", "unit": "Datensätze", "source": "Suchprotokoll"}}],
             "values": [{"goal": "Alle Fachbereiche melden ihre Daten", "value": 3, "date": "2026-12-01"}]}
    elif "höchstens fünf Lücken" in text:
        P = {"log": [{"kind": "question", "text": "Wer pflegt den Leitfaden nach dem Projekt?", "action": "Zuständigkeit klären"}]}
    elif "Tagessatz" in text:
        P = {"plan": {"day_rate": 900, "offer_valid_until": "2027-02-28"}, "time": [{"package": "Interviews führen", "days": 0.5, "activity": "Leitfragen"}],
             "log": [{"kind": "decision", "text": "Der Rat entscheidet über den Betrieb", "due_on": "2027-03-31", "status": "open"}, {"kind": "risk", "text": "Zahlen kommen zu spät", "probability": "high", "impact": "medium"}],
             "values": [{"indicator": "Fachbereiche mit Leitfaden", "value": 3}, {"indicator": "Gibt es nicht", "value": 1}]}
    else:
        P = {"packages": [{"name": m.group(1).strip(), "status": "done"}]} if m else {"plan": {"background": "Bisher gibt es keinen gemeinsamen Leitfaden."},
         "milestones": [{"name": "Bericht liegt vor", "due_on": "2027-05-31"}], "packages": [
            {"name": "Interviews führen", "result": "Zwölf Gesprächsnotizen", "planned_days": 6, "starts_on": "2027-03-01", "ends_on": "2027-03-26", "milestone": "Bericht liegt vor",
             "tasks": [{"text": "Gesprächspartner einladen", "due": "2027-02-20", "subtasks": ["Liste der Fachbereiche abstimmen", "Einladungstext schreiben"]}]},
            {"name": "Bericht schreiben", "planned_days": 4, "starts_on": "2027-03-15", "ends_on": "2027-04-30", "milestone": "Bericht liegt vor", "after": ["Interviews führen"]}],
         "goals": [{"text": "Alle Fachbereiche nutzen den Leitfaden", "indicator": {"name": "Fachbereiche mit Leitfaden", "target": 8}}]}
    print("PROJEKTPLAN:"); print(json.dumps(P, ensure_ascii=False)); sys.exit(0)
if "mit QUELLEN: beginnt" in auftrag:     # Quellensuche: feste Antwort mit guten, toten, doppelten und verbotenen Adressen
    e = lambda n, pfad, **k: dict({"name": n, "url": "https://www.example.org/" + pfad, "bezug": "Datenkultur", "grund": "Passt zum Thema."}, **k)
    print("QUELLEN: " + json.dumps({
        "news": [e("Fachportal Beispiel", "fachportal", art="web"), e("Totes Portal", "tot", art="rss"), e("Podcast Beispiel", "podcast.xml", art="podcast"),
                 e("Altes Portal", "alt.xml", art="rss"), dict(e("Eigenes Netz", ""), url="http://127.0.0.1/feed", art="rss")],
        "suche": [{"begriff": "Stadt Musterstadt", "bezug": "Datenkultur", "grund": "Kein eigener Feed."}],
        "event": [e("Verband Beispiel", "termine"), e("Verein ohne Termine", "leer.ics")],
        "haus": [e("Institut Beispiel", "studien", herkunft="forschung", nutzen=["foresight", "events"], verkauft=False), e("Haus ohne Seite", "tot", herkunft="beratung", nutzen=["foresight"])],
        "thema": [{"name": "Datenkultur", "begriffe": ["Datenkultur", "Datenkompetenz"], "grund": "Kommt in Projekten vor."}]}, ensure_ascii=False))
    sys.exit(0)
if "GESPRAECH:" in auftrag:      # Gespräch auswerten: Aufgaben mit bekannter, unbekannter und eigener Person, ein Termin, zwei Notizen
    if "TESTABBRUCH" in auftrag:
        print("Testabbruch"); sys.exit(1)
    import datetime as dt
    tag = lambda n: (dt.date.today() + dt.timedelta(days=n)).isoformat()
    G = {"summary": "## Ergebnis" + chr(10) * 2 + "Die Runde stimmt dem Pilot zu." + chr(10) + "- [ ] Kein echtes Kästchen" + (" Ausführlich beschrieben." if "ausführlich, das heißt" in auftrag else "")}
    if "- tasks:" in auftrag:
        G.update(tasks=[{"text": "Liste der Fachbereiche schicken", "due": tag(4), "person": "Anna Weber", "at": "0:14"}, {"text": "Raum für den Auftakt buchen", "at": "0:21"},
                        {"text": "Zahlen für den Pilot liefern", "due": "bald", "person": "Paul Unbekannt"}],
                 meetings=[{"title": "Auftakt Pilot", "date": tag(9), "start": "10:00", "end": "11:30", "place": "Raum 2", "people": ["Anna Weber"], "at": "0:21"}],
                 notes=[{"kind": "decision", "text": "Der Pilot startet mit drei Fachbereichen", "at": "0:07"}, {"kind": "note", "text": "Die Kantine bleibt bis Januar geschlossen"}])
    if "- place:" in auftrag:
        G["place"] = {"project": re.findall("(?m)^- Projekt: (.+?)(?: [(][^)]*[)])?$", auftrag)[0], "why": "Es geht um den Pilot."}
    print("Ich habe das Gespräch gelesen."); print("GESPRAECH:"); print(json.dumps(G, ensure_ascii=False)); sys.exit(0)
if "DIKTAT-ERGEBNIS:" in auftrag:      # Diktat sortieren: Was die Antwort enthält, steht als Stichwort im gesprochenen Text
    import datetime as dt
    gesagt = auftrag.split("<<<TEXT")[-1].split("TEXT>>>")[0]
    if "TESTABBRUCH" in gesagt:
        print("Testabbruch"); sys.exit(1)
    tag = lambda n: (dt.date.today() + dt.timedelta(days=n)).isoformat()
    G, PJ = {}, "datenplattform"
    if "Liste" in gesagt: G["tasks"] = [{"text": "Liste an Anna Weber schicken", "due": tag(3), "project": PJ}, {"text": "Zahlen liefern", "person": "Paul Unbekannt", "project": "Gibt es nicht"}]
    if "Auftakt" in gesagt: G["meetings"] = [{"title": "Auftakt Diktat", "date": tag(8), "start": "10:00", "place": "Raum 2", "project": PJ}]
    if "Präsentation" in gesagt: G["documents"] = [{"text": "Erstelle eine Präsentation mit höchstens fünf Folien zur Datenplattform", "project": PJ}]
    if "entschieden" in gesagt: G["notes"] = [{"kind": "decision", "text": "Der Probebetrieb beginnt im März", "project": PJ}, {"kind": "note", "text": "Die Ansprechperson wechselt im Mai", "project": PJ}]
    if "Kantine" in gesagt: G.setdefault("notes", []).append({"kind": "note", "text": "Die Kantine war voll"})
    if "zuletzt" in gesagt: G["ask"] = "Wann habe ich zuletzt mit Anna Weber gesprochen?"
    print("DIKTAT-ERGEBNIS:"); print(json.dumps(G, ensure_ascii=False)); sys.exit(0)
if "Antworte nur mit dem Wort OK" in " ".join(a):      # Prüfung der Verbindung: Ohne diese Antwort gilt die KI als gestört und ihre Knöpfe sind gesperrt
    print("OK"); sys.exit(0)
print("Testlauf ohne KI: nichts geändert.")
'''


def zusatz(v: Path):
    """Mehr Stoff für die Tests: Brain Dump, Datei in der Inbox, Dokumente, gleiche Aufgabe an zwei Stellen, Zusagen."""
    bd = v / "Inbox" / "Brain Dump.md"
    bd.write_text(bd.read_text(encoding="utf-8") + "\n- Idee: Checkliste für den Lenkungskreis\n- Rückruf bei der Stadt Musterstadt\n", encoding="utf-8")
    up = v / "Inbox" / "Inbox Upload"
    up.mkdir(parents=True, exist_ok=True)
    (up / "Protokoll Beispiel.txt").write_text("Protokoll, erfundener Inhalt.\n", encoding="utf-8")
    projekte = sorted(p for p in (v / "Projekte").rglob("*.md") if p.stem in (p.parent.name, "! " + p.parent.name))
    heute = dt.date.today()
    if projekte:
        (projekte[0].parent / "Dokumente").mkdir(exist_ok=True)
        office_dateien(projekte[0].parent / "Dokumente")
    for i, p in enumerate(projekte):
        dok = p.parent / "Dokumente"
        dok.mkdir(exist_ok=True)
        for name in ("Konzept V1.md", "Konzept V2.md"):
            (dok / name).write_text("# %s\n\nBeispieltext, %s.\n" % (name[:-3], p.parent.name), encoding="utf-8")
        t = p.read_text(encoding="utf-8").rstrip("\n")
        t += "\n\n## Aufgaben Test\n\n- [ ] Unterlagen für %s zusammenstellen 📅 %s\n- [ ] Rückmeldung zu %s einholen 📅 %s\n- [ ] Offener Punkt ohne Datum zu %s\n" % (
            p.parent.name, heute, p.parent.name, heute - dt.timedelta(days=2), p.parent.name)
        p.write_text(t, encoding="utf-8")
    tag = v / "Tage" / str(heute.year) / heute.strftime("%Y-%m") / ("%s.md" % heute)
    if projekte:
        n = projekte[0].parent.name
        zeilen = "\n## [[%s]]\n\nTestnotiz.\n- [ ] Unterlagen für %s zusammenstellen 📅 %s\n- [ ] Zahlen liefern #zusage an [[Anna Weber]] 📅 %s\n" % (n, n, heute, heute)
        tag.parent.mkdir(parents=True, exist_ok=True)
        alt = tag.read_text(encoding="utf-8") if tag.exists() else "---\ntyp: daily\ndatum: %s\n---\n# %s\n" % (heute, heute)
        tag.write_text(alt.rstrip("\n") + "\n" + zeilen, encoding="utf-8")
    kalender(v, projekte[0].parent.name if projekte else "Beispiel")


def kalender(v: Path, projekt=""):
    """Kleiner Kalender (System/calendar.ics): Einzeltermine, eine Serie, ein mehrtägiger und ein privater Termin."""
    tag = dt.date.today()
    werktag = lambda n: tag + dt.timedelta(days=n + (0 if (tag + dt.timedelta(days=n)).weekday() < 5 else 2))
    z = lambda d, h: d.strftime("%Y%m%dT") + "%02d0000" % h
    ev = [("t1", werktag(0), 15, "Rückblick %s" % projekt, ""), ("t2", werktag(1), 10, "Lenkungskreis %s" % projekt, ""), ("t3", werktag(2), 14, "Abstimmung Anna Weber", ""),
          ("t4", werktag(3), 9, "Privater Termin", ""), ("t5", werktag(6), 11, "Workshop Quellen", ""), ("t6", werktag(1), 8, "Wochenrunde", "RRULE:FREQ=WEEKLY;COUNT=6\r\n")]
    out = ["BEGIN:VCALENDAR\r\nVERSION:2.0\r\n"]
    for uid, d, h, titel, rr in ev:
        out.append("BEGIN:VEVENT\r\nUID:%s@example.org\r\nDTSTART:%s\r\nDTEND:%s\r\nSUMMARY:%s\r\nLOCATION:Raum 1\r\n%sEND:VEVENT\r\n" % (uid, z(d, h), z(d, h + 1), titel, rr))
    out.append("BEGIN:VEVENT\r\nUID:t7@example.org\r\nDTSTART;VALUE=DATE:%s\r\nDTEND;VALUE=DATE:%s\r\nSUMMARY:Messe Musterstadt\r\nEND:VEVENT\r\n"
               % ((tag + dt.timedelta(days=9)).strftime("%Y%m%d"), (tag + dt.timedelta(days=12)).strftime("%Y%m%d")))
    (v / "System").mkdir(exist_ok=True)
    (v / "System" / "calendar.ics").write_text("".join(out) + "END:VCALENDAR\r\n", encoding="utf-8", newline="")


def office_dateien(ordner: Path):
    """Präsentation und Textdokument für die Ansichten des Editors. Ohne python-pptx/python-docx entfallen sie."""
    try:
        from docx import Document
        from pptx import Presentation
    except ImportError:
        return
    pr = Presentation()
    s = pr.slides.add_slide(pr.slide_layouts[0])
    s.shapes.title.text, s.placeholders[1].text = "Projektstand Beispiel", "Muster GmbH"
    for titel, punkte in (("Ziel", ["Ein gemeinsamer Katalog", "Klare Zuständigkeit"]), ("Stand", ["Workshop durchgeführt", "Quellen gesammelt", "Rückfragen offen"]),
                          ("Quellen", ["Lager: zehn Quellen", "Einkauf: fünf Quellen"]), ("Stand", ["Beispieltext mit vielen Wörtern " * 25]), ("Ausblick", ["Start im Januar"])):
        s = pr.slides.add_slide(pr.slide_layouts[1])
        s.shapes.title.text, tf = titel, s.placeholders[1].text_frame
        tf.text = punkte[0]
        for x in punkte[1:]:
            tf.add_paragraph().text = x
    pr.core_properties.last_modified_by = "Alex Beispiel"
    pr.core_properties.modified = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    pr.save(str(ordner / "Teststand Folien.pptx"))
    d = Document()
    d.add_heading("Protokoll Beispiel", 0)
    for titel in ("Ergebnisse", "Vereinbarungen", "Offene Punkte"):
        d.add_heading(titel, 1)
        for _ in range(9):
            d.add_paragraph("Am 10. Dezember haben sechs Abteilungen ihre Quellen vorgestellt. Ziel war ein gemeinsames Bild. " * 4)
    d.core_properties.last_modified_by = "Alex Beispiel"
    d.core_properties.modified = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    d.save(str(ordner / "Teststand Protokoll.docx"))


def aufbauen(ziel: Path, port: int, vorlage=None, neu=False, seen=""):
    if ziel.exists() and any(ziel.iterdir()) and not (ziel / "teststand.txt").exists():
        sys.exit("Der Arbeitsordner ist nicht leer und kein Teststand: %s" % ziel)
    shutil.rmtree(ziel, ignore_errors=True)
    for d in ("data", "sicher", "tmp", "home", "bin"):
        (ziel / d).mkdir(parents=True)
    (ziel / "teststand.txt").write_text("Wegwerf-Ordner von werkzeuge/tests/teststand.py\n", encoding="utf-8")
    v = ziel / "vault"
    if neu:
        cfg = {"vault_path": ""}
    elif vorlage:
        if vorlage == "grown":
            import link_world
            vorlage = ziel / "grown"
            link_world.build(vorlage)
        shutil.copytree(Path(vorlage) / "vault", v)
        for f in ("config.json", "state.json", "aliases.json"):
            q = Path(vorlage) / "data" / f
            if q.exists():
                shutil.copy2(q, ziel / "data" / f)
        cfg = json.loads((ziel / "data" / "config.json").read_text(encoding="utf-8-sig"))
    else:
        subprocess.run([sys.executable, str(CODE / "werkzeuge" / "workplace_demo.py"), str(v)], check=True, stdout=subprocess.DEVNULL)
        zusatz(v)
        cfg = {"vault_name": "Beispiel", "self_names": ["Alex Beispiel"], "app": {"user_name": "Alex Beispiel", "user_role": "Beratung"}}
    # alles, was nach außen wirkt, aus
    cfg.update(vault_path="" if neu else str(v), port=port, calendar_html_url="", calendar_folder_id="", calendar_url="", calendar_file="")
    a = cfg.setdefault("app", {})
    a.update(mobil_on=False, mobil_dir="", unterwegs_on=False, unterwegs_url="", backup_on=False, backup_dir=str(ziel / "sicher"),
             update_source="", update_every="off", prep_auto=False, stamm_web=False, workspaces=[], tpl_dir="", contacts_sync={}, lang="de")
    a["routines"] = {k: dict(r, on=False) for k, r in (a.get("routines") or {}).items() if isinstance(r, dict)}
    (ziel / "data" / "config.json").write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
    # Die Neuerungen nach einem Update prüft releasetest.js, die übrigen Tests sollen das Fenster nicht vorfinden
    st = ziel / "data" / "state.json"
    zustand = json.loads(st.read_text(encoding="utf-8")) if st.exists() else {}
    zustand["release_seen"] = seen or (CODE / "version.txt").read_text(encoding="utf-8").strip()
    st.write_text(json.dumps(zustand, ensure_ascii=False, indent=1), encoding="utf-8")
    ki = ziel / "bin" / "claude"
    ki.write_text(KI, encoding="utf-8")
    ki.chmod(ki.stat().st_mode | stat.S_IXUSR)
    if os.name == "nt":
        (ziel / "bin" / "claude.cmd").write_text('@"%s" "%%~dp0claude" %%*\r\n' % sys.executable, encoding="utf-8")


def diktat_attrappe(ziel: Path):
    """Mikrofon und Spracherkennung ersetzen: Jede Aufnahme „hört“ den Text aus <arbeitsordner>/diktat.txt."""
    import importlib.machinery
    import types
    satz = ziel / "diktat.txt"
    satz.write_text("Rückmeldung an Erika Musterfrau bis Freitag schicken.", encoding="utf-8")

    class InputStream:
        def __init__(self, callback=None, blocksize=1600, **k):
            self.cb, self.n, self.an = callback, blocksize, False

        def start(self):
            import threading

            def lauf():
                import numpy as np
                while self.an:
                    self.cb(np.full((self.n, 1), 0.05, dtype="float32"), self.n, None, None)
                    time.sleep(0.02)
            self.an = True
            threading.Thread(target=lauf, daemon=True).start()

        def stop(self):
            self.an = False

        close = stop

    class WhisperModel:
        def __init__(self, *a, **k):
            pass

        def transcribe(self, *a, **k):
            return [types.SimpleNamespace(text=satz.read_text(encoding="utf-8"))], None
    for name, inhalt in (("sounddevice", {"InputStream": InputStream}), ("faster_whisper", {"WhisperModel": WhisperModel})):
        m = types.ModuleType(name)
        m.__spec__ = importlib.machinery.ModuleSpec(name, None)
        m.__dict__.update(inhalt)
        sys.modules[name] = m


SAETZE = [(0, "Guten Morgen zusammen, wir sprechen heute über den Pilot."), (1, "Der Pilot startet mit drei Fachbereichen."), (2, "Die Liste der Fachbereiche schicke ich bis Freitag."),
          (0, "Den Auftakt machen wir in Raum zwei."), (3, "Dafür brauche ich noch Zahlen."), (1, "Die liefere ich."), (0, "Dann danke ich euch.")]


def gespraech_attrappe(conversation):
    """Spracherkennung und Sprechertrennung für Gespräche: vier Stimmen in sieben Beiträgen, unabhängig vom Ton."""
    def words(*a):
        return [w for i, (_, t) in enumerate(SAETZE) for w in conversation.spread(t, i * 7, i * 7 + 6)]
    conversation.whisper_words = words
    conversation.install_sherpa = lambda: None
    conversation.fetch = lambda *a: None
    conversation.speakers = lambda x, models, count=0, *a: [(i * 7, i * 7 + 6, min(w, (count or 4) - 1)) for i, (w, _) in enumerate(SAETZE)]


def quellen_attrappe(quellenvorschlag):
    """Antworten für die Quellensuche: Das Netz ist im Teststand aus, die Prüfung der Quellen soll trotzdem laufen."""
    tag = lambda n: dt.date.today() + dt.timedelta(days=n)
    rss = lambda d: "<?xml version='1.0'?><rss><channel><item><title>Beispielmeldung</title><link>https://www.example.org/1</link><pubDate>%s</pubDate></item></channel></rss>" % d.isoformat()
    ics = lambda *t: "BEGIN:VCALENDAR\r\n" + "".join("BEGIN:VEVENT\r\nUID:%d@example.org\r\nDTSTART;VALUE=DATE:%s\r\nSUMMARY:Beispieltagung\r\nEND:VEVENT\r\n" % (i, d.strftime("%Y%m%d")) for i, d in enumerate(t)) + "END:VCALENDAR\r\n"
    seiten = {"/fachportal": ('<html><link rel="alternate" type="application/rss+xml" href="/feed.xml"></html>', "text/html"), "/feed.xml": (rss(tag(-2)), "text/xml"),
              "/podcast.xml": (rss(tag(-9)), "text/xml"), "/alt.xml": (rss(tag(-900)), "text/xml"), "/rss/search": (rss(tag(-1)), "text/xml"),
              "/studien": ("<html><h1>Studien</h1></html>", "text/html"),
              "/termine": ('<html><a href="webcal:' + '//www.example.org/termine.ics">Kalender abonnieren</a></html>', "text/html"),
              "/termine.ics": (ics(tag(-30), tag(20), tag(40)), "text/calendar"), "/leer.ics": (ics(tag(-30)), "text/calendar")}

    def holen(url):
        from urllib.parse import urlparse
        u = urlparse(url)
        if u.hostname not in ("www.example.org", "news.google.com") or u.path not in seiten:
            raise OSError("404 (Teststand): " + url)
        return seiten[u.path] + (url,)
    quellenvorschlag._holen = holen


def fence(ziel: Path, closed):
    """Keeps the app inside its throwaway folder, whatever an agent clicks: no writing outside, no reading in the closed folders, no other programs."""
    norm = lambda p: os.path.normcase(os.path.realpath(os.path.abspath(os.fsdecode(p))))
    below = lambda p, d: p == d or p.startswith(d.rstrip("\\/") + os.sep)
    home, closed = norm(ziel), [norm(c) for c in closed]
    log = os.open(str(ziel / "fence.log"), os.O_WRONLY | os.O_CREAT | os.O_APPEND)
    writes = {"os.remove": 1, "os.rename": 2, "os.rmdir": 1, "os.mkdir": 1, "os.truncate": 1, "os.link": 2, "os.symlink": 2, "os.chmod": 1, "os.utime": 1, "shutil.rmtree": 1, "shutil.move": 2}
    busy = threading.local()

    def refuse(what, p):
        os.write(log, ("%s\t%s\n" % (what, p)).encode("utf-8", "replace"))
        raise PermissionError("Teststand: %s ist gesperrt" % what)

    def hook(event, a):
        if getattr(busy, "on", False):
            return
        busy.on = True
        try:
            if event == "open" and isinstance(a[0], (str, bytes, os.PathLike)):
                p = norm(a[0])
                change = any(c in a[1] for c in "wax+") if isinstance(a[1], str) else bool((a[2] or 0) & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC))
                if change and not below(p, home) and p != norm(os.devnull) or any(below(p, c) for c in closed):
                    refuse("Schreiben" if change else "Lesen", p)
            elif event in writes:
                for x in a[:writes[event]]:
                    if isinstance(x, (str, bytes, os.PathLike)) and not below(norm(x), home):
                        refuse(event, norm(x))
            elif event in ("os.listdir", "os.scandir") and isinstance(a[0], (str, bytes, os.PathLike)) and any(below(norm(a[0]), c) for c in closed):
                refuse("Auflisten", norm(a[0]))
            elif event == "sqlite3.connect" and isinstance(a[0], (str, bytes, os.PathLike)):
                p = str(a[0])
                p = url2pathname(urlparse(p).path) if p.startswith("file:") else p
                if p and p != ":memory:" and not below(norm(p), home):
                    refuse("Datenbank", norm(p))
            elif event == "subprocess.Popen":
                line = a[1] if isinstance(a[1], str) else " ".join(map(str, a[1]))
                first = str(a[0] or (a[1] if isinstance(a[1], str) else a[1][0])).strip('"')
                if not (below(norm(first), home) or Path(first).name.lower() in ("claude", "claude.cmd") or norm(first) == norm(sys.executable) or str(ziel / "bin") in line):
                    refuse("Programm", first)
            elif event in ("os.startfile", "os.system"):
                refuse("Programm", a[0])
        finally:
            busy.on = False
    sys.addaudithook(hook)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ordner")
    ap.add_argument("--port", type=int, default=8801)
    ap.add_argument("--vorlage")
    ap.add_argument("--neu", action="store_true")
    ap.add_argument("--seen", default="")
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--fence", nargs="*", metavar="ORDNER")
    o = ap.parse_args()
    ziel = Path(o.ordner).resolve()
    if not o.keep:
        aufbauen(ziel, o.port, o.vorlage, o.neu, o.seen)
    elif not (ziel / "teststand.txt").exists():
        sys.exit("Kein Teststand: %s" % ziel)
    tot = "http://127.0.0.1:9"
    os.environ.update(BRIEFING_DATA=str(ziel / "data"), HOME=str(ziel / "home"), USERPROFILE=str(ziel / "home"), APPDATA=str(ziel / "home"), TMP=str(ziel / "tmp"), TEMP=str(ziel / "tmp"),
                      PATH=str(ziel / "bin") + os.pathsep + os.environ.get("PATH", ""),
                      HTTP_PROXY=tot, HTTPS_PROXY=tot, http_proxy=tot, https_proxy=tot, NO_PROXY="127.0.0.1,localhost", no_proxy="127.0.0.1,localhost")
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(CODE))
    os.chdir(CODE)
    diktat_attrappe(ziel)
    import quellenvorschlag
    import server
    quellen_attrappe(quellenvorschlag)
    gespraech_attrappe(server.conversation)

    def merken(art):
        def f(ziel_, *a, **k):
            with open(ziel / "geoeffnet.log", "a", encoding="utf-8") as fh:
                fh.write("%s\t%s\n" % (art, ziel_))
            return True
        return f
    server.os_open = merken("Datei")
    server.open_url = merken("Adresse")
    server.set_clipboard = merken("Zwischenablage")
    vault_of_passwords = server.secret_store._Memory()
    server.secret_store._store = lambda: vault_of_passwords          # never the password store of the computer
    server.tasks_note.QUIET = 2          # im Betrieb ruht eine Notiz 30 Sekunden, bevor neue Aufgaben daraus übernommen werden
    if o.fence is not None:
        tempfile.tempdir = str(ziel / "tmp")
        fence(ziel, o.fence)
    server.start_server()
    print("Teststand bereit: http://127.0.0.1:%d  (Ordner %s)" % (o.port, ziel), flush=True)
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    main()
