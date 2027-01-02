"""An invented vault the way a grown one looks, for linktest.py: numbered folders, clients in folders with their own names, people only listed in the head of a
daily note, projects mentioned in every form that occurs in real notes. For each section the truth is written down by hand.

    python werkzeuge/tests/link_world.py <folder>      writes <folder>/vault, <folder>/data (a template for teststand.py --vorlage) and <folder>/truth.json
"""
import datetime as dt
import json
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import kern as K  # noqa: E402
import take_over  # noqa: E402
import project_plan  # noqa: E402
import tasks  # noqa: E402

MINISTRY, CITY, COUNTY, PARTNER, OWN = "Ministerium Muster", "Stadt Musterstadt", "Landkreis Beispiel", "Partnerbüro Platzhalter", "Beispiel Beratung"
ORGS = {MINISTRY: dict(art="kunde", kurz="MM", alias=["Ministerium für Muster und Beispiele"], region="Musterland"), CITY: dict(art="kunde"), COUNTY: dict(art="kunde"), "Gemeinde Leerfeld": dict(art="kunde"),          # a client without anything, all its boxes are empty
        PARTNER: dict(art="partner"), OWN: dict(art="intern")}
PEOPLE = {"Alex Beispiel": OWN, "Erika Musterfrau": MINISTRY, "Jörg Mustermann": MINISTRY, "Karla Beispielhaft": CITY, "Olaf Erfunden": COUNTY, "Pia Platzhalter": PARTNER}
LOP, ADVICE, DATA, VISION, OWNWORK = "Landesplattform (LOP)", "Allgemeine Beratung", "Datenplattform", "Leitbild", "Wissensspeicher"
FINISHED = "Bürgerbefragung 2019"          # over long ago, its tags still belong to the client
PROJECTS = {LOP: (MINISTRY, "Ministerium Muster (Land)", ["Alex Beispiel", "Erika Musterfrau", "Pia Platzhalter"]), ADVICE: (MINISTRY, "Ministerium Muster (Land)", ["Jörg Mustermann"]),
            DATA: (CITY, "Musterstadt (Stadt)", ["Karla Beispielhaft", "Pia Platzhalter"]), VISION: (COUNTY, "Landkreis Beispiel", ["Olaf Erfunden", "Pia Platzhalter"]),
            OWNWORK: (OWN, "Intern", ["Alex Beispiel"]), FINISHED: (COUNTY, "Landkreis Beispiel", ["Olaf Erfunden"])}
ROOT = "03 Projekte"
folder = lambda p: "%s/%s/%s" % (ROOT, PROJECTS[p][1], p)
main = lambda p: "%s/! %s" % (folder(p), p)
E, J, KB, O, PP = "Erika Musterfrau", "Jörg Mustermann", "Karla Beispielhaft", "Olaf Erfunden", "Pia Platzhalter"


def forms():
    """(name, heading, text, projects, organisations, people of the section). „MARK“ becomes a word that exists once."""
    L, A, D = main(LOP), main(ADVICE), main(DATA)
    M = [MINISTRY]
    return [
        ("heading link with path", "[[%s|Landesplattform]]" % L, "MARK Stand besprochen.", [LOP], M, []),
        ("heading link by name", "[[! %s]]" % LOP, "MARK Stand besprochen.", [LOP], M, []),
        ("heading link without mark", "[[%s]]" % LOP, "MARK Stand besprochen.", [LOP], M, []),
        ("heading link with .md", "[[%s.md|LOP]]" % L, "MARK Stand besprochen.", [LOP], M, []),
        ("heading link with anchor", "[[%s#Ziele|Ziele]]" % L, "MARK Stand besprochen.", [LOP], M, []),
        ("heading is the name", ADVICE, "MARK Fragen gesammelt.", [ADVICE], M, []),
        ("heading contains the name", "Runde zu %s" % ADVICE, "MARK Fragen gesammelt.", [ADVICE], M, []),
        ("last line with arrow", "MARK Abstimmung am Morgen", "Kurze Runde.\n\n→ [[%s|Landesplattform]]" % L, [LOP], M, []),
        ("arrow with two links", "MARK Abstimmung am Mittag", "Kurze Runde.\n\n→ [[%s|Landesplattform]] · [[%s/Dokumente/Konzept.docx|Konzept]]" % (L, folder(LOP)), [LOP], M, []),
        ("link to a file of the project", "MARK Unterlagen", "Siehe [[%s/Dokumente/Konzept.docx|Konzept]]." % folder(LOP), [LOP], M, []),
        ("link to a conversation", "MARK Nachbereitung", "Siehe [[%s/Gespräche/%s – Auftakt|Auftakt]]." % (folder(LOP), "TALKDAY"), [LOP], M, []),
        ("project line", "MARK Diktat", "Projekt: [[%s|Beratung]]\n\nDrei Punkte." % A, [ADVICE], M, []),
        ("link inside a sentence", "MARK Telefonat", "Es ging um [[%s|die Beratung]] und den Zeitplan." % A, [ADVICE], M, []),
        ("link to the client folder", "MARK Ablage", "Siehe [[%s/Ministerium Muster (Land)]]." % ROOT, [], M, []),
        ("heading is the organisation", MINISTRY, "MARK Hausmitteilung gelesen.", [], M, []),
        ("organisation linked", "MARK Anruf", "Rückruf von [[%s]]." % MINISTRY, [], M, []),
        ("organisation in the text", "MARK Presse", "Das %s hat eine Meldung veröffentlicht." % MINISTRY, [], M, []),
        ("short name of the organisation", "MARK Flurfunk", "Im MM wird umgebaut.", [], M, []),
        ("other name of the organisation", "MARK Erlass", "Das Ministerium für Muster und Beispiele plant einen Erlass.", [], M, []),
        ("project in the text", "MARK Ideen", "Für %s fehlt noch ein Ablauf." % ADVICE, [ADVICE], M, []),
        ("short form in brackets", "MARK Technik", "Die LOP braucht eine neue Schnittstelle.", [LOP], M, []),
        ("person linked", "MARK Mittagessen", "Mit [[%s]] über den Sommer gesprochen." % J, [], M, [J]),
        ("person linked by path", "MARK Kaffee", "Mit [[Personen/%s|Herrn M.]] gesprochen." % J, [], M, [J]),
        ("person listed and in the text", "MARK Rückfrage", "%s wünscht eine Übersicht." % J, [], M, [J]),
        ("person only in the text", "MARK Hinweis", "%s soll gefragt werden." % E, [], M, [E]),
        ("deeper heading", "MARK Sammlung", "Allgemeines.\n\n### [[%s|Landesplattform]]\n\nEin Punkt." % L, [LOP], M, []),
        ("quote box", "MARK Zitat", "> [!note] Merken\n> Aus [[%s|der Landesplattform]]" % L, [LOP], M, []),
        ("table", "MARK Tabelle", "| Thema | Ort |\n|---|---|\n| Technik | [[%s\\|Landesplattform]] |" % L, [LOP], M, []),
        ("embedded picture", "MARK Skizze", "![[%s/Dokumente/Skizze.png]]" % folder(LOP), [LOP], M, []),
        ("decomposed letters", "MARK Notiz", unicodedata.normalize("NFD", "%s hat angerufen, es ging um [[%s|Beratung]]." % (J, A)), [ADVICE], M, [J]),
        ("lower case link", "MARK Klein", "Siehe [[%s]]." % ADVICE.lower(), [ADVICE], M, []),
        ("no heading at all", None, "MARK Nur Text zur LOP und zu %s." % E, [LOP], M, [E]),
        ("two projects of two clients", "MARK Vergleich", "[[%s|Landesplattform]] und [[%s|Datenplattform]] nebeneinander." % (L, D), [LOP, DATA], [MINISTRY, CITY], []),
        ("guest at an event of another client", "MARK Abschlussabend", "Abend der %s. Dabei: %s." % (CITY, J), [], [CITY], [J]),
        ("common word with its client", "MARK Anlauf", "In der %s läuft die Datenplattform an." % CITY, [DATA], [CITY], []),
        # what must not be attributed
        ("common word without its client", "MARK Fachliches", "Jede Verwaltung braucht eine Datenplattform und ein Leitbild.", [], [], []),
        ("similar words only", "MARK Lesestoff", "Musterstadter Nachrichten, Leitbildner und Datenplattformen im Vergleich. Kommmentar.", [], [], []),
        ("code block", "MARK Technik privat", "```\n[[%s]]\n```" % L, [], [], []),
        ("nothing at all", "MARK Einkauf", "Milch und Brot.", [], [], []),
    ]


# (text, project, stands in the project note, more). In the note the second one is ticked and has another wording: the database still holds it as open.
TASKS = [("Zeitplan für die Plattform prüfen", LOP, True, {"frist": "2031-05-05"}), ("Schnittstelle beschreiben", LOP, True, {}), ("Nur in der Datenbank angelegt", LOP, False, {}),
         ("Zahlen liefern", LOP, False, {"people": {"does": E}}), ("Übersicht schicken", ADVICE, False, {"people": {"gets": J}}), ("Schon fertig", ADVICE, False, {"status": "erledigt", "erledigt": "2026-12-01"}),
         ("Quellen ordnen", DATA, True, {}), ("Ohne Projekt und ohne Kunde", None, False, {}),
         ("Zusage an zwei Personen", ADVICE, False, {"people": {"gets": [J, E]}})]


def build(target, today=None):
    """Writes the vault. Returns the truth: what stands where, and the last contact of each client."""
    target, today = Path(target), today or dt.date.today()
    v = target / "vault"
    for d in ("00 Cockpit", "01 Daily Notes", "02 Inbox", "System", "Organisationen", "Personen"):
        (v / d).mkdir(parents=True)
    (v / "02 Inbox" / "Inbox Upload").mkdir()
    for f, text in (("02 Inbox/Brain Dump.md", "# Brain Dump\n\n- Erfundener Gedanke\n"), ("00 Cockpit/Quellen.md", "# Quellen\n"), ("00 Cockpit/Veranstaltungen.md", "# Veranstaltungen\n")):
        (v / f).write_text(text, encoding="utf-8", newline="")
    day = lambda n: (today - dt.timedelta(days=n)).isoformat()

    def w(rel, text):
        p = v / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8", newline="")
    for p in PROJECTS:
        w(main(p) + ".md", "---\nstatus: aktiv\ntags: [%s, Eigenes Thema]\n---\n# %s\n\n## Ziel\n\nErfundener Inhalt.\n" % ("eigen-" + p.split()[0].lower(), p))
        w(folder(p) + "/Dokumente/Konzept.docx", "")
    w(folder(LOP) + "/Dokumente/Skizze.png", "")
    with K.Kern(v, quelle="test", create=True) as k:
        for n, o in ORGS.items():
            k.save("organisation", dict(o, name=n))
        for n, o in PEOPLE.items():
            k.save("person", {"name": n, "organisation": o, "funktion": "Referat"})
        for n, (client, _, team) in PROJECTS.items():
            k.save("projekt", {"name": n, "kunde": client, "phase": "Abgeschlossen" if n == FINISHED else "Beauftragt", "beteiligte": team, "notiz_pfad": main(n) + ".md"})
        ids = {t: {r["name"]: r["id"] for r in k.rows(t)} for t in ("person", "projekt")}
        for text, project, note, more in TASKS:
            tasks.save(k, dict(more, text=text, projekt_id=ids["projekt"].get(project), pfad=main(project) + ".md" if note else "",
                               people={r: [ids["person"][x] for x in ([n] if isinstance(n, str) else n)] for r, n in (more.get("people") or {}).items()}))
        project_plan.save(k, DATA, "work_package", {"name": "Paket ohne Aufgabe"})
        k.db.execute("INSERT INTO meta (k, v) VALUES (?, '{}')", (take_over.DONE,))         # in use for a while: the lines of the notes were taken over long ago
        k.mirror()
        k.write_project_heads(None)

    numbers = {t[0]: i + 1 for i, t in enumerate(TASKS)}
    for p in PROJECTS:
        lines = ["- [%s] %s 🆔 A-%d" % ("x" if numbers[t] == 2 else " ", "Anderer Wortlaut" if numbers[t] == 2 else t, numbers[t]) for t, project, note, _ in TASKS if note and project == p]
        if lines:
            f = v / (main(p) + ".md")
            f.write_text(f.read_text(encoding="utf-8") + "\n## Aufgaben\n\n" + "\n".join(lines) + "\n", encoding="utf-8", newline="")

    sections, talks = [], []
    days = {}            # date -> [listed people, blocks]

    def section(date, name, head, text, projects, orgs, people, tag=""):
        mark = "Merkwort%03d" % (len(sections) + 1)
        text = text.replace("TALKDAY", day(200))
        full = ("" if head is None else "## " + head + "\n\n") + text + ("\n\n#%s" % tag if tag else "") + "\n"
        d = days.setdefault(date, [[], []])
        d[1].insert(0, full.replace("MARK", mark)) if head is None else d[1].append(full.replace("MARK", mark))
        sections.append({"form": name, "mark": mark, "date": date, "path": "01 Daily Notes/%s.md" % date, "projects": projects, "orgs": orgs, "people": people, "tag": tag})

    # every form on its own day, always next to a section of another client, so that foreign content would show
    for i, (name, head, text, projects, orgs, people) in enumerate(forms()):
        date = day(20 + i)
        section(date, name, head, text, projects, orgs, people, "form%02d" % i if head is not None else "")
        days[date][0] += [x for x in people if name not in ("person only in the text",)]
        section(date, "neighbour", "[[%s|Datenplattform]]" % main(DATA), "MARK Quellen gesichtet mit %s." % KB, [DATA], [CITY], [KB], "nachbar%02d" % i)
        days[date][0].append(KB)
    # the county: last conversation long ago, its own person met 16 days ago, a participant of another organisation later in the project
    section(day(16), "listed person of the client", "MARK Runde im Kreishaus", "%s berichtet vom Haushalt." % O, [], [COUNTY], [O])
    days[day(16)][0].append(O)
    section(day(3), "only people of others", "[[%s|Leitbild]]" % main(VISION), "MARK %s liefert den Entwurf." % PP, [VISION], [COUNTY, PARTNER], [PP])
    days[day(3)][0].append(PP)
    # the ministry: only a name in the heading, without a link, and it was a meeting all the same
    section(day(12), "project in the heading", "MARK Termin zu %s am Nachmittag" % ADVICE, "Rundgang durch das Haus.", [ADVICE], [MINISTRY], [])
    section(day(9), "cancelled", "Gespräch: Abgesagt: MARK Termin zu %s" % ADVICE, "Findet nicht statt.", [ADVICE], [MINISTRY], [])
    section(day(10), "client in the heading", "MARK Termin beim %s" % COUNTY, "Rundgang durch das Haus.", [], [COUNTY], [])
    # a project of the own firm with an ordinary word as its name: nobody writes the own firm next to it, so a heading is enough
    section(day(11), "own project in the heading", "MARK Runde Wissensspeicher", "Zwei Punkte.", [OWNWORK], [OWN], [])
    section(day(13), "own project in a deeper heading", "MARK Wochenplan", "### Wissensspeicher\n\nEin Punkt.", [OWNWORK], [OWN], [])
    section(day(14), "own project only in the text", "MARK Lektüre", "Ein Wissensspeicher hilft vielen.", [], [], [])
    # the city: the user alone is no other organisation
    section(day(5), "only the user named", "[[%s|Datenplattform]]" % main(DATA), "MARK Alex Beispiel fasst zusammen.", [DATA], [CITY, OWN], ["Alex Beispiel"])
    for date, (listed, blocks) in days.items():
        L = list(dict.fromkeys(listed))
        n = int(date[-2:])
        people = ("kontakte:\n" + "".join("  - %s\n" % x for x in L) if n % 3 == 0 else "kontakte: [%s]\n" % ", ".join('"[[%s]]"' % x for x in L) if n % 3 == 1
                  else "kontakte: [%s]\n" % ", ".join("%s (%s)" % (x, PEOPLE[x]) for x in L)) if L else ""
        w("01 Daily Notes/%s.md" % date, "---\ndate: %s\ntags: [daily, kopftag]\n%s---\n# %s\n\n%s" % (date, people, date, "\n".join(blocks)))

    def talk(p, date, title, listed, text="Erfundenes Protokoll."):
        rel = "%s/Gespräche/%s – %s.md" % (folder(p), date, title)
        w(rel, "---\ndate: %s\nkontakte: [%s]\n---\n# %s\n\n%s\n" % (date, ", ".join(listed), title, text))
        talks.append({"path": rel, "date": date, "project": p, "org": PROJECTS[p][0], "people": listed})
    talk(LOP, day(200), "Auftakt", [E])
    talk(ADVICE, day(150), "Sprechstunde", [J])
    talk(VISION, day(184), "Vorgespräch", [O], "Die %s kam kurz zur Sprache." % DATA)          # no contact with the city
    talk(DATA, day(90), "Werkstatt", [KB, PP])
    last = {MINISTRY: day(12), CITY: day(5), COUNTY: day(10)}
    met = {n: max([s["date"] for s in sections if n in s["people"] and s["form"] != "person only in the text"] + [t["date"] for t in talks if n in t["people"]], default="") for n in PEOPLE}
    data = target / "data"
    data.mkdir()
    (data / "config.json").write_text(json.dumps({"vault_path": str(v), "vault_name": "Beispiel", "self_names": ["Alex Beispiel"], "app": {"user_name": "Alex Beispiel", "user_role": "Beratung"}}, ensure_ascii=False), encoding="utf-8")
    truth = {"today": today.isoformat(), "sections": sections, "talks": talks, "last": last, "met": met, "staff": {o: [p for p, x in PEOPLE.items() if x == o] for o in ORGS}}
    (target / "truth.json").write_text(json.dumps(truth, ensure_ascii=False, indent=1), encoding="utf-8")
    return truth


if __name__ == "__main__":
    build(sys.argv[1])
