"""Beispiel-Workplace für Website-Bilder und Filme: erfundene Firmen aus der Wirtschaft.

Aufruf: python website/beispiel_wirtschaft.py <zielordner> [--daten <datenordner>] [--lang de|en]

1. erzeugt den Beispiel-Workplace aus werkzeuge/workplace_demo.py,
2. ersetzt die Beispiele aus dem öffentlichen Bereich durch erfundene Firmen und ergänzt ein Jahr erfundene Arbeit,
3. baut die Kern-Datenbank,
4. legt einen Beispiel-Kalender (System/calendar.ics, Woche von heute) und eine fertige
   Terminvorbereitung für heute an,
5. mit --daten: schreibt config.json (falls sie fehlt). Der Tageshinweis („Birken Bau KG ist still geworden“)
   ergibt sich aus den Notizen.
6. Aufruf mit --zeiten, sobald der Server läuft: setzt die Zeiten der Dateien für das Bild der Seite „Dateien“.
7. Aufruf mit --jahre: ergänzt abgeschlossene Arbeiten der Jahre 2022 bis 2025, nur für das Bild der Seite „Foresight“.

Alle Namen sind erfunden. Der Zielordner muss leer sein oder fehlen.
"""
import datetime as dt
import json
import os
import random
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent

# Reihenfolge zählt: lange Wendungen zuerst
SWAP = [
    ("kurz: Musterstadt", "kurz: Muster Logistik"), ("kurz: LK Beispiel", "kurz: BMA"), ("kurz: NDK", "kurz: MNB"),
    ("Netzwerk Digitale Kommune", "Mittelstandsnetz Beispiel"),
    ("Meeting Digitalisierung", "Meeting Digitalisierung"),
    ("Lenkungskreis", "Meeting"),
    ("Austauschnetzwerk für kommunale Digitalisierung", "Austauschnetzwerk für Digitalisierung im Mittelstand"),
    ("Stadt Musterstadt", "Muster Logistik GmbH"),
    ("Landkreis Beispiel", "Beispiel Maschinenbau AG"),
    ("Gemeinde Probe", "Probe Handel KG"),
    ("Kreisfreie Stadt, Fachbereich Digitalisierung", "Logistikunternehmen, Bereich Digitalisierung"),
    ("Landkreis mit 34 Gemeinden", "Maschinenbauer mit vier Werken"),
    ("Kleine Gemeinde, erstes gemeinsames Projekt", "Großhändler, erstes gemeinsames Projekt"),
    ("Fachbereichsleitung IT", "Leitung IT"),
    ("Stadtbaurätin", "Geschäftsführerin"),
    ("Fördermittelmanagement", "Einkauf"),
    ("Stabsstelle Strategie", "Unternehmensentwicklung"),
    ("Kreisrat", "Vorstand"),
    ("Bürgermeisterin", "Inhaberin"),
    ("Digitale Bürgerdienste", "Onlineshop-Relaunch"),
    ("digitale Bürgerdienste", "den Relaunch des Onlineshops"),
    ("Workshop Bürgerdienste", "Workshop Onlineshop"),
    ("Bürgerdienste", "Onlineshop"),
    ("Förderantrag", "Rahmenvertrag"),
    ("Förderung", "Vertrag"),
    ("Förderaufruf gesichtet. Passt zum Vorhaben des Landkreises.", "Ausschreibung gesichtet. Passt zum Vorhaben des Kunden."),
    ("über Förderprogramme", "über Branchentrends"),
    ("klärt den Eigenanteil mit der Kämmerei", "klärt das Budget mit dem Controlling"),
    ("Eigenanteil und Zeitplan", "Budget und Zeitplan"),
    ("für den Ausschuss", "für den Vorstand"),
    ("Ausschussvorlage", "Vorstandsvorlage"),
    ("bis zum Ausschuss", "bis zur Vorstandssitzung"),
    ("tagt der Ausschuss", "tagt der Vorstand"),
    ("Fachbereichen", "Abteilungen"),
    ("Fachbereiche", "Abteilungen"),
    ("Fachbereich", "Abteilung"),
    ("Smart Region Süd", "Plattform Süd"),
    ("Kreishaus", "Werk Nord"),
    ("Rathaus", "Zentrale"),
    ("region: Musterland", "region: Niedersachsen"),
    ("region: Beispielland", "region: Nordrhein-Westfalen"),
]

FIRMEN = [  # weitere erfundene Firmen für Kontakte und Landkarte: Name, Beziehung, Bundesland, Person, Funktion, letzter Kontakt vor … Tagen
    ("Ahorn Möbel GmbH", "kunde", "Bayern", "Clara Ahrens", "Einkauf", 9),
    ("Birken Bau KG", "kunde", "Bayern", "Bernd Christ", "Geschäftsführung", 74),
    ("Dorn Elektronik GmbH", "partner", "Baden-Württemberg", "Emma Dorn", "Leitung Vertrieb", 31),
    ("Eichen Verlag", "kunde", "Berlin", "Faith Eberle", "Redaktion", 16),
    ("Falken Energie AG", "kunde", "Hamburg", "Nils Falk", "Projektleitung", 95),
    ("Grünland Werke GmbH", "kunde", "Niedersachsen", "Ida Grün", "Leitung Produktion", 44),
    ("Kiesel Transport KG", "kunde", "Nordrhein-Westfalen", "Paul Kiesel", "Inhaber", 23),
    ("Linden Technik GmbH", "partner", "Niedersachsen", "Marta Linden", "Leitung IT", 130),
    ("Moor Textil GmbH", "kunde", "Schleswig-Holstein", "Ole Moor", "Geschäftsführung", 58),
    ("Quellwasser Muster GmbH", "kunde", "Hessen", "Rita Quell", "Marketing", 12),
    ("Tannen Software GmbH", "partner", "Sachsen", "Timo Tann", "Entwicklung", 37),
]

CAL = [  # (Tag ab Montag, von, bis, Titel)
    (0, "0900", "1000", "Jour fixe Team"),
    (0, "1300", "1430", "Workshop Datenplattform Muster Logistik GmbH"),
    (1, "1000", "1100", "Abstimmung Rahmenvertrag Beispiel Maschinenbau AG"),
    (1, "1500", "1600", "Telefonat Erika Musterfrau"),
    (2, "0930", "1200", "Strategie 2030 Beispiel Maschinenbau AG"),
    (3, "1100", "1200", "Probe Handel KG: Onlineshop-Relaunch"),
    (3, "1400", "1500", "Vortrag Datenkultur vorbereiten"),
    (4, "0900", "0930", "Wochenplanung"),
    (4, "1030", "1130", "Abstimmung Datenplattform Muster Logistik GmbH"),
    (4, "1230", "1315", "Mittagspause"),
    (4, "1400", "1530", "Vorbereitung Meeting"),
    (4, "1600", "1630", "Telefonat Tom Schulz Rahmenvertrag"),
    (7, "0900", "1100", "Meeting Digitalisierung"),
    (8, "1000", "1100", "Kurzgespräch Rahmenvertrag"),
    (9, "1300", "1500", "Workshop Onlineshop Probe Handel KG"),
]

PREP = {
 "de": """## Ziel
Freigabe der Datenkatalog-Struktur für die Vorstandsvorlage.

## Stand
Der Workshop hat die Datenquellen gesammelt. Anna Weber wünscht eine kurze Entscheidungsvorlage für den Vorstand. Die Liste der Abteilungen ist zu zwei Dritteln geprüft.

## Wer sitzt am Tisch
- Anna Weber, Muster Logistik GmbH, Leitung Digitalisierung
- Jan Hofmann, Muster Logistik GmbH, Leitung IT

## Gesprächspunkte
1. Struktur des Datenkatalogs freigeben
2. Zeitplan bis zur Vorstandssitzung
3. Offene Abteilungen klären

## Ich bringe ein
- Entwurf der Entscheidungsvorlage
- Protokoll des Workshops

## Ich erwarte
- Freigabe der Struktur
- Liste der Datenquellen von Jan Hofmann bis Freitag
""",
 "en": """## Ziel
Approval of the data catalogue structure for the board paper.

## Stand
The workshop collected the data sources. Anna Weber would like a short decision paper for the board. Two thirds of the departments have been checked.

## Wer sitzt am Tisch
- Anna Weber, Muster Logistik GmbH, Head of Digital
- Jan Hofmann, Muster Logistik GmbH, Head of IT

## Gesprächspunkte
1. Approve the data catalogue structure
2. Timeline up to the board meeting
3. Clarify open departments

## Ich bringe ein
- Draft decision paper
- Workshop minutes

## Ich erwarte
- Approval of the structure
- List of data sources from Jan Hofmann by Friday
""",
}


DOCS = [  # Vorlagen (eigene und vom Kunden) und frühere Dokumente, damit „Dokument erstellen“ etwas zeigt
    ("System/Vorlagen/Beratungshaus Muster Folienvorlage.potx", "Beratungshaus Muster"),
    ("System/Vorlagen/Beratungshaus Muster Konzept.dotx", "Beratungshaus Muster · Konzept"),
    ("System/Vorlagen/Beratungshaus Muster Angebot.dotx", "Beratungshaus Muster · Angebot"),
    ("Projekte/Muster Logistik GmbH/Vorlagen/Muster Logistik Folienmaster.potx", "Muster Logistik GmbH"),
    ("Projekte/Muster Logistik GmbH/Vorlagen/Muster Logistik Protokoll.dotx", "Muster Logistik GmbH · Protokoll"),
    ("Projekte/Muster Logistik GmbH/Datenplattform/Dokumente/Projektstand Datenplattform November.pptx", "Projektstand Datenplattform"),
    ("Projekte/Muster Logistik GmbH/Datenplattform/Dokumente/Protokoll Workshop Datenquellen.docx", "Protokoll Workshop Datenquellen"),
    ("Projekte/Probe Handel KG/Onlineshop-Relaunch/Dokumente/Angebot Onlineshop-Relaunch.docx", "Angebot Onlineshop-Relaunch"),
    ("Projekte/Beispiel Maschinenbau AG/Rahmenvertrag/Dokumente/Konzept Rahmenvertrag.docx", "Konzept Rahmenvertrag"),
]


def docs(root, lang="de"):
    """Schreibt gültige Office-Dateien. Projektstand und Angebotsvorlage sind gestaltet (example_documents.py), die übrigen klein (falls python-docx/python-pptx fehlen: leere Platzhalter)."""
    for rel, title in DOCS:
        p = root / rel
        if p.exists():
            continue
        p.parent.mkdir(parents=True, exist_ok=True)
        try:
            if title in ("Projektstand Datenplattform", "Beratungshaus Muster · Angebot"):
                import example_documents
                example_documents.deck(p, lang) if p.suffix == ".pptx" else example_documents.offer_template(p)
            elif p.suffix in (".pptx", ".potx"):
                from pptx import Presentation
                from pptx.util import Inches
                pr = Presentation()
                pr.slide_width, pr.slide_height = Inches(13.333), Inches(7.5)
                sl = pr.slides.add_slide(pr.slide_layouts[0])
                sl.shapes.title.text = title
                if sl.placeholders and len(sl.placeholders) > 1:
                    sl.placeholders[1].text = "Muster Logistik GmbH · Beispieldaten"
                pr.save(str(p))
            else:
                from docx import Document
                d = Document()
                d.add_heading(title, 0)
                d.add_paragraph("Beispieldokument mit erfundenen Angaben.")
                d.save(str(p))
        except ImportError:
            p.write_bytes(b"")


def firmen(root):
    """Weitere Organisationen und Personen samt kurzer Daily Note, aus der work/place den letzten Kontakt liest."""
    for org, art, land, name, funktion, tage in FIRMEN:
        (root / "Organisationen" / (org + ".md")).write_text(
            "---\ntyp: organisation\nart: %s\nkurz: %s\naliases: []\nregion: %s\n---\n# %s\n" % (art, org.split()[0], land, org), encoding="utf-8")
        (root / "Personen" / (name + ".md")).write_text(
            "---\ntyp: person\norganisation: \"[[%s]]\"\nfunktion: %s\naliases: []\nstatus: aktiv\n---\n# %s\n" % (org, funktion, name), encoding="utf-8")
        d = dt.date.today() - dt.timedelta(days=tage)
        f = root / "Tage" / str(d.year) / d.strftime("%Y-%m") / ("%s.md" % d)
        f.parent.mkdir(parents=True, exist_ok=True)
        alt = f.read_text(encoding="utf-8").rstrip("\n") if f.exists() else "---\ntyp: daily\ndatum: %s\n---\n# %s" % (d, d)
        f.write_text(alt + "\n\n## [[%s]]\n\nTelefonat mit [[%s]].\n" % (org, name), encoding="utf-8")


JAHR = {  # Projekt: Menschen, Zeiten mit Häufigkeit (Tage vor heute), Entscheidungen, Dokumente mit Datum der letzten Änderung
    "Datenplattform": (["Anna Weber", "Jan Hofmann"], [(-200, -140, .35), (-90, -1, .6)],
                       [(-185, "Pilot mit einer Abteilung"), (-80, "Offene Plattform statt Einzellösung")],
                       [("Zielbild Datenplattform.docx", -150), ("Datenkatalog.xlsx", -55), ("Projektstand Datenplattform Oktober.pptx", -41)]),
    "Rahmenvertrag": (["Tom Schulz"], [(-360, -290, .5), (-120, -75, .5)], [(-100, "Laufzeit auf zwei Jahre begrenzt")], [("Rahmenvertrag Endfassung.pdf", -85)]),
    "Strategie 2030": (["Lea Kraus", "Mehmet Arslan"], [(-330, -250, .5), (-45, -1, .25)], [(-300, "Beteiligung in drei Werkstätten")], [("Werkstattbericht.pdf", -20)]),
    "Onlineshop-Relaunch": (["Sophie Brandt"], [(-250, -170, .4), (-130, -44, .45)], [(-95, "Zuerst der Bestellweg")], [("Seitenplan.docx", -60)]),
    "Meeting Digitalisierung": (["Petra Lang", "Anna Weber"], [(-260, -240, .3), (-140, -110, .35)], [], []),
    "Vortrag Datenkultur": (["Jonas Berg"], [(-190, -170, .45), (-28, -1, .4)], [], [("Vortrag Datenkultur.pptx", -6)]),
}
THEMEN = {  # Schlagwörter der Daily Notes je Projekt, damit die Seite „Themen“ etwas zeigt
    "Datenplattform": ["datenqualität", "digitalisierung"], "Rahmenvertrag": ["einkauf"], "Strategie 2030": ["strategie", "beteiligung"],
    "Onlineshop-Relaunch": ["onlinehandel"], "Meeting Digitalisierung": ["digitalisierung"], "Vortrag Datenkultur": ["datenkultur"],
}
SATZ = ["Nächste Schritte abgestimmt", "Rückfragen geklärt", "Entwurf besprochen", "Zeitplan angepasst", "Ergebnisse zusammengefasst"]
TUN = ["Protokoll verschicken", "Entwurf prüfen", "Zahlen ergänzen", "Einladung schreiben", "Rückmeldung einholen", "Folien überarbeiten"]

URLAUB = [(-352, -346), (-142, -128)]     # Tage vor heute, in denen niemand arbeitet
MOMENTE = [  # (Tage vor heute, Projekt, Satz): erfundene Wendepunkte, damit Zeitreise, Projektweg und Spiel ihre Bilder zeigen
    (-340, "Rahmenvertrag", "Angebot für den Rahmenvertrag abgeschickt."), (-322, "Strategie 2030", "Offene Frage zum Zielbild: Wer spricht für die Werke im Süden?"),
    (-311, "Rahmenvertrag", "Kein Zuschlag für das Los Schulungen."), (-305, "Strategie 2030", "Strategietag mit 24 Personen, drei Themen sind geblieben."),
    (-292, "Rahmenvertrag", "Kooperation vereinbart zwischen Einkauf und Technik."), (-268, "Strategie 2030", "Konzept für die Beteiligung fertig."),
    (-255, "Meeting Digitalisierung", "Impulsvortrag vor rund 60 Gästen gehalten."), (-246, "Onlineshop-Relaunch", "Auftrag für den Relaunch erhalten."),
    (-228, "Onlineshop-Relaunch", "Prototyp für den Bestellweg gebaut."), (-214, "Strategie 2030", "Die zweite Werkstattreihe ist vorerst gestoppt."),
    (-198, "Datenplattform", "Auftrag für die Datenplattform erhalten."), (-192, "Datenplattform", "Budget für das erste Jahr bewilligt."),
    (-182, "Vortrag Datenkultur", "Erkenntnis: Menschen pflegen Daten, deren Nutzen sie selbst sehen."), (-176, "Datenplattform", "Grünes Licht vom Vorstand für den Pilot."),
    (-168, "Datenplattform", "Prototyp des Datenkatalogs fertig, Suche und Pflege funktionieren."), (-150, "Datenplattform", "Zielbild und Datenstrategie verabschiedet."),
    (-122, "Onlineshop-Relaunch", "Kurswechsel: Zuerst der Bestellweg, danach die Startseite."), (-112, "Meeting Digitalisierung", "Mehmet Arslan verlässt das Team Digitalisierung zum Monatsende."),
    (-104, "Rahmenvertrag", "Wir warten auf die Freigabe des Einkaufs."), (-88, "Datenplattform", "Jan Hofmann übernimmt ab Oktober die Projektleitung."),
    (-71, "Datenplattform", "Schulung mit 14 Personen durchgeführt."), (-63, "Onlineshop-Relaunch", "Der neue Bestellweg ist live geschaltet."),
    (-52, "Datenplattform", "Workshop mit 12 Personen moderiert, 42 Datenquellen gesammelt."), (-46, "Onlineshop-Relaunch", "Projekt Onlineshop-Relaunch abgeschlossen."),
    (-38, "Datenplattform", "Der Datenkatalog dient als Blaupause für die Lagerplanung."), (-30, "Datenplattform", "Go-live im Lager Nord."),
    (-22, "Vortrag Datenkultur", "Fachartikel zur Datenkultur eingereicht."), (-12, "Datenplattform", "Die Pflege des Katalogs ist in den Regelbetrieb überführt."),
]


def momente(root):
    """Trägt Urlaub und Wendepunkte in die Daily Notes ein. Fällt ein Tag auf ein Wochenende, gilt der Freitag davor."""
    heute = dt.date.today()

    def zu(d, text):
        f = root / "Tage" / str(d.year) / d.strftime("%Y-%m") / ("%s.md" % d)
        f.parent.mkdir(parents=True, exist_ok=True)
        alt = f.read_text(encoding="utf-8").rstrip("\n") if f.exists() else "---\ntyp: daily\ndatum: %s\n---\n# %s" % (d, d)
        f.write_text(alt + "\n\n" + text + "\n", encoding="utf-8")

    for a, b in URLAUB:
        for n in range(a, b + 1):
            d = heute + dt.timedelta(days=n)
            if d.weekday() < 5:
                zu(d, "## Urlaub")
    for n, projekt, satz in MOMENTE:
        d = heute + dt.timedelta(days=n)
        zu(d - dt.timedelta(days=max(0, d.weekday() - 4)), "## [[%s]]\n\n%s" % (projekt, satz))


def jahr(root):
    """Ein Jahr erfundene Arbeit (Daily Notes, Gespräche, Entscheidungen, Dokumente) für Verlaufsleiste, Zeitreise, Projektweg und Insight."""
    rnd, today = random.Random(7), dt.date.today()
    hub = {p.stem: p for p in (root / "Projekte").rglob("*.md") if p.stem == p.parent.name}
    for n in range(-364, 0):
        d = today + dt.timedelta(days=n)
        if d.weekday() > 4 or any(a <= n <= b for a, b in URLAUB):
            continue
        teile, tags = [], set()
        for name, (leute, zeiten, _, _) in JAHR.items():
            w = max([w for a, b, w in zeiten if a <= n <= b] or [0]) * (1.3 if d.weekday() == 3 else 0.7 if d.weekday() == 4 else 1)
            if rnd.random() >= w:
                continue
            tags |= set(THEMEN[name])
            wer = rnd.choice(leute)
            t = "## [[%s]]\n\n%s mit [[%s]].\n" % (name, rnd.choice(SATZ), wer)
            if rnd.random() < .35:
                t += "- [x] %s ✅ %s\n" % (rnd.choice(TUN), d + dt.timedelta(days=min(-n, rnd.randint(0, 3))))
            teile.append(t)
            if rnd.random() < .12:
                g = hub[name].parent / "Gespräche" / ("%s – %s.md" % (d, rnd.choice(["Abstimmung", "Projektrunde", "Arbeitstreffen"])))
                g.parent.mkdir(exist_ok=True)
                g.write_text("---\ntyp: gespraech\ndatum: %s\nprojekt: \"[[%s]]\"\npersonen: [\"[[%s]]\"]\n---\n# Gespräch\n\nKurz besprochen.\n" % (d, name, wer), encoding="utf-8")
        if not teile:
            continue
        f = root / "Tage" / str(d.year) / d.strftime("%Y-%m") / ("%s.md" % d)
        f.parent.mkdir(parents=True, exist_ok=True)
        alt = f.read_text(encoding="utf-8").rstrip("\n") if f.exists() else "---\ntyp: daily\ndatum: %s\n---\n# %s" % (d, d)
        if "\ntags:" not in alt.split("\n---", 1)[0]:
            alt = alt.replace("---\n", "---\ntags: [%s]\n" % ", ".join(sorted(tags)), 1)
        f.write_text(alt + "\n\n" + "\n".join(teile), encoding="utf-8")
    for name, (_, _, entschieden, dateien) in JAHR.items():
        t = hub[name].read_text(encoding="utf-8")
        zeilen = "".join("- Entschieden %s: %s\n" % ((today + dt.timedelta(days=n)).strftime("%d.%m.%Y"), x) for n, x in entschieden)
        t = t.replace("## Logbuch\n\n", "## Logbuch\n\n" + zeilen, 1) if "## Logbuch\n\n" in t else t.rstrip("\n") + "\n\n## Logbuch\n\n" + zeilen
        if zeilen:
            hub[name].write_text(t, encoding="utf-8")
        for datei, n in dateien:
            f = hub[name].parent / "Dokumente" / datei
            f.parent.mkdir(exist_ok=True)
            f.write_bytes(b"")
            z = time.time() + n * 86400
            os.utime(f, (z, z))


def stilles_projekt(root):
    """Laufendes Projekt ohne Gespräch seit zehn Wochen: daraus entsteht der Tageshinweis auf der Heute-Seite."""
    d = root / "Projekte" / "Birken Bau KG" / "Lagerplanung"
    d.mkdir(parents=True, exist_ok=True)
    (d / "Lagerplanung.md").write_text("""---
typ: projekt
kunde: "[[Birken Bau KG]]"
phase: Beauftragt
beteiligte: ["[[Bernd Christ]]"]
---
# Lagerplanung

## Pinnwand

- Ziel: Lagerwege um ein Drittel verkürzen

## Aufgaben

- [ ] Grundriss mit Bernd Christ abgleichen

## Logbuch
""", encoding="utf-8")


BEITRAEGE = {
 "de": [("Datenkatalog: Warum die Struktur vor der Technik kommt", "Workshop Datenkatalog", "Datenplattform", "Kurzer Fachbeitrag", "Eigene Erfahrung aus zwei Wochen, ohne Kundennamen",
         "Ein Datenkatalog beginnt mit einer Frage: Wer braucht welche Zahl, und wofür?\n\nDrei Punkte haben sich in Workshops bewährt:\n1. Erst die zehn wichtigsten Datenquellen, dann der Rest.\n2. Je Quelle eine Person, die Auskunft gibt.\n3. Begriffe in einem Satz erklären.\n\nWie habt ihr angefangen?"),
        ("Drei Fragen vor jedem Meeting", "Wochenabschluss", "Arbeitsorganisation", "Liste", "Passt zu zwei früheren Beiträgen mit vielen Reaktionen",
         "Vor jedem Meeting helfen drei Fragen:\n\n1. Was soll danach entschieden sein?\n2. Wer wartet noch auf etwas von mir?\n3. Was haben wir beim letzten Mal vereinbart?")],
 "en": [("Data catalogue: why structure comes before technology", "Data catalogue workshop", "Data platform", "Short expert post", "Your own experience from the last two weeks, without client names",
         "A data catalogue starts with one question: who needs which figure, and what for?\n\nThree points have proved useful in workshops:\n1. Start with the ten most important data sources.\n2. Name one contact person per source.\n3. Explain each term in one sentence.\n\nHow did you get started?"),
        ("Three questions before every meeting", "Week wrap-up", "Organising work", "List", "Fits two earlier posts with many reactions",
         "Three questions help before every meeting:\n\n1. What should be decided afterwards?\n2. Who is still waiting for something from me?\n3. What did we agree last time?")],
}


def beitraege(root, lang):
    """Zwei Beitrags-Ideen, wie die KI sie montags vorschlägt."""
    d = root / "System" / "Social Media" / "Texte"
    d.mkdir(parents=True, exist_ok=True)
    txt = "Stand: %s\n" % dt.date.today().isoformat()
    for i, (t, anlass, thema, form, warum, text) in enumerate(BEITRAEGE[lang]):
        txt += "\n## %s\n- id: b%d\n- status: offen\n- anlass: %s\n- thema: %s\n- format: %s\n- warum: %s\n\n%s\n" % (t, i + 1, anlass, thema, form, warum, text)
    (d / "Workplace Beiträge.md").write_text(txt, encoding="utf-8")


TALK = {  # aufgenommenes Gespräch: Titel, eigene Notiz, Zusammenfassung, Beiträge (Sekunde, wer, Text)
    "de": ("Abstimmung Pilotstart", "Raum für den Auftakt klären", "### Ergebnis\n\nDer Pilot startet im Januar mit drei Abteilungen. Der Vorstand bekommt vorher eine Vorlage mit Budget und Zeitplan.\n\n- Das Datenmodell ist abgestimmt\n- Offen ist, wer die Schulung übernimmt", (
        (4, "Alex Beispiel", "Guten Morgen zusammen. Heute klären wir den Start des Piloten."), (13, "Anna Weber", "Wir beginnen im Januar mit drei Abteilungen. Das Datenmodell ist abgestimmt."),
        (27, "Jan Hofmann", "Für den Vorstand brauche ich bis Freitag eine Vorlage mit Budget und Zeitplan."), (39, "Alex Beispiel", "Die schreibe ich. Den Auftakt würde ich auf den 14. Januar legen."), (51, "Clara Ahrens", "Passt mir. Wer übernimmt die Schulung?"), (58, "Anna Weber", "Das ist noch offen, ich frage im Team nach."))),
    "en": ("Pilot start", "Find a room for the kick-off", "### Result\n\nThe pilot starts in January with three departments. Before that the board receives a paper with budget and schedule.\n\n- The data model is agreed\n- Open: who runs the training", (
        (4, "Alex Beispiel", "Good morning everybody. Today we settle the start of the pilot."), (13, "Anna Weber", "We begin in January with three departments. The data model is agreed."),
        (27, "Jan Hofmann", "For the board I need a paper with budget and schedule by Friday."), (39, "Alex Beispiel", "I will write it. I would put the kick-off on 14 January."), (51, "Clara Ahrens", "Fine with me. Who runs the training?"), (58, "Anna Weber", "Still open, I will ask in my team.")))}


def talk(root, lang):
    """Ein aufgenommenes Gespräch im Projekt „Datenplattform“. Die Vorschläge daneben ergänzt bilder_aufnehmen.js nur in der Seite."""
    hub = next(p for p in (root / "Projekte").rglob("Datenplattform.md") if p.parent.name == "Datenplattform")
    day, (title, own, summary, turns) = dt.date.today().isoformat(), TALK[lang]
    d = hub.parent / "Gespräche"
    d.mkdir(exist_ok=True)
    text = "\n\n".join("**%s** (%d:%02d): %s" % (who, s // 60, s % 60, t) for s, who, t in turns)
    (d / ("%s – %s.md" % (day, title))).write_text(
        "---\ntyp: gespraech\ndatum: %s\ndate: %s\nkontakte: [\"[[Anna Weber]]\", \"[[Jan Hofmann]]\", \"[[Clara Ahrens]]\"]\naufnahme: g-%s-090000\nzustimmung: %s 09:01\n---\n\n# %s\n\n## Zusammenfassung\n\n%s\n\n## Notizen\n\n%s\n\n## Transkript\n\n%s\n"
        % (day, day, day.replace("-", ""), day, title, summary, own, text), encoding="utf-8")


EARLIER = [  # (Datum, Schlagwort, Ordner): erfundene abgeschlossene Arbeiten früherer Jahre
    ("2022-03-15", "einkauf", "Lieferantenvergleich"), ("2022-09-20", "einkauf", "Bestellwege"), ("2023-04-18", "einkauf", "Rahmenliste Büromaterial"),
    ("2023-02-14", "digitalisierung", "Digitale Poststelle"), ("2024-05-07", "digitalisierung", "Papierloses Lager"), ("2024-10-09", "digitalisierung", "Schichtplan am Bildschirm"),
    ("2025-03-11", "digitalisierung", "Mobile Kommissionierung"), ("2024-02-20", "beteiligung", "Werkstattgespräche"), ("2025-06-17", "beteiligung", "Ideenrunde Werk Süd"),
    ("2024-11-12", "datenqualität", "Artikelstamm"), ("2025-09-16", "datenqualität", "Dublettenprüfung"), ("2025-11-04", "datenqualität", "Kennzahlen Lager"),
]


def earlier_years(root):
    """Abgeschlossene Arbeiten früherer Jahre, nur für das Bild der Seite „Foresight“. Sie zeigt den Verlauf über Jahre."""
    for date, tag, name in EARLIER:
        f = root / "Archiv" / name / ("%s – Abschluss.md" % date)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("---\ndatum: %s\ntags: [%s]\n---\n# %s\n\nAbgeschlossen.\n" % (date, tag, name), encoding="utf-8")


def history(root):
    """Zeiten der Dateien und Zeilen im Protokoll für die Seite „Dateien“: Das meiste liegt Wochen zurück, wenige Dateien sind von heute und gestern."""
    for i, f in enumerate(sorted(f for f in root.rglob("*") if f.is_file() and f.suffix not in (".db", ".ics") and not f.name.startswith("kern.db"))):
        t = time.time() - (4 + i * 7 % 60) * 86400 - i * 977 % 30000
        os.utime(f, (t, t))
    at = lambda days, clock: dt.datetime.combine(dt.date.today() - dt.timedelta(days=days), dt.time(*clock))
    data, shop = "Projekte/Muster Logistik GmbH/Datenplattform/", "Projekte/Probe Handel KG/Onlineshop-Relaunch/Dokumente/"
    deck, offer = data + "Dokumente/Projektstand Datenplattform November.pptx", shop + "Angebot Onlineshop-Relaunch.docx"
    talks = sorted((root / data / "Gespräche").glob(dt.date.today().isoformat() + " – *.md"))
    lines = [(at(9, (14, 10)), "Dokument fertig: " + deck), (at(0, (10, 5)), "KI-Änderung fertig: %s (Folie 3 gekürzt)" % deck), (at(1, (16, 40)), "Dokument fertig: " + offer)]
    for rel, when in ((deck, lines[1][0]), (offer, lines[2][0]), *((f.relative_to(root).as_posix(), at(0, (9, 40))) for f in talks),
                      (data + "Dokumente/Datenkatalog.xlsx", at(0, (9, 25))), (data + "Dokumente/Protokoll Workshop Datenquellen.docx", at(1, (17, 30))),
                      ("Projekte/Beispiel Maschinenbau AG/Rahmenvertrag/Dokumente/Konzept Rahmenvertrag.docx", at(1, (11, 15))),
                      ("Projekte/Beratungshaus Muster/Vortrag Datenkultur/Dokumente/Vortrag Datenkultur.pptx", at(1, (9, 5)))):
        if (root / rel).is_file():
            os.utime(root / rel, (when.timestamp(),) * 2)
    log = root / "System" / "Briefings" / "Protokoll Routinen.md"
    log.parent.mkdir(parents=True, exist_ok=True)
    if log.is_file() and "Dokument fertig: " + deck in log.read_text(encoding="utf-8"):
        return
    with log.open("a", encoding="utf-8") as out:
        out.write("".join("- %s · %s\n" % (when.strftime("%Y-%m-%d %H:%M"), text) for when, text in sorted(lines)))


def swap(s):
    for a, b in SWAP:
        s = s.replace(a, b)
    return s


def main():
    args = sys.argv[1:]
    opt = lambda k, d=None: args[args.index(k) + 1] if k in args else d
    pos = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] not in ("--daten", "--lang"))]
    if len(pos) != 1:
        sys.exit(__doc__)
    root, lang, data = Path(pos[0]), opt("--lang", "de"), opt("--daten")
    if "--jahre" in args:
        return earlier_years(root)
    if "--zeiten" in args:       # nach dem Start des Servers: Er schreibt die Notizen einmal, danach gelten wieder die Zeiten des Beispiels
        return history(root)
    if not (root / "System" / "kern.db").exists():
        subprocess.run([sys.executable, str(REPO / "werkzeuge" / "workplace_demo.py"), str(root), "--ohne-datenbank"], check=True)
        for p in sorted(root.rglob("*"), key=lambda p: -len(p.parts)):   # tiefste zuerst, damit Umbenennen klappt
            if p.is_file() and p.suffix in (".md", ".txt"):
                p.write_text(swap(p.read_text(encoding="utf-8")), encoding="utf-8")
            if swap(p.name) != p.name:
                p.rename(p.with_name(swap(p.name)))
        firmen(root)
        jahr(root)
        momente(root)
        stilles_projekt(root)
        sys.path.insert(0, str(REPO))
        import cockpit
        import kern
        with kern.Kern(root, quelle="beispiel", create=True) as k:
            k.import_files(cockpit.frontmatter, apply=True)
            k.mirror(trash=lambda rel, label: None)
            k.write_project_heads(cockpit.frontmatter)
    docs(root, lang)
    talk(root, lang)
    beitraege(root, lang)
    today = dt.date.today()
    mon = today - dt.timedelta(days=today.weekday())
    ev = []
    for i, (n, a, b, t) in enumerate(CAL):
        d = (mon + dt.timedelta(days=n)).strftime("%Y%m%d")
        ev.append(f"BEGIN:VEVENT\nUID:demo-{i}@example.org\nDTSTART:{d}T{a}00\nDTEND:{d}T{b}00\nSUMMARY:{t}\nEND:VEVENT")
    (root / "System").mkdir(exist_ok=True)
    (root / "System" / "calendar.ics").write_text("BEGIN:VCALENDAR\nVERSION:2.0\nPRODID:-//Beispiel//DE\n" + "\n".join(ev) + "\nEND:VCALENDAR\n", encoding="utf-8")
    # Terminvorbereitung für das Gespräch heute 10:30 (nur sinnvoll, wenn heute ein Freitag ist wie im Kalender)
    body = PREP[lang]
    fr = mon + dt.timedelta(days=4)
    bd = root / "System" / "Briefings" / fr.strftime("%Y-%m")
    bd.mkdir(parents=True, exist_ok=True)
    for f in bd.glob("* – Vorbereitung Weber.md"):
        f.unlink()
    (bd / f"{fr.isoformat()} – Vorbereitung Weber.md").write_text(f"""---
typ: terminvorbereitung
termin: {fr.isoformat()}T10:30
date: {fr.isoformat()}
projekt: "Datenplattform"
kontakte: [Anna Weber, Jan Hofmann]
---
# Vorbereitung Abstimmung Datenplattform

{body}""", encoding="utf-8")
    history(root)
    if data:
        dd = Path(data)
        dd.mkdir(parents=True, exist_ok=True)
        cf = dd / "config.json"
        cfg = json.loads(cf.read_text(encoding="utf-8")) if cf.exists() else {
            "vault_path": str(root), "vault_name": "Beispiel", "port": 8799, "self_names": ["Alex Beispiel"],
            "app": {"user_name": "Alex Beispiel", "theme": "klassisch", "setup_done": True, "logo_anim": True, "stamm_web": False, "landmarks_auto": False}}
        cfg["app"]["user_role"] = "Beratung für den Mittelstand" if lang == "de" else "Consulting for mid-sized companies"
        cfg["app"]["company"] = "Beratungshaus Muster GmbH"
        cfg["app"]["lang"] = lang
        cfg["app"]["avatar"] = "a7"     # gezeichneter Avatar (Pferdeschwanz) statt Initialen
        cfg["app"]["leser"] = []       # mitgelieferte Leserrollen neuer Installationen
        cf.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Beispiel-Workplace (Wirtschaft):", root)


if __name__ == "__main__":
    main()
