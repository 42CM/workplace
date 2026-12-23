"""Baut einen Beispiel-Workplace in der neuen Datenstruktur (ab 2.0) mit erfundenen Namen.

Aufruf: python workplace_demo.py <zielordner> [--ohne-datenbank]

Der Datensatz enthält absichtlich ein paar Unstimmigkeiten (Name ohne Verweis, Person ohne Organisation,
Verweis ins Leere, doppelte Person mit anderer Schreibweise), damit die Datenprüfung etwas zu zeigen hat.
Der Zielordner muss leer sein oder fehlen; vorhandene Dateien werden nie überschrieben.
"""
import datetime as dt
import sys
from pathlib import Path

args = [a for a in sys.argv[1:] if not a.startswith("--")]
if len(args) != 1:
    sys.exit(__doc__)
root = Path(args[0])
if root.exists() and any(root.iterdir()):
    sys.exit("Der Zielordner ist nicht leer: %s" % root)
today = dt.date.today()
D = lambda n: (today + dt.timedelta(days=n)).isoformat()


def w(rel, txt):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists():
        raise SystemExit("Datei existiert schon: %s" % p)
    p.write_text(txt.strip() + "\n", encoding="utf-8")


def day_path(n):
    d = today + dt.timedelta(days=n)
    return "Tage/%d/%s/%s.md" % (d.year, d.strftime("%Y-%m"), d.isoformat())


# ------------------------------------------------------------------ Regeln und System
w("CLAUDE.md", """
# Regeln für Claude in diesem Workplace

Dieser Ordner ist die Datenbasis der App Workplace. Lies diese Datei vor jeder Arbeit ganz.

0. Kern = Datenbank. Organisationen, Personen, Projekte (Kunde, Phase, Beteiligte) und Termine stehen in `System/kern.db`.
   Die Dateien in `Organisationen/`, `Personen/`, `Termine/` und der Kopf der Projektnotizen sind nur ein Spiegel zum Lesen
   (`quelle: datenbank`). Ändere sie nie direkt. Änderungen am Kern nur über die App oder die Kommandozeile; die genauen
   Befehle mit den Pfaden dieses Rechners stehen in `System/Claude-Zugang.md` (schreibt die App). Die Kommandozeile prüft
   jede Änderung (eindeutige Namen, gültige Verweise) und lehnt sonst ab. Text unter dem Kopf einer Spiegel-Datei darfst du
   ergänzen, die App übernimmt ihn.
1. Eine Datei je Ding. Organisationen in `Organisationen/`, Personen in `Personen/`, Projekte in
   `Projekte/<Organisation>/<Projekt>/<Projekt>.md`, Termine in `Termine/<Jahr>/`, Daily Notes in `Tage/<Jahr>/<Jahr-Monat>/`.
2. Jede Datei hat im Frontmatter `typ:` (organisation, person, projekt, termin, notiz, gespraech, daily).
3. Beziehungen nur als Verweis `[[Name]]` und nur in eine Richtung: Person → Organisation, Projekt → Kunde und Beteiligte,
   Termin/Notiz → Projekt und Personen. Die Gegenrichtung rechnet die App aus. Schreib sie nirgends hin.
4. Personen im Text immer als `[[Vorname Nachname]]`. Gibt es die Person noch nicht, lege sie nicht an, sondern schreib sie
   in `Inbox/Klären.md` mit Quelle.
5. Daily Notes: Jeder Abschnitt beginnt mit dem Projekt oder der Organisation als Verweis: `## [[Projekt]]`.
6. Aufgaben `- [ ] Text 📅 JJJJ-MM-TT`. Zusagen `- [ ] Text #zusage an [[Person]]` (ich gebe) oder `von [[Person]]` (ich bekomme).
   Entscheidungen im Logbuch der Projektdatei: `- Entschieden TT.MM.: Text`.
7. Nichts löschen. Änderungen an bestehenden Dateien nur nach Rückfrage.
""")
w("Inbox/Brain Dump.md", """
---
typ: inbox
---
# Brain Dump

Schnell festgehaltene Gedanken. Die App sortiert sie mit dir in der Inbox.
""")
w("Inbox/Klären.md", """
---
typ: klaeren
---
# Klären

Namen und Hinweise, die noch niemandem zugeordnet sind. Die App zeigt sie in der Inbox.
""")
w("System/Vorlagen/Person.md", """
---
typ: person
organisation: ""
funktion: ""
aliases: []
status: aktiv
---
""")

# ------------------------------------------------------------------ Organisationen
ORGS = [
    ("Stadt Musterstadt", "kunde", "Musterstadt", "Musterland", "Kreisfreie Stadt, Fachbereich Digitalisierung"),
    ("Landkreis Beispiel", "kunde", "LK Beispiel", "Musterland", "Landkreis mit 34 Gemeinden"),
    ("Gemeinde Probe", "kunde", "Probe", "Beispielland", "Kleine Gemeinde, erstes gemeinsames Projekt"),
    ("Netzwerk Digitale Kommune", "partner", "NDK", "", "Austauschnetzwerk für kommunale Digitalisierung"),
    ("Beratungshaus Muster", "intern", "BHM", "", "Eigene Firma"),
]
for name, art, kurz, region, text in ORGS:
    w("Organisationen/%s.md" % name, f"""
---
typ: organisation
art: {art}
kurz: {kurz}
aliases: []
region: {region}
---
# {name}

{text}
""")

# ------------------------------------------------------------------ Personen
PEOPLE = [
    ("Anna Weber", "Stadt Musterstadt", "Leitung Digitalisierung", []),
    ("Jan Hofmann", "Stadt Musterstadt", "Fachbereichsleitung IT", ["J. Hofmann"]),
    ("Petra Lang", "Stadt Musterstadt", "Stadtbaurätin", []),
    ("Tom Schulz", "Landkreis Beispiel", "Fördermittelmanagement", []),
    ("Lea Kraus", "Landkreis Beispiel", "Stabsstelle Strategie", []),
    ("Mehmet Arslan", "Landkreis Beispiel", "Kreisrat", []),
    ("Sophie Brandt", "Gemeinde Probe", "Bürgermeisterin", []),
    ("Jonas Berg", "Netzwerk Digitale Kommune", "Geschäftsführung", []),
    ("Alex Beispiel", "Beratungshaus Muster", "Berater", []),
    ("Erika Musterfrau", "Beratungshaus Muster", "Beraterin", []),
]
for name, org, fn, alias in PEOPLE:
    al = "[" + ", ".join(alias) + "]"
    w("Personen/%s.md" % name, f"""
---
typ: person
organisation: "[[{org}]]"
funktion: {fn}
aliases: {al}
status: aktiv
---
# {name}
""")
# Absichtliche Unstimmigkeiten für die Datenprüfung
w("Personen/Karl Ohneort.md", """
---
typ: person
organisation: ""
funktion: Externer Gutachter
aliases: []
status: aktiv
---
# Karl Ohneort

Organisation noch offen.
""")
w("Personen/Anna Webers.md", """
---
typ: person
organisation: "[[Stadt Musterstadt]]"
funktion: ""
aliases: []
status: aktiv
---
# Anna Webers

Vermutlich doppelt angelegt (Tippfehler).
""")

# ------------------------------------------------------------------ Projekte
PROJ = [
    ("Stadt Musterstadt", "Datenplattform", "Beauftragt", ["Anna Weber", "Jan Hofmann"], ["Datenplattform", "Datenkatalog"],
     "Plattform bis März im Betrieb", "Daten nutzen statt sammeln",
     [f"- [ ] Entscheidungsvorlage für den Ausschuss abstimmen 📅 {D(3)}", f"- [ ] Datenkatalog mit Fachbereichen prüfen ⏳ {D(4)}",
      f"- [ ] Protokoll Workshop senden #zusage an [[Anna Weber]] 📅 {D(1)}", f"- [ ] Liste der Datenquellen #zusage von [[Jan Hofmann]] 📅 {D(-2)}"],
     [f"- Entschieden {(today - dt.timedelta(days=12)).strftime('%d.%m.')}: Pilot mit drei Fachbereichen statt mit allen"]),
    ("Stadt Musterstadt", "Lenkungskreis Digitalisierung", "Beauftragt", ["Anna Weber", "Petra Lang"], ["Lenkungskreis"],
     "Entscheidungen schneller treffen", "", [f"- [ ] Tagesordnung vorbereiten 📅 {D(6)}"], []),
    ("Landkreis Beispiel", "Förderantrag", "Angebot", ["Tom Schulz"], ["Förderantrag", "Förderung"],
     "Antrag fristgerecht eingereicht", "Klein anfangen, schnell zeigen",
     [f"- [ ] Zahlen von [[Tom Schulz]] einarbeiten ⏳ {D(0)}", f"- [ ] Finanzplan #zusage von [[Tom Schulz]] 📅 {D(2)}"], []),
    ("Landkreis Beispiel", "Strategie 2030", "Gespräch", ["Lea Kraus", "Mehmet Arslan", "Frieda Fehlt"], ["Strategie", "Workshop"],
     "", "", [f"- [ ] Moderationskarten drucken ⏳ {D(1)}"], []),
    ("Gemeinde Probe", "Digitale Bürgerdienste", "Idee", ["Sophie Brandt"], ["Probe", "Bürgerdienste"], "", "", [], []),
    ("Beratungshaus Muster", "Vortrag Datenkultur", "Idee", [], ["Vortrag"], "", "", [f"- [ ] Gliederung skizzieren 📅 {D(10)}"], []),
]
for org, name, phase, bet, erk, ziel, kern, tasks, logs in PROJ:
    d = "Projekte/%s/%s" % (org, name)
    bl = "[" + ", ".join('"[[%s]]"' % b for b in bet) + "]"
    el = "[" + ", ".join(erk) + "]"
    pin = "\n".join(x for x in (f"- Ziel: {ziel}" if ziel else "", f"- Kernbotschaft: {kern}" if kern else "") if x)
    w(f"{d}/{name}.md", f"""
---
typ: projekt
kunde: "[[{org}]]"
phase: {phase}
beteiligte: {bl}
termin_erkennung: {el}
---
# {name}

## Pinnwand

{pin}

## Was ist das?

Beispielprojekt für {org}.

## Aufgaben

{chr(10).join(tasks)}

## Logbuch

{chr(10).join(logs)}
""")
    for sub in ("Gespräche", "Dokumente", "Artefakte"):
        (root / d / sub).mkdir(parents=True, exist_ok=True)

w("Projekte/Stadt Musterstadt/Datenplattform/Gespräche/%s – Workshop Datenquellen.md" % D(-12), f"""
---
typ: gespraech
datum: {D(-12)}
projekt: "[[Datenplattform]]"
personen: ["[[Anna Weber]]", "[[Jan Hofmann]]"]
---
# Workshop Datenquellen

- Drei Fachbereiche starten als Pilot.
- [[Jan Hofmann]] liefert die Liste der Datenquellen.
""")
w("Projekte/Landkreis Beispiel/Förderantrag/Gespräche/%s – Abstimmung Zeitplan.md" % D(-5), f"""
---
typ: gespraech
datum: {D(-5)}
projekt: "[[Förderantrag]]"
personen: ["[[Tom Schulz]]"]
---
# Abstimmung Zeitplan

Zeitplan steht. Abgabe in drei Wochen. Tom Schulz klärt den Eigenanteil mit der Kämmerei.
""")
w("Projekte/Stadt Musterstadt/Datenplattform/Dokumente/Beispiel-Entwurf.txt", "Platzhalter für ein Dokument.")

# ------------------------------------------------------------------ Termine
TERM = [
    (1, "1000", "Kurzgespräch Förderantrag", "Förderantrag", ["Tom Schulz"], "Vorbereitung: Eigenanteil und Zeitplan klären."),
    (3, "0900", "Lenkungskreis Digitalisierung", "Lenkungskreis Digitalisierung", ["Anna Weber", "Petra Lang"], ""),
    (-12, "1300", "Workshop Datenquellen", "Datenplattform", ["Anna Weber", "Jan Hofmann"], "Ergebnis siehe Gesprächsnotiz."),
]
for n, hm, title, proj, pers, text in TERM:
    d = today + dt.timedelta(days=n)
    pl = "[" + ", ".join('"[[%s]]"' % p for p in pers) + "]"
    w(f"Termine/{d.year}/{d.isoformat()} {hm} {title}.md", f"""
---
typ: termin
datum: {d.isoformat()}T{hm[:2]}:{hm[2:]}
kalender_id: beispiel-{d.isoformat()}-{hm}
projekt: "[[{proj}]]"
teilnehmende: {pl}
---
# {title}

{text}
""")

# ------------------------------------------------------------------ Daily Notes (gut 3 Monate, nicht jeden Tag)
DAILY = [
    (-1, [("Datenplattform", "Abstimmung mit [[Anna Weber]]. Sie wünscht eine kurze Entscheidungsvorlage für den Ausschuss.",
           [f"- [ ] Entscheidungsvorlage skizzieren 📅 {D(3)}"]),
          ("Förderantrag", "[[Tom Schulz]] schickt die Zahlen bis Freitag.", [])]),
    (-3, [("Strategie 2030", "Workshop-Ablauf mit [[Lea Kraus]] abgestimmt. Mehmet Arslan kommt dazu.", [])]),
    (-5, [("Förderantrag", "Telefonat mit [[Tom Schulz]] zum Zeitplan.", [])]),
    (-8, [("Netzwerk Digitale Kommune", "Austausch mit [[Jonas Berg]] über Förderprogramme.", [])]),
    (-12, [("Datenplattform", "Workshop Datenquellen. Pilot mit drei Fachbereichen entschieden.", [])]),
    (-15, [("Gemeinde Probe", "Erstes Gespräch mit [[Sophie Brandt]] über digitale Bürgerdienste.", [])]),
    (-19, [("Lenkungskreis Digitalisierung", "[[Petra Lang]] bittet um eine Übersicht der laufenden Vorhaben.", [])]),
    (-26, [("Datenplattform", "Angebot angenommen. Start im neuen Monat.", [])]),
    (-33, [("Strategie 2030", "Vorgespräch mit [[Lea Kraus]]. Thema Zielbild und Beteiligung.", [])]),
    (-41, [("Förderantrag", "Förderaufruf gesichtet. Passt zum Vorhaben des Landkreises.", [])]),
    (-55, [("Netzwerk Digitale Kommune", "Netzwerktreffen, Vortrag von [[Jonas Berg]].", [])]),
    (-70, [("Datenplattform", "Erstgespräch mit [[Anna Weber]] und [[Jan Hofmann]].", [])]),
    (-84, [("Vortrag Datenkultur", "Idee für einen Vortrag notiert.", [])]),
    (-2, [("", "Allgemeine Notiz ohne Projektbezug: Büro aufgeräumt.", [])]),
]
for n, secs in DAILY:
    body = []
    for head, text, tasks in secs:
        body.append(("## [[%s]]" % head) if head else "## Notizen")
        body.append("")
        body.append(text)
        body += tasks
        body.append("")
    w(day_path(n), f"""
---
typ: daily
datum: {D(n)}
---
# {D(n)}

{chr(10).join(body)}
""")

# Verweis ins Leere (Projekt gibt es nicht)
w(day_path(-9), f"""
---
typ: daily
datum: {D(-9)}
---
# {D(-9)}

## [[Smart Region Süd]]

Idee aus dem Netzwerk, noch kein Projekt.
""")

# ------------------------------------------------------------------ Kern-Datenbank aus den Dateien aufbauen
if "--ohne-datenbank" not in sys.argv:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    import cockpit
    import kern
    with kern.Kern(root, quelle="beispiel", create=True) as k:
        rep = k.import_files(cockpit.frontmatter, apply=True)
        k.mirror(trash=lambda rel, label: None)   # frisch erzeugte Dateien: einfach durch die Spiegel-Fassung ersetzen
        k.write_project_heads(cockpit.frontmatter)
    print("Datenbank:", ", ".join("%d %s" % (n, t) for t, n in rep["angelegt"].items()),
          "| Hinweise:", "; ".join(x["text"] for x in rep["hinweise"]) or "keine")

print("Beispiel-Workplace angelegt:", root)
