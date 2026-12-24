"""Beispiel für den ersten Start: ein kleiner Notizordner mit erfundenen Firmen, auf Deutsch oder Englisch.

Damit sehen neue Nutzer, was work/place kann, bevor eigene Notizen da sind. Die Seiten führen im Rundgang
(web/cockpit.html, „Rundgang“) durch genau diese Inhalte: ein Termin mit fertiger Vorbereitung, Aufgaben und Zusagen,
eine Notiz in der Inbox, ein Projekt mit Verlauf und ein Kunde, bei dem es still geworden ist.

Alle Daten zählen ab heute, damit das Beispiel immer frisch wirkt. Geschrieben wird nur in einen neuen oder leeren
Ordner. Ordnernamen, Überschriften und Schlüsselwörter, die work/place liest (Projekte, Aufgaben, #zusage), sind in
beiden Sprachen gleich.
"""
import datetime as dt
import json
from pathlib import Path

import cockpit as c

NAME = "Workplace Beispiel"
MARKE = "beispiel.json"           # liegt in System/, daran erkennt work/place den Beispielordner
FRISCH = 7                        # so viele Tage gilt ein vorhandenes Beispiel noch als aktuell

FIRMEN = [  # Name, Beziehung, Kürzel, Beschreibung
    ("Muster Logistik GmbH", "kunde", "Muster Logistik", ("Logistikunternehmen mit drei Lagern", "Logistics company with three warehouses")),
    ("Beispiel Maschinenbau AG", "kunde", "BMA", ("Maschinenbauer mit vier Werken", "Machine builder with four plants")),
    ("Birken Bau KG", "kunde", "Birken Bau", ("Bauunternehmen, Familienbetrieb", "Construction company, family business")),
    ("Beratungshaus Muster", "intern", "BHM", ("Die eigene Firma in diesem Beispiel", "Your own company in this example")),
]
LEUTE = [  # Name, Firma, Funktion
    ("Anna Weber", "Muster Logistik GmbH", ("Leitung Digitalisierung", "Head of Digital")),
    ("Jan Hofmann", "Muster Logistik GmbH", ("Leitung IT", "Head of IT")),
    ("Petra Lang", "Muster Logistik GmbH", ("Geschäftsführung", "Managing Director")),
    ("Tom Schulz", "Beispiel Maschinenbau AG", ("Einkauf", "Purchasing")),
    ("Lea Kraus", "Beispiel Maschinenbau AG", ("Unternehmensentwicklung", "Corporate Development")),
    ("Bernd Christ", "Birken Bau KG", ("Geschäftsführung", "Managing Director")),
    ("Erika Musterfrau", "Beratungshaus Muster", ("Beratung", "Consultant")),
]


def ordner(basis: Path):
    """Ordner für das Beispiel: ein vorhandenes, noch frisches Beispiel oder der nächste freie Name."""
    for n in range(1, 100):
        p = Path(basis) / (NAME if n == 1 else "%s %d" % (NAME, n))
        if not p.exists() or (p.is_dir() and not any(p.iterdir())):
            return p
        m = lesen(p)
        if m and 0 <= (dt.date.today() - dt.date.fromisoformat(m["angelegt"])).days < FRISCH:
            return p
    raise c.Conflict("Es gibt schon zu viele Beispielordner. Bitte einen alten Beispielordner umbenennen.")


def lesen(v):
    """Angaben des Beispielordners oder None, wenn es keiner ist."""
    try:
        m = json.loads((Path(v) / "System" / MARKE).read_text(encoding="utf-8"))
        dt.date.fromisoformat(m["angelegt"])
        return m
    except (OSError, ValueError, KeyError, TypeError):
        return None


def termin_zeit(jetzt: dt.datetime):
    """Der Termin mit Vorbereitung: zur nächsten vollen Stunde, früh um zehn, spät am Abend am nächsten Arbeitstag um zehn."""
    if jetzt.hour < 8:
        return jetzt.replace(hour=10, minute=0, second=0, microsecond=0)
    if jetzt.hour < 21:
        return jetzt.replace(minute=0, second=0, microsecond=0) + dt.timedelta(hours=1)
    tage = next(n for n in range(1, 4) if (jetzt + dt.timedelta(days=n)).weekday() < 5)
    return jetzt.replace(hour=10, minute=0, second=0, microsecond=0) + dt.timedelta(days=tage)


def anlegen(ziel, lang="de", jetzt=None):
    """Schreibt das Beispiel und baut die Datenbank dazu. Vorhandene Dateien werden nie überschrieben."""
    root, jetzt = Path(ziel), jetzt or dt.datetime.now()
    if root.exists() and any(root.iterdir()):
        raise c.Conflict("Der Ordner ist nicht leer: %s" % root)
    en = lang == "en"
    L = lambda paar: paar[1] if en else paar[0]
    T = lambda de, eng: eng if en else de
    heute = jetzt.date()
    D = lambda n: (heute + dt.timedelta(days=n)).isoformat()
    kurz = lambda n: (heute + dt.timedelta(days=n)).strftime("%d.%m.")

    def w(rel, txt):
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "x", encoding="utf-8", newline="\n") as f:
            f.write(txt.strip() + "\n")

    # ---- Projekte: Namen je Sprache
    plattform, vertrag = T("Datenplattform", "Data platform"), T("Rahmenvertrag", "Framework contract")
    strategie, lager = T("Strategie 2030", "Strategy 2030"), T("Lagerplanung", "Warehouse planning")

    w("CLAUDE.md", T("""
# Regeln für die KI in diesem Beispiel

Dieser Ordner ist ein Beispiel mit erfundenen Firmen und Personen.

1. Organisationen, Personen, Projekte und Termine stehen in der Datenbank `System/kern.db`. Die Dateien dazu sind ein Spiegel zum Lesen.
2. Aufgaben: `- [ ] Text 📅 JJJJ-MM-TT`. Zusagen: `#zusage an [[Person]]` oder `#zusage von [[Person]]`.
3. Nichts löschen. Bestehende Dateien nur nach Rückfrage ändern.
""", """
# Rules for the AI in this example

This folder is an example with invented companies and people.

1. Organisations, people, projects and appointments are kept in the database `System/kern.db`. The matching files are a mirror for reading.
2. Tasks: `- [ ] Text 📅 YYYY-MM-DD`. Commitments: `#zusage an [[Person]]` (I give) or `#zusage von [[Person]]` (I receive).
3. Delete nothing. Change existing files only after asking.
"""))
    for name, art, kz, text in FIRMEN:
        w("Organisationen/%s.md" % name, "---\ntyp: organisation\nart: %s\nkurz: %s\naliases: []\nregion: \"\"\n---\n# %s\n\n%s" % (art, kz, name, L(text)))
    for name, org, fn in LEUTE:
        w("Personen/%s.md" % name, "---\ntyp: person\norganisation: \"[[%s]]\"\nfunktion: %s\naliases: []\nstatus: aktiv\n---\n# %s" % (org, L(fn), name))

    projekte = [
        ("Muster Logistik GmbH", plattform, "Beauftragt", ["Anna Weber", "Jan Hofmann", "Petra Lang"],
         T("Ein Datenkatalog für alle drei Lager bis März", "One data catalogue for all three warehouses by March"), T("Erst die Struktur, dann die Technik", "Structure first, technology second"),
         T("Muster Logistik führt die Daten aus drei Lagern zusammen. Der Katalog zeigt, wer welche Zahl pflegt.", "Muster Logistik is bringing together the data from three warehouses. The catalogue shows who maintains which figure."),
         [T("Entscheidungsvorlage für die Geschäftsführung schreiben", "Write the decision paper for the management") + " 📅 " + D(0),
          T("Datenkatalog mit den Lagern abgleichen", "Check the data catalogue with the warehouses") + " 📅 " + D(3),
          T("Protokoll vom Workshop schicken", "Send the workshop minutes") + " #zusage an [[Anna Weber]] 📅 " + D(1),
          T("Liste der Datenquellen", "List of data sources") + " #zusage von [[Jan Hofmann]] 📅 " + D(-2)],
         [(-9, T("Pilot mit einem Lager statt mit allen dreien", "Pilot with one warehouse instead of all three"))]),
        ("Beispiel Maschinenbau AG", vertrag, "Angebot", ["Tom Schulz"], T("Vertrag für zwei Jahre", "A two-year contract"), "",
         T("Angebot für wiederkehrende Beratung. Der Einkauf prüft die Laufzeit.", "Offer for recurring consulting. Purchasing is reviewing the term."),
         [T("Angebot um die Reisekosten ergänzen", "Add travel costs to the offer") + " 📅 " + D(2)], []),
        ("Beispiel Maschinenbau AG", strategie, "Gespräch", ["Lea Kraus"], "", "",
         T("Erste Gespräche über ein gemeinsames Zielbild.", "First talks about a shared vision."), [T("Ablauf für die erste Werkstatt skizzieren", "Outline the first workshop") + " 📅 " + D(6)], []),
        ("Birken Bau KG", lager, "Beauftragt", ["Bernd Christ"], T("Kürzere Wege im Lager", "Shorter distances in the warehouse"), "",
         T("Neuer Grundriss für das Materiallager.", "New floor plan for the material store."), [T("Grundriss mit Bernd Christ abgleichen", "Check the floor plan with Bernd Christ")], []),
    ]
    for org, name, phase, leute, ziel_, kern_, was, aufgaben, log in projekte:
        w("Projekte/%s/%s/%s.md" % (org, name, name), "\n".join([
            "---", "typ: projekt", 'kunde: "[[%s]]"' % org, "phase: %s" % phase, "beteiligte: [%s]" % ", ".join('"[[%s]]"' % p for p in leute),
            "termin_erkennung: [%s]" % name, "---", "# %s" % name, "", "## Pinnwand", ""]
            + (["- Ziel: %s" % ziel_] if ziel_ else []) + (["- Kernbotschaft: %s" % kern_] if kern_ else [])
            + ["", "## Was ist das?", "", was, "", "## Aufgaben", ""] + ["- [ ] " + a for a in aufgaben]
            + ["", "## Logbuch", ""] + ["- Entschieden %s: %s" % (kurz(n), t) for n, t in log]))
        for sub in ("Gespräche", "Dokumente", "Artefakte"):
            (root / "Projekte" / org / name / sub).mkdir(exist_ok=True)

    def gespraech(n, org, projekt, titel, leute, text):
        w("Projekte/%s/%s/Gespräche/%s – %s.md" % (org, projekt, D(n), titel),
          "---\ntyp: gespraech\ndatum: %s\nprojekt: \"[[%s]]\"\npersonen: [%s]\n---\n# %s\n\n%s" % (D(n), projekt, ", ".join('"[[%s]]"' % p for p in leute), titel, text))
    gespraech(-9, "Muster Logistik GmbH", plattform, T("Workshop Datenquellen", "Data sources workshop"), ["Anna Weber", "Jan Hofmann"],
              T("- 42 Datenquellen gesammelt, das Lager Nord macht den Anfang.\n- [[Jan Hofmann]] liefert die Liste der Datenquellen.\n- [[Anna Weber]] wünscht eine kurze Entscheidungsvorlage, höchstens zwei Seiten.",
                "- 42 data sources collected, the northern warehouse goes first.\n- [[Jan Hofmann]] provides the list of data sources.\n- [[Anna Weber]] would like a short decision paper, two pages at most."))
    gespraech(-4, "Beispiel Maschinenbau AG", vertrag, T("Abstimmung Laufzeit", "Contract term"), ["Tom Schulz"],
              T("Der Einkauf bevorzugt zwei Jahre. [[Tom Schulz]] klärt das Budget bis nächste Woche.", "Purchasing prefers two years. [[Tom Schulz]] will clarify the budget by next week."))

    # ---- Tagesnotizen
    tage = [
        (-1, plattform, T("Telefonat mit [[Anna Weber]]. [[Petra Lang]] entscheidet noch diesen Monat.", "Call with [[Anna Weber]]. [[Petra Lang]] will decide this month.")),
        (-4, vertrag, T("Abstimmung mit [[Tom Schulz]] zur Laufzeit.", "Talked to [[Tom Schulz]] about the contract term.")),
        (-6, strategie, T("Vorgespräch mit [[Lea Kraus]] über das Zielbild.", "Preliminary talk with [[Lea Kraus]] about the vision.")),
        (-9, plattform, T("Workshop mit [[Anna Weber]] und [[Jan Hofmann]].\n\nWorkshop mit 9 Personen moderiert, 42 Datenquellen gesammelt.", "Workshop with [[Anna Weber]] and [[Jan Hofmann]].\n\nWorkshop held with 9 people, 42 data sources collected.")),
        (-16, vertrag, T("Angebot an [[Tom Schulz]] abgeschickt.", "Sent the offer to [[Tom Schulz]].")),
        (-23, plattform, T("Auftrag von [[Petra Lang]] erhalten.", "Order received from [[Petra Lang]].")),
        (-38, plattform, T("Erstgespräch mit [[Anna Weber]].", "First meeting with [[Anna Weber]].")),
        (-30, plattform, T("Erkenntnis: Menschen pflegen Daten, deren Nutzen sie selbst sehen.", "Insight: people maintain data when they see the benefit themselves.")),
        (-74, lager, T("Begehung mit [[Bernd Christ]].", "Site visit with [[Bernd Christ]].")),
    ]
    for n, projekt, text in tage:
        d = heute + dt.timedelta(days=n)
        w("Tage/%d/%s/%s.md" % (d.year, d.strftime("%Y-%m"), d), "---\ntyp: daily\ndatum: %s\n---\n# %s\n\n## [[%s]]\n\n%s" % (d, d, projekt, text))

    # ---- Inbox
    w("Inbox/Brain Dump.md", "---\ntyp: inbox\n---\n\n# Brain Dump\n\n- " + T("Idee: Checkliste für den Datenkatalog, eine Seite", "Idea: one-page checklist for the data catalogue")
      + "\n- " + T("Tom Schulz nach dem Budget fragen", "Ask Tom Schulz about the budget"))
    w("Inbox/Klären.md", "---\ntyp: klaeren\n---\n# Klären")

    # ---- Kalender und fertige Vorbereitung
    t0 = termin_zeit(jetzt)
    morgen = dt.datetime.combine(t0.date() + dt.timedelta(days=1), dt.time(9))
    titel = T("Abstimmung %s Muster Logistik", "%s meeting Muster Logistik") % plattform
    kal = [(t0, 60, titel), (morgen, 30, T("Telefonat Tom Schulz %s", "Call Tom Schulz %s") % vertrag),
           (morgen + dt.timedelta(days=1, hours=5), 90, T("Workshop %s", "Workshop %s") % strategie), (morgen + dt.timedelta(days=4), 60, T("Wochenplanung", "Weekly planning"))]
    z = lambda x: x.strftime("%Y%m%dT%H%M00")
    w("System/calendar.ics", "BEGIN:VCALENDAR\nVERSION:2.0\nPRODID:-//Workplace//Beispiel//DE\n" + "\n".join(
        "BEGIN:VEVENT\nUID:beispiel-%d@example.org\nDTSTART:%s\nDTEND:%s\nSUMMARY:%s\nEND:VEVENT" % (i, z(a), z(a + dt.timedelta(minutes=m)), t) for i, (a, m, t) in enumerate(kal)) + "\nEND:VCALENDAR")
    w("System/Briefings/%s/%s – %s.md" % (t0.strftime("%Y-%m"), t0.date(), T("Vorbereitung Abstimmung", "Preparation meeting")), """---
typ: terminvorbereitung
termin: %s
date: %s
projekt: "%s"
kontakte: [Anna Weber, Jan Hofmann]
---
# %s

%s""" % (t0.isoformat(timespec="minutes"), t0.date(), plattform, titel, T("""## Ziel
Freigabe der Katalogstruktur, damit das Lager Nord starten kann.

## Stand
Der Workshop hat 42 Datenquellen gesammelt. Anna Weber wünscht eine Entscheidungsvorlage mit höchstens zwei Seiten. Petra Lang entscheidet noch diesen Monat.

## Wer sitzt am Tisch
- Anna Weber, Leitung Digitalisierung
- Jan Hofmann, Leitung IT

## Gesprächspunkte
1. Struktur des Datenkatalogs freigeben
2. Zeitplan für das Lager Nord
3. Zuständigkeit für die Stammdaten

## Ich bringe ein
- Entwurf der Entscheidungsvorlage
- Protokoll vom Workshop

## Ich erwarte
- Freigabe der Struktur
- Liste der Datenquellen von Jan Hofmann, seit zwei Tagen fällig""", """## Ziel
Approval of the catalogue structure so that the northern warehouse can start.

## Stand
The workshop collected 42 data sources. Anna Weber would like a decision paper of two pages at most. Petra Lang will decide this month.

## Wer sitzt am Tisch
- Anna Weber, Head of Digital
- Jan Hofmann, Head of IT

## Gesprächspunkte
1. Approve the structure of the data catalogue
2. Timeline for the northern warehouse
3. Responsibility for master data

## Ich bringe ein
- Draft decision paper
- Workshop minutes

## Ich erwarte
- Approval of the structure
- List of data sources from Jan Hofmann, due two days ago""")))
    for n in ("Quellen.md", "Veranstaltungen.md"):
        q = Path(__file__).resolve().parent / "vorlagen" / "Vault" / "00 Cockpit" / n
        if q.is_file():
            w("System/" + n, q.read_text(encoding="utf-8"))

    import kern
    with kern.Kern(root, quelle="beispiel", create=True) as k:
        k.import_files(c.frontmatter, apply=True)
        k.mirror(trash=lambda rel, label: None)      # frisch erzeugte Dateien durch die Spiegel-Fassung ersetzen
        k.write_project_heads(c.frontmatter)
    # zuletzt: Erst mit dieser Datei gilt das Beispiel als vollständig
    w("System/" + MARKE, json.dumps({"angelegt": heute.isoformat(), "lang": "en" if en else "de", "projekt": plattform, "termin": t0.isoformat(timespec="minutes"), "titel": titel}, ensure_ascii=False))
    return root
